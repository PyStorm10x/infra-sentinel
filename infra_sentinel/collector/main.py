"""Точка входа сервиса Collector.

Collector — это фоновый процесс, который не имеет HTTP API для пользователей.
У него две параллельные задачи:

1. Собирать метрики системы (CPU, память, диск, сеть) и писать их в базу.
2. Читать системный лог безопасности и извлекать из него события.

Дополнительно он отдаёт метрики Prometheus на порту 9109, чтобы их забрал
Prometheus. Этот процесс запускается контейнером ``collector``.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from infra_sentinel.collector import metrics_export as exp
from infra_sentinel.collector.metrics import MetricsCollector
from infra_sentinel.collector.security_log import SecurityLogCollector
from infra_sentinel.core.config import Settings

# Настройка логирования всего приложения. Формат одинаковый во всех сервисах:
# время, имя логгера, уровень, сообщение. Именно этот формат разбирает promtail.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("infra-sentinel.collector")

# Файл-маркер жизни. Обновляется раз в 10 секунд, по нему Docker healthcheck
# понимает, что процесс не завис. В образе collector нет ни curl, ни wget,
# поэтому проверкой занимается именно наличие свежего файла.
ALIVE_MARKER = Path("/tmp/collector-alive")

# Порт, на котором коллектор отдаёт метрики Prometheus.
METRICS_PORT = 9109


class _MetricsHandler(BaseHTTPRequestHandler):
    """Отдаёт метрики в текстовом формате Prometheus на пути /metrics.

    Здесь намеренно использован простой синхронный HTTP-сервер из стандартной
    библиотеки, а не FastAPI: коллектору нужен всего один путь, и поднимать
    ради него веб-фреймворк неоправданно.
    """

    def do_GET(self) -> None:  # noqa: N802 - имя метода задано BaseHTTPRequestHandler
        """Обработать GET-запрос. Всё, что не /metrics, — ошибка 404."""
        if self.path != "/metrics":
            self.send_error(404, "Not Found")
            return
        # generate_latest превращает собранные метрики в текст формата Prometheus.
        payload = generate_latest(exp.REGISTRY)
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPE_LATEST)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        """Заглушить журнал по каждому запросу.

        Prometheus опрашивает этот порт каждые 15 секунд; без заглушки лог
        заполнился бы только записями об этих опросах.
        """


def _serve_metrics() -> None:
    """Запустить HTTP-сервер метрик в фоновом потоке.

    Поток daemon означает «не мешать завершению процесса»: при остановке
    приложения этот поток умрёт вместе с ним, не удерживая его живым.
    """
    server = HTTPServer(("0.0.0.0", METRICS_PORT), _MetricsHandler)
    logger.info("Collector metrics endpoint listening on :%d/metrics", METRICS_PORT)
    server.serve_forever()


async def _touch_alive_marker() -> None:
    """Периодически обновлять файл-маркер, чтобы healthcheck контейнера проходил.

    OSError подавляется намеренно: недоступный /tmp не должен ронять весь сбор
    метрик ради одной проверки живости.
    """
    while True:
        with suppress(OSError):
            ALIVE_MARKER.touch()
        await asyncio.sleep(10)


async def run_collectors():
    """Запустить оба сборщика параллельно и держать их до остановки сервиса."""
    settings = Settings()

    metrics_collector = MetricsCollector(settings)
    security_collector = SecurityLogCollector(settings)

    logger.info("Starting collectors...")
    logger.info(
        "Metrics interval: %ds | Security log: %s | Security poll: %ds",
        settings.collector.metrics_interval_seconds,
        settings.collector.security_log_path,
        settings.collector.security_log_poll_interval,
    )

    with suppress(OSError):
        ALIVE_MARKER.touch()

    # Эндпоинт метрик Prometheus работает в отдельном потоке, чтобы он никогда
    # не блокировал асинхронные циклы сбора.
    Thread(target=_serve_metrics, daemon=True).start()

    # gather запускает три корутины одновременно и ждёт, пока закончат все.
    # return_exceptions=True означает: если один из сборщиков упадёт, остальные
    # продолжат работать, а исключение просто вернётся списком результатов.
    await asyncio.gather(
        _touch_alive_marker(),
        metrics_collector.run(),
        security_collector.run(),
        return_exceptions=True,
    )


def main():
    """Точка входа сервиса collector."""
    try:
        asyncio.run(run_collectors())
    except KeyboardInterrupt:
        # Ctrl+C — обычная ситуация при остановке контейнера, а не авария.
        logger.info("Collector stopped by user")
    finally:
        # Маркер удаляется, чтобы healthcheck сразу показал проблему,
        # а не продолжал рапортовать о жизни от остановившегося процесса.
        with suppress(OSError):
            ALIVE_MARKER.unlink()


if __name__ == "__main__":
    main()
