# Быстрый старт Infra-Sentinel

## Развёртывание

```bash
# 1. Клонирование
git clone <repo-url>
cd infra-sentinel

# 2. Настройка окружения
cp deploy/.env.example deploy/.env
# Минимум: ADMIN_API_KEY, SECRET_KEY, SENTINEL_DOMAIN, TRAEFIK_*
# Опционально: GIGACHAT_AUTH_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

# 3. Запуск (на сервере за Traefik)
./deploy/deploy.sh          # или с демо-данными: ./deploy/deploy.sh --seed

# Локально без Traefik:
# docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build

# 4. Проверка
curl https://<SENTINEL_DOMAIN>/health
# → {"status": "healthy", "version": "0.1.0", "environment": "development"}
```

## Доступ к интерфейсам

| Сервис | Адрес | Описание |
|--------|-------|----------|
| **SPA** | `https://<домен>/` | Dashboard, Incidents, Metrics, Events, Health, About |
| **API** | `https://<домен>/api/v1` | REST API; чтение публично, мутации по `X-API-Key` |
| **Swagger** | `https://<домен>/docs` | Интерактивная документация |
| **Grafana** | `https://<домен>/grafana/` | Дашборды Prometheus и Loki |
| **Prometheus** | внутренний `prometheus:9090` | Сбор метрик |
| **Loki** | внутренний `loki:3100` | Логи |
| **ChromaDB** | `http://localhost:8001` (локально) | Векторное хранилище |
| **pgAdmin** | профиль `debug` | Управление PostgreSQL |

## Модель доступа

Публичные эндпоинты (без ключа):

- `GET /health`, `GET /api/v1/status`
- `GET /api/v1/metrics`, `/aggregate`, `/latest/{metric_name}`
- `GET /api/v1/security/events`, `/stats/summary`
- `GET /api/v1/anomalies`
- `GET /api/v1/incidents`, `/{id}`, `/{id}/comments`, `/export.csv`, `/stream`
- `GET /api/v1/settings/embedding-provider`
- `POST /api/v1/incidents/search`, `POST /api/v1/docs/ask`

Требуют `X-API-Key` (`ADMIN_API_KEY`):

- `POST /api/v1/metrics`
- `POST /api/v1/incidents/{id}/acknowledge`
- `POST /api/v1/incidents/{id}/false-positive`
- `POST /api/v1/incidents/bulk-acknowledge`
- `POST /api/v1/incidents/{id}/comments`
- `POST /api/v1/incidents/simulate`
- `POST /api/v1/settings/embedding-provider`

Примеры:

```bash
# Health (без ключа)
curl https://<домен>/health

# Инциденты (без ключа)
curl "https://<домен>/api/v1/incidents?status=OPEN&limit=20"

# RAG-чат по документации (без ключа)
curl -X POST -H "Content-Type: application/json" \
     -d '{"question":"Что делать при brute-force SSH?","engine":"gigachat"}' \
     https://<домен>/api/v1/docs/ask

# Подтверждение инцидента (с ключом)
curl -X POST \
     -H "X-API-Key: $ADMIN_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{"acknowledged_by":"admin"}' \
     https://<домен>/api/v1/incidents/1/acknowledge
```

## Алерты в Telegram

1. Получите токен бота через @BotFather.
2. Получите Chat ID (например, через @userinfobot).
3. Укажите `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID` в `.env`.
4. Инциденты `HIGH` и `CRITICAL` уходят в чат автоматически. Если бот не
   настроен — доставка пропускается, инцидент всё равно создаётся.

## Эмбеддинги и RAG

- По умолчанию `EMBEDDING_PROVIDER=local` — эмбеддинги считает локальная
  `intfloat/multilingual-e5-large`, GigaChat не требуется.
- `EMBEDDING_PROVIDER=gigachat` — облачные эмбеддинги с автоматическим
  fallback на локальную модель.
- Переключить провайдера можно на странице `/about` или через
  `POST /api/v1/settings/embedding-provider`; переиндексация ChromaDB
  запускается в фоне.
- Техники MITRE ATT&CK (top-2) подмешиваются в LLM-анализ нестандартных
  событий. Известные типы событий разбираются правилами без LLM, а серии
  однотипных WARNING-событий агрегируются в один инцидент.

## RAG-чат по документации (`/about`)

На странице `/about` две кнопки:

- **«Спросить GigaChat о проекте»** — облачная GigaChat-2;
- **«Спросить локальную модель»** — Qwen2.5-0.5B на CPU (первый ответ дольше,
  модель скачивается в volume `hf_cache`).

Обе отвечают только по содержимому `docs/` (коллекция `project_docs`).
