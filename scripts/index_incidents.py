"""Разовое наполнение ChromaDB инцидентами для семантического поиска."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from infra_sentinel.analyzer.embedder import create_embedder
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_session_factory
from infra_sentinel.core.models import Incident

logger = logging.getLogger("infra-sentinel.index_incidents")


async def index_incidents() -> int:
    """Индексировать все инциденты в коллекцию ChromaDB 'incidents'."""
    settings = Settings()
    factory = get_session_factory()
    async with factory() as session:
        rows = (await session.execute(select(Incident).order_by(Incident.id.asc()))).scalars().all()
    if not rows:
        logger.info("No incidents to index")
        return 0

    documents = [
        "\n".join(
            part for part in (row.title, row.description or "", row.explanation or "") if part
        )
        for row in rows
    ]
    embedder = create_embedder(settings)
    try:
        embeddings = await embedder.embed(documents)
    except Exception:
        logger.exception("Embeddings failed, using zero vectors")
        embeddings = [[0.0] * embedder.dimension for _ in documents]
    try:
        import chromadb

        client = chromadb.HttpClient(host=settings.chroma.host, port=settings.chroma.port)
        collection = client.get_or_create_collection("incidents")
        collection.upsert(
            ids=[str(row.id) for row in rows],
            documents=documents,
            metadatas=[
                {
                    "severity": row.severity,
                    "status": row.status,
                    "title": row.title,
                }
                for row in rows
            ],
            embeddings=embeddings,
        )
    except Exception:
        logger.exception("Failed to index incidents in ChromaDB")
        return 0
    logger.info("Indexed %d incidents", len(rows))
    return len(rows)


async def main() -> None:
    """Точка входа CLI."""
    logging.basicConfig(level=logging.INFO)
    await index_incidents()


if __name__ == "__main__":
    asyncio.run(main())
