"""Тесты эндпоинта чата по документации."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from infra_sentinel.api.main import create_app
from infra_sentinel.core.config import Settings


@pytest.fixture
def app() -> FastAPI:
    """Приложение без lifespan (без похода в БД/ChromaDB) с фейковым embedder."""
    application = create_app(settings=Settings(_env_file=None, environment="development"))

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    application.state.embedder = SimpleNamespace(embed=fake_embed)
    return application


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


def test_ask_short_question_rejected(client: TestClient) -> None:
    resp = client.post("/api/v1/docs/ask", json={"question": "hi"})
    assert resp.status_code == 422


def test_ask_no_docs_returns_friendly(client: TestClient) -> None:
    """Если коллекция не проиндексирована — 200 с подсказкой, не 500."""

    async def fake_embed(texts):
        return [[0.1] * 1024]

    client.app.state.embedder.embed = fake_embed  # type: ignore[attr-defined]
    with patch("chromadb.HttpClient") as mock_chroma:
        mock_chroma.return_value.get_collection.side_effect = Exception("not found")
        resp = client.post("/api/v1/docs/ask", json={"question": "Как устроена агрегация?"})
    assert resp.status_code == 200
    assert "answer" in resp.json()


def test_chunk_markdown_splits_by_headers() -> None:
    from infra_sentinel.api.docs_index import chunk_markdown

    md = "## Введение\n" + ("текст " * 200) + "\n## Вторая секция\n" + ("данные " * 200)
    chunks = chunk_markdown(md)
    assert len(chunks) >= 2
    assert any("Введение" in c for c in chunks)


def test_embedder_identity_distinguishes_models() -> None:
    """Идентификатор эмбеддера различает провайдеров и модели."""
    from infra_sentinel.analyzer.embedder import (
        FallbackEmbedder,
        GigaChatEmbedder,
        LocalEmbedder,
    )
    from infra_sentinel.api.docs_index import embedder_identity

    settings = Settings(_env_file=None, environment="development")
    local = LocalEmbedder("intfloat/multilingual-e5-large")
    fallback = FallbackEmbedder(GigaChatEmbedder(settings), local)

    assert embedder_identity(local) == "local:intfloat/multilingual-e5-large"
    assert embedder_identity(fallback) == "gigachat+local:intfloat/multilingual-e5-large"
    assert embedder_identity(LocalEmbedder("other/model")) != embedder_identity(local)


async def test_index_docs_skips_when_embedder_matches() -> None:
    """Счётчик и идентификатор модели совпали — переиндексация не нужна."""
    from unittest.mock import AsyncMock, MagicMock

    from infra_sentinel.api import docs_index

    items = docs_index.collect_doc_chunks()
    assert items

    collection = MagicMock()
    collection.count.return_value = len(items)
    collection.metadata = {docs_index.EMBEDDER_META_KEY: "local:model-a"}
    client = MagicMock()
    client.get_collection.return_value = collection

    embedder = SimpleNamespace(identity="local:model-a", embed=AsyncMock())

    with patch("chromadb.HttpClient", return_value=client):
        await docs_index.index_docs(embedder, "chromadb", 8000)

    client.delete_collection.assert_not_called()
    client.get_or_create_collection.assert_not_called()
    embedder.embed.assert_not_awaited()


async def test_index_docs_reindexes_when_embedder_changes() -> None:
    """Смена модели эмбеддингов пересоздаёт коллекцию с новыми метаданными."""
    from unittest.mock import MagicMock

    from infra_sentinel.api import docs_index

    items = docs_index.collect_doc_chunks()
    old_collection = MagicMock()
    old_collection.count.return_value = len(items)
    old_collection.metadata = {docs_index.EMBEDDER_META_KEY: "local:model-a"}
    new_collection = MagicMock()
    client = MagicMock()
    client.get_collection.return_value = old_collection
    client.get_or_create_collection.return_value = new_collection

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    embedder = SimpleNamespace(identity="local:model-b", embed=fake_embed)

    with patch("chromadb.HttpClient", return_value=client):
        await docs_index.index_docs(embedder, "chromadb", 8000)

    client.delete_collection.assert_called_once_with(docs_index.COLLECTION_NAME)
    client.get_or_create_collection.assert_called_once_with(
        docs_index.COLLECTION_NAME,
        metadata={docs_index.EMBEDDER_META_KEY: "local:model-b"},
    )
    new_collection.add.assert_called_once()
    assert len(new_collection.add.call_args.kwargs["ids"]) == len(items)


async def test_index_docs_reindexes_legacy_collection_without_metadata() -> None:
    """Коллекция без метаданных эмбеддера (старый формат) переиндексируется."""
    from unittest.mock import MagicMock

    from infra_sentinel.api import docs_index

    items = docs_index.collect_doc_chunks()
    legacy = MagicMock()
    legacy.count.return_value = len(items)
    legacy.metadata = None
    new_collection = MagicMock()
    client = MagicMock()
    client.get_collection.return_value = legacy
    client.get_or_create_collection.return_value = new_collection

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    embedder = SimpleNamespace(identity="local:model-a", embed=fake_embed)

    with patch("chromadb.HttpClient", return_value=client):
        await docs_index.index_docs(embedder, "chromadb", 8000)

    client.delete_collection.assert_called_once_with(docs_index.COLLECTION_NAME)
    new_collection.add.assert_called_once()


async def test_index_docs_force_stores_actual_provider() -> None:
    """При force-переиндексации в метаданные пишется фактически ответивший провайдер."""
    from unittest.mock import MagicMock

    from infra_sentinel.api import docs_index

    items = docs_index.collect_doc_chunks()
    old_collection = MagicMock()
    old_collection.count.return_value = len(items)
    old_collection.metadata = {docs_index.EMBEDDER_META_KEY: "gigachat"}
    new_collection = MagicMock()
    client = MagicMock()
    client.get_collection.return_value = old_collection
    client.get_or_create_collection.return_value = new_collection

    embedder = SimpleNamespace(
        identity="gigachat+local:model-a",
        possible_identities=lambda: {"gigachat", "local:model-a"},
    )

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        # Primary (GigaChat) упал — фактически ответил локальный fallback.
        embedder.last_identity = "local:model-a"
        return [[0.1] * 1024 for _ in texts]

    embedder.embed = fake_embed

    with patch("chromadb.HttpClient", return_value=client):
        await docs_index.index_docs(embedder, "chromadb", 8000, force=True)

    client.delete_collection.assert_called_once_with(docs_index.COLLECTION_NAME)
    client.get_or_create_collection.assert_called_once_with(
        docs_index.COLLECTION_NAME,
        metadata={docs_index.EMBEDDER_META_KEY: "local:model-a"},
    )
