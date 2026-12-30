"""
Home page at http://127.0.0.1:8000/

A local control panel: is everything working, what's in the database,
what to do next, and a box to check whether any file is protected.
Read-only: it never shows secrets, tokens or Allow/Block links.
"""
import importlib.util
import shutil
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import (ApiClient, Case, CaseStatus, FaceTemplate, OriginalContent, Role, UsageRequest,
                      UsageStatus, User)

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _check(name: str, ok: bool, good: str, bad: str) -> dict:
    """One row of the system-check list."""
    return {"name": name, "ok": ok, "detail": good if ok else bad}


def system_checks() -> list[dict]:
    """Which parts of the system are ready on this machine."""
    try:
        from ..services.signing import public_key

        public_key()
        key_ok = True
    except Exception:  # noqa: BLE001 - shown on the page, never raised
        key_ok = False
    insight = settings.face_engine == "mock" or importlib.util.find_spec("insightface") is not None
    torch_ok = importlib.util.find_spec("torch") is not None
    return [
        _check("Face recognition", insight, "InsightFace installed",
               "InsightFace missing: face enrol/scan won't work. Re-run setup."),
        _check("Ownership certificates", key_ok, "Signing key loaded", "Signing key not found: check SIGNING_KEY_PATH"),
        _check("Video watermarking", shutil.which("ffmpeg") is not None, "ffmpeg found",
               "ffmpeg missing: photos work, videos don't"),
        _check("Anti-AI cloak", settings.cloak_enabled and torch_ok,
               "Enabled", "Off (optional). Photos are still watermarked."),
        _check("Email alerts",
               bool(settings.smtp_host) or not settings.is_production,
               "SMTP configured" if settings.smtp_host else "Dev mode: links printed in terminal",
               "Not configured — set SMTP_HOST before going to production"),
    ]


def counts(db: Session) -> dict:
    """Live numbers from the database."""
    now = datetime.now(timezone.utc)
    pending_usage = 0
    for r in db.query(UsageRequest).filter(UsageRequest.status == UsageStatus.PENDING).all():
        exp = r.expires_at.replace(tzinfo=timezone.utc) if r.expires_at and r.expires_at.tzinfo is None else r.expires_at
        if exp is None or exp > now:
            pending_usage += 1
    return {
        "users": db.query(User).count(),
        "admins": db.query(User).filter(User.role.in_([Role.ADMIN, Role.REVIEWER])).count(),
        "faces": db.query(FaceTemplate).count(),
        "protected": db.query(OriginalContent).filter(OriginalContent.mark_id.isnot(None)).count(),
        "originals": db.query(OriginalContent).count(),
        "api_clients": db.query(ApiClient).filter_by(is_active=True).count(),
        "usage_pending": pending_usage,
        "usage_total": db.query(UsageRequest).count(),
        "cases_review": db.query(Case).filter_by(status=CaseStatus.PENDING_REVIEW).count(),
        "cases_owner": db.query(Case).filter_by(status=CaseStatus.AWAITING_OWNER).count(),
        "cases_total": db.query(Case).count(),
    }


def next_steps(c: dict) -> list[dict]:
    """What the user should do next, based on what already exists."""
    steps = [
        {"done": c["admins"] > 0, "text": "Create your admin account", "how": "Run create_admin.bat in the project folder"},
        {"done": c["protected"] > 0, "text": "Protect a photo",
         "how": "/docs → Authorize → POST /api/v1/protect (clear any box that says \"string\")"},
        {"done": c["api_clients"] > 0, "text": "Create a platform key (pretend to be Instagram)",
         "how": "/docs → POST /api/v1/admin/api-clients with {\"name\": \"Instagram test\"}"},
        {"done": c["usage_total"] > 0, "text": "Simulate someone uploading your photo",
         "how": "/docs → POST /api/v1/gate/check with the key in X-API-Key, callback_url empty"},
        {"done": c["usage_total"] > 0 and c["usage_pending"] == 0, "text": "Answer the request: Allow or Block",
         "how": "Open the /usage/… link printed in the run_api terminal"},
        {"done": c["faces"] > 0, "text": "Optional: register your face",
         "how": "/docs → POST /api/v1/enroll with 3–5 selfies"},
    ]
    first_open = next((i for i, s in enumerate(steps) if not s["done"]), None)
    for i, s in enumerate(steps):
        s["current"] = i == first_open
    return steps


@router.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)) -> HTMLResponse:
    """Local control panel."""
    c = counts(db)
    return templates.TemplateResponse(request, "home.html", {
        "app_name": settings.app_name, "checks": system_checks(), "c": c, "steps": next_steps(c),
        "environment": settings.environment, "base_url": settings.public_base_url,
    })
