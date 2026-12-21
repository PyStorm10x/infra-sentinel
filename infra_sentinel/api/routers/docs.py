"""LLM-чат по документации проекта: «Спросить ИИ о проекте».

RAG-пайплайн: эмбеддинг вопроса (embedder из app.state) → поиск top_k чанков
в ChromaDB project_docs → GigaChat с контекстом. Публичный эндпоинт: витрина
для интервьюеров. Расход ограничен: top_k=6, max_tokens=1600.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field

from infra_sentinel.api.docs_index import (
    collection_embedder_id,
    embedder_identity,
    index_docs,
)
from infra_sentinel.api.local_llm import LocalLLM

logger = logging.getLogger("infra-sentinel.docs-chat")

router = APIRouter(prefix="/docs", tags=["docs"])

ASK_SYSTEM_PROMPT = """Ты — ассистент по проекту Infra-Sentinel (SOC-мониторинг инфраструктуры с AI-анализом инцидентов).
Отвечай на русском, подробно и по делу (до 500 слов), опираясь ТОЛЬКО на предоставленные фрагменты документации.
Структурируй ответ: сначала 1–2 предложения сути, затем ключевые пункты маркерами с конкретными деталями из документации (файлы, эндпоинты, параметры, названия модулей, значения по умолчанию).
Не добавляй воду, вступления вроде «Конечно» и не повторяй вопрос. Если в документации есть примеры или цифры — приводи их.
Если ответа в контексте нет — честно скажи: «В документации этого нет». Не выдумывай."""

# Для небольшой локальной модели (Qwen2.5-0.5B) инструкции максимально короткие и
# повторяются в конце пользовательского сообщения: маленькие модели лучше следуют
# правилам, которые стоят ближе к вопросу, и не перегружаются длинным system-промптом.
LOCAL_SYSTEM_PROMPT = """Ты — ассистент по проекту Infra-Sentinel. Отвечай только на русском языке.
Используй только факты из фрагментов документации, которые пришлёт пользователь.
Отвечай подробно, по делу, без воды.
Не придумывай. Если ответа во фрагментах нет — напиши: «В документации этого нет»."""

LOCAL_CHUNK_CHARS = 900
LOCAL_MAX_WORDS = 400
LOCAL_NO_ANSWER = "В документации этого нет"


def _build_local_user_prompt(question: str, hits: list[dict]) -> str:
    """Собирает промпт для локальной LLM: контекст → вопрос → напоминание правил.

    Нумерованные фрагменты с источником помогают модели отличать документацию
    от вопроса, а повтор правил в конце снижает риск ответа не по-русски или
    выдумки — особенно на модели 0.5B.
    """
    parts = [
        f"Фрагмент {i} ({h['source']}):\n{h['text'][:LOCAL_CHUNK_CHARS]}"
        for i, h in enumerate(hits, 1)
    ]
    context = "\n\n".join(parts)
    return (
        f"Фрагменты документации:\n{context}\n\n"
        f"Вопрос: {question}\n\n"
        f"Ответь на русском языке, подробно (до {LOCAL_MAX_WORDS} слов), только по этим фрагментам. "
        "Сначала 1–2 предложения сути, затем пункты списком с «- » и конкретными деталями "
        "(имена файлов, эндпоинты, параметры). Не повторяй вопрос, без вступлений. "
        f"Если ответа во фрагментах нет — напиши: «{LOCAL_NO_ANSWER}».\n"
        "Ответ:"
    )


def _clean_local_answer(answer: str) -> str:
    """Убирает типичные для маленькой модели префиксы вроде «Ответ:»."""
    text = answer.strip()
    for prefix in ("Ответ:", "Ассистент:", "Assistant:"):
        if text.startswith(prefix):
            text = text[len(prefix) :].lstrip()
            break
    return text.strip()


AskEngine = Literal["gigachat", "local"]


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    engine: AskEngine = "gigachat"


class AskResponse(BaseModel):
    answer: str
    sources: list[str]
    engine: AskEngine = "gigachat"


def _get_local_llm(request: Request) -> LocalLLM:
    """Лениво создаёт и кэширует локальную LLM в app.state."""
    llm = getattr(request.app.state, "local_llm", None)
    if llm is None:
        llm = LocalLLM(request.app.state.settings.local_llm_model)
        request.app.state.local_llm = llm
    return llm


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
        res = collection.query(query_embeddings=[query_embedding], n_results=6)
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

    # 3. Контекст → выбранная модель (GigaChat или локальная LLM)
    context = "\n\n---\n".join(f"[{h['source']}]\n{h['text'][:1200]}" for h in hits)
    user_prompt = f"Документация:\n{context}\n\nВопрос: {data.question}"

    if data.engine == "local":
        local_llm = _get_local_llm(request)
        local_messages = [
            {"role": "system", "content": LOCAL_SYSTEM_PROMPT},
            {"role": "user", "content": _build_local_user_prompt(data.question, hits)},
        ]
        try:
            answer = _clean_local_answer(await local_llm.generate(local_messages))
        except Exception:
            logger.exception("Docs chat local LLM failed")
            raise HTTPException(
                status_code=503, detail="Локальная модель недоступна, попробуйте позже"
            ) from None
    else:
        messages = [
            {"role": "system", "content": ASK_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        def _chat() -> str:
            from gigachat import GigaChat

            chat = GigaChat(
                credentials=settings.gigachat.auth_key,
                scope=settings.gigachat.scope,
                verify_ssl_certs=settings.gigachat.verify_ssl,
                model="GigaChat-2",
            )
            resp = chat.chat({"messages": messages, "max_tokens": 1600})
            if hasattr(resp, "choices") and resp.choices:
                return resp.choices[0].message.content or ""
            if isinstance(resp, dict) and resp.get("choices"):
                return resp["choices"][0]["message"]["content"] or ""
            return ""

        try:
            answer = await asyncio.to_thread(_chat)
        except Exception:
            logger.exception("Docs chat LLM failed")
            raise HTTPException(
                status_code=503, detail="LLM недоступен, попробуйте позже"
            ) from None

    if not answer.strip():
        raise HTTPException(status_code=503, detail="Пустой ответ модели")

    return AskResponse(
        answer=answer.strip(),
        sources=sorted({h["source"] for h in hits}),
        engine=data.engine,
    )
