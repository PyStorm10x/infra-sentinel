# База знаний по стеку Infra-Sentinel

Сжатые справочники по технологиям, которые используются в проекте. Каждый файл
самостоятелен: что это, ключевые понятия, типичные команды/запросы, как это
применяется в Infra-Sentinel и частые ошибки. Файлы автоматически попадают в
RAG-чат `project_docs`.

## Backend (Python)

| Файл | О чём |
|---|---|
| [python.md](python.md) | Python 3.11+, asyncio, типизация, виртуальные окружения |
| [fastapi.md](fastapi.md) | FastAPI: маршруты, зависимости, lifespan, middleware |
| [pydantic.md](pydantic.md) | Pydantic v2 и pydantic-settings |
| [sqlalchemy-async.md](sqlalchemy-async.md) | SQLAlchemy 2 async, сессии, транзакции |

## Данные и AI

| Файл | О чём |
|---|---|
| [postgresql-timescaledb.md](postgresql-timescaledb.md) | PostgreSQL, TimescaleDB, hypertables, агрегаты |
| [redis.md](redis.md) | Redis Pub/Sub и кэш |
| [chromadb.md](chromadb.md) | Векторная БД ChromaDB, коллекции, метаданные |
| [embeddings-rag.md](embeddings-rag.md) | Эмбеддинги, чанкинг, RAG-пайплайн |
| [gigachat.md](gigachat.md) | GigaChat API, SSL Минцифры, локальные LLM |
| [ml-anomaly-detection.md](ml-anomaly-detection.md) | Isolation Forest, scikit-learn |

## Инфраструктура

| Файл | О чём |
|---|---|
| [docker-compose.md](docker-compose.md) | Docker, Compose, тома, сети, healthcheck |
| [traefik.md](traefik.md) | Traefik, маршрутизация, nginx внутри фронтенда |
| [prometheus.md](prometheus.md) | Prometheus, типы метрик, PromQL |
| [grafana.md](grafana.md) | Grafana, datasources, sub-path |
| [loki-promtail.md](loki-promtail.md) | Loki, Promtail, метки из логов |

## Frontend

| Файл | О чём |
|---|---|
| [react.md](react.md) | React 19, хуки, TanStack Query, SSE |
| [typescript-vite.md](typescript-vite.md) | TypeScript, Vite, сборка SPA |

## Процессы

| Файл | О чём |
|---|---|
| [soc-security.md](soc-security.md) | SOC, SIEM, MITRE ATT&CK, типовые атаки |
| [git-ci-cd.md](git-ci-cd.md) | Git, GitHub Actions, pytest, ruff |

## Как связаны материалы

- **Python/FastAPI/Pydantic/SQLAlchemy** — основа API, Collector и Analyzer.
- **PostgreSQL/TimescaleDB/Redis/ChromaDB** — хранилища и транспорт.
- **GigaChat/эмбеддинги/RAG/Isolation Forest** — AI-контур.
- **Docker/Traefik/Prometheus/Grafana/Loki** — запуск и наблюдаемость.
- **React/TypeScript/Vite** — SPA.
- **SOC/MITRE** — предметная область; практические сценарии и история — в
  `docs/soc/` (`README.md`, `soc-history.md`, `monitoring-basics.md`,
  `incident-response.md`, `mitre-techniques.md`, `prometheus-guide.md`,
  `security-glossary.md`, `anomaly-detection.md`, `ssh-attacks.md`,
  `linux-logging.md`, `detection-engineering.md`, `threat-intelligence.md`,
  `ai-in-soc.md`).
