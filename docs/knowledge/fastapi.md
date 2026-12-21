# FastAPI: как устроен API Infra-Sentinel

## Что это

Асинхронный веб-фреймворк поверх Starlette и Pydantic. Описываете функции с
аннотациями типов — FastAPI сам разбирает параметры, валидирует тело, вызывает
обработчик и сериализует ответ, а также генерирует OpenAPI (`/openapi.json`,
Swagger `/docs`, ReDoc `/redoc`).

## Откуда взялся FastAPI

- **2018:** аргентинский разработчик **Себастьян Рамирес (tiangolo)** выпускает
  FastAPI — ему нужен был фреймворк, который совместит скорость Flask и
  асинхронность Node.js, но с валидацией и документацией «из коробки».
- Стоит на двух столпах: **Starlette** (ASGI-инструментарий: роутинг, middleware,
  WebSocket, SSE; автор Том Кристи, 2018) и **Pydantic** (валидация и
  сериализация по типам; автор Сэмюэл Колвин).
- **2018–2019:** FastAPI быстро набирает популярность — он генерирует
  OpenAPI 3.0/3.1 из сигнатур функций, которых до него приходилось описывать
  вручную.
- **2023:** FastAPI 0.100+ полностью переходит на **Pydantic v2** (ядро
  валидации на Rust, ускорение в 5–50 раз), поддерживает `Annotated` для
  зависимостей.
- Название «Fast» — двойной смысл: высокая производительность (сопоставима с
  Node.js и Go благодаря Starlette + uvloop) и скорость разработки (меньше
  кода и автоматическая документация).
- **ASGI vs WSGI.** WSGI (2003) — синхронный интерфейс: один запрос — один
  поток. ASGI (2016) — асинхронный: поддерживает `async def`, WebSocket, SSE и
  долгоживущие соединения. FastAPI — ASGI-приложение, запускается через
  **Uvicorn** (ASGI-сервер; опционально `uvloop` + `httptools`).

## Как проходит запрос (по шагам)

1. Uvicorn принимает HTTP и превращает его в ASGI-события (`scope`, `receive`,
   `send`).
2. Middleware оборачивают запрос (в проекте `_restore_api_prefix` возвращает
   префикс `/api`, снятый Traefik).
3. Роутер находит обработчик по методу и пути (с учётом порядка объявления!).
4. FastAPI разбирает параметры пути/query/заголовки/тело и валидирует их
   через Pydantic; при ошибке — `422` со списком проблем.
5. Выполняются зависимости (`Depends`) — в порядке графа, с кэшированием.
6. Вызывается обработчик. Если это обычная `def` (не `async def`), FastAPI
   запускает её в пуле потоков (anyio), чтобы не блокировать цикл событий;
   `async def` исполняется прямо в цикле — внутри нельзя делать блокирующие
   вызовы без `asyncio.to_thread`.
7. Ответ сериализуется по `response_model` (Pydantic) и отправляется через
   `send`. `BackgroundTasks` выполняются уже после отправки ответа.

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

**Порядок маршрутов важен.** Маршруты проверяются по очереди, поэтому
статический путь должен объявляться раньше параметрического:
`/incidents/summary` до `/incidents/{incident_id}`, иначе `summary` попытается
превратиться в `int` и даст `422`. Аналогично `/incidents/search` должен идти
раньше `/{incident_id}`.

**Роутер** может задавать общие `prefix`, `tags` (группировка в Swagger),
`dependencies=[Depends(verify_admin_key)]` (проверка для всех маршрутов
роутера) и `responses={503: {...}}` (документирование ошибок).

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
- **Граф зависимостей.** Зависимость может сама зависеть от других (например,
  `verify_admin_key` зависит от `request`); FastAPI строит граф и разрешает его
  рекурсивно.
- **Кэширование.** В рамках одного запроса результат зависимости кэшируется по
  умолчанию (`use_cache=True`): если `get_db_session` запрошена двумя
  зависимостями, сессия создастся один раз. `Depends(fn, use_cache=False)`
  отключает кэш.
- **`Annotated`** (современный стиль, Pydantic v2): вместо значения по
  умолчанию тип и зависимость выносятся в аннотацию —
  `session: Annotated[AsyncSession, Depends(get_db_session)]`. Удобно
  переиспользовать алиас `DBSession = Annotated[...]`.
- **`dependency_overrides`** — штатный способ подменить зависимость в тестах:
  `app.dependency_overrides[get_db_session] = lambda: fake_session`. Не нужно
  патчить импорты.
- **`yield`-зависимости и исключения.** Код после `yield` выполняется всегда
  (в `finally`-подобном сценарии); `HTTPException` в обработчике или
  зависимости откатывает транзакцию, если `rollback` прописан в зависимость.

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
- **Порядок middleware** — «луковица»: первое добавленное выполняется первым
  на входе и последним на выходе. Встроенные `CORSMiddleware`, `GZipMiddleware`,
  `TrustedHostMiddleware` подключаются через `app.add_middleware(...)`.
- **`BackgroundTasks` vs `asyncio.create_task`.** `BackgroundTasks` привязана к
  запросу, выполняется в том же процессе после ответа и безопаснее для коротких
  задач (переиндексация, уведомление). `create_task` живёт до конца работы
  приложения (в проекте — `_background_reindex` в `lifespan`), её нужно
  отменять при остановке и держать ссылку, иначе задача может быть собрана
  сборщиком мусора.
- **`@app.on_event("startup")` устарел** — современный способ инициализации и
  очистки ресурсов — `lifespan` с `@asynccontextmanager`.

## Обработка ошибок

```python
raise HTTPException(status_code=404, detail="Инцидент не найден")
```

`HTTPException` внутри обработчика откатывает транзакцию зависимости.
Ошибки валидации FastAPI сам возвращает как `422`.

- `HTTPException` не ловится общим middleware и не логируется как падение —
  это штатный ответ.
- `RequestValidationError` (422) можно переопределить
  `@app.exception_handler(RequestValidationError)`, чтобы изменить формат
  ошибок.
- Неожиданные исключения по умолчанию дают `500` (в `TestClient` с
  `raise_server_exceptions=True` пробрасываются в тест). В проекте для
  внешних сбоев (GigaChat, локальная LLM, эмбеддинги) используется
  `503 Service Unavailable` с понятным `detail`.
- Полезно возвращать `from None` после `logger.exception(...)`, чтобы не
  тащить внутреннюю трассировку в ответ (как в `routers/docs.py`).

## Pydantic v2 в схемах

- `BaseModel` + аннотации типов — валидация и сериализация; `Field(...)`
  задаёт ограничения (`min_length`, `max_length`, `ge`, `le`), описание и
  значение по умолчанию.
- `model_dump()` / `model_dump_json()` — сериализация; `model_validate()` —
  разбор словаря/ORM-объекта (`model_config = ConfigDict(from_attributes=True)`).
- `field_validator` / `model_validator` — кастомные проверки; `Literal[...]` —
  допустимые строковые значения (например, `engine: Literal["gigachat","local"]`).
- Валидация происходит **до** входа в обработчик: невалидный JSON или
  нарушенное ограничение — это `422`, а не `500`.
- Схемы ответа (`response_model`) скрывают лишние поля ORM-моделей и служат
  контрактом для Swagger.

## Метрики и SSE

- Prometheus: `Instrumentator().instrument(app).expose(app, endpoint="/metrics")`.
- SSE-ответ: `StreamingResponse(generator(), media_type="text/event-stream")`
  с заголовками `Cache-Control: no-cache`, `X-Accel-Buffering: no`; формат
  `event: incident\ndata: {...}\n\n`, периодический keep-alive.
- `X-Accel-Buffering: no` нужен, чтобы nginx не буферизовал поток; без
  `Cache-Control: no-cache` прокси или браузер могут кэшировать поток.
- Генератор SSE должен сам ловить `asyncio.CancelledError` / `GeneratorExit`
  при отключении клиента и корректно завершать подписку на Redis Pub/Sub.

## OpenAPI и документация

- `/openapi.json` — машинное описание API (OpenAPI 3.1 в новых версиях),
  `/docs` — Swagger UI, `/redoc` — ReDoc.
- `FastAPI(title=..., version=..., description=...)` задаёт шапку; `tags`
  группируют эндпоинты; `summary` и `response_model` попадают в описание.
- В проекте Swagger доступен через Traefik по `/api/docs` (middleware
  восстанавливает префикс `/api`).
- `openapi_url=None`, `docs_url=None`, `redoc_url=None` отключают публикацию
  схемы, если API закрыто.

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

- `TestClient` — синхронная обёртка над `httpx`; `with TestClient(app)` запускает
  `lifespan` (старт/остановка), без `with` — нет. Поэтому в тестах без БД
  приложение создаётся через `create_app(settings=...)` и `app.state.embedder`
  подменяется вручную (см. `tests/api/test_docs_ask.py`).
- Для настоящей асинхронности: `httpx.AsyncClient(transport=ASGITransport(app=app))`
  и `await client.post(...)` — полезно, если нужны `await` в самом тесте.
- `app.dependency_overrides[verify_admin_key] = lambda: None` — отключить
  проверку ключа в тесте.
- `patch("chromadb.HttpClient")` / `patch("gigachat.GigaChat")` — изоляция от
  внешних сервисов; библиотеки импортируются лениво внутри функций, поэтому
  патч по месту импорта работает.
- `pytest` в проекте: `asyncio_mode = "auto"` — `async def test_*` не требует
  `@pytest.mark.asyncio`.

## Производительность

- Обработчики `async def` работают в одном цикле событий — блокирующие вызовы
  (psutil, `SentenceTransformer`, `transformers`, синхронный `GigaChat`)
  оборачиваются в `await asyncio.to_thread(...)`.
- Тяжёлые стартовые операции (загрузка моделей, индексация) выносятся в
  `lifespan`-фон или выполняются лениво при первом запросе (как `LocalLLM`).
- Несколько процессов: `uvicorn ... --workers N`; в Docker обычно один
  процесс на контейнер и горизонтальное масштабирование.
- `--proxy-headers` и `--forwarded-allow-ips` нужны за обратным прокси, чтобы
  FastAPI видел реальный IP клиента и схему.
- Тяжёлые ответы можно отдавать `ORJSONResponse` (быстрее стандартного
  `json`) и сжимать `GZipMiddleware` — но для API с большими данными лучше
  пагинация.
- `Uvicorn` таймауты: `--timeout-keep-alive` (по умолчанию 5 с) и
  `--limit-concurrency` защищают от медленных клиентов.

## Частые ошибки

- `Query(None)` без `ge/le` пропускает невалидные значения — задавайте границы.
- Проверка `if flag:` вместо `if flag is not None:` ломает булевы фильтры
  (значение `False`).
- Забытый `await session.execute` — запрос не выполняется.
- Тяжёлая синхронная работа прямо в обработчике блокирует event loop —
  используйте `asyncio.to_thread`.
- Маршрут `/{id}` объявлен раньше `/search` — статический путь перехватывается
  как параметр.
- Обработчик `def` (не `async def`), который сам вызывает `await` — синтаксическая
  ошибка; и наоборот, `async def` с `time.sleep` или синхронным HTTP-клиентом
  блокирует весь сервер.
- Мутация ORM-объекта после возврата `response_model` или до коммита: сессия
  закрывается после ответа, а изменения без `await session.commit()` теряются.
- `Depends` с изменяемым состоянием (например, кэш) на уровне модуля вместо
  `app.state` — несколько воркеров не увидят общий кэш.
- `BackgroundTasks` не гарантируют выполнение при падении процесса — для
  критичных задач нужна очередь (Redis Streams и т.п.).

## Интересные факты

- FastAPI — один из самых быстрорастущих Python-фреймворков в опросах
  JetBrains и Stack Overflow; в бенчмарках TechEmpower стабильно в верхней
  части Python-фреймворков.
- Документация Swagger UI — это не отдельный генератор: FastAPI собирает
  OpenAPI-схему из сигнатур и Pydantic-моделей прямо при старте приложения.
- `TestClient` внутри использует `httpx` — поэтому `raise_server_exceptions`,
  `params`, `json`, `headers` работают как в httpx.
- В `FastAPI()` можно передать собственный `default_response_class=ORJSONResponse`
  и `docs_url=None` для продакшена.
- Встроенная команда `fastapi dev` (CLI) сама поднимает Uvicorn с
  автоперезагрузкой, а `fastapi run` — для продакшена; в проекте запуск идёт
  через `uvicorn infra_sentinel.api.main:app`.
- `app.state` — не магия FastAPI, а обычный `starlette.datastructures.State`
  (объект, где атрибуты хранятся в словаре); именно там удобно держать
  долгоживущие синглтоны: `settings`, `embedder`, `local_llm`, кэши.
