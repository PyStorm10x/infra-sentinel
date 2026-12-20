"""Переиндексация ChromaDB при смене модели эмбеддингов или первом запуске.

Запуск вручную (если нужно):
    docker compose -f deploy/docker-compose.yml exec api python -m scripts.reindex_chroma

Автоматически: вызывается из lifespan API при каждом старте контейнера.

Идемпотентность:
- Коллекция mitre_techniques: пересоздаётся только если пуста, если
  количество документов не совпадает с MITRE_TECHNIQUES, ИЛИ если
  идентификатор эмбеддера в метаданных коллекции не входит в набор
  возможных провайдеров текущего embedder'а (смена модели/провайдера).
- Коллекция incidents: досинхронизируется инкрементально — добавляются
  только новые инциденты, удаляются только удалённые из БД. Полная
  переиндексация (батчами) выполняется только при force, отсутствии
  коллекции или смене эмбеддера.

В метаданные коллекций записывается фактический провайдер, отдавший
векторы (``embedder.last_identity``), — чтобы векторы из разных векторных
пространств не смешивались.

Индексация инцидентов идёт батчами (``INCIDENT_BATCH_SIZE``): за один
проход берутся, эмбеддятся и добавляются только пачки документов, поэтому
рост БД не приводит к огромным спискам в памяти и таймаутам API.

Это значит, что при обычном рестарте API переиндексация занимает ~100 мс
(только проверка счётчиков, метаданных и списка id), а не минуты.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

from sqlalchemy import select

from infra_sentinel.analyzer.embedder import (
    EMBEDDER_META_KEY,
    collection_embedder_id,
    embedder_identities,
    embedder_identity,
)
from infra_sentinel.analyzer.llm_agent import MITRE_TECHNIQUES
from infra_sentinel.core.models import Incident

if TYPE_CHECKING:
    from infra_sentinel.analyzer.embedder import BaseEmbedder
    from infra_sentinel.core.config import Settings

logger = logging.getLogger("infra-sentinel.reindex_chroma")

COLLECTION_NAMES = ("mitre_techniques", "incidents")

# Размер пачки при индексации инцидентов: за один проход из БД берётся,
# эмбеддится и добавляется в ChromaDB не более этого числа документов.
INCIDENT_BATCH_SIZE = 100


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

    # Получаем существующую коллекцию (если есть) — нужны счётчик и метаданные
    try:
        collection = client.get_collection(collection_name)
    except Exception:
        collection = None
    current_count = collection.count() if collection is not None else 0

    # Проверяем, нужно ли переиндексировать
    if not force and collection is not None and current_count == expected_count:
        stored_id = collection_embedder_id(collection)
        if stored_id in embedder_identities(embedder):
            logger.info(
                "MITRE techniques collection already has %d documents (embedder=%s), skipping",
                current_count,
                stored_id,
            )
            return False
        logger.info(
            "MITRE techniques embedder changed: stored=%s, allowed=%s, reindexing",
            stored_id,
            sorted(embedder_identities(embedder)),
        )

    logger.info(
        "Reindexing MITRE techniques: current=%d, expected=%d",
        current_count,
        expected_count,
    )

    # Генерируем эмбеддинги
    documents = [t["description"] for t in MITRE_TECHNIQUES]
    embeddings = await embedder.embed(documents)
    embedder_id = embedder_identity(embedder)

    # Удаляем старую коллекцию (если есть)
    if collection is not None:
        with contextlib.suppress(Exception):
            client.delete_collection(collection_name)

    # Создаём новую с метаданными фактического эмбеддера
    collection = client.get_or_create_collection(
        collection_name,
        metadata={EMBEDDER_META_KEY: embedder_id},
    )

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

    logger.info(
        "MITRE techniques reindexed: %d documents (embedder=%s)",
        expected_count,
        embedder_id,
    )
    return True


async def _fetch_incident_ids(session_factory) -> list[int]:
    """Список id всех инцидентов в БД (по возрастанию)."""
    async with session_factory() as session:
        result = await session.execute(select(Incident.id).order_by(Incident.id.asc()))
        return [int(row[0]) for row in result]


async def _load_incidents(session_factory, ids: list[int]) -> list[Incident]:
    """Загрузить инциденты из БД по списку id."""
    if not ids:
        return []
    async with session_factory() as session:
        result = await session.execute(
            select(Incident).where(Incident.id.in_(ids)).order_by(Incident.id.asc())
        )
        return list(result.scalars().all())


def _build_incident_payload(incidents: list[Incident]):
    """Сформировать списки (documents, metadatas, ids) для коллекции."""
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
    return documents, metadatas, ids


def _collection_ids(collection) -> set[str] | None:
    """Множество id документов коллекции; None если получить их не удалось."""
    try:
        res = collection.get(include=[])
    except Exception:
        return None
    ids = res.get("ids") if isinstance(res, dict) else getattr(res, "ids", None)
    if ids is None:
        return None
    return {str(i) for i in ids}


async def _add_incidents_batched(collection, embedder, session_factory, ids: list[int]) -> None:
    """Индексировать инциденты батчами: выборка из БД → эмбеддинги → add."""
    for start in range(0, len(ids), INCIDENT_BATCH_SIZE):
        batch = ids[start : start + INCIDENT_BATCH_SIZE]
        incidents = await _load_incidents(session_factory, batch)
        if not incidents:
            continue
        documents, metadatas, out_ids = _build_incident_payload(incidents)
        embeddings = await embedder.embed(documents)
        collection.add(ids=out_ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
        logger.info("Incidents indexed: %d/%d", start + len(incidents), len(ids))


async def _rebuild_incidents(
    client,
    embedder: BaseEmbedder,
    session_factory,
    db_ids: list[int],
    embedder_id: str,
    first=None,
) -> bool:
    """Полная переиндексация инцидентов батчами (коллекция пересоздаётся).

    first: заранее подготовленная пачка (incidents, documents, metadatas,
    ids, embeddings) — результат эмбеддинга первого батча, чтобы не
    считать его векторы повторно. out_ids может быть произвольным
    подмножеством db_ids (не обязательно первыми N id), поэтому остаток
    вычисляется по множеству id, а не по срезу.
    """
    collection_name = "incidents"
    with contextlib.suppress(Exception):
        client.delete_collection(collection_name)
    collection = client.get_or_create_collection(
        collection_name,
        metadata={EMBEDDER_META_KEY: embedder_id},
    )
    if first is not None:
        _incidents, documents, metadatas, out_ids, embeddings = first
        collection.add(ids=out_ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
        added = {str(i) for i in out_ids}
        rest = [i for i in db_ids if str(i) not in added]
    else:
        rest = db_ids
    await _add_incidents_batched(collection, embedder, session_factory, rest)
    return True


async def reindex_incidents(
    client,
    embedder: BaseEmbedder,
    session_factory,
    force: bool = False,
) -> bool:
    """Синхронизировать коллекцию инцидентов с БД.

    Инкрементально (по умолчанию): добавляются только новые инциденты,
    удаляются только удалённые из БД. Полная переиндексация батчами —
    при force, отсутствии коллекции или смене эмбеддера.

    Returns:
        True если коллекция была изменена, False если уже актуальна.
    """
    collection_name = "incidents"

    db_ids = await _fetch_incident_ids(session_factory)
    db_count = len(db_ids)

    # Проверяем коллекцию
    try:
        collection = client.get_collection(collection_name)
    except Exception:
        collection = None
    current_count = collection.count() if collection is not None else 0
    stored_id = collection_embedder_id(collection) if collection is not None else None

    # БД пуста: чистим устаревшие векторы, чтобы поиск не находил удалённое
    if db_count == 0:
        if current_count > 0:
            logger.info(
                "No incidents in database, removing stale collection (%d docs)",
                current_count,
            )
            with contextlib.suppress(Exception):
                client.delete_collection(collection_name)
        else:
            logger.info("No incidents in database, skipping reindex")
        return False

    # Инкрементальная досинхронизация: коллекция совместима с эмбеддером
    if not force and collection is not None and stored_id in embedder_identities(embedder):
        ids_set = _collection_ids(collection)
        if ids_set is None and current_count == db_count:
            logger.info(
                "Incidents collection already has %d documents (embedder=%s), skipping",
                current_count,
                stored_id,
            )
            return False

        if ids_set is not None:
            db_id_strs = {str(i) for i in db_ids}
            to_delete = ids_set - db_id_strs
            to_add = [i for i in db_ids if str(i) not in ids_set]

            if not to_add and not to_delete:
                logger.info(
                    "Incidents collection up to date: %d documents (embedder=%s)",
                    current_count,
                    stored_id,
                )
                return False

            logger.info(
                "Incidents sync: current=%d, db=%d, to_add=%d, to_delete=%d",
                current_count,
                db_count,
                len(to_add),
                len(to_delete),
            )

            if to_delete:
                with contextlib.suppress(Exception):
                    collection.delete(ids=sorted(to_delete))

            if not to_add:
                return True

            # Эмбеддим первый батч до пересоздания коллекции: узнаём фактического
            # провайдера (например, GigaChat мог "ожить" после fallback).
            first_ids = to_add[:INCIDENT_BATCH_SIZE]
            first_incidents = await _load_incidents(session_factory, first_ids)
            documents, metadatas, out_ids = _build_incident_payload(first_incidents)
            embeddings = await embedder.embed(documents)
            actual_id = embedder_identity(embedder)

            if actual_id != stored_id:
                logger.info(
                    "Incidents embedder changed during sync: %s -> %s, full rebuild",
                    stored_id,
                    actual_id,
                )
                return await _rebuild_incidents(
                    client,
                    embedder,
                    session_factory,
                    db_ids,
                    actual_id,
                    first=(first_incidents, documents, metadatas, out_ids, embeddings),
                )

            collection.add(
                ids=out_ids, documents=documents, metadatas=metadatas, embeddings=embeddings
            )
            await _add_incidents_batched(
                collection, embedder, session_factory, to_add[INCIDENT_BATCH_SIZE:]
            )
            logger.info("Incidents sync completed: %d documents added", len(to_add))
            return True

        # Список id получить не удалось, а счётчики не сходятся — надёжнее
        # пересоздать коллекцию целиком (полная переиндексация ниже).
        logger.info("Cannot fetch collection ids, falling back to full reindex")

    # Полная переиндексация: force, нет коллекции или сменился эмбеддер
    if collection is not None and stored_id not in embedder_identities(embedder):
        logger.info(
            "Incidents embedder changed: stored=%s, allowed=%s, reindexing",
            stored_id,
            sorted(embedder_identities(embedder)),
        )

    logger.info(
        "Reindexing incidents: current=%d, expected=%d",
        current_count,
        db_count,
    )

    # Эмбеддим первый батч, чтобы узнать фактического провайдера до пересоздания
    first_incidents = await _load_incidents(session_factory, db_ids[:INCIDENT_BATCH_SIZE])
    documents, metadatas, out_ids = _build_incident_payload(first_incidents)
    embeddings = await embedder.embed(documents)
    embedder_id = embedder_identity(embedder)

    await _rebuild_incidents(
        client,
        embedder,
        session_factory,
        db_ids,
        embedder_id,
        first=(first_incidents, documents, metadatas, out_ids, embeddings),
    )

    logger.info(
        "Incidents reindexed: %d documents (embedder=%s)",
        db_count,
        embedder_id,
    )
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
    # Сторонние библиотеки на INFO слишком шумные: SQLAlchemy echo в development
    # печатает каждый запрос, httpx/huggingface/sentence-transformers — каждый
    # HTTP-запрос и шаг загрузки, телеметрия ChromaDB — безвредный ERROR posthog.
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
