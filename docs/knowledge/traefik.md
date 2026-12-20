# Traefik и маршрутизация

## Роль Traefik

Traefik — reverse proxy и edge-роутер для Docker. Он обнаруживает контейнеры
через Docker-провайдера и настраивает маршруты по **лейблам**. В проекте это
единая точка входа: TLS, маршрутизация SPA, API, Swagger, Grafana.

## Как это устроено

1. Traefik запущен в Docker-сети `${TRAEFIK_NETWORK:-web}` и подключён к
   entrypoint'ам (`websecure` с certresolver'ом).
2. Сервисы проекта публикуют лейблы `traefik.enable=true` и правила роутеров.
3. Контейнер должен быть подключён к сети Traefik (сеть `web` в compose).

## Лейблы проекта

### API

```yaml
labels:
  - traefik.enable=true
  - traefik.http.routers.sentinel-api.rule=Host(`${SENTINEL_DOMAIN}`) && PathPrefix(`/api`)
  - traefik.http.routers.sentinel-api.entrypoints=${TRAEFIK_ENTRYPOINT}
  - traefik.http.routers.sentinel-api.tls.certresolver=${TRAEFIK_CERTRESOLVER}
  - traefik.http.routers.sentinel-api.middlewares=sentinel-strip-api
  - traefik.http.middlewares.sentinel-strip-api.stripprefix.prefixes=/api
  - traefik.http.services.sentinel-api.loadbalancer.server.port=8000
```

Traefik снимает `/api`: запрос `GET /api/v1/incidents` приходит в FastAPI как
`GET /v1/incidents`. Middleware `_restore_api_prefix` в API возвращает `/api`
для путей `/v1/...`.

### Swagger, метрики, health

Отдельный роутер `sentinel-docs` для `/docs`, `/redoc`, `/openapi.json`,
`/metrics`, `/health` → `api:8000` (без stripPrefix).

### Grafana

```yaml
- traefik.http.routers.sentinel-grafana.rule=Host(`${SENTINEL_DOMAIN}`) && PathPrefix(`/grafana`)
```

`stripPrefix` **не** используется: Grafana сама работает под sub-path
(`GF_SERVER_ROOT_URL=%(protocol)s://%(domain)s/grafana/`,
`GF_SERVER_SERVE_FROM_SUB_PATH=true`). Иначе получится цикл редиректов.

### Frontend

`sentinel-web`: `Host(SENTINEL_DOMAIN)` → `frontend:80`.

## nginx внутри фронтенда

`frontend/nginx.conf` (в образе — `/etc/nginx/templates/default.conf.template`):

- `location / { try_files $uri $uri/ /index.html; }` — SPA-роутинг;
- `/health` и `/api/` проксируются на `api:8000` с заголовками
  `Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto`;
- `X-API-Key` не подставляется (ключ передаёт браузер из `localStorage` или
  dev-прокси Vite).

## SSE и буферизация

Для `GET /api/v1/incidents/stream` важно, чтобы прокси не буферизовал и не
сжимал поток: у роутера API нет middleware `compress`/buffering; API отдаёт
`X-Accel-Buffering: no` и keep-alive каждые 15 секунд.

## Диагностика

```bash
# Сеть Traefik существует?
docker network ls | grep -i traefik

# Лейблы контейнера
docker inspect infra-sentinel-api --format '{{json .Config.Labels}}' | grep traefik

# Логи Traefik (если доступны)
docker logs <traefik-container> --tail 100
```

| Симптом | Причина |
|---|---|
| 404 на `/api/...` | контейнер не в сети Traefik или неверное правило/лейбл |
| 502 | Traefik не может достучаться до `api:8000` (порт/сеть) |
| Grafana в цикле редиректов | лишний `stripPrefix` у `/grafana` |
| SSE не обновляется | буферизация/сжатие на прокси |
| `/v1/...` 404 при прямом вызове API | отсутствует `_restore_api_prefix` или запрос идёт в обход |

## Traefik vs nginx

| | Traefik | nginx |
|---|---|---|
| Конфигурация | лейблы Docker, автодискавери | конфиг-файлы, reload |
| TLS | встроенный ACME | certbot/внешний |
| В проекте | внешний edge (пользовательский) | внутри образа frontend |

См. [ADR 013](../adr/013-nginx-grafana-subpath.md).
