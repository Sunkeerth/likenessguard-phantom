"""
Consent API — stops misuse *before* it happens.

AI generator apps (face-swap, avatar, video tools) call this before creating
content from a photo. If the face belongs to an enrolled person, the person is
asked for permission; generation should proceed only when `decision=approved`.

AI-app side (X-API-Key header):
  POST /api/v1/consent/check              image + requester + purpose → decision
  GET  /api/v1/consent/status/{id}        poll a pending request

Owner side (JWT):
  GET  /api/v1/consent/requests           my incoming requests
  POST /api/v1/consent/requests/{id}/decision   approve / deny

Privacy: the AI app never learns WHO the person is — only the decision.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from ..audit import audit
from ..config import settings
from ..database import get_db
from ..models import ApiClient, ConsentRequest, ConsentStatus, User
from ..schemas import ConsentCheckOut, ConsentDecisionIn, ConsentRequestOut
from ..security import get_api_client, get_current_user
from ..services.face_engine import get_face_engine
from ..services.media import MediaError, decode_image_bytes
from ..services.notifier import notify_owner_of_consent_request
from ..services.vector_store import get_vector_store

router = APIRouter(prefix="/api/v1/consent", tags=["consent (AI apps)"])
CONSENT_VALID_DAYS = 30
PENDING_EXPIRY_HOURS = 72


def _aware(dt: datetime | None) -> datetime | None:
    """Treat naive datetimes (SQLite) as UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def _latest_request(db: Session, owner_id: str, client: ApiClient, requester: str) -> ConsentRequest | None:
    """Most recent request from this app + end-user for this owner."""
    return (db.query(ConsentRequest)
            .filter_by(owner_id=owner_id, client_id=client.id, requester_name=requester)
            .order_by(ConsentRequest.created_at.desc()).first())


@router.post("/check", response_model=ConsentCheckOut)
async def check(image: UploadFile = File(..., description="Source photo the AI app wants to use"),
                requester_name: str = Form(..., max_length=200, description="End-user of the AI app"),
                purpose: str = Form(..., max_length=2000, description="What will be generated and why"),
                client: ApiClient = Depends(get_api_client), db: Session = Depends(get_db)) -> ConsentCheckOut:
    """Ask whether content may be generated from this face.

    Responses:
      not_registered → nobody enrolled matches; app follows its own policy
      approved       → the person consented (valid 30 days)
      pending        → person notified; poll /status/{id} — DO NOT generate yet
      denied         → person refused; DO NOT generate
    """
    try:
        faces = get_face_engine().detect(decode_image_bytes(await image.read()))
    except MediaError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))

    store = get_vector_store()
    owners = {m[0].user_id for f in faces if (m := store.search(f.embedding, settings.face_match_threshold, 1))}
    if not owners:
        return ConsentCheckOut(registered_person=False, decision="not_registered",
                               message="No enrolled person matched")

    now = datetime.now(timezone.utc)
    results: list[tuple[str, ConsentRequest]] = []
    for owner_id in owners:
        req = _latest_request(db, owner_id, client, requester_name)
        if req and req.status == ConsentStatus.APPROVED and _aware(req.expires_at) > now:
            results.append(("approved", req))
        elif req and req.status == ConsentStatus.DENIED:
            results.append(("denied", req))
        elif req and req.status == ConsentStatus.PENDING and _aware(req.expires_at) > now:
            results.append(("pending", req))
        else:
            req = ConsentRequest(owner_id=owner_id, client_id=client.id, requester_name=requester_name,
                                 purpose=purpose, expires_at=now + timedelta(hours=PENDING_EXPIRY_HOURS))
            db.add(req)
            db.flush()
            audit(db, f"client:{client.id}", "consent.requested", "consent", req.id)
            notify_owner_of_consent_request(db.get(User, owner_id), req, client.name)
            results.append(("pending", req))
    db.commit()

    # Most restrictive answer wins when several enrolled people are in the photo.
    for verdict in ("denied", "pending", "approved"):
        hit = next((r for v, r in results if v == verdict), None)
        if hit:
            msg = {"denied": "The person refused permission. Do not generate.",
                   "pending": "Permission requested from the person. Do not generate yet.",
                   "approved": "Permission granted."}[verdict]
            return ConsentCheckOut(registered_person=True, decision=verdict, consent_request_id=hit.id, message=msg)
    raise HTTPException(500, "Unreachable")


@router.get("/status/{request_id}", response_model=ConsentCheckOut)
def consent_status(request_id: str, client: ApiClient = Depends(get_api_client),
                   db: Session = Depends(get_db)) -> ConsentCheckOut:
    """AI app polls a request it created."""
    req = db.get(ConsentRequest, request_id)
    if not req or req.client_id != client.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    expired = req.status == ConsentStatus.PENDING and _aware(req.expires_at) < datetime.now(timezone.utc)
    decision = {"approved": "approved", "denied": "denied"}.get(req.status, "pending")
    if expired or req.status == ConsentStatus.EXPIRED:
        decision = "denied"
    return ConsentCheckOut(registered_person=True, decision=decision, consent_request_id=req.id,
                           message="Expired without answer" if expired else f"Status: {req.status}")


@router.get("/requests", response_model=list[ConsentRequestOut])
def my_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """OWNER: list permission requests from AI apps, newest first."""
    return db.query(ConsentRequest).filter_by(owner_id=user.id).order_by(ConsentRequest.created_at.desc()).all()


@router.post("/requests/{request_id}/decision", response_model=ConsentRequestOut)
def decide_request(request_id: str, body: ConsentDecisionIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> ConsentRequest:
    """OWNER: approve (valid 30 days) or deny an AI app's request."""
    req = db.get(ConsentRequest, request_id)
    if not req or req.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    if req.status != ConsentStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Request already {req.status}")
    now = datetime.now(timezone.utc)
    req.status = ConsentStatus.APPROVED if body.approve else ConsentStatus.DENIED
    req.decided_at = now
    req.expires_at = now + timedelta(days=CONSENT_VALID_DAYS) if body.approve else None
    audit(db, user.id, "consent.decision", "consent", req.id, approve=body.approve)
    db.commit()
    return req
