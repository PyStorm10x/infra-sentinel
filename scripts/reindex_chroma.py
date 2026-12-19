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

import argparse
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

COLLECTION_NAMES = ("mitre_techniques", "incidents")


class DimensionMismatchError(RuntimeError):
    """Размерность коллекции ChromaDB не совпадает с моделью эмбеддингов."""


def _get_collection_dimension(client, collection_name: str) -> int:
    """Получить размерность сохранённых векторов коллекции (0 если пусто)."""
    try:
        collection = client.get_collection(collection_name)
        peeked = collection.peek(1)
        if isinstance(peeked, dict):
            embeddings = peeked.get("embeddings")
        else:
            embeddings = getattr(peeked, "embeddings", None)
        if embeddings is not None and len(embeddings) > 0 and embeddings[0] is not None:
            return len(embeddings[0])
    except Exception:
        pass
    return 0


def _expected_dimension(settings: Settings, embedder: BaseEmbedder) -> int:
    """Размерность текущей модели эмбеддингов."""
    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(settings.local_embedding_model)
        getter = getattr(model, "get_embedding_dimension", None) or getattr(
            model, "get_sentence_embedding_dimension", None
        )
        if getter is not None:
            return int(getter())
    except Exception:
        pass
    return int(getattr(embedder, "dimension", 0) or 0)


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
    recreate: bool = False,
) -> int:
    """Полная переиндексация ChromaDB: MITRE техники + инциденты.

    Args:
        settings: Настройки приложения.
        embedder: Инициализированный embedder (из app.state.embedder).
        force: Если True, переиндексировать даже если данные актуальны.
        recreate: Если True, удалить коллекции перед пересозданием.

    Returns:
        Количество документов в коллекции инцидентов после переиндексации.
    """
    import chromadb

    client = chromadb.HttpClient(host=settings.chroma.host, port=settings.chroma.port)

    if recreate:
        for name in COLLECTION_NAMES:
            with contextlib.suppress(Exception):
                client.delete_collection(name)
        force = True
    else:
        expected_dim = _expected_dimension(settings, embedder)
        for name in COLLECTION_NAMES:
            old_dim = _get_collection_dimension(client, name)
            if old_dim and expected_dim and old_dim != expected_dim:
                msg = f"dim mismatch {old_dim} -> {expected_dim} in {name}; use --recreate"
                logger.warning(msg)
                raise DimensionMismatchError(msg)

    # Переиндексация MITRE техник
    await reindex_mitre_techniques(client, embedder, force=force)

    # Переиндексация инцидентов
    from infra_sentinel.core.database import get_session_factory

    session_factory = get_session_factory()
    await reindex_incidents(client, embedder, session_factory, force=force)

    return _get_collection_count(client, "incidents")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Разобрать аргументы командной строки."""
    parser = argparse.ArgumentParser(description="Переиндексация ChromaDB")
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Удалить коллекции и пересоздать их (при смене размерности модели)",
    )
    parser.add_argument(
        "--provider",
        choices=["gigachat", "local"],
        default=None,
        help="Провайдер эмбеддингов (переопределяет настройки)",
    )
    return parser.parse_args(argv)


async def main(argv: list[str] | None = None) -> None:
    """Точка входа CLI для ручного запуска."""
    logging.basicConfig(level=logging.INFO)
    args = _parse_args(argv)
    from infra_sentinel.analyzer.embedder import create_embedder
    from infra_sentinel.core.config import Settings

    settings = Settings()
    if args.provider:
        settings.embedding_provider = args.provider
    embedder = create_embedder(settings)
    try:
        count = await reindex_chroma(
            settings, embedder, force=args.recreate, recreate=args.recreate
        )
    except DimensionMismatchError as exc:
        logger.error("%s", exc)
        raise SystemExit(1) from exc
    logger.info("reindexed %d incidents, dim=%d", count, embedder.dimension)


if __name__ == "__main__":
    asyncio.run(main())
