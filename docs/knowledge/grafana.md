# Grafana

## Роль в проекте

Grafana визуализирует данные Prometheus (метрики) и Loki (логи). Запускается
контейнером `grafana/grafana:latest`, данные — в томе `grafana_data`,
доступ — через Traefik по пути `/grafana/`.

## Доступ и sub-path

- `GF_SERVER_ROOT_URL=%(protocol)s://%(domain)s/grafana/`
- `GF_SERVER_SERVE_FROM_SUB_PATH=true`
- Traefik-роутер `sentinel-grafana`: `PathPrefix(/grafana)` **без** `stripPrefix`.

Если добавить `stripPrefix=/grafana`, Grafana начнёт редиректить на
`/grafana/grafana/...` — цикл редиректов. Это ключевое отличие от API, где
`stripPrefix=/api` используется.

Логин/пароль задаются `GRAFANA_ADMIN_USER` и `GRAFANA_ADMIN_PASSWORD`,
регистрация отключена (`GF_USERS_ALLOW_SIGN_UP=false`).

## Provisioning

Каталог `deploy/grafana/provisioning/` монтируется в
`/etc/grafana/provisioning`; при старте Grafana автоматически создаёт
datasources:

```yaml
datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
  - name: Loki
    type: loki
    access: proxy
    url: http://loki:3100
```

- `access: proxy` — запросы идут через сервер Grafana (браузер не обращается
  к внутренним сервисам напрямую).
- URL — имена сервисов Compose (`prometheus`, `loki`).

## Панели и запросы

- **Time series** — график метрики: PromQL-запрос, например
  `avg_over_time(cpu_percent[5m])` или
  `sum by (severity) (increase(incidents_total[1h]))`.
- **Stat/Gauge** — текущее значение (`up`, `collector_up`, последний CPU).
- **Logs** — запрос к Loki: `{service="api"} |= "ERROR"` или
  `{severity="HIGH"}` (метки из JSON-строки инцидента).
- **Table** — табличное представление.

Переменные дашборда (`$host`, `$metric`) подставляются в запросы; интервал
обновления задаётся в правом верхнем углу (auto/5s/1m).

## Чтение графиков

- Резкий рост Counter → `rate()` покажет всплеск скорости.
- Пропуски (gaps) → экспортёр недоступен или нет данных; проверьте `up`.
- Gauge с пилой → нормальная нагрузка; аномалия — устойчивое отклонение от
  исторического диапазона.
- Сравнивайте с логами Loki по времени: инциденты пишутся JSON-строкой в лог
  `infra-sentinel.incidents`.

## Диагностика

```bash
docker compose -f deploy/docker-compose.yml logs --tail 100 grafana
# Проверить, что datasources подхватились:
docker compose -f deploy/docker-compose.yml exec grafana \
  ls /etc/grafana/provisioning/datasources
```

| Симптом | Причина |
|---|---|
| 404 на `/grafana/` | неверный роутер/сеть Traefik |
| цикл редиректов | лишний `stripPrefix` или неверный `GF_SERVER_ROOT_URL` |
| «No data» | неверный URL datasource, пустая БД Prometheus, нет меток |
| Datasource не создан | файл не смонтирован или ошибка YAML в provisioning |

## Полезные ссылки

- PromQL: [docs/knowledge/prometheus.md](prometheus.md)
- Логи: [docs/knowledge/loki-promtail.md](loki-promtail.md)
- Основы мониторинга: [docs/soc/prometheus-guide.md](../soc/prometheus-guide.md)
