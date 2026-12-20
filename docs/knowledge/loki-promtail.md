# Loki и Promtail

## Что это

- **Loki** (`grafana/loki:3.0.0`) — система хранения и поиска логов,
  индексирует **метки**, а не весь текст. Запросы — на языке LogQL.
- **Promtail** (`grafana/promtail:3.0.0`) — агент, который читает логи
  контейнеров через Docker API и отправляет их в Loki.

Конфигурация: `deploy/loki/loki-config.yaml`,
`deploy/promtail/promtail-config.yaml`. Тома: `loki_data`,
`promtail_positions`.

## Как работает Promtail в проекте

```yaml
scrape_configs:
  - job_name: docker-containers
    docker_sd_configs:
      - host: unix:///var/run/docker.sock
        refresh_interval: 15s
```

- `docker_sd_configs` — автообнаружение контейнеров через Docker API; новый
  сервис появляется в Loki без перезапуска Promtail.
- `relabel_configs`:
  - пропуск служебных контейнеров (`promtail`, `portainer`);
  - метка `service` = имя compose-сервиса;
  - метка `container` = имя контейнера;
  - метка `project` = имя compose-проекта.
- `pipeline_stages`:
  - `docker: {}` — разбор строк Docker;
  - `timestamp` — извлечение времени (RFC3339Nano и fallback-форматы);
  - `regex` + `json` — из строки инцидента вида
    `2026-... [logger] INFO: {"id": ...}` извлекается JSON-объект, затем
    поля `severity`, `incident_type`, `status` становятся **метками**.

Метки позволяют в Grafana фильтровать инциденты без regex по тексту:
`{severity="HIGH"}`, `{service="api"}`.

## Формат логов приложения

`infra_sentinel` пишет:

```text
2026-12-20 10:00:00,123 [infra-sentinel.incidents] INFO: {"id": 42, "severity": "HIGH", ...}
```

Агент Analyzer (`_emit_incident_log`) выводит JSON-строку в логгер
`infra-sentinel.incidents`; Promtail извлекает JSON и метки. Остальные
строки проходят без меток — это нормально.

## LogQL: примеры

```logql
# Все логи сервиса api
{service="api"}

# Ошибки
{service="api"} |= "ERROR"

# Инциденты высокой критичности
{severity="HIGH"}

# Подсчёт по уровню за 5 минут
sum by (severity) (count_over_time({severity=~".+"}[5m]))

# Поиск по слову в логах analyzer
{service="analyzer"} |= "LLM"
```

- `|=` — содержит подстроку, `|~` — regex, `!=` — не содержит.
- `{метка="значение"}` — селектор потока (обязателен).
- `count_over_time`, `rate`, `sum by` — агрегации.

## Проверка

```bash
docker compose -f deploy/docker-compose.yml logs --tail 50 promtail loki
# Позиции чтения
docker compose -f deploy/docker-compose.yml exec promtail cat /positions/positions.yaml
# Доступность Loki
docker compose -f deploy/docker-compose.yml exec api \
  python -c "import urllib.request; print(urllib.request.urlopen('http://loki:3100/ready').status)"
```

## Частые ошибки

- Контейнеры не видны: нет доступа к `/var/run/docker.sock` у Promtail.
- Логи есть, меток нет: формат строки не совпал с regex (например, JSON не в
  конце строки).
- Позиции потеряны при пересоздании контейнера без тома — логи могут
  продублироваться или пропуститься; том `promtail_positions` решает это.
- Loki не стартует из-за прав на каталог данных — проверьте `loki-config.yaml`.
- Слишком много меток (уникальные id в метках) — кардинальность; в проекте
  метки ограничены `service`, `container`, `project`, `severity`,
  `incident_type`, `status`.
