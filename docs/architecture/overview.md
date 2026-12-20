# Обзорная архитектура Infra-Sentinel

## Назначение

Infra-Sentinel — SOC-платформа для мониторинга инфраструктуры и анализа
security-событий: собирает метрики хостов и события `/var/log/auth.log`,
находит аномалии Isolation Forest, агрегирует серии событий, разбирает
инциденты детерминированными правилами и GigaChat с RAG по MITRE ATT&CK,
отправляет алерты в Telegram и предоставляет React SPA, Swagger, Grafana,
Prometheus и Loki через единую точку входа Traefik.

## Общая схема

```mermaid
flowchart LR
    U[Browser] --> T[Traefik :80/:443]
    T -->|Host rule /| FE[Frontend SPA :80]
    T -->|/api stripPrefix| API[FastAPI :8000]
    T -->|/docs /redoc /openapi.json /metrics /health| API
    T -->|/grafana| G[Grafana :3000]

    API --> DB[(PostgreSQL + TimescaleDB)]
    API --> R[(Redis)]
    API --> C[(ChromaDB)]
    API --> LLM[GigaChat API]
    API --> EMB[Embedder: GigaChat / Local e5 / Fallback]
    API --> LOC[LocalLLM Qwen2.5-0.5B]

    COL[Collector] --> DB
    COL --> PROM_EXP[Prometheus exporter :9109]
    AN[Analyzer] --> DB
    AN --> C
    AN --> EMB
    AN --> LLM
    AN -->|sentinel.incidents.new| R
    AN --> TG[Telegram Bot API]

    PR[Prometheus] --> COL
    PR --> PROM_EXP
    PR --> NE[node-exporter]
    PR --> API
    LO[Loki] <-- PT[Promtail]
    G --> PR
    G --> LO
```

## Компоненты системы

### 1. API-сервис (FastAPI)

- REST API: метрики (включая агрегацию `time_bucket`), события, аномалии,
  инциденты (фильтры, экспорт CSV, bulk-acknowledge, false-positive, комментарии,
  симуляция, семантический поиск), статус, настройки эмбеддингов, RAG-чат по
  документации.
- SSE-лента инцидентов через Redis Pub/Sub (`sentinel.incidents.new`).
- Prometheus `/metrics` (prometheus-fastapi-instrumentator) и `/health`.
- Аутентификация `X-API-Key` для мутаций ([ADR 012](adr/012-access-model.md)).
- Middleware `_restore_api_prefix`: восстанавливает `/api` для путей `/v1/...`,
  которые приходят после `stripPrefix` Traefik (Swagger, прямые вызовы).
- `lifespan`: создаёт `app.state.embedder` и запускает фоновую переиндексацию
  ChromaDB (`reindex_chroma` + `index_docs`, независимые try/except).
- RAG-чат `/api/v1/docs/ask`: поиск top-4 чанков в `project_docs`, генерация
  GigaChat-2 или локальной LLM ([ADR 017](adr/017-docs-rag-chat-local-llm.md)).

### 2. Collector

- Метрики psutil (интервал `METRICS_INTERVAL_SECONDS=30`): CPU, частота,
  load average, память/swap, диск (usage, free, I/O), сеть (байты, пакеты,
  ошибки, соединения по состояниям). Блокирующие вызовы — через `asyncio.to_thread`.
- Парсинг `auth.log` / journald (`SECURITY_LOG_POLL_INTERVAL=10`): шаблоны
  `PATTERNS`, severity (`WARNING` для неудачных SSH, `INFO` для остальных),
  дедупликация по `raw_log` за 60 секунд.
- Запись в PostgreSQL (`metrics`, `security_events`).
- Экспорт Prometheus на порту 9109 (отдельный `REGISTRY`, Gauge/Counter).
- Маркер жизни `/tmp/collector-alive`.

### 3. Analyzer

- **AnomalyDetector**: Isolation Forest (`contamination=0.03`, 100 деревьев),
  обучение на 24 ч (≥50 записей), проверка каждые 300 с по последним 5 мин
  (`cpu.percent`, `memory.percent`, `network.bytes_sent`, `network.bytes_recv`).
- **LLMIncidentAgent**:
  - выбирает необработанные WARNING-события и аномалии (опрос БД + пробуждение
    по Redis Pub/Sub `sentinel.events.new`, лимит 10 событий и 5 аномалий за проход);
  - адаптивно вычисляет окно агрегации (5/15/30/60 мин) и группирует события
    по `event_type` (`raw_event_ids`, массив IP) — [ADR 019](adr/019-adaptive-event-aggregation.md);
  - известные типы обрабатывает правилами `KNOWN_PATTERNS` без LLM — [ADR 018](adr/018-deterministic-pattern-matching.md);
  - для остальных — RAG-поиск техник MITRE в ChromaDB (top-2) + GigaChat-2,
    строгий JSON (`LLMAnalysisResult`), fallback `unclassified` при сбое;
  - пишет инцидент в БД, публикует в Redis, логирует JSON-строку в
    `infra-sentinel.incidents`, отправляет Telegram для HIGH/CRITICAL;
  - при старте проверяет доступность GigaChat и при 402/5xx/сетевой ошибке
    переключает `embedding_provider` на `local`.
- **Embedder**: `GigaChatEmbedder`, `LocalEmbedder`, `FallbackEmbedder`
  ([ADR 014](adr/014-embedder-abstraction-local-fallback.md)); идентификатор
  фактического провайдера хранится в метаданных коллекций ChromaDB
  ([ADR 015](adr/015-embedder-metadata-auto-reindex.md)).

### 4. Инфраструктура

- **PostgreSQL + TimescaleDB** — `metrics` (hypertable), `security_events`,
  `anomalies`, `incidents`, `incident_comments`, `mitre_techniques`.
- **Redis 7** — Pub/Sub для инцидентов и событий.
- **ChromaDB 0.6** — `mitre_techniques`, `incidents`, `project_docs`.
- **Prometheus + node-exporter** — метрики API, Collector, хоста.
- **Loki + Promtail** — логи контейнеров (Docker API), метки инцидентов.
- **Grafana** — провижинятся datasources Prometheus и Loki, sub-path `/grafana/`.
- **Traefik** — единая точка входа, TLS, маршрутизация ([ADR 013](adr/013-nginx-grafana-subpath.md)).
- **Docker Compose** — `deploy/docker-compose.yml`; образы собираются в CI и
  публикуются в Docker Hub ([ADR 021](adr/021-ci-cd-docker-hub-deploy.md)).

## Потоки данных

1. **Сбор метрик:** Collector каждые 30 с → `metrics` → Prometheus scrape (`:9109`) → Grafana.
2. **Сбор событий:** Collector читает лог → `security_events` → пробуждение Analyzer через Redis.
3. **Аномалии:** Analyzer каждые 5 мин → `anomalies` → инцидент.
4. **Агрегация и разбор:** группа WARNING-событий → правило или LLM+RAG → `incidents` (`raw_event_ids`).
5. **Доставка:** Redis Pub/Sub → SSE → SPA; Telegram для HIGH/CRITICAL; JSON-лог → Promtail → Loki.
6. **RAG-чат:** `docs/*.md` → чанки → `project_docs` → вопрос → top-4 → GigaChat/локальная LLM.

## Ключевые архитектурные решения

- [ADR 001](adr/001-architecture-decision-record.md) — стек технологий.
- [ADR 003](adr/003-timescaledb-hypertables-no-orm-fk.md) — hypertables и отсутствие FK.
- [ADR 006](adr/006-resilient-background-services.md) — устойчивые фоновые сервисы.
- [ADR 008](adr/008-graceful-degradation-llm-rag.md) — деградация AI-контура.
- [ADR 010](adr/010-sql-only-schema-no-migrations.md) — SQL-only схема.
- [ADR 013](adr/013-nginx-grafana-subpath.md) — Traefik как edge.
- [ADR 014](adr/014-embedder-abstraction-local-fallback.md)–[ADR 021](adr/021-ci-cd-docker-hub-deploy.md) — актуальные изменения AI-контура, ChromaDB, агрегации, SSL и CI/CD.
