# Конфигурация Infra-Sentinel

> **Цель:** Переменные окружения, файл `.env` и параметры настроек.
> Для DevOps и разработчиков.

---

## Переменные окружения (.env)

Формат: `ИМЯ=ЗНАЧЕНИЕ`. Загружается через `pydantic-settings` в класс `Settings`.

### Блок API

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `API_HOST` | `0.0.0.0` | Адрес для биндинга uvicorn |
| `API_PORT` | `8000` | Порт API |

### Блок Database (PostgreSQL + TimescaleDB)

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `DATABASE_URL` | `postgresql+asyncpg://sentinel:sentinel_pass@localhost:5432/sentinel` | Полный URL подключения (asyncpg) |
| `DATABASE_HOST` | `localhost` | Хост сервера |
| `DATABASE_PORT` | `5432` | Порт |
| `DATABASE_USER` | `sentinel` | Пользователь |
| `DATABASE_PASSWORD` | `sentinel_pass` | Пароль |
| `DATABASE_NAME` | `sentinel` | Имя базы данных |

### Блок Redis

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `REDIS_URL` | `redis://localhost:6379/0` | URL подключения |
| `REDIS_HOST` | `localhost` | Хост |
| `REDIS_PORT` | `6379` | Порт |
| `REDIS_DB` | `0` | Номер базы |

### Блок ChromaDB (векторное хранилище)

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `CHROMA_HOST` | `localhost` | Хост ChromaDB |
| `CHROMA_PORT` | `8001` | Порт (внутри контейнера 8000, снаружи 8001) |

### Блок GigaChat (LLM)

| Переменная | По умолчанию | Обязательно для production | Описание |
|------------|--------------|---------------------------|----------|
| `GIGACHAT_BASE_URL` | `https://gigachat.devices.sberbank.ru/api/v1` | Нет | Базовый URL API |
| `GIGACHAT_AUTH_KEY` | `(пусто)` | **Да** | Ключ авторизации (credentials) |
| `GIGACHAT_SCOPE` | `GIGACHAT_API_PERS` | Нет | Область доступа |
| `GIGACHAT_VERIFY_SSL` | `true` | Нет | Проверка SSL-сертификатов |

### Блок эмбеддингов

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `EMBEDDING_PROVIDER` | `local` | Провайдер эмбеддингов: `local` или `gigachat` |
| `LOCAL_EMBEDDING_MODEL` | `intfloat/multilingual-e5-large` | Модель sentence-transformers для локальных эмбеддингов |

Переключить `EMBEDDING_PROVIDER` в рантайме можно на странице About/Health (или через `POST /api/v1/settings/embedding-provider`), без правки `.env`.

### Блок Telegram (алерты)

| Переменная | По умолчанию | Обязательно для алертов | Описание |
|------------|--------------|------------------------|----------|
| `TELEGRAM_BOT_TOKEN` | `(пусто)` | **Да** | Токен от @BotFather |
| `TELEGRAM_CHAT_ID` | `(пусто)` | **Да** | Ваш Chat ID |
| `TELEGRAM_API_URL` | `https://api.telegram.org/bot` | Нет | Базовый URL API |

### Блок Наблюдаемость

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `PROMETHEUS_URL` | `http://localhost:9090` | URL Prometheus |
| `LOKI_URL` | `http://localhost:3100` | URL Loki |

### Блок Безопасность

| Переменная | По умолчанию | Обязательно | Описание |
|------------|--------------|-------------|----------|
| `ADMIN_API_KEY` | `change-me-in-production` | **Да** | Ключ из заголовка `X-API-Key` |
| `SECRET_KEY` | `change-me-in-production-too` | **Да** | Секретный ключ для подписи |

### Блок Коллектор

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `METRICS_INTERVAL_SECONDS` | `10` | Интервал сбора метрик (сек) |
| `SECURITY_LOG_PATH` | `/var/log/auth.log` | Путь к логу безопасности |
| `SECURITY_LOG_POLL_INTERVAL` | `5` | Опрос лога (сек) |

### Блок Анализатор (ML)

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `ANOMALY_THRESHOLD` | `0.85` | Порог срабатывания детектора |
| `ISOLATION_FOREST_CONTAMINATION` | `0.05` | Ожидаемая доля аномалий (5%) |
| `MITRE_DATA_PATH` | `/app/data/mitre` | Путь к данным MITRE ATT&CK |

---

## Ключевые правила

### 1. Заглушки запрещены в production

Класс `Settings` (`infra_sentinel/core/config.py`) содержит валидатор `_reject_placeholder_secrets`, который **выбросит `ValueError` и остановит приложение** при запуске с `ENVIRONMENT=production` и дефолтными значениями `ADMIN_API_KEY` или `SECRET_KEY`.

### 2. Переменные из Docker-Compose переопределяют .env

В `deploy/docker-compose.yml` блок `environment` имеет **приоритет** над значениями из `env_file: ../.env`. Используйте это для переопределения в разных окружениях.

### 3. Группированные свойства доступа

Настройки доступны не только как поля `os.getenv`, но и через сгруппированные свойства класса `Settings`:

```python
from infra_sentinel.core.config import settings

# Доступ по группам:
settings.database.url  # асинхронный URL
settings.database.sync_url  # синхронный (psycopg2)
settings.chroma.url  # http://host:port
settings.telegram.is_configured  # True если заполнены токен и chat_id
settings.admin_api_key  # admin API key
```

### 4. Пути к MITRE данным

По умолчанию: `/app/data/mitre`. При изменении обновляйте также:
- `deploy/init-db.sql` (скомментарие relevant секций)
- `infra_sentinel/analyzer/llm_agent.py` (MITRE_TECHNIQUES загрузка)
- `docker-compose.yml` (томы volumes)

---

## Пример .env для production

```env
# Критические - сменить с дефолтных!
ADMIN_API_KEY=prod-api-key-change-this-never
SECRET_KEY=xyz-very-secret-random-production-key

# Database
DATABASE_URL=postgresql+asyncpg://sentinel:StrongDbPass@db:5432/sentinel

# GigaChat - вставить реальный ключ
GIGACHAT_AUTH_KEY=glrt-YOUR-AUTH-KEY-FROM-SBER

# Telegram - настроить алерты
TELEGRAM_BOT_TOKEN=123456789:AAHSAMPLETOKEN
TELEGRAM_CHAT_ID=123456789

# Остальное можно оставить по умолчанию для старта
METRICS_INTERVAL_SECONDS=10
ISOLATION_FOREST_CONTAMINATION=0.05
ANOMALY_THRESHOLD=0.85
```

---
*Последнее обновление: december 2026*