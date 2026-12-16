"""Celery worker and Beat configuration."""

from celery import Celery  # type: ignore[import-untyped]
from celery.schedules import crontab  # type: ignore[import-untyped]

from app.core.config import Settings, settings
from app.core.logging import configure_logging


def create_worker(config: Settings) -> Celery:
    """Configure the shared Celery app and its daily UTC schedule."""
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
            "collect_garbage_task": {
                "task": "collect_garbage_task",
                "schedule": crontab(hour=0, minute=0),
                "options": {"expires": 60 * 60},
            }
        },
    )
    worker.set_default()
    return worker


celery_worker = create_worker(settings)
