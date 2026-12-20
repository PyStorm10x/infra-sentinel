# Конфигурация Infra-Sentinel

> **Цель:** Переменные окружения, файл `.env` и параметры настроек.
> Для DevOps и разработчиков.

Шаблоны: [`.env.example`](../.env.example) (корень) и
[`deploy/.env.example`](../deploy/.env.example) (сервер, идентичны по составу).

---

## Переменные окружения (.env)

Формат: `ИМЯ=ЗНАЧЕНИЕ`. Загружается через `pydantic-settings` в класс `Settings`
([`infra_sentinel/core/config.py`](../infra_sentinel/core/config.py)).
Все поля «плоские» (без вложенных моделей), с алиасами под имена переменных —
см. [ADR 002](adr/002-flat-settings.md).

### Блок окружения и API

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `ENVIRONMENT` | `development` | `development` / `staging` / `production`. В production запрещены заглушки секретов |
| `API_HOST` | `0.0.0.0` | Адрес для биндинга uvicorn |
| `API_PORT` | `8000` | Порт API |
| `ADMIN_API_KEY` | `change-me-in-production` | Ключ из заголовка `X-API-Key` (обязательно сменить) |
| `SECRET_KEY` | `change-me-in-production-too` | Секретный ключ для подписи (обязательно сменить) |

### Блок Database (PostgreSQL + TimescaleDB)

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `DATABASE_URL` | `postgresql+asyncpg://sentinel:sentinel_pass@localhost:5432/sentinel` | Полный URL подключения (asyncpg) |
| `DATABASE_HOST` | `localhost` | Хост сервера (используется при сборке URL, если `DATABASE_URL` не задан) |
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
| `CHROMA_HOST` | `localhost` | Хост ChromaDB (в Compose — `chromadb`) |
| `CHROMA_PORT` | `8001` | Порт (внутри Compose `8000`, снаружи `8001`) |

### Блок GigaChat (LLM)

| Переменная | По умолчанию | Обязательно | Описание |
|------------|--------------|-------------|----------|
| `GIGACHAT_BASE_URL` | `https://gigachat.devices.sberbank.ru/api/v1` | Нет | Базовый URL API |
| `GIGACHAT_AUTH_KEY` | `(пусто)` | Для LLM-анализа | Ключ авторизации (credentials) |
| `GIGACHAT_SCOPE` | `GIGACHAT_API_PERS` | Нет | Область доступа |
| `GIGACHAT_VERIFY_SSL` | `true` | Нет | Проверка SSL-сертификатов |

### Блок эмбеддингов и локальных моделей

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `EMBEDDING_PROVIDER` | `local` | Провайдер эмбеддингов: `local` или `gigachat` |
| `LOCAL_EMBEDDING_MODEL` | `intfloat/multilingual-e5-large` | Модель sentence-transformers (1024 измерения) |
| `LOCAL_LLM_MODEL` | `Qwen/Qwen2.5-0.5B-Instruct` | Instruct-модель для кнопки «Спросить локальную модель» на `/about` |

- `EMBEDDING_PROVIDER=gigachat` включает `FallbackEmbedder(GigaChat → Local)`:
  при сбое GigaChat векторы считает локальная модель.
- `EMBEDDING_PROVIDER=local` использует только локальную модель (офлайн-режим).
- Переключить провайдера в рантайме: `POST /api/v1/settings/embedding-provider`
  или страница `/about` → «Сменить модель эмбеддингов». Смена запускает
  фоновую переиндексацию ChromaDB ([ADR 016](adr/016-batched-incremental-reindex.md)).
- Локальные модели требуют ~1.5 ГБ RAM; веса кэшируются в volume `hf_cache`.

### Блок Telegram (алерты)

| Переменная | По умолчанию | Обязательно для алертов | Описание |
|------------|--------------|------------------------|----------|
| `TELEGRAM_BOT_TOKEN` | `(пусто)` | Да | Токен от @BotFather |
| `TELEGRAM_CHAT_ID` | `(пусто)` | Да | Chat ID получателя |
| `TELEGRAM_API_URL` | `https://api.telegram.org/bot` | Нет | Базовый URL API |

### Блок наблюдаемости

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `PROMETHEUS_URL` | `http://localhost:9090` | URL Prometheus (в Compose — `http://prometheus:9090`) |
| `LOKI_URL` | `http://localhost:3100` | URL Loki (в Compose — `http://loki:3100`) |

### Блок Collector

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `COLLECTOR_HOST` | `(пусто)` → `socket.gethostname()` | Имя хоста в метках метрик |
| `METRICS_INTERVAL_SECONDS` | `30` | Интервал сбора метрик (сек) |
| `SECURITY_LOG_PATH` | `/var/log/auth.log` | Путь к логу безопасности |
| `SECURITY_LOG_POLL_INTERVAL` | `10` | Опрос лога (сек) |

### Блок Analyzer

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `ANOMALY_THRESHOLD` | `0.9` | Порог детектора (резерв для постобработки) |
| `ISOLATION_FOREST_CONTAMINATION` | `0.03` | Ожидаемая доля аномалий (3%) |
| `LLM_PATTERN_MATCHING_ENABLED` | `true` | Использовать детерминированные правила `KNOWN_PATTERNS` вместо LLM |
| `AGGREGATION_WINDOW_MINUTES` | `30` | Базовое окно агрегации событий (мин) |
| `AGGREGATION_MIN_COUNT` | `2` | Минимум событий для группового инцидента |
| `AGGREGATION_MAX_GROUP_SIZE` | `100` | Максимум групп за один проход |
| `MITRE_DATA_PATH` | `/app/data/mitre` | Путь к данным MITRE ATT&CK |

### Блок деплоя и Traefik

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `SENTINEL_DOMAIN` | `sentinel.localhost` | Домен для Host-правила Traefik |
| `TRAEFIK_NETWORK` | `web` | Внешняя Docker-сеть Traefik |
| `TRAEFIK_ENTRYPOINT` | `websecure` | Entrypoint Traefik для HTTPS |
| `TRAEFIK_CERTRESOLVER` | `letsencrypt` | Certresolver Traefik |
| `GRAFANA_ADMIN_USER` | `admin` | Логин администратора Grafana |
| `GRAFANA_ADMIN_PASSWORD` | `admin` | Пароль администратора Grafana (сменить) |
| `PGADMIN_DEFAULT_EMAIL` | `admin@example.com` | Email pgAdmin (профиль `debug`) |
| `PGADMIN_DEFAULT_PASSWORD` | `admin` | Пароль pgAdmin (профиль `debug`) |

### Блок фронтенда (Vite)

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `DEMO_MODE` | `false` | Серверный флаг демо-режима |
| `VITE_DEMO_MODE` | `false` | Демо-режим в SPA (кнопка симуляции, баннер) |
| `VITE_DEMO_API_KEY` | `(пусто)` | Демо-ключ для клиента. **Не храните здесь production-секрет** |

---

## Ключевые правила

### 1. Заглушки запрещены в production

Валидатор `_reject_placeholder_secrets` выбрасывает `ValueError` и останавливает
приложение при `ENVIRONMENT=production` с дефолтными `ADMIN_API_KEY` или `SECRET_KEY`.

### 2. Переменные из Docker Compose переопределяют .env

В `deploy/docker-compose.yml` блок `environment` имеет приоритет над `env_file`.
Так задаются адреса внутри сети (`DATABASE_URL` → `db:5432`, `CHROMA_HOST=chromadb`,
`REQUESTS_CA_BUNDLE=/tmp/ca-bundle.crt` и т. д.).

### 3. Группированные свойства доступа

```python
from infra_sentinel.core.config import settings

settings.database.url          # асинхронный URL
settings.database.sync_url     # синхронный (psycopg2)
settings.chroma.url            # http://host:port
settings.telegram.is_configured
settings.gigachat.auth_key     # property без сеттера
```

### 4. SSL-сертификаты Минцифры

Сертификаты монтируются в `/certs`, а `deploy/entrypoint-ca.sh` собирает
объединённый бандл `/tmp/ca-bundle.crt` (системные CA + `/certs/*.crt`).
`REQUESTS_CA_BUNDLE` и `SSL_CERT_FILE` указывают на него — см.
[ADR 020](adr/020-ca-bundle-ssl.md). Не заменяйте их путём к одному
сертификату: сломается загрузка моделей с HuggingFace.

### 5. Шумные логгеры

В `api/main.py` и скриптах приглушены `sqlalchemy.engine`, `httpx`, `httpcore`,
`sentence_transformers`, `huggingface_hub` (WARNING) и `chromadb.telemetry`
(CRITICAL). В Compose задано `ANONYMIZED_TELEMETRY=False`.

---

## Пример .env для production

```env
ENVIRONMENT=production

# Критические — сменить с дефолтных
ADMIN_API_KEY=prod-api-key-change-this-never
SECRET_KEY=xyz-very-secret-random-production-key

# Database
DATABASE_URL=postgresql+asyncpg://sentinel:StrongDbPass@db:5432/sentinel

# GigaChat
GIGACHAT_AUTH_KEY=glrt-YOUR-AUTH-KEY-FROM-SBER

# Эмбеддинги: local — без GigaChat, gigachat — с локальным fallback
EMBEDDING_PROVIDER=local
LOCAL_EMBEDDING_MODEL=intfloat/multilingual-e5-large
LOCAL_LLM_MODEL=Qwen/Qwen2.5-0.5B-Instruct

# Telegram
TELEGRAM_BOT_TOKEN=123456789:AAHSAMPLETOKEN
TELEGRAM_CHAT_ID=123456789

# Деплой
SENTINEL_DOMAIN=sentinel.example.com
TRAEFIK_NETWORK=web
TRAEFIK_ENTRYPOINT=websecure
TRAEFIK_CERTRESOLVER=letsencrypt
GRAFANA_ADMIN_PASSWORD=change-me

# Остальное можно оставить по умолчанию
METRICS_INTERVAL_SECONDS=30
ISOLATION_FOREST_CONTAMINATION=0.03
```

---
*Последнее обновление: 2026-12-20*
