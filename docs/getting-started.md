# Infra-Sentinel: первый запуск и устройство проекта

Для первого знакомства достаточно открыть `/health`, затем `/docs` и сравнить ответ `GET /api/v1/incidents` с таблицей на странице «Инциденты». Ниже — запуск полного стека. Для работы с отдельными компонентами см. [варианты локального запуска](infrastructure.md), [путь запроса в FastAPI](services/api.md) и [настройку интерфейса](../frontend/README.md).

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

Задайте собственные пароли и `ADMIN_API_KEY` для операций записи. Для проверки чтения API внешние сервисы не нужны. `GIGACHAT_AUTH_KEY` подключает модель, а `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID` нужны для уведомлений. См. [конфигурацию](configuration.md).

> **Важно по аутентификации:** Не все эндпоинты требуют API ключа. GET-эндпоинты являются публичными и доступны без ключа:
> - `GET /health` — проверка работоспособности
> - `GET /api/v1/metrics` — чтение метрик из базы для интерфейса (для Prometheus используется `/metrics`)
> - `GET /api/v1/security/events` — чтение событий безопасности
> - `GET /api/v1/incidents` — список инцидентов

Ключ X-API-Key требуется только для WRITE-операций:
- `POST /api/v1/metrics` — добавление метрики
- `POST /api/v1/incidents/{id}/acknowledge` — подтверждение инцидента

### Шаг 4: Запуск через Docker

```bash
docker compose -f deploy/docker-compose.yml up -d --build
docker compose -f deploy/docker-compose.yml ps
```

### Шаг 5: Проверка работы

Откройте в браузере:

1. [Статус API](http://localhost/health) — ожидается `status: healthy`. Это ещё не проверка базы.
2. [Последние измерения](http://localhost/api/v1/metrics?limit=3) — массив JSON, на пустой базе `[]`.
3. [Swagger UI](http://localhost/docs) — выберите `GET /api/v1/incidents`, нажмите **Try it out**, задайте `status=OPEN`, `limit=50` и нажмите **Execute**.
4. [Инциденты](http://localhost/incidents) — выберите тот же статус. Сравните идентификаторы с ответом API. Для подтверждения тестового инцидента нужен POST с JSON, например `{"acknowledged_by":"admin"}`. См. [пример запроса](../README.md#быстрый-старт).

Для запуска API вне контейнера см. [настройку Python и адреса БД](infrastructure.md).

---

## Как устроена система

### Три сервиса

1. **API Сервис (FastAPI)** — точка входа для всех взаимодействий с системой
2. **Collector** — сбор метрик и безопасных логов
3. **Analyzer** — ML-детекция аномалий и LLM-анализ инцидентов

### Поток данных

1. [Collector](services/collector.md) сохраняет измерения `Metric` и распознанные строки журнала `SecurityEvent` в PostgreSQL.
2. [Analyzer](services/analyzer.md) строит модель по истории метрик. При отклонении появляется `Anomaly`.
3. Агент обрабатывает `SecurityEvent` или `Anomaly` и создаёт `Incident`. Для HIGH и CRITICAL при настроенном Telegram отправляется уведомление.
4. [FastAPI](services/api.md) считывает эти данные по запросу интерфейса. Независимо от него Grafana отображает данные Prometheus и Loki.

---

## Работа с кодом

### Стиль кодирования

- Ruff: `select = ["E", "F", "W", "I", "N", "B", "A", "C4", "SIM", "UP"]`
- Игнор: `E501` (длина строки), `B008` (Depends в аргументах)
- Форматтер: `ruff format .`

### Тестирование

- Модули: `tests/api/`, `tests/collector/`, `tests/analyzer/`. Подмена БД зависит от конкретного теста.
- [Пример проверки входных параметров через TestClient](services/api.md).

### Типизация

- Используется Pydantic v2 для схем запросов и ответов
- FastAPI автоматически генерирует документацию на основе аннотаций

---

## Основные команды

```bash
# Установка зависимостей
python -m pip install -e ".[dev]"

# Запуск тестов
python -m pytest -v --tb=short

# Линтинг и форматирование
ruff check .
ruff format --check .

# Docker Compose
docker compose -f deploy/docker-compose.yml up -d --build

# Локальный запуск API
uvicorn infra_sentinel.api.main:app --reload --port 8000
```

---

## Типовые изменения проекта

### Добавить новый эндпоинт

1. Создать схему в `infra_sentinel/api/schemas.py`
2. Добавить маршрут в соответствующий роутер (`infra_sentinel/api/routers/`)
3. Добавить зависимость аутентификации при необходимости (используйте `verify_admin_key`)
4. Добавить тест в `tests/api/`

### Настроить сбор метрик

1. Добавить метрику в `infra_sentinel/collector/metrics.py`
2. Для экспорта в Prometheus объявить показатель в `infra_sentinel/collector/metrics_export.py` и обновлять его значение в `metrics.py`.
3. Проверить [оба канала получения метрик](services/collector.md) после пересборки контейнера.

---

## Полезные ссылки

- [Структура проекта](architecture/overview.md)
- [Модели данных](data-model.md)
- [API-справочник](api/api-reference.md)
- [ADR (архитектурные решения)](adr/README.md)