# Инфраструктура: как запустить нужные части системы

[`deploy/docker-compose.yml`](../deploy/docker-compose.yml) описывает сервисы,
настройки, общую сеть и тома. Образ — собранная файловая система с программой
и зависимостями. Контейнер — запущенный экземпляр образа. Том хранит данные
отдельно от контейнера, поэтому пересборка API не удаляет историю измерений.

## Выбор режима

| Задача | Что запустить | Куда обращаться |
|---|---|---|
| Посмотреть маршруты, проверить валидацию | Только Uvicorn | `http://localhost:8000/docs` |
| Менять обработчики и читать данные | База в Compose, Uvicorn локально | `http://localhost:8000/api/v1/incidents` |
| Менять React | Любой работающий API и [Vite](../frontend/README.md) | `http://localhost:5173` |
| Проверить совместную работу | Полный Compose + Traefik | `https://<домен>/`, `/docs`, `/grafana/` |

## Локальный стенд

Команды из корня проекта. Нужны Docker с Compose v2 и свободные порты.
Создайте `deploy/.env` из шаблона, если своего файла ещё нет:
`Copy-Item deploy/.env.example deploy/.env` (PowerShell) или
`cp deploy/.env.example deploy/.env` (Bash). Замените демонстрационные
значения. Не коммитьте `.env`.

```bash
docker compose -f deploy/docker-compose.yml config --services
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.yml ps
docker compose -f deploy/docker-compose.yml logs --tail 50 api collector analyzer
```

Остановка без потери данных: `docker compose -f deploy/docker-compose.yml down`
(без `-v`). Для работы только с хранилищами:
`docker compose -f deploy/docker-compose.yml up -d db redis chromadb`.

На Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn infra_sentinel.api.main:app --reload --port 8000
```

## Сервисы и адреса

Внутри сети Compose сервисы находят друг друга по именам; `localhost` внутри
контейнера — сам контейнер.

| Сервис | Из контейнера | С хоста (если опубликовано) | Назначение |
|---|---|---|---|
| `db` (timescale/timescaledb:latest-pg16) | `db:5432` | `localhost:5432` | PostgreSQL + TimescaleDB |
| `redis` (redis:7-alpine) | `redis:6379` | `localhost:6379` | Pub/Sub |
| `chromadb` (chromadb/chroma:0.6.0) | `chromadb:8000` | `localhost:8001` | Векторное хранилище |
| `api` | `api:8000` | через Traefik | FastAPI + `/metrics` |
| `collector` | `collector:9109/metrics` | `localhost:9109/metrics` | Сбор метрик и логов |
| `analyzer` | — | — | ML + LLM, без HTTP |
| `prometheus` | `prometheus:9090` | внутренний | Сбор метрик |
| `node-exporter` | `node-exporter:9100` | внутренний | Метрики хоста |
| `loki` | `loki:3100` | внутренний | Логи |
| `promtail` | — | — | Доставка логов в Loki |
| `grafana` | `grafana:3000` | через Traefik `/grafana/` | Дашборды |
| `frontend` | `frontend:80` | через Traefik `/` | React SPA |
| `pgadmin` | `pgadmin:80` | профиль `debug` | Управление БД |

`[Настройки Python](../infra_sentinel/core/config.py)` читают `.env` из рабочего
каталога. В Compose `env_file` передаёт значения процессу, а `environment`
переопределяет адреса внутри сети (`DATABASE_URL`, `CHROMA_HOST=chromadb`,
`PROMETHEUS_URL`, `LOKI_URL`, `REQUESTS_CA_BUNDLE`, `SSL_CERT_FILE`,
`ANONYMIZED_TELEMETRY=False`).

## Traefik и nginx

- **Traefik** — единая точка входа (`external` сеть `${TRAEFIK_NETWORK:-web}`):
  - `sentinel-api`: Host + PathPrefix `/api`, middleware `stripPrefix /api` → `api:8000`;
  - `sentinel-docs`: `/docs`, `/redoc`, `/openapi.json`, `/metrics`, `/health` → `api:8000`;
  - `sentinel-web`: Host → `frontend:80`;
  - `sentinel-grafana`: PathPrefix `/grafana` → `grafana:3000` (без `stripPrefix`,
    Grafana работает с `GF_SERVER_SERVE_FROM_SUB_PATH=true`).
- Middleware `_restore_api_prefix` в API восстанавливает `/api` для путей
  `/v1/...`, если запрос пришёл в обход `stripPrefix`.
- **nginx внутри frontend** (`frontend/nginx.conf`): отдаёт статику SPA
  (`try_files ... /index.html`), проксирует `/api/` и `/health` на `api:8000`.
  Ключ `X-API-Key` nginx не подставляет — его передаёт клиент (Axios-интерцептор
  из `localStorage`) или прокси Vite в dev-режиме.

## Где создаются таблицы

[`deploy/init-db.sql`](../deploy/init-db.sql) монтируется в
`/docker-entrypoint-initdb.d/`. Скрипт выполняется только при подготовке
**пустого** каталога данных. Изменение файла и перезапуск существующей БД не
применяют новую схему. Для существующей базы используйте идемпотентные
скрипты `scripts/migrate_*.py` или SQL вручную после бэкапа. См.
[ADR 010](adr/010-sql-only-schema-no-migrations.md).

При добавлении поля сопоставьте SQL, [ORM-модели](../infra_sentinel/core/models.py),
[схемы API](../infra_sentinel/api/schemas.py) и [типы интерфейса](../frontend/src/services/api.ts).

## Тома

| Том | Что хранит |
|---|---|
| `tsdb_data` | PostgreSQL |
| `redis_data` | Redis |
| `chroma_data` | ChromaDB |
| `prometheus_data` | TSDB Prometheus (retention 24h) |
| `loki_data` | Логи Loki |
| `grafana_data` | Конфигурация Grafana |
| `promtail_positions` | Позиции чтения логов |
| `hf_cache` | Кэш HuggingFace (модели эмбеддингов и локальной LLM) |

## SSL-сертификаты

Сертификаты Минцифры лежат в `deploy/certs/` и монтируются в `/certs`
контейнеров `api` и `analyzer` read-only. `deploy/entrypoint-ca.sh` при старте
собирает `/tmp/ca-bundle.crt` из системных CA и `/certs/*.crt`;
`REQUESTS_CA_BUNDLE` и `SSL_CERT_FILE` указывают на бандл. Подробности —
[ADR 020](adr/020-ca-bundle-ssl.md).

## Что проверяет каждый адрес

| Адрес | Что должно произойти | Чего это ещё не доказывает |
|---|---|---|
| `/health` | Процесс API отдаёт JSON | Что доступна база |
| `/api/v1/status` | Статусы БД, Redis, ChromaDB, LLM, Telegram | Что данные свежие |
| `/api/v1/metrics?limit=1` | API читает БД | Что запись свежая |
| `/api/v1/metrics/latest/cpu.percent` | Последний замер или `null` | Регулярность сбора |
| `/metrics` | Метрики HTTP-сервиса API | Что работает Collector |
| `collector:9109/metrics` | Метрики Collector | Что все фоновые задачи живы |
| `/api/v1/incidents` | Инциденты из БД | Что доставлены уведомления |
| `/grafana/` | Дашборды Prometheus/Loki | Что SPA получает данные |

Prometheus периодически запрашивает числовые показатели (`deploy/prometheus.yml`:
jobs `infra-sentinel-api`, `infra-sentinel-collector`, `node-exporter`, интервал 10–15 с).
Promtail читает логи контейнеров через Docker API и отправляет в Loki; из
JSON-строки инцидента извлекаются метки `severity`, `incident_type`, `status`.
Grafana провижинит datasources `Prometheus` и `Loki`.

В `collector/main.py` и `analyzer/main.py` отдельная корутина обновляет
файл-маркер `/tmp/*-alive`. `asyncio.gather(..., return_exceptions=True)` не
перезапускает завершившуюся задачу — проверяйте не только статус контейнера,
но и свежесть данных и журнал процесса.

## CI/CD и деплой

- GitHub Actions (`.github/workflows/ci.yml`): lint → test → docker-build
  (api/collector/analyzer/frontend) → publish в Docker Hub (`latest` + `sha`) →
  SSH-деплой в `/opt/infra-sentinel` (`git pull --ff-only`, `compose pull`,
  `up -d --no-build`) → Telegram-уведомления. См.
  [ADR 021](adr/021-ci-cd-docker-hub-deploy.md).
- `./deploy/deploy.sh [--seed]` — локальный/серверный запуск с проверкой
  `SENTINEL_DOMAIN`, сети Traefik и healthcheck до 90 секунд.
- Профиль `debug` включает `pgadmin` (`docker compose --profile debug up -d pgadmin`).
