# Индекс документации Infra-Sentinel

## Маршруты по документации

- **От запроса до таблицы:** [запуск стенда](infrastructure.md) → [разбор GET и POST в FastAPI](services/api.md) → [фильтры и таблица в React](../frontend/README.md).
- **От измерения до инцидента:** [Collector](services/collector.md) → [модель данных](data-model.md) → [Analyzer](services/analyzer.md).
- **Как устроен AI-контур:** [абстракция эмбеддингов](adr/014-embedder-abstraction-local-fallback.md) → [метаданные ChromaDB](adr/015-embedder-metadata-auto-reindex.md) → [RAG-чат и локальная LLM](adr/017-docs-rag-chat-local-llm.md).
- **Для SOC-аналитика:** [индекс раздела SOC](soc/README.md) → [история SOC](soc/soc-history.md) → [основы мониторинга](soc/monitoring-basics.md) → [реагирование на инциденты](soc/incident-response.md) → [техники MITRE ATT&CK](soc/mitre-techniques.md) → [SSH-атаки](soc/ssh-attacks.md).
- **База знаний по стеку:** [docs/knowledge/](knowledge/README.md) — выжимки по Python, FastAPI, PostgreSQL, Docker, Traefik, React, Prometheus, Grafana, Loki, Redis, ChromaDB, GigaChat и др.

Справочники описывают параметры и форматы, руководства объясняют выполнение кода, ADR фиксируют причины выбора технологий. Все markdown-файлы в `docs/` (кроме `README*`) автоматически индексируются в RAG-чат `project_docs`.

---

## Навигация по разделам

### Начало работы

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [README.md](../README.md) | Все | Обзор проекта, стек, сервисы, быстрый старт |
| [docs/getting-started.md](getting-started.md) | **Новый разработчик** | Пошаговый старт с нуля, что нужно знать, термины |
| [docs/user/quickstart.md](user/quickstart.md) | Пользователь / дежурный | Быстрый старт, интерфейсы, модель доступа |

### Архитектура

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/architecture/overview.md](architecture/overview.md) | Все | Компоненты системы, потоки данных, диаграммы |
| [docs/data-model.md](data-model.md) | Разработчик | Модели БД, таблицы, связи, индексы, миграции |
| [docs/features.md](features.md) | Все | Возможности платформы и их реализация |

### Сервисы

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/services/api.md](services/api.md) | Разработчик | FastAPI, маршруты, аутентификация, lifespan, RAG-чат |
| [docs/services/collector.md](services/collector.md) | Разработчик | Сбор метрик, парсинг логов, Prometheus export |
| [docs/services/analyzer.md](services/analyzer.md) | Разработчик | Isolation Forest, pattern matching, агрегация, LLM, RAG, Telegram |

### API

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/api/api-reference.md](api/api-reference.md) | Все | Полная спецификация эндпоинтов, схемы ответов |

### Инфраструктура и разработка

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/infrastructure.md](infrastructure.md) | DevOps / Разработчик | Docker Compose, Traefik, БД, мониторинг, SSL, логирование |
| [docs/configuration.md](configuration.md) | Все | Все переменные окружения, .env, параметры |
| [docs/development.md](development.md) | Разработчик | Локальный запуск, тесты, CI/CD, код-стандарты |

### Контент для SOC и RAG-чата

| Документ | Что внутри |
|----------|------------|
| [docs/soc/README.md](soc/README.md) | Индекс раздела SOC: маршруты чтения, хронология, соответствие стеку |
| [docs/soc/soc-history.md](soc/soc-history.md) | История SOC, SIEM, SOAR, EDR, MITRE ATT&CK, Sigma, мониторинга (1980–2024) |
| [docs/soc/monitoring-basics.md](soc/monitoring-basics.md) | Основы мониторинга серверов: observability, метрики, load average, пороги, мониторинг vs алертинг |
| [docs/soc/incident-response.md](soc/incident-response.md) | Жизненный цикл инцидента, роли, триаж, сценарии brute-force/CPU/память, постмортем |
| [docs/soc/mitre-techniques.md](soc/mitre-techniques.md) | Топ-10 техник MITRE ATT&CK, Linux-примеры и связь с типами событий |
| [docs/soc/prometheus-guide.md](soc/prometheus-guide.md) | Prometheus: история, pull-модель, типы метрик, PromQL, Grafana, метрики проекта |
| [docs/soc/security-glossary.md](soc/security-glossary.md) | Глоссарий SOC-терминов: SIEM/SOAR, MITRE/CVE/CVSS, RAG, triage, TP/FP |
| [docs/soc/anomaly-detection.md](soc/anomaly-detection.md) | Детекция аномалий: статистика, Isolation Forest, интерпретация score, FP |
| [docs/soc/ssh-attacks.md](soc/ssh-attacks.md) | SSH-атаки: история, чтение auth.log, признаки взлома, защита, действия аналитика |
| [docs/soc/linux-logging.md](soc/linux-logging.md) | Логирование Linux: syslog, rsyslog, journald, auditd, ротация, целостность |
| [docs/soc/detection-engineering.md](soc/detection-engineering.md) | Detection engineering: жизненный цикл детекции, Sigma, корреляция, метрики SOC |
| [docs/soc/threat-intelligence.md](soc/threat-intelligence.md) | Threat intelligence: IoC, фиды, Pyramid of Pain, обогащение, CVE/EPSS/KEV |
| [docs/soc/ai-in-soc.md](soc/ai-in-soc.md) | AI в SOC: история, где помогает LLM, риски, AI-контур Infra-Sentinel |

### База знаний по стеку

| Документ | Тема |
|----------|------|
| [docs/knowledge/README.md](knowledge/README.md) | Индекс базы знаний |
| [docs/knowledge/python.md](knowledge/python.md) | Python, asyncio, типизация |
| [docs/knowledge/fastapi.md](knowledge/fastapi.md) | FastAPI, маршруты, зависимости, lifespan |
| [docs/knowledge/pydantic.md](knowledge/pydantic.md) | Pydantic v2 и pydantic-settings |
| [docs/knowledge/sqlalchemy-async.md](knowledge/sqlalchemy-async.md) | SQLAlchemy 2 async |
| [docs/knowledge/postgresql-timescaledb.md](knowledge/postgresql-timescaledb.md) | PostgreSQL и TimescaleDB |
| [docs/knowledge/redis.md](knowledge/redis.md) | Redis Pub/Sub |
| [docs/knowledge/chromadb.md](knowledge/chromadb.md) | ChromaDB |
| [docs/knowledge/embeddings-rag.md](knowledge/embeddings-rag.md) | Эмбеддинги и RAG |
| [docs/knowledge/gigachat.md](knowledge/gigachat.md) | GigaChat API и локальные LLM |
| [docs/knowledge/docker-compose.md](knowledge/docker-compose.md) | Docker и Compose |
| [docs/knowledge/traefik.md](knowledge/traefik.md) | Traefik и nginx |
| [docs/knowledge/prometheus.md](knowledge/prometheus.md) | Prometheus и exporters |
| [docs/knowledge/grafana.md](knowledge/grafana.md) | Grafana |
| [docs/knowledge/loki-promtail.md](knowledge/loki-promtail.md) | Loki и Promtail |
| [docs/knowledge/react.md](knowledge/react.md) | React и TanStack Query |
| [docs/knowledge/typescript-vite.md](knowledge/typescript-vite.md) | TypeScript и Vite |
| [docs/knowledge/ml-anomaly-detection.md](knowledge/ml-anomaly-detection.md) | Isolation Forest и scikit-learn |
| [docs/knowledge/soc-security.md](knowledge/soc-security.md) | SOC, SIEM, MITRE ATT&CK |
| [docs/knowledge/git-ci-cd.md](knowledge/git-ci-cd.md) | Git, GitHub Actions, pytest, ruff |

### Архитектурные решения (ADR)

| Документ | Описание |
|----------|----------|
| [docs/adr/README.md](adr/README.md) | Индекс всех ADR |
| [001](adr/001-architecture-decision-record.md) | Выбор стека технологий |
| [002](adr/002-flat-settings.md) | Плоская структура настроек |
| [003](adr/003-timescaledb-hypertables-no-orm-fk.md) | TimescaleDB + отсутствие FK в ORM |
| [004](adr/004-isolation-forest-anomaly-detection.md) | Isolation Forest для детекции аномалий |
| [005](adr/005-rag-pipeline-chromadb-gigachat.md) | RAG-пайплайн для анализа инцидентов |
| [006](adr/006-resilient-background-services.md) | Устойчивые фоновые сервисы |
| [007](adr/007-timing-safe-api-key-comparison.md) | Безопасное сравнение API-ключей |
| [008](adr/008-graceful-degradation-llm-rag.md) | Graceful Degradation при сбоях AI |
| [009](adr/009-prometheus-metrics-export.md) | Prometheus Metrics Export |
| [010](adr/010-sql-only-schema-no-migrations.md) | SQL-only схема без миграций |
| [011](adr/011-frontend-spa.md) | Интерфейс как одностраничное приложение |
| [012](adr/012-access-model.md) | Публичное чтение и ключ для записи |
| [013](adr/013-nginx-grafana-subpath.md) | Grafana за Traefik по пути `/grafana/` |
| [014](adr/014-embedder-abstraction-local-fallback.md) | Абстракция эмбеддингов и локальный fallback |
| [015](adr/015-embedder-metadata-auto-reindex.md) | Метаданные эмбеддера в ChromaDB и авто-переиндексация |
| [016](adr/016-batched-incremental-reindex.md) | Батчевая и инкрементальная переиндексация ChromaDB |
| [017](adr/017-docs-rag-chat-local-llm.md) | RAG-чат по документации и локальная LLM |
| [018](adr/018-deterministic-pattern-matching.md) | Детерминированные правила вместо LLM |
| [019](adr/019-adaptive-event-aggregation.md) | Адаптивная агрегация событий |
| [020](adr/020-ca-bundle-ssl.md) | Объединённый CA-бандл для GigaChat и HuggingFace |
| [021](adr/021-ci-cd-docker-hub-deploy.md) | CI/CD через GitHub Actions, Docker Hub и SSH-деплой |

---

## Порядок чтения для нового разработчика

```
1. README.md                  → Общий обзор
        ↓
2. getting-started.md         → Термины и пошаговый старт
        ↓
3. architecture/overview.md   → Как устроена система
        ↓
4. data-model.md              → Как устроены данные
        ↓
5. services/api.md            → Как работает API
        ↓
6. services/collector.md      → Как собираются данные
        ↓
7. services/analyzer.md       → Как анализируются данные
        ↓
8. adr/README.md              → Почему принято именно так
        ↓
9. knowledge/README.md        → Выжимки по технологиям стека
```

---

## Структура папки docs

```
docs/
├── INDEX.md                     ← вы здесь
├── getting-started.md           ← пошаговый старт
├── data-model.md                ← модели БД
├── infrastructure.md            ← Docker, Traefik, мониторинг
├── configuration.md             ← переменные окружения
├── development.md               ← разработка, тесты, CI/CD
├── features.md                  ← возможности платформы
├── soc/                         ← контент для SOC и RAG-чата
│   ├── README.md
│   ├── soc-history.md
│   ├── monitoring-basics.md
│   ├── incident-response.md
│   ├── mitre-techniques.md
│   ├── prometheus-guide.md
│   ├── security-glossary.md
│   ├── anomaly-detection.md
│   ├── ssh-attacks.md
│   ├── linux-logging.md
│   ├── detection-engineering.md
│   ├── threat-intelligence.md
│   └── ai-in-soc.md
├── architecture/
│   └── overview.md
├── api/
│   └── api-reference.md
├── services/
│   ├── api.md
│   ├── collector.md
│   └── analyzer.md
├── knowledge/                   ← база знаний по стеку
│   ├── README.md
│   └── *.md
├── adr/
│   ├── README.md
│   └── 001..021-*.md
└── screenshots/
```
