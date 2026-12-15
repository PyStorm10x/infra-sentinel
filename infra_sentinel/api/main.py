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

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from prometheus_fastapi_instrumentator import Instrumentator

from infra_sentinel.api.routers import anomalies, incidents, metrics, security, status
from infra_sentinel.core.config import Settings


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
    остановке. Сейчас здесь только сообщения, но это то место, куда добавляют
    открытие пула соединений или прогрев моделей.
    """
    # ─── Старт ───
    settings: Settings = app.state.settings
    print(
        f"[{settings.environment}] Infra-Sentinel API starting on {settings.api_host}:{settings.api_port}"
    )
    yield
    # ─── Остановка ───
    print("Infra-Sentinel API shutting down...")


# Экземпляр приложения на уровне модуля. Именно его находит uvicorn.
app = create_app()
