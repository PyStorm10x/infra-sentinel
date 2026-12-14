# Модели данных Infra-Sentinel

> **Цель:** Подробное описание схемы базы данных, таблиц, связей и индексов.
> Для разработчиков, работающих с PostgreSQL + TimescaleDB.

---

## Таблицы базы данных

### `metrics` — метрики системы

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL | Первичный ключ |
| `timestamp` | TIMESTAMPTZ | Время замера (партиционирование) |
| `metric_name` | VARCHAR(128) | Имя метрики (cpu.percent, memory.percent и т.д.) |
| `value` | DOUBLE PRECISION | Значение метрики |
| `host` | VARCHAR(255) | Хост, с которого взята метрика |
| `labels` | JSONB | Дополнительные метки/метки |
| `collected_at` | TIMESTAMPTZ | Время сбора |

**Важно:** TimescaleDB требует составной PK `(id, timestamp)` вместо обычного `(id)`. Таблица автоматически преобразуется в **hypertable** по колонке `timestamp`.

### `security_events` — события безопасности

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PRIMARY KEY | Идентификатор |
| `timestamp` | TIMESTAMPTZ | Время события |
| `source_ip` | INET | IP-адрес источника |
| `event_type` | VARCHAR(64) | Тип события (ssh_failed_login, sudo_command и т.д.) |
| `"user"` | VARCHAR(128) | Пользователь (в кавычках, так как зарезервировано SQL) |
| `raw_log` | TEXT | Сырая строка лога |
| `severity` | VARCHAR(16) | Уровень критичности (INFO, WARNING) |
| `host` | VARCHAR(255) | Хост |

### `anomalies` — аномалии Isolation Forest

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PRIMARY KEY | Идентификатор |
| `timestamp` | TIMESTAMPTZ | Время обнаружения |
| `metric_id` | INTEGER | Ссылка на метрику (без FK из-за составного PK metrics) |
| `metric_name` | VARCHAR(128) | Название метрики |
| `value` | DOUBLE PRECISION | Значение метрики |
| `expected_value` | DOUBLE PRECISION | Ожидаемое значение |
| `score` | DOUBLE PRECISION | Оценка аномальности (-1 = аномалия) |
| `host` | VARCHAR(255) | Хост |
| `description` | TEXT | Описание аномалии |

### `incidents` — инциденты безопасности

| Поле | Тип | Описание |
|------|-----|----------|
| `id` | SERIAL PRIMARY KEY | Идентификатор |
| `timestamp` | TIMESTAMPTZ | Время создания |
| `title` | VARCHAR(512) | Заголовок инцидента |
| `description` | TEXT | Описание |
| `incident_type` | VARCHAR(128) | Тип инцидента (brute_force, unauthorized_access и т.д.) |
| `severity` | VARCHAR(16) | Уровень критичности (LOW|MEDIUM|HIGH|CRITICAL) |
| `mitre_technique_id` | VARCHAR(32) | ID техники MITRE ATT&CK |
| `recommended_action` | TEXT | Рекомендуемое действие |
| `explanation` | TEXT | Объяснение анализа |
| `status` | VARCHAR(16) | Статус (OPEN, ACKNOWLEDGED) |
| `raw_event_id` | INTEGER | FK → security_events (опционально) |
| `anomaly_id` | INTEGER | FK → anomalies (опционально) |
| `acknowledged_at` | TIMESTAMPTZ | Время принятия |
| `acknowledged_by` | VARCHAR(128) | Кто принял |
| `llm_fallback` | BOOLEAN | Была ли использована fallback-схема |

### `mitre_techniques` — справочник техник ATT&CK

| Поле | Тип | Описание |
|------|-----|----------|
| `technique_id` | VARCHAR(32) PRIMARY KEY | ID техники (T1110, T1059 и т.д.) |
| `technique_name` | VARCHAR(255) | Название техники |
| `tactic` | VARCHAR(128) | Тактика атаки |
| `description` | TEXT | Описание |

Заполняется скриптом `deploy/init-db.sql`.

---

## Ключевые связи (SQLAlchemy ORM)

| Связь | Описание |
|-------|----------|
| `Metric → anomalies` | Один ко многим (через `primaryjoin`, так как FK невозможен) |
| `SecurityEvent → incidents` | Один ко многим |
| `Anomaly → incidents` | Один ко многим |
| `Incident → raw_event` | Опциональная ссылка на SecurityEvent |
| `Incident → anomaly` | Опциональная ссылка на Anomaly |

**Важно:** `Anomaly.metric_id` не имеет ForeignKey к `Metric.id`, так как у `metrics` составной PK `(id, timestamp)` из-за TimescaleDB. Связь устанавливается через `primaryjoin="Metric.id == foreign(Anomaly.metric_id)"`.

---

## Основные индексы

| Таблица | Индекс | Цель |
|---------|--------|------|
| `metrics` | `idx_metrics_name_time` | Поиск метрик по имени + время |
| `metrics` | `idx_metrics_host` | Поиск по хосту |
| `security_events` | `idx_security_events_type` | Фильтрация по типу |
| `security_events` | `idx_security_events_ip` | Фильтрация по IP |
| `security_events` | `idx_security_events_severity` | Фильтрация по критичности |
| `anomalies` | `idx_anomalies_score` | Поиск подозрительных значений |
| `anomalies` | `idx_anomalies_time` | Сортировка по времени |
| `incidents` | `idx_incidents_severity` | Поиск по критичности |
| `incidents` | `idx_incidents_status` | Поиск по статусу |
| `incidents` | `idx_incidents_time` | Сортировка по времени (новые первыми) |
| `mitre_techniques` | PK | Поиск по ID техники |

---

## Типичные запросы

### Последние метрики по имени

```sql
SELECT * FROM metrics
WHERE metric_name = 'cpu.percent'
ORDER BY timestamp DESC
LIMIT 100;
```

### События безопасности по типу и severity

```sql
SELECT * FROM security_events
WHERE event_type = 'ssh_failed_login'
  AND severity = 'WARNING'
ORDER BY timestamp DESC
LIMIT 50;
```

### OPEN инциденты высокой критичности

```sql
SELECT * FROM incidents
WHERE severity = 'HIGH'
  AND status = 'OPEN'
ORDER BY timestamp DESC
LIMIT 20;
```

### MITRE техника по ID

```sql
SELECT * FROM mitre_techniques
WHERE technique_id = 'T1110';
```

---

## Эволюция схемы

| Версия | Изменение |
|--------|-----------|
| `0.1.0` | Инициализация: все 5 таблиц + MITRE техники через `init-db.sql` |
| Future | Ручное обновление БД (миграций Alembic нет — см. ADR-010) |

**Почему нет миграций:** Решение в ADR-010: `SQL-only schema without migrations`. Схема обновляется через `init-db.sql` с `IF NOT EXISTS`, чтобы избежать сложностей с TimescaleDB и составными PK.

---
*Последнее обновление: december 2026*