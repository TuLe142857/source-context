"""Celery entry point for graph and vector garbage collection."""

from logging import getLogger

from celery import shared_task  # type: ignore[import-untyped]
from redis.exceptions import LockNotOwnedError

from app.indexing.garbage_collection import collect_garbage
from app.infra.redis import get_redis_sync_client

logger = getLogger(__name__)

LOCK_KEY = "source-context:gc:graphs"


@shared_task(name="collect_garbage_task")
def collect_garbage_task() -> None:
    """Run one collector, skipping overlapping deliveries without waiting."""
    lock = get_redis_sync_client().lock(LOCK_KEY, timeout=300, blocking=False)
    if not lock.acquire():
        logger.info("GC skipped because another collector owns the lock")
        return
    try:
        collect_garbage(lock)
    finally:
        try:
            lock.release()
        except LockNotOwnedError:
            logger.warning("GC lock expired or changed owner before release")
