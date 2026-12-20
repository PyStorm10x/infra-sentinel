# Git, GitHub Actions, pytest и ruff

## Git: рабочий минимум

```bash
git status --short
git diff
git log --oneline -10
git add path/to/file
git commit -m "feat(scope): краткое описание"
git pull --ff-only
```

- Коммиты в проекте — по Conventional Commits: `feat(about): ...`,
  `fix(api): ...`, `ci: ...`, `docs: ...`.
- `--ff-only` не создаёт merge-коммит при подтягивании изменений.
- Не коммитьте `.env`, секреты, `node_modules`, `dist/`, `__pycache__`.
- Не выполняйте `push`/`reset`/`rebase` без явной необходимости.

## pytest

```bash
pytest -v --tb=short
pytest tests/api/test_docs_ask.py -q
pytest tests/analyzer -q
```

- `pyproject.toml`: `asyncio_mode = "auto"` (async-тесты без декоратора),
  `testpaths = ["tests"]`.
- `TestClient` вызывает FastAPI без Uvicorn, но не подменяет БД — подменяйте
  `get_db_session` через `app.dependency_overrides`.
- Для внешних сервисов используйте `AsyncMock`, `MagicMock`, `monkeypatch`.
- `tmp_path` — временный каталог для тестов файлов (например, чтение логов).
- Проверяйте границы контракта: `limit=0` → `422`, невалидный `engine` → `422`.

## ruff

```bash
ruff check .
ruff check --fix .
ruff format .
ruff format --check .
```

- `select = ["E", "F", "W", "I", "N", "B", "A", "C4", "SIM", "UP"]`
- `ignore = ["E501", "B008"]`, `line-length = 100`.
- `I` — сортировка импортов, `UP` — современный синтаксис Python,
  `B` — баги, `SIM` — упрощения.

## GitHub Actions (`.github/workflows/ci.yml`)

Пайплайн:

1. **lint** — `ruff check .`, `ruff format --check .`.
2. **test** — `pip install -e ".[dev]"`, `pytest -v --tb=short`.
3. **docker-build** — матрица `api`, `collector`, `analyzer`, `frontend`,
   сборка и smoke-тест образа.
4. **publish** — только `push` в `main`: Docker Hub
   `pymstorm10x/infra-sentinel-<service>`, теги `latest` и `${{ github.sha }}`.
5. **deploy** — `appleboy/ssh-action`: в `/opt/infra-sentinel`
   `git pull --ff-only`, `docker compose ... pull`, `up -d --no-build`, `ps`.
6. **notify / notify-failure** — Telegram-уведомления.

Секреты репозитория: `DOCKER_USERNAME`, `DOCKER_PASSWORD`, `HOST`, `USER`,
`SSH_KEY`, `TELEGRAM_TO`, `TELEGRAM_TOKEN`.

### Отладка CI

- Логи шага в GitHub Actions → раскрыть шаг.
- Локально повторить: `ruff check . && ruff format --check . && pytest`.
- Для Docker-сборки: `docker build -f deploy/Dockerfile.api -t test-api .`.
- Если падает `docker-build` на импорте — проверьте, что новые файлы попали в
  `COPY` Dockerfile.

См. [ADR 021](../adr/021-ci-cd-docker-hub-deploy.md).
