"""Точка входа сервиса Analyzer.

Analyzer — второй фоновый процесс системы. Он не собирает данные, а анализирует
то, что уже собрал Collector, и запускает две независимые задачи параллельно:

1. AnomalyDetector — ищет нетипичные значения в метриках.
2. LLMIncidentAgent — разбирает события и аномалии нейросетью, создаёт инциденты.

Обе задачи работают в одном контейнере, но не зависят друг от друга: если
нейросеть недоступна, поиск аномалий продолжает работать.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from pathlib import Path

from infra_sentinel.analyzer.anomaly_detector import AnomalyDetector
from infra_sentinel.analyzer.llm_agent import LLMIncidentAgent
from infra_sentinel.core.config import Settings

# Формат журнала совпадает с остальными сервисами: его разбирает promtail.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("infra-sentinel.analyzer")

# Файл-маркер жизни для Docker healthcheck — по той же причине, что и в
# collector: в образе нет ни curl, ни wget.
ALIVE_MARKER = Path("/tmp/analyzer-alive")


async def _touch_alive_marker() -> None:
    """Периодически обновлять файл-маркер, чтобы healthcheck контейнера проходил."""
    while True:
        with suppress(OSError):
            ALIVE_MARKER.touch()
        await asyncio.sleep(10)


async def run_analyzer():
    """Запустить детектор аномалий и агента разбора параллельно."""
    settings = Settings()

    detector = AnomalyDetector(settings)
    agent = LLMIncidentAgent(settings)

    logger.info("Starting Analyzer service...")

    with suppress(OSError):
        ALIVE_MARKER.touch()

    # gather запускает три корутины одновременно. return_exceptions=True:
    # падение одной не останавливает остальные.
    await asyncio.gather(
        _touch_alive_marker(),
        detector.run(),
        agent.run(),
        return_exceptions=True,
    )


def main():
    """Точка входа сервиса analyzer."""
    try:
        asyncio.run(run_analyzer())
    except KeyboardInterrupt:
        # Остановка контейнера — штатная ситуация, а не сбой.
        logger.info("Analyzer stopped by user")
    finally:
        # Маркер удаляется, чтобы healthcheck сразу показал остановку сервиса.
        with suppress(OSError):
            ALIVE_MARKER.unlink()


if __name__ == "__main__":
    main()
