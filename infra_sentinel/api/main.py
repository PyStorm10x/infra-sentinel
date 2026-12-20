"""Фабрика FastAPI-приложения: настройка приложения, маршрутов и метрик.

Что такое FastAPI и зачем здесь «фабрика» (если вы работаете с этим впервые):
FastAPI — это веб-фреймворк, который превращает обычные Python-функции в HTTP-
эндпоинты. Вы пишете функцию, вешаете на неё декоратор ``@app.get("/путь")`` —
и путь начинает отвечать запросам. FastAPI сам проверяет типы аргументов,
строит документацию и сериализует ответы в JSON.

Функция ``create_app()`` — это «фабрика»: она не создаёт приложение сразу при
запуске файла, а умеет собрать его с нужными настройками. Это нужно для тестов,
которые создают приложение со своими параметрами и не читают реальный ``.env``.

Запуск приложения происходит командой в ``deploy/docker-compose.yml``:
``uvicorn infra_sentinel.api.main:app`` — uvicorn находит в модуле переменную
``app`` (последняя строка файла) и передаёт ей запросы.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from prometheus_fastapi_instrumentator import Instrumentator

from infra_sentinel.api.routers import (
    ai,
    anomalies,
    docs,
    incidents,
    metrics,
    security,
    settings as settings_router,
    status,
)
from infra_sentinel.core.config import Settings

# Настройка логирования всего приложения. Формат одинаковый во всех сервисах:
# время, имя логгера, уровень, сообщение. Именно этот формат разбирает promtail.
# Без этого INFO-строки (reindex, индексация документации, инициализация
# embedder) не попадают в docker logs — uvicorn настраивает только свои логгеры.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
# Сторонние библиотеки на INFO слишком шумные: SQLAlchemy echo в development
# печатает каждый запрос, httpx/huggingface/sentence-transformers — каждый
# HTTP-запрос и шаг загрузки, телеметрия ChromaDB — безвредный ERROR posthog.
for _name in (
    "sqlalchemy.engine",
    "httpx",
    "httpcore",
    "sentence_transformers",
    "huggingface_hub",
    "chromadb.telemetry",
):
    logging.getLogger(_name).setLevel(
        logging.CRITICAL if _name == "chromadb.telemetry" else logging.WARNING
    )
logger = logging.getLogger("infra-sentinel.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Собрать и настроить приложение FastAPI.

    Аргумент settings нужен для тестов. Без него настройки читаются из
    переменных окружения и файла .env обычным способом.
    """
    if settings is None:
        settings = Settings()

    app = FastAPI(
        title="Infra-Sentinel",
        description=("Мониторинг безопасности инфраструктуры и анализ инцидентов с помощью ИИ"),
        version="0.1.0",
        lifespan=lifespan,
        # Интерактивная документация API. Открывается в браузере:
        #   /docs  — Swagger UI, позволяет отправлять запросы прямо из браузера
        #   /redoc — ReDoc, справочный вариант для чтения
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # Настройки сохраняются в состояние приложения, чтобы роутеры могли
    # достать их через request.app.state.settings.
    app.state.settings = settings

    # Traefik снимает префикс /api (stripPrefix, ADR-013), поэтому до FastAPI
    # запрос доходит как /v1/... — возвращаем префикс /api для маршрутизации.
    @app.middleware("http")
    async def _restore_api_prefix(request: Request, call_next):
        path = request.scope.get("path", "")
        if path == "/v1" or path.startswith("/v1/"):
            request.scope["path"] = "/api" + path
        return await call_next(request)

    # Подключение маршрутов. prefix="/api/v1" означает, что все пути из этих
    # модулей получают общий префикс, а tags группируют их в документации.
    app.include_router(metrics.router, prefix="/api/v1", tags=["metrics"])
    app.include_router(security.router, prefix="/api/v1", tags=["security"])
    app.include_router(incidents.router, prefix="/api/v1", tags=["incidents"])
    app.include_router(anomalies.router, prefix="/api/v1", tags=["anomalies"])
    app.include_router(status.router, prefix="/api/v1", tags=["status"])
    app.include_router(settings_router.router, prefix="/api/v1", tags=["settings"])
    app.include_router(docs.router, prefix="/api/v1", tags=["docs"])
    app.include_router(ai.router, prefix="/api/v1", tags=["ai"])

    # Метрики Prometheus. Instrumentator сам считает время ответа, количество
    # запросов и ошибки по каждому эндпоинту — вручную это делать не нужно.
    Instrumentator().instrument(app).expose(app, endpoint="/metrics", tags=["observability"])

    # Проверка живости. Этот эндпоинт публичный и без аутентификации: его
    # опрашивает Docker healthcheck и Prometheus.
    @app.get("/health", tags=["observability"], summary="Проверка живости API")
    async def health_check() -> dict:
        """Сообщает, что приложение запущено и принимает запросы."""
        return {
            "status": "healthy",
            "version": "0.1.0",
            "environment": settings.environment,
        }

    return app


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управление временем жизни приложения: старт и остановка.

    Код до ``yield`` выполняется один раз при запуске, код после — при
    остановке. Здесь происходит:
    1. Создание embedder (ленивая загрузка модели при первом запросе).
    2. Автоматическая переиндексация ChromaDB — только если коллекция пуста
       или модель эмбеддингов сменилась. Идемпотентно, не блокирует надолго.
    """
    settings: Settings = app.state.settings

    # ─── 1. Инициализация embedder ───
    from infra_sentinel.analyzer.embedder import create_embedder

    app.state.embedder = create_embedder(settings)
    logger.info(
        "Embedder initialized: provider=%s, model=%s",
        settings.embedding_provider,
        settings.local_embedding_model,
    )

    # ─── 2. Автоматическая переиндексация ChromaDB ───
    # Запускаем в фоне, чтобы не блокировать старт API. Переиндексация
    # идемпотентна: если коллекция уже наполнена и модель не менялась,
    # она завершается за ~100 мс (только проверка счётчика).
    async def _background_reindex():
        # Переиндексация MITRE/инцидентов и индексация документации —
        # независимые задачи: сбой одной не должен блокировать другую.
        try:
            # Импортируем здесь, а не на уровне модуля: скрипт тяжёлый
            # (chromadb, sentence-transformers), и его импорт при старте
            # тестов не нужен.
            from scripts.reindex_chroma import reindex_chroma

            await reindex_chroma(settings, app.state.embedder)
            logger.info("ChromaDB reindex completed at startup")
        except Exception:
            # Сбой переиндексации не должен ронять API: семантический поиск
            # просто вернёт пустой результат до следующего рестарта.
            logger.exception("ChromaDB reindex failed at startup")

        try:
            from infra_sentinel.api.docs_index import index_docs

            await index_docs(app.state.embedder, settings.chroma.host, settings.chroma.port)
        except Exception:
            logger.exception("Docs index failed at startup")

    # Запускаем переиндексацию параллельно со стартом API. Если она долгая
    # (первая загрузка модели ~30 сек), API всё равно отвечает на healthcheck.
    reindex_task = asyncio.create_task(_background_reindex())

    print(
        f"[{settings.environment}] Infra-Sentinel API starting on "
        f"{settings.api_host}:{settings.api_port}"
    )

    try:
        yield
    finally:
        # ─── Остановка ───
        # Ждём завершения переиндексации, если она ещё идёт (не более 5 сек).
        if not reindex_task.done():
            reindex_task.cancel()
            with suppress(TimeoutError, asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(reindex_task), timeout=5.0)

        print("Infra-Sentinel API shutting down...")


# Экземпляр приложения на уровне модуля. Именно его находит uvicorn.
app = create_app()
