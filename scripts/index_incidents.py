"""Разовое наполнение ChromaDB инцидентами для семантического поиска.

Делегирует scripts.reindex_chroma.reindex_incidents: полная переиндексация
идёт батчами и с метаданными эмбеддера — единая логика индексации инцидентов.
"""

from __future__ import annotations

import asyncio
import logging

from infra_sentinel.analyzer.embedder import create_embedder
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_session_factory

logger = logging.getLogger("infra-sentinel.index_incidents")


async def index_incidents() -> int:
    """Индексировать все инциденты в коллекцию ChromaDB 'incidents'."""
    import chromadb

    from scripts.reindex_chroma import reindex_incidents

    settings = Settings()
    factory = get_session_factory()
    embedder = create_embedder(settings)
    client = chromadb.HttpClient(host=settings.chroma.host, port=settings.chroma.port)

    try:
        await reindex_incidents(client, embedder, factory, force=True)
    except Exception:
        logger.exception("Failed to index incidents in ChromaDB")
        return 0

    try:
        collection = client.get_collection("incidents")
        count = collection.count()
    except Exception:
        count = 0
    logger.info("Indexed %d incidents", count)
    return count


async def main() -> None:
    """Точка входа CLI."""
    logging.basicConfig(level=logging.INFO)
    for _name in (
        "sqlalchemy.engine",
        "httpx",
        "httpcore",
        "sentence_transformers",
        "huggingface_hub",
        "chromadb.telemetry",
    ):
        logging.getLogger(_name).setLevel(
            logging.CRITICAL if _name == "chromadb.telemetry" else logging.WARNING
        )
    await index_incidents()


if __name__ == "__main__":
    asyncio.run(main())
