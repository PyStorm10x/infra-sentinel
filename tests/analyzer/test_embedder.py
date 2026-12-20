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
    assert embedder.identity == "gigachat"
    assert embedder.last_identity == "gigachat"


def test_local_embedder_dimension() -> None:
    """Local embedder возвращает размерность 1024."""
    embedder = LocalEmbedder("intfloat/multilingual-e5-large")
    assert embedder.dimension == 1024
    assert EMBEDDING_DIM == 1024
    assert embedder.identity == "local:intfloat/multilingual-e5-large"
    assert embedder.last_identity == "local:intfloat/multilingual-e5-large"


@pytest.mark.asyncio
async def test_fallback_uses_secondary_on_error(settings: Settings) -> None:
    """FallbackEmbedder переключается на резервный при ошибке основного."""
    primary = AsyncMock()
    primary.embed.side_effect = Exception("API error")
    primary.dimension = 1024
    primary.identity = "gigachat"

    fallback = AsyncMock()
    fallback.embed.return_value = [[0.1] * 1024]
    fallback.dimension = 1024
    fallback.identity = "local:model-a"

    embedder = FallbackEmbedder(primary=primary, fallback=fallback)
    assert embedder.identity == "gigachat+local:model-a"
    assert embedder.possible_identities() == {"gigachat", "local:model-a"}

    result = await embedder.embed(["test"])

    primary.embed.assert_awaited_once()
    fallback.embed.assert_awaited_once()
    assert len(result) == 1
    assert len(result[0]) == 1024
    assert embedder.last_identity == "local:model-a"


@pytest.mark.asyncio
async def test_fallback_tracks_primary_when_it_succeeds() -> None:
    """Если основной провайдер ответил, last_identity указывает на него."""
    primary = AsyncMock()
    primary.embed.return_value = [[0.2] * 1024]
    primary.dimension = 1024
    primary.identity = "gigachat"

    fallback = AsyncMock()
    fallback.dimension = 1024
    fallback.identity = "local:model-a"

    embedder = FallbackEmbedder(primary=primary, fallback=fallback)
    await embedder.embed(["test"])

    primary.embed.assert_awaited_once()
    fallback.embed.assert_not_awaited()
    assert embedder.last_identity == "gigachat"


@pytest.mark.asyncio
async def test_gigachat_embed_batches_requests(settings: Settings) -> None:
    """GigaChat embeddings вызываются батчами, а не по одному тексту."""
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch

    from infra_sentinel.analyzer.embedder import GIGACHAT_EMBED_BATCH_SIZE

    def fake_embeddings(texts):
        return SimpleNamespace(
            data=[SimpleNamespace(index=i, embedding=[0.1] * 1024) for i in range(len(texts))]
        )

    chat = SimpleNamespace(embeddings=MagicMock(side_effect=fake_embeddings))
    texts = [f"text {i}" for i in range(GIGACHAT_EMBED_BATCH_SIZE + 5)]

    with patch("gigachat.GigaChat", return_value=chat):
        result = await GigaChatEmbedder(settings, auth_key="test-key").embed(texts)

    assert len(result) == len(texts)
    assert all(len(vec) == 1024 for vec in result)
    # 37 текстов при батче 32 → два запроса
    assert chat.embeddings.call_count == 2


@pytest.mark.asyncio
async def test_gigachat_embed_empty_texts(settings: Settings) -> None:
    """Пустой список текстов не приводит к вызову API."""
    result = await GigaChatEmbedder(settings, auth_key="test-key").embed([])

    assert result == []
