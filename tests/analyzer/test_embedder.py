"""Тесты для системы эмбеддингов."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from infra_sentinel.analyzer.embedder import (
    EMBEDDING_DIM,
    FallbackEmbedder,
    GigaChatEmbedder,
    LocalEmbedder,
    create_embedder,
)
from infra_sentinel.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, environment="development")


def test_create_embedder_default_is_local(settings: Settings) -> None:
    """По умолчанию (embedding_provider=local) создаётся LocalEmbedder."""
    embedder = create_embedder(settings)
    assert isinstance(embedder, LocalEmbedder)


def test_create_embedder_gigachat_is_fallback(settings: Settings) -> None:
    """При embedding_provider=gigachat создаётся FallbackEmbedder."""
    settings.embedding_provider = "gigachat"
    embedder = create_embedder(settings)
    assert isinstance(embedder, FallbackEmbedder)


def test_create_embedder_local(settings: Settings) -> None:
    """При embedding_provider=local создаётся LocalEmbedder."""
    settings.embedding_provider = "local"
    embedder = create_embedder(settings)
    assert isinstance(embedder, LocalEmbedder)


def test_gigachat_embedder_dimension(settings: Settings) -> None:
    """GigaChat embedder возвращает размерность 1024."""
    embedder = GigaChatEmbedder(settings)
    assert embedder.dimension == 1024


def test_local_embedder_dimension() -> None:
    """Local embedder возвращает размерность 1024."""
    embedder = LocalEmbedder("intfloat/multilingual-e5-large")
    assert embedder.dimension == 1024
    assert EMBEDDING_DIM == 1024


@pytest.mark.asyncio
async def test_fallback_uses_secondary_on_error(settings: Settings) -> None:
    """FallbackEmbedder переключается на резервный при ошибке основного."""
    primary = AsyncMock()
    primary.embed.side_effect = Exception("API error")
    primary.dimension = 1024

    fallback = AsyncMock()
    fallback.embed.return_value = [[0.1] * 1024]
    fallback.dimension = 1024

    embedder = FallbackEmbedder(primary=primary, fallback=fallback)
    result = await embedder.embed(["test"])

    primary.embed.assert_awaited_once()
    fallback.embed.assert_awaited_once()
    assert len(result) == 1
    assert len(result[0]) == 1024
