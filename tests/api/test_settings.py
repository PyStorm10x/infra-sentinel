"""Тесты переключения провайдера эмбеддингов."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from infra_sentinel.api.main import create_app
from infra_sentinel.core.config import Settings

ADMIN_KEY = "test-admin-key-123"


@pytest.fixture
def app() -> FastAPI:
    """Приложение без lifespan с фейковым embedder в app.state."""
    settings = Settings(_env_file=None, environment="development", admin_api_key=ADMIN_KEY)
    application = create_app(settings=settings)
    application.state.embedder = SimpleNamespace(
        dimension=1024,
        identity="local:intfloat/multilingual-e5-large",
    )
    return application


def test_switch_embedder_schedules_reindex(app: FastAPI) -> None:
    """POST переключает провайдера и запускает фоновую переиндексацию."""
    client = TestClient(app)
    new_embedder = SimpleNamespace(
        dimension=1024,
        identity="local:intfloat/multilingual-e5-large",
    )
    reindex_mock = AsyncMock()
    docs_mock = AsyncMock()

    with (
        patch(
            "infra_sentinel.api.routers.settings.create_embedder",
            return_value=new_embedder,
        ),
        patch("scripts.reindex_chroma.reindex_chroma", new=reindex_mock),
        patch("infra_sentinel.api.docs_index.index_docs", new=docs_mock),
    ):
        resp = client.post(
            "/api/v1/settings/embedding-provider",
            json={"provider": "local", "model": "intfloat/multilingual-e5-large"},
            headers={"X-API-Key": ADMIN_KEY},
        )

    assert resp.status_code == 200
    assert resp.json()["provider"] == "local"
    assert app.state.embedder is new_embedder

    reindex_mock.assert_awaited_once()
    assert reindex_mock.call_args.args[1] is new_embedder
    assert reindex_mock.call_args.kwargs["force"] is True

    docs_mock.assert_awaited_once()
    assert docs_mock.call_args.args[0] is new_embedder
    assert docs_mock.call_args.kwargs["force"] is True


def test_switch_embedder_requires_admin_key(app: FastAPI) -> None:
    """Без административного ключа провайдер не переключается."""
    client = TestClient(app)
    with patch("infra_sentinel.api.routers.settings.create_embedder") as create_mock:
        resp = client.post(
            "/api/v1/settings/embedding-provider",
            json={"provider": "gigachat", "model": "intfloat/multilingual-e5-large"},
        )

    assert resp.status_code == 401
    create_mock.assert_not_called()
