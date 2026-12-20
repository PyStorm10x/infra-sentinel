"""LLM-чат по документации проекта: «Спросить ИИ о проекте».

RAG-пайплайн: эмбеддинг вопроса (embedder из app.state) → поиск top_k чанков
в ChromaDB project_docs → GigaChat с контекстом. Публичный эндпоинт: витрина
для интервьюеров. Расход ограничен: top_k=4, max_tokens=400.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field

from infra_sentinel.api.docs_index import (
    collection_embedder_id,
    embedder_identity,
    index_docs,
)

logger = logging.getLogger("infra-sentinel.docs-chat")

router = APIRouter(prefix="/docs", tags=["docs"])

ASK_SYSTEM_PROMPT = """Ты — ассистент по проекту Infra-Sentinel (SOC-мониторинг инфраструктуры с AI-анализом инцидентов).
Отвечай на русском, кратко (до 150 слов), опираясь ТОЛЬКО на предоставленные фрагменты документации.
Если ответа в контексте нет — честно скажи: «В документации этого нет».
Не выдумывай. Форматируй перечисления маркерами."""


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class AskResponse(BaseModel):
    answer: str
    sources: list[str]


@router.post(
    "/ask",
    response_model=AskResponse,
    summary="Задать вопрос о проекте (RAG по документации)",
)
async def ask_about_project(
    data: AskRequest,
    request: Request,
    background_tasks: BackgroundTasks,
) -> AskResponse:
    settings = request.app.state.settings
    embedder = request.app.state.embedder

    # 1. Эмбеддинг вопроса
    try:
        query_embedding = (await embedder.embed([data.question]))[0]
    except Exception:
        logger.exception("Docs ask embedding failed")
        raise HTTPException(status_code=503, detail="Эмбеддинги недоступны") from None

    # 2. Поиск по документации (блокирующий вызов — в поток)
    def _search() -> tuple[list[dict], str | None]:
        import chromadb

        client = chromadb.HttpClient(host=settings.chroma.host, port=settings.chroma.port)
        try:
            collection = client.get_collection("project_docs")
        except Exception:
            return [], None
        stored_id = collection_embedder_id(collection)
        res = collection.query(query_embeddings=[query_embedding], n_results=4)
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        return [
            {"text": d, "source": m.get("source", "?")} for d, m in zip(docs, metas, strict=False)
        ], stored_id

    hits, stored_id = await asyncio.to_thread(_search)
    logger.info("Docs ask: %d chunks found for question %r", len(hits), data.question[:80])
    if not hits:
        return AskResponse(
            answer="База документации ещё не проиндексирована. Повторите попытку через минуту.",
            sources=[],
        )

    # Коллекция могла быть построена другим фактическим провайдером (например,
    # локальным fallback, пока GigaChat был недоступен, а затем восстановился).
    # Векторы разных пространств смешивать нельзя — переиндексируем в фоне.
    actual_id = embedder_identity(embedder)
    if stored_id != actual_id:
        logger.info(
            "Docs collection embedder mismatch: stored=%s actual=%s, scheduling reindex",
            stored_id,
            actual_id,
        )
        background_tasks.add_task(
            index_docs,
            embedder,
            settings.chroma.host,
            settings.chroma.port,
            True,
        )

    # 3. Контекст → GigaChat
    context = "\n\n---\n".join(f"[{h['source']}]\n{h['text'][:800]}" for h in hits)
    messages = [
        {"role": "system", "content": ASK_SYSTEM_PROMPT},
        {"role": "user", "content": f"Документация:\n{context}\n\nВопрос: {data.question}"},
    ]

    def _chat() -> str:
        from gigachat import GigaChat

        chat = GigaChat(
            credentials=settings.gigachat.auth_key,
            scope=settings.gigachat.scope,
            verify_ssl_certs=settings.gigachat.verify_ssl,
            model="GigaChat-2",
        )
        resp = chat.chat({"messages": messages, "max_tokens": 400})
        if hasattr(resp, "choices") and resp.choices:
            return resp.choices[0].message.content or ""
        if isinstance(resp, dict) and resp.get("choices"):
            return resp["choices"][0]["message"]["content"] or ""
        return ""

    try:
        answer = await asyncio.to_thread(_chat)
    except Exception:
        logger.exception("Docs chat LLM failed")
        raise HTTPException(status_code=503, detail="LLM недоступен, попробуйте позже") from None

    if not answer.strip():
        raise HTTPException(status_code=503, detail="Пустой ответ модели")

    return AskResponse(answer=answer.strip(), sources=sorted({h["source"] for h in hits}))
