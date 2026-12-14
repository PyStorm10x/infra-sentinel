# Руководство для junior-разработчика Infra-Sentinel

> **Цель этого документа:** помочь новому разработчику быстро войти в проект, понять его структуру, запустить локально и начать вносить вклад.

---

## Что нужно знать перед началом

### Обязательные знания

| Тема | Почему важно | Где подтянуть |
|------|-------------|---------------|
| **Python 3.11+** | Основной язык проекта | [docs.python.org](https://docs.python.org/3/) |
| **asyncio** | Все сервисы работают асинхронно | [Real Python asyncio](https://realpython.com/async-io-python/) |
| **Docker + Docker Compose** | Весь стек запускается в контейнерах | [Docker docs](https://docs.docker.com/) |
| **REST API** | API-сервис — основная точка взаимодействия | [MDN REST](https://developer.mozilla.org/en-US/docs/Glossary/REST) |
| **SQL + PostgreSQL** | TimescaleDB — расширение PostgreSQL | [PostgreSQL tutorial](https://www.postgresql.org/docs/current/tutorial.html) |

### Полезно знать

| Тема | Зачем |
|------|-------|
| **FastAPI** | Фреймворк для API-сервиса |
| **SQLAlchemy 2.0** | ORM для работы с БД |
| **Pydantic v2** | Валидация данных, схемы |
| **pytest + pytest-asyncio** | Фреймворк тестирования |
| **Ruff** | Линтер и форматирователь |
| **Isolation Forest** | ML-алгоритм для обнаружения аномалий |
| **RAG (Retrieval-Augmented Generation)** | Подход к анализу инцидентов с LLM |

---

## Ключевые термины

| Термин | Описание |
|--------|----------|
| **Collector** | Сервис, который собирает системные метрики (CPU, RAM, диск, сеть, load average) и парсит логи безопасности (`/var/log/auth.log`) |
| **Analyzer** | Сервис, который ищет аномалии через ML (Isolation Forest) и анализирует инциденты через LLM (GigaChat) с RAG-поиском по MITRE ATT&CK |
| **API** | REST-сервис на FastAPI — точка доступа ко всей системе, возвращает данные в JSON |

---

## Пошаговый старт

### Шаг 1: Системные требования

- Docker + Docker Compose
- Python 3.11+ (если запуск без Docker)

### Шаг 2: Клонирование и настройка

```bash
git clone <repo-url>
cd infra-sentinel
cp .env.example .env
```

### Шаг 3: Заполнение переменных окружения в .env

Обязательные переменные:
- `ADMIN_API_KEY` — ключ администратора для API мутаций
- `GIGACHAT_AUTH_KEY` — ключ авторизации в GigaChat API
- `TELEGRAM_BOT_TOKEN` — токен от @BotFather
- `TELEGRAM_CHAT_ID` — ваш Chat ID

Доп. переменные можно оставить по умолчанию.

> **Важно по аутентификации:** Не все эндпоинты требуют API ключа. GET-эндпоинты являются публичными и доступны без ключа:
> - `GET /health` — проверка работоспособности
> - `GET /api/v1/metrics` — чтение метрик для дашбордов (Prometheus scrape)
> - `GET /api/v1/security/events` — чтение событий безопасности
> - `GET /api/v1/incidents` — список инцидентов

Ключ X-API-Key требуется только для WRITE-операций:
- `POST /api/v1/metrics` — добавление метрики
- `POST /api/v1/incidents/{id}/acknowledge` — подтверждение инцидента

### Шаг 3: Запуск через Docker (рекомендуется)

```bash
docker compose -f deploy/docker-compose.yml up -d --build
```

### Шаг 4: Проверка работы

```bash
# Health check (без ключа)
curl http://localhost/health
# -> {"status": "healthy", "version": "0.1.0", "environment": "development"}

# Метрики (без ключа)
curl http://localhost/api/v1/metrics

# События (без ключа)
curl http://localhost/api/v1/security/events

# Подтверждение инцидента (С КЛЮЧЕМ)
curl -X POST -H "X-API-Key: $ADMIN_API_KEY" \
     -d "acknowledged_by=admin" \
     http://localhost/api/v1/incidents/1/acknowledge
```

### Шаг 4: Локальный запуск без Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e "[dev]"
uvicorn infra_sentinel.api.main:app --reload --port 8000
# Docs: http://localhost:8000/docs
```

---

## Как устроена система

### Три сервиса

1. **API Сервис (FastAPI)** — точка входа для всех взаимодействий с системой
2. **Collector** — сбор метрик и безопасных логов
3. **Analyzer** — ML-детекция аномалий и LLM-анализ инцидентов

### Поток данных

1. **Сбор метрик:** Collector каждые 10s собирает метрики psutil → PostgreSQL
2. **Парсинг логов:** Collector парсит auth.log → PostgreSQL (security_events)
3. **ML-детекция:** Analyzer каждые 5min проверяет аномалии → incidents table
4. **LLM анализ:** При новом инциденте/аномалии → GigaChat + RAG → анализ + incident record
5. **Алертинг:** При severity HIGH/CRITICAL → Telegram бот
6. **Визуализация:** Grafana читает Prometheus + Loki → дашборды

### Зависимости между сервисами

- Collector → db (PostgreSQL), redis (Redis)
- Analyzer → db, redis, chromadb
- API → db, redis

### Зависимости между сервисами

- Collector → db (PostgreSQL), redis (Redis)
- Analyzer → db, redis, chromadb
- API → db, redis
- Grafana → prometheus, loki

---

## Работа с кодом

### Стиль кодирования

- Ruff: `select = ["E", "F", "W", "I", "N", "B", "A", "C4", "SIM", "UP"]`
- Игнор: `E501` (длина строки), `B008` (Depends в аргументах)
- Форматтер: `ruff format .`

### Тестирование

- Все тесты мокают сессии БД
- `pytest -v --tb=short`
- Модули: `tests/api/`, `tests/collector/`, `tests/analyzer/`

### Типизация

- Используется Pydantic v2 для схем запросов и ответов
- FastAPI автоматически генерирует документацию на основе аннотаций

---

## Основные команды

```bash
# Установка зависимостей
pip install -e "[dev]"

# Запуск тестов (84 теста)
pytest

# Линтинг и форматирование
ruff check .
ruff format --check .

# Docker Compose
docker compose -f deploy/docker-compose.yml up -d --build

# Локальный запуск API
uvicorn infra_sentinel.api.main:app --reload --port 8000
```

---

## Типичные задачи для junior-разработчика

### Добавить новый эндпоинт

1. Создать схему в `infra_sentinel/api/schemas.py`
2. Добавить маршрут в соответствующий роутер (`infra_sentinel/api/routers/`)
3. Добавить зависимость аутентификации при необходимости (используйте `verify_admin_key`)
4. Добавить тест в `tests/api/`

### Настроить сбор метрик

1. Добавить метрику в `infra_sentinel/collector/metrics.py`
2. Обновить экспорт в `infra_sentinel/collector/main.py`
3. Пересобрать Docker-образ

---

## Полезные ссылки

- [Структура проекта](docs/architecture/overview.md)
- [Модели данных](docs/data-model.md)
- [API-справочник](docs/api/api-reference.md)
- [ADR (Architecture Decision Records)](docs/adr/README.md)
- Grafana → prometheus, loki