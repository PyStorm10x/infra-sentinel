# FastAPI: от адреса в браузере до строки в PostgreSQL

Разберём запрос, который нужен [странице инцидентов](../../frontend/src/pages/IncidentsPage.tsx). Для первых двух проверок достаточно запустить API, для чтения данных нужна ещё и база со схемой. [Варианты запуска](../infrastructure.md) · [Справочник API](../api/api-reference.md).

## 1. Где начинается выполнение

```bash
python -m uvicorn infra_sentinel.api.main:app --reload --port 8000
```

Команда выполняется из корня репозитория после установки зависимостей. `python -m` запускает модуль из текущего окружения Python. Слева от двоеточия — путь импорта, справа — имя объекта. По смыслу Uvicorn делает `from infra_sentinel.api.main import app`. `--reload` перезапускает процесс при изменении кода; это режим разработки.

- **Uvicorn** слушает порт, принимает HTTP-запросы и вызывает Python-приложение по стандарту ASGI. ASGI — соглашение о том, как сервер передаёт приложению данные запроса и получает ответ.
- **FastAPI** сопоставляет метод и путь с функцией, собирает её аргументы, проверяет входные данные и готовит ответ.
- **Pydantic** описывает структуру данных и проверяет их во время выполнения. Сам Python не отклонит строку только потому, что аргумент помечен как `int`.
- **SQLAlchemy** строит запросы и связывает строки БД с объектами Python. **asyncpg** передаёт команды PostgreSQL по сети.

Откройте [main.py](../../infra_sentinel/api/main.py) с конца. `app = create_app()` вызывается при импорте модуля, а не при каждом запросе. Фабрика создаёт объект FastAPI, сохраняет настройки в `app.state.settings`, подключает middleware `_restore_api_prefix`, группы маршрутов (`metrics`, `security`, `incidents`, `anomalies`, `status`, `settings`, `docs`) и сбор HTTP-метрик (`/metrics`). Фабрику можно вызвать отдельно с другими настройками, например в тесте.

В `lifespan` код до `yield` выполняется при старте экземпляра приложения, после — при завершении. При старте создаётся `app.state.embedder = create_embedder(settings)` и запускается фоновая задача `_background_reindex`: переиндексация ChromaDB (`reindex_chroma`) и индексация документации (`index_docs`) выполняются в двух независимых `try/except`, чтобы сбой одной не блокировал другую. При остановке задача отменяется с ожиданием до 5 секунд. Не путайте этот `yield` с выдачей сессии **на один запрос** в `get_db_session`.

Middleware `_restore_api_prefix` нужен из-за Traefik: роутер `sentinel-api` снимает префикс `/api` (`stripPrefix`), поэтому запрос `GET /api/v1/incidents` приходит в FastAPI как `/v1/incidents`. Middleware возвращает `/api` путям, начинающимся с `/v1` (и ровно `/v1`), чтобы работали маршруты, Swagger и прямые вызовы без Traefik.

## 2. Как найти обработчик по URL

Откройте `/docs` на сервере API (порт 8000 локально, через Traefik — `/docs` на домене). Swagger UI строит формы по `/openapi.json`. Выберите `GET /api/v1/incidents`, нажмите **Try it out**, задайте `status=OPEN`, `limit=5`, затем **Execute**. Получится запрос:

```http
GET /api/v1/incidents?status=OPEN&limit=5 HTTP/1.1
```

Путь складывается из трёх строк, находящихся в двух файлах:

| Где | Фрагмент | Результат |
|---|---|---|
| `create_app` | `include_router(..., prefix="/api/v1")` | Общая версия API |
| [routers/incidents.py](../../infra_sentinel/api/routers/incidents.py) | `APIRouter(prefix="/incidents")` | Группа операций с инцидентами |
| `get_incidents` | `@router.get("")` | GET списка без дополнительного суффикса |

`@router.get` — декоратор: при определении функции он регистрирует соответствие между адресом и функцией. Не надо вызывать `get_incidents()` вручную. `tags` группируют операции в Swagger, но не меняют URL.

### Откуда берутся аргументы

| Запись в Python | Откуда значение | Пример |
|---|---|---|
| `incident_id: int` при пути `/{incident_id}` | Часть пути | `/incidents/42` → число 42 |
| `status: str \| None = Query(None, ...)` | После `?` в URL | Без параметра получится `None` |
| `limit: int = Query(100, ge=1, le=1000)` | Там же | Строка `5` станет числом 5 |
| `data: IncidentAcknowledge` | JSON в теле POST | `{"acknowledged_by":"web-ui"}` |
| `Header(..., alias="X-API-Key")` в [deps.py](../../infra_sentinel/api/deps.py) | HTTP-заголовок | Проверяется для записи |
| `session: AsyncSession = Depends(get_db_session)` | Результат другой функции | Клиент сессию не передаёт |

`str | None` перечисляет допустимые типы. Именно значение по умолчанию разрешает опустить параметр. `ge` и `le` задают включительные границы. У `status` есть текстовое описание, но нет перечисления допустимых строк: неизвестный статус может дать пустой список, а не ошибку валидации.

### Дополнительные эндпоинты и фоновые задачи

- **`GET /api/v1/metrics/aggregate`** — агрегация временных рядов через `time_bucket` (10s/1m/5m/1h в зависимости от `hours`), `AVG/MAX/MIN`, группировка по bucket и host.
- **`GET /api/v1/status`** — проверка БД, Redis, ChromaDB, LLM, Telegram и свежести данных collector/analyzer.
- **`GET /api/v1/incidents/stream`** — SSE из Redis Pub/Sub `sentinel.incidents.new` с keep-alive каждые 15 секунд и заголовками `Cache-Control: no-cache`, `X-Accel-Buffering: no`.
- **`POST /api/v1/incidents/search`** — семантический поиск top-5 в ChromaDB + опциональный ответ GigaChat.
- **`POST /api/v1/settings/embedding-provider`** (admin) — меняет `settings.embedding_provider`/`local_embedding_model`, пересоздаёт `app.state.embedder = create_embedder(settings)` и ставит `_reindex_after_switch` в `BackgroundTasks`. Фоновая задача под `asyncio.Lock` проверяет актуальность embedder'а, запускает `reindex_chroma(force=True)` (при `DimensionMismatchError` — с `recreate=True`) и `index_docs(force=True)`.
- **`POST /api/v1/docs/ask`** — RAG-чат по документации: эмбеддинг вопроса через `app.state.embedder`, поиск top-6 в `project_docs` (до 1200 символов на фрагмент), при несовпадении `stored_id` с фактическим провайдером — фоновая переиндексация `docs/`, генерация GigaChat-2 (`engine="gigachat"`, `max_tokens=1600`) или `LocalLLM` (`engine="local"`). Подробно — [ADR 017](../adr/017-docs-rag-chat-local-llm.md).

## 3. Что происходит в обработчике

Упрощённый вариант запроса для выбранных параметров:

```python
stmt = (
    select(Incident).where(Incident.status == "OPEN").order_by(Incident.timestamp.desc()).limit(5)
)
result = await session.execute(stmt)
return result.scalars().all()
```

1. `Incident` — класс из [core/models.py](../../infra_sentinel/core/models.py). На уровне класса `Incident.status == "OPEN"` строит условие SQL, а не сравнивает два значения в памяти. У конкретного объекта `incident.status` уже будет строкой.
2. `select`, `where`, `order_by` и `limit` пока лишь описывают запрос. В исходнике поэтому важно присваивание `stmt = stmt.where(...)`: метод возвращает новый вариант выражения.
3. В `await session.execute(stmt)` начинается работа с базой. Пока драйвер ждёт сеть, цикл событий может обслуживать другие запросы. `async def` сам по себе не запускает отдельный поток и не ускоряет вычисления.
4. `scalars()` берёт первый элемент каждой результирующей строки — здесь объект `Incident`. `all()` собирает результаты. Если выбрать две отдельные колонки, `scalars()` отбросит вторую.
5. `response_model=list[IncidentResponse]` задаёт внешний контракт. FastAPI формирует ответ по [схеме](../../infra_sentinel/api/schemas.py), а не отправляет внутреннее состояние объекта SQLAlchemy. Время в JSON передаётся строкой.

Эквивалент по смыслу: `SELECT * FROM incidents WHERE status = 'OPEN' ORDER BY timestamp DESC LIMIT 5`. Сортировка нужна **до** ограничения: нужны пять последних открытых инцидентов, а не открытые среди пяти последних вообще. В коде значения передаются через SQLAlchemy, собирать SQL конкатенацией строк не нужно.

## 4. Почему в POST нет явного commit

В [core/database.py](../../infra_sentinel/core/database.py) найдите `get_db_session`. Движок управляет подключениями, фабрика создаёт сессии, а сессия отслеживает изменения объектов в пределах единицы работы. `Depends(get_db_session)` поручает FastAPI вызвать зависимость и передать обработчику значение из `yield`.

Для `POST /api/v1/incidents/{incident_id}/acknowledge`:

1. `dependencies=[Depends(verify_admin_key)]` запускает проверку, хотя её результат не нужен как аргумент. Правило доступа описано в [ADR-012](../adr/012-access-model.md).
2. Обработчик ищет объект. `scalar_one_or_none()` ожидает ноль или одну строку; при отсутствии выбрасывается `HTTPException(404, ...)`.
3. Меняются `status`, `acknowledged_by` и `acknowledged_at`. Время берётся на сервере, имя передаёт клиент. Это подпись операции, а не подтверждённая личность пользователя.
4. `flush()` отправляет накопленные изменения в БД внутри транзакции. `refresh()` перечитывает объект. Ни одна из операций не заменяет `commit()`.
5. При нормальном завершении зависимость продолжает выполнение после `yield` и вызывает `commit()`. При исключении выполняется `rollback()`. В Collector нет FastAPI-зависимости: там сохранением управляет сам сборщик.

Повторный POST сейчас заново записывает время и автора. Чтобы проверить сохранение, после одной операции на тестовом инциденте отдельно запросите его по ID. Не используйте реальные инциденты для экспериментов.

## 5. Проверьте границы контракта

| Запрос | Ожидаемый результат | Что проверяет |
|---|---|---|
| `GET /health` | `200`, JSON со статусом | Работу процесса, без запроса к БД |
| `GET /api/v1/incidents?limit=0` | `422`, в `detail` указан `limit` | Проверку параметров до выполнения SQL |
| `GET /api/v1/incidents?limit=1` | `200`, массив из нуля или одного объекта при доступной БД | Драйвер, схему, сериализацию |
| `GET /api/v1/incidents/abc` | `422` | Преобразование части пути в число |
| `GET /api/v1/incidents/42` при отсутствии записи | `404` | Ветка бизнес-логики после SQL |

Минимальный тест, не требующий заполнять базу:

```python
from fastapi.testclient import TestClient
from infra_sentinel.api.main import app


def test_incident_limit_has_lower_bound():
    with TestClient(app) as client:
        response = client.get("/api/v1/incidents", params={"limit": 0})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "limit"]
```

`TestClient` вызывает приложение без отдельного Uvicorn. Это не подмена PostgreSQL: для успешного чтения нужны тестовая БД или подмена `get_db_session` через `app.dependency_overrides`. В тестах `session.execute` асинхронный, `session.add` синхронный. Старые проверки, ожидающие `401` на чтение списка, расходятся с ADR-012: такой запрос доходит до базы.

## 6. Пример изменения: фильтр резервных разборов

Ниже вариант расширения, **не действующий параметр**. Поле `llm_fallback` уже хранится в модели, поэтому добавлять колонку не нужно. В сигнатуру `get_incidents` можно добавить:

```python
llm_fallback: bool | None = (Query(None, description="Отбор по резервной классификации"),)
```

Перед `session.execute`:

```python
if llm_fallback is not None:
    stmt = stmt.where(Incident.llm_fallback == llm_fallback)
```

Проверка `if llm_fallback:` была бы ошибкой: она не различает «показать только обычные разборы» (`False`) и «показать всё» (`None`). Проверьте в Swagger три случая на двух записях с разными флагами. Затем передайте параметр из React и включите его в ключ кэша, как описано в [руководстве по интерфейсу](../../frontend/README.md). Если меняется только фильтр, схема ответа остаётся прежней.

Дальше: [зависимости FastAPI](https://fastapi.tiangolo.com/tutorial/dependencies/) · [асинхронный SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html) · [сбор данных](collector.md).
