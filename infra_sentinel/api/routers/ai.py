"""AI-сводка ситуации по данным мониторинга — только по запросу пользователя.

Эндпоинт ``POST /api/v1/ai/situation`` собирает компактную статистику из БД
(инциденты, события безопасности, аномалии, ключевые метрики), добавляет два
релевантных фрагмента документации из ChromaDB (RAG) и просит GigaChat-2 дать
краткую сводку и рекомендации для SOC-аналитика.

Расход токенов ограничен:
- LLM вызывается только при явном нажатии кнопки в интерфейсе;
- ответ кэшируется в памяти на CACHE_TTL_SECONDS (повторные нажатия бесплатны);
- объём ответа ограничен max_tokens=500, в промпт идут только агрегаты.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from infra_sentinel.core.database import get_db_session
from infra_sentinel.core.models import Anomaly, Incident, Metric, SecurityEvent

logger = logging.getLogger("infra-sentinel.ai-situation")

router = APIRouter(prefix="/ai", tags=["ai"])

SituationScope = Literal["overview", "metrics", "events"]

# Метрики, которые попадают в сводку для AI-анализа.
KEY_METRICS = (
    "cpu.percent",
    "memory.percent",
    "disk.usage_percent",
    "network.bytes_sent",
    "network.bytes_recv",
)

CACHE_TTL_SECONDS = 120

SYSTEM_PROMPTS: dict[str, str] = {
    "overview": (
        "Ты — SOC-аналитик Infra-Sentinel. По предоставленной сводке за период дай общую "
        "картину ситуации: главные риски, подозрительная активность и 2-4 конкретных "
        "рекомендации. Опирайся только на цифры из сводки и фрагменты базы знаний. "
        "Отвечай на русском, кратко (до 180 слов), маркированным списком, без выдумок."
    ),
    "metrics": (
        "Ты — SOC-аналитик Infra-Sentinel. Проанализируй метрики инфраструктуры и найденные "
        "аномалии за период: выдели отклонения и риски, объясни возможные причины и дай 2-4 "
        "конкретные рекомендации. Опирайся только на цифры из сводки и фрагменты базы знаний. "
        "Отвечай на русском, кратко (до 180 слов), маркированным списком, без выдумок."
    ),
    "events": (
        "Ты — SOC-аналитик Infra-Sentinel. Разбери события безопасности за период: типы "
        "событий, активные Source IP, связанные инциденты и техники MITRE. Оцени угрозу и дай "
        "2-4 конкретных действия. Опирайся только на цифры из сводки и фрагменты базы знаний. "
        "Отвечай на русском, кратко (до 180 слов), маркированным списком, без выдумок."
    ),
}

RAG_QUERIES: dict[str, str] = {
    "overview": "реагирование на инциденты SOC мониторинг безопасности рекомендации",
    "metrics": "детекция аномалий метрик CPU память диск рекомендации",
    "events": "SSH атаки brute force реагирование на инциденты безопасность",
}


class SituationRequest(BaseModel):
    """Запрос AI-сводки: глубина периода и фокус анализа."""

    hours: int = Field(default=24, ge=1, le=168)
    scope: SituationScope = "overview"


class SituationResponse(BaseModel):
    """Ответ AI-сводки: текст модели, источники и агрегированная статистика."""

    answer: str
    scope: SituationScope
    hours: int
    model: str = "GigaChat-2"
    generated_at: datetime
    sources: list[str] = Field(default_factory=list)
    stats: dict[str, Any] = Field(default_factory=dict)


async def _collect_stats(session: AsyncSession, cutoff: datetime, scope: str) -> dict[str, Any]:
    """Собирает компактные агрегаты из БД за период (без выгрузки сырых строк)."""
    stats: dict[str, Any] = {}

    # ─── События безопасности ───
    stats["events_total"] = int(
        await session.scalar(
            select(func.count(SecurityEvent.id)).where(SecurityEvent.timestamp >= cutoff)
        )
        or 0
    )
    rows = (
        await session.execute(
            select(SecurityEvent.event_type, func.count(SecurityEvent.id))
            .where(SecurityEvent.timestamp >= cutoff)
            .group_by(SecurityEvent.event_type)
            .order_by(func.count(SecurityEvent.id).desc())
            .limit(8)
        )
    ).all()
    stats["events_by_type"] = [[str(r[0]), int(r[1])] for r in rows]

    rows = (
        await session.execute(
            select(SecurityEvent.severity, func.count(SecurityEvent.id))
            .where(SecurityEvent.timestamp >= cutoff)
            .group_by(SecurityEvent.severity)
            .order_by(func.count(SecurityEvent.id).desc())
        )
    ).all()
    stats["events_by_severity"] = [[str(r[0]), int(r[1])] for r in rows]

    rows = (
        await session.execute(
            select(SecurityEvent.source_ip, func.count(SecurityEvent.id))
            .where(
                SecurityEvent.timestamp >= cutoff,
                SecurityEvent.source_ip.isnot(None),
            )
            .group_by(SecurityEvent.source_ip)
            .order_by(func.count(SecurityEvent.id).desc())
            .limit(5)
        )
    ).all()
    stats["top_ips"] = [[str(r[0]), int(r[1])] for r in rows]

    # ─── Инциденты ───
    stats["incidents_total"] = int(
        await session.scalar(select(func.count(Incident.id)).where(Incident.timestamp >= cutoff))
        or 0
    )
    rows = (
        await session.execute(
            select(Incident.severity, func.count(Incident.id))
            .where(Incident.timestamp >= cutoff)
            .group_by(Incident.severity)
            .order_by(func.count(Incident.id).desc())
        )
    ).all()
    stats["incidents_by_severity"] = [[str(r[0]), int(r[1])] for r in rows]

    rows = (
        await session.execute(
            select(Incident.status, func.count(Incident.id))
            .where(Incident.timestamp >= cutoff)
            .group_by(Incident.status)
            .order_by(func.count(Incident.id).desc())
        )
    ).all()
    stats["incidents_by_status"] = [[str(r[0]), int(r[1])] for r in rows]

    rows = (
        await session.execute(
            select(
                Incident.title,
                Incident.severity,
                Incident.mitre_technique_id,
                Incident.status,
            )
            .where(Incident.timestamp >= cutoff)
            .order_by(Incident.timestamp.desc())
            .limit(8)
        )
    ).all()
    stats["recent_incidents"] = [
        {
            "title": str(r[0]),
            "severity": str(r[1]),
            "mitre": r[2],
            "status": str(r[3]),
        }
        for r in rows
    ]

    rows = (
        await session.execute(
            select(Incident.mitre_technique_id, func.count(Incident.id))
            .where(
                Incident.timestamp >= cutoff,
                Incident.mitre_technique_id.isnot(None),
            )
            .group_by(Incident.mitre_technique_id)
            .order_by(func.count(Incident.id).desc())
            .limit(5)
        )
    ).all()
    stats["top_mitre"] = [[str(r[0]), int(r[1])] for r in rows]

    # ─── Аномалии ───
    stats["anomalies_total"] = int(
        await session.scalar(select(func.count(Anomaly.id)).where(Anomaly.timestamp >= cutoff)) or 0
    )
    rows = (
        await session.execute(
            select(
                Anomaly.metric_name,
                func.count(Anomaly.id),
                func.max(Anomaly.score),
            )
            .where(Anomaly.timestamp >= cutoff)
            .group_by(Anomaly.metric_name)
            .order_by(func.count(Anomaly.id).desc())
            .limit(5)
        )
    ).all()
    stats["anomalies_by_metric"] = [
        {
            "metric": str(r[0] or "unknown"),
            "count": int(r[1]),
            "max_score": round(float(r[2] or 0), 3),
        }
        for r in rows
    ]

    # ─── Метрики (нужны для overview и metrics) ───
    if scope in ("overview", "metrics"):
        rows = (
            await session.execute(
                select(
                    Metric.metric_name,
                    func.avg(Metric.value),
                    func.max(Metric.value),
                    func.min(Metric.value),
                )
                .where(
                    Metric.timestamp >= cutoff,
                    Metric.metric_name.in_(KEY_METRICS),
                )
                .group_by(Metric.metric_name)
            )
        ).all()
        stats["metrics"] = [
            {
                "metric": str(r[0]),
                "avg": round(float(r[1] or 0), 2),
                "max": round(float(r[2] or 0), 2),
                "min": round(float(r[3] or 0), 2),
            }
            for r in rows
        ]

    return stats


def _fmt_pairs(pairs: list[list[Any]]) -> str:
    """Превращает список [имя, количество] в компактную строку для промпта."""
    return ", ".join(f"{name}: {count}" for name, count in pairs) or "нет"


def _build_digest(stats: dict[str, Any], scope: str, hours: int) -> str:
    """Текстовый дайджест статистики — единственные данные, которые видит LLM."""
    lines: list[str] = [f"Период: последние {hours} ч. Фокус: {scope}."]

    lines.append(
        f"Инциденты: всего {stats.get('incidents_total', 0)}; "
        f"по критичности: {_fmt_pairs(stats.get('incidents_by_severity', []))}; "
        f"по статусам: {_fmt_pairs(stats.get('incidents_by_status', []))}."
    )
    top_mitre = stats.get("top_mitre", [])
    if top_mitre:
        lines.append(f"Топ техник MITRE: {_fmt_pairs(top_mitre)}.")
    recent = stats.get("recent_incidents", [])
    if recent:
        lines.append("Последние инциденты:")
        for item in recent:
            mitre = f", {item['mitre']}" if item.get("mitre") else ""
            lines.append(f"- [{item['severity']}] {item['title']} ({item['status']}{mitre})")

    lines.append(
        f"События безопасности: всего {stats.get('events_total', 0)}; "
        f"по типам: {_fmt_pairs(stats.get('events_by_type', []))}; "
        f"по критичности: {_fmt_pairs(stats.get('events_by_severity', []))}."
    )
    top_ips = stats.get("top_ips", [])
    if top_ips:
        lines.append(f"Топ Source IP: {_fmt_pairs(top_ips)}.")

    anomalies_by_metric = stats.get("anomalies_by_metric", [])
    anomaly_desc = (
        ", ".join(
            f"{a['metric']}: {a['count']} (max score {a['max_score']})" for a in anomalies_by_metric
        )
        or "нет"
    )
    lines.append(f"Аномалии: всего {stats.get('anomalies_total', 0)}; по метрикам: {anomaly_desc}.")

    metrics = stats.get("metrics", [])
    if metrics:
        lines.append("Метрики (среднее / максимум / минимум):")
        for m in metrics:
            lines.append(f"- {m['metric']}: {m['avg']} / {m['max']} / {m['min']}")

    return "\n".join(lines)


async def _retrieve_docs(request: Request, query: str) -> list[dict[str, str]]:
    """RAG-контекст: 2 фрагмента документации из ChromaDB (при сбое — пусто)."""
    settings = request.app.state.settings
    embedder = getattr(request.app.state, "embedder", None)
    if embedder is None:
        return []
    try:
        query_embedding = (await embedder.embed([query]))[0]
    except Exception:
        logger.exception("AI situation embedding failed")
        return []

    def _search() -> list[dict[str, str]]:
        import chromadb

        client = chromadb.HttpClient(host=settings.chroma.host, port=settings.chroma.port)
        try:
            collection = client.get_collection("project_docs")
        except Exception:
            return []
        res = collection.query(query_embeddings=[query_embedding], n_results=2)
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        return [
            {"text": str(d)[:500], "source": str(m.get("source", "?"))}
            for d, m in zip(docs, metas, strict=False)
        ]

    try:
        return await asyncio.to_thread(_search)
    except Exception:
        logger.exception("AI situation docs search failed")
        return []


def _ask_gigachat_sync(
    settings,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 500,
) -> str:
    """Синхронный вызов GigaChat-2 (запускается через asyncio.to_thread)."""
    from gigachat import GigaChat

    chat = GigaChat(
        credentials=settings.gigachat.auth_key,
        scope=settings.gigachat.scope,
        verify_ssl_certs=settings.gigachat.verify_ssl,
        model="GigaChat-2",
    )
    response = chat.chat(
        {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": max_tokens,
        }
    )
    if hasattr(response, "choices") and response.choices:
        return response.choices[0].message.content or ""
    if isinstance(response, dict) and response.get("choices"):
        return response["choices"][0]["message"]["content"] or ""
    return ""


@router.post(
    "/situation",
    response_model=SituationResponse,
    summary="AI-сводка ситуации за период (по запросу)",
)
async def analyze_situation(
    data: SituationRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> SituationResponse:
    """RAG-анализ ситуации за период: агрегаты из БД + документация → GigaChat-2.

    Публичный эндпоинт (как /docs/ask и /incidents/search): витрина проекта.
    Токены расходуются только при вызове; повторный запрос с теми же параметрами
    в течение CACHE_TTL_SECONDS возвращает кэшированный ответ.
    """
    settings = request.app.state.settings
    if not settings.gigachat_auth_key:
        raise HTTPException(status_code=503, detail="LLM недоступен: не настроен GIGACHAT_AUTH_KEY")

    cache: dict[str, tuple[float, SituationResponse]] = getattr(
        request.app.state, "ai_situation_cache", {}
    )
    request.app.state.ai_situation_cache = cache
    cache_key = f"{data.scope}:{data.hours}"
    now = time.monotonic()
    cached = cache.get(cache_key)
    if cached and now - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]

    cutoff = datetime.now(UTC) - timedelta(hours=data.hours)
    stats = await _collect_stats(session, cutoff, data.scope)
    docs = await _retrieve_docs(request, RAG_QUERIES[data.scope])
    digest = _build_digest(stats, data.scope, data.hours)
    docs_context = "\n\n".join(f"[{d['source']}]\n{d['text']}" for d in docs)
    user_prompt = (
        f"Сводка телеметрии:\n{digest}\n\n"
        + (f"Фрагменты базы знаний:\n{docs_context}\n\n" if docs_context else "")
        + f"Дай сводку для SOC-аналитика за последние {data.hours} ч."
    )

    try:
        answer = await asyncio.to_thread(
            _ask_gigachat_sync,
            settings,
            SYSTEM_PROMPTS[data.scope],
            user_prompt,
        )
    except Exception:
        logger.exception("AI situation LLM failed")
        raise HTTPException(status_code=503, detail="LLM недоступен, попробуйте позже") from None

    if not answer.strip():
        raise HTTPException(status_code=503, detail="Пустой ответ модели")

    response = SituationResponse(
        answer=answer.strip(),
        scope=data.scope,
        hours=data.hours,
        model="GigaChat-2",
        generated_at=datetime.now(UTC),
        sources=sorted({d["source"] for d in docs}),
        stats=stats,
    )
    cache[cache_key] = (now, response)
    return response


# ─── Детальный AI-разбор одного инцидента ───

INCIDENT_CACHE_TTL_SECONDS = 300

INCIDENT_SYSTEM_PROMPT = (
    "Ты — SOC-аналитик Infra-Sentinel. По данным одного инцидента, связанным "
    "событиям и фрагментам базы знаний дай детальный разбор: суть и возможная "
    "причина, оценка угрозы, соответствие MITRE ATT&CK, что проверить в первую "
    "очередь и конкретные шаги реагирования. Опирайся только на переданные данные "
    "и фрагменты. Отвечай на русском, структурированно, до 220 слов, без выдумок."
)


class IncidentAiResponse(BaseModel):
    """Результат AI-разбора одного инцидента."""

    answer: str
    incident_id: int
    model: str = "GigaChat-2"
    generated_at: datetime
    sources: list[str] = Field(default_factory=list)


async def _collect_incident_digest(
    session: AsyncSession,
    incident: Incident,
) -> tuple[str, list[Any]]:
    """Собирает компактное описание инцидента, связанных событий и аномалии."""
    lines: list[str] = [
        f"Инцидент #{incident.id}: {incident.title}",
        f"Severity: {incident.severity}; статус: {incident.status}; "
        f"тип: {incident.incident_type or 'не указан'}; "
        f"хост: {incident.host or 'не указан'}.",
        f"Время: {incident.timestamp.isoformat()}",
    ]
    if incident.mitre_technique_id:
        lines.append(f"MITRE ATT&CK: {incident.mitre_technique_id}.")
    if incident.description:
        lines.append(f"Описание: {incident.description[:600]}")
    if incident.explanation:
        lines.append(f"Объяснение: {incident.explanation[:600]}")
    if incident.recommended_action:
        lines.append(f"Рекомендация системы: {incident.recommended_action[:400]}")
    lines.append(f"LLM fallback: {'да' if incident.llm_fallback else 'нет'}.")

    event_ids: list[int] = list(incident.raw_event_ids or [])
    if not event_ids and incident.raw_event_id is not None:
        event_ids = [incident.raw_event_id]

    events: list[SecurityEvent] = []
    if event_ids:
        rows = await session.execute(
            select(SecurityEvent)
            .where(SecurityEvent.id.in_(event_ids))
            .order_by(SecurityEvent.timestamp.asc())
            .limit(10)
        )
        events = list(rows.scalars().all())

    if events:
        lines.append(f"Связанные события ({len(events)}):")
        for ev in events:
            lines.append(
                f"- [{ev.severity}] {ev.event_type} от {ev.source_ip or '—'}, "
                f"user={ev.user or '—'}, host={ev.host}; "
                f"log: {(ev.raw_log or '')[:180]}"
            )
    else:
        lines.append("Связанные события: нет данных.")

    if incident.anomaly_id is not None:
        anomaly = await session.get(Anomaly, incident.anomaly_id)
        if anomaly is not None:
            lines.append(
                f"Аномалия: метрика {anomaly.metric_name or 'unknown'}, "
                f"значение {anomaly.value}, ожидалось {anomaly.expected_value}, "
                f"score {anomaly.score:.3f}, хост {anomaly.host}."
            )
    return "\n".join(lines), events


@router.post(
    "/incident/{incident_id}",
    response_model=IncidentAiResponse,
    summary="Детальный AI-разбор одного инцидента (по запросу)",
)
async def analyze_incident(
    incident_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> IncidentAiResponse:
    """Детальный разбор инцидента: данные БД + документация (RAG) → GigaChat-2.

    Вызывается только по нажатию кнопки «Спросить AI» в строке инцидента.
    Ответ кэшируется в памяти API на INCIDENT_CACHE_TTL_SECONDS, поэтому
    повторные нажатия по тому же инциденту не тратят токены.
    """
    settings = request.app.state.settings
    if not settings.gigachat_auth_key:
        raise HTTPException(
            status_code=503, detail="LLM недоступен: не настроен GIGACHAT_AUTH_KEY"
        )

    cache: dict[int, tuple[float, IncidentAiResponse]] = getattr(
        request.app.state, "ai_incident_cache", {}
    )
    request.app.state.ai_incident_cache = cache
    now = time.monotonic()
    cached = cache.get(incident_id)
    if cached and now - cached[0] < INCIDENT_CACHE_TTL_SECONDS:
        return cached[1]

    incident = await session.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Инцидент не найден")

    digest, _events = await _collect_incident_digest(session, incident)
    rag_query = " ".join(
        part
        for part in (
            incident.title,
            incident.incident_type or "",
            incident.mitre_technique_id or "",
            "реагирование на инциденты безопасность",
        )
        if part
    )
    docs = await _retrieve_docs(request, rag_query)
    docs_context = "\n\n".join(f"[{d['source']}]\n{d['text']}" for d in docs)
    user_prompt = (
        f"Данные инцидента:\n{digest}\n\n"
        + (f"Фрагменты базы знаний:\n{docs_context}\n\n" if docs_context else "")
        + "Дай детальный разбор инцидента и рекомендации SOC-аналитику."
    )

    try:
        answer = await asyncio.to_thread(
            _ask_gigachat_sync,
            settings,
            INCIDENT_SYSTEM_PROMPT,
            user_prompt,
            600,
        )
    except Exception:
        logger.exception("AI incident analysis LLM failed")
        raise HTTPException(status_code=503, detail="LLM недоступен, попробуйте позже") from None

    if not answer.strip():
        raise HTTPException(status_code=503, detail="Пустой ответ модели")

    response = IncidentAiResponse(
        answer=answer.strip(),
        incident_id=incident_id,
        model="GigaChat-2",
        generated_at=datetime.now(UTC),
        sources=sorted({d["source"] for d in docs}),
    )
    cache[incident_id] = (now, response)
    return response
