from celery import Celery  # type: ignore[import-untyped]
from celery.schedules import crontab  # type: ignore[import-untyped]

from app.core.logging import configure_logging
from app.core.config import Settings, settings

GC_SCHEDULE = crontab(minute="*/10")
"""When beat sends ``collect_garbage_task``. Hard-coded for now, to move to ``Settings``."""

GC_EXPIRES_SECONDS = 600
"""A GC message no worker took within this delay is dropped: the next one is on its way."""


def create_worker(config: Settings) -> Celery:
    """
    Create the celery worker and set this worker to default
    Returns:
    """
    configure_logging(config.log_level, config.log_format)
    worker = Celery(
        broker=config.celery_broker_url,
        backend=config.celery_backend_url,
        include=["app.tasks"],
    )
    worker.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        beat_schedule={
            "collect-garbage": {
                "task": "collect_garbage_task",
                "schedule": GC_SCHEDULE,
                "options": {"expires": GC_EXPIRES_SECONDS},
            },
        },
    )
    worker.set_default()
    return worker


celery_worker = create_worker(settings)
