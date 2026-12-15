"""Публикация событий в Redis Pub/Sub (Phase 4.2, 4.6)."""

from __future__ import annotations

import json
import logging
from typing import Any

from infra_sentinel.core.config import Settings

logger = logging.getLogger("infra-sentinel.redis_bus")

INCIDENTS_CHANNEL = "sentinel.incidents.new"
EVENTS_CHANNEL = "sentinel.events.new"


async def publish_json(settings: Settings, channel: str, payload: dict[str, Any]) -> None:
    """Опубликовать JSON-сообщение; ошибка Redis не должна ломать основной поток."""
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis.url, decode_responses=True)
        try:
            await client.publish(channel, json.dumps(payload, default=str))
        finally:
            await client.aclose()
    except Exception:
        logger.exception("Failed to publish to Redis channel %s", channel)
