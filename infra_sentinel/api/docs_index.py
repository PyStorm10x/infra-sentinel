"""Индексация документации проекта в ChromaDB для LLM-чата.

Идемпотентно: если коллекция project_docs содержит ожидаемое число чанков
И проиндексирована той же моделью эмбеддингов, переиндексация пропускается
(паттерн reindex_chroma). Идентификатор модели/провайдера хранится в
метаданных коллекции: при смене провайдера или модели коллекция
пересоздаётся автоматически, чтобы векторы не смешивались из разных
векторных пространств (даже при совпадающей размерности 1024).
"""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

from infra_sentinel.analyzer.embedder import (
    EMBEDDER_META_KEY,
    collection_embedder_id,
    embedder_identities,
    embedder_identity,
)

logger = logging.getLogger("infra-sentinel.docs-index")

DOCS_DIR = Path("docs")  # относительно WORKDIR /app в контейнере
CHUNK_SIZE = 900  # символов на чанк: ~2-3 абзаца, помещается в контекст
CHUNK_OVERLAP = 100
COLLECTION_NAME = "project_docs"


def chunk_markdown(text: str) -> list[str]:
    """Разбить markdown на чанки по заголовкам ## с добором до CHUNK_SIZE."""
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for line in text.splitlines():
        # Новый заголовок второго уровня — граница чанка
        if line.startswith("## ") and current_len > CHUNK_SIZE // 2:
            chunks.append("\n".join(current).strip())
            current, current_len = [], 0
        current.append(line)
        current_len += len(line)
        # Переполнение — закрыть чанк с перекрытием
        if current_len > CHUNK_SIZE:
            chunks.append("\n".join(current).strip())
            tail = "\n".join(current).strip()[-CHUNK_OVERLAP:]
            current, current_len = [tail], len(tail)
    if current and current_len > 50:
        chunks.append("\n".join(current).strip())
    return [c for c in chunks if len(c) > 50]


def collect_doc_chunks(docs_dir: Path = DOCS_DIR) -> list[tuple[str, str, str]]:
    """Собрать чанки из всех .md в docs/. Возвращает (id, chunk, source)."""
    if not docs_dir.is_dir():
        logger.warning("Docs directory %s not found, skipping index", docs_dir)
        return []
    items: list[tuple[str, str, str]] = []
    for path in sorted(docs_dir.rglob("*.md")):
        if path.name.lower().startswith("readme"):
            continue  # README дублирует другие файлы
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = str(path.relative_to(docs_dir))
        for i, chunk in enumerate(chunk_markdown(text)):
            items.append((f"{rel}#{i}", f"[{rel}] {chunk}", rel))
    return items


async def index_docs(
    embedder,
    chroma_host: str,
    chroma_port: int,
    force: bool = False,
) -> None:
    """Индексировать docs в коллекцию project_docs (идемпотентно).

    Коллекция считается актуальной, если совпадает число чанков и
    сохранённый в метаданных идентификатор эмбеддера входит в набор
    возможных для текущего embedder'а (для fallback-цепочки — любой из
    её провайдеров). После индексации в метаданные пишется фактический
    провайдер, отдавший векторы (``embedder.last_identity``).

    force=True переиндексирует коллекцию безусловно (используется, когда
    обнаружено несовпадение фактического провайдера с метаданными).
    """
    import chromadb

    items = collect_doc_chunks()
    if not items:
        logger.info("No doc chunks found, skipping docs index")
        return

    client = chromadb.HttpClient(host=chroma_host, port=chroma_port)
    try:
        collection = client.get_collection(COLLECTION_NAME)
    except Exception:
        collection = None  # коллекции нет — создадим ниже

    if collection is not None and not force:
        stored_id = collection_embedder_id(collection)
        acceptable = embedder_identities(embedder)
        if collection.count() == len(items) and stored_id in acceptable:
            logger.info(
                "Docs index up to date: %d chunks (embedder=%s)",
                collection.count(),
                stored_id,
            )
            return
        logger.info(
            "Docs index stale: chunks=%d (expected %d), embedder=%s (allowed=%s), reindexing",
            collection.count(),
            len(items),
            stored_id,
            sorted(acceptable),
        )

    ids = [it[0] for it in items]
    documents = [it[1] for it in items]
    metadatas = [{"source": it[2]} for it in items]
    embeddings = await embedder.embed(documents)
    embedder_id = embedder_identity(embedder)

    if collection is not None:
        with contextlib.suppress(Exception):
            client.delete_collection(COLLECTION_NAME)

    collection = client.get_or_create_collection(
        COLLECTION_NAME,
        metadata={EMBEDDER_META_KEY: embedder_id},
    )
    collection.add(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
    logger.info("Docs indexed: %d chunks from docs/ (embedder=%s)", len(items), embedder_id)
