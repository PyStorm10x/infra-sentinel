"""Абстракция над провайдерами эмбеддингов.

Позволяет переключаться между GigaChat и локальной моделью без изменения
кода, который вызывает эмбеддинги. FallbackEmbedder пробует основной
провайдер и при ошибке переходит на резервный — это ключевой механизм
устойчивости: если GigaChat вернёт 402 (квота исчерпана) или 503,
система продолжит работать на локальной модели.

Размерность векторов: 1024 — совпадает с GigaChat, поэтому коллекции
ChromaDB не нужно пересоздавать при переключении провайдера.
"""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod

from infra_sentinel.core.config import Settings

logger = logging.getLogger("infra-sentinel.embedder")

# Размерность эмбеддингов. Совпадает с GigaChat (1024) и multilingual-e5-large (1024).
# Если когда-нибудь потребуется сменить модель на другую размерность,
# достаточно поменять константу здесь и в _embed_sync (routers/incidents.py).
EMBEDDING_DIM = 1024


class BaseEmbedder(ABC):
    """Базовый интерфейс провайдера эмбеддингов."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Размерность возвращаемых векторов."""

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Получить эмбеддинги списка текстов.

        Возвращает список векторов той же длины, что и входной список.
        При ошибке реализации должны возвращать нулевые векторы, а не
        бросать исключения — это упрощает fallback-цепочки.
        """


class GigaChatEmbedder(BaseEmbedder):
    """Эмбеддинги через GigaChat API.

    Повторяет логику из старого _get_gigachat_embeddings, но вынесена
    в отдельный класс для единообразия с LocalEmbedder.
    """

    def __init__(self, settings: Settings):
        self._settings = settings

    @property
    def dimension(self) -> int:
        return EMBEDDING_DIM

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not self._settings.gigachat.auth_key:
            logger.warning("GigaChat auth key is empty, returning zero vectors")
            return [[0.0] * EMBEDDING_DIM for _ in texts]

        try:
            from gigachat import GigaChat

            chat = GigaChat(
                credentials=self._settings.gigachat.auth_key,
                scope=self._settings.gigachat.scope,
                verify_ssl_certs=self._settings.gigachat.verify_ssl,
            )
            embeddings: list[list[float]] = []
            for single_text in texts:
                # Блокирующий вызов уходит в отдельный поток, чтобы не
                # останавливать event loop на время сетевого запроса.
                result = await asyncio.to_thread(chat.embeddings, texts=[single_text])
                if hasattr(result, "data") and result.data:
                    embeddings.append(result.data[0].embedding)
                elif isinstance(result, dict) and "data" in result:
                    embeddings.append(result["data"][0]["embedding"])
                else:
                    embeddings.append([0.0] * EMBEDDING_DIM)
            return embeddings
        except Exception:
            logger.exception("GigaChat embeddings failed")
            raise


class LocalEmbedder(BaseEmbedder):
    """Эмбеддинги через локальную модель sentence-transformers.

    Модель загружается лениво при первом вызове embed(), а не при старте
    приложения — иначе контейнер тратил бы 1.5 ГБ RAM даже без запросов.
    Загрузка происходит в отдельном потоке через asyncio.to_thread,
    потому что SentenceTransformer.__init__ блокирует поток на 5-20 секунд
    (скачивание/кэширование весов).
    """

    def __init__(self, model_name: str):
        self._model_name = model_name
        self._model = None
        self._dimension = EMBEDDING_DIM

    @property
    def dimension(self) -> int:
        return self._dimension

    async def _load_model(self) -> None:
        """Загрузить модель лениво, в отдельном потоке."""
        if self._model is None:
            logger.info("Loading local embedding model: %s", self._model_name)
            from sentence_transformers import SentenceTransformer

            self._model = await asyncio.to_thread(SentenceTransformer, self._model_name)
            logger.info("Local embedding model loaded (dim=%d)", self._dimension)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        await self._load_model()
        # encode() — блокирующий вызов, уходит в поток.
        # normalize_embeddings=True: косинусное сходство работает корректно
        # только на нормализованных векторах.
        embeddings = await asyncio.to_thread(
            self._model.encode,
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return embeddings.tolist()


class FallbackEmbedder(BaseEmbedder):
    """Пробует основной провайдер, при ошибке — резервный.

    Используется по умолчанию: GigaChat primary, LocalEmbedder fallback.
    Это даёт лучшую из двух миров: качество GigaChat при доступности
    и стабильность локальной модели при сбое API.
    """

    def __init__(self, primary: BaseEmbedder, fallback: BaseEmbedder):
        self._primary = primary
        self._fallback = fallback

    @property
    def dimension(self) -> int:
        return self._primary.dimension

    async def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            return await self._primary.embed(texts)
        except Exception:
            logger.warning(
                "Primary embedder (%s) failed, using fallback (%s)",
                type(self._primary).__name__,
                type(self._fallback).__name__,
            )
            return await self._fallback.embed(texts)


def create_embedder(settings: Settings) -> BaseEmbedder:
    """Фабрика: создать embedder по настройкам.

    Режимы:
    - embedding_provider="local" → только LocalEmbedder (без GigaChat)
    - embedding_provider="gigachat" (по умолчанию) → FallbackEmbedder
      с GigaChat primary и LocalEmbedder fallback

    Fallback-режим выбран по умолчанию, потому что он даёт устойчивость
    к сбоям GigaChat без потери качества при его доступности.
    """
    local = LocalEmbedder(settings.local_embedding_model)

    if settings.embedding_provider == "local":
        logger.info("Embedder mode: local only (%s)", settings.local_embedding_model)
        return local

    logger.info(
        "Embedder mode: GigaChat primary with local fallback (%s)",
        settings.local_embedding_model,
    )
    return FallbackEmbedder(
        primary=GigaChatEmbedder(settings),
        fallback=local,
    )
