# Killer-фичи Infra-Sentinel

Восемь обязательных возможностей, доведённых до демо-уровня (Phase 4).
Скриншоты — заглушки; положите реальные PNG в `docs/screenshots/`.

## 1. System Health

`GET /api/v1/status` (public) — статус БД, Redis, ChromaDB, GigaChat,
Telegram и свежесть данных collector/analyzer. Страница SPA: `/health`.

![System Health](screenshots/health.png)

## 2. Live SSE-лента инцидентов

`GET /api/v1/incidents/stream` (public) — `text/event-stream`, формат
`event: incident\ndata: {json}`. Analyzer публикует новые инциденты в Redis
Pub/Sub `sentinel.incidents.new`; фронтенд обновляет списки без опроса.

![Live SSE](screenshots/dashboard.png)

## 3. Ложное срабатывание

`POST /api/v1/incidents/{id}/false-positive` (admin) — статус
`FALSE_POSITIVE`, `acknowledged_by`, `acknowledged_at`. Кнопка в карточке
инцидента: `/incidents/:id`.

![False positive](screenshots/incidents.png)

## 4. Массовое подтверждение

`POST /api/v1/incidents/bulk-acknowledge` (admin) — тело
`{"ids": [1,2,3], "acknowledged_by": "web-ui"}`, возвращает массив
обновлённых инцидентов. Доступно через чекбоксы на `/incidents`.

![Bulk acknowledge](screenshots/incidents.png)

## 5. Комментарии к инциденту

`POST /api/v1/incidents/{id}/comments` (admin) и
`GET /api/v1/incidents/{id}/comments` (public) — таблица `incident_comments`;
`author` из тела или заголовка `X-User`.

![Comments](screenshots/incidents.png)

## 6. Симуляция инцидента

`POST /api/v1/incidents/simulate` (admin) — создаёт `SecurityEvent`
(`ssh_failed_login`, HIGH) и всплеск CPU, пишет в Redis Pub/Sub; analyzer
создаёт инцидент за 5–10 секунд. Кнопка `Симулировать инцидент` в demo-режиме
на `/dashboard` и `/incidents`.

![Simulate](screenshots/dashboard.png)

## 7. Экспорт CSV

`GET /api/v1/incidents/export.csv` (public) — `StreamingResponse` `text/csv`
с теми же фильтрами, что у списка инцидентов. Кнопка `Экспорт CSV` на
`/incidents`.

![Export CSV](screenshots/incidents.png)

## 8. Семантический поиск

`POST /api/v1/incidents/search` (public) — тело `{"q": "ssh brute force"}`.
ChromaDB ищет top-5 инцидентов по embeddings (`title + description +
explanation`), GigaChat формирует `answer`; при сбое LLM возвращается только
список похожих. Вкладка `Семантический поиск` на `/incidents`. Разовое
наполнение: `python -m scripts.index_incidents`.

![Semantic search](screenshots/incidents.png)
