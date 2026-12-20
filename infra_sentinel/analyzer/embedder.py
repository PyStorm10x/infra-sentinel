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
import inspect
import logging
from abc import ABC, abstractmethod

from infra_sentinel.core.config import Settings

logger = logging.getLogger("infra-sentinel.embedder")

# Размерность эмбеддингов. Совпадает с GigaChat (1024) и multilingual-e5-large (1024).
# Если когда-нибудь потребуется сменить модель на другую размерность,
# достаточно поменять константу здесь и в _embed_sync (routers/incidents.py).
EMBEDDING_DIM = 1024

# Ключ метаданных коллекций ChromaDB, в котором хранится идентификатор
# провайдера/модели, фактически построившего векторы коллекции.
EMBEDDER_META_KEY = "embedder"

# Размер пачки для GigaChat embeddings API: один запрос на несколько текстов
# вместо N запросов — иначе индексация тысяч документов идёт часами.
GIGACHAT_EMBED_BATCH_SIZE = 32


def _parse_gigachat_embeddings(result, batch_size: int) -> list[list[float]]:
    """Разобрать ответ GigaChat /embeddings, упорядочив векторы по index."""
    data = getattr(result, "data", None)
    if data is None and isinstance(result, dict):
        data = result.get("data")
    if not data:
        return [[0.0] * EMBEDDING_DIM for _ in range(batch_size)]

    vectors: list[list[float] | None] = [None] * batch_size
    for item in data:
        if isinstance(item, dict):
            idx = item.get("index")
            emb = item.get("embedding")
        else:
            idx = getattr(item, "index", None)
            emb = getattr(item, "embedding", None)
        if isinstance(idx, int) and 0 <= idx < batch_size and isinstance(emb, list):
            vectors[idx] = emb
    return [v if v is not None else [0.0] * EMBEDDING_DIM for v in vectors]


def embedder_identity(embedder) -> str:
    """Идентификатор провайдера, реально отдавшего последние эмбеддинги.

    До первого вызова embed() совпадает с настроенным identity embedder'а.
    Используется в метаданных коллекций ChromaDB: при смене фактического
    провайдера (например, GigaChat снова заработал после fallback) коллекция
    переиндексируется, чтобы векторы не смешивались из разных пространств.
    """
    last = getattr(embedder, "last_identity", None)
    if isinstance(last, str) and last:
        return last
    identity = getattr(embedder, "identity", None)
    if isinstance(identity, str) and identity:
        return identity
    return type(embedder).__name__


def embedder_identities(embedder) -> set[str]:
    """Все идентификаторы, которыми может ответить embedder (fallback-цепочка)."""
    getter = getattr(embedder, "possible_identities", None)
    if callable(getter):
        try:
            value = getter()
        except Exception:
            value = None
        if inspect.iscoroutine(value):
            value.close()  # защита от моков/асинхронных реализаций
        elif value is not None:
            try:
                return set(value)
            except TypeError:
                pass
    return {embedder_identity(embedder)}


def collection_embedder_id(collection) -> str | None:
    """Идентификатор эмбеддера, сохранённый в метаданных коллекции ChromaDB."""
    meta = getattr(collection, "metadata", None)
    if not isinstance(meta, dict):
        return None
    value = meta.get(EMBEDDER_META_KEY)
    return value if isinstance(value, str) else None


class BaseEmbedder(ABC):
    """Базовый интерфейс провайдера эмбеддингов."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Размерность возвращаемых векторов."""

    @property
    def identity(self) -> str:
        """Настроенный идентификатор провайдера/модели эмбеддингов."""
        return type(self).__name__

    @property
    def last_identity(self) -> str:
        """Идентификатор провайдера, реально отдавшего последние эмбеддинги."""
        last = getattr(self, "_last_identity", None)
        if isinstance(last, str) and last:
            return last
        return self.identity

    def possible_identities(self) -> set[str]:
        """Все идентификаторы, которыми может ответить этот embedder."""
        return {self.identity}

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

    def __init__(self, settings: Settings, auth_key: str | None = None):
        self._settings = settings
        # auth_key можно переопределить (например, в тестах); по умолчанию
        # берётся из настроек.
        self._auth_key = auth_key if auth_key is not None else settings.gigachat.auth_key

    @property
    def dimension(self) -> int:
        return EMBEDDING_DIM

    @property
    def identity(self) -> str:
        return "gigachat"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self._auth_key:
            logger.warning("GigaChat auth key is empty, returning zero vectors")
            return [[0.0] * EMBEDDING_DIM for _ in texts]

        try:
            from gigachat import GigaChat

            chat = GigaChat(
                credentials=self._auth_key,
                scope=self._settings.gigachat.scope,
                verify_ssl_certs=self._settings.gigachat.verify_ssl,
            )
            embeddings: list[list[float]] = []
            # Батчами: один HTTP-запрос на GIGACHAT_EMBED_BATCH_SIZE текстов.
            for start in range(0, len(texts), GIGACHAT_EMBED_BATCH_SIZE):
                batch = texts[start : start + GIGACHAT_EMBED_BATCH_SIZE]
                # Блокирующий вызов уходит в отдельный поток, чтобы не
                # останавливать event loop на время сетевого запроса.
                result = await asyncio.to_thread(chat.embeddings, texts=batch)
                embeddings.extend(_parse_gigachat_embeddings(result, len(batch)))
            self._last_identity = self.identity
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

    @property
    def identity(self) -> str:
        return f"local:{self._model_name}"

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
        self._last_identity = self.identity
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

    @property
    def identity(self) -> str:
        return f"{embedder_identity(self._primary)}+{embedder_identity(self._fallback)}"

    def possible_identities(self) -> set[str]:
        return embedder_identities(self._primary) | embedder_identities(self._fallback)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            result = await self._primary.embed(texts)
            # Запоминаем, кто фактически ответил: это попадёт в метаданные
            # коллекций ChromaDB при индексации.
            self._last_identity = embedder_identity(self._primary)
            return result
        except Exception:
            logger.warning(
                "Primary embedder (%s) failed, using fallback (%s)",
                type(self._primary).__name__,
                type(self._fallback).__name__,
            )
            result = await self._fallback.embed(texts)
            self._last_identity = embedder_identity(self._fallback)
            return result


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
