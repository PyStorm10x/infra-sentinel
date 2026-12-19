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
