# Docker и Docker Compose

## Основные понятия

- **Образ** — неизменяемая файловая система с приложением и зависимостями
  (собирается по `Dockerfile`).
- **Контейнер** — запущенный экземпляр образа.
- **Том (volume)** — хранилище данных вне контейнера (переживает пересоздание).
- **Сеть** — виртуальная сеть, в которой контейнеры находят друг друга по именам
  сервисов.

## Сервисы Infra-Sentinel

`deploy/docker-compose.yml` описывает:

| Сервис | Образ / сборка | Назначение |
|---|---|---|
| `db` | `timescale/timescaledb:latest-pg16` | PostgreSQL + TimescaleDB |
| `redis` | `redis:7-alpine` | Pub/Sub |
| `chromadb` | `chromadb/chroma:0.6.0` | векторное хранилище |
| `api` | `deploy/Dockerfile.api` | FastAPI + RAG |
| `collector` | `deploy/Dockerfile.collector` | метрики и логи |
| `analyzer` | `deploy/Dockerfile.analyzer` | ML + LLM |
| `prometheus` | `prom/prometheus:latest` | сбор метрик |
| `node-exporter` | `prom/node-exporter:latest` | метрики хоста |
| `loki` | `grafana/loki:3.0.0` | логи |
| `promtail` | `grafana/promtail:3.0.0` | доставка логов |
| `grafana` | `grafana/grafana:latest` | дашборды |
| `frontend` | `frontend/Dockerfile` | React SPA + nginx |
| `pgadmin` | `dpage/pgadmin4:latest` | профиль `debug` |

Сети: `sentinel-net` (bridge, внутренняя) и `web` (external, имя
`${TRAEFIK_NETWORK:-web}`). Порты наружу публикует только Traefik.

## Команды

```bash
docker compose -f deploy/docker-compose.yml config --services
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.yml ps
docker compose -f deploy/docker-compose.yml logs -f --tail 100 api
docker compose -f deploy/docker-compose.yml exec -T api python -m scripts.seed_demo
docker compose -f deploy/docker-compose.yml down          # без -v — тома сохранятся
```

- `--env-file` передаёт переменные для подстановки `${...}` в YAML.
- `env_file` внутри сервиса передаёт переменные процессу; `environment`
  переопределяет их (приоритет выше).
- `-T` отключает TTY (нужно для неинтерактивных команд).

## Dockerfile: типовые шаги

```dockerfile
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates gcc libpq-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu .
COPY infra_sentinel/ scripts/ docs/ ./
COPY deploy/entrypoint-ca.sh /usr/local/bin/entrypoint-ca.sh
ENTRYPOINT ["/usr/local/bin/entrypoint-ca.sh"]
CMD ["uvicorn", "infra_sentinel.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- Слои кэшируются: сначала зависимости, потом код.
- `--no-install-recommends` уменьшает образ.
- CPU-only torch экономит гигабайты.

## Healthcheck и зависимости

```yaml
depends_on:
  db:
    condition: service_healthy
```

- `depends_on` с `condition: service_healthy` ждёт healthcheck.
- API healthcheck — `python -c "import urllib.request; ..."` (curl нет).
- Collector/Analyzer проверяют файл-маркер `/tmp/*-alive`.

## Монтирование в Collector

```yaml
volumes:
  - /proc:/host/proc:ro
  - /var/log:/var/log:ro
environment:
  PROCFS_PATH: /host/proc
```

`pid: host` и read-only монтирование позволяют читать метрики хоста и
`auth.log` без привилегий записи.

## Тома проекта

`tsdb_data`, `redis_data`, `chroma_data`, `prometheus_data`, `loki_data`,
`grafana_data`, `promtail_positions`, `hf_cache`.

`hf_cache` (`/root/.cache/huggingface`) общий для `api` и `analyzer`, чтобы
модели эмбеддингов и локальной LLM скачивались один раз.

## Частые ошибки

- `localhost` внутри контейнера — это сам контейнер; используйте имена
  сервисов (`db`, `redis`, `chromadb`).
- Изменение `init-db.sql` не применяется к существующему тому.
- `down -v` удаляет данные.
- Забытый `--env-file deploy/.env` — пустые `${SENTINEL_DOMAIN}` и т. п.
- Сборка на сервере занимает RAM/CPU — в CI образы публикуются в Docker Hub,
  а деплой делает `pull` + `up --no-build`.
