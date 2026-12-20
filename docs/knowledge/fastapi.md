# FastAPI: как устроен API Infra-Sentinel

## Что это

Асинхронный веб-фреймворк поверх Starlette и Pydantic. Описываете функции с
аннотациями типов — FastAPI сам разбирает параметры, валидирует тело, вызывает
обработчик и сериализует ответ, а также генерирует OpenAPI (`/openapi.json`,
Swagger `/docs`, ReDoc `/redoc`).

## Маршруты и роутеры

```python
router = APIRouter(prefix="/incidents", tags=["incidents"])

@router.get("", response_model=list[IncidentResponse])
async def get_incidents(...): ...
```

В `create_app()` роутеры подключаются с общим префиксом:

```python
app.include_router(incidents.router, prefix="/api/v1")
```

Путь = `/api/v1` + `/incidents` + `""`.

## Откуда берутся аргументы

| Объявление | Источник |
|---|---|
| `incident_id: int` при `/{incident_id}` | часть пути |
| `limit: int = Query(100, ge=1, le=1000)` | query-параметр `?limit=` |
| `status: str \| None = None` | query-параметр (опционально) |
| `data: AskRequest` | JSON-тело запроса |
| `x_api_key: str \| None = Header(alias="X-API-Key")` | заголовок |
| `session: AsyncSession = Depends(get_db_session)` | зависимость |
| `request: Request` | объект запроса (`request.app.state`) |

Выходные схемы задаются `response_model=...`: FastAPI сериализует по схеме,
а не отправляет внутреннее состояние ORM-объектов.

## Зависимости

```python
async def verify_admin_key(
    request: Request, x_api_key: str | None = Header(default=None, alias="X-API-Key")
):
    settings = request.app.state.settings
    if not x_api_key or not secrets.compare_digest(x_api_key, settings.admin_api_key):
        raise HTTPException(status_code=401, detail="...")
```

Подключение:

```python
@router.post("/{incident_id}/acknowledge", dependencies=[Depends(verify_admin_key)])
```

- `Depends` вызывает функцию до обработчика; результат можно получить как
  аргумент или игнорировать через `dependencies=[...]`.
- `get_db_session` — генератор с `yield`: коммит после `yield`, `rollback` при
  исключении, закрытие сессии в `finally`.

## Состояние приложения и lifespan

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.embedder = create_embedder(settings)
    task = asyncio.create_task(_background_reindex())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await asyncio.wait_for(asyncio.shield(task), 5.0)
```

- `app.state` хранит `settings`, `embedder`, `local_llm`, `embedder_reindex_lock`.
- Код до `yield` выполняется при старте, после — при остановке.
- Тяжёлые операции (индексация ChromaDB) запускаются в фоне, чтобы не
  задерживать старт.

## Фоновые задачи и middleware

- `BackgroundTasks`: `background_tasks.add_task(func, *args)` — выполняется
  после отправки ответа (например, переиндексация при смене провайдера).
- Middleware `@app.middleware("http")` может менять путь запроса. В проекте
  `_restore_api_prefix` возвращает `/api` путям `/v1/...`, снятым Traefik.

## Обработка ошибок

```python
raise HTTPException(status_code=404, detail="Инцидент не найден")
```

`HTTPException` внутри обработчика откатывает транзакцию зависимости.
Ошибки валидации FastAPI сам возвращает как `422`.

## Метрики и SSE

- Prometheus: `Instrumentator().instrument(app).expose(app, endpoint="/metrics")`.
- SSE-ответ: `StreamingResponse(generator(), media_type="text/event-stream")`
  с заголовками `Cache-Control: no-cache`, `X-Accel-Buffering: no`; формат
  `event: incident\ndata: {...}\n\n`, периодический keep-alive.

## Тестирование

```python
from fastapi.testclient import TestClient


def test_limit():
    with TestClient(app) as client:
        r = client.get("/api/v1/incidents", params={"limit": 0})
    assert r.status_code == 422
```

`TestClient` не подменяет БД: для успешных запросов подменяйте
`get_db_session` через `app.dependency_overrides` или мокайте `app.state`.

## Частые ошибки

- `Query(None)` без `ge/le` пропускает невалидные значения — задавайте границы.
- Проверка `if flag:` вместо `if flag is not None:` ломает булевы фильтры
  (значение `False`).
- Забытый `await session.execute` — запрос не выполняется.
- Тяжёлая синхронная работа прямо в обработчике блокирует event loop —
  используйте `asyncio.to_thread`.
