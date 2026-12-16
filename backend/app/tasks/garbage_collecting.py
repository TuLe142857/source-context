from logging import getLogger

from celery import shared_task

logger = getLogger(__name__)


@shared_task(name="collect_garbage_task")
def collect_garbage_task() -> None:
    logger.info("Collecting garbage task: not implemented")
