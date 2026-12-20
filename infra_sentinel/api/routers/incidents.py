"""Эндпоинты инцидентов, включая 8 killer-фич Phase 4."""

from __future__ import annotations

import asyncio
import contextlib
import csv
import io
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from infra_sentinel.api.deps import verify_admin_key
from infra_sentinel.api.schemas import (
    BulkAcknowledge,
    IncidentAcknowledge,
    IncidentCommentCreate,
    IncidentCommentResponse,
    IncidentDetailResponse,
    IncidentResponse,
    SecurityEventResponse,
    SemanticSearchRequest,
    SemanticSearchResponse,
)
from infra_sentinel.common.redis_bus import EVENTS_CHANNEL, INCIDENTS_CHANNEL, publish_json
from infra_sentinel.core.database import get_db_session
from infra_sentinel.core.models import Incident, IncidentComment, Metric, SecurityEvent

logger = logging.getLogger("infra-sentinel.api.incidents")

router = APIRouter(
    prefix="/incidents",
    tags=["incidents"],
)


async def _fetch_incidents(
    session: AsyncSession,
    severity: list[str] | None,
    status: list[str] | None,
    host: str | None,
    llm_fallback: bool | None,
    q: str | None,
    limit: int | None = None,
    offset: int = 0,
) -> list[Incident]:
    """Выборка инцидентов с общими фильтрами для списка и CSV-экспорта."""
    stmt = select(Incident).order_by(Incident.timestamp.desc())
    if severity:
        stmt = stmt.where(Incident.severity.in_(severity))
    if status:
        stmt = stmt.where(Incident.status.in_(status))
    if llm_fallback is not None:
        stmt = stmt.where(Incident.llm_fallback.is_(llm_fallback))
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(or_(Incident.title.ilike(pattern), Incident.description.ilike(pattern)))
    result = await session.execute(stmt)
    rows = list(result.scalars().all())
    if host:
        needle = host.lower()
        rows = [r for r in rows if needle in (r.host or "").lower()]
    if offset:
        rows = rows[offset:]
    if limit is not None:
        rows = rows[:limit]
    return rows


@router.get("", response_model=list[IncidentResponse], summary="Список инцидентов")
async def get_incidents(
    severity: list[str] | None = Query(None, description="Отбор по уровню критичности"),
    status: list[str] | None = Query(None, description="Отбор по статусу"),
    host: str | None = Query(None, description="Отбор по хосту"),
    llm_fallback: bool | None = Query(None, description="Только fallback-разбор"),
    q: str | None = Query(None, description="Поиск по title/description"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """Список инцидентов с необязательными фильтрами. Доступно без ключа."""
    return await _fetch_incidents(session, severity, status, host, llm_fallback, q, limit, offset)


@router.get("/stream", summary="SSE-поток новых инцидентов")
async def stream_incidents(request: Request):
    """Поток server-sent events: event: incident + JSON IncidentResponse."""
    settings = request.app.state.settings

    async def event_generator():
        import redis.asyncio as aioredis

        client = None
        pubsub = None
        try:
            client = aioredis.from_url(settings.redis.url, decode_responses=True)
            pubsub = client.pubsub()
            await pubsub.subscribe(INCIDENTS_CHANNEL)
            while True:
                if await request.is_disconnected():
                    break
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=15.0)
                if message and message.get("type") == "message":
                    data = message.get("data")
                    if isinstance(data, bytes):
                        data = data.decode()
                    yield f"event: incident\ndata: {data}\n\n"
                else:
                    yield ": keep-alive\n\n"
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("SSE stream failed")
            yield ": stream-error\n\n"
        finally:
            if pubsub is not None:
                with contextlib.suppress(Exception):
                    await pubsub.unsubscribe(INCIDENTS_CHANNEL)
                with contextlib.suppress(Exception):
                    await pubsub.close()
            if client is not None:
                with contextlib.suppress(Exception):
                    await client.aclose()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def _csv_line(values: list[object]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer).writerow(values)
    return buffer.getvalue()


@router.get("/export.csv", summary="Экспорт инцидентов в CSV")
async def export_incidents(
    severity: list[str] | None = Query(None),
    status: list[str] | None = Query(None),
    host: str | None = Query(None),
    llm_fallback: bool | None = Query(None),
    q: str | None = Query(None),
    session: AsyncSession = Depends(get_db_session),
):
    """Стриминговый CSV с теми же фильтрами, что у списка инцидентов."""
    rows = await _fetch_incidents(session, severity, status, host, llm_fallback, q)
    header = [
        "id",
        "timestamp",
        "title",
        "severity",
        "status",
        "mitre_technique_id",
        "host",
        "llm_fallback",
        "acknowledged_by",
        "acknowledged_at",
        "description",
        "explanation",
        "recommended_action",
    ]

    def generator():
        yield _csv_line(header)
        for inc in rows:
            yield _csv_line(
                [
                    inc.id,
                    inc.timestamp.isoformat() if inc.timestamp else "",
                    inc.title,
                    inc.severity,
                    inc.status,
                    inc.mitre_technique_id or "",
                    inc.host or "",
                    inc.llm_fallback,
                    inc.acknowledged_by or "",
                    inc.acknowledged_at.isoformat() if inc.acknowledged_at else "",
                    inc.description or "",
                    inc.explanation or "",
                    inc.recommended_action or "",
                ]
            )

    return StreamingResponse(
        generator(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=incidents.csv"},
    )


@router.post(
    "/bulk-acknowledge",
    response_model=list[IncidentResponse],
    dependencies=[Depends(verify_admin_key)],
    summary="Массово подтвердить инциденты",
)
async def bulk_acknowledge(
    data: BulkAcknowledge,
    session: AsyncSession = Depends(get_db_session),
):
    """Перевести выбранные инциденты в ACKNOWLEDGED (admin)."""
    if not data.ids:
        return []
    result = await session.execute(select(Incident).where(Incident.id.in_(data.ids)))
    incidents = list(result.scalars().all())
    now = datetime.now(UTC)
    for incident in incidents:
        incident.status = "ACKNOWLEDGED"
        incident.acknowledged_at = now
        incident.acknowledged_by = data.acknowledged_by
    await session.flush()
    for incident in incidents:
        await session.refresh(incident)
    return incidents


def _embed_sync(embedder, text: str) -> list[float]:
    """Получить эмбеддинг через настроенный провайдер (GigaChat или локальный)."""
    try:
        # embedder.embed() — async, но мы в синхронном контексте.
        # Используем новый event loop — это безопасно, потому что мы не
        # внутри running event loop (FastAPI вызывает эту функцию из
        # asyncio.to_thread в search_incidents).
        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(embedder.embed([text]))
            return result[0] if result else [0.0] * 1024
        finally:
            loop.close()
    except Exception:
        logger.exception("Search embedding failed, using zero vector")
        return [0.0] * 1024


def _ask_llm_sync(settings, query: str, incidents: list[Incident]) -> str | None:
    """Краткий ответ GigaChat по найденным инцидентам."""
    try:
        from gigachat import GigaChat

        context = "\n".join(
            f"#{i.id} [{i.severity}] {i.title}: {(i.explanation or i.description or '')[:300]}"
            for i in incidents
        )
        prompt = (
            "Ты аналитик SOC. Ответь кратко (2-4 предложения) на вопрос по инцидентам.\n"
            f"Вопрос: {query}\n\nНайденные инциденты:\n{context or 'нет'}"
        )
        chat = GigaChat(
            credentials=settings.gigachat.auth_key,
            scope=settings.gigachat.scope,
            verify_ssl_certs=settings.gigachat.verify_ssl,
        )
        response = chat.chat({"messages": [{"role": "user", "content": prompt}]})
        content = ""
        if hasattr(response, "choices") and response.choices:
            content = response.choices[0].message.content or ""
        elif isinstance(response, dict) and response.get("choices"):
            content = response["choices"][0]["message"]["content"] or ""
        return content.strip() or None
    except Exception:
        logger.exception("Semantic search LLM answer failed")
        return None


@router.post(
    "/search",
    response_model=SemanticSearchResponse,
    summary="Семантический поиск по инцидентам",
)
async def search_incidents(
    data: SemanticSearchRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
):
    """RAG-поиск: ChromaDB top-5 + ответ GigaChat (или только список при сбое LLM)."""
    settings = request.app.state.settings
    query = data.q.strip()
    if not query:
        return SemanticSearchResponse(query=query, answer=None, results=[])

    found: list[Incident] = []
    try:
        import chromadb

        client = chromadb.HttpClient(host=settings.chroma.host, port=settings.chroma.port)
        collection = client.get_or_create_collection("incidents")
        count = collection.count()
        if count > 0:
            embedder = request.app.state.embedder
            embedding = await asyncio.to_thread(_embed_sync, embedder, query)
            result = collection.query(
                query_embeddings=[embedding],
                n_results=min(5, count),
            )
            raw_ids = result.get("ids", [[]])[0]
            numeric_ids: list[int] = []
            for raw_id in raw_ids:
                try:
                    numeric_ids.append(int(raw_id))
                except (TypeError, ValueError):
                    continue
            if numeric_ids:
                rows = (
                    (await session.execute(select(Incident).where(Incident.id.in_(numeric_ids))))
                    .scalars()
                    .all()
                )
                by_id = {row.id: row for row in rows}
                found = [by_id[i] for i in numeric_ids if i in by_id]
    except Exception:
        logger.exception("Semantic search failed")

    answer = None
    if settings.gigachat_auth_key:
        answer = await asyncio.to_thread(_ask_llm_sync, settings, query, found)

    return SemanticSearchResponse(
        query=query,
        answer=answer,
        results=[IncidentResponse.model_validate(item) for item in found],
    )


@router.post(
    "/simulate",
    dependencies=[Depends(verify_admin_key)],
    summary="Симулировать инцидент",
)
async def simulate_incident(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
):
    """Создать синтетическое событие + всплеск CPU и разбудить analyzer через Redis."""
    now = datetime.now(UTC)
    event = SecurityEvent(
        timestamp=now,
        source_ip="203.0.113.99",
        event_type="ssh_failed_login",
        user="admin",
        raw_log=f"Simulated failed password for admin from 203.0.113.99 at {now.isoformat()}",
        severity="HIGH",
        host="simulated",
    )
    session.add(event)
    await session.flush()
    metric = Metric(
        timestamp=now,
        metric_name="cpu.percent",
        value=98.0,
        host="simulated",
        labels={"simulated": True},
    )
    session.add(metric)
    await session.flush()
    await session.commit()

    payload = {
        "event_id": event.id,
        "metric_id": metric.id,
        "timestamp": now.isoformat(),
    }
    await publish_json(request.app.state.settings, EVENTS_CHANNEL, payload)
    return {"status": "ok", **payload}


@router.get(
    "/{incident_id}",
    response_model=IncidentDetailResponse,
    summary="Получить инцидент",
)
async def get_incident(
    incident_id: int,
    session: AsyncSession = Depends(get_db_session),
):
    """Получить один инцидент по его номеру вместе со связанными событиями.

    Доступно без ключа. Старые инциденты без raw_event_ids читаются через
    deprecated-поле raw_event_id.
    """
    result = await session.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Инцидент не найден")

    event_ids = list(incident.raw_event_ids or [])
    if not event_ids and incident.raw_event_id is not None:
        event_ids = [incident.raw_event_id]

    related_events: list[SecurityEvent] = []
    if event_ids:
        events_result = await session.execute(
            select(SecurityEvent)
            .where(SecurityEvent.id.in_(event_ids))
            .order_by(SecurityEvent.timestamp)
        )
        related_events = list(events_result.scalars().all())

    base = IncidentResponse.model_validate(incident)
    return IncidentDetailResponse(
        **base.model_dump(),
        related_events=[SecurityEventResponse.model_validate(e) for e in related_events],
    )


@router.post(
    "/{incident_id}/acknowledge",
    response_model=IncidentResponse,
    dependencies=[Depends(verify_admin_key)],
    summary="Подтвердить инцидент",
)
async def acknowledge_incident(
    incident_id: int,
    data: IncidentAcknowledge,
    session: AsyncSession = Depends(get_db_session),
):
    """Принять инцидент к сведению, переведя его из OPEN в ACKNOWLEDGED (admin)."""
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


@router.post(
    "/{incident_id}/false-positive",
    response_model=IncidentResponse,
    dependencies=[Depends(verify_admin_key)],
    summary="Пометить инцидент как ложное срабатывание",
)
async def false_positive_incident(
    incident_id: int,
    data: IncidentAcknowledge | None = None,
    session: AsyncSession = Depends(get_db_session),
):
    """Перевести инцидент в FALSE_POSITIVE с отметкой acknowledged_by/at (admin)."""
    result = await session.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(status_code=404, detail="Инцидент не найден")

    incident.status = "FALSE_POSITIVE"
    incident.acknowledged_at = datetime.now(UTC)
    incident.acknowledged_by = data.acknowledged_by if data else "web-ui"

    await session.flush()
    await session.refresh(incident)
    return incident


@router.get(
    "/{incident_id}/comments",
    response_model=list[IncidentCommentResponse],
    summary="Комментарии инцидента",
)
async def get_incident_comments(
    incident_id: int,
    session: AsyncSession = Depends(get_db_session),
):
    """Публичный список комментариев инцидента."""
    exists = (
        await session.execute(select(Incident.id).where(Incident.id == incident_id))
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=404, detail="Инцидент не найден")
    result = await session.execute(
        select(IncidentComment)
        .where(IncidentComment.incident_id == incident_id)
        .order_by(IncidentComment.created_at.asc())
    )
    return result.scalars().all()


@router.post(
    "/{incident_id}/comments",
    response_model=IncidentCommentResponse,
    status_code=201,
    dependencies=[Depends(verify_admin_key)],
    summary="Добавить комментарий к инциденту",
)
async def add_incident_comment(
    incident_id: int,
    data: IncidentCommentCreate,
    x_user: str | None = Header(default=None, alias="X-User"),
    session: AsyncSession = Depends(get_db_session),
):
    """Добавить комментарий (admin); author из тела или X-User."""
    exists = (
        await session.execute(select(Incident.id).where(Incident.id == incident_id))
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=404, detail="Инцидент не найден")

    comment = IncidentComment(
        incident_id=incident_id,
        author=data.author or x_user or "web-ui",
        text=data.text,
    )
    session.add(comment)
    await session.flush()
    await session.refresh(comment)
    return comment
