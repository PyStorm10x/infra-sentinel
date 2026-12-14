# ADR 010: Схема базы данных без миграций (SQL-only)

## Статус: Accepted
## Дата: 2026-12-13
## Авторы: Infra-Sentinel Team

### Контекст

При разработке приложения база данных меняется: добавляются колонки,
переименовываются таблицы, меняются индексы. Эти изменения нужно
применять ко всем окружениям (development, staging, production).

Стандартный подход в Python-проектах — использовать Alembic (миграции
на основе Python-кода).

### Рассмотренные варианты

1. **Alembic (Python-миграции)**
   − Плюсы: стандартный подход, миграции версионируются в git, можно
     применять к разным окружениям независимо.
   − Минус: требует настройки, конфигурации `alembic.ini`, создания
     таблиц `alembic_version`. Для проекта с TimescaleDB и hypertables
     миграции усложняются (нужно учитывать особенности TimescaleDB).

2. **SQL-скрипт инициализации (выбрано)**
   − Схема определяется в одном SQL-файле `deploy/init-db.sql`.
   − Скрипт выполняется при первом старте PostgreSQL через
     `docker-entrypoint-initdb.d`.
   − Все инструкции используют `IF NOT EXISTS` и `ON CONFLICT DO NOTHING`.

3. **Alembic + SQL-миграции**
   − Комбинация: Alembic хранит SQL-скрипты как миграции.
   − Минус: та же сложность настройки, что и вариант 1.

### Принятое решение

Использовать **один SQL-скрипт** `deploy/init-db.sql` с защитой от
повторного выполнения.

```sql
-- deploy/init-db.sql

CREATE TABLE IF NOT EXISTS metrics (
    id SERIAL NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metric_name VARCHAR(128) NOT NULL,
    -- ...
    PRIMARY KEY (id, timestamp)
);

-- Гипертаблица: если уже создана — ничего не делает
SELECT create_hypertable('metrics', 'timestamp',
    if_not_exists => TRUE,
    migrate_data => TRUE);

-- Данные: если уже есть запись с таким ID — пропускаем
INSERT INTO mitre_techniques (technique_id, ...) VALUES
    ('T1110', ...)
ON CONFLICT (technique_id) DO NOTHING;
```

Скрипт подключается в docker-compose:

```yaml
volumes:
  - ./init-db.sql:/docker-entrypoint-initdb.d/00-init.sql
```

### Как это работает

1. При **первом запуске** Docker создаёт том для PostgreSQL и запускает
   все SQL-файлы из `/docker-entrypoint-initdb.d/`.
2. При **перезапуске** том уже существует — скрипт не выполняется.
3. Все инструкции используют `IF NOT EXISTS` — повторное выполнение
   безопасно.

### Последствия

**Плюсы:**
- Простота: один файл, который можно прочитать и понять структуру БД.
- Нет зависимости от Alembic: не нужно настраивать, версионировать,
  применять миграции.
- TimescaleDB-специфичные операции (`create_hypertable`) проще в чистом SQL.

**Минусы:**
- **Нет версионирования схемы.** Изменения в `init-db.sql` не отслеживаются
  как миграции. При изменении схемы нужно применять SQL вручную через
  pgAdmin или psql.
- **Нет отката.** Нет механизма `down`-миграции — откат изменений схемы
  требует ручного SQL.
- **Только для разработки.** Для production с несколькими окружениями
  потребуется Alembic или аналог.
- **Alembic в зависимостях, но не настроен.** Лишняя зависимость.

### Рекомендации

На текущем этапе проекта (версия 0.1.0, одно окружение) SQL-only подход
оправдан. При появлении staging/production окружений или частых
изменениях схемы — перейти на Alembic.

### Связанные файлы

- `deploy/init-db.sql` — схема базы данных
- `infra_sentinel/core/models.py` — ORM-модели (дублируют SQL-схему)
- `deploy/docker-compose.yml` — подключение скрипта при старте
