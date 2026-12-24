"""Celery entry point for repository indexing."""

import asyncio
import logging

from celery import current_task, shared_task  # type: ignore[import-untyped]

from app.indexing.pipeline import execute_repository_indexing_pipeline
from app.infra.postgres import database

logger = logging.getLogger(__name__)


@shared_task(name="index_repository_task")
def index_repository_task(job_id: int) -> None:
    """Celery background task wrapper for executing the repository indexing pipeline.

    Args:
        job_id (int): IndexingJob ID.
    """
    logger.info("Celery worker received index_repository_task(job_id=%d)", job_id)

    task_id = current_task.request.id or "local"

    async def _runner() -> None:
        try:
            await database.engine.dispose()
            async with database.async_session_factory() as session:
                await execute_repository_indexing_pipeline(job_id, session, task_id=task_id)
        finally:
            await database.engine.dispose()

    asyncio.run(_runner())
