"""Тесты для скрипта переиндексации ChromaDB."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scripts.reindex_chroma import main


def _fake_settings() -> MagicMock:
    settings = MagicMock()
    settings.chroma.host = "localhost"
    settings.chroma.port = 8001
    settings.local_embedding_model = "intfloat/multilingual-e5-large"
    settings.embedding_provider = "local"
    return settings


@pytest.mark.asyncio
async def test_dim_mismatch_without_recreate_exits_1() -> None:
    """Несовпадение размерности без --recreate завершает скрипт с кодом 1."""
    client = MagicMock()
    collection = MagicMock()
    collection.peek.return_value = {"embeddings": [[0.0] * 512]}
    collection.count.return_value = 1
    client.get_collection.return_value = collection

    with (
        patch("chromadb.HttpClient", return_value=client),
        patch("scripts.reindex_chroma._expected_dimension", return_value=1024),
        patch("infra_sentinel.core.config.Settings", return_value=_fake_settings()),
        patch(
            "infra_sentinel.analyzer.embedder.create_embedder",
            return_value=MagicMock(dimension=1024),
        ),
        pytest.raises(SystemExit) as exc,
    ):
        await main([])

    assert exc.value.code == 1
    client.delete_collection.assert_not_called()


@pytest.mark.asyncio
async def test_dim_mismatch_with_recreate_deletes_and_reindexes() -> None:
    """С --recreate коллекции удаляются, переиндексация проходит без ошибки."""
    client = MagicMock()
    collection = MagicMock()
    collection.peek.return_value = {"embeddings": [[0.0] * 512]}
    collection.count.return_value = 2
    client.get_collection.return_value = collection

    with (
        patch("chromadb.HttpClient", return_value=client),
        patch("scripts.reindex_chroma._expected_dimension", return_value=1024),
        patch(
            "scripts.reindex_chroma.reindex_mitre_techniques",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "scripts.reindex_chroma.reindex_incidents",
            new=AsyncMock(return_value=True),
        ),
        patch("infra_sentinel.core.database.get_session_factory", return_value=MagicMock()),
        patch("infra_sentinel.core.config.Settings", return_value=_fake_settings()),
        patch(
            "infra_sentinel.analyzer.embedder.create_embedder",
            return_value=MagicMock(dimension=1024),
        ),
    ):
        await main(["--recreate"])

    assert client.delete_collection.call_count == 2
