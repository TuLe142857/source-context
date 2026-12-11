"""Garbage collection of indexing leftovers.

Scheduled by Celery beat (``beat_schedule`` in ``app/worker.py``). It deletes the project graphs
``app/engine/graph/project_build`` leaves behind: ``retired`` and ``failed`` ones (see
``app/engine/graph/gc.py``). Not collected yet: ``building`` graphs of dead jobs, graphs of
deleted projects, and S3 sources no File refers to.

One run at a time: a run that finds another one going skips its turn.

Run it by hand, without waiting for beat, from a shell on the server:

    celery -A app.worker.celery_worker call collect_garbage_task
"""

import logging

from celery import shared_task  # type: ignore[import-untyped]
from redis.exceptions import LockError

from app.engine.graph.gc import collect_finished_graphs
from app.infra.redis import get_redis_sync_client

logger = logging.getLogger(__name__)

GC_LOCK_KEY = "gc:lock"
"""Redis key (db 0) held while a run goes on."""

GC_LOCK_TIMEOUT_SECONDS = 3600
"""The lock expires after this long without being extended, so a dead worker never blocks the
next runs. Extended after each graph: it only has to outlast the deletion of one graph."""


@shared_task(name="collect_garbage_task")
def collect_garbage_task() -> None:
    """Delete ``retired`` and ``failed`` project graphs, unless another run is going on."""

    lock = get_redis_sync_client().lock(
        GC_LOCK_KEY, timeout=GC_LOCK_TIMEOUT_SECONDS, blocking=False
    )
    if not lock.acquire():
        logger.info("GC already running, skipped")
        return
    try:
        collect_finished_graphs(on_progress=lock.reacquire)
    finally:
        try:
            lock.release()
        except LockError:
            logger.warning("GC lock expired before the run ended")
