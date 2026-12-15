"""Публичное чтение аномалий для дашборда и карточки инцидента."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infra_sentinel.api.schemas import AnomalyResponse
from infra_sentinel.core.database import get_db_session
from infra_sentinel.core.models import Anomaly

router = APIRouter(prefix="/anomalies", tags=["anomalies"])


@router.get("", response_model=list[AnomalyResponse], summary="Список аномалий")
async def get_anomalies(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """Публичный список аномалий, свежие сверху."""
    stmt = select(Anomaly).order_by(Anomaly.timestamp.desc()).limit(limit).offset(offset)
    result = await session.execute(stmt)
    return result.scalars().all()
