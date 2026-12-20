# ADR 021: CI/CD через GitHub Actions, Docker Hub и SSH-деплой

## Статус: Accepted
## Дата: 2026-12-20
## Авторы: Infra-Sentinel Team

### Контекст

Нужно автоматически проверять изменения, собирать образы всех сервисов и
обновлять рабочий сервер при пуше в `main`, не собирая образы на сервере и
не выполняя ручных команд.

### Рассмотренные варианты

1. **Ручной деплой (`git pull && docker compose up --build` на сервере)**
   − Минус: долго, ошибки незаметны, сборка на сервере нагружает CPU/RAM.

2. **CI только с тестами**
   − Минус: сломанный Dockerfile обнаруживается только на сервере.

3. **CI + публикация образов + SSH-деплой (выбрано)**
   − GitHub Actions: lint → test → build → publish → deploy → notify.

### Принятое решение

Workflow `.github/workflows/ci.yml`:

1. **lint** — `ruff check .` и `ruff format --check .`.
2. **test** — `pip install -e ".[dev]"` и `pytest -v --tb=short` (без сервисных
   контейнеров: тесты подменяют сессию БД).
3. **docker-build** — матрица `api`, `collector`, `analyzer`, `frontend`;
   сборка с кэшем GitHub Actions, smoke-тест импорта/наличия `index.html`.
4. **publish** — только при `push` в `main`: два тега на образ
   (`latest` и `${{ github.sha }}`) в Docker Hub
   (`pymstorm10x/infra-sentinel-<service>`).
5. **deploy** — `appleboy/ssh-action` в `/opt/infra-sentinel`:
   - `git pull --ff-only`;
   - `docker compose -f deploy/docker-compose.yml --env-file deploy/.env pull`;
   - `docker compose ... up -d --no-build`;
   - `docker compose ... ps`, `docker inspect infra-sentinel-frontend`.
6. **notify / notify-failure** — уведомления в Telegram об успехе/ошибке.

### Последствия

**Плюсы:**
- Любой сломанный код или Dockerfile ловится до деплоя.
- На сервере не выполняется сборка — только `pull` готовых образов.
- Тег `sha` позволяет понять, какой коммит в контейнере.
- Уведомления о результате в Telegram.

**Минусы:**
- Нужны секреты GitHub: `DOCKER_USERNAME`, `DOCKER_PASSWORD`, `HOST`, `USER`,
  `SSH_KEY`, `TELEGRAM_TO`, `TELEGRAM_TOKEN`.
- Деплой зависит от доступа к Docker Hub с сервера.
- `docker compose pull` тянет `latest`; откат требует явного тега `sha`.

### Связанные файлы

- `.github/workflows/ci.yml`
- `deploy/Dockerfile.api`, `deploy/Dockerfile.collector`,
  `deploy/Dockerfile.analyzer`, `frontend/Dockerfile`
- `deploy/docker-compose.yml`
