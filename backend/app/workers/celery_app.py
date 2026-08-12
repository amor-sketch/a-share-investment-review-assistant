from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery(
    "investment_review_assistant",
    broker=settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    result_backend=settings.redis_url,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Shanghai",
    enable_utc=True,
    beat_schedule={
        "deliver-email-outbox": {
            "task": "notifications.deliver_email_outbox",
            "schedule": 60.0,
        },
        "refresh-ifind-realtime-quotes": {
            "task": "market.refresh_realtime_quotes",
            "schedule": 60.0,
        },
        "ensure-weekly-account-verification": {
            "task": "accounts.ensure_verification_tasks",
            "schedule": 3600.0,
        },
    },
)
