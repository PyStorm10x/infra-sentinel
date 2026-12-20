"""Миграция: incidents.raw_event_id → raw_event_ids (INTEGER[]).

Идемпотентна: если столбец raw_event_ids уже существует — пропускаем его
создание. Старые данные переносятся: raw_event_ids = ARRAY[raw_event_id].
"""

import asyncio
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from infra_sentinel.core.config import Settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
logger = logging.getLogger("migrate")


async def migrate(settings: Settings) -> None:
    """Добавить incidents.raw_event_ids и перенести в него старые ссылки."""
    engine = create_async_engine(settings.database_url, pool_size=1)
    try:
        async with engine.begin() as conn:
            # Проверяем, есть ли уже новый столбец
            res = await conn.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name='incidents' AND column_name='raw_event_ids'"
                )
            )
            if res.scalar():
                logger.info("Column raw_event_ids already exists, skipping")
            else:
                # Добавляем новый столбец
                await conn.execute(
                    text("ALTER TABLE incidents ADD COLUMN raw_event_ids INTEGER[] DEFAULT '{}'")
                )
                logger.info("Added raw_event_ids column")

            # Переносим данные из raw_event_id (идемпотентно: только пустые массивы)
            await conn.execute(
                text(
                    "UPDATE incidents SET raw_event_ids = ARRAY[raw_event_id] "
                    "WHERE raw_event_id IS NOT NULL AND "
                    "(raw_event_ids IS NULL OR raw_event_ids = '{}')"
                )
            )
            logger.info("Migrated raw_event_id → raw_event_ids")

            # Индексы
            await conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_incidents_raw_event_ids "
                    "ON incidents USING GIN (raw_event_ids)"
                )
            )
            logger.info("Created GIN index on raw_event_ids")
    finally:
        await engine.dispose()
    logger.info("Migration complete")


if __name__ == "__main__":
    settings = Settings()
    asyncio.run(migrate(settings))
