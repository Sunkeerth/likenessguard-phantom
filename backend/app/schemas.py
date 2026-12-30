"""
Pydantic request/response schemas. These define the public API contract and
appear automatically in the OpenAPI docs at /docs.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl


class ORMModel(BaseModel):
    """Base schema that can be built directly from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


# ---- Auth ------------------------------------------------------------------
class RegisterIn(BaseModel):
    """Body for POST /auth/register."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class TokenOut(BaseModel):
    """JWT returned after login/registration."""

    access_token: str
    token_type: str = "bearer"


class UserOut(ORMModel):
    """Public view of a user."""

    id: str
    email: EmailStr
    full_name: str
    role: str
    identity_verified: bool
    is_enrolled: bool
    created_at: datetime


class PushTokenIn(BaseModel):
    """Body for PUT /auth/me/push-token (mobile app registers its FCM/APNs token)."""

    push_token: str = Field(max_length=500)


# ---- Enrollment ------------------------------------------------------------
class EnrollOut(BaseModel):
    """Result of enrolling face photos."""

    accepted: int
    rejected: list[str]  # reason per rejected photo
    total_templates: int


# ---- Scanning --------------------------------------------------------------
Platform = Literal["youtube", "instagram", "other"]


class ScanUrlIn(BaseModel):
    """Body for POST /scans/url — a direct media URL (mp4/jpg/png) plus the public post link."""

    media_url: HttpUrl
    content_url: HttpUrl | None = None
    platform: Platform = "other"


class ScanYouTubeIn(BaseModel):
    """Body for POST /scans/youtube — scans thumbnails via the official YouTube Data API."""

    video_url: HttpUrl


class ScanJobOut(ORMModel):
    """Status of a scan job."""

    id: str
    source_type: str
    platform: str
    content_url: str | None
    status: str
    error: str | None
    faces_found: int
    cases_opened: int
    created_at: datetime
    finished_at: datetime | None


# ---- Original content --------------------------------------------------------
class OriginalOut(ORMModel):
    """A registered original video/image."""

    id: str
    title: str
    original_url: str | None
    media_type: str
    file_sha256: str
    frames_indexed: int
    duration_s: float
    created_at: datetime
    protected: bool


# ---- Cases -----------------------------------------------------------------
class CaseOut(ORMModel):
    """Full view of a case.

    case_type "likeness": your face was found (similarity = face match).
    case_type "content_reuse": your original was re-posted (similarity = fingerprint
    match; modified_ratio = share of the frame that was changed; is_modified =
    edited vs. plain re-upload).
    """

    id: str
    case_type: str
    owner_id: str
    platform: str
    content_url: str | None
    original_content_id: str | None
    modified_ratio: float | None
    is_modified: bool | None
    similarity: float
    matched_frames: int
    deepfake_score: float | None
    status: str
    review_note: str | None
    owner_decision: str | None
    owner_note: str | None
    platform_reference: str | None
    created_at: datetime
    updated_at: datetime


class ReviewIn(BaseModel):
    """Body for POST /cases/{id}/review (reviewer confirms or dismisses)."""

    confirm: bool
    note: str | None = Field(default=None, max_length=2000)


class DecisionIn(BaseModel):
    """Body for POST /cases/{id}/decision — the owner's Allow / Block answer."""

    decision: Literal["allow", "block"]
    note: str | None = Field(default=None, max_length=2000)
    # Required for block: owner types their full legal name as an e-signature,
    # and confirms the declaration (both platforms require the person themself to complain).
    signature: str | None = Field(default=None, max_length=200)
    declaration_accepted: bool = False


class PlatformStatusIn(BaseModel):
    """Body for POST /cases/{id}/platform-status — track what the platform did."""

    status: Literal["submitted", "removed", "rejected"]
    reference: str | None = Field(default=None, max_length=200)


class SubmissionPackOut(BaseModel):
    """Everything the owner needs to file the official complaint in one tap."""

    case_id: str
    platform: str
    official_form_url: str
    in_app_steps: list[str]
    complaint_text: str
    evidence_pdf_url: str
    notes: list[str]


# ---- Consent API (for AI generator apps) -----------------------------------
class ConsentCheckOut(BaseModel):
    """Answer to 'may I generate content of the person in this image?'."""

    registered_person: bool
    decision: Literal["not_registered", "approved", "pending", "denied"]
    consent_request_id: str | None = None
    message: str


class ConsentRequestOut(ORMModel):
    """A consent request as seen by the owner."""

    id: str
    requester_name: str
    purpose: str
    status: str
    created_at: datetime
    decided_at: datetime | None


class ConsentDecisionIn(BaseModel):
    """Owner approves or denies an AI app's request."""

    approve: bool


class ApiClientIn(BaseModel):
    """Admin creates an API client for an AI app partner."""

    name: str = Field(min_length=2, max_length=200)


class ApiClientOut(BaseModel):
    """Returned once on creation — the raw API key is never shown again."""

    id: str
    name: str
    api_key: str


class ApiClientListItem(BaseModel):
    """Safe representation for listing — no key hash exposed."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    is_active: bool
    created_at: datetime


# ---- Protection ------------------------------------------------------------
class CertificateOut(BaseModel):
    """Signed ownership certificate: verify `signature` over `manifest` with the public key."""

    manifest: dict
    signature: str


class ProtectOut(BaseModel):
    """Result of protecting a photo/video."""

    id: str
    title: str
    media_type: str
    mark_id: int
    cloaked: bool
    download_url: str
    certificate: CertificateOut


class VerifyOut(BaseModel):
    """Public verification result."""

    protected: bool
    found_by: str | None = None  # watermark | fingerprint
    signature_valid: bool | None = None
    certificate: CertificateOut | None = None
    message: str


# ---- Publish gate ------------------------------------------------------------
GateDecision = Literal["not_protected", "hold", "approved", "denied"]


class GateCheckOut(BaseModel):
    """Answer to a platform/AI app: may this upload go live?

    not_protected → no protected content found; publish normally
    hold          → owner has been asked; DO NOT publish yet, poll /gate/status or wait for callback
    approved      → owner allowed it; publish
    denied        → owner refused (or didn't answer in time); DO NOT publish
    """

    decision: GateDecision
    usage_request_id: str | None = None
    detected_by: str | None = None
    is_modified: bool | None = None
    modified_ratio: float | None = None
    message: str


class UsageRequestOut(ORMModel):
    """A usage request as the owner sees it."""

    id: str
    original_content_id: str
    uploader_handle: str
    platform: str
    intended_use: str
    detected_by: str
    is_modified: bool | None
    modified_ratio: float | None
    status: str
    owner_note: str | None
    expires_at: datetime | None
    decided_at: datetime | None
    created_at: datetime


class UsageDecisionIn(BaseModel):
    """Owner's answer to a usage request."""

    approve: bool
    note: str | None = Field(default=None, max_length=2000)


# ---- AI-use gate (AI tools must ask before using/modifying protected content) ----
AIUseDecision = Literal["not_protected", "hold", "approved", "denied"]
AIOperation = Literal["modify", "style_transfer", "face_swap", "inpaint", "training", "generation", "other"]


class AIUseCheckOut(BaseModel):
    """Answer to an AI tool: may you use/modify this content?

    not_protected → no protected content found; proceed normally
    hold          → owner has been asked; DO NOT process yet, poll /ai-gate/status/{id}
    approved      → owner allowed this AI use; proceed
    denied        → owner refused (or didn't answer in time); DO NOT process
    """

    decision: AIUseDecision
    ai_use_request_id: str | None = None
    detected_by: str | None = None
    message: str


class AIUseRequestOut(ORMModel):
    """An AI use request as the owner sees it."""

    id: str
    original_content_id: str
    requester_name: str
    operation: str
    purpose: str
    detected_by: str
    status: str
    owner_note: str | None
    expires_at: datetime | None
    decided_at: datetime | None
    created_at: datetime


class AIUseDecisionIn(BaseModel):
    """Owner's answer to an AI use request."""

    approve: bool
    note: str | None = Field(default=None, max_length=2000)
