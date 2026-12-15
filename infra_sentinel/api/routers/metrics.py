"""HTTP-эндпоинты для работы с метриками системы.

Что происходит при запросе GET /api/v1/metrics (по шагам):

1. FastAPI находит функцию ``get_metrics`` по пути и методу.
2. Разбирает query-параметры (``metric_name``, ``host``, ``limit``) и проверяет
   их типы и границы.
3. Вызывает ``get_db_session`` и передаёт в функцию готовую сессию.
4. Функция собирает SQL-запрос через SQLAlchemy и выполняет его.
5. Результат превращается в JSON по схеме ``MetricResponse``.

``APIRouter`` — это группа эндпоинтов с общим префиксом. Префикс задаётся здесь,
а ``/api/v1`` добавляется при подключении роутера в main.py.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infra_sentinel.api.deps import verify_admin_key
from infra_sentinel.api.schemas import MetricCreate, MetricResponse
from infra_sentinel.core.database import get_db_session
from infra_sentinel.core.models import Metric

router = APIRouter(prefix="/metrics", tags=["metrics"])

# Запись метрик закрыта административным ключом: через POST /metrics можно
# подставить нейросети заведомо нормальные значения и заглушить детектор
# аномалий. Чтение остаётся открытым — по нему работают дашборды и отладка.
PROTECTED_WRITES = [Depends(verify_admin_key)]


@router.post(
    "",
    response_model=MetricResponse,
    status_code=201,
    dependencies=PROTECTED_WRITES,
    summary="Добавить метрику",
)
async def create_metric(
    data: MetricCreate,
    session: AsyncSession = Depends(get_db_session),
):
    """Добавить запись метрики. Требуется административный API-ключ.

    Код 201 (Created) вместо обычного 200 означает «создан новый ресурс».
    """
    metric = Metric(
        metric_name=data.metric_name,
        value=data.value,
        host=data.host,
        labels=data.labels,
    )
    session.add(metric)
    # flush отправляет INSERT в базу и заполняет id, но ещё не фиксирует
    # транзакцию — это сделает get_db_session после возврата из эндпоинта.
    await session.flush()
    await session.refresh(metric)
    return metric


@router.get("", response_model=list[MetricResponse], summary="Список метрик")
async def get_metrics(
    metric_name: str | None = Query(None, description="Отбор по имени метрики"),
    host: str | None = Query(None, description="Отбор по хосту"),
    since: datetime | None = Query(None, description="Начало периода"),
    until: datetime | None = Query(None, description="Конец периода"),
    limit: int = Query(100, ge=1, le=10000, description="Максимум записей в ответе"),
    session: AsyncSession = Depends(get_db_session),
):
    """Получить последние метрики с необязательными фильтрами.

    Порядок — от свежих к старым. Условие добавляется в запрос только если
    параметр передан, поэтому один эндпоинт покрывает и «всё», и «выборку».
    """
    query = select(Metric).order_by(Metric.timestamp.desc())

    if metric_name:
        query = query.where(Metric.metric_name == metric_name)
    if host:
        query = query.where(Metric.host == host)
    if since:
        query = query.where(Metric.timestamp >= since)
    if until:
        query = query.where(Metric.timestamp <= until)

    query = query.limit(limit)
    result = await session.execute(query)
    return result.scalars().all()


@router.get("/latest/{metric_name}", response_model=MetricResponse | None, summary="Последнее значение метрики")
async def get_latest_metric(
    metric_name: str,
    host: str | None = Query(None),
    session: AsyncSession = Depends(get_db_session),
):
    """Получить последнее значение конкретной метрики.

    Имя метрики передаётся в пути URL (``/latest/cpu.percent``), а не в
    параметрах запроса, потому что оно обязательно для этого запроса.
    Если значений нет, ответ будет null.
    """
    query = select(Metric).where(Metric.metric_name == metric_name)
    if host:
        query = query.where(Metric.host == host)
    query = query.order_by(Metric.timestamp.desc()).limit(1)

    result = await session.execute(query)
    return result.scalar_one_or_none()
