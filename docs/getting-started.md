# Infra-Sentinel: первый запуск и устройство проекта

Для первого знакомства достаточно открыть `/health`, затем `/docs` и сравнить
ответ `GET /api/v1/incidents` с таблицей на странице «Инциденты». Ниже — запуск
полного стека. Для работы с отдельными компонентами см.
[варианты локального запуска](infrastructure.md),
[путь запроса в FastAPI](services/api.md) и
[настройку интерфейса](../frontend/README.md).

---

## Что нужно знать перед началом

### Обязательные знания

| Тема | Почему важно | Где подтянуть |
|------|-------------|---------------|
| **Python 3.11+** | Основной язык проекта | [knowledge/python.md](knowledge/python.md) |
| **asyncio** | Все сервисы работают асинхронно | [knowledge/python.md](knowledge/python.md) |
| **Docker + Docker Compose** | Весь стек запускается в контейнерах | [knowledge/docker-compose.md](knowledge/docker-compose.md) |
| **REST API** | API-сервис — основная точка взаимодействия | [knowledge/fastapi.md](knowledge/fastapi.md) |
| **SQL + PostgreSQL** | TimescaleDB — расширение PostgreSQL | [knowledge/postgresql-timescaledb.md](knowledge/postgresql-timescaledb.md) |

### Полезно знать

| Тема | Зачем | Выжимка |
|------|-------|---------|
| **FastAPI** | Фреймворк для API-сервиса | [knowledge/fastapi.md](knowledge/fastapi.md) |
| **Pydantic v2** | Валидация данных, настройки | [knowledge/pydantic.md](knowledge/pydantic.md) |
| **SQLAlchemy 2.0** | ORM для работы с БД | [knowledge/sqlalchemy-async.md](knowledge/sqlalchemy-async.md) |
| **pytest + pytest-asyncio** | Тестирование | [knowledge/git-ci-cd.md](knowledge/git-ci-cd.md) |
| **Ruff** | Линтер и форматтер | [knowledge/git-ci-cd.md](knowledge/git-ci-cd.md) |
| **Isolation Forest** | ML-алгоритм для обнаружения аномалий | [knowledge/ml-anomaly-detection.md](knowledge/ml-anomaly-detection.md) |
| **RAG и эмбеддинги** | Поиск контекста для LLM | [knowledge/embeddings-rag.md](knowledge/embeddings-rag.md) |
| **SOC / MITRE ATT&CK** | Доменные понятия | [knowledge/soc-security.md](knowledge/soc-security.md) |

---

## Ключевые термины

| Термин | Описание |
|--------|----------|
| **Collector** | Собирает системные метрики (CPU, RAM, диск, сеть, load average) и парсит `/var/log/auth.log` |
| **Analyzer** | Ищет аномалии (Isolation Forest), агрегирует события, применяет правила `KNOWN_PATTERNS` и разбирает нестандартные события через LLM + RAG |
| **API** | REST-сервис на FastAPI: данные для SPA, SSE-лента, RAG-чат по документации, метрики Prometheus |
| **Embedder** | Провайдер эмбеддингов: GigaChat, локальный sentence-transformers или fallback-цепочка |
| **ChromaDB** | Векторное хранилище: `mitre_techniques`, `incidents`, `project_docs` |

---

## Пошаговый старт

### Шаг 1: Системные требования

- Docker + Docker Compose v2
- Python 3.11+ (если запуск без Docker)
- Node.js 20+ (для фронтенда)
- ~4 ГБ RAM (локальные модели эмбеддингов и LLM)

### Шаг 2: Клонирование и настройка

```bash
git clone <repo-url>
cd infra-sentinel
cp deploy/.env.example deploy/.env
```

### Шаг 3: Заполнение переменных окружения

Задайте собственные `ADMIN_API_KEY` и `SECRET_KEY`, а также
`SENTINEL_DOMAIN`, `TRAEFIK_NETWORK`, `TRAEFIK_ENTRYPOINT`,
`TRAEFIK_CERTRESOLVER` для сервера. Для локального запуска без Traefik
достаточно дефолтов. `GIGACHAT_AUTH_KEY` подключает облачную LLM,
`TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID` — уведомления. См.
[конфигурацию](configuration.md).

> **Аутентификация:** GET-эндпоинты публичны. `X-API-Key` нужен для
> POST-операций: записи метрик, подтверждения/ложного срабатывания/комментариев,
> массового подтверждения, симуляции и смены провайдера эмбеддингов.
> `POST /api/v1/incidents/search` и `POST /api/v1/docs/ask` — публичные.

### Шаг 4: Запуск

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps
```

На сервере за Traefik — `./deploy/deploy.sh` (см. [README](../README.md#запуск)).
Для наполнения демо-данными: `./deploy/deploy.sh --seed`.

### Шаг 5: Проверка работы

1. `https://<домен>/health` — ожидается `{"status": "healthy", ...}`.
2. `https://<домен>/api/v1/metrics?limit=3` — массив JSON (на пустой базе `[]`).
3. `https://<домен>/docs` — Swagger UI, `GET /api/v1/incidents`.
4. `https://<домен>/` — SPA: `/dashboard`, `/incidents`, `/metrics`, `/events`,
   `/health`, `/about`.
5. `https://<домен>/grafana/` — дашборды Prometheus и Loki.

Для локального запуска API вне контейнера см.
[настройку Python и адреса БД](infrastructure.md).

---

## Как устроена система

### Три сервиса

1. **API (FastAPI)** — точка входа для SPA и внешних клиентов; в lifespan
   создаёт embedder и запускает фоновую индексацию ChromaDB.
2. **Collector** — сбор метрик и security-событий, экспорт в Prometheus.
3. **Analyzer** — детекция аномалий, агрегация событий, pattern matching,
   LLM + RAG, Telegram.

### Поток данных

1. [Collector](services/collector.md) сохраняет `Metric` и `SecurityEvent` в PostgreSQL.
2. [Analyzer](services/analyzer.md) обучает Isolation Forest, создаёт `Anomaly`; события группируются по `event_type`, для известных типов срабатывают правила, для остальных — LLM + RAG MITRE.
3. Новый `Incident` публикуется в Redis Pub/Sub → SSE → SPA; HIGH/CRITICAL уходят в Telegram; инциденты пишутся JSON-строкой в лог (Promtail → Loki).
4. [FastAPI](services/api.md) читает данные по запросу; Grafana независимо отображает Prometheus и Loki.

---

## Работа с кодом

### Стиль кодирования

- Ruff: `select = ["E", "F", "W", "I", "N", "B", "A", "C4", "SIM", "UP"]`
- Игнор: `E501`, `B008`; форматтер `ruff format .`

### Тестирование

- `tests/api/`, `tests/collector/`, `tests/analyzer/`.
- Внешние сервисы мокируются; см. [development.md](development.md).

### Типизация

- Pydantic v2 для схем запросов/ответов и настроек.
- FastAPI генерирует OpenAPI-документацию из аннотаций.

---

## Основные команды

```bash
python -m pip install -e ".[dev]"
python -m pytest -v --tb=short
ruff check .
ruff format --check .
docker compose -f deploy/docker-compose.yml up -d --build
uvicorn infra_sentinel.api.main:app --reload --port 8000
```

---

## Типовые изменения проекта

### Добавить новый эндпоинт

1. Схема в `infra_sentinel/api/schemas.py`.
2. Маршрут в `infra_sentinel/api/routers/`.
3. При необходимости `dependencies=[Depends(verify_admin_key)]`.
4. Тест в `tests/api/`.

### Настроить сбор метрик

1. Метрика в `infra_sentinel/collector/metrics.py`.
2. Экспорт в `infra_sentinel/collector/metrics_export.py`.
3. Проверить оба канала ([collector.md](services/collector.md)).

### Добавить знание для RAG-чата

1. Создать `.md` в `docs/` (2–5 КБ, разделы `##`, на русском).
2. Перезапустить API — `index_docs` подхватит новый файл.

---

## Полезные ссылки

- [Структура проекта](architecture/overview.md)
- [Модели данных](data-model.md)
- [API-справочник](api/api-reference.md)
- [База знаний по стеку](knowledge/README.md)
- [ADR (архитектурные решения)](adr/README.md)
