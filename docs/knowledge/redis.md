# Redis: Pub/Sub и транспорт событий

## Роль в проекте

Redis 7 (`redis:7-alpine`) используется как лёгкая шина Pub/Sub:

| Канал | Кто публикует | Кто слушает |
|---|---|---|
| `sentinel.incidents.new` | Analyzer (`_create_incident`) | API (SSE `/api/v1/incidents/stream`) |
| `sentinel.events.new` | Collector / API simulate | Analyzer (пробуждение цикла) |

Адрес: `redis://redis:6379/0` в Compose, `redis://localhost:6379/0` локально.
Пароль не используется (внутренняя сеть). Том `redis_data`.

## Pub/Sub: как работает

- `PUBLISH channel message` — отправляет сообщение всем подписчикам **в момент
  публикации**. Сообщения не сохраняются: если подписчик не подключён, он их
  не получит.
- `SUBSCRIBE channel` — клиент получает поток сообщений.
- В `redis.asyncio`:

```python
import redis.asyncio as redis

client = redis.from_url(settings.redis_url, decode_responses=True)
await client.publish("sentinel.incidents.new", json.dumps(payload))

pubsub = client.pubsub()
await pubsub.subscribe("sentinel.incidents.new")
async for message in pubsub.listen():
    if message["type"] == "message":
        data = json.loads(message["data"])
```

- Для восстановления состояния после разрыва SSE API отдаёт текущий список
  инцидентов отдельным GET; Pub/Sub доставляет только новые.

## Использование в API

`GET /api/v1/incidents/stream`:

1. Подписка на `sentinel.incidents.new`.
2. `StreamingResponse` с `media_type="text/event-stream"`.
3. Формат события:

```text
event: incident
data: {"id": 42, "severity": "HIGH", ...}

```

4. Keep-alive каждые 15 секунд (комментарий `: ping`), чтобы прокси не рвали
   соединение.
5. Заголовки: `Cache-Control: no-cache`, `X-Accel-Buffering: no`.
6. В Traefik у роутера API не должно быть буферизующего/сжимающего middleware.

## Использование в Analyzer

- Цикл агента спит до 60 секунд, но просыпается раньше по сообщению
  `sentinel.events.new` (подписка в отдельной задаче `_listen_for_events`).
- Это ускоряет реакцию на новые события без частого опроса БД.

## Проверка

```bash
# Каналы и подписчики
docker compose -f deploy/docker-compose.yml exec redis redis-cli PUBSUB CHANNELS

# Ручная публикация тестового события (увидите в SSE)
docker compose -f deploy/docker-compose.yml exec redis \
  redis-cli PUBLISH sentinel.incidents.new '{"id": 999, "title": "test"}'

# Ping
docker compose -f deploy/docker-compose.yml exec redis redis-cli PING
```

## Частые ошибки

- Ожидание, что Pub/Sub хранит историю — нет, для этого нужны Streams/списки.
- Несколько подписчиков SSE: каждый открывает своё соединение и подписку;
  при большом числе клиентов лучше использовать Streams или один fan-out.
- Публикация до старта подписчика (Analyzer) — событие потеряно; поэтому
  Analyzer всё равно опрашивает БД.
- Забытый `decode_responses=True` — получаете `bytes` вместо `str`.
