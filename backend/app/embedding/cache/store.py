import logging
from collections.abc import Mapping, Sequence
from datetime import timedelta
from typing import Protocol

from redis import Redis, RedisError

logger = logging.getLogger(__name__)


class CacheStore(Protocol):
    """Key-value store behind the indexing caches.

    A store is best-effort: a failed read returns misses and a failed write is
    dropped, so callers never have to handle store errors.
    """

    def get_many(self, keys: Sequence[str]) -> list[bytes | None]:
        """Returns the value of each key, None when missing."""
        ...

    def set_many(self, items: Mapping[str, bytes]) -> None:
        """Stores each key with its value."""
        ...


class RedisCacheStore:
    """CacheStore on Redis with a sliding TTL, refreshed on each read."""

    def __init__(self, client: Redis, ttl: timedelta) -> None:
        """
        Args:
            client (Redis): Client returning raw bytes (decode_responses=False).
            ttl (timedelta): How long a value lives after its last read or write.
        """
        self.client = client
        self.ttl = ttl

    def get_many(self, keys: Sequence[str]) -> list[bytes | None]:
        """Reads all keys in one round trip with GETEX, which also refreshes their TTL."""
        if not keys:
            return []
        try:
            pipe = self.client.pipeline(transaction=False)
            for key in keys:
                pipe.getex(key, ex=self.ttl)
            return pipe.execute()
        except RedisError:
            logger.warning(
                "Redis cache read failed for %d keys (%s...)",
                len(keys),
                keys[0],
                exc_info=True,
            )
            return [None] * len(keys)

    def set_many(self, items: Mapping[str, bytes]) -> None:
        """Writes all items in one round trip."""
        if not items:
            return
        try:
            pipe = self.client.pipeline(transaction=False)
            for key, value in items.items():
                pipe.set(key, value, ex=self.ttl)
            pipe.execute()
        except RedisError:
            logger.warning(
                "Redis cache write failed for %d keys (%s...)",
                len(items),
                next(iter(items)),
                exc_info=True,
            )
