# Модели данных Infra-Sentinel

> **Цель:** Схема базы данных, таблицы, связи, индексы и эволюция схемы.
> Для разработчиков, работающих с PostgreSQL + TimescaleDB.

Схема создаётся [`deploy/init-db.sql`](../deploy/init-db.sql); ORM-модели —
[`infra_sentinel/core/models.py`](../infra_sentinel/core/models.py). Миграций
Alembic нет ([ADR 010](adr/010-sql-only-schema-no-migrations.md)), для
изменений существующих баз используются идемпотентные SQL-скрипты в `scripts/`.

---

## Таблицы базы данных

### `metrics` — метрики системы (hypertable)

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL | Часть составного PK |
| `timestamp` | TIMESTAMPTZ | Время замера (партиционирование) |
| `metric_name` | VARCHAR(128) | Имя метрики (`cpu.percent`, `memory.percent`, ...) |
| `value` | DOUBLE PRECISION | Значение метрики |
| `host` | VARCHAR(255) | Хост |
| `labels` | JSONB | Дополнительные метки (device, mountpoint, core, state, ...) |
| `collected_at` | TIMESTAMPTZ | Время сбора |

TimescaleDB требует составной PK `(id, timestamp)`. Таблица преобразуется в
**hypertable** по `timestamp` через `create_hypertable(..., migrate_data => TRUE)`.

### `security_events` — события безопасности

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PRIMARY KEY | Идентификатор |
| `timestamp` | TIMESTAMPTZ | Время события |
| `source_ip` | INET | IP-адрес источника |
| `event_type` | VARCHAR(64) | `ssh_failed_login`, `ssh_invalid_user`, `ssh_accepted_login`, `sudo_command`, `session_opened` |
| `"user"` | VARCHAR(128) | Пользователь (в кавычках — зарезервированное слово) |
| `raw_log` | TEXT | Сырая строка лога |
| `severity` | VARCHAR(16) | `INFO` / `WARNING` |
| `host` | VARCHAR(255) | Хост |
| `created_at` | TIMESTAMPTZ | Время сохранения в БД |

### `anomalies` — аномалии Isolation Forest

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PRIMARY KEY | Идентификатор |
| `timestamp` | TIMESTAMPTZ | Время обнаружения |
| `metric_id` | INTEGER | Ссылка на метрику (без FK из-за составного PK `metrics`) |
| `metric_name` | VARCHAR(128) | Название метрики |
| `value` | DOUBLE PRECISION | Значение метрики |
| `expected_value` | DOUBLE PRECISION | Ожидаемое значение (сейчас `50.0`, TODO) |
| `score` | DOUBLE PRECISION | `abs(score_samples)` — больше = аномальнее |
| `host` | VARCHAR(255) | Хост |
| `description` | TEXT | Описание аномалии |
| `created_at` | TIMESTAMPTZ | Время создания записи |

### `incidents` — инциденты безопасности

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PRIMARY KEY | Идентификатор |
| `timestamp` | TIMESTAMPTZ | Время создания |
| `title` | VARCHAR(512) | Заголовок инцидента |
| `description` | TEXT | Описание |
| `incident_type` | VARCHAR(128) | Тип инцидента (`brute_force`, `unclassified`, ...) |
| `severity` | VARCHAR(16) | `LOW` / `MEDIUM` / `HIGH` / `CRITICAL` |
| `mitre_technique_id` | VARCHAR(32) | ID техники MITRE ATT&CK |
| `recommended_action` | TEXT | Рекомендуемое действие |
| `explanation` | TEXT | Объяснение анализа |
| `status` | VARCHAR(16) | `OPEN` / `ACKNOWLEDGED` / `FALSE_POSITIVE` (CHECK) |
| `raw_event_ids` | INTEGER[] | Массив id событий группы (`DEFAULT '{}'`) |
| `raw_event_id` | INTEGER | Deprecated: FK → `security_events(id)`, первый элемент массива |
| `anomaly_id` | INTEGER | FK → `anomalies(id)` (опционально) |
| `acknowledged_at` | TIMESTAMPTZ | Время принятия |
| `acknowledged_by` | VARCHAR(128) | Кто принял |
| `llm_fallback` | BOOLEAN | Разбор получен fallback-путём (не LLM и не правило) |
| `created_at` | TIMESTAMPTZ | Время создания записи |

В API `raw_event_ids` — основной список; `raw_event_id` поддерживается для
обратной совместимости (`_coerce_raw_event_ids`, `_sync_deprecated_raw_event_id`).
Поле `host` в `IncidentResponse` — вычисляемое property (из первого события или аномалии).

### `incident_comments` — комментарии к инциденту

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PRIMARY KEY | Идентификатор |
| `incident_id` | INTEGER NOT NULL | FK → `incidents(id)` ON DELETE CASCADE |
| `author` | VARCHAR(128) | Автор (из тела запроса или `X-User`) |
| `text` | TEXT | Текст комментария |
| `created_at` | TIMESTAMPTZ | Время создания |

### `mitre_techniques` — справочник техник ATT&CK

| Поле | Тип | Описание |
|------|-----|----------|
| `technique_id` | VARCHAR(32) PRIMARY KEY | ID техники (`T1110`, `T1059`, ...) |
| `technique_name` | VARCHAR(255) | Название техники |
| `tactic` | VARCHAR(128) | Тактика атаки |
| `description` | TEXT | Описание |

Заполняется `deploy/init-db.sql` (20 техник, `INSERT ... ON CONFLICT DO NOTHING`).

---

## Ключевые связи (SQLAlchemy ORM)

| Связь | Описание |
|-------|----------|
| `Metric → anomalies` | Один ко многим через `primaryjoin` (FK невозможен) |
| `SecurityEvent → incidents` | Через `raw_event_ids` (массив) и deprecated `raw_event_id` |
| `Anomaly → incidents` | Один ко многим |
| `Incident → raw_event` | Опциональная ссылка на `SecurityEvent` |
| `Incident → anomaly` | Опциональная ссылка на `Anomaly` |
| `Incident → comments` | Один ко многим, `cascade="all, delete-orphan"` |

**Почему нет FK `Anomaly.metric_id → Metric.id`:** у `metrics` составной PK
`(id, timestamp)`. Связь устанавливается через
`primaryjoin="Metric.id == foreign(Anomaly.metric_id)"` — см.
[ADR 003](adr/003-timescaledb-hypertables-no-orm-fk.md).

---

## Основные индексы

| Таблица | Индекс | Цель |
|---------|--------|------|
| `metrics` | `idx_metrics_name_time` | Поиск по имени + время |
| `metrics` | `idx_metrics_host` | Поиск по хосту |
| `security_events` | `idx_security_events_type` | Фильтрация по типу |
| `security_events` | `idx_security_events_ip` | Фильтрация по IP |
| `security_events` | `idx_security_events_severity` | Фильтрация по критичности |
| `anomalies` | `idx_anomalies_score` | Поиск подозрительных значений |
| `anomalies` | `idx_anomalies_time` | Сортировка по времени |
| `incidents` | `idx_incidents_severity` | Поиск по критичности |
| `incidents` | `idx_incidents_status` | Поиск по статусу |
| `incidents` | `idx_incidents_time` | Сортировка по времени |
| `incidents` | `idx_incidents_raw_event_ids` (GIN) | Поиск событий, уже привязанных к инцидентам |
| `incident_comments` | `idx_incident_comments_incident_id` | Комментарии инцидента |
| `mitre_techniques` | PK | Поиск по ID техники |

---

## Типичные запросы

```sql
-- Последние метрики по имени
SELECT * FROM metrics
WHERE metric_name = 'cpu.percent'
ORDER BY timestamp DESC
LIMIT 100;

-- События безопасности по типу и severity
SELECT * FROM security_events
WHERE event_type = 'ssh_failed_login'
  AND severity = 'WARNING'
ORDER BY timestamp DESC
LIMIT 50;

-- OPEN инциденты высокой критичности
SELECT * FROM incidents
WHERE severity = 'HIGH'
  AND status = 'OPEN'
ORDER BY timestamp DESC
LIMIT 20;

-- События, ещё не попавшие ни в один инцидент (упрощённо)
SELECT e.id, e.event_type, e.source_ip
FROM security_events e
WHERE NOT EXISTS (
    SELECT 1 FROM incidents i WHERE e.id = ANY(i.raw_event_ids)
);
```

---

## Эволюция схемы

| Версия / дата | Изменение |
|---|---|
| `0.1.0` | Инициализация: `metrics` (hypertable), `security_events`, `anomalies`, `incidents`, `mitre_techniques` |
| 2026-12 | `incident_comments`, статус `FALSE_POSITIVE`, `llm_fallback`, `created_at` |
| 2026-12 | `incidents.raw_event_ids INTEGER[]` + GIN-индекс; `raw_event_id` оставлен как deprecated |
| 2026-12 | Миграция существующих баз: `python -m scripts.migrate_incident_events` (идемпотентно: `ADD COLUMN IF NOT EXISTS`, `UPDATE ... ARRAY[raw_event_id]`, `CREATE INDEX IF NOT EXISTS`) |

**Почему нет Alembic:** см. [ADR 010](adr/010-sql-only-schema-no-migrations.md).
`CREATE TABLE IF NOT EXISTS` в `init-db.sql` **не добавляет** колонки в уже
существующую таблицу — для существующих баз применяйте `scripts/migrate_*.py`
или SQL вручную после резервной копии.

---
*Последнее обновление: 2026-12-20*
