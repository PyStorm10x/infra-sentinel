# API Infra-Sentinel

## Базовая информация

- **Базовый URL:** `https://<SENTINEL_DOMAIN>/api/v1` (через Traefik,
  префикс `/api` снимается middleware `stripPrefix`) или
  `http://localhost:8000/api/v1` при локальном запуске.
- **Служебные пути вне `/api/v1`:** `/health`, `/metrics`, `/docs`, `/redoc`,
  `/openapi.json`.
- **Аутентификация:** заголовок `X-API-Key` = `ADMIN_API_KEY` — только для
  мутирующих эндпоинтов (см. [ADR 012](../adr/012-access-model.md)).
- **Формат:** JSON (кроме CSV, SSE и Prometheus-текста), UTF-8.
- **Swagger:** `/docs`; OpenAPI: `/openapi.json`.

## Сводная таблица эндпоинтов

| Метод | Путь | Ключ | Назначение |
|---|---|---|---|
| GET | `/health` | нет | Healthcheck процесса |
| GET | `/metrics` | нет | Prometheus-метрики API |
| GET | `/api/v1/status` | нет | Статус зависимостей и свежесть данных |
| GET | `/api/v1/metrics` | нет | Список метрик с фильтрами |
| POST | `/api/v1/metrics` | да | Ручная запись метрики |
| GET | `/api/v1/metrics/aggregate` | нет | Агрегация `time_bucket` (AVG/MAX/MIN) |
| GET | `/api/v1/metrics/latest/{metric_name}` | нет | Последнее значение метрики |
| GET | `/api/v1/security/events` | нет | Список событий безопасности |
| GET | `/api/v1/security/events/stats/summary` | нет | Сводка по типу и severity |
| GET | `/api/v1/anomalies` | нет | Список аномалий |
| GET | `/api/v1/incidents` | нет | Список инцидентов с фильтрами |
| GET | `/api/v1/incidents/export.csv` | нет | Экспорт CSV (те же фильтры) |
| GET | `/api/v1/incidents/stream` | нет | SSE-поток новых инцидентов |
| GET | `/api/v1/incidents/{id}` | нет | Инцидент + связанные события |
| POST | `/api/v1/incidents/{id}/acknowledge` | да | Подтвердить инцидент |
| POST | `/api/v1/incidents/{id}/false-positive` | да | Ложное срабатывание |
| POST | `/api/v1/incidents/bulk-acknowledge` | да | Массовое подтверждение |
| GET | `/api/v1/incidents/{id}/comments` | нет | Комментарии инцидента |
| POST | `/api/v1/incidents/{id}/comments` | да | Добавить комментарий |
| POST | `/api/v1/incidents/simulate` | да | Симуляция инцидента |
| POST | `/api/v1/incidents/search` | нет | Семантический поиск по инцидентам |
| GET | `/api/v1/settings/embedding-provider` | нет | Текущий провайдер эмбеддингов |
| POST | `/api/v1/settings/embedding-provider` | да | Сменить провайдера (+ фоновая переиндексация) |
| POST | `/api/v1/docs/ask` | нет | RAG-чат по документации |
| POST | `/api/v1/ai/situation` | нет | AI-сводка ситуации за период (по запросу) |
| POST | `/api/v1/ai/incident/{id}` | нет | Детальный AI-разбор инцидента (по запросу) |

---

## Детали эндпоинтов

### GET /health

`200 {"status": "healthy", "version": "0.1.0", "environment": "development"}`.
Не проверяет БД.

### GET /api/v1/status

Статус: `db`, `redis`, `chroma`, `llm`, `telegram`
(`ok` / `degraded` / `fail` / `disabled`), `collector_last_seen`,
`analyzer_last_seen`.

### Метрики

**GET `/api/v1/metrics`** — query: `metric_name`, `host`, `since`, `until`,
`limit` (1..10000, по умолчанию 100). Ответ — `list[MetricResponse]`.

**POST `/api/v1/metrics`** (admin) — тело `MetricCreate`:
`metric_name`, `value`, `host` (по умолчанию `localhost`), `labels`.
Ответ `201`, `MetricResponse`.

**GET `/api/v1/metrics/aggregate`** — query: `metric_name` (обязательно),
`hours` (по умолчанию 24), `source` (`collector`/`demo`/`all`), `hosts`.
`time_bucket` выбирается по `hours`: 10s / 1m / 5m / 1h. Возвращает
`bucket`, `host`, `avg`, `max`, `min`.

**GET `/api/v1/metrics/latest/{metric_name}`** — query `host`; последний
`MetricResponse` или `null`.

### События безопасности

**GET `/api/v1/security/events`** — query: `event_type`, `source_ip`,
`severity`, `limit`, `offset`. Ответ — `list[SecurityEventResponse]`.

**GET `/api/v1/security/events/stats/summary`** — `[{event_type, severity, count}]`.

### Аномалии

**GET `/api/v1/anomalies`** — query: `limit`, `offset`. Ответ —
`list[AnomalyResponse]`.

### Инциденты

**GET `/api/v1/incidents`** — query: `severity`, `status` (`OPEN` /
`ACKNOWLEDGED` / `FALSE_POSITIVE`), `host`, `llm_fallback`, `q`, `limit`
(1..1000, по умолчанию 100), `offset`. Фильтр `host` применяется в Python
после выборки. Ответ — `list[IncidentResponse]`.

**GET `/api/v1/incidents/{id}`** — `IncidentDetailResponse` с `related_events`
(`list[SecurityEventResponse]` по `raw_event_ids`), `404` если не найден.

**POST `/api/v1/incidents/{id}/acknowledge`** (admin) — тело
`{"acknowledged_by": "web-ui"}`; статус `ACKNOWLEDGED`.

**POST `/api/v1/incidents/{id}/false-positive`** (admin) — тело
`{"acknowledged_by": "web-ui"}`; статус `FALSE_POSITIVE`.

**POST `/api/v1/incidents/bulk-acknowledge`** (admin) — тело
`{"ids": [1, 2, 3], "acknowledged_by": "web-ui"}`; возвращает обновлённые
инциденты.

**GET `/api/v1/incidents/{id}/comments`** — список комментариев.

**POST `/api/v1/incidents/{id}/comments`** (admin) — тело
`{"text": "...", "author": "..."}` (`author` также берётся из `X-User`,
по умолчанию `"api"`).

**POST `/api/v1/incidents/simulate`** (admin) — создаёт `SecurityEvent`
(`ssh_failed_login`, HIGH) и всплеск CPU, публикует событие в Redis.

**GET `/api/v1/incidents/export.csv`** — `text/csv` с теми же фильтрами,
что у списка.

**GET `/api/v1/incidents/stream`** — `text/event-stream`, события
`event: incident`, `data: {json}`; keep-alive каждые 15 с.

**POST `/api/v1/incidents/search`** — тело `{"q": "ssh brute force"}`.
Ответ `SemanticSearchResponse`: `results` (top-5 инцидентов из ChromaDB) и
опциональный `answer` от GigaChat. При сбое LLM возвращаются только `results`.

### Настройки эмбеддингов

**GET `/api/v1/settings/embedding-provider`** —
`{"provider": "local"|"gigachat", "model": "...", "dimension": 1024}`.

**POST `/api/v1/settings/embedding-provider`** (admin) — тело
`{"provider": "local"|"gigachat", "model": "intfloat/multilingual-e5-large"}`.
Ответ `{"ok": true, "provider": "...", "model": "...", "dimension": 1024}`.
Переиндексация ChromaDB запускается в фоне.

### RAG-чат по документации

**POST `/api/v1/docs/ask`** — тело:

```json
{ "question": "Как устроена агрегация SSH-событий?", "engine": "gigachat" }
```

- `question`: 3..500 символов;
- `engine`: `"gigachat"` (по умолчанию) или `"local"`.

Ответ `AskResponse`: `answer`, `sources` (относительные пути файлов `docs/`),
`engine`. Ошибки: `422` — невалидное тело; `503` — модель недоступна или
пустой ответ.

### AI-сводка ситуации

**POST `/api/v1/ai/situation`** — тело:

```json
{ "scope": "overview", "hours": 24 }
```

- `scope`: `"overview"` (по умолчанию), `"metrics"` или `"events"`;
- `hours`: 1..168 (по умолчанию 24).

Эндпоинт собирает агрегаты из БД (инциденты, события, аномалии, ключевые
метрики), добавляет 2 фрагмента документации из `project_docs` (RAG) и просит
GigaChat-2 дать краткую сводку с рекомендациями (`max_tokens=500`). Вызывается
только по нажатию кнопки в интерфейсе; повторный запрос с теми же `scope` и
`hours` в течение 120 секунд возвращает кэшированный ответ и не тратит токены.

Ответ `SituationResponse`: `answer`, `scope`, `hours`, `model`,
`generated_at`, `sources`, `stats` (агрегаты, использованные в промпте).
Ошибки: `422` — невалидное тело; `503` — не настроен `GIGACHAT_AUTH_KEY`,
модель недоступна или вернула пустой ответ.

**POST `/api/v1/ai/incident/{id}`** — детальный разбор одного инцидента
(кнопка «Спросить AI» в строке таблицы `/incidents`). Собирает описание
инцидента, до 10 связанных событий и аномалию, добавляет 2 фрагмента
документации (RAG) и просит GigaChat-2 дать разбор и рекомендации
(`max_tokens=600`). Ответ кэшируется в памяти API на 300 секунд.

Ответ `IncidentAiResponse`: `answer`, `incident_id`, `model`, `generated_at`,
`sources`. Ошибки: `404` — инцидент не найден; `503` — не настроен
`GIGACHAT_AUTH_KEY`, модель недоступна или вернула пустой ответ.

---

## Форматы ответов

### IncidentResponse

```json
{
  "id": 1,
  "timestamp": "2026-12-20T10:00:00Z",
  "created_at": "2026-12-20T10:00:01Z",
  "title": "SSH brute-force",
  "description": "...",
  "incident_type": "brute_force",
  "severity": "HIGH",
  "mitre_technique_id": "T1110",
  "recommended_action": "...",
  "explanation": "...",
  "status": "OPEN",
  "raw_event_ids": [10, 11, 12],
  "raw_event_id": 10,
  "anomaly_id": null,
  "host": "web-01",
  "acknowledged_at": null,
  "acknowledged_by": null,
  "llm_fallback": false
}
```

`raw_event_id` — deprecated, синхронизируется с первым элементом `raw_event_ids`.

### MetricResponse

```json
{
  "id": 1,
  "timestamp": "2026-12-20T10:00:00Z",
  "metric_name": "cpu.percent",
  "value": 12.5,
  "host": "web-01",
  "labels": {"source": "collector"},
  "collected_at": "2026-12-20T10:00:00Z"
}
```

### SecurityEventResponse

```json
{
  "id": 10,
  "timestamp": "2026-12-20T10:00:00Z",
  "source_ip": "203.0.113.42",
  "event_type": "ssh_failed_login",
  "user": "root",
  "raw_log": "...",
  "severity": "WARNING",
  "host": "web-01"
}
```

`source_ip` может быть `null` для событий без IP.

### AnomalyResponse

```json
{
  "id": 1,
  "timestamp": "2026-12-20T10:00:00Z",
  "metric_id": 100,
  "metric_name": "cpu.percent",
  "value": 98.2,
  "expected_value": 50.0,
  "score": 0.71,
  "host": "web-01",
  "description": "..."
}
```

## Коды ошибок

- **401** — отсутствует или неверный `X-API-Key` (только для защищённых эндпоинтов).
- **404** — ресурс не найден.
- **422** — ошибка валидации параметров/тела.
- **503** — недоступна LLM/локальная модель или пустой ответ.
