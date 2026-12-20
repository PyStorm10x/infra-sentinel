# Разработка Infra-Sentinel

## Установка

```bash
git clone <repo-url>
cd infra-sentinel
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -c "import infra_sentinel; print('OK')"
```

## Команды

```bash
# Линтинг + формат
ruff check .
ruff format .
ruff format --check .

# Тесты (137 тестов)
pytest -v --tb=short

# Docker Compose
docker compose -f deploy/docker-compose.yml up -d --build

# Локальный API
uvicorn infra_sentinel.api.main:app --reload --port 8000
# Swagger: http://localhost:8000/docs

# Фронтенд
cd frontend && npm ci && npm run dev
```

## Структура

```
infra_sentinel/
├── api/          # FastAPI: main.py, routers/, schemas.py, deps.py,
│                 # docs_index.py, local_llm.py
├── analyzer/     # ML + LLM: anomaly_detector.py, llm_agent.py,
│                 # embedder.py, main.py
├── collector/    # metrics.py, security_log.py, metrics_export.py, main.py
└── core/         # config.py, database.py, models.py, logging.py

scripts/
├── seed_demo.py                 # демо-данные
├── reindex_chroma.py            # инкрементальная/батчевая переиндексация
├── index_incidents.py           # делегирует в reindex_incidents(force=True)
└── migrate_incident_events.py   # raw_event_id → raw_event_ids

deploy/           # docker-compose.yml, Dockerfile.*, init-db.sql,
                  # prometheus.yml, loki/, promtail/, grafana/, certs/,
                  # entrypoint-ca.sh, deploy.sh
docs/             # документация, ADR, knowledge/, контент для SOC/RAG
frontend/         # React SPA (Vite + TS + CSS Modules)
tests/            # tests/api, tests/collector, tests/analyzer
```

## Линтинг

- Ruff: `select = ["E", "F", "W", "I", "N", "B", "A", "C4", "SIM", "UP"]`
- Игнор: `E501` (длина строки), `B008` (`Depends` в аргументах)
- Форматтер: `ruff format .`, line-length 100

## Тестирование

- `pytest -v --tb=short`, `asyncio_mode = auto`, `testpaths = ["tests"]`.
- Модули: `tests/api/`, `tests/collector/`, `tests/analyzer/`.
- `TestClient` вызывает API без Uvicorn, но не подменяет БД: для изолированных
  тестов подменяют `get_db_session` или `app.state` (embedder, local_llm).
- Внешние сервисы (ChromaDB, GigaChat, Redis) в unit-тестах мокируются;
  CI не поднимает сервисные контейнеры.

## Docker per service

- База: `python:3.11-slim` (API, Collector, Analyzer), `node:20-alpine` → `nginx:alpine` (frontend).
- System deps: `ca-certificates`, `gcc`, `libpq-dev`, `openssl`.
- CPU-only torch из `https://download.pytorch.org/whl/cpu`; `sentence-transformers` и `transformers` уже в образе.
- `api` и `analyzer` используют `ENTRYPOINT ["/usr/local/bin/entrypoint-ca.sh"]` — собирает `/tmp/ca-bundle.crt` из системных CA и `/certs/*.crt` ([ADR 020](adr/020-ca-bundle-ssl.md)).
- Healthcheck Collector/Analyzer — файл-маркер `/tmp/*-alive`, API — `urllib` на `/health`.

## CI/CD

Workflow [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)
([ADR 021](adr/021-ci-cd-docker-hub-deploy.md)):

1. `lint` — `ruff check` + `ruff format --check`.
2. `test` — `pip install -e ".[dev]"`, `pytest -v --tb=short`.
3. `docker-build` — матрица `api`, `collector`, `analyzer`, `frontend`, smoke-тесты.
4. `publish` — push в `main`: Docker Hub `pymstorm10x/infra-sentinel-<service>` (`latest` + `sha`).
5. `deploy` — SSH на сервер (`/opt/infra-sentinel`): `git pull --ff-only`, `compose pull`, `up -d --no-build`.
6. `notify` / `notify-failure` — уведомления в Telegram.

## Добавить зависимость

```bash
pip install "new-package>=x.y.z"
# Добавить в pyproject.toml [project] dependencies
```

Новые Python-пакеты для локальной LLM/эмбеддингов не требуются: `transformers`
и `torch` (CPU) уже приходят с `sentence-transformers`.

## Частые вопросы

**Hot-reload в Docker?**
Bind mount не перезапускает процесс. Для разработки используйте локальный
`uvicorn --reload` и Vite; для проверки образа — `docker compose ... up -d --build api`.

**Как обновить схему БД?**
Для существующей базы — идемпотентный скрипт в `scripts/` (например,
`python -m scripts.migrate_incident_events`) или SQL вручную после бэкапа.
Для новой базы — `deploy/init-db.sql` ([ADR 010](adr/010-sql-only-schema-no-migrations.md)).

**Как сменить провайдера эмбеддингов?**
`POST /api/v1/settings/embedding-provider` (`{"provider": "local"}`) или UI на `/about`.
Переиндексация ChromaDB запускается в фоне ([ADR 016](adr/016-batched-incremental-reindex.md)).

**Как сменить модель локальной LLM?**
`LOCAL_LLM_MODEL` в `.env` (например, `Qwen/Qwen2.5-1.5B-Instruct`) и перезапуск
контейнера `api`. Первый запрос скачает веса в volume `hf_cache`.

**Как добавить контент для RAG-чата?**
Добавьте markdown-файл в `docs/` (кроме `README*`). Файл попадёт в коллекцию
`project_docs` при следующем старте API (при изменении числа чанков коллекция
переиндексируется). Пишите по разделам `##`, объём 2–5 КБ.
