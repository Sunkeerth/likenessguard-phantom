"""
Background job dispatch.

Production: Celery + Redis (`USE_CELERY=true`) so heavy ML work runs on
separate GPU worker containers and survives API restarts.
Dev/tests: FastAPI BackgroundTasks in the API process.
"""
from fastapi import BackgroundTasks

from ..config import settings
from ..database import SessionLocal


def _run_scan_inline(job_id: str) -> None:
    """Run a scan with its own DB session (used by BackgroundTasks)."""
    from ..services.pipeline import run_scan

    db = SessionLocal()
    try:
        run_scan(db, job_id)
    finally:
        db.close()


def enqueue_scan(job_id: str, background: BackgroundTasks) -> None:
    """Queue a ScanJob on Celery, or as an in-process background task."""
    if settings.use_celery:
        from .tasks import scan_task

        scan_task.delay(job_id)
    else:
        background.add_task(_run_scan_inline, job_id)
