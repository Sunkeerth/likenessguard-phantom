"""
Public Allow/Block form, reached from the email/push link (no login needed —
the signed token proves the visitor is the case owner).

GET  /decision/{token}               show the case + Allow/Block form
POST /decision/{token}               submit the decision (HTML form post)
GET  /decision/{token}/evidence      evidence frame for the page
GET  /decision/{token}/report.pdf    evidence PDF after blocking
"""
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Case, CaseStatus
from ..security import read_decision_token
from ..services import case_flow
from ..services.platforms import complaint_text, get_playbook

router = APIRouter(tags=["decision form"], include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


def _case_from_token(db: Session, token: str) -> Case:
    """Validate the signed link and load its case."""
    case_id, owner_id = read_decision_token(token)
    case = db.get(Case, case_id)
    if not case or case.owner_id != owner_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    return case


def _render(request: Request, case: Case, token: str, error: str | None = None, code: int = 200) -> HTMLResponse:
    """Render the decision page for the case's current state."""
    pb = get_playbook(case.platform, case.case_type)
    return templates.TemplateResponse(request, "decision.html", {
        "app_name": settings.app_name, "case": case, "token": token, "error": error,
        "owner": case.owner, "playbook": pb,
        "complaint": complaint_text(case, case.owner) if case.status == CaseStatus.REPORT_READY else None,
    }, status_code=code)


@router.get("/decision/{token}", response_class=HTMLResponse)
def decision_form(request: Request, token: str, db: Session = Depends(get_db)) -> HTMLResponse:
    """Show what was found and the Allow / Block choice."""
    return _render(request, _case_from_token(db, token), token)


@router.post("/decision/{token}", response_class=HTMLResponse)
def decision_submit(request: Request, token: str, decision: str = Form(..., pattern="^(allow|block)$"),
                    note: str | None = Form(None), signature: str | None = Form(None),
                    declaration: str | None = Form(None), db: Session = Depends(get_db)) -> HTMLResponse:
    """Apply the owner's choice and show the outcome (with the report pack for Block)."""
    case = _case_from_token(db, token)
    try:
        case_flow.owner_decide(db, case, case.owner_id, decision, note, signature, declaration == "on")
    except HTTPException as e:
        db.rollback()
        db.refresh(case)
        return _render(request, case, token, error=e.detail, code=e.status_code)
    return _render(request, case, token)


@router.get("/decision/{token}/evidence")
def decision_evidence(token: str, db: Session = Depends(get_db)) -> FileResponse:
    """Evidence frame image for the decision page."""
    case = _case_from_token(db, token)
    if not case.evidence_frame_path or not Path(case.evidence_frame_path).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return FileResponse(case.evidence_frame_path, media_type="image/jpeg")


@router.get("/decision/{token}/report.pdf")
def decision_report(token: str, db: Session = Depends(get_db)) -> FileResponse:
    """Evidence PDF download for the owner after blocking."""
    case = _case_from_token(db, token)
    if not case.report_path or not Path(case.report_path).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return FileResponse(case.report_path, media_type="application/pdf", filename=f"evidence-{case.id}.pdf")
