"""Метрики Prometheus для системных показателей.

Как это работает (если вы впервые сталкиваетесь с Prometheus):

В отличие от большинства систем, где приложение само отправляет метрики на
сервер, Prometheus работает наоборот — он сам приходит и забирает их. Для этого
приложение должно открыть HTTP-порт и отдать по запросу обычный текст вида:

    cpu_percent{host="myserver"} 2.7

Prometheus опрашивает этот порт по расписанию (job ``collector`` в
deploy/prometheus.yml) и сохраняет значения у себя. Grafana потом рисует
графики уже из Prometheus.

Здесь описаны только сами метрики: их имена, единицы измерения и метки.
Значения обновляет MetricsCollector в файле metrics.py.

Gauge против Counter — два типа, которые важно не путать:

- **Gauge** (измеритель) — значение может и расти, и падать. Подходит для
  загрузки CPU или процента занятой памяти. У него есть метод ``.set()``,
  которым задают текущее значение.
- **Counter** (счётчик) — значение только растёт и никогда не уменьшается.
  Подходит для «сколько всего событий было». Метод ``.set()`` у него отсутствует,
  есть только ``.inc()`` (прибавить). Из растущего счётчика Prometheus вычисляет
  скорость через функцию ``rate()``.
"""

from __future__ import annotations

import logging

from prometheus_client import CollectorRegistry, Counter, Gauge

logger = logging.getLogger("infra_sentinel.collector.metrics_export")

# Отдельный реестр нужен, чтобы наши метрики не столкнулись с коллекторами
# процесса и сборщика мусора, которые prometheus_client регистрирует по
# умолчанию. Без отдельного реестра при импорте двух модулей возникло бы
# исключение о дублирующемся имени метрики.
REGISTRY = CollectorRegistry()

HOST_LABEL = "host"

# ─── Системные измерители (обновляются циклом сбора) ───
CPU_PERCENT = Gauge(
    "cpu_percent",
    "Процент загрузки CPU по всем ядрам",
    labelnames=[HOST_LABEL],
    registry=REGISTRY,
)

MEMORY_PERCENT = Gauge(
    "memory_percent",
    "Процент занятой оперативной памяти",
    labelnames=[HOST_LABEL],
    registry=REGISTRY,
)

MEMORY_TOTAL_MB = Gauge(
    "memory_total_mb",
    "Общий объём установленной памяти в мегабайтах",
    labelnames=[HOST_LABEL],
    registry=REGISTRY,
)

MEMORY_USED_MB = Gauge(
    "memory_used_mb",
    "Используемая память в мегабайтах",
    labelnames=[HOST_LABEL],
    registry=REGISTRY,
)

LOAD_AVG_1M = Gauge(
    "load_average_1m",
    "Средняя загрузка системы за одну минуту",
    labelnames=[HOST_LABEL],
    registry=REGISTRY,
)

# Метка mountpoint нужна, потому что разделов монтирования может быть несколько
# (/ , /home, /var). Каждая точка монтирования даёт отдельный ряд метрики.
DISK_USAGE_PERCENT = Gauge(
    "disk_usage_percent",
    "Процент занятого места на диске по каждой точке монтирования",
    labelnames=[HOST_LABEL, "mountpoint"],
    registry=REGISTRY,
)

# Сетевой трафик — счётчик, а не измеритель: байты с момента старта только
# накапливаются. Скорость передачи считается в Prometheus через rate().
NETWORK_BYTES_SENT_TOTAL = Counter(
    "network_bytes_sent_total",
    "Всего байтов, отправленных через сеть",
    labelnames=[HOST_LABEL],
    registry=REGISTRY,
)

NETWORK_BYTES_RECV_TOTAL = Counter(
    "network_bytes_recv_total",
    "Всего байтов, полученных через сеть",
    labelnames=[HOST_LABEL],
    registry=REGISTRY,
)

# ─── Счётчики безопасности и инцидентов ───
SECURITY_EVENTS_TOTAL = Counter(
    "security_events_total",
    "Собранные события безопасности в разрезе типа и критичности",
    labelnames=["event_type", "severity", HOST_LABEL],
    registry=REGISTRY,
)

ANOMALIES_TOTAL = Counter(
    "anomalies_total",
    "Обнаруженные аномалии в разрезе имени метрики",
    labelnames=["metric_name", HOST_LABEL],
    registry=REGISTRY,
)

INCIDENTS_TOTAL = Counter(
    "incidents_total",
    "Созданные инциденты в разрезе критичности",
    labelnames=["severity"],
    registry=REGISTRY,
)

# Единичка означает «цикл сбора работает». Важная деталь: gauge появляется в
# выдаче Prometheus только после первого вызова .set() — до этого момента
# метрики просто не существует, и запрос к ней вернёт пустоту.
COLLECTOR_UP = Gauge(
    "collector_up",
    "1, если цикл сбора работает, иначе 0",
    labelnames=[HOST_LABEL],
    registry=REGISTRY,
)

# ─── Метрики агрегации событий ───
INCIDENTS_AGGREGATED_EVENTS = Counter(
    "incidents_aggregated_events_total",
    "Событий обработано через агрегацию",
    labelnames=["window", "min_count"],
    registry=REGISTRY,
)

INCIDENTS_AGGREGATED_GROUPS = Counter(
    "incidents_aggregated_groups_total",
    "Количество агрегированных групп (один инцидент на группу)",
    registry=REGISTRY,
)

INCIDENTS_PATTERN_MATCHED = Counter(
    "incidents_pattern_matched_total",
    "Инцидентов создано через детерминированное правило (без LLM)",
    labelnames=["event_type"],
    registry=REGISTRY,
)

INCIDENTS_LLM_CALLED = Counter(
    "incidents_llm_called_total",
    "Инцидентов отправлено в LLM (правило не сработало)",
    labelnames=["event_type"],
    registry=REGISTRY,
)
