"""Redis client singleton factory."""

from functools import lru_cache

from redis.asyncio import Redis

from app.core.config import settings


@lru_cache
def get_redis_async_client() -> Redis:
    """
    Get Redis async client.
    Returns:
        Redis AsyncClient instance.
    """
    return Redis(
        host=settings.redis.host,
        port=settings.redis.port,
        username=settings.redis.user or None,
        password=settings.redis.password.get_secret_value(),
        decode_responses=True,
    )
