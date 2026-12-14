# 🛡️ Infra-Sentinel

> Платформа мониторинга инфраструктуры и AI-анализа инцидентов безопасности.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Infra-Sentinel** собирает метрики и события безопасности с хостов, обнаруживает аномалии машинным обучением (Isolation Forest), анализирует инциденты через LLM (GigaChat) с привязкой к техникам MITRE ATT&CK и показывает всё на собственном дашборде и в Grafana.

## Возможности

- 📊 **Сбор метрик** — CPU, память, диск, сеть; хранение в TimescaleDB
- 🤖 **Детекция аномалий** — Isolation Forest помечает отклонения от нормы
- 🧠 **AI-разбор инцидентов** — LLM классифицирует угрозу, предлагает действия и технику MITRE; при недоступности модели работает запасное правило (`llm_fallback`)
- 🗂️ **RAG по MITRE ATT&CK** — поиск техник в векторном хранилище ChromaDB
- 🚨 **Алертинг** — Telegram-уведомления о HIGH/CRITICAL инцидентах
- 📈 **Дашборды** — собственный React-интерфейс + Grafana за под-путём
- 📝 **Логи** — Loki + Promtail собирают логи всех контейнеров

## Демо

![Дашборд Infra-Sentinel](docs/img/dashboard.png)

## Архитектура

```text
                    +----------------------+
                    |       Browser        |
                    +----------+-----------+
                               |
                               | HTTP (port 80)
                               v
                    +----------------------+
                    |        Nginx         |
                    |  единая точка входа  |
                    +----------+-----------+
                               |
          +--------------------+--------------------+
          |                    |                    |
          v                    v                    v
   +-------------+     +--------------+     +--------------+
   |  Frontend   |     |   API :8000  |     |   Grafana    |
   |  (SPA, /)   |     |  (/api/v1)   |     | (/grafana/)  |
   +-------------+     +------+-------+     +------+-------+
                              |                    |
                              v                    v
                     db / redis /          prometheus /
                     chromadb              loki
```

Внутренние зависимости (уровень 2):
- **API** → db (PostgreSQL + TimescaleDB), redis, chromadb
- **Collector** → /var/log, db, redis
- **Analyzer** → db, redis, chromadb
- **Grafana** → prometheus, loki

## Стек технологий

| Слой | Технология | Зачем |
|------|-----------|-------|
| **Бэкенд** | FastAPI + SQLAlchemy 2.0 (async) | REST API, асинхронная работа с БД |
| **База данных** | PostgreSQL + TimescaleDB | Метрики и события с таймсериями |
| **Кэш** | Redis 7 | Кэширование и очереди |
| **LLM** | GigaChat API | Анализ инцидентов, генерация эмбеддингов |
| **ML** | scikit-learn (Isolation Forest) | Детекция аномалий в метриках |
| **Векторная БД** | ChromaDB 0.6 | RAG-поиск по техникам MITRE ATT&CK |
| **Фронтенд** | React 19 + Vite + TypeScript + TanStack Query | SPA-дашборд |
| **Метрики** | Prometheus + Grafana | Сбор и визуализация |
| **Логи** | Loki + Promtail | Сбор и анализ логов |
| **Алертинг** | Telegram Bot API | Уведомления о критичных инцидентах |
| **Контейнеры** | Docker Compose | Оркестрация 13 сервисов |
| **CI/CD** | GitHub Actions | Линтинг, тесты, сборка образов |

## Сервисы и порты

| Сервис | Порт | Назначение | Доступ |
|--------|------|-----------|--------|
| **Nginx** | 80 | Reverse proxy — единая точка входа | наружу |
| **API** | 8000 (внутр.) | REST API + Swagger UI (`/docs`) | через nginx |
| **Frontend** | — | React SPA | через nginx |
| **Grafana** | 3000 (внутр.) | Дашборды | через nginx `/grafana/` |
| **PostgreSQL** | 5432 | TimescaleDB | наружу (dev-only) |
| **Redis** | 6379 | Кэш и очереди | наружу (dev-only) |
| **ChromaDB** | 8001 → 8000 | Векторное хранилище RAG | наружу (dev-only) |
| **Collector** | 9109 | Эндпоинт метрик Prometheus | наружу (dev-only) |
| **pgAdmin** | 5050 → 80 | Управление БД | наружу (dev-only) |
| **Prometheus** | 9090 (внутр.) | Сбор метрик | только внутри сети |
| **Loki** | 3100 (внутр.) | Хранилище логов | только внутри сети |

> **Примечание:** пробросы db/redis/chromadb/collector/pgAdmin упрощают разработку и отладку. Для production-деплоя их следует убрать, оставив единственную точку входа — nginx.

## Быстрый старт

```bash
# 1. Клонировать репозиторий
git clone <repo-url>
cd infra-sentinel

# 2. Скопировать шаблон конфигурации и заполнить переменные:
#    ADMIN_API_KEY, GIGACHAT_AUTH_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
cp .env.example .env

# 3. Запустить весь стек
docker compose -f deploy/docker-compose.yml up -d --build
```

**Проверка работоспособности:**

| Что | Где |
|-----|-----|
| Интерфейс | http://localhost/ |
| Swagger UI | http://localhost/docs |
| Grafana | http://localhost/grafana/ (admin/admin) |

```bash
# Публичные GET-эндпоинты (ключ не нужен)
curl http://localhost/health
# → {"status": "healthy", "version": "0.1.0", "environment": "development"}

curl http://localhost/api/v1/metrics
curl http://localhost/api/v1/security/events

# Принятие инцидента к сведению — требует API-ключ из .env
curl -X POST \
     -H "X-API-Key: $ADMIN_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{"acknowledged_by":"admin"}' \
     http://localhost/api/v1/incidents/1/acknowledge
```

> Переменную `ADMIN_API_KEY` нужно экспортировать в оболочку (`export ADMIN_API_KEY=...`) или подставить вручную — из `.env` в shell она не подхватывается сама.

## Модель доступа

Чтение — публичное, мутации — под API-ключом (подробности в [ADR-012](docs/adr/012-access-model.md)):

| Метод | Эндпоинты | Ключ |
|-------|-----------|------|
| GET | `/health`, `/api/v1/metrics`, `/api/v1/security/events`, `/api/v1/incidents` | не нужен |
| POST | `/api/v1/metrics`, `/api/v1/incidents/{id}/acknowledge` | `X-API-Key` |

## Документация для разработчиков

[Все разделы и маршруты чтения](docs/INDEX.md) · [Локальный стенд и диагностика](docs/infrastructure.md)

| Задача | Руководство |
|---|---|
| Проследить HTTP-запрос от URL до транзакции | [FastAPI, Pydantic и SQLAlchemy](docs/services/api.md) |
| Понять, откуда берутся измерения и события | [Collector, psutil и Prometheus](docs/services/collector.md) |
| Разобрать путь от данных до уведомления | [Isolation Forest, RAG и GigaChat](docs/services/analyzer.md) |
| Настроить локальный интерфейс, изменить таблицу или добавить страницу | [React, TypeScript, Vite и TanStack Query](frontend/README.md) |

### Справочные материалы

1. **[docs/getting-started.md](docs/getting-started.md)** — пошаговый старт с нуля
2. **[docs/architecture/overview.md](docs/architecture/overview.md)** — как устроена система
3. **[docs/data-model.md](docs/data-model.md)** — модели базы данных
4. **[docs/api/api-reference.md](docs/api/api-reference.md)** — спецификация API
5. **[docs/adr/README.md](docs/adr/README.md)** — 13 архитектурных решений (ADR)

## Разработка

```bash
# Установка зависимостей
pip install -e ".[dev]"

# Запуск тестов
pytest

# Линтинг и форматирование
ruff check .
ruff format --check .

# Запуск API локально (без Docker)
uvicorn infra_sentinel.api.main:app --reload --port 8000
```

## Лицензия

[MIT](LICENSE)
