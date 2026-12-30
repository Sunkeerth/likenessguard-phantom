"""
AI-use gate — blocks AI tools from using or modifying protected original content
until the content owner explicitly approves.

AI tool side (X-API-Key):
  POST /api/v1/ai-gate/check              upload → not_protected | hold | approved | denied
  GET  /api/v1/ai-gate/status/{id}        poll a pending request

Owner side (JWT):
  GET  /api/v1/ai-use-requests            see who wants to use my content in AI
  POST /api/v1/ai-use-requests/{id}/decision   Allow / Block
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import AIUseRequest, AIUseStatus, ApiClient, User
from ..schemas import AIUseCheckOut, AIUseDecisionIn, AIUseRequestOut
from ..security import get_api_client, get_current_user
from ..services.ai_use_flow import (
    _gate_word, decide_ai_use, effective_status, ai_use_check,
    _MESSAGES,
)
from ..services.media import MediaError
from .protect import save_upload

router = APIRouter(tags=["AI-use gate"])


@router.post("/api/v1/ai-gate/check", response_model=AIUseCheckOut)
async def check_ai_use(
    file: UploadFile = File(..., description="The content the AI tool wants to use or modify"),
    requester_name: str = Form(..., max_length=200, description="End-user of the AI tool"),
    operation: str = Form(
        "modify",
        pattern="^(modify|style_transfer|face_swap|inpaint|training|generation|other)$",
        description="What the AI tool intends to do",
    ),
    purpose: str = Form(..., max_length=2000, description="Detailed description of the intended AI use"),
    callback_url: str | None = Form(None, description="HTTPS URL to receive the owner's decision"),
    client: ApiClient = Depends(get_api_client),
    db: Session = Depends(get_db),
) -> AIUseCheckOut:
    """AI TOOL — call this BEFORE using or modifying any content.

    If the content contains a protected original (found by invisible watermark or
    fingerprint), the owner is notified and the answer is `hold`. Do NOT proceed
    with AI processing until you receive `approved`.

    Decisions:
      not_protected → no protected content found; proceed normally
      hold          → owner notified; DO NOT process, poll /ai-gate/status/{id}
      approved      → owner allowed this AI use; proceed
      denied        → owner refused or timeout; DO NOT process
    """
    tmp = await save_upload(file)
    try:
        return ai_use_check(db, client, tmp, requester_name.strip(), operation, purpose, callback_url)
    except MediaError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    finally:
        tmp.unlink(missing_ok=True)


@router.get("/api/v1/ai-gate/status/{request_id}", response_model=AIUseCheckOut)
def ai_use_status(
    request_id: str,
    client: ApiClient = Depends(get_api_client),
    db: Session = Depends(get_db),
) -> AIUseCheckOut:
    """AI TOOL — poll a pending request until it becomes approved or denied."""
    req = db.get(AIUseRequest, request_id)
    if not req or req.client_id != client.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    word = _gate_word(effective_status(req))
    return AIUseCheckOut(
        decision=word,
        ai_use_request_id=req.id,
        detected_by=req.detected_by,
        message=_MESSAGES[word],
    )


def _owned(db: Session, request_id: str, user: User) -> AIUseRequest:
    req = db.get(AIUseRequest, request_id)
    if not req or req.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return req


@router.get("/api/v1/ai-use-requests", response_model=list[AIUseRequestOut])
def list_ai_use_requests(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """OWNER — see every AI tool that has requested to use your protected content, newest first."""
    rows = (db.query(AIUseRequest)
            .filter_by(owner_id=user.id)
            .order_by(AIUseRequest.created_at.desc())
            .all())
    out = []
    for r in rows:
        item = AIUseRequestOut.model_validate(r)
        item.status = effective_status(r)
        out.append(item)
    return out


@router.post("/api/v1/ai-use-requests/{request_id}/decision", response_model=AIUseRequestOut)
def decide(
    request_id: str,
    body: AIUseDecisionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIUseRequest:
    """OWNER — Allow (the AI tool may proceed) or Block (it must not)."""
    return decide_ai_use(db, _owned(db, request_id, user), user.id, body.approve, body.note)
