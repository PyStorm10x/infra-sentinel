"""Сбор системных метрик через библиотеку psutil.

psutil — это кроссплатформенный доступ к показателям системы: загрузке CPU,
памяти, диску, сети. Одной библиотекой можно получить данные и на Linux, и на
Windows, и на macOS, что и было причиной его выбора.

Класс MetricsCollector работает по одному принципу: раз в интервал (по
умолчанию 10 секунд) он опрашивает систему и пишет каждый показатель отдельной
строкой в таблицу metrics.
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket

import psutil

from infra_sentinel.collector import metrics_export as exp
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_session_factory
from infra_sentinel.core.models import Metric

logger = logging.getLogger("infra-sentinel.collector.metrics")


class MetricsCollector:
    """Собирает метрики системы через psutil и сохраняет их в PostgreSQL."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._running = False
        self._session_factory = get_session_factory()
        # Имя хоста записывается в каждую метрику, чтобы данные разных машин
        # не перемешались в одной таблице.
        self._hostname = os.getenv("COLLECTOR_HOST") or socket.gethostname()
        # Последнее показание CPU. Переиспользуется экспортом в Prometheus,
        # чтобы не вызывать psutil.cpu_percent(interval=1) второй раз за цикл:
        # этот вызов блокирует поток на целую секунду.
        self._last_cpu_percent = 0.0
        # Последнее показание памяти — нужно для отладочного лога цикла сбора.
        self._last_mem_percent = 0.0
        # Суммарные счётчики сети с прошлого цикла. Нужны, чтобы вычислять
        # прирост за цикл, а не публиковать абсолютный тотал с момента старта.
        self._last_net_sent = 0
        self._last_net_recv = 0

    async def _save_metric(self, name: str, value: float, labels: dict | None = None):
        """Сохранить одну метрику в базу данных.

        labels — свободный словарь с уточнениями: номер ядра, состояние
        соединения, точка монтирования диска. По нему потом отличают одну
        метрику от другой при одинаковом имени.
        """
        async with self._session_factory() as session:
            metric = Metric(
                metric_name=name,
                value=value,
                host=self._hostname,
                # host дублируется в labels, чтобы по метке можно было
                # отфильтровать именно хост-машину и в JSON-запросах, и в
                # Prometheus (там host — тоже label).
                labels={**(labels or {}), "source": "collector", "host": self._hostname},
            )
            session.add(metric)
            await session.commit()
            logger.debug("Saved metric: %s = %.2f", name, value)

    async def collect_cpu(self):
        """Собрать показатели процессора."""
        # interval=1 означает «измерять в течение секунды». Без этого psutil
        # вернул бы загрузку с момента предыдущего вызова, а не текущую.
        # Вызов блокирует поток на секунду, поэтому уходит в отдельный поток:
        # иначе встал бы весь event loop (см. docs/services/collector.md).
        cpu_percent = await asyncio.to_thread(psutil.cpu_percent, interval=1.0)
        self._last_cpu_percent = cpu_percent
        await self._save_metric("cpu.percent", cpu_percent)

        # cpu_freq() возвращает None на некоторых системах (в контейнерах,
        # на виртуальных машинах без доступа к частоте), поэтому проверка
        # обязательна.
        cpu_freq = await asyncio.to_thread(psutil.cpu_freq)
        if cpu_freq:
            await self._save_metric(
                "cpu.frequency.mhz",
                cpu_freq.current,
                {"max": cpu_freq.max, "min": cpu_freq.min},
            )

        # Загрузка по каждому ядру отдельно: общая цифра может скрывать
        # ситуацию, когда одно ядро загружено на 100%, а остальные простаивают.
        per_cpu = await asyncio.to_thread(psutil.cpu_percent, interval=0, percpu=True)
        for i, pct in enumerate(per_cpu):
            await self._save_metric(
                "cpu.percent.per_core",
                pct,
                {"core": i},
            )

        # Загрузка системы за 1, 5 и 15 минут. Показывает не столько занятость
        # процессора, сколько очередь задач: значение выше количества ядер
        # означает, что процессы ждут своей очереди.
        load_avg = await asyncio.to_thread(psutil.getloadavg)
        for i, val in enumerate(load_avg):
            await self._save_metric(
                "system.load_average",
                val,
                {"period": ["1m", "5m", "15m"][i]},
            )

    async def collect_memory(self):
        """Собрать показатели оперативной памяти и swap-раздела."""
        # В контексте pid: "host" и смонтированного /proc хоста (PROCFS_PATH)
        # virtual_memory() отдаёт память всей машины, а не cgroup контейнера.
        vm = await asyncio.to_thread(psutil.virtual_memory)
        self._last_mem_percent = vm.percent
        # Байты переводятся в мегабайты, чтобы цифры в базе были читаемыми.
        await self._save_metric("memory.total_mb", vm.total / (1024 * 1024))
        await self._save_metric("memory.used_mb", vm.used / (1024 * 1024))
        await self._save_metric("memory.available_mb", vm.available / (1024 * 1024))
        await self._save_metric("memory.percent", vm.percent)

        swap = await asyncio.to_thread(psutil.swap_memory)
        await self._save_metric("swap.total_mb", swap.total / (1024 * 1024))
        await self._save_metric("swap.used_mb", swap.used / (1024 * 1024))
        await self._save_metric("swap.percent", swap.percent)

    async def collect_disk(self):
        """Собрать показатели дисков: заполненность и объём ввода-вывода."""
        # all=False пропускает виртуальные и сетевые разделы, оставляя только
        # реальные блочные устройства.
        partitions = await asyncio.to_thread(psutil.disk_partitions, all=False)
        for partition in partitions:
            try:
                usage = await asyncio.to_thread(psutil.disk_usage, partition.mountpoint)
                await self._save_metric(
                    "disk.usage.percent",
                    usage.percent,
                    {"device": partition.device, "mountpoint": partition.mountpoint},
                )
                await self._save_metric(
                    "disk.free_mb",
                    usage.free / (1024 * 1024),
                    {"device": partition.device, "mountpoint": partition.mountpoint},
                )
            except PermissionError:
                # Внутри контейнера часть разделов недоступна для чтения.
                # Это не ошибка, а ожидаемая ситуация — предупреждаем и идём дальше.
                logger.warning("No permission to read disk: %s", partition.mountpoint)

        # Счётчики ввода-вывода накопительные с момента загрузки системы.
        io = await asyncio.to_thread(psutil.disk_io_counters)
        if io:
            await self._save_metric("disk.read_bytes", io.read_bytes)
            await self._save_metric("disk.write_bytes", io.write_bytes)
            await self._save_metric("disk.read_count", io.read_count)
            await self._save_metric("disk.write_count", io.write_count)

    async def collect_network(self):
        """Собрать сетевые показатели: трафик, пакеты, ошибки, соединения."""
        io = await asyncio.to_thread(psutil.net_io_counters)
        if io:
            await self._save_metric("network.bytes_sent", io.bytes_sent)
            await self._save_metric("network.bytes_recv", io.bytes_recv)
            await self._save_metric("network.packets_sent", io.packets_sent)
            await self._save_metric("network.packets_recv", io.packets_recv)
            # errin и errout — ошибки приёма и передачи. Их рост указывает
            # на проблемы с сетевым интерфейсом или драйвером.
            await self._save_metric("network.errin", io.errin)
            await self._save_metric("network.errout", io.errout)

        # Подсчёт соединений по состояниям TCP. kind="inet" означает
        # «только IP-соединения», без UNIX-сокетов.
        connections = await asyncio.to_thread(psutil.net_connections, kind="inet")
        conn_counts = {"established": 0, "listen": 0, "time_wait": 0, "close_wait": 0}
        for conn in connections:
            if conn.status in conn_counts:
                conn_counts[conn.status] += 1

        for state, count in conn_counts.items():
            await self._save_metric(
                "network.connections",
                count,
                {"state": state},
            )

    async def collect_one_cycle(self):
        """Выполнить один полный проход по всем категориям метрик.

        Ошибка в любой категории не прерывает цикл: она логируется с
        трассировкой, а следующий проход выполняется по расписанию.
        """
        try:
            await self.collect_cpu()
            await self.collect_memory()
            await self.collect_disk()
            await self.collect_network()
            # Временный отладочный лог: по нему в `docker compose logs collector`
            # видно, что собираются именно показатели хоста, а не контейнера.
            logger.info(
                "Collected host metrics: CPU=%.1f%%, MEM=%.1f%%",
                self._last_cpu_percent,
                self._last_mem_percent,
            )
            logger.info("One collection cycle completed")
        except Exception:
            logger.exception("Error during collection cycle")

    def export_prometheus(self) -> None:
        """Опубликовать свежие значения в реестре Prometheus.

        Метод читает показатели, которые psutil вернул за последний цикл, и
        обновляет измерители. Без этого эндпоинт :9109/metrics отдавал бы
        пустоту, и графики дашборда остались бы без данных.

        Метод синхронный и быстрый: все вызовы psutil здесь не требуют
        ожидания, кроме чтения счётчиков.
        """
        host = self._hostname
        # Вся обёртка в try/except намеренно широкая: сбой экспорта не должен
        # ронять цикл сбора, который пишет данные в базу.
        try:
            mem = psutil.virtual_memory()
            exp.CPU_PERCENT.labels(host=host).set(self._last_cpu_percent)
            exp.MEMORY_PERCENT.labels(host=host).set(mem.percent)
            exp.MEMORY_TOTAL_MB.labels(host=host).set(mem.total / (1024 * 1024))
            exp.MEMORY_USED_MB.labels(host=host).set(mem.used / (1024 * 1024))

            load_avg = psutil.getloadavg()
            exp.LOAD_AVG_1M.labels(host=host).set(load_avg[0])

            for partition in psutil.disk_partitions(all=False):
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                except (PermissionError, OSError):
                    # Недоступный раздел просто пропускаем: остальные должны
                    # попасть в экспорт.
                    continue
                exp.DISK_USAGE_PERCENT.labels(host=host, mountpoint=partition.mountpoint).set(
                    usage.percent
                )

            net = psutil.net_io_counters()
            if net:
                # Счётчики отдают монотонно растущий тотал, поэтому публикуем
                # прирост с прошлого цикла через .inc(), а не .set(): у Counter
                # метода .set() просто нет.
                sent_delta = net.bytes_sent - self._last_net_sent
                recv_delta = net.bytes_recv - self._last_net_recv
                # Отрицательная дельта возможна после сброса счётчиков ядром;
                # такие значения пропускаем, чтобы не сломать монотонность.
                if sent_delta > 0:
                    exp.NETWORK_BYTES_SENT_TOTAL.labels(host=host).inc(sent_delta)
                if recv_delta > 0:
                    exp.NETWORK_BYTES_RECV_TOTAL.labels(host=host).inc(recv_delta)
                self._last_net_sent = net.bytes_sent
                self._last_net_recv = net.bytes_recv
        except Exception:
            logger.exception("Failed to export Prometheus metrics")

    async def run(self):
        """Основной цикл сбора: работает, пока не вызван stop()."""
        self._running = True
        # Единица в collector_up появляется здесь же: gauge виден в Prometheus
        # только после первого .set().
        exp.COLLECTOR_UP.labels(host=self._hostname).set(1)
        logger.info(
            "MetricsCollector started (interval=%ds, host=%s)",
            self.settings.collector.metrics_interval_seconds,
            self._hostname,
        )

        while self._running:
            await self.collect_one_cycle()
            self.export_prometheus()
            await asyncio.sleep(self.settings.collector.metrics_interval_seconds)

        # Ноль сообщает Prometheus, что сбор остановлен, а не перестал работать.
        exp.COLLECTOR_UP.labels(host=self._hostname).set(0)

    def stop(self):
        """Остановить сборщик. Цикл завершится на следующей итерации."""
        self._running = False
        logger.info("MetricsCollector stopping...")
