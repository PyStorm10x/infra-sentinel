# Python: минимум для работы с Infra-Sentinel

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
