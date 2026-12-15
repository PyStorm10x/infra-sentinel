"""Демонстрационные данные для портфолио-демо.

Создаёт 24 часа метрик, security events, аномалии и инциденты.
Запуск: docker compose exec api python -m scripts.seed_demo
"""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from infra_sentinel.core.database import get_session_factory
from infra_sentinel.core.models import Anomaly, Incident, Metric, SecurityEvent

logger = logging.getLogger("infra-sentinel.seed_demo")

HOSTS = ["web-01", "db-01", "backup-01"]
METRICS = [
    "cpu.percent",
    "memory.percent",
    "network.bytes_sent",
    "network.bytes_recv",
    "disk.usage_percent",
]

random.seed(42)


def _round_ts(dt: datetime) -> datetime:
    return dt.replace(minute=0, second=0, microsecond=0)


async def seed_metrics(session) -> list[Metric]:
    """Генерирует 24ч метрик с шагом 60 сек. Идемпотентно по (timestamp, metric_name, host)."""
    now = _round_ts(datetime.now(UTC))
    start = now - timedelta(hours=24)
    points = int((now - start).total_seconds() // 60) + 1

    # Существующие точки для идемпотентности
    result = await session.execute(
        select(Metric.timestamp, Metric.metric_name, Metric.host)
        .where(Metric.timestamp >= start, Metric.timestamp <= now)
        .where(Metric.metric_name.in_(METRICS))
        .where(Metric.host.in_(HOSTS))
    )
    existing = {(row.timestamp, row.metric_name, row.host) for row in result}

    metrics_to_add: list[Metric] = []
    spike_metrics: list[Metric] = []

    # Всплеск CPU на db-01 в 03:00 (2-3 точки)
    cpu_spike_ts = _round_ts(datetime.now(UTC).replace(hour=3, minute=0))
    if cpu_spike_ts < start or cpu_spike_ts > now:
        cpu_spike_ts -= timedelta(days=1)

    # Всплеск network.bytes_sent на web-01 в 14:00
    net_spike_ts = _round_ts(datetime.now(UTC).replace(hour=14, minute=0))
    if net_spike_ts < start or net_spike_ts > now:
        net_spike_ts -= timedelta(days=1)

    for i in range(points):
        ts = start + timedelta(minutes=i)
        for host in HOSTS:
            for metric_name in METRICS:
                if (ts, metric_name, host) in existing:
                    continue

                # Базовые значения
                if metric_name == "cpu.percent":
                    value = random.uniform(15, 45)
                elif metric_name == "memory.percent":
                    value = random.uniform(40, 70)
                elif metric_name == "network.bytes_sent":
                    value = random.uniform(1_000_000, 5_000_000)
                elif metric_name == "network.bytes_recv":
                    value = random.uniform(2_000_000, 8_000_000)
                else:  # disk.usage_percent
                    value = random.uniform(30, 60)

                # Всплески
                if (
                    host == "db-01"
                    and metric_name == "cpu.percent"
                    and abs((ts - cpu_spike_ts).total_seconds()) <= 120
                ):
                    value = 98.0

                if (
                    host == "web-01"
                    and metric_name == "network.bytes_sent"
                    and abs((ts - net_spike_ts).total_seconds()) <= 60
                ):
                    value *= 10

                metric = Metric(
                    timestamp=ts,
                    metric_name=metric_name,
                    value=value,
                    host=host,
                    labels={"source": "demo"},
                )
                metrics_to_add.append(metric)

                # Сохраняем метрики всплесков для привязки аномалий
                if value == 98.0 or (
                    host == "web-01" and metric_name == "network.bytes_sent" and value > 10_000_000
                ):
                    spike_metrics.append(metric)

    if metrics_to_add:
        session.add_all(metrics_to_add)
        await session.flush()
        logger.info("Inserted %d metrics", len(metrics_to_add))

    return spike_metrics


async def seed_security_events(session) -> None:
    """25 security events: 15× ssh_failed_login, 5× sudo_command, 5× ssh_success_login."""
    now = datetime.now(UTC)

    # Проверяем существующие события по raw_log
    result = await session.execute(select(SecurityEvent.raw_log))
    existing_logs = {row[0] for row in result}

    events_to_add: list[SecurityEvent] = []

    # 15× ssh_failed_login с 203.0.113.42 за 5 минут
    for i in range(15):
        ts = now - timedelta(minutes=5) + timedelta(seconds=i * 20)
        raw_log = f"Failed password for invalid user admin from 203.0.113.42 port {40000 + i}"
        if raw_log not in existing_logs:
            events_to_add.append(
                SecurityEvent(
                    timestamp=ts,
                    source_ip="203.0.113.42",
                    event_type="ssh_failed_login",
                    user="admin",
                    raw_log=raw_log,
                    severity="HIGH",
                    host="web-01",
                )
            )

    # 5× sudo_command (user ubuntu)
    for i in range(5):
        ts = now - timedelta(minutes=30) + timedelta(minutes=i * 5)
        raw_log = f"ubuntu : TTY=pts/0 ; PWD=/home/ubuntu ; USER=root ; COMMAND=/usr/bin/apt-get update #{i}"
        if raw_log not in existing_logs:
            events_to_add.append(
                SecurityEvent(
                    timestamp=ts,
                    source_ip="10.0.0.1",
                    event_type="sudo_command",
                    user="ubuntu",
                    raw_log=raw_log,
                    severity="INFO",
                    host="db-01",
                )
            )

    # 5× ssh_success_login (разные IP)
    success_ips = [
        "198.51.100.10",
        "198.51.100.20",
        "198.51.100.30",
        "198.51.100.40",
        "198.51.100.50",
    ]
    for i, ip in enumerate(success_ips):
        ts = now - timedelta(hours=2) + timedelta(minutes=i * 15)
        raw_log = f"Accepted password for ubuntu from {ip} port {50000 + i} ssh2"
        if raw_log not in existing_logs:
            events_to_add.append(
                SecurityEvent(
                    timestamp=ts,
                    source_ip=ip,
                    event_type="ssh_success_login",
                    user="ubuntu",
                    raw_log=raw_log,
                    severity="INFO",
                    host="web-01",
                )
            )

    if events_to_add:
        session.add_all(events_to_add)
        await session.flush()
        logger.info("Inserted %d security events", len(events_to_add))


async def seed_anomalies(session, spike_metrics: list[Metric]) -> None:
    """5 anomalies с score <= -0.5, привязанных к метрикам всплесков."""
    if not spike_metrics:
        logger.warning("No spike metrics found, skipping anomalies")
        return

    # Существующие аномалии
    result = await session.execute(select(Anomaly.description))
    existing_desc = {row[0] for row in result}

    anomalies_to_add: list[Anomaly] = []
    scores = [-0.6, -0.7, -0.8, -0.9, -0.95]

    for i, metric in enumerate(spike_metrics[:5]):
        desc = (
            f"Обнаружена аномалия метрики {metric.metric_name} = {metric.value:.1f} "
            f"на хосте {metric.host}"
        )
        if desc not in existing_desc:
            anomalies_to_add.append(
                Anomaly(
                    timestamp=metric.timestamp,
                    metric_id=metric.id,
                    metric_name=metric.metric_name,
                    value=metric.value,
                    expected_value=50.0,
                    score=scores[i],
                    host=metric.host,
                    description=desc,
                )
            )

    if anomalies_to_add:
        session.add_all(anomalies_to_add)
        await session.flush()
        logger.info("Inserted %d anomalies", len(anomalies_to_add))


async def seed_incidents(session, anomalies: list[Anomaly], events: list[SecurityEvent]) -> None:
    """8 incidents с распределённой severity и MITRE."""
    now = datetime.now(UTC)

    # Существующие инциденты по title
    result = await session.execute(select(Incident.title))
    existing_titles = {row[0] for row in result}

    incidents_to_add: list[Incident] = []

    incident_templates = [
        (
            "Попытка перебора пароля",
            "brute_force",
            "CRITICAL",
            "T1110",
            "Обнаружены множественные неудачные попытки входа по SSH.",
            "Заблокируйте исходный IP и проверьте журналы аутентификации.",
            True,
        ),
        (
            "Несанкционированный доступ с использованием учётных данных",
            "unauthorized_access",
            "HIGH",
            "T1078",
            "Действительные учётные данные использованы из необычного местоположения.",
            "Проверьте активность пользователя и при необходимости сбросьте пароль.",
            False,
        ),
        (
            "Повышение привилегий",
            "privilege_escalation",
            "HIGH",
            "T1059",
            "Подозрительное выполнение команды через интерпретатор скриптов.",
            "Проверьте запущенные процессы и ограничьте выполнение скриптов.",
            False,
        ),
        (
            "Аномальный сетевой трафик",
            "anomalous_traffic",
            "MEDIUM",
            "T1048",
            "Необычный всплеск сетевого трафика на веб-сервере.",
            "Проанализируйте соединения и проверьте сетевые правила.",
            True,
        ),
        (
            "Заполнение диска",
            "disk_usage",
            "MEDIUM",
            "T1499",
            "Использование диска превысило порог на резервном сервере.",
            "Освободите место на диске и проверьте политики хранения.",
            False,
        ),
        (
            "Изменение конфигурации",
            "config_change",
            "LOW",
            "T1053",
            "Конфигурация запланированной задачи была изменена.",
            "Проверьте изменения в конфигурации и подтвердите их легитимность.",
            False,
        ),
        (
            "Перезапуск сервиса",
            "service_restart",
            "LOW",
            "T1543",
            "Системный сервис перезапущен вне окна обслуживания.",
            "Уточните причину перезапуска и проверьте журналы сервиса.",
            False,
        ),
        (
            "Дамп учётных данных",
            "credential_dump",
            "HIGH",
            "T1003",
            "Обнаружена потенциальная попытка дампа учётных данных.",
            "Изолируйте хост и проверьте доступ к памяти процессов.",
            False,
        ),
    ]

    for i, (
        title,
        incident_type,
        severity,
        mitre,
        explanation,
        recommended_action,
        llm_fallback,
    ) in enumerate(incident_templates):
        if title not in existing_titles:
            ts = now - timedelta(hours=23 - i * 2)
            incident = Incident(
                timestamp=ts,
                title=title,
                description=explanation,
                incident_type=incident_type,
                severity=severity,
                mitre_technique_id=mitre,
                recommended_action=recommended_action,
                explanation=explanation,
                status="OPEN" if i % 3 != 0 else "ACKNOWLEDGED",
                raw_event_id=None,
                anomaly_id=None,
                acknowledged_at=now - timedelta(hours=1) if i % 3 == 0 else None,
                acknowledged_by="demo" if i % 3 == 0 else None,
                llm_fallback=llm_fallback,
            )

            # Привязываем к аномалиям и событиям
            if i < len(anomalies):
                incident.anomaly_id = anomalies[i].id
            if i < len(events):
                incident.raw_event_id = events[i].id

            incidents_to_add.append(incident)

    if incidents_to_add:
        session.add_all(incidents_to_add)
        await session.flush()
        logger.info("Inserted %d incidents", len(incidents_to_add))


async def main() -> None:
    """Основная функция seed."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s"
    )

    factory = get_session_factory()
    async with factory() as session:
        logger.info("Starting demo data seed...")

        spike_metrics = await seed_metrics(session)
        await seed_security_events(session)
        await seed_anomalies(session, spike_metrics)

        # Перечитываем аномалии и события для привязки к инцидентам
        result = await session.execute(select(Anomaly).limit(5))
        anomalies = result.scalars().all()
        result = await session.execute(select(SecurityEvent).limit(8))
        events = result.scalars().all()

        await seed_incidents(session, anomalies, events)

        await session.commit()
        logger.info("Demo data seed completed successfully")

    try:
        from scripts.index_incidents import index_incidents

        await index_incidents()
    except Exception:
        logger.exception("Incident indexing skipped")


if __name__ == "__main__":
    asyncio.run(main())
