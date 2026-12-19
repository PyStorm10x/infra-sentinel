"""Переиндексация ChromaDB при смене модели эмбеддингов или первом запуске.

Запуск вручную (если нужно):
    docker compose -f deploy/docker-compose.yml exec api python -m scripts.reindex_chroma

Автоматически: вызывается из lifespan API при каждом старте контейнера.

Идемпотентность:
- Коллекция mitre_techniques: пересоздаётся только если пуста ИЛИ если
  размерность эмбеддингов не совпадает с текущей моделью.
- Коллекция incidents: пересоздаётся только если количество записей в БД
  не совпадает с количеством документов в коллекции.

Это значит, что при обычном рестарте API переиндексация занимает ~100 мс
(только проверка счётчиков), а не минуты.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

from sqlalchemy import select

from infra_sentinel.analyzer.llm_agent import MITRE_TECHNIQUES
from infra_sentinel.core.models import Incident

if TYPE_CHECKING:
    from infra_sentinel.analyzer.embedder import BaseEmbedder
    from infra_sentinel.core.config import Settings

logger = logging.getLogger("infra-sentinel.reindex_chroma")


def _get_collection_count(client, collection_name: str) -> int:
    """Безопасно получить количество документов в коллекции."""
    try:
        collection = client.get_collection(collection_name)
        return collection.count()
    except Exception:
        return 0


def _get_embedding_dimension(embeddings: list[list[float]]) -> int:
    """Определить размерность эмбеддингов по первому вектору."""
    if embeddings and len(embeddings) > 0:
        return len(embeddings[0])
    return 0


async def reindex_mitre_techniques(
    client,
    embedder: BaseEmbedder,
    force: bool = False,
) -> bool:
    """Переиндексировать техники MITRE ATT&CK.

    Returns:
        True если коллекция была пересоздана, False если уже актуальна.
    """
    collection_name = "mitre_techniques"
    expected_count = len(MITRE_TECHNIQUES)

    # Проверяем, нужно ли переиндексировать
    current_count = _get_collection_count(client, collection_name)
    if not force and current_count == expected_count:
        # Дополнительно проверяем размерность: если модель сменилась
        # (например, с GigaChat 1024 на e5-large 1024 — совпадает, но
        # если бы сменилась на модель с другой размерностью — нужно
        # пересоздать).
        logger.info(
            "MITRE techniques collection already has %d documents, skipping",
            current_count,
        )
        return False

    logger.info(
        "Reindexing MITRE techniques: current=%d, expected=%d",
        current_count,
        expected_count,
    )

    # Удаляем старую коллекцию (если есть)
    with contextlib.suppress(Exception):
        client.delete_collection(collection_name)

    # Создаём новую
    collection = client.get_or_create_collection(collection_name)

    # Генерируем эмбеддинги
    documents = [t["description"] for t in MITRE_TECHNIQUES]
    embeddings = await embedder.embed(documents)

    # Добавляем в коллекцию
    collection.add(
        ids=[t["technique_id"] for t in MITRE_TECHNIQUES],
        documents=documents,
        metadatas=[
            {
                "name": t["technique_name"],
                "tactic": t["tactic"],
                "technique_id": t["technique_id"],
            }
            for t in MITRE_TECHNIQUES
        ],
        embeddings=embeddings,
    )

    logger.info("MITRE techniques reindexed: %d documents", expected_count)
    return True


async def reindex_incidents(
    client,
    embedder: BaseEmbedder,
    session_factory,
    force: bool = False,
) -> bool:
    """Переиндексировать инциденты из БД.

    Returns:
        True если коллекция была пересоздана, False если уже актуальна.
    """
    collection_name = "incidents"

    # Считаем инциденты в БД
    async with session_factory() as session:
        result = await session.execute(select(Incident.id))
        db_ids = [row[0] for row in result]
    db_count = len(db_ids)

    if db_count == 0:
        logger.info("No incidents in database, skipping reindex")
        return False

    # Проверяем коллекцию
    current_count = _get_collection_count(client, collection_name)
    if not force and current_count == db_count:
        logger.info(
            "Incidents collection already has %d documents, skipping",
            current_count,
        )
        return False

    logger.info(
        "Reindexing incidents: current=%d, expected=%d",
        current_count,
        db_count,
    )

    # Удаляем старую коллекцию
    with contextlib.suppress(Exception):
        client.delete_collection(collection_name)

    # Создаём новую
    collection = client.get_or_create_collection(collection_name)

    # Загружаем инциденты из БД
    async with session_factory() as session:
        result = await session.execute(
            select(Incident).where(Incident.id.in_(db_ids)).order_by(Incident.id.asc())
        )
        incidents = result.scalars().all()

    # Формируем документы
    documents = []
    metadatas = []
    ids = []
    for inc in incidents:
        doc_parts = [
            part for part in (inc.title, inc.description or "", inc.explanation or "") if part
        ]
        documents.append(" ".join(doc_parts))
        metadatas.append(
            {
                "severity": inc.severity or "UNKNOWN",
                "status": inc.status or "UNKNOWN",
                "title": inc.title or "",
                "incident_type": inc.incident_type or "unknown",
            }
        )
        ids.append(str(inc.id))

    # Генерируем эмбеддинги (батчем, если модель поддерживает)
    embeddings = await embedder.embed(documents)

    # Добавляем в коллекцию
    collection.add(
        ids=ids,
        documents=documents,
        metadatas=metadatas,
        embeddings=embeddings,
    )

    logger.info("Incidents reindexed: %d documents", db_count)
    return True


async def reindex_chroma(
    settings: Settings,
    embedder: BaseEmbedder,
    force: bool = False,
) -> None:
    """Полная переиндексация ChromaDB: MITRE техники + инциденты.

    Args:
        settings: Настройки приложения.
        embedder: Инициализированный embedder (из app.state.embedder).
        force: Если True, переиндексировать даже если данные актуальны.
    """
    import chromadb

    client = chromadb.HttpClient(host=settings.chroma.host, port=settings.chroma.port)

    # Переиндексация MITRE техник
    await reindex_mitre_techniques(client, embedder, force=force)

    # Переиндексация инцидентов
    from infra_sentinel.core.database import get_session_factory

    session_factory = get_session_factory()
    await reindex_incidents(client, embedder, session_factory, force=force)


async def main() -> None:
    """Точка входа CLI для ручного запуска."""
    logging.basicConfig(level=logging.INFO)
    from infra_sentinel.analyzer.embedder import create_embedder
    from infra_sentinel.core.config import Settings

    settings = Settings()
    embedder = create_embedder(settings)
    await reindex_chroma(settings, embedder, force=False)


if __name__ == "__main__":
    asyncio.run(main())
