"""Celery tasks."""
from datetime import datetime, timezone

from ..database import SessionLocal
from ..models import ConsentRequest, ConsentStatus, UsageRequest, UsageStatus
from ..services.pipeline import run_scan
from .celery_app import celery


@celery.task(name="app.workers.tasks.scan_task", bind=True, max_retries=2, default_retry_delay=30)
def scan_task(self, job_id: str) -> dict:
    """Run one ScanJob on a worker. Returns a small summary for monitoring."""
    db = SessionLocal()
    try:
        job = run_scan(db, job_id)
        return {"job": job.id, "status": job.status, "cases": job.cases_opened}
    finally:
        db.close()


@celery.task(name="app.workers.tasks.expire_consent_requests")
def expire_consent_requests() -> int:
    """Hourly: mark pending consent requests past their expiry as expired."""
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        rows = db.query(ConsentRequest).filter(ConsentRequest.status == ConsentStatus.PENDING,
                                               ConsentRequest.expires_at < now).all()
        for r in rows:
            r.status = ConsentStatus.EXPIRED
        db.commit()
        return len(rows)
    finally:
        db.close()


@celery.task(name="app.workers.tasks.expire_usage_requests")
def expire_usage_requests() -> int:
    """Every 15 min: unanswered publish-gate requests past their deadline become expired (= blocked).

    Platforms that gave a callback_url are told the final answer.
    """
    from ..services.usage_flow import send_callback

    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        rows = db.query(UsageRequest).filter(UsageRequest.status == UsageStatus.PENDING,
                                             UsageRequest.expires_at < now).all()
        for r in rows:
            r.status = UsageStatus.EXPIRED
        db.commit()
        for r in rows:
            send_callback(r)
        return len(rows)
    finally:
        db.close()
