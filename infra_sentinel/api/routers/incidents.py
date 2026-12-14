from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infra_sentinel.api.deps import verify_admin_key
from infra_sentinel.api.schemas import (
    IncidentAcknowledge,
    IncidentResponse,
)
from infra_sentinel.core.database import get_db_session
from infra_sentinel.core.models import Incident

router = APIRouter(
    prefix="/incidents",
    tags=["incidents"],
)

@router.get("", response_model=list[IncidentResponse])
async def get_incidents(
    severity: str | None = Query(None, description="Отбор по уровню критичности"),
    status: str | None = Query(None, description="Отбор по статусу (OPEN, ACKNOWLEDGED)"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """Список инцидентов с необязательными фильтрами.

    Доступно без административного ключа.
    """
    stmt = select(Incident).order_by(Incident.timestamp.desc()).limit(limit).offset(offset)

    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if status:
        stmt = stmt.where(Incident.status == status)

    result = await session.execute(stmt)
    return result.scalars().all()


@router.get(
    "/{incident_id}",
    response_model=IncidentResponse,
)
async def get_incident(
    incident_id: int,
    session: AsyncSession = Depends(get_db_session),
):
    """Получить один инцидент по его номеру.

    Доступно без административного ключа.
    """
    result = await session.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Инцидент не найден")
    return incident


@router.post(
    "/{incident_id}/acknowledge",
    dependencies=[Depends(verify_admin_key)],
)
async def acknowledge_incident(
    incident_id: int,
    data: IncidentAcknowledge,
    session: AsyncSession = Depends(get_db_session),
):
    """Принять инцидент к сведению, переведя его из OPEN в ACKNOWLEDGED.

    Требуется административный API-ключ. Отметка времени ставится сервером,
    а не клиентом, чтобы время принятия нельзя было подделать.
    """
    result = await session.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Инцидент не найден")

    incident.status = "ACKNOWLEDGED"
    incident.acknowledged_at = datetime.now(UTC)
    incident.acknowledged_by = data.acknowledged_by

    await session.flush()
    await session.refresh(incident)
    return incident
