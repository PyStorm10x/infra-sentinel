"""Системный статус для страницы /health (Phase 4.1)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Request
from sqlalchemy import func, select, text

from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_session_factory
from infra_sentinel.core.models import Incident, Metric

router = APIRouter(prefix="/status", tags=["status"])


async def _check_db(settings: Settings) -> tuple[str, str | None, str | None]:
    """Проверить БД и заодно вернуть свежесть collector/analyzer."""
    try:
        factory = get_session_factory()
        async with factory() as session:
            await session.execute(text("SELECT 1"))
            collector = (
                await session.execute(select(func.max(Metric.timestamp)))
            ).scalar_one_or_none()
            analyzer = (
                await session.execute(select(func.max(Incident.created_at)))
            ).scalar_one_or_none()
        return (
            "ok",
            collector.isoformat() if collector else None,
            analyzer.isoformat() if analyzer else None,
        )
    except Exception:
        return "fail", None, None


async def _check_redis(settings: Settings) -> str:
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis.url, decode_responses=True)
        try:
            pong = await client.ping()
            return "ok" if pong else "fail"
        finally:
            await client.aclose()
    except Exception:
        return "fail"


async def _check_chroma(settings: Settings) -> str:
    try:
        import httpx

        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{settings.chroma_url}/api/v1/heartbeat")
            return "ok" if response.status_code == 200 else "fail"
    except Exception:
        return "fail"


async def _check_llm(settings: Settings) -> str:
    if not settings.gigachat_auth_key:
        return "fail"
    try:
        factory = get_session_factory()
        cutoff = datetime.now(UTC) - timedelta(hours=1)
        async with factory() as session:
            recent_fallback = (
                await session.execute(
                    select(Incident.id)
                    .where(Incident.llm_fallback.is_(True), Incident.created_at >= cutoff)
                    .limit(1)
                )
            ).scalar_one_or_none()
        return "degraded" if recent_fallback is not None else "ok"
    except Exception:
        return "degraded"


@router.get("", summary="Получить статус компонентов системы")
async def get_status(request: Request) -> dict:
    """Публичный статус БД, Redis, ChromaDB, LLM, Telegram и свежести данных."""
    settings: Settings = request.app.state.settings
    db_status, collector_last_seen, analyzer_last_seen = await _check_db(settings)
    redis_status = await _check_redis(settings)
    chroma_status = await _check_chroma(settings)
    llm_status = await _check_llm(settings)
    telegram_status = "ok" if settings.telegram.is_configured else "disabled"
    return {
        "db": db_status,
        "redis": redis_status,
        "chroma": chroma_status,
        "llm": llm_status,
        "telegram": telegram_status,
        "collector_last_seen": collector_last_seen,
        "analyzer_last_seen": analyzer_last_seen,
    }
