"""Административные настройки: переключение провайдера эмбеддингов."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from infra_sentinel.analyzer.embedder import create_embedder
from infra_sentinel.api.deps import verify_admin_key

router = APIRouter(prefix="/settings", tags=["settings"])


class EmbeddingProviderUpdate(BaseModel):
    """Запрос на смену провайдера эмбеддингов."""

    provider: Literal["gigachat", "local"]
    model: str = Field(default="intfloat/multilingual-e5-large")


@router.post(
    "/embedding-provider",
    dependencies=[Depends(verify_admin_key)],
    summary="Переключить провайдер эмбеддингов",
)
async def set_embedding_provider(
    data: EmbeddingProviderUpdate,
    request: Request,
) -> dict:
    """Переключить провайдер эмбеддингов (admin).

    Сохраняет выбор в app.state, чтобы последующие запросы использовали
    новый провайдер без перезапуска приложения.
    """
    settings = request.app.state.settings
    settings.embedding_provider = data.provider
    settings.local_embedding_model = data.model
    request.app.state.embedder = create_embedder(settings)
    return {
        "ok": True,
        "provider": data.provider,
        "model": data.model,
        "dimension": request.app.state.embedder.dimension,
    }


@router.get(
    "/embedding-provider",
    summary="Текущий провайдер эмбеддингов",
)
async def get_embedding_provider(request: Request) -> dict:
    """Получить текущий провайдер эмбеддингов (public)."""
    settings = request.app.state.settings
    return {
        "provider": settings.embedding_provider,
        "model": settings.local_embedding_model,
        "dimension": request.app.state.embedder.dimension,
    }
