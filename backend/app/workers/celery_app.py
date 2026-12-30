"""
Celery application.

Run a worker:   celery -A app.workers.celery_app worker -l info -Q scans
Run scheduler:  celery -A app.workers.celery_app beat -l info
"""
from celery import Celery

from ..config import settings

celery = Celery("likenessguard", broker=settings.redis_url, backend=settings.redis_url,
                include=["app.workers.tasks"])
celery.conf.update(
    task_routes={"app.workers.tasks.scan_task": {"queue": "scans"}},
    task_acks_late=True,  # re-run a scan if a worker dies mid-job
    worker_prefetch_multiplier=1,  # one heavy ML job per worker process at a time
    task_time_limit=15 * 60,
    beat_schedule={
        "expire-consent-requests": {"task": "app.workers.tasks.expire_consent_requests", "schedule": 3600.0},
        "expire-usage-requests": {"task": "app.workers.tasks.expire_usage_requests", "schedule": 900.0},
    },
)
