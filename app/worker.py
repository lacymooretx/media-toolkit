"""
Celery worker configuration.
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "media_toolkit",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        "app.services.image_tasks",
        "app.services.pdf_tasks",
        "app.services.video_tasks",
        "app.services.ai_tasks",
        "app.services.analytics_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max per task
    worker_prefetch_multiplier=1,  # Process one task at a time for memory management
    result_expires=86400,  # Results expire after 24 hours
    # Beat schedule for periodic tasks
    beat_schedule={
        # Aggregate daily usage at 2:00 AM UTC every day
        "aggregate-daily-usage": {
            "task": "analytics.aggregate_daily_usage",
            "schedule": crontab(hour=2, minute=0),
        },
        # Clean up old detailed records weekly (Sunday 3:00 AM UTC)
        "cleanup-old-operations": {
            "task": "analytics.cleanup_old_operations",
            "schedule": crontab(hour=3, minute=0, day_of_week=0),
            "kwargs": {"days_to_keep": 90},
        },
    },
)
