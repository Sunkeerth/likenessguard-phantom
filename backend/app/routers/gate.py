"""
Publish gate + owner consent for re-use of protected content.

Platforms / AI apps (X-API-Key):
  POST /api/v1/gate/check              upload to be published → not_protected | hold | approved | denied
  GET  /api/v1/gate/status/{id}        poll a held upload

Owner (JWT, mobile app):
  GET  /api/v1/usage-requests                       who wants to post my content
  GET  /api/v1/usage-requests/{id}/comparison       original vs. their version (edits in red)
  POST /api/v1/usage-requests/{id}/decision         Allow / Block

Owner (signed email link, no login):
  GET/POST /usage/{token}                           Allow / Block page
  GET      /usage/{token}/comparison
"""
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import ApiClient, UsageRequest, User
from ..schemas import GateCheckOut, UsageDecisionIn, UsageRequestOut
from ..security import get_api_client, get_current_user, read_usage_token
from ..services.media import MediaError
from ..services.usage_flow import _MESSAGES, _gate_word, decide_usage, effective_status, gate_check
from .protect import save_upload

router = APIRouter(tags=["publish gate"])
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))


@router.post("/api/v1/gate/check", response_model=GateCheckOut)
async def check(file: UploadFile = File(..., description="The photo/video about to be published"),
                uploader_handle: str = Form(..., max_length=200, description="Account trying to post it"),
                platform: str = Form("other", pattern="^(youtube|instagram|other)$"),
                intended_use: str = Form("repost", max_length=2000, description="Caption / what they want to do"),
                callback_url: str | None = Form(None, description="HTTPS URL to receive the owner's decision"),
                client: ApiClient = Depends(get_api_client), db: Session = Depends(get_db)) -> GateCheckOut:
    """PLATFORM / AI APP. Call before publishing or exporting any upload.

    If the upload contains a protected original (found by invisible watermark
    or fingerprint — including AI-edited copies), the owner is asked and the
    answer is `hold`. Publish only on `approved` or `not_protected`.
    """
    tmp = await save_upload(file)
    try:
        return gate_check(db, client, tmp, uploader_handle.strip(), platform, intended_use, callback_url)
    except MediaError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    finally:
        tmp.unlink(missing_ok=True)


@router.get("/api/v1/gate/status/{request_id}", response_model=GateCheckOut)
def gate_status(request_id: str, client: ApiClient = Depends(get_api_client),
                db: Session = Depends(get_db)) -> GateCheckOut:
    """PLATFORM / AI APP. Poll a held upload until it becomes approved or denied."""
    req = db.get(UsageRequest, request_id)
    if not req or req.client_id != client.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    word = _gate_word(effective_status(req))
    return GateCheckOut(decision=word, usage_request_id=req.id, detected_by=req.detected_by,
                        is_modified=req.is_modified, modified_ratio=req.modified_ratio, message=_MESSAGES[word])


def _owned(db: Session, request_id: str, user: User) -> UsageRequest:
    """Load a usage request belonging to `user`, else 404."""
    req = db.get(UsageRequest, request_id)
    if not req or req.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return req


@router.get("/api/v1/usage-requests", response_model=list[UsageRequestOut])
def list_usage_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """OWNER. Everyone who tried to post my protected content, newest first (status includes expiry)."""
    rows = db.query(UsageRequest).filter_by(owner_id=user.id).order_by(UsageRequest.created_at.desc()).all()
    out = []
    for r in rows:
        item = UsageRequestOut.model_validate(r)
        item.status = effective_status(r)
        out.append(item)
    return out


@router.get("/api/v1/usage-requests/{request_id}/comparison", response_class=FileResponse)
def comparison(request_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """OWNER. Side-by-side: my original | their upload | what they changed."""
    req = _owned(db, request_id, user)
    if not req.comparison_path or not Path(req.comparison_path).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No comparison image")
    return FileResponse(req.comparison_path, media_type="image/jpeg")


@router.post("/api/v1/usage-requests/{request_id}/decision", response_model=UsageRequestOut)
def decide(request_id: str, body: UsageDecisionIn, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)) -> UsageRequest:
    """OWNER. Allow (the upload may go live) or Block (it must not)."""
    return decide_usage(db, _owned(db, request_id, user), user.id, body.approve, body.note)


# ---- Signed-link page --------------------------------------------------------
def _from_token(db: Session, token: str) -> UsageRequest:
    """Validate the signed link and load its request."""
    req_id, owner_id = read_usage_token(token)
    req = db.get(UsageRequest, req_id)
    if not req or req.owner_id != owner_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return req


def _render(request: Request, req: UsageRequest, token: str, error: str | None = None, code: int = 200):
    """Render the usage decision page."""
    return templates.TemplateResponse(request, "usage.html", {
        "app_name": settings.app_name, "req": req, "token": token, "error": error,
        "status": effective_status(req)}, status_code=code)


@router.get("/usage/{token}", response_class=HTMLResponse, include_in_schema=False)
def usage_page(request: Request, token: str, db: Session = Depends(get_db)):
    """Owner sees who wants to post their content, and how it was changed."""
    return _render(request, _from_token(db, token), token)


@router.post("/usage/{token}", response_class=HTMLResponse, include_in_schema=False)
def usage_submit(request: Request, token: str, decision: str = Form(..., pattern="^(allow|block)$"),
                 note: str | None = Form(None), db: Session = Depends(get_db)):
    """Apply the owner's Allow/Block from the page."""
    req = _from_token(db, token)
    try:
        decide_usage(db, req, req.owner_id, decision == "allow", note)
    except HTTPException as e:
        db.rollback()
        db.refresh(req)
        return _render(request, req, token, error=e.detail, code=e.status_code)
    return _render(request, req, token)


@router.get("/usage/{token}/comparison", include_in_schema=False)
def usage_comparison(token: str, db: Session = Depends(get_db)):
    """Comparison image for the page."""
    req = _from_token(db, token)
    if not req.comparison_path or not Path(req.comparison_path).exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return FileResponse(req.comparison_path, media_type="image/jpeg")
