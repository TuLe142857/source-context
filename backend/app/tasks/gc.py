"""Garbage collection of indexing leftovers.

Scheduled by Celery beat (``beat_schedule`` in ``app/worker.py``). It will delete what
``app/engine/graph/project_build`` leaves behind: ``retired`` and ``failed`` project graphs,
``building`` graphs of dead jobs, graphs of deleted projects, and S3 sources no File refers to.

For now it only logs that it was called.

Run it by hand, without waiting for beat, from a shell on the server:

    celery -A app.worker.celery_worker call collect_garbage_task
"""

import logging

from celery import shared_task  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)


@shared_task(name="collect_garbage_task")
def collect_garbage_task() -> None:
    """Delete indexing leftovers. Placeholder: logs the call and deletes nothing.
    """

    logger.info("call GC: nothing deleted yet")
