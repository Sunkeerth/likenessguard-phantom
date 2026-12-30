"""
Admin endpoints (role=admin).

GET  /api/v1/admin/stats                       database + storage overview (counts only, no content)
POST /api/v1/admin/api-clients                 register an AI-app partner → API key (shown once)
POST /api/v1/admin/users/{id}/role             promote/demote (owner | reviewer | admin)
POST /api/v1/admin/users/{id}/verify-identity  mark KYC as passed (call from your KYC webhook)
"""
from typing import Literal

from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..database import get_db
from ..models import (
    AgentRun, AgentTask, AIUseRequest, ApiClient, AuditLog, Case, OriginalContent,
    ScanJob, UsageRequest, User,
)
from ..schemas import ApiClientIn, ApiClientListItem, ApiClientOut, UserOut
from ..security import generate_api_key, require_admin

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


# ── Database / storage overview (admin only) ─────────────────────────────────

class DBStatsOut(BaseModel):
    database_backend: str  # e.g. "sqlite", "postgresql" — never the full connection string
    vector_backend: str    # e.g. ":memory:", "path:./qdrant_data", or the server host only
    users_total: int
    users_by_role: dict[str, int]
    originals_total: int
    cases_total: int
    cases_by_status: dict[str, int]
    scan_jobs_total: int
    usage_requests_total: int
    ai_use_requests_total: int
    api_clients_active: int
    audit_log_entries: int
    agent_runs_total: int
    agent_tasks_total: int
    vector_face_templates: int | None
    vector_content_frames: int | None


def _sanitize_url(url: str) -> str:
    """Return just the scheme (sqlite/postgresql/...), never host/user/password."""
    return url.split("://", 1)[0] if "://" in url else url


def _sanitize_qdrant(url: str) -> str:
    """Show mode (:memory:/path:.../server) without leaking an API-protected host."""
    if url == ":memory:" or url.startswith("path:"):
        return url
    return "remote server"


@router.get("/stats", response_model=DBStatsOut, summary="Database and storage overview (admin only)")
def db_stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> DBStatsOut:
    """Aggregate counts across every table — no row content, safe to render in the UI."""
    users_by_role = dict(db.query(User.role, func.count(User.id)).group_by(User.role).all())
    cases_by_status = dict(db.query(Case.status, func.count(Case.id)).group_by(Case.status).all())

    vector_faces: int | None = None
    vector_frames: int | None = None
    try:
        from ..services.vector_store import get_vector_store
        client = get_vector_store().client
        vector_faces = client.count("face_templates", exact=True).count
        vector_frames = client.count("content_frames", exact=True).count
    except Exception:
        pass  # collections not created yet, or vector store unreachable — leave as None

    return DBStatsOut(
        database_backend=_sanitize_url(settings.database_url),
        vector_backend=_sanitize_qdrant(settings.qdrant_url),
        users_total=db.query(User).count(),
        users_by_role=users_by_role,
        originals_total=db.query(OriginalContent).count(),
        cases_total=db.query(Case).count(),
        cases_by_status=cases_by_status,
        scan_jobs_total=db.query(ScanJob).count(),
        usage_requests_total=db.query(UsageRequest).count(),
        ai_use_requests_total=db.query(AIUseRequest).count(),
        api_clients_active=db.query(ApiClient).filter(ApiClient.is_active.is_(True)).count(),
        audit_log_entries=db.query(AuditLog).count(),
        agent_runs_total=db.query(AgentRun).count(),
        agent_tasks_total=db.query(AgentTask).count(),
        vector_face_templates=vector_faces,
        vector_content_frames=vector_frames,
    )


@router.get("/api-clients", response_model=list[ApiClientListItem])
def list_api_clients(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """List all registered platform API clients (key hashes never exposed)."""
    return db.query(ApiClient).order_by(ApiClient.created_at.desc()).all()


@router.post("/api-clients", response_model=ApiClientOut, status_code=201)
def create_api_client(body: ApiClientIn, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)) -> ApiClientOut:
    """Create credentials for an AI app that will call the consent API. Store the key safely — it is shown once."""
    raw, hashed = generate_api_key()
    client = ApiClient(name=body.name, key_hash=hashed)
    db.add(client)
    db.flush()
    audit(db, admin.id, "api_client.create", "api_client", client.id, name=body.name)
    db.commit()
    return ApiClientOut(id=client.id, name=client.name, api_key=raw)


@router.delete("/api-clients/{client_id}", status_code=204)
def deactivate_api_client(client_id: str, admin: User = Depends(require_admin),
                          db: Session = Depends(get_db)) -> None:
    """Deactivate (soft-delete) a platform API client so its key stops working."""
    client = db.get(ApiClient, client_id)
    if not client:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API client not found")
    client.is_active = False
    audit(db, admin.id, "api_client.deactivate", "api_client", client.id)
    db.commit()


@router.post("/users/{user_id}/role", response_model=UserOut)
def set_role(user_id: str, role: Literal["owner", "reviewer", "admin"] = Body(..., embed=True),
             admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> User:
    """Change a user's role."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    user.role = role
    audit(db, admin.id, "user.role", "user", user.id, role=role)
    db.commit()
    return user


@router.post("/users/{user_id}/verify-identity", response_model=UserOut)
def verify_identity(user_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> User:
    """Mark a user's identity as verified (e.g. after DigiLocker / KYC provider check)."""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    user.identity_verified = True
    audit(db, admin.id, "user.verify_identity", "user", user.id)
    db.commit()
    return user
