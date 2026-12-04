"""Redis client singleton factory."""

from functools import lru_cache

from redis import Redis as SyncRedis
from redis.asyncio import Redis as AsyncRedis

from app.core.config import settings


@lru_cache
def get_redis_async_client(db: int = 0) -> AsyncRedis:
    """
    Get Redis async client.

    Args:
        db (int, optional): Redis database number. Defaults to 0.

    Returns:
        Redis AsyncClient instance.
    """
    return AsyncRedis(
        host=settings.redis.host,
        port=settings.redis.port,
        db=db,
        username=settings.redis.user or None,
        password=settings.redis.password.get_secret_value(),
        decode_responses=True,
    )


@lru_cache
def get_redis_sync_client(db: int = 0) -> SyncRedis:
    """Get a Redis sync client that returns raw bytes, one per database.

    Args:
        db (int, optional): Redis database number. Defaults to 0.

    Returns:
        Redis client instance, safe to share between threads.
    """
    return SyncRedis(
        host=settings.redis.host,
        port=settings.redis.port,
        db=db,
        username=settings.redis.user or None,
        password=settings.redis.password.get_secret_value(),
    )
