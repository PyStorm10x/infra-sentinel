# SQLAlchemy 2.0 async

## Что это

ORM и SQL-инструментарий для Python. В проекте используется асинхронный режим
с драйвером `asyncpg` (`postgresql+asyncpg://...`).

## Движок, фабрика сессий, зависимость

```python
engine = create_async_engine(settings.database.url, pool_pre_ping=True)
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)

async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

- `expire_on_commit=False` — после `commit()` объекты остаются доступными
  (не нужен дополнительный `SELECT`).
- `yield` отдаёт сессию обработчику; коммит/откат выполняются после него.
- Одна сессия — одна единица работы на запрос.

## Запросы

```python
from sqlalchemy import select

stmt = (
    select(Incident)
    .where(Incident.status == "OPEN")
    .order_by(Incident.timestamp.desc())
    .limit(50)
)
result = await session.execute(stmt)
incidents = result.scalars().all()
```

- `select(...)` строит выражение; выполняется только `await session.execute(stmt)`.
- `where`, `order_by`, `limit` возвращают новый объект — присваивайте результат.
- `scalars()` берёт первую колонку каждой строки (ORM-объект).
- `scalar_one_or_none()` — ноль или одна строка; иначе исключение.
- Значения передаются через параметры SQLAlchemy — конкатенация строк не нужна.

### Фильтры

```python
if status is not None:
    stmt = stmt.where(Incident.status == status)
if q:
    stmt = stmt.where(Incident.title.ilike(f"%{q}%"))
```

Проверяйте `is not None`, а не `if flag:`, чтобы не потерять `False`.

### Агрегаты и сырой SQL

```python
from sqlalchemy import func, text

stmt = select(func.count()).select_from(SecurityEvent).where(...)
```

Для TimescaleDB `time_bucket` удобно использовать `text()` с bind-параметрами
(`:metric_name`, `:since`), либо `func.time_bucket`.

## Запись и изменения

```python
session.add(Metric(...))          # синхронно
await session.flush()             # отправить INSERT, получить id
await session.refresh(obj)        # перечитать поля
await session.commit()            # зафиксировать транзакцию
```

В Collector и Analyzer сессии создаются вручную (без FastAPI-зависимости):
`async with async_session_factory() as session: ... await session.commit()`.

## Модели и связи

```python
class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    raw_event_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
```

- `Mapped[...]` и `mapped_column(...)` — стиль SQLAlchemy 2.0.
- Связь без FK (из-за составного PK hypertable) задаётся `primaryjoin`:

```python
anomalies = relationship(
    "Anomaly",
    primaryjoin="Metric.id == foreign(Anomaly.metric_id)",
    viewonly=True,
)
```

- Каскадное удаление комментариев: `cascade="all, delete-orphan"`.

## Частые ошибки

- `MissingGreenlet` — обращение к не загруженной ленивой связи в async-коде;
  используйте `selectinload` или явный запрос.
- Забытый `await session.commit()` — данные не сохранятся (если сессия не
  управляется зависимостью с коммитом).
- Долгая транзакция с сетевыми вызовами (LLM) — держит соединение; лучше
  вынести вызовы из транзакции.
- `session.add` — синхронный метод, его не нужно `await`.
- Массовые операции — `session.add_all` / `insert().values(...)`, а не
  добавление в цикле с `commit()` на каждом шаге.
