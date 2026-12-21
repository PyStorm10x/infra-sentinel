# Python: минимум для работы с Infra-Sentinel

## Откуда взялся Python

- **1989, Рождество:** Гвидо ван Россум (нидерландский программист из CWI)
  начал писать язык как хобби-проект на каникулах — «скучный рождественский
  проект». Название — в честь комедийного шоу **Monty Python's Flying Circus**,
  а не змей (это уже следствие).
- **1991:** Python 0.9.0 публикуется в alt.sources — уже с исключениями,
  функциями, модулями и типами.
- **2000:** Python 2.0 — сборка мусора для циклов, списковые включения,
  `unicode`. **2008:** Python 3.0 — обратно несовместимый разрыв (все строки —
  Unicode, `print` — функция).
- **2018:** Гвидо уходит с поста BDFL после спора о `:=` (walrus operator,
  PEP 572); управление переходит к Steering Council.
- **2022:** Python 3.11 — ускорение на 10–60% (специализирующий адаптивный
  интерпретатор, PEP 659). **2023–2024:** 3.12 (PEP 695, `type`-псевдонимы),
  3.13 (экспериментальный JIT и free-threaded сборка без GIL, PEP 703).
- Философия языка — **PEP 20 «The Zen of Python»**: `import this` в
  интерпретаторе. Оттуда же: «Readability counts», «Explicit is better than
  implicit», «There should be one — and preferably only one — obvious way to do
  it». Стиль кода — **PEP 8** (отступы 4 пробела, `snake_case`, длина строки).

## Версия и окружение

- Проект требует **Python 3.11+** (в Docker — `python:3.11-slim`).
- Виртуальное окружение изолирует зависимости:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\activate
pip install -e ".[dev]"          # editable-установка + dev-зависимости
python -c "import infra_sentinel; print('OK')"
```

`-e` оставляет пакет связанным с исходниками, `[dev]` добавляет pytest и ruff.

## Структура пакета

```
infra_sentinel/
├── api/        # FastAPI-приложение
├── analyzer/   # ML и LLM
├── collector/  # сбор метрик и логов
└── core/       # config, database, models
```

Запуск модуля: `python -m scripts.seed_demo` или
`uvicorn infra_sentinel.api.main:app` (слева путь импорта, справа объект).

## asyncio

Все сервисы асинхронные: один поток обслуживает много ожиданий сети/БД.

- `async def` — корутина; вызов не выполняет её, пока не будет `await`.
- `await asyncio.sleep(1)` отдаёт управление другим задачам; `time.sleep(1)`
  блокирует весь цикл событий.
- Блокирующие вызовы (psutil, `transformers`, `SentenceTransformer`) переносят
  в поток: `await asyncio.to_thread(func, *args)`.
- Параллельный запуск независимых задач:

```python
await asyncio.gather(task_a(), task_b(), return_exceptions=True)
```

`return_exceptions=True` не выбрасывает исключение, а возвращает его в
результате — падение одной задачи не останавливает остальные. Внутри каждой
задачи всё равно нужен свой `try/except` с логированием.

- `asyncio.create_task(coro)` запускает задачу в фоне; при остановке приложения
  задачу нужно отменить и дождаться (`wait_for(shield(task), timeout)`).
- `asyncio.Lock` защищает критическую секцию (например, переиндексацию при
  смене провайдера эмбеддингов).

## Типизация и Pydantic

- Аннотации типов (`str | None`, `list[int]`) используются FastAPI и Pydantic
  для валидации и генерации документации.
- Pydantic v2 — для схем API и настроек; dataclasses — для внутренних структур.

## Обработка ошибок и логирование

```python
import logging

logger = logging.getLogger(__name__)

try:
    ...
except Exception:
    logger.exception("Операция не удалась")
```

`logger.exception` пишет трассировку. В проекте формат логов:
`%(asctime)s [%(name)s] %(levelname)s: %(message)s`.

Шумные сторонние логгеры (`sqlalchemy.engine`, `httpx`, `sentence_transformers`,
`huggingface_hub`) приглушаются до `WARNING`, `chromadb.telemetry` — до `CRITICAL`.

## Полезные конструкции

| Конструкция | Зачем |
|---|---|
| `Path("docs").rglob("*.md")` | рекурсивный обход markdown-файлов |
| `asyncio.to_thread` | блокирующие вызовы без остановки event loop |
| `secrets.compare_digest(a, b)` | безопасное сравнение ключей |
| `contextlib.suppress(OSError)` | игнорировать ожидаемые ошибки |
| `Literal["gigachat", "local"]` | допустимые строковые значения |

## Частые ошибки

- Забытый `await` у корутины — функция не выполнится.
- `time.sleep` в async-коде — блокирует остальные запросы.
- Синхронный HTTP-клиент внутри `async def` — блокирует event loop.
- Гонка при переключении настроек в рантайме — решается проверкой актуальности
  объекта и блокировкой.
- `except Exception: pass` — ошибка исчезает из логов; используйте
  `logger.exception`.
- Изменяемый аргумент по умолчанию (`def f(items=[])`) — список один на все
  вызовы; используйте `None` и создавайте внутри.

## Как устроен Python внутри

- **Байткод и интерпретатор.** Исходник компилируется в байткод (кэш —
  `__pycache__/*.pyc`), который исполняет виртуальная машина CPython. Посмотреть
  байткод: `dis.dis(func)`.
- **GIL (Global Interpreter Lock).** В CPython одновременно байткод исполняет
  только один поток — поэтому потоки не ускоряют CPU-код, но отлично работают
  для I/O (сеть, диск, `asyncio.to_thread`). Обход: процессы
  (`multiprocessing`), C-расширения (NumPy/torch отпускают GIL), в 3.13 —
  экспериментальная free-threaded сборка.
- **Память.** Подсчёт ссылок (объект освобождается, когда счётчик дошёл до 0)
  плюс циклический сборщик мусора (`gc`) для ссылочных циклов. `sys.getrefcount`
  показывает число ссылок.
- **Области видимости — LEGB:** Local → Enclosing → Global → Builtins.
  Присваивание внутри функции создаёт локальную переменную, если не объявлено
  `global` / `nonlocal`.
- **Всё — объект:** функции, классы, модули, исключения. Класс — тоже объект,
  создаваемый метаклассом (`type` по умолчанию).
- **MRO (порядок разрешения методов).** При ромбовидном наследовании Python
  идёт по алгоритму C3-линеаризации; смотреть: `ClassName.__mro__` или
  `ClassName.mro()`.
- **Дескрипторы.** Если у атрибута класса есть `__get__`/`__set__`, Python
  вызывает их при доступе к атрибуту экземпляра. На дескрипторах построены
  `property`, `classmethod`, `staticmethod` и поля Pydantic.
- **`__slots__`** заменяет словарь экземпляра (`__dict__`) фиксированным
  набором полей — экономит память и ускоряет доступ, но запрещает добавлять
  новые атрибуты.
- **`__init__` vs `__new__`:** `__new__` создаёт объект, `__init__` его
  настраивает; `__new__` нужен, например, для неизменяемых типов и синглтонов.

## Интересные возможности языка

- **Генераторы** (`yield`) — ленивые последовательности, не держат всё в
  памяти; `yield from` делегирует подгенератору. Генераторное выражение
  `(x * x for x in data)` — как списковое включение, но без списка.
- **Сопрограммы** (`async def` / `await`) устроены похоже на генераторы: под
  капотом корутина приостанавливается и возобновляется; управляет этим цикл
  событий (`asyncio`).
- **Декораторы** — функции, принимающие функцию и возвращающие новую.
  `@functools.wraps(f)` сохраняет имя и docstring обёртки.
- **Контекстные менеджеры** (`with`) — протокол `__enter__`/`__exit__`;
  проще всего через `@contextlib.contextmanager` и `yield`. В проекте
  `contextlib.suppress` заменяет `try/except: pass` для ожидаемых ошибок.
- **`functools`:** `lru_cache`/`cache` (мемоизация), `cached_property`,
  `partial` (фиксация части аргументов), `reduce`.
- **`collections`:** `defaultdict` (значение по умолчанию), `Counter` (подсчёт
  частот), `deque` (быстрые вставки/удаления с концов), `namedtuple`.
- **`itertools`:** `chain`, `islice`, `groupby`, `batched` (3.12) — ленивые
  комбинаторы для потоков данных.
- **Структурное сопоставление** `match/case` (3.10) — не только по значению,
  но и по форме данных (`case [x, y]`, `case {"key": value}`).
- **`dataclasses`** — генерация `__init__`, `__eq__`, `__repr__` по аннотациям
  полей; в проекте для внутренних структур, а для API-схем — Pydantic v2.
- **Типизация:** `typing.Protocol` (структурная типизация без наследования),
  `TypedDict` (словарь с фиксированными ключами), `Literal` (набор допустимых
  значений), `TypeVar`/`Generic` (обобщения), `Annotated` (метаданные поверх
  типа — на нём построены зависимости FastAPI).
- **`pathlib`** вместо `os.path`: `Path("docs").rglob("*.md")`, `/` для склейки
  путей, `.read_text(encoding="utf-8")`.
- **f-строки** (3.6) с форматированием `f"{value:.2f}"`, отладочной формой
  `f"{x=}"` (выведет `x=42`) и вложенными выражениями.

## Полезные модули стандартной библиотеки

| Модуль | Зачем в проекте / вообще |
|---|---|
| `asyncio` | корутины, `gather`, `to_thread`, `Lock`, `create_task`, `timeout` |
| `contextlib` | `suppress`, `asynccontextmanager` (lifespan FastAPI) |
| `logging` | единый формат логов, `logger.exception` |
| `secrets` | `compare_digest` для безопасного сравнения API-ключа |
| `datetime` | `datetime.now(UTC)`, `timedelta`, парсинг ISO-времени |
| `pathlib` | пути к файлам и `docs/` |
| `re` | регулярные выражения в `PATTERNS` Collector |
| `json` | сериализация для Redis Pub/Sub, SSE, ChromaDB |
| `threading` | `Lock` в `LocalLLM` для сериализации генерации на CPU |
| `dataclasses` | внутренние структуры без валидации |
| `enum` | перечисления статусов и типов |
| `uuid` | идентификаторы |
| `subprocess` | вызов внешних команд (если нужно) |
| `unittest.mock` | `AsyncMock`, `MagicMock`, `patch` в тестах |

## Инструменты разработки

- **`venv`** — изолированное окружение; **`pip install -e ".[dev]"`** —
  editable-установка с dev-зависимостями из `pyproject.toml`.
- **`pyproject.toml`** — единый манифест проекта: зависимости, настройки
  ruff/pytest (в проекте `line-length = 100`, `asyncio_mode = "auto"`).
- **ruff** — быстрый линтер и форматтер на Rust (замена flake8 + isort +
  pyupgrade); правила отключаются в `[tool.ruff.lint] ignore`.
- **pytest** — тесты; `pytest-asyncio` с `asyncio_mode = "auto"` позволяет
  писать `async def test_...` без декораторов; фикстуры через `@pytest.fixture`.
- **`python -m`** — запуск модуля как скрипта (`python -m scripts.seed_demo`,
  `python -m ruff check .`, `python -m pytest`).

## Интересные факты

- В интерпретаторе есть пасхалка `import antigravity` — открывает комикс xkcd
  в браузере (в тестовом окружении лучше не запускать).
- `import this` печатает «Дзен Python»; `import __hello__` выводит
  `Hello world!`.
- `sys.intern("строка")` интернирует строку — одинаковые строки начинают
  ссылаться на один объект (экономия памяти).
- `python -O` отключает `assert` и включает оптимизации — поэтому проверки
  безопасности нельзя строить на `assert`.
- `PYTHONHASHSEED` управляет рандомизацией хешей строк (защита от коллизий);
  порядок элементов `set` не гарантирован.
- `bool` — подкласс `int`: `True + True == 2`, `isinstance(True, int)` — `True`.
- В Python есть «моржовый» оператор `:=` (присваивание внутри выражения):
  `if (n := len(items)) > 10:` — удобно в условиях и включениях.
