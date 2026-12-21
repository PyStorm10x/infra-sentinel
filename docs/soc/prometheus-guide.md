# Prometheus и метрики: практическое руководство

От истории Prometheus и pull-модели до PromQL, чтения графиков Grafana и
метрик Infra-Sentinel. Документ для тех, кто только начинает работать с
мониторингом и хочет понимать, откуда берутся цифры на дашбордах.

## История и идея Prometheus

Prometheus появился в **2012 году** в компании SoundCloud (инженеры Мэтт
Пруд, Юлиус Вольц, Бьёрн Рабенштайн) как ответ на неудобства классических
систем мониторинга (Nagios, Zabbix): вместо активных проверок и центральной
базы — **pull-модель** и временные ряды с метками. В 2015 году проект был
анонсирован публично, в 2016 вошёл в CNCF, в 2018 получил статус graduated.
Сегодня Prometheus — стандарт de facto для cloud-native мониторинга, а его
язык запросов **PromQL** — lingua franca инженеров надёжности.

Ключевые идеи:

- **Pull-модель:** Prometheus сам приходит на HTTP-эндпоинт `/metrics` и
  забирает метрики. Приложению не нужно знать, куда их отправлять.
- **Метки (labels):** каждый ряд — имя метрики + набор пар ключ=значение.
  Это позволяет гибко фильтровать и агрегировать.
- **Простой текстовый формат** exposition: `cpu_percent{host="web-01"} 23.5`.
- **Независимость от хранилища приложений:** Prometheus хранит свои ряды
  отдельно (в проекте — 24 часа, `--storage.tsdb.retention.time=24h`).

## Как работает Prometheus в Infra-Sentinel

```text
Collector :9109/metrics ─┐
API :8000/metrics ───────┼─→ Prometheus (scrape 10s) ─→ Grafana /grafana/
node-exporter :9100 ─────┘
```

- **`deploy/prometheus.yml`** описывает три job: `infra-sentinel-api`,
  `infra-sentinel-collector`, `node-exporter`. Интервал опроса — 10 секунд,
  глобальный — 15 секунд.
- **Exporter** — сервис, отдающий метрики: Collector (свои Gauge/Counter),
  API (`prometheus-fastapi-instrumentator`), node-exporter (метрики хоста).
- **Job** — группа целей; имя job попадает в метку `job`, по ней удобно
  фильтровать в Grafana.
- **Retention** — 24 часа; для долгой истории метрик в проекте используется
  TimescaleDB (таблица `metrics`, гипертаблица), из которой SPA строит графики
  через `/api/v1/metrics/aggregate`.

Важно: в проекте **два пути метрик**. Prometheus + Grafana — для
инфраструктурного мониторинга и дашбордов; PostgreSQL/TimescaleDB — для
приложения (Dashboard, Metrics, Analyzer, Isolation Forest). Они не заменяют
друг друга.

## Типы метрик

| Тип | Поведение | Пример в проекте | Как считать |
|---|---|---|---|
| Counter | только растёт (сбрасывается при рестарте) | `network_bytes_sent_total`, `security_events_total`, `incidents_total` | `rate(...[5m])`, `increase(...[1h])` |
| Gauge | растёт и падает | `cpu_percent`, `memory_percent`, `disk_usage_percent`, `collector_up` | напрямую или `avg_over_time` |
| Histogram | бакеты распределения | `http_request_duration_seconds` (Instrumentator) | `histogram_quantile(0.95, ...)` |
| Summary | квантили на клиенте | — | — |

Правила:

- Counter сбрасывается при рестарте процесса — `rate()` это учитывает, ручная
  дельта — нет (отрицательную дельту нужно пропускать).
- Gauge не имеет смысла оборачивать в `rate()`.
- Histogram даёт квантили (p95, p99) через `histogram_quantile`; Summary —
  квантили, посчитанные приложением (их нельзя агрегировать между инстансами).

## PromQL: основы

PromQL — функциональный язык запросов к временным рядам. Базовые конструкции:

```promql
# Текущее значение CPU по хосту
cpu_percent{host="infrasentineldev"}

# Средняя загрузка CPU по всем хостам за 5 минут
avg_over_time(cpu_percent[5m])

# Скорость отправки байт (байт/с) — для Counter
rate(network_bytes_sent_total[5m])

# Прирост за час
increase(incidents_total{severity="HIGH"}[1h])

# Сумма по хостам
sum by (host) (rate(network_bytes_sent_total[5m]))

# Количество инцидентов по критичности
sum by (severity) (incidents_total)

# Доля ошибок HTTP 5xx
sum(rate(http_requests_total{status=~"5.."}[5m]))
/ sum(rate(http_requests_total[5m]))

# 95-й перцентиль времени ответа API
histogram_quantile(0.95,
  sum by (le) (rate(http_request_duration_seconds_bucket[5m])))

# Топ-5 хостов по CPU
topk(5, cpu_percent)

# Недоступные цели
up == 0

# Сравнение с прошлой неделей
cpu_percent offset 7d
```

Ключевые функции и операторы:

- `rate(v[5m])` — средняя скорость роста Counter в секунду за окно;
  `irate` — по двум последним точкам (более «дёрганый»).
- `increase(v[1h])` — прирост за период (примерно `rate * seconds`).
- `avg_over_time`, `max_over_time`, `min_over_time`, `sum_over_time`.
- `sum`, `avg`, `min`, `max`, `count`, `topk`, `quantile` с `by (...)` /
  `without (...)`.
- `histogram_quantile(φ, ...)` — квантиль по бакетам Histogram.
- `offset`, `@` — сдвиг во времени; `absent()` — проверка отсутствия ряда.

## Чтение графиков Grafana

- **Пила на Gauge** — нормальная нагрузка; тревожно устойчивое отклонение от
  обычного диапазона или тренд.
- **Ступенька на Counter** — норма (счётчик растёт); смотрите `rate()`, чтобы
  увидеть скорость.
- **Пропуски (gaps)** — экспортёр недоступен или не отдаёт данные; проверьте
  `up` и `collector_up`.
- **Резкий рост CPU + сети** — возможна атака или легитимная нагрузка
  (бэкап, деплой, компиляция).
- **Линейный рост памяти без спада** — потенциальная утечка.
- **Среднее vs перцентиль:** среднее скрывает пики; для latency смотрите p95/p99.
- **Легенда и единицы:** проверяйте, в каких единицах метрика (%, байты,
  секунды) и не перепутаны ли `bytes` и `bytes/s`.

## Типичные запросы для разбора инцидента

```promql
# Что было с CPU на хосте за последние 3 часа (сглаженно)
avg_over_time(cpu_percent{host="infrasentineldev"}[5m])

# Всплеск событий безопасности по типам
sum by (event_type) (rate(security_events_total[10m]))

# Аномалии по метрикам
sum by (metric_name) (anomalies_total)

# Доля событий, разобранных правилами, а не LLM
sum(rate(incidents_pattern_matched_total[1h]))
/ (sum(rate(incidents_pattern_matched_total[1h]))
   + sum(rate(incidents_llm_called_total[1h])))

# Инциденты по критичности за час
sum by (severity) (increase(incidents_total[1h]))

# Группы агрегации событий
sum(rate(incidents_aggregated_groups_total[1h]))
```

## Метрики Infra-Sentinel

**Collector** (`infra_sentinel/collector/metrics_export.py`):

- `cpu_percent{host}` — загрузка CPU, %.
- `memory_percent{host}`, `memory_total_mb{host}`, `memory_used_mb{host}`.
- `load_average_1m{host}` — load average за 1 минуту.
- `disk_usage_percent{host,mountpoint}` — заполнение разделов.
- `network_bytes_sent_total{host}`, `network_bytes_recv_total{host}` — Counter.
- `collector_up{host}` — 1, если цикл сбора работает.
- `security_events_total{event_type,severity,host}` — Counter.
- `anomalies_total{metric_name,host}` — Counter.
- `incidents_total{severity}` — Counter.
- `incidents_pattern_matched_total{event_type}`,
  `incidents_llm_called_total{event_type}` — Counter.
- `incidents_aggregated_events_total{window,min_count}`,
  `incidents_aggregated_groups_total` — Counter.

**API:** HTTP-метрики от `prometheus-fastapi-instrumentator` на `/metrics`
(`http_requests_total`, `http_request_duration_seconds_bucket` и др.).

## Алертинг в Prometheus

Правила алертинга описываются в YAML (Alertmanager в проекте не подключён —
алерты в Telegram отправляет Analyzer для HIGH/CRITICAL). Пример правила:

```yaml
groups:
  - name: infra-sentinel
    rules:
      - alert: HighCpuUsage
        expr: avg_over_time(cpu_percent[5m]) > 90
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "CPU > 90% на {{ $labels.host }} 5 минут"
      - alert: CollectorDown
        expr: collector_up == 0
        for: 2m
        labels:
          severity: critical
        annotations:
          summary: "Collector не отдаёт метрики"
```

Принципы: условие `for:` отсекает краткие пики, `severity` задаёт маршрут
уведомления, аннотации содержат контекст. Хорошее правило отвечает на вопрос
«что делать?», а не просто «что-то не так».

## Частые ошибки

- Применять `rate()` к Gauge — бессмысленно.
- Метки с высокой кардинальностью (IP, id, user) — тысячи рядов и перегрузка
  хранилища; используйте ограниченные значения (`host`, `severity`,
  `event_type`).
- Забыть проверить `up == 0` — падение экспортёра не видно на графиках.
- Ожидать, что метрики заменяют логи: для расследования нужны оба источника.
- Строить алерты на среднем значении вместо перцентиля или длительности.
- Хранить в Prometheus всё бессрочно: retention 24 часа в проекте — осознанный
  компромисс, долгая история лежит в TimescaleDB.

## Полезные команды

```bash
# Проверить, что отдаёт Collector
curl -s http://localhost:9109/metrics | head -40

# Проверить цели Prometheus (внутри сети compose)
curl -s http://prometheus:9090/api/v1/targets

# Проверить конкретный запрос
curl -s 'http://prometheus:9090/api/v1/query?query=cpu_percent'
```

См. также: [monitoring-basics.md](monitoring-basics.md),
[anomaly-detection.md](anomaly-detection.md),
[../knowledge/prometheus.md](../knowledge/prometheus.md),
[../knowledge/grafana.md](../knowledge/grafana.md).
