"""
Case endpoints (owners act on their own cases; reviewers/admins on all).

GET  /api/v1/cases                          list cases (owner: own; staff: filter by status)
GET  /api/v1/cases/{id}                     case detail
GET  /api/v1/cases/{id}/evidence            annotated evidence frame (JPEG)
POST /api/v1/cases/{id}/review              STAFF: confirm or dismiss a detection
POST /api/v1/cases/{id}/override            STAFF: correct a decision the AGENT made
POST /api/v1/cases/{id}/decision            OWNER: Allow or Block
GET  /api/v1/cases/{id}/report.pdf          evidence PDF (after Block)
GET  /api/v1/cases/{id}/submission-pack     form link + steps + complaint text
POST /api/v1/cases/{id}/platform-status     submitted / removed / rejected
"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Case, CaseStatus, Role, User
from ..schemas import CaseOut, DecisionIn, PlatformStatusIn, ReviewIn, SubmissionPackOut
from ..security import get_current_user, require_staff
from ..services import case_flow
from ..services.platforms import ESCALATION_NOTE, complaint_text, get_playbook

router = APIRouter(prefix="/api/v1/cases", tags=["cases"])


def _load_case(db: Session, case_id: str, user: User) -> Case:
    """Fetch a case the user may see (owner of it, or staff); 404 otherwise."""
    case = db.get(Case, case_id)
    if not case or (user.role == Role.OWNER and case.owner_id != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    return case


@router.get("", response_model=list[CaseOut])
def list_cases(status_filter: str | None = Query(None, alias="status"), limit: int = Query(50, le=200),
               offset: int = 0, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List cases, newest first.

    Owners only ever see cases that are confirmed by a reviewer (never raw,
    unverified detections). Staff can filter, e.g. `?status=pending_review`.
    """
    q = db.query(Case)
    if user.role == Role.OWNER:
        q = q.filter(Case.owner_id == user.id,
                     Case.status.notin_([CaseStatus.PENDING_REVIEW, CaseStatus.DISMISSED]))
    if status_filter:
        q = q.filter(Case.status == status_filter)
    return q.order_by(Case.created_at.desc()).offset(offset).limit(limit).all()


@router.get("/{case_id}", response_model=CaseOut)
def get_case(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Case:
    """Return one case."""
    return _load_case(db, case_id, user)


@router.get("/{case_id}/evidence", response_class=FileResponse)
def get_evidence(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the annotated evidence frame (face box + similarity + timestamp)."""
    case = _load_case(db, case_id, user)
    if not case.evidence_frame_path or not Path(case.evidence_frame_path).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No evidence frame")
    return FileResponse(case.evidence_frame_path, media_type="image/jpeg")


@router.post("/{case_id}/review", response_model=CaseOut)
def review(case_id: str, body: ReviewIn, staff: User = Depends(require_staff), db: Session = Depends(get_db)) -> Case:
    """STAFF ONLY. Confirm a real match (owner gets an Allow/Block alert) or dismiss a false positive.

    Human review before alerting protects users from false alarms and keeps
    report accuracy high — a requirement for platform trusted-flagger status.
    """
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    case_flow.review_case(db, case, staff, body.confirm, body.note)
    return case


@router.post("/{case_id}/override", response_model=CaseOut)
def override(case_id: str, body: ReviewIn, staff: User = Depends(require_staff), db: Session = Depends(get_db)) -> Case:
    """STAFF ONLY. Correct a case the AI agent auto-resolved.

    This is also what feeds the agent's closed-loop self-tuning: every
    override here is recorded against the agent's original decision, and the
    background loop adjusts its auto-approve/auto-dismiss thresholds based on
    how often it gets corrected.
    """
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    case_flow.override_agent_review(db, case, staff, body.confirm, body.note)
    return case


@router.post("/{case_id}/decision", response_model=CaseOut)
def decide(case_id: str, body: DecisionIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)) -> Case:
    """OWNER. Allow (consent given) or Block (generate evidence + report pack).

    The mobile app calls this; email recipients use the signed /decision/{token} page instead.
    """
    case = _load_case(db, case_id, user)
    return case_flow.owner_decide(db, case, user.id, body.decision, body.note, body.signature,
                                  body.declaration_accepted)


@router.get("/{case_id}/report.pdf", response_class=FileResponse)
def get_report(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Download the evidence PDF (exists only after the owner chose Block)."""
    case = _load_case(db, case_id, user)
    if not case.report_path or not Path(case.report_path).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not generated — owner has not blocked this case")
    return FileResponse(case.report_path, media_type="application/pdf", filename=f"evidence-{case.id}.pdf")


@router.get("/{case_id}/submission-pack", response_model=SubmissionPackOut)
def submission_pack(case_id: str, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> SubmissionPackOut:
    """Everything needed to file on YouTube/Instagram: official form, steps, complaint text, PDF link."""
    case = _load_case(db, case_id, user)
    if case.status not in (CaseStatus.REPORT_READY, CaseStatus.SUBMITTED, CaseStatus.REJECTED):
        raise HTTPException(status.HTTP_409_CONFLICT, "Pack is available after the owner blocks the content")
    pb = get_playbook(case.platform, case.case_type)
    return SubmissionPackOut(
        case_id=case.id, platform=case.platform, official_form_url=pb.form_url, in_app_steps=list(pb.steps),
        complaint_text=complaint_text(case, case.owner),
        evidence_pdf_url=f"{settings.public_base_url}/api/v1/cases/{case.id}/report.pdf",
        notes=[*pb.notes, ESCALATION_NOTE],
    )


@router.post("/{case_id}/platform-status", response_model=CaseOut)
def platform_status(case_id: str, body: PlatformStatusIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> Case:
    """Record what happened on the platform (submitted → removed / rejected) + its reference ID."""
    case = _load_case(db, case_id, user)
    return case_flow.update_platform_status(db, case, user.id, body.status, body.reference)
