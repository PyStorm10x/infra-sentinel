# ADR 009: Prometheus Metrics Export из Collector

## Статус: Accepted
## Дата: 2026-12-13
## Авторы: Infra-Sentinel Team

### Контекст

Prometheus — система мониторинга, которая работает по принципу **pull** (запросов):
она сама приходит и забирает метрики у приложений по расписанию.

Каждое приложение должно открыть HTTP-эндпоинт и отдавать метрики в специальном
текстовом формате:

```
# HELP cpu_percent Процент загрузки CPU
# TYPE cpu_percent gauge
cpu_percent{host="myserver"} 2.7
```

Prometheus опрашивает этот эндпоинт (обычно каждые 15 секунд) и сохраняет
значения у себя. Grafana потом рисует графики из данных Prometheus.

### Рассмотренные варианты

1. **FastAPI для эндпоинта метрик**
   − Минус: поднимать весь веб-фреймворк ради одного пути `/metrics` — избыточно.

2. **Синхронный HTTP-сервер из стандартной библиотеки (выбрано)**
   − Простой `http.server.HTTPServer` — один путь, одна функция.
   − Работает в отдельном потоке, не блокируя async-циклы сбора.

3. **Отправка метрик push-методом (pushgateway)**
   − Минус: Prometheus не умеет эффективно опрашивать push-системы,
     и метрики теряются при перезапуске collector.

### Принятое решение

Использовать библиотеку `prometheus_client` с отдельным `CollectorRegistry`
и синхронным HTTP-сервером в фоновом потоке.

#### Типы метрик

Два типа метрик, которые важно не путать:

**Gauge (измеритель)** — значение может расти и падать:
```python
CPU_PERCENT = Gauge(
    "cpu_percent",
    "Процент загрузки CPU",
    labelnames=["host"],
    registry=REGISTRY,
)
# Обновление:
CPU_PERCENT.labels(host="server1").set(45.2)
```

**Counter (счётчик)** — значение только растёт:
```python
SECURITY_EVENTS_TOTAL = Counter(
    "security_events_total",
    "Собранные события безопасности",
    labelnames=["event_type", "severity", "host"],
    registry=REGISTRY,
)
# Обновление:
SECURITY_EVENTS_TOTAL.labels(
    event_type="ssh_failed_login", severity="WARNING", host="server1"
).inc()
```

#### Экспорт в Prometheus

```python
# infra_sentinel/collector/main.py


class _MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404, "Not Found")
            return
        payload = generate_latest(exp.REGISTRY)
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPE_LATEST)
        self.end_headers()
        self.wfile.write(payload)


def _serve_metrics():
    server = HTTPServer(("0.0.0.0", 9109), _MetricsHandler)
    server.serve_forever()


# Запуск в фоновом потоке:
Thread(target=_serve_metrics, daemon=True).start()
```

#### Метки (labels)

Labels — это дополнительные измерения метрик. Например, одна метрика
`disk_usage_percent` с разными метками:

```
disk_usage_percent{host="server1",mountpoint="/"} 45.2
disk_usage_percent{host="server1",mountpoint="/home"} 72.1
disk_usage_percent{host="server2",mountpoint="/"} 33.5
```

В Grafana можно строить графики по каждой метке отдельно или агрегировать.

### Последствия

**Плюсы:**
- Простая реализация без зависимостей от FastAPI для метрик.
- Отдельный `REGISTRY` изолирует метрики collector от метрик FastAPI.
- Labels позволяют детализировать метрики (по хосту, mountpoint, event_type).

**Минусы:**
- Счётчики `network_bytes_sent_total` и `network_bytes_recv_total` —
  монотонно растущие, поэтому публикуется только дельта за цикл через `.inc()`.
  Абсолютные значения не публикуются.
- Метрики Collector видны только Prometheus. Нет REST API для чтения метрик
  напрямую из приложения.

### Связанные файлы

- `infra_sentinel/collector/metrics_export.py` — определение метрик
- `infra_sentinel/collector/metrics.py` — обновление значений
- `infra_sentinel/collector/main.py` — HTTP-сервер метрик
- `deploy/prometheus.yml` — конфигурация scrape-целей

### Актуализация (2026-12-20)

- Добавлены метрики Analyzer и API: `anomalies_total{metric_name,host}`,
  `incidents_total{severity}`, `incidents_pattern_matched_total{event_type}`,
  `incidents_llm_called_total{event_type}`,
  `incidents_aggregated_events_total{window,min_count}`,
  `incidents_aggregated_groups_total`, а также `collector_up`.
- HTTP-метрики API отдаются через `prometheus-fastapi-instrumentator` на
  `/metrics`; Collector — на `:9109/metrics`; Prometheus опрашивает также
  `node-exporter:9100` (`deploy/prometheus.yml`).
- Retention Prometheus — 24 часа, включён `--web.enable-lifecycle`.
