"""Redis client for sessions, caching, rate limiting, and pub/sub."""
import asyncio
import json
import logging
import os
from typing import Optional
import redis.asyncio as aioredis
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

redis_client: Optional[aioredis.Redis] = None


def _is_production_mode() -> bool:
    """Detect production mode across settings.APP_ENV, settings.ENVIRONMENT, and env vars."""
    raw_env = (
        getattr(settings, "APP_ENV", None)
        or os.environ.get("APP_ENV")
        or getattr(settings, "ENVIRONMENT", None)
        or os.environ.get("ENVIRONMENT")
        or "development"
    )
    if str(raw_env).strip().lower() in ("production", "prod"):
        return True
    return bool(getattr(settings, "is_production", False))


async def get_redis() -> aioredis.Redis:
    global redis_client
    if redis_client is None:
        is_prod = _is_production_mode()
        if not is_prod and os.environ.get("TESTING") == "1":
            import fakeredis.aioredis as fake_aioredis
            redis_client = fake_aioredis.FakeRedis(decode_responses=True)
            return redis_client
        client: Optional[aioredis.Redis] = None
        try:
            client = aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                max_connections=50,
            )
            await asyncio.wait_for(client.ping(), timeout=1.0)
            redis_client = client
        except Exception as exc:
            if client is not None:
                try:
                    await client.close()
                except Exception:
                    pass
            if is_prod:
                logger.critical(
                    "CRITICAL: Redis connection failed in production (%s): %s",
                    settings.REDIS_URL,
                    exc,
                )
                raise
            import fakeredis.aioredis as fake_aioredis
            redis_client = fake_aioredis.FakeRedis(decode_responses=True)
    return redis_client


async def close_redis():
    global redis_client
    if redis_client:
        await redis_client.close()
        redis_client = None


# ── Conversation State Helpers ──


async def set_conversation_state(call_id: str, state: dict, ttl: int = 3600):
    r = await get_redis()
    await r.setex(f"call:{call_id}:state", ttl, json.dumps(state))


async def get_conversation_state(call_id: str) -> Optional[dict]:
    r = await get_redis()
    data = await r.get(f"call:{call_id}:state")
    return json.loads(data) if data else None


# ── Menu Cache ──


async def cache_menu(restaurant_id: str, menu_data: dict, ttl: int = 300):
    r = await get_redis()
    await r.setex(f"menu:{restaurant_id}", ttl, json.dumps(menu_data))


async def get_cached_menu(restaurant_id: str) -> Optional[dict]:
    r = await get_redis()
    data = await r.get(f"menu:{restaurant_id}")
    return json.loads(data) if data else None


async def invalidate_menu_cache(restaurant_id: str):
    r = await get_redis()
    await r.delete(f"menu:{restaurant_id}")


# ── Rate Limiting ──


async def check_rate_limit(key: str, max_requests: int, window_seconds: int) -> bool:
    r = await get_redis()
    rate_key = f"rate:{key}"
    current = await r.get(rate_key)
    if current and int(current) >= max_requests:
        return False
    count = await r.incr(rate_key)
    if count == 1:
        await r.expire(rate_key, window_seconds)
    elif await r.ttl(rate_key) == -1:
        await r.expire(rate_key, window_seconds)
    return count <= max_requests
