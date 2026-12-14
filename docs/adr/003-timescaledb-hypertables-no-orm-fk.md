# ADR 003: TimescaleDB Hypertables и отсутствие ForeignKey в ORM

## Статус: Accepted
## Дата: 2026-12-13
## Авторы: Infra-Sentinel Team

### Контекст

TimescaleDB — расширение PostgreSQL для эффективной работы с временными рядами.
Оно работает через **гипертаблицы** — обычные таблицы PostgreSQL, разбитые на
части (chunks) по времени.

Гипертаблица накладывает ограничение: первичный ключ **обязан** включать колонку
партиционирования (timestamp). Поэтому таблица `metrics` имеет составной ключ:

```sql
PRIMARY KEY (id, timestamp)
```

Это создаёт проблему для SQLAlchemy ORM: стандартный `ForeignKey` может ссылаться
только на **одну** колонку, а не на составной ключ.

### Рассмотренные варианты

1. **Обычный `ForeignKey("metrics.id")`**
   − Простой и стандартный подход.
   − Минус: TimescaleDB отклонит такой FK, потому что `id` — не уникальный сам по
     себе (одна и та же метрика может быть записана в разные моменты времени).

2. **Составной `ForeignKey` в SQL**
   − Можно добавить FK из двух колонок.
   − Минус: SQLAlchemy не умеет создавать составные FK через ORM-декораторы,
     нужно писать сырой SQL. Это усложняет миграции и чтение кода.

3. **`primaryjoin` через строковое условие (выбрано)**
   − ORM-связь задаётся через строковый `primaryjoin="Metric.id == foreign(Anomaly.metric_id)"`.
   − Это сообщает SQLAlchemy, как связывать таблицы, но **не создаёт** FK-ограничение
     на уровне базы данных.

### Принятое решение

Использовать `primaryjoin` для связей, где FK невозможен, и обычные
`ForeignKey` там, где таблица-родитель имеет одноколоночный первичный ключ.

```python
# Anomaly → Metric: primaryjoin (составной PK у metrics)
metric = relationship(
    "Metric",
    back_populates="anomalies",
    primaryjoin="foreign(Anomaly.metric_id) == Metric.id"
)

# Incident → SecurityEvent: обычный ForeignKey (одноколоночный PK)
raw_event = relationship(
    "SecurityEvent",
    back_populates="incidents"
)
# SQLAlchemy автоматически создаёт FK на security_events.id
```

### Последствия

**Плюсы:**
- TimescaleDB-гипертаблица работает корректно с составным PK.
- Код ORM читается без сырого SQL.
- Связи через `relationship()` работают для чтения (загрузок `anomaly.metric`).

**Минусы:**
- **Целостность данных не enforced на уровне БД.** Если удалить Metric,
  Anomaly ссылающийся на него, останется «сиротой». ORM не защитит от этого.
- `primaryjoin` — строка, ошибки в ней обнаруживаются только при выполнении запроса.
- При рефакторинге имён моделей можно сломать связь без предупреждения линтера.

### Рекомендации

Для критичных связей (Incident → SecurityEvent, Incident → Anomaly) используется
обычный `ForeignKey` — они защищены БД. Для связи Anomaly → Metric целостность
поддерживается логикой приложения: `Anomaly.metric_id` заполняется при создании
аномалии, и удаление Metric происходит только через каскад.

### Связанные файлы

- `infra_sentinel/core/models.py` — определение моделей
- `deploy/init-db.sql` — SQL-схема с составным PK
