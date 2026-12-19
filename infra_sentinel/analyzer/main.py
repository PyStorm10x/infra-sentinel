"""Точка входа сервиса Analyzer.

Analyzer — второй фоновый процесс системы. Он не собирает данные, а анализирует
то, что уже собрал Collector, и запускает две независимые задачи параллельно:

1. AnomalyDetector — ищет нетипичные значения в метриках.
2. LLMIncidentAgent — разбирает события и аномалии нейросетью, создаёт инциденты.

Обе задачи работают в одном контейнере, но не зависят друг от друга: если
нейросеть недоступна, поиск аномалий продолжает работать.

При старте проверяется доступность GigaChat: если квота исчерпана (HTTP 402)
или сервис недоступен, автоматически переключаемся на локальные эмбеддинги
(sentence-transformers). Это гарантирует работу RAG без ручного вмешательства.
"""

from __future__ import annotations

import asyncio
import logging
import signal
from contextlib import suppress
from pathlib import Path

import httpx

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


async def _check_gigachat_and_fallback(settings: Settings) -> None:
    """Проверить доступность GigaChat и переключиться на local при сбое.

    Логика:
    - Если embedding_provider уже "local" — проверка не нужна.
    - Если "gigachat" — делаем тестовый запрос к OAuth-эндпоинту.
      - 402 → квота embeddings/chat исчерпана → fallback.
      - Сетевая ошибка / таймаут → GigaChat недоступен → fallback.
      - 200 → всё ок, оставляем GigaChat.
    """
    if settings.embedding_provider != "gigachat":
        return

    if not settings.gigachat.auth_key:
        logger.warning("GigaChat auth key is empty, switching to local embeddings")
        settings.embedding_provider = "local"
        return

    try:
        async with httpx.AsyncClient(timeout=10.0, verify=settings.gigachat.verify_ssl) as client:
            resp = await client.post(
                "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
                headers={
                    "Authorization": f"Basic {settings.gigachat.auth_key}",
                    "RqUID": "analyzer-startup-check",
                },
                data={"scope": settings.gigachat.scope},
            )
            if resp.status_code == 402:
                logger.warning(
                    "GigaChat returned 402 (quota exhausted), switching to local embeddings (%s)",
                    settings.local_embedding_model,
                )
                settings.embedding_provider = "local"
            elif resp.status_code >= 500:
                logger.warning(
                    "GigaChat returned %d, switching to local embeddings",
                    resp.status_code,
                )
                settings.embedding_provider = "local"
            else:
                logger.info(
                    "GigaChat is available (HTTP %d), keeping it as primary", resp.status_code
                )
    except httpx.TimeoutException:
        logger.warning("GigaChat timeout, switching to local embeddings")
        settings.embedding_provider = "local"
    except httpx.RequestError as e:
        logger.warning("GigaChat unavailable (%s), switching to local embeddings", e)
        settings.embedding_provider = "local"


async def run_analyzer():
    """Запустить детектор аномалий и агента разбора параллельно."""
    settings = Settings()

    # Автопереключение на локальные эмбеддинги при недоступности GigaChat.
    # Это нужно и для analyzer (LLM-разбор инцидентов), и для RAG-поиска
    # техник MITRE — без эмбеддингов оба пути не работают.
    await _check_gigachat_and_fallback(settings)

    detector = AnomalyDetector(settings)
    agent = LLMIncidentAgent(settings)

    logger.info(
        "Starting Analyzer service (embedder=%s, model=%s)...",
        settings.embedding_provider,
        settings.local_embedding_model,
    )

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

    # Graceful shutdown: Docker отправляет SIGTERM при `docker stop`,
    # давая 10 секунд на завершение. Превращаем его в KeyboardInterrupt,
    # который уже обрабатывается ниже.
    def _handle_sigterm(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _handle_sigterm)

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
