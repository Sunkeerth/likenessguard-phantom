"""
AI-use gate — "ask the original owner before an AI tool uses or modifies this content".

Who calls it: AI editing apps, face-swap tools, style-transfer services, AI training
pipelines — any tool that takes protected content as INPUT to an AI process.

    upload ──► watermark decode + fingerprint match ──► protected original found?
                    │ no                                       │ yes
              not_protected                     AI-use request (pending) ──► owner notified
              (proceed)                                        │
                                       owner Allow ──► approved (proceed) — callback sent
                                       owner Block ──► denied  (block)    — callback sent
                                       no answer in 72 h ──► expired = denied

Reuses an earlier answer (approvals valid 30 days per requester + app + operation)
so the same user isn't asked every time for the same AI tool.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..models import AIUseRequest, AIUseStatus, ApiClient, OriginalContent
from ..schemas import AIUseCheckOut
from ..security import create_usage_token
from .media import MediaError, _assert_public_host, sample_frames
from .notifier import send_email, send_push
from .pipeline import _content_ids_from_watermark, find_original_matches
from .signing import canonical_json, sign_manifest

log = logging.getLogger(__name__)
APPROVAL_VALID_DAYS = 30

_MESSAGES: dict[str, str] = {
    "not_protected": "No protected content found. You may proceed.",
    "hold": "This content is protected. The owner has been asked for AI use permission — do not process yet.",
    "approved": "The owner approved this AI use. You may proceed.",
    "denied": "The owner did not approve this AI use. Do not process.",
}

_OP_LABELS: dict[str, str] = {
    "modify": "AI modification",
    "style_transfer": "style transfer",
    "face_swap": "face swap",
    "inpaint": "inpainting / editing",
    "training": "AI model training",
    "generation": "AI content generation",
    "other": "AI processing",
}


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def effective_status(req: AIUseRequest) -> str:
    now = datetime.now(timezone.utc)
    if req.status in (AIUseStatus.PENDING, AIUseStatus.APPROVED) and req.expires_at and _aware(req.expires_at) < now:
        return AIUseStatus.EXPIRED
    return req.status


def _gate_word(s: str) -> str:
    return {AIUseStatus.APPROVED: "approved", AIUseStatus.PENDING: "hold"}.get(s, "denied")


def _usage_link(req: AIUseRequest) -> str:
    return f"{settings.public_base_url}/ai-use/{create_usage_token(req.id, req.owner_id)}"


def ai_use_check(db: Session, client: ApiClient, path: Path, requester_name: str,
                 operation: str, purpose: str, callback_url: str | None) -> AIUseCheckOut:
    """Decide whether an AI tool may use/modify the content; notify owners as needed."""
    if callback_url:
        try:
            _assert_public_host(callback_url)
        except MediaError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"callback_url: {e}")

    frames = sample_frames(path, settings.frames_per_video)
    marked = _content_ids_from_watermark(db, [f for _, f in frames])
    matches = find_original_matches(db, frames, marked)
    if not matches:
        return AIUseCheckOut(decision="not_protected", message=_MESSAGES["not_protected"])

    answers: list[tuple[str, AIUseRequest]] = []
    now = datetime.now(timezone.utc)
    for m in matches:
        c: OriginalContent = m.content
        prev = (db.query(AIUseRequest)
                .filter_by(original_content_id=c.id, client_id=client.id,
                           requester_name=requester_name, operation=operation)
                .order_by(AIUseRequest.created_at.desc()).first())
        if prev and effective_status(prev) in (AIUseStatus.APPROVED, AIUseStatus.DENIED, AIUseStatus.PENDING):
            answers.append((_gate_word(effective_status(prev)), prev))
            continue

        detected = "+".join(x for x, ok in (("watermark", c.id in marked), ("fingerprint", m.via_fingerprint)) if ok)
        req = AIUseRequest(
            original_content_id=c.id,
            owner_id=c.owner_id,
            client_id=client.id,
            requester_name=requester_name,
            operation=operation,
            purpose=purpose,
            detected_by=detected,
            callback_url=callback_url,
            expires_at=now + timedelta(hours=settings.usage_request_hours),
        )
        db.add(req)
        db.flush()
        audit(db, f"client:{client.id}", "ai_use.requested", "ai_use", req.id,
              original=c.id, requester=requester_name, operation=operation)
        db.commit()
        notify_owner_of_ai_use(req, client.name)
        answers.append(("hold", req))

    for word in ("denied", "hold", "approved"):
        hit = next((r for w, r in answers if w == word), None)
        if hit:
            return AIUseCheckOut(decision=word, ai_use_request_id=hit.id,
                                 detected_by=hit.detected_by, message=_MESSAGES[word])
    raise RuntimeError("unreachable")


def notify_owner_of_ai_use(req: AIUseRequest, client_name: str) -> str:
    """Email + push the owner: an AI tool wants to use your protected content."""
    owner = req.owner
    link = _usage_link(req)
    op_label = _OP_LABELS.get(req.operation, "AI processing")
    body = (
        f"Hi {owner.full_name},\n\n"
        f"An AI tool ({client_name}) is requesting {op_label} of your protected content "
        f"\"{req.original.title}\" on behalf of user \"{req.requester_name}\".\n\n"
        f"What they want to do:\n{req.purpose}\n\n"
        f"⚠️  Your original content is ON HOLD and CANNOT be used by this AI tool "
        f"until you decide.\n\n"
        f"ALLOW or BLOCK here (expires in {settings.usage_request_hours}h — "
        f"no answer means BLOCKED automatically):\n{link}\n\n"
        f"— {settings.app_name}\n\n"
        f"Note: Blocking means the AI tool will be prevented from processing your content. "
        f"Allowing grants permission for this specific use only (valid 30 days)."
    )
    send_email(owner.email, f"AI tool requesting permission to use your content: {req.original.title}", body)
    send_push(owner, "AI tool wants to use your content",
              f"{client_name} · {op_label} · tap to Allow or Block",
              {"ai_use_request_id": req.id})
    return link


def decide_ai_use(db: Session, req: AIUseRequest, owner_id: str, approve: bool,
                  note: str | None) -> AIUseRequest:
    """Owner approves or blocks the AI use request. Notifies the AI app via callback."""
    if req.owner_id != owner_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the content owner can decide")
    if effective_status(req) != AIUseStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Request already {effective_status(req)}")
    now = datetime.now(timezone.utc)
    req.status = AIUseStatus.APPROVED if approve else AIUseStatus.DENIED
    req.decided_at, req.owner_note = now, note
    req.expires_at = now + timedelta(days=APPROVAL_VALID_DAYS) if approve else None
    audit(db, owner_id, "ai_use.decision", "ai_use", req.id, approve=approve)
    db.commit()
    _send_callback(req)
    return req


def _send_callback(req: AIUseRequest) -> None:
    """POST the decision to the AI app's callback URL, Ed25519-signed."""
    if not req.callback_url:
        return
    body = {"ai_use_request_id": req.id, "decision": _gate_word(effective_status(req)),
            "decided_at": req.decided_at.isoformat() if req.decided_at else None}
    try:
        _assert_public_host(req.callback_url)
        httpx.post(req.callback_url, content=canonical_json(body), timeout=10,
                   headers={"Content-Type": "application/json",
                            "X-LikenessGuard-Signature": sign_manifest(body)})
    except (httpx.HTTPError, MediaError):
        log.exception("callback failed for ai_use request %s", req.id)
