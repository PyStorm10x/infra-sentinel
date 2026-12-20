# Prometheus: метрики и PromQL

## Модель работы

Prometheus **сам опрашивает** цели (pull-модель) по HTTP-эндпоинту `/metrics`
с заданным интервалом. Каждое измерение — временной ряд
`имя_метрики{метка="значение"} значение timestamp`.

- **Job** — группа целей (например, `infra-sentinel-api`).
- **Scrape interval** — период опроса (`deploy/prometheus.yml`: 10–15 с).
- **Retention** — срок хранения (в проекте 24 часа, `--storage.tsdb.retention.time=24h`).
- **Exporter** — сервис, отдающий метрики в текстовом формате Prometheus.

## Цели в Infra-Sentinel

| Job | Адрес | Что даёт |
|---|---|---|
| `infra-sentinel-api` | `api:8000/metrics` | HTTP-метрики FastAPI, `security_events_total`, `incidents_total`, агрегация, аномалии |
| `infra-sentinel-collector` | `collector:9109/metrics` | CPU, память, диск, сеть, `collector_up` |
| `node-exporter` | `node-exporter:9100/metrics` | метрики хоста (Linux) |

## Типы метрик

| Тип | Смысл | Пример |
|---|---|---|
| **Counter** | только растёт (сбрасывается при рестарте) | `network_bytes_sent_total`, `security_events_total`, `incidents_total` |
| **Gauge** | может расти и падать | `cpu_percent`, `memory_percent`, `collector_up` |
| **Histogram** | распределение наблюдений по бакетам | длительность HTTP-запросов (`http_request_duration_seconds_bucket`) |
| **Summary** | квантили на клиенте | — |

Для Counter скорость считают через `rate()`, само значение — накопленное.

## PromQL: основы

```promql
# Текущее значение
cpu_percent

# Средняя скорость роста счётчика за 5 минут (в секунду)
rate(network_bytes_sent_total[5m])

# Сумма по всем хостам/меткам
sum(rate(http_requests_total[5m]))

# Группировка
sum by (severity) (incidents_total)

# Фильтр по метке
incidents_total{severity="HIGH"}

# Среднее и максимум CPU за 5 минут
avg_over_time(cpu_percent[5m])
max_over_time(cpu_percent[5m])

# Доля ошибок
sum(rate(http_requests_total{status=~"5.."}[5m]))
/ sum(rate(http_requests_total[5m]))

# Отсутствие данных (цель недоступна)
up == 0
```

Полезные функции: `rate`, `irate`, `increase`, `avg_over_time`, `max_over_time`,
`sum`, `avg`, `by`, `without`, `histogram_quantile(0.95, ...)`.

## Метрики проекта

- `cpu_percent`, `memory_percent`, `memory_total_mb`, `memory_used_mb`,
  `load_avg_1m`, `disk_usage_percent{host,mountpoint}`.
- `network_bytes_sent_total`, `network_bytes_recv_total` (Counter).
- `security_events_total{event_type,severity,host}`.
- `anomalies_total{metric_name,host}`.
- `incidents_total{severity}`.
- `incidents_pattern_matched_total{event_type}`,
  `incidents_llm_called_total{event_type}`.
- `incidents_aggregated_events_total{window,min_count}`,
  `incidents_aggregated_groups_total`.
- `collector_up` (1/0).

## Экспорт в коде

```python
from prometheus_client import Gauge, Counter, REGISTRY

CPU_PERCENT = Gauge("cpu_percent", "CPU usage %", ["host"], registry=REGISTRY)
CPU_PERCENT.labels(host=host).set(value)

EVENTS = Counter("security_events_total", "Events", ["event_type"], registry=REGISTRY)
EVENTS.labels(event_type=etype).inc()
```

В проекте используется отдельный `REGISTRY` в `metrics_export.py`, чтобы не
конфликтовать со стандартными метриками процесса.

## Частые ошибки

- Применять `rate()` к Gauge — бессмысленно (нужен Counter).
- Отрицательная дельта Counter (после рестарта) — `rate()` обрабатывает
  сбросы, а при ручном расчёте дельты нужно пропускать отрицательные значения.
- Высокая кардинальность меток (IP, user id в labels) — взрыв числа рядов;
  используйте только ограниченные множества (`severity`, `event_type`, `host`).
- Забытый `up == 0` — падение экспортёра не видно на графиках.
