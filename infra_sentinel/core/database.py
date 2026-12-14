"""Асинхронный движок SQLAlchemy и фабрика сессий.

Что здесь происходит и зачем это нужно (кратко, если вы работаете с этим впервые):

- **Engine (движок)** — это объект, который держит пул соединений к PostgreSQL.
  Создаётся один раз на всё приложение, потому что открывать соединение дорого.
- **Session (сессия)** — это «рабочий стол» для запросов: в неё добавляют объекты
  через ``session.add()``, а ``session.commit()`` сохраняет изменения одной
  транзакцией. Сессия дешёвая, создаётся на каждый запрос.
- **async** — значит, что во время ожидания ответа от базы поток не блокируется,
  а может обслуживать другие запросы. Для мониторинга, где много параллельных
  опросов, это принципиально.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from infra_sentinel.core.config import Settings

# Глобальные переменные модуля. Движок и фабрика сессий создаются лениво —
# при первом обращении, а не при импорте, чтобы тесты могли подменить настройки.
_engine = None
_session_factory = None


def get_engine(settings: Settings):
    """Создать глобальный асинхронный движок или вернуть уже созданный."""
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            settings.database.url,
            # echo=True печатает каждый SQL-запрос в лог. Полезно при отладке
            # в разработке, но в production затопит лог.
            echo=settings.environment == "development",
            # Пул: до 10 живых соединений плюс 20 «сверхурочных» под пиковую нагрузку.
            pool_size=10,
            max_overflow=20,
            # Раз в час соединение пересоздаётся: PostgreSQL и большинство
            # прокси разрывают долгие неактивные соединения.
            pool_recycle=3600,
        )
    return _engine


def get_session_factory(engine=None) -> async_sessionmaker[AsyncSession]:
    """Создать фабрику сессий или вернуть уже созданную.

    expire_on_commit=False означает, что после commit() объекты остаются
    читаемыми. Без этого флага обращение к полю сразу после commit()
    привело бы к дополнительному запросу к базе.
    """
    global _session_factory
    if _session_factory is None:
        eng = engine or get_engine(Settings())
        _session_factory = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    return _session_factory


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Зависимость FastAPI: выдать асинхронную сессию на время обработки запроса.

    FastAPI сам вызывает эту функцию и сам закрывает сессию после ответа.
    Если в запросе возникло исключение — транзакция откатывается, иначе
    фиксируется.

    Используется в эндпоинтах так:

        async def handler(session: AsyncSession = Depends(get_db_session)):
            ...
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
