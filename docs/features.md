# Возможности Infra-Sentinel

Платформа объединяет мониторинг инфраструктуры, детекцию аномалий, разбор
security-событий с помощью AI и SOC-интерфейс. Ниже — что именно реализовано
и где это смотреть. Скриншоты — в `docs/screenshots/`.

## 1. System Health

`GET /api/v1/status` (public) — статус БД, Redis, ChromaDB, GigaChat,
Telegram (`ok` / `degraded` / `fail` / `disabled`) и свежесть данных
collector/analyzer (`collector_last_seen`, `analyzer_last_seen`).
Страница SPA: `/health` с карточками компонентов, модалкой деталей и
карточкой текущего провайдера эмбеддингов.

## 2. Live SSE-лента инцидентов

`GET /api/v1/incidents/stream` (public) — `text/event-stream`, формат
`event: incident\ndata: {json}`, keep-alive каждые 15 секунд. Analyzer
публикует новые инциденты в Redis Pub/Sub `sentinel.incidents.new`;
фронтенд (`useIncidentStream`) обновляет списки без опроса.

## 3. Ложное срабатывание

`POST /api/v1/incidents/{id}/false-positive` (admin) — статус
`FALSE_POSITIVE`, `acknowledged_by`, `acknowledged_at`. Кнопка в карточке
инцидента `/incidents/:id`.

## 4. Массовое подтверждение

`POST /api/v1/incidents/bulk-acknowledge` (admin) — тело
`{"ids": [1,2,3], "acknowledged_by": "web-ui"}`, возвращает массив
обновлённых инцидентов. Чекбоксы на `/incidents`.

## 5. Комментарии к инциденту

`POST /api/v1/incidents/{id}/comments` (admin) и
`GET /api/v1/incidents/{id}/comments` (public) — таблица `incident_comments`;
`author` из тела или заголовка `X-User`.

## 6. Симуляция инцидента

`POST /api/v1/incidents/simulate` (admin) — создаёт `SecurityEvent`
(`ssh_failed_login`, HIGH) и всплеск CPU, пишет в Redis Pub/Sub; analyzer
создаёт инцидент за несколько секунд. Кнопка «Симулировать инцидент» на
`/dashboard` и `/incidents`.

## 7. Экспорт CSV

`GET /api/v1/incidents/export.csv` (public) — `StreamingResponse` `text/csv`
с теми же фильтрами, что у списка инцидентов.

## 8. Семантический поиск по инцидентам

`POST /api/v1/incidents/search` (public) — тело `{"q": "ssh brute force"}`.
ChromaDB ищет top-5 инцидентов по эмбеддингам (`title + description +
explanation`), GigaChat формирует `answer`; при сбое LLM возвращается только
список похожих. Вкладка «Семантический поиск» на `/incidents`. Наполнение:
`python -m scripts.index_incidents` (или автоматически при старте API).

## 9. Детекция аномалий

Isolation Forest (`scikit-learn`) обучается на 24 часах метрик
(`cpu.percent`, `memory.percent`, `network.bytes_sent`, `network.bytes_recv`),
проверяет последние 5 минут каждые 300 секунд. Аномалии видны в
`GET /api/v1/anomalies` и на `/metrics`.

## 10. Гибридный разбор событий

- **Детерминированные правила** `KNOWN_PATTERNS` для известных типов событий
  (`ssh_failed_login`, `ssh_invalid_user`, `ssh_accepted_login`,
  `sudo_command`, `session_opened`) — без вызова LLM, экономия ~70–80% токенов
  ([ADR 018](adr/018-deterministic-pattern-matching.md)).
- **Адаптивная агрегация** серий однотипных WARNING-событий: окно 5/15/30/60
  минут в зависимости от интенсивности, один инцидент на группу с массивом
  `raw_event_ids` ([ADR 019](adr/019-adaptive-event-aggregation.md)).
- **LLM + RAG** для нестандартных событий и аномалий: ChromaDB с техниками
  MITRE ATT&CK, GigaChat-2, строгий JSON-контракт.
- **Graceful degradation**: при недоступности LLM инцидент создаётся с
  `llm_fallback=true`.

## 11. Telegram-алерты

Инциденты `HIGH` и `CRITICAL` отправляются в Telegram (`parse_mode=Markdown`).
Если бот не настроен — доставка корректно пропускается.

## 12. Эмбеддинги: локальный и облачный провайдеры

- `EMBEDDING_PROVIDER=local` — `intfloat/multilingual-e5-large` (sentence-transformers, CPU).
- `EMBEDDING_PROVIDER=gigachat` — GigaChat с автоматическим fallback на локальную модель.
- Переключение в рантайме через `POST /api/v1/settings/embedding-provider`
  или UI; фоновая переиндексация ChromaDB с метаданными фактического
  провайдера ([ADR 014](adr/014-embedder-abstraction-local-fallback.md),
  [ADR 015](adr/015-embedder-metadata-auto-reindex.md)).

## 13. RAG-чат по документации (`/about`)

`POST /api/v1/docs/ask` (public) — ответы по содержимому `docs/`:
- `engine: "gigachat"` — облачная GigaChat-2;
- `engine: "local"` — локальная Qwen2.5-0.5B-Instruct на CPU
  (`LOCAL_LLM_MODEL`), без новых зависимостей.

На `/about` две кнопки на всю ширину колонок: «Спросить GigaChat о проекте»
над технологическим стеком и «Спросить локальную модель» над возможностями.
Индексация `docs/` в коллекцию `project_docs` — `infra_sentinel/api/docs_index.py`
([ADR 017](adr/017-docs-rag-chat-local-llm.md)).

## 14. Витрина `/about`

Hero, две колонки (стек + возможности), карточка ADR, ссылки на репозиторий,
документацию и Grafana, модалки с деталями технологий и фич, переключатель
провайдера эмбеддингов и RAG-чат.

## 15. Наблюдаемость

- **Prometheus** — `/metrics` API (Instrumentator) и Collector (`:9109`),
  node-exporter (`:9100`), retention 24 часа.
- **Loki + Promtail** — логи контейнеров через Docker API; инциденты пишутся
  JSON-строкой в логгер `infra-sentinel.incidents` и разбираются в метки
  `severity`, `incident_type`, `status`.
- **Grafana** — за Traefik по пути `/grafana/`, datasources Prometheus и Loki
  провижинятся автоматически.

## 16. AI-сводка ситуации (по запросу)

Карточка «Спросить AI» на Dashboard (`scope=overview`), Metrics
(`scope=metrics`) и Events (`scope=events`): `POST /api/v1/ai/situation`
собирает агрегаты из БД (инциденты, события, аномалии, ключевые метрики),
подкладывает 2 фрагмента `project_docs` (RAG) и просит GigaChat-2 дать
краткую сводку с рекомендациями. Токены расходуются только по нажатию кнопки;
ответы кэшируются в памяти API на 120 секунд, в промпт идут только агрегаты,
`max_tokens=500`.

На `/incidents` у каждой строки таблицы есть кнопка «Спросить AI»:
`POST /api/v1/ai/incident/{id}` разбирает один инцидент (описание, до 10
связанных событий, аномалия, 2 фрагмента документации), ответ открывается
в модалке и кэшируется на 300 секунд (`max_tokens=600`).
