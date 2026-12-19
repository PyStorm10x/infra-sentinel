"""Unit-тесты для сборщика метрик (Этап 1)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from infra_sentinel.collector.metrics import MetricsCollector
from infra_sentinel.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="development")


@pytest.fixture
def collector(settings: Settings) -> MetricsCollector:
    return MetricsCollector(settings)


def test_collector_initialization(collector: MetricsCollector) -> None:
    """Коллектор инициализируется с правильными настройками."""
    assert collector.settings is not None
    assert collector._running is False
    assert collector._hostname != ""


class FakeCpuFreq:
    current = 2400.0
    max = 3200.0
    min = 800.0


class FakeVirtualMemory:
    total = 16 * 1024 * 1024 * 1024
    used = 8 * 1024 * 1024 * 1024
    available = 8 * 1024 * 1024 * 1024
    percent = 50.0


class FakeSwapMemory:
    total = 4 * 1024 * 1024 * 1024
    used = 1 * 1024 * 1024 * 1024
    percent = 25.0


class FakeDiskPartition:
    device = "/dev/sda1"
    mountpoint = "/"


class FakeDiskUsage:
    total = 500 * 1024 * 1024 * 1024
    used = 250 * 1024 * 1024 * 1024
    free = 250 * 1024 * 1024 * 1024
    percent = 50.0


class FakeDiskIO:
    read_bytes = 1024 * 1024 * 100
    write_bytes = 1024 * 1024 * 50
    read_count = 1000
    write_count = 500


class FakeNetIO:
    bytes_sent = 1024 * 1024 * 10
    bytes_recv = 1024 * 1024 * 20
    packets_sent = 10000
    packets_recv = 20000
    errin = 0
    errout = 0


class FakeConnection:
    status = "ESTABLISHED"


def _make_async_context_manager(mock_session: AsyncMock) -> MagicMock:
    """Создаёт мок фабрики сессий, поддерживающий async with."""
    factory = MagicMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    factory.return_value.__aexit__ = AsyncMock(return_value=None)
    return factory


@patch("infra_sentinel.collector.metrics.psutil")
@pytest.mark.asyncio
async def test_collect_cpu(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Сбор CPU метрик с замоканным psutil."""
    # cpu_percent вызывается 3 раза: (interval=1), (interval=0, percpu=True) x N cores
    mock_psutil.cpu_percent.side_effect = [42.5, [10.0, 20.0, 30.0]]
    mock_psutil.cpu_freq.return_value = FakeCpuFreq()
    mock_psutil.getloadavg.return_value = [0.5, 0.3, 0.2]

    with patch.object(collector, "_save_metric", new_callable=AsyncMock) as mock_save:
        await collector.collect_cpu()

    # Проверяем, что cpu.percent был сохранен со значением 42.5
    assert any(
        call.args[0] == "cpu.percent" and call.args[1] == 42.5 for call in mock_save.call_args_list
    ), "cpu.percent не был сохранен"

    # Проверяем load average
    assert any(call.args[0] == "system.load_average" for call in mock_save.call_args_list), (
        "system.load_average не был сохранен"
    )


@patch("infra_sentinel.collector.metrics.psutil")
@pytest.mark.asyncio
async def test_collect_memory(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Сбор метрик памяти с замоканным psutil."""
    mock_psutil.virtual_memory.return_value = FakeVirtualMemory()
    mock_psutil.swap_memory.return_value = FakeSwapMemory()

    with patch.object(collector, "_save_metric", new_callable=AsyncMock) as mock_save:
        await collector.collect_memory()

    assert any(
        call.args[0] == "memory.percent" and call.args[1] == 50.0
        for call in mock_save.call_args_list
    ), "memory.percent не был сохранен"

    assert any(
        call.args[0] == "swap.percent" and call.args[1] == 25.0 for call in mock_save.call_args_list
    ), "swap.percent не был сохранен"


@patch("infra_sentinel.collector.metrics.psutil")
@pytest.mark.asyncio
async def test_collect_disk(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Сбор метрик диска с замоканным psutil."""
    mock_psutil.disk_partitions.return_value = [FakeDiskPartition()]
    mock_psutil.disk_usage.return_value = FakeDiskUsage()
    mock_psutil.disk_io_counters.return_value = FakeDiskIO()

    with patch.object(collector, "_save_metric", new_callable=AsyncMock) as mock_save:
        await collector.collect_disk()

    assert any(call.args[0] == "disk.usage.percent" for call in mock_save.call_args_list), (
        "disk.usage.percent не был сохранен"
    )

    assert any(call.args[0] == "disk.read_bytes" for call in mock_save.call_args_list), (
        "disk.read_bytes не был сохранен"
    )


@patch("infra_sentinel.collector.metrics.psutil")
@pytest.mark.asyncio
async def test_collect_network(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Сбор сетевых метрик с замоканным psutil."""
    mock_psutil.net_io_counters.return_value = FakeNetIO()
    mock_psutil.net_connections.return_value = [FakeConnection()]

    with patch.object(collector, "_save_metric", new_callable=AsyncMock) as mock_save:
        await collector.collect_network()

    assert any(call.args[0] == "network.bytes_sent" for call in mock_save.call_args_list), (
        "network.bytes_sent не был сохранен"
    )

    assert any(call.args[0] == "network.connections" for call in mock_save.call_args_list), (
        "network.connections не был сохранен"
    )


@patch("infra_sentinel.collector.metrics.psutil")
@pytest.mark.asyncio
async def test_collect_one_cycle(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Полный цикл сбора метрик собирает все категории."""
    # cpu_percent: 1-й вызов (interval=1) → float, 2-й вызов (interval=0, percpu=True) → list
    mock_psutil.cpu_percent.side_effect = [50.0, [10.0, 20.0, 30.0]]
    mock_psutil.cpu_freq.return_value = FakeCpuFreq()
    mock_psutil.getloadavg.return_value = [0.5, 0.3, 0.2]
    mock_psutil.virtual_memory.return_value = FakeVirtualMemory()
    mock_psutil.swap_memory.return_value = FakeSwapMemory()
    mock_psutil.disk_partitions.return_value = [FakeDiskPartition()]
    mock_psutil.disk_usage.return_value = FakeDiskUsage()
    mock_psutil.disk_io_counters.return_value = FakeDiskIO()
    mock_psutil.net_io_counters.return_value = FakeNetIO()
    mock_psutil.net_connections.return_value = []

    with patch.object(collector, "_save_metric", new_callable=AsyncMock) as mock_save:
        await collector.collect_one_cycle()

    metric_names = {call.args[0] for call in mock_save.call_args_list}
    expected = {
        "cpu.percent",
        "memory.percent",
        "disk.usage.percent",
        "network.bytes_sent",
        "system.load_average",
    }
    assert expected.issubset(metric_names), f"Отсутствуют метрики: {expected - metric_names}"


@patch("infra_sentinel.collector.metrics.psutil")
@pytest.mark.asyncio
async def test_save_metric_persists_to_database(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Проверка, что метрика сохраняется в БД (через мок сессии)."""
    mock_session = AsyncMock()
    mock_session.add = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.flush = AsyncMock()
    mock_session.refresh = AsyncMock()

    collector._session_factory = _make_async_context_manager(mock_session)

    await collector._save_metric("test.metric", 99.5, {"label": "value"})

    mock_session.add.assert_called_once()
    added_obj = mock_session.add.call_args[0][0]
    assert added_obj.metric_name == "test.metric"
    assert added_obj.value == 99.5
    assert added_obj.labels == {
        "label": "value",
        "source": "collector",
        "host": collector._hostname,
    }
    mock_session.commit.assert_awaited_once()


def test_metrics_interval_is_10_seconds(settings: Settings) -> None:
    """Интервал сбора метрик должен быть 10 секунд по умолчанию."""
    assert settings.collector.metrics_interval_seconds == 10


# ─── Prometheus export ───


@patch("infra_sentinel.collector.metrics.psutil")
def test_export_prometheus_sets_gauges(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Экспорт публикует CPU/RAM в Prometheus registry."""
    from infra_sentinel.collector import metrics_export as exp

    mock_psutil.virtual_memory.return_value = FakeVirtualMemory()
    mock_psutil.getloadavg.return_value = [1.5, 1.0, 0.5]
    mock_psutil.disk_partitions.return_value = [FakeDiskPartition()]
    mock_psutil.disk_usage.return_value = FakeDiskUsage()
    mock_psutil.net_io_counters.return_value = FakeNetIO()
    collector._last_cpu_percent = 42.5

    collector.export_prometheus()

    host = collector._hostname
    assert exp.CPU_PERCENT.labels(host=host)._value.get() == 42.5
    assert exp.MEMORY_PERCENT.labels(host=host)._value.get() == 50.0
    assert exp.MEMORY_TOTAL_MB.labels(host=host)._value.get() == 16 * 1024
    assert exp.LOAD_AVG_1M.labels(host=host)._value.get() == 1.5
    assert exp.DISK_USAGE_PERCENT.labels(host=host, mountpoint="/")._value.get() == 50.0


@patch("infra_sentinel.collector.metrics.psutil")
def test_export_prometheus_network_uses_deltas(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Сетевые счётчики публикуют дельту, а не абсолютный тотал."""
    from infra_sentinel.collector import metrics_export as exp

    mock_psutil.virtual_memory.return_value = FakeVirtualMemory()
    mock_psutil.getloadavg.return_value = [1.0, 1.0, 1.0]
    mock_psutil.disk_partitions.return_value = []
    mock_psutil.net_io_counters.return_value = FakeNetIO()

    host = collector._hostname
    before_sent = exp.NETWORK_BYTES_SENT_TOTAL.labels(host=host)._value.get()

    # Первый цикл: базовый тотал ещё не задан, дельта положительная
    collector.export_prometheus()
    after_first = exp.NETWORK_BYTES_SENT_TOTAL.labels(host=host)._value.get()
    assert after_first > before_sent

    # Второй цикл с тем же тоталом: дельта нулевая, значение не растёт
    collector.export_prometheus()
    after_second = exp.NETWORK_BYTES_SENT_TOTAL.labels(host=host)._value.get()
    assert after_second == after_first


@patch("infra_sentinel.collector.metrics.psutil")
def test_export_prometheus_survives_psutil_errors(
    mock_psutil: MagicMock,
    collector: MetricsCollector,
) -> None:
    """Ошибка psutil не должна ломать цикл экспорта."""
    mock_psutil.virtual_memory.side_effect = OSError("boom")

    # Не должно бросить исключение
    collector.export_prometheus()


def test_prometheus_gauges_are_registered() -> None:
    """Ожидаемые gauge'ы зарегистрированы в отдельном registry."""
    from infra_sentinel.collector import metrics_export as exp

    # collector_up появляется в экспорте только после первого .set(),
    # инициализируем его, как это делает MetricsCollector.run().
    exp.COLLECTOR_UP.labels(host="test").set(1)

    metric_names = {sample.name for family in exp.REGISTRY.collect() for sample in family.samples}
    assert "cpu_percent" in metric_names
    assert "memory_percent" in metric_names
    assert "collector_up" in metric_names
