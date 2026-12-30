"""
Publish gate — "ask the original owner before this upload goes live".

Who calls it: a social platform's upload pipeline, or an AI editing app
before it lets a user export/post. (This is the integration you pitch to
Instagram, YouTube and AI tool makers — enforcement happens wherever the
gate is called.)

    upload ──► watermark decode + fingerprint match ──► protected original found?
                    │ no                                       │ yes
              not_protected                     usage request (pending) ──► owner notified
              (publish)                                       │
                                        owner Allow ──► approved (publish)  — callback sent
                                        owner Block ──► denied  (reject)    — callback sent
                                        no answer in 72 h ──► expired = denied

Repeat checks for the same uploader + same original reuse the owner's
earlier answer (approvals last 30 days), so owners aren't spammed.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..models import ApiClient, UsageRequest, UsageStatus
from ..schemas import GateCheckOut
from ..security import create_usage_token
from .media import MediaError, _assert_public_host, sample_frames, storage_path
from .notifier import send_email, send_push
from .pipeline import _content_ids_from_watermark, find_original_matches
from .signing import canonical_json, sign_manifest
from .tamper import comparison_image

log = logging.getLogger(__name__)
APPROVAL_VALID_DAYS = 30
_MESSAGES = {
    "not_protected": "No protected content found. You may publish.",
    "hold": "This upload contains someone's protected content. The owner has been asked — do not publish yet.",
    "approved": "The owner approved this use. You may publish.",
    "denied": "The owner did not approve this use. Do not publish.",
}


def _aware(dt: datetime | None) -> datetime | None:
    """Treat naive datetimes (SQLite) as UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def effective_status(req: UsageRequest) -> str:
    """Status after applying expiry (pending past its deadline = expired; old approvals lapse)."""
    now = datetime.now(timezone.utc)
    if req.status in (UsageStatus.PENDING, UsageStatus.APPROVED) and req.expires_at and _aware(req.expires_at) < now:
        return UsageStatus.EXPIRED
    return req.status


def _gate_word(s: str) -> str:
    """Map a usage status to the gate's answer."""
    return {UsageStatus.APPROVED: "approved", UsageStatus.PENDING: "hold"}.get(s, "denied")


def usage_link(req: UsageRequest) -> str:
    """Signed Allow/Block link for the owner."""
    return f"{settings.public_base_url}/usage/{create_usage_token(req.id, req.owner_id)}"


def gate_check(db: Session, client: ApiClient, path: Path, uploader_handle: str, platform: str,
               intended_use: str, callback_url: str | None) -> GateCheckOut:
    """Decide whether an upload may go live; create usage requests and notify owners as needed."""
    if callback_url:
        try:
            _assert_public_host(callback_url)
        except MediaError as e:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"callback_url: {e}")
    frames = sample_frames(path, settings.frames_per_video)
    marked = _content_ids_from_watermark(db, [f for _, f in frames])
    matches = find_original_matches(db, frames, marked)
    if not matches:
        return GateCheckOut(decision="not_protected", message=_MESSAGES["not_protected"])

    answers: list[tuple[str, UsageRequest]] = []
    now = datetime.now(timezone.utc)
    for m in matches:
        c = m.content
        prev = (db.query(UsageRequest)
                .filter_by(original_content_id=c.id, client_id=client.id, uploader_handle=uploader_handle)
                .order_by(UsageRequest.created_at.desc()).first())
        if prev and effective_status(prev) in (UsageStatus.APPROVED, UsageStatus.DENIED, UsageStatus.PENDING):
            answers.append((_gate_word(effective_status(prev)), prev))
            continue

        detected = "+".join(x for x, ok in (("watermark", c.id in marked), ("fingerprint", m.via_fingerprint)) if ok)
        ratio = m.edit.changed_ratio if m.edit else None
        req = UsageRequest(original_content_id=c.id, owner_id=c.owner_id, client_id=client.id,
                           uploader_handle=uploader_handle, platform=platform, intended_use=intended_use,
                           detected_by=detected, modified_ratio=round(ratio, 4) if ratio is not None else None,
                           is_modified=(ratio >= settings.edit_min_ratio) if ratio is not None else None,
                           callback_url=callback_url,
                           expires_at=now + timedelta(hours=settings.usage_request_hours))
        db.add(req)
        db.flush()
        if m.edit is not None:
            p = storage_path("usage", req.id, "comparison.jpg")
            cv2.imwrite(str(p), comparison_image(m.keyframe, m.edit), [cv2.IMWRITE_JPEG_QUALITY, 90])
            req.comparison_path = str(p)
        audit(db, f"client:{client.id}", "usage.requested", "usage", req.id, original=c.id,
              uploader=uploader_handle, detected_by=detected, modified_ratio=req.modified_ratio)
        db.commit()
        notify_owner_of_usage(req, client.name)
        answers.append(("hold", req))

    # Most restrictive answer wins when the upload contains several owners' content.
    for word in ("denied", "hold", "approved"):
        hit = next((r for w, r in answers if w == word), None)
        if hit:
            return GateCheckOut(decision=word, usage_request_id=hit.id, detected_by=hit.detected_by,
                                is_modified=hit.is_modified, modified_ratio=hit.modified_ratio,
                                message=_MESSAGES[word])
    raise RuntimeError("unreachable")


def notify_owner_of_usage(req: UsageRequest, client_name: str) -> str:
    """Email + push the owner: someone wants to post your content. Returns the Allow/Block link."""
    owner, link = req.owner, usage_link(req)
    change = (f"It has been MODIFIED — about {req.modified_ratio:.0%} of the frame changed (possible AI edits).\n"
              if req.is_modified else "It appears unmodified.\n" if req.is_modified is False else "")
    body = (
        f"Hi {owner.full_name},\n\n{req.uploader_handle} is trying to post your protected content "
        f"\"{req.original.title}\" on {req.platform} (via {client_name}).\n{change}"
        f"Their stated use: {req.intended_use}\n\nThe upload is ON HOLD until you decide.\n"
        f"ALLOW or BLOCK here (expires in {settings.usage_request_hours}h — no answer means blocked):\n{link}\n\n"
        f"— {settings.app_name}"
    )
    send_email(owner.email, "Permission needed: someone wants to post your content", body)
    send_push(owner, "Someone wants to post your content", f"{req.uploader_handle} · tap to Allow or Block",
              {"usage_request_id": req.id})
    return link


def decide_usage(db: Session, req: UsageRequest, owner_id: str, approve: bool, note: str | None) -> UsageRequest:
    """Owner approves or blocks. Notifies the platform via its callback."""
    if req.owner_id != owner_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the content owner can decide")
    if effective_status(req) != UsageStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Request already {effective_status(req)}")
    now = datetime.now(timezone.utc)
    req.status = UsageStatus.APPROVED if approve else UsageStatus.DENIED
    req.decided_at, req.owner_note = now, note
    req.expires_at = now + timedelta(days=APPROVAL_VALID_DAYS) if approve else None
    audit(db, owner_id, "usage.decision", "usage", req.id, approve=approve)
    db.commit()
    send_callback(req)
    return req


def send_callback(req: UsageRequest) -> None:
    """POST the decision to the platform's callback URL, signed so the platform can trust it.

    Header X-LikenessGuard-Signature = Ed25519 signature (base64) over the
    canonical JSON body; verify with /.well-known/likenessguard-signing-key.pem.
    """
    if not req.callback_url:
        return
    body = {"usage_request_id": req.id, "decision": _gate_word(effective_status(req)),
            "decided_at": req.decided_at.isoformat() if req.decided_at else None}
    try:
        _assert_public_host(req.callback_url)
        httpx.post(req.callback_url, content=canonical_json(body), timeout=10,
                   headers={"Content-Type": "application/json", "X-LikenessGuard-Signature": sign_manifest(body)})
    except (httpx.HTTPError, MediaError):
        log.exception("callback failed for usage request %s", req.id)  # platform can still poll /gate/status
