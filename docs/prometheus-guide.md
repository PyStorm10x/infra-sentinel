# Prometheus и метрики: практическое руководство

## Как работает Prometheus

Prometheus периодически опрашивает HTTP-эндпоинты `/metrics` (pull-модель) и
сохраняет временные ряды. Каждый ряд — имя метрики и набор меток:

```text
cpu_percent{host="web-01",source="collector"} 23.5
```

- **Exporter** — сервис, отдающий метрики (Collector, node-exporter, API).
- **Job** — группа целей, заданная в `deploy/prometheus.yml`.
- **Scrape interval** — интервал опроса (10–15 секунд).
- **Retention** — срок хранения (в проекте 24 часа).

## Типы метрик

| Тип | Поведение | Пример в проекте | Как считать |
|---|---|---|---|
| Counter | только растёт | `network_bytes_sent_total` | `rate(...[5m])` |
| Gauge | растёт и падает | `cpu_percent`, `memory_percent` | напрямую или `avg_over_time` |
| Histogram | бакеты распределения | `http_request_duration_seconds` | `histogram_quantile(0.95, ...)` |
| Summary | квантили | — | — |

Counter сбрасывается при рестарте процесса — `rate()` это учитывает, ручная
дельта — нет (отрицательную дельту нужно пропускать).

## PromQL: основные запросы

```promql
# Текущее значение CPU
cpu_percent

# Скорость отправки байт (байт/с)
rate(network_bytes_sent_total[5m])

# Суммарный трафик по всем хостам
sum by (host) (rate(network_bytes_sent_total[5m]))

# Количество инцидентов по критичности
sum by (severity) (incidents_total)

# Инциденты HIGH за последний час (прирост)
increase(incidents_total{severity="HIGH"}[1h])

# Доля ошибок HTTP
sum(rate(http_requests_total{status=~"5.."}[5m]))
/ sum(rate(http_requests_total[5m]))

# Средний и максимальный CPU за 5 минут
avg_over_time(cpu_percent[5m])
max_over_time(cpu_percent[5m])

# Недоступные цели
up == 0
```

Ключевые функции: `rate` (скорость роста Counter в секунду), `increase`
(прирост за период), `avg_over_time` / `max_over_time`, `sum`, `avg`, `by`,
`without`.

## Чтение графиков Grafana

- **Пила на Gauge** — нормальная нагрузка; тревожно устойчивое отклонение от
  обычного диапазона или тренд.
- **Ступенька на Counter** — норма; смотрите `rate()`, чтобы увидеть скорость.
- **Пропуски (gaps)** — экспортёр недоступен или не отдаёт данные; проверьте
  `up` и `collector_up`.
- **Резкий рост CPU + сети** — возможна атака или легитимная нагрузка
  (бэкап, деплой, компиляция).
- **Линейный рост памяти без спада** — потенциальная утечка.

## Типичные запросы для разбора инцидента

```promql
# Что было с CPU на хосте за последние 3 часа
avg_over_time(cpu_percent{host="web-01"}[5m])

# Всплеск событий безопасности по типам
sum by (event_type) (rate(security_events_total[10m]))

# Аномалии по метрикам
sum by (metric_name) (anomalies_total)

# Доля событий, разобранных правилами, а не LLM
sum(rate(incidents_pattern_matched_total[1h]))
/ (sum(rate(incidents_pattern_matched_total[1h])) + sum(rate(incidents_llm_called_total[1h])))
```

## Метрики Infra-Sentinel

- Collector: `cpu_percent`, `memory_percent`, `memory_total_mb`,
  `memory_used_mb`, `load_avg_1m`, `disk_usage_percent{host,mountpoint}`,
  `network_bytes_sent_total`, `network_bytes_recv_total`, `collector_up`.
- API/Analyzer: `security_events_total{event_type,severity,host}`,
  `anomalies_total{metric_name,host}`, `incidents_total{severity}`,
  `incidents_pattern_matched_total{event_type}`,
  `incidents_llm_called_total{event_type}`,
  `incidents_aggregated_events_total{window,min_count}`,
  `incidents_aggregated_groups_total`.

## Частые ошибки

- Применять `rate()` к Gauge — бессмысленно.
- Метки с высокой кардинальностью (IP, id) — тысячи рядов; используйте
  ограниченные значения (`host`, `severity`, `event_type`).
- Забыть проверить `up == 0` — падение экспортёра не видно на графиках.
- Ожидать, что метрики заменяют логи: для расследования нужны оба источника.
