# Разработка Infra-Sentinel

## Установка

```bash
git clone <repo-url>
cd infra-sentinel
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -c "import infra_sentinel; print('OK')"
```

## Скрипты (pyproject.toml)

```bash
# Линтинг + формат
ruff check .
ruff format .

# Тесты (90 штук)
pytest -v --tb=short

# Docker Compose
docker compose -f deploy/docker-compose.yml up -d --build
```

## Локальный запуск API

```bash
uvicorn infra_sentinel.api.main:app --reload --port 8000
# Docs: http://localhost:8000/docs
```

## Структура

```
infra_sentinel/
├── api/   # FastAPI маршруты
├── analyzer/ # ML + LLM
├── collector/ # Сбор метрик и логов
└── core/    # Настройки, БД, модели
```

## Линтинг

- Ruff: `select = ["E", "F", "W", "I", "N", "B", "A", "C4", "SIM", "UP"]`
- Игнор: `E501` (длина строки), `B008` (Depends в аргументах)
- Форматтер: `ruff format .`

## Тестирование

- `TestClient` позволяет вызвать API без запуска Uvicorn, но сам по себе не подменяет БД. Для изолированного теста обработчика подменяют зависимость `get_db_session`. [Пример проверки валидации](services/api.md).
- `pytest -v --tb=short`
- Модули: `tests/api/`, `tests/collector/`, `tests/analyzer/`

## Docker per service

- База: `python:3.11-slim`
- System deps: `gcc, libpq-dev`
- Health check через Python (curl нет)
- [Сеть, тома и режимы запуска](infrastructure.md)

## Добавить зависимость

```bash
pip install "new-package>=x.y.z"
# Добавить в pyproject.toml [project] dependencies
```

## Часто задаваемые вопросы

**Hot-reload в Docker?**
Сам по себе bind mount делает файлы доступными процессу, но не перезапускает его. Для автоматической перезагрузки используйте локальный `uvicorn --reload` и [Vite](../frontend/README.md). Для проверки собранного образа используйте `docker compose -f deploy/docker-compose.yml up -d --build api`.

**Как обновить схему БД?**
Ручной через `init-db.sql` с `IF NOT EXISTS`. Миграций нет — ADR-010.

**Добавить новое LLM?**
Требует изменений в `llm_agent.py` и схемы prompts. Пока только GigaChat.