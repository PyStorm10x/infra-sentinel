# PostgreSQL и TimescaleDB

## PostgreSQL: ключевое

- Реляционная СУБД; в проекте — образ `timescale/timescaledb:latest-pg16`.
- Таблицы: `metrics`, `security_events`, `anomalies`, `incidents`,
  `incident_comments`, `mitre_techniques`.
- Подключение из контейнера: `db:5432`; с хоста — `localhost:5432`.
- Схема создаётся один раз при пустом томе из `deploy/init-db.sql`
  (`/docker-entrypoint-initdb.d/`).

## Полезные типы

| Тип | Где используется |
|---|---|
| `TIMESTAMPTZ` | все временные поля (хранится в UTC) |
| `JSONB` | `metrics.labels` |
| `INET` | `security_events.source_ip` |
| `INTEGER[]` | `incidents.raw_event_ids` |
| `BOOLEAN` | `incidents.llm_fallback` |

`"user"` — зарезервированное слово, поэтому колонка в кавычках.

## TimescaleDB и hypertables

TimescaleDB — расширение PostgreSQL для временных рядов. `metrics`
преобразуется в **hypertable** — логически одна таблица, физически набор
частей (chunks) по времени.

```sql
SELECT create_hypertable('metrics', 'timestamp',
    if_not_exists => TRUE, migrate_data => TRUE);
```

Ограничения hypertable:

- первичный ключ должен включать колонку партиционирования:
  `PRIMARY KEY (id, timestamp)`;
- из-за составного PK нельзя поставить обычный FK `anomalies.metric_id → metrics.id`
  (см. [ADR 003](../adr/003-timescaledb-hypertables-no-orm-fk.md));
- `CREATE TABLE IF NOT EXISTS` не добавляет новые колонки в существующую таблицу.

## time_bucket для графиков

```sql
SELECT
    time_bucket('5 minutes', timestamp) AS bucket,
    host,
    AVG(value) AS avg,
    MAX(value) AS max,
    MIN(value) AS min
FROM metrics
WHERE metric_name = :metric_name
  AND timestamp >= NOW() - INTERVAL '24 hours'
GROUP BY bucket, host
ORDER BY bucket;
```

В API `GET /api/v1/metrics/aggregate` выбирает размер бакета по `hours`:
10s / 1m / 5m / 1h.

## Индексы

- `idx_metrics_name_time (metric_name, timestamp)` — основной запрос графиков.
- `idx_metrics_host (host)`.
- `idx_security_events_type/ip/severity`.
- `idx_incidents_severity/status/time`.
- GIN-индекс `idx_incidents_raw_event_ids` для `raw_event_ids` (поиск событий,
  уже привязанных к инцидентам через `ANY(...)`).

## Идемпотентные изменения схемы

Так как Alembic не используется ([ADR 010](../adr/010-sql-only-schema-no-migrations.md)):

```sql
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS raw_event_ids INTEGER[] DEFAULT '{}';
UPDATE incidents SET raw_event_ids = ARRAY[raw_event_id]
WHERE raw_event_id IS NOT NULL AND raw_event_ids = '{}';
CREATE INDEX IF NOT EXISTS idx_incidents_raw_event_ids
    ON incidents USING GIN (raw_event_ids);
```

В проекте это оформлено как `scripts/migrate_incident_events.py`.

## Диагностика

```bash
# Внутри контейнера
docker compose -f deploy/docker-compose.yml exec db \
  psql -U sentinel -d sentinel -c "SELECT count(*) FROM incidents;"

# Логи/health
docker compose -f deploy/docker-compose.yml ps db
```

Частые причины проблем: `DATABASE_URL` с `db` запущен на хосте (нужен
`localhost`), том уже создан со старой схемой (init-db.sql не выполнится
повторно), пароль в `DATABASE_URL` не совпадает с `DATABASE_PASSWORD`.
