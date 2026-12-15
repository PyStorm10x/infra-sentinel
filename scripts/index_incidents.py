"""Разовое наполнение ChromaDB инцидентами для семантического поиска."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_session_factory
from infra_sentinel.core.models import Incident

logger = logging.getLogger("infra-sentinel.index_incidents")


def _embed_texts(settings: Settings, texts: list[str]) -> list[list[float]]:
    """Получить эмбеддинги через GigaChat; без ключа — нулевые векторы."""
    zeros = [[0.0] * 1024 for _ in texts]
    if not settings.gigachat.auth_key:
        return zeros
    try:
        from gigachat import GigaChat

        chat = GigaChat(
            credentials=settings.gigachat.auth_key,
            scope=settings.gigachat.scope,
            verify_ssl_certs=settings.gigachat.verify_ssl,
        )
        result = chat.embeddings(texts=texts)
        data = result.data if hasattr(result, "data") else result.get("data", [])
        vectors = [list(item.embedding if hasattr(item, "embedding") else item["embedding"]) for item in data]
        if len(vectors) == len(texts):
            return vectors
    except Exception:
        logger.exception("GigaChat embeddings failed, using zero vectors")
    return zeros


async def index_incidents() -> int:
    """Индексировать все инциденты в коллекцию ChromaDB 'incidents'."""
    settings = Settings()
    factory = get_session_factory()
    async with factory() as session:
        rows = (
            await session.execute(select(Incident).order_by(Incident.id.asc()))
        ).scalars().all()
    if not rows:
        logger.info("No incidents to index")
        return 0

    documents = [
        "\n".join(
            part
            for part in (row.title, row.description or "", row.explanation or "")
            if part
        )
        for row in rows
    ]
    embeddings = await asyncio.to_thread(_embed_texts, settings, documents)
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
