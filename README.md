# 🛡️ Infra-Sentinel

> Мониторинг инфраструктуры и AI-анализ инцидентов безопасности. Разворачивается за существующим Traefik.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?logo=docker&logoColor=white)
![Эффективность](https://img.shields.io/badge/GigaChat_расход-~150k_токенов/сутки-10b981)
![License](https://img.shields.io/badge/License-MIT-green)

**Live demo:** https://infrasentineldev.duckdns.org/

Infra-Sentinel собирает метрики хостов и security-события, находит аномалии через
Isolation Forest, агрегирует серии однотипных событий, разбирает инциденты
детерминированными правилами и GigaChat с контекстом MITRE ATT&CK (или локальной
LLM), уведомляет дежурного через Telegram и отдаёт React SPA, Swagger UI, Grafana,
Prometheus и Loki через единую точку входа Traefik.

## Оглавление

- [Скриншоты](#скриншоты)
- [Что умеет](#что-умеет)
- [Архитектура](#архитектура)
- [Tech stack](#tech-stack)
- [Сервисы](#сервисы)
- [Запуск](#запуск)
  - [A. Локально: инфраструктура в Docker, API и SPA на хосте](#a-локально-инфраструктура-в-docker-api-и-spa-на-хосте)
  - [B. Локально: полный стек без Traefik](#b-локально-полный-стек-без-traefik)
  - [C. Сервер: деплой за существующим Traefik](#c-сервер-деплой-за-существующим-traefik)
- [Демо-данные](#демо-данные)
- [Модель доступа](#модель-доступа)
- [Killer features](#killer-features)
- [Разработка](#разработка)
- [Документация](#документация)
- [Лицензия](#лицензия)

## Скриншоты

![Dashboard](docs/screenshots/dashboard.png)

![Incidents](docs/screenshots/incidents.png)

![System Health](docs/screenshots/health.png)


## Что умеет

- **ML-детекция аномалий** — Isolation Forest помечает выбросы CPU, памяти,
  диска и сети и превращает их в записи `Anomaly`.
- **Гибридный разбор инцидентов** — известные типы событий (`ssh_failed_login`,
  `sudo_command` и др.) обрабатываются детерминированными правилами
  `KNOWN_PATTERNS` без вызова LLM (~70–80% экономии токенов); серии однотипных
  WARNING-событий агрегируются с адаптивным окном (5/15/30/60 мин) в один
  инцидент с массивом `raw_event_ids`. Нестандартные события и аномалии
  разбирает GigaChat-2; при недоступности LLM инцидент создаётся с
  `llm_fallback=true` (graceful degradation).
- **MITRE ATT&CK** — каждый инцидент привязан к технике и тактике; UI
  диплинкует на `attack.mitre.org`.
- **Telegram-алерты** — HIGH и CRITICAL инциденты уходят в чат. Если бот не
  настроен — доставка корректно пропускается.
- **Эмбеддинги: локальные и облачные** — `intfloat/multilingual-e5-large` на
  CPU, GigaChat с локальным fallback или переключение провайдера в рантайме
  через `/about` / `POST /api/v1/settings/embedding-provider` с фоновой
  переиндексацией ChromaDB.
- **RAG-поиск** — ChromaDB хранит эмбеддинги инцидентов, техники MITRE и
  документацию проекта (`project_docs`); работает семантический поиск и
  RAG-чат по документации на `/about` (GigaChat или локальная Qwen2.5-0.5B).
- **Live SSE-лента** — новые инциденты публикуются через Redis Pub/Sub и
  стримятся в браузер через Server-Sent Events, без polling.
- **Наблюдаемость** — Prometheus-метрики API, Collector и node-exporter,
  Loki + Promtail для логов, Grafana с провижинингом datasources.

## Архитектура

```mermaid
flowchart LR
    U[Browser] --> T[Traefik :80/:443]
    T -->|Host rule| FE[Frontend SPA :80]
    T -->|/api stripPrefix| API[FastAPI :8000]
    T -->|/docs /redoc /openapi.json /metrics /health| API
    T -->|/grafana| G[Grafana :3000]

    API --> DB[(PostgreSQL + TimescaleDB)]
    API --> R[(Redis)]
    API --> C[(ChromaDB)]
    API --> LLM[GigaChat API]
    API --> LOC[LocalLLM Qwen2.5-0.5B]
    API --> EMB[Embedder: GigaChat / Local e5 / Fallback]

    COL[Collector] --> DB
    AN[Analyzer] --> DB
    AN --> C
    AN --> EMB
    AN --> LLM
    AN -->|sentinel.incidents.new| R
    AN --> TG[Telegram Bot API]

    DB --> API
    PR[Prometheus] --> COL
    PR --> NE[node-exporter]
    PR --> API
    LO[Loki] --> PT[Promtail]
    G --> PR
    G --> LO
```

Все сервисы проекта сидят на внутренней сети `sentinel-net`; порты публикует
только Traefik. Traefik срезает `/api` перед проксированием в FastAPI;
Grafana работает с `GF_SERVER_SERVE_FROM_SUB_PATH=true` под `/grafana/`.

## Tech stack

| Слой | Технология | Назначение |
|---|---|---|
| Backend | FastAPI, SQLAlchemy 2 async, Pydantic v2 | REST API, SSE, валидация |
| База | PostgreSQL + TimescaleDB | Метрики, события, инциденты |
| Кэш / шина | Redis 7 | Pub/Sub для live-инцидентов и событий |
| AI | GigaChat API, Qwen2.5-0.5B (локально), sentence-transformers | Анализ инцидентов, эмбеддинги, RAG-чат |
| ML | scikit-learn (Isolation Forest) | Детекция аномалий |
| Vector store | ChromaDB | MITRE RAG, семантический поиск, документация |
| Frontend | React 19, Vite, TypeScript, TanStack Query | SPA-дашборд |
| Графики | Recharts | CPU / memory / severity / events |
| Наблюдаемость | Prometheus, Loki, Promtail, Grafana | Метрики и логи |
| Edge | Traefik (external network) | TLS, маршрутизация, единая точка входа |
| Контейнеры | Docker Compose | Локальный и серверный деплой |

## Сервисы

| Сервис | Внутренний порт | Публикация |
|---|---|---|
| frontend | 80 | via Traefik `/` |
| api | 8000 | via Traefik `/api`, `/docs`, `/health`, `/metrics` |
| grafana | 3000 | via Traefik `/grafana/` |
| collector | 9109 | внутренний scrape Prometheus |
| node-exporter | 9100 | внутренний scrape Prometheus |
| prometheus | 9090 | внутренний |
| loki | 3100 | внутренний |
| chromadb | 8000 | внутренний |
| postgres | 5432 | внутренний |
| redis | 6379 | внутренний |
| pgadmin | 80 | только профиль `--profile debug` |

В `api` и `analyzer` монтируются сертификаты Минцифры (`/certs`), а
`deploy/entrypoint-ca.sh` собирает объединённый CA-бандл `/tmp/ca-bundle.crt`
для GigaChat и HuggingFace. Модели кэшируются в volume `hf_cache`.

## Запуск

Есть три сценария. Выбирайте по задаче — они независимы.

### A. Локально: инфраструктура в Docker, API и SPA на хосте

Подходит, когда вы **меняете код** (`infra_sentinel/*.py` или `frontend/src/*`):
инфраструктура крутится в контейнерах, API и Vite запускаются на хосте для
hot-reload.

**Что нужно:** Docker Engine с Compose v2, Python 3.11+, Node.js 20+.

```bash
git clone <repo-url>
cd infra-sentinel

# 1. Поднять только хранилища (БД, Redis, ChromaDB).
docker compose -f deploy/docker-compose.yml up -d db redis chromadb

# 2. Поставить Python-зависимости в venv и запустить API локально.
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\activate
pip install -e ".[dev]"
export DATABASE_URL="postgresql+asyncpg://sentinel:sentinel_pass@localhost:5432/sentinel"
export REDIS_URL="redis://localhost:6379/0"
export CHROMA_HOST=localhost CHROMA_PORT=8000
uvicorn infra_sentinel.api.main:app --reload --port 8000
#    API:     http://localhost:8000/docs
#    health:  http://localhost:8000/health

# 3. В новом терминале — фронтенд (hot-reload).
cd frontend
npm install
npm run dev
#    SPA:     http://localhost:5173
#    Vite проксирует /api → http://localhost:8000 (см. vite.config.ts).
```

> **Почему нужен `DATABASE_URL` с `localhost`, а не `db`?** Внутри
> compose-сети имя `db` резолвится только между контейнерами. С хоста
> используйте `localhost:5432`. Значение `db` из `.env` не подойдёт.

На чистой базе списки инцидентов и метрик будут пустыми — это нормально.
Наполните их демо-данными: `python -m scripts.seed_demo` (см. раздел
[Демо-данные](#демо-данные)).

### B. Локально: полный стек без Traefik

Подходит, когда вы **проверяете всё вместе** — маршрутизацию, Grafana,
Promtail, интеграцию сервисов — но не хотите трогать Traefik.

**Что нужно:** Docker Engine с Compose v2.

```bash
git clone <repo-url>
cd infra-sentinel

# 1. Заполнить env (можно взять дефолты — они рабочие для local).
cp deploy/.env.example deploy/.env

# 2. Поднять всё, КРОМЕ traefik-override (без внешней сети и TLS).
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build

# 3. Проверить, что поднялось.
docker compose -f deploy/docker-compose.yml ps
```

Напрямую сервисы на хост **не публикуются** — так задумано (ADR-013).
Есть два способа достучаться:

**Способ 1 — SSH-туннель (без правок compose):**

```bash
# API
ssh -L 8000:api:8000 user@localhost  # нет, локально проще так:
docker compose -f deploy/docker-compose.yml exec api \
  python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read())"

# Frontend — пробросить порт временно:
docker compose -f deploy/docker-compose.yml port frontend 80   # покажет 0.0.0.0:xxxxx если был expose→ports
```

**Способ 2 — локальный override-файл `deploy/docker-compose.local.yml`:**

```yaml
# Временно, только для локальной отладки. НЕ коммитить в prod-ветку.
services:
  frontend:
    ports: ["8080:80"]
  api:
    ports: ["8000:8000"]
  grafana:
    ports: ["3000:3000"]
```

```bash
docker compose -f deploy/docker-compose.yml \
               -f deploy/docker-compose.local.yml up -d --build
# SPA:     http://localhost:8080
# Swagger: http://localhost:8000/docs
# Grafana: http://localhost:3000   (пароль — GRAFANA_ADMIN_PASSWORD из .env)
```

**Остановка без потери данных:** `docker compose -f deploy/docker-compose.yml down`
(без `-v` — иначе удалятся тома).

### C. Сервер: деплой за существующим Traefik

Подходит, когда вы **выкладываете работающий сайт** на домен.

**Что нужно:**
- Linux-сервер с Docker Engine и Compose v2.
- **Уже работающий Traefik** в Docker-сети (обычно называется `traefik`),
  с настроенным entrypoint (обычно `websecure`) и certresolver'ом (обычно `le`).
- DNS-запись `A`/`AAAA`, указывающая `sentinel.<domain>` на этот сервер.

```bash
git clone <repo-url>
cd infra-sentinel

# 1. Заполнить окружение. Секреты ОБЯЗАТЕЛЬНО сменить.
cp deploy/.env.example deploy/.env
$EDITOR deploy/.env
```

Минимум, что нужно указать в `deploy/.env`:

| Переменная | Пример | Зачем |
|---|---|---|
| `SENTINEL_DOMAIN` | `sentinel.example.com` | Host-правило Traefik |
| `TRAEFIK_NETWORK` | `traefik` | Docker-сеть, в которой живёт Traefik |
| `TRAEFIK_ENTRYPOINT` | `websecure` | entrypoint для HTTPS |
| `TRAEFIK_CERTRESOLVER` | `le` | имя certresolver'а в Traefik static-config |
| `ADMIN_API_KEY` | `случайная-строка-32+-символов` | `X-API-Key` на мутации |
| `SECRET_KEY` | `другая-случайная-строка` | подпись |
| `GRAFANA_ADMIN_USER` | `admin` | логин в Grafana |
| `GRAFANA_ADMIN_PASSWORD` | `надёжный-пароль` | пароль в Grafana |

Опционально:

| Переменная | По умолчанию | Что даёт |
|---|---|---|
| `GIGACHAT_AUTH_KEY` | (пусто) | включает LLM-анализ; без него инциденты идут с `llm_fallback=true` |
| `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` | (пусто) | уведомления HIGH/CRITICAL в Telegram |
| `DEMO_MODE` | `false` | `true` включает кнопку «Симулировать инцидент» и demo-баннер |

Если не знаете значения `TRAEFIK_*` — подсказка:

```bash
docker network ls | grep -i traefik              # → TRAEFIK_NETWORK
docker inspect <traefik-container> | grep -A5 entryPoints
# или откройте static-config Traefik (обычно /etc/traefik/traefik.yml)
#   entryPoints: websecure:    → TRAEFIK_ENTRYPOINT=websecure
#   certificatesResolvers: le: → TRAEFIK_CERTRESOLVER=le
```

Дальше — одна команда:

```bash
chmod +x deploy/deploy.sh
./deploy/deploy.sh
```

Что делает скрипт:

1. Валидирует `deploy/.env` (`SENTINEL_DOMAIN` задан, файл существует).
2. Проверяет, что Docker-сеть `$TRAEFIK_NETWORK` существует.
3. `docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build`.
4. В retry-loop до 90 секунд ждёт `https://$SENTINEL_DOMAIN/health`.
5. Печатает ссылки: SPA, Swagger, Grafana.

Если всё зелёное:

```text
https://sentinel.<domain>/          React SPA
https://sentinel.<domain>/docs      Swagger UI
https://sentinel.<domain>/grafana/  Grafana
```

**Первый деплой с демо-данными** (для портфолио / показа):

```bash
./deploy/deploy.sh --seed
```

Флаг `--seed` дополнительно запускает `scripts/seed_demo.py` (24 часа
синтетических метрик, 25 security-событий, 8 инцидентов) и
`scripts/index_incidents.py` (загрузка эмбеддингов в ChromaDB для RAG-поиска).

**Повторный деплой / обновление кода:**

```bash
git pull
./deploy/deploy.sh --seed    # или без --seed, если данные уже есть
```

**Остановка:**

```bash
docker compose -f deploy/docker-compose.yml \
               -f deploy/docker-compose.traefik.yml down
# без -v: тома с данными сохранятся
```

#### Диагностика при проблемах

| Симптом | Что проверить |
|---|---|
| `Traefik network 'traefik' not found` | `docker network ls` — задайте реальное имя в `TRAEFIK_NETWORK` |
| `Health check failed after 90s` | `docker compose -f deploy/docker-compose.yml logs --tail 100 api` |
| Сайт открывается, но `/api/` даёт 404 | `docker inspect infra-sentinel-frontend \| grep traefik.http.routers` — лейблы на месте? Traefik видит контейнер (`docker logs traefik \| tail`) |
| `/api/` даёт 502 | Traefik не может достучаться до `api:8000`; проверьте, что контейнер `frontend` и `api` в одной сети `sentinel-net`, и что оба подключены к `traefik` (только `frontend` и `grafana` — это ОК) |
| Grafana редиректит в цикл | `GF_SERVER_SERVE_FROM_SUB_PATH=true` в compose + Traefik **не** должен делать `stripPrefix=/grafana`. Проверьте `deploy/docker-compose.traefik.yml`: у `sentinel-grafana` нет middleware |
| SSE не обновляет ленту | В `deploy/docker-compose.traefik.yml` у роутера `sentinel-api` не должно быть `compress` или `buffering` — только `stripPrefix` |

## Демо-данные

Загрузить 24 часа синтетических метрик, security-событий, аномалий и
инцидентов, затем проиндексировать их в ChromaDB:

```bash
./deploy/deploy.sh --seed
# или, если стек уже поднят:
docker compose -f deploy/docker-compose.yml exec -T api python -m scripts.seed_demo
docker compose -f deploy/docker-compose.yml exec -T api python -m scripts.index_incidents
```

Сид идемпотентен (проверка по `timestamp + metric_name + host`) и работает
только через ORM, без сырого SQL. При обычном старте API документация `docs/`
индексируется в `project_docs` автоматически; инциденты — инкрементально через
`scripts/reindex_chroma.py`.

## Модель доступа

Публичное чтение открыто, мутации требуют `X-API-Key`
(см. [ADR-012](docs/adr/012-access-model.md)).

| Метод | Эндпоинты | API-ключ |
|---|---|---|
| GET | `/health`, `/api/v1/status`, `/api/v1/metrics`, `/api/v1/metrics/aggregate`, `/api/v1/metrics/latest/{metric_name}`, `/api/v1/anomalies`, `/api/v1/security/events`, `/api/v1/security/events/stats/summary`, `/api/v1/incidents`, `/api/v1/incidents/{id}`, `/api/v1/incidents/{id}/comments`, `/api/v1/incidents/export.csv`, `/api/v1/incidents/stream`, `/api/v1/settings/embedding-provider` | нет |
| POST | `/api/v1/incidents/search`, `/api/v1/docs/ask` | нет |
| POST | `/api/v1/metrics`, `/api/v1/incidents/{id}/acknowledge`, `/api/v1/incidents/{id}/false-positive`, `/api/v1/incidents/bulk-acknowledge`, `/api/v1/incidents/{id}/comments`, `/api/v1/incidents/simulate`, `/api/v1/settings/embedding-provider` | `X-API-Key` |

```bash
curl -X POST \
  -H "X-API-Key: $ADMIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"acknowledged_by":"admin"}' \
  "https://sentinel.<domain>/api/v1/incidents/1/acknowledge"
```

## Killer features

1. `GET /api/v1/status` — статус БД, Redis, ChromaDB, LLM, Telegram и
   свежесть данных для страницы `/health`.
2. `GET /api/v1/incidents/stream` — SSE-поток на Redis Pub/Sub
   (`sentinel.incidents.new`).
3. `POST /api/v1/incidents/{id}/false-positive` — пометить ложное срабатывание
   с метаданными подтверждения.
4. `POST /api/v1/incidents/bulk-acknowledge` — массовое подтверждение.
5. `POST/GET /api/v1/incidents/{id}/comments` — тред комментариев к инциденту.
6. `POST /api/v1/incidents/simulate` — создать синтетическое событие и
   всплеск CPU, чтобы analyzer через несколько секунд сделал инцидент.
7. `GET /api/v1/incidents/export.csv` — потоковый CSV с теми же фильтрами,
   что у списка инцидентов.
8. `POST /api/v1/incidents/search` — семантический поиск по инцидентам через
   ChromaDB + опциональный ответ GigaChat.
9. `POST /api/v1/docs/ask` и `/about` — RAG-чат по документации с двумя
   движками: GigaChat-2 и локальная Qwen2.5-0.5B на CPU.
10. `GET/POST /api/v1/settings/embedding-provider` — переключение провайдера
    эмбеддингов с фоновой переиндексацией ChromaDB.
11. `GET /api/v1/metrics/aggregate` — агрегация метрик по `time_bucket` для
    графиков Dashboard.
12. `GET /api/v1/anomalies` — список аномалий Isolation Forest.

## Разработка

```bash
pip install -e ".[dev]"
pytest
ruff check .
ruff format --check .
uvicorn infra_sentinel.api.main:app --reload --port 8000

cd frontend
npm install
npm run dev
```

Подробнее о SPA, токенах темы и гейте API-ключа — в
[frontend/README.md](frontend/README.md).

## Документация

- [Быстрый старт](docs/getting-started.md)
- [Обзор архитектуры](docs/architecture/overview.md)
- [Модель данных](docs/data-model.md)
- [API reference](docs/api/api-reference.md)
- [Возможности платформы](docs/features.md)
- [Конфигурация](docs/configuration.md)
- [База знаний по стеку](docs/knowledge/README.md)
- [Контент для SOC: история, мониторинг, инциденты, MITRE, SSH](docs/soc/README.md)
- [Индекс ADR](docs/adr/README.md)
- [Индекс документации для разработчика](docs/INDEX.md)

## Лицензия

[MIT](LICENSE)