from datetime import timedelta

from .store import RedisCacheStore
from .vector_cache import VectorCache
from app.infra.redis import get_redis_sync_client
from app.integrations.embedding import BaseEmbedder


def get_vector_cache(embedder: BaseEmbedder) -> VectorCache:
    """Builds the Redis vector cache matching an embedder.

    Args:
        embedder (BaseEmbedder): Embedder whose model and dimensions key the cache.

    Returns:
        VectorCache: Cache stored in Redis db 2 with a 30-day sliding TTL.
    """
    store = RedisCacheStore(
        get_redis_sync_client(db=2), ttl=timedelta(days=30)
    )
    return VectorCache(store, model=embedder.model, dimensions=embedder.dimensions)
