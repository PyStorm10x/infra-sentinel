"""Индексация документации проекта в ChromaDB для LLM-чата.

Идемпотентно: если коллекция project_docs содержит ожидаемое число чанков,
переиндексация пропускается (паттерн reindex_chroma).
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger("infra-sentinel.docs-index")

DOCS_DIR = Path("docs")  # относительно WORKDIR /app в контейнере
CHUNK_SIZE = 900  # символов на чанк: ~2-3 абзаца, помещается в контекст
CHUNK_OVERLAP = 100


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


async def index_docs(embedder, chroma_host: str, chroma_port: int) -> None:
    """Индексировать docs в коллекцию project_docs (идемпотентно)."""
    import chromadb

    items = collect_doc_chunks()
    if not items:
        logger.info("No doc chunks found, skipping docs index")
        return

    client = chromadb.HttpClient(host=chroma_host, port=chroma_port)
    try:
        collection = client.get_collection("project_docs")
        if collection.count() == len(items):
            logger.info("Docs index up to date: %d chunks", collection.count())
            return
        client.delete_collection("project_docs")
    except Exception:
        pass  # коллекции нет — создадим ниже

    collection = client.get_or_create_collection("project_docs")
    ids = [it[0] for it in items]
    documents = [it[1] for it in items]
    metadatas = [{"source": it[2]} for it in items]
    embeddings = await embedder.embed(documents)
    collection.add(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
    logger.info("Docs indexed: %d chunks from docs/", len(items))
