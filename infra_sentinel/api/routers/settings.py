"""Административные настройки: переключение провайдера эмбеддингов."""

from __future__ import annotations

import asyncio
import logging
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, Field

from infra_sentinel.analyzer.embedder import create_embedder
from infra_sentinel.api.deps import verify_admin_key

logger = logging.getLogger("infra-sentinel.settings")

router = APIRouter(prefix="/settings", tags=["settings"])


async def _reindex_after_switch(settings, embedder, app) -> None:
    """Переиндексировать векторные коллекции после смены провайдера.

    Запускается в фоне: POST /settings/embedding-provider отвечает сразу, а
    MITRE-техники, инциденты и документация пересобираются с новыми
    векторами. Метрики и события безопасности в ChromaDB не хранятся, их
    переиндексация не затрагивается.
    """
    lock = getattr(app.state, "embedder_reindex_lock", None)
    if lock is None:
        lock = asyncio.Lock()
        app.state.embedder_reindex_lock = lock

    async with lock:
        # Пока ждали блокировку, могла произойти ещё одна смена провайдера —
        # тогда актуальную переиндексацию выполнит следующий вызов.
        if app.state.embedder is not embedder:
            logger.info("Embedder reindex skipped: superseded by a newer switch")
            return

        try:
            from scripts.reindex_chroma import DimensionMismatchError, reindex_chroma

            try:
                await reindex_chroma(settings, embedder, force=True)
            except DimensionMismatchError:
                logger.warning("Embedding dimension changed after switch, recreating collections")
                await reindex_chroma(settings, embedder, force=True, recreate=True)
            logger.info("ChromaDB reindex completed after embedder switch")
        except Exception:
            logger.exception("ChromaDB reindex failed after embedder switch")

        try:
            from infra_sentinel.api.docs_index import index_docs

            await index_docs(embedder, settings.chroma.host, settings.chroma.port, force=True)
            logger.info("Docs index completed after embedder switch")
        except Exception:
            logger.exception("Docs index failed after embedder switch")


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
    background_tasks: BackgroundTasks,
) -> dict:
    """Переключить провайдер эмбеддингов (admin).

    Сохраняет выбор в app.state, чтобы последующие запросы использовали
    новый провайдер без перезапуска приложения. В фоне переиндексирует
    векторные коллекции ChromaDB под новые векторы.
    """
    settings = request.app.state.settings
    settings.embedding_provider = data.provider
    settings.local_embedding_model = data.model
    new_embedder = create_embedder(settings)
    request.app.state.embedder = new_embedder
    background_tasks.add_task(_reindex_after_switch, settings, new_embedder, request.app)
    return {
        "ok": True,
        "provider": data.provider,
        "model": data.model,
        "dimension": new_embedder.dimension,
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
