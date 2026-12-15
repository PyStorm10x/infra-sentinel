from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from infra_sentinel.api.schemas import (
    SecurityEventResponse,
)
from infra_sentinel.core.database import get_db_session
from infra_sentinel.core.models import SecurityEvent

router = APIRouter(
    prefix="/security/events",
    tags=["security"],
)


@router.get("", response_model=list[SecurityEventResponse], summary="Список событий безопасности")
async def get_security_events(
    event_type: str | None = Query(None, description="Отбор по типу события"),
    source_ip: str | None = Query(None, description="Отбор по исходному IP-адресу"),
    severity: str | None = Query(None, description="Отбор по уровню критичности"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """Получить события безопасности с необязательными фильтрами.

    Доступно без административного ключа.

    Параметры limit и offset вместе образуют постраничный вывод: offset=200
    с limit=100 вернёт третью страницу.
    """
    query = (
        select(SecurityEvent).order_by(SecurityEvent.timestamp.desc()).limit(limit).offset(offset)
    )

    if event_type:
        query = query.where(SecurityEvent.event_type == event_type)
    if source_ip:
        query = query.where(SecurityEvent.source_ip == source_ip)
    if severity:
        query = query.where(SecurityEvent.severity == severity)

    result = await session.execute(query)
    return result.scalars().all()


@router.get("/stats/summary", summary="Сводка событий безопасности")
async def get_event_summary(
    session: AsyncSession = Depends(get_db_session),
):
    """Сводка по событиям безопасности в разрезе типа и уровня критичности.

    Здесь единственный агрегатный запрос во всём API: GROUP BY с группой
    событий по паре (тип, критичность) и подсчётом quantity. Порядок — от
    самых частых сочетаний к редким.
    """
    query = (
        select(
            SecurityEvent.event_type,
            SecurityEvent.severity,
            func.count(SecurityEvent.id).label("count"),
        )
        .group_by(SecurityEvent.event_type, SecurityEvent.severity)
        .order_by(func.count(SecurityEvent.id).desc())
    )

    result = await session.execute(query)
    rows = result.all()
    return [
        {
            "event_type": row.event_type,
            "severity": row.severity,
            "count": row.count,
        }
        for row in rows
    ]
