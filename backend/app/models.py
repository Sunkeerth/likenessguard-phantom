"""
ORM models — the core data of LikenessGuard.

Two kinds of Case:
  likeness       — an enrolled person's FACE appears in someone else's content
  content_reuse  — an owner's registered ORIGINAL video/image was re-posted,
                   often with AI edits added (face swap, objects, background)

Lifecycle of a Case (same for both kinds):

    pending_review   → system found a face match; a human reviewer must confirm
    dismissed        → reviewer decided it is a false positive
    awaiting_owner   → confirmed; owner notified and asked to Allow or Block
    allowed          → owner gave consent; nothing else happens
    report_ready     → owner blocked; evidence PDF + complaint text generated
    submitted        → owner filed the complaint on YouTube / Instagram
    removed          → platform took the content down
    rejected         → platform refused the complaint (escalate if needed)
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .crypto_types import EncryptedString, EncryptedText
from .database import Base


def _uuid() -> str:
    """Generate a random UUID4 string primary key."""
    return str(uuid.uuid4())


def _now() -> datetime:
    """Timezone-aware UTC now (used as column default)."""
    return datetime.now(timezone.utc)


class Role:
    """User roles."""

    OWNER = "owner"  # a person protecting their likeness
    REVIEWER = "reviewer"  # staff who verify detections before owners are alerted
    ADMIN = "admin"  # manages reviewers and API clients


class CaseStatus:
    """Allowed values for Case.status (see module docstring)."""

    PENDING_REVIEW = "pending_review"
    DISMISSED = "dismissed"
    AWAITING_OWNER = "awaiting_owner"
    ALLOWED = "allowed"
    REPORT_READY = "report_ready"
    SUBMITTED = "submitted"
    REMOVED = "removed"
    REJECTED = "rejected"


class ConsentStatus:
    """Allowed values for ConsentRequest.status."""

    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"


class User(Base):
    """A platform account (owner, reviewer or admin)."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(EncryptedString)  # encrypted at rest — see crypto_types.py
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default=Role.OWNER)
    identity_verified: Mapped[bool] = mapped_column(Boolean, default=False)  # set after KYC
    is_enrolled: Mapped[bool] = mapped_column(Boolean, default=False)  # has face templates
    push_token: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)  # encrypted at rest
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    templates: Mapped[list["FaceTemplate"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class FaceTemplate(Base):
    """One enrolled face embedding. The vector itself lives in Qdrant; raw photos are NOT kept."""

    __tablename__ = "face_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    det_score: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    user: Mapped[User] = relationship(back_populates="templates")


class ScanJob(Base):
    """A request to analyse one piece of content (uploaded file, media URL, or YouTube video)."""

    __tablename__ = "scan_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_type: Mapped[str] = mapped_column(String(20))  # upload | url | youtube
    platform: Mapped[str] = mapped_column(String(20), default="other")  # youtube | instagram | other
    content_url: Mapped[str | None] = mapped_column(Text, nullable=True)  # public link of the post
    local_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|processing|done|failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    faces_found: Mapped[int] = mapped_column(Integer, default=0)
    cases_opened: Mapped[int] = mapped_column(Integer, default=0)
    submitted_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CaseType:
    """What kind of misuse a Case is about."""

    LIKENESS = "likeness"  # someone's FACE appears in content (deepfake, face swap…)
    CONTENT_REUSE = "content_reuse"  # someone's ORIGINAL VIDEO/IMAGE was re-posted, possibly AI-edited


class OriginalContent(Base):
    """A video or image the owner created and registered as theirs.

    We keep: a SHA-256 of the file (proof of what was registered and when),
    perceptual-hash fingerprints of sampled frames (in Qdrant) and small
    keyframe JPEGs, used to show "original vs. modified" side by side.
    """

    __tablename__ = "original_contents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    original_url: Mapped[str | None] = mapped_column(Text, nullable=True)  # where the owner first posted it
    media_type: Mapped[str] = mapped_column(String(10))  # video | image
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    frames_indexed: Mapped[int] = mapped_column(Integer, default=0)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)  # registration proof

    # --- Protection (set when created via POST /protect) ---
    mark_id: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True, index=True)  # in watermark
    protected_path: Mapped[str | None] = mapped_column(Text, nullable=True)  # watermarked copy to post
    protected_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    manifest: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # signed ownership certificate
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    cloaked: Mapped[bool] = mapped_column(Boolean, default=False)

    @property
    def protected(self) -> bool:
        """True once this was run through /protect (watermarked file + certificate exist)."""
        return self.protected_path is not None


class UsageStatus:
    """Allowed values for UsageRequest.status."""

    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"


class UsageRequest(Base):
    """Someone wants to publish (or AI-edit) content that contains an owner's protected original.

    Created by the publish gate. The upload stays on hold until the owner
    approves; denied or expired requests mean the platform/app must not publish.
    """

    __tablename__ = "usage_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    original_content_id: Mapped[str] = mapped_column(ForeignKey("original_contents.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("api_clients.id"), index=True)  # platform / AI app
    uploader_handle: Mapped[str] = mapped_column(String(200))  # who is trying to post it
    platform: Mapped[str] = mapped_column(String(20), default="other")
    intended_use: Mapped[str] = mapped_column(Text)
    detected_by: Mapped[str] = mapped_column(String(30))  # watermark | fingerprint | watermark+fingerprint
    modified_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_modified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    comparison_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    callback_url: Mapped[str | None] = mapped_column(Text, nullable=True)  # platform webhook for the answer
    status: Mapped[str] = mapped_column(String(20), default=UsageStatus.PENDING, index=True)
    owner_note: Mapped[str | None] = mapped_column(EncryptedText, nullable=True)  # encrypted at rest
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    original: Mapped[OriginalContent] = relationship()
    owner: Mapped[User] = relationship()


class Case(Base):
    """A suspected unauthorised use of an owner's likeness (face) or original content."""

    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_type: Mapped[str] = mapped_column(String(20), default=CaseType.LIKENESS, index=True)
    scan_job_id: Mapped[str] = mapped_column(ForeignKey("scan_jobs.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    platform: Mapped[str] = mapped_column(String(20))
    content_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    # --- content_reuse cases only ---
    original_content_id: Mapped[str | None] = mapped_column(ForeignKey("original_contents.id"), nullable=True)
    modified_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)  # share of frame area changed
    is_modified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # edited vs. plain re-upload
    comparison_path: Mapped[str | None] = mapped_column(Text, nullable=True)  # original | suspect | changes image

    # For likeness: face cosine similarity. For content_reuse: fingerprint similarity (1 = identical).
    similarity: Mapped[float] = mapped_column(Float)
    matched_frames: Mapped[int] = mapped_column(Integer)
    deepfake_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # None = no model
    evidence_frame_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)

    status: Mapped[str] = mapped_column(String(20), default=CaseStatus.PENDING_REVIEW, index=True)
    reviewer_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    review_note: Mapped[str | None] = mapped_column(EncryptedText, nullable=True)  # encrypted at rest
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner_decision: Mapped[str | None] = mapped_column(String(10), nullable=True)  # allow | block
    owner_note: Mapped[str | None] = mapped_column(EncryptedText, nullable=True)  # encrypted at rest
    owner_signature: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)  # encrypted at rest
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    report_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    platform_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)  # ticket id
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    owner: Mapped[User] = relationship()
    original: Mapped[OriginalContent | None] = relationship()


class ApiClient(Base):
    """An external AI app that integrates the consent-check API before generating content."""

    __tablename__ = "api_clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # sha256 of API key
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ConsentRequest(Base):
    """An AI app asking an enrolled person for permission to use their likeness."""

    __tablename__ = "consent_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("api_clients.id"), index=True)
    requester_name: Mapped[str] = mapped_column(String(200))  # end-user of the AI app
    purpose: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default=ConsentStatus.PENDING, index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AIUseStatus:
    """Allowed values for AIUseRequest.status."""

    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"


class AIUseRequest(Base):
    """An AI tool wants to USE or MODIFY an owner's protected original content.

    Created by the AI-use gate. The AI operation must be blocked until the owner
    approves; denied or expired requests mean the AI app must not proceed.

    Different from UsageRequest (publish gate) — this is specifically for
    AI processing/modification, not publishing on a social platform.
    """

    __tablename__ = "ai_use_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    original_content_id: Mapped[str] = mapped_column(ForeignKey("original_contents.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    client_id: Mapped[str] = mapped_column(ForeignKey("api_clients.id"), index=True)
    requester_name: Mapped[str] = mapped_column(String(200))  # end-user of the AI app
    operation: Mapped[str] = mapped_column(String(50))  # modify|style_transfer|face_swap|inpaint|training|generation|other
    purpose: Mapped[str] = mapped_column(Text)  # what they want to do with it
    detected_by: Mapped[str] = mapped_column(String(30))  # watermark|fingerprint|watermark+fingerprint
    callback_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default=AIUseStatus.PENDING, index=True)
    owner_note: Mapped[str | None] = mapped_column(EncryptedText, nullable=True)  # encrypted at rest
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    original: Mapped[OriginalContent] = relationship()
    owner: Mapped[User] = relationship()


class AuditLog(Base):
    """Append-only record of every security-relevant action (needed for legal evidence)."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(100))  # user id, "system", or "client:<id>"
    action: Mapped[str] = mapped_column(String(100))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(36))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ── AI Agent models ───────────────────────────────────────────────────────────

class AgentRunStatus:
    RUNNING   = "running"
    COMPLETED = "completed"
    FAILED    = "failed"


class AgentTaskStatus:
    PENDING  = "pending"
    RUNNING  = "running"
    RESOLVED = "resolved"
    SKIPPED  = "skipped"
    FAILED   = "failed"


class AgentTaskType:
    REVIEW_CASE          = "review_case"
    AUTO_DENY_USAGE      = "auto_deny_usage"
    REGENERATE_PHANTOM   = "regenerate_phantom"
    HEALTH_CHECK         = "health_check"


class AgentRun(Base):
    """One closed-loop execution cycle of the AI agent."""

    __tablename__ = "agent_runs"

    id: Mapped[str]            = mapped_column(String(36), primary_key=True, default=_uuid)
    trigger: Mapped[str]       = mapped_column(String(30))   # scheduled | manual
    status: Mapped[str]        = mapped_column(String(20), default=AgentRunStatus.RUNNING, index=True)
    tasks_found: Mapped[int]   = mapped_column(Integer, default=0)
    tasks_resolved: Mapped[int]= mapped_column(Integer, default=0)
    tasks_skipped: Mapped[int] = mapped_column(Integer, default=0)
    tasks_failed: Mapped[int]  = mapped_column(Integer, default=0)
    error: Mapped[str | None]  = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime]        = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None]= mapped_column(DateTime(timezone=True), nullable=True)

    tasks: Mapped[list["AgentTask"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class AgentTask(Base):
    """One unit of work the agent brain processed in a run."""

    __tablename__ = "agent_tasks"

    id: Mapped[str]            = mapped_column(String(36), primary_key=True, default=_uuid)
    run_id: Mapped[str]        = mapped_column(ForeignKey("agent_runs.id", ondelete="CASCADE"), index=True)
    task_type: Mapped[str]     = mapped_column(String(40), index=True)   # AgentTaskType.*
    entity_type: Mapped[str]   = mapped_column(String(30))               # case | original_content | usage_request
    entity_id: Mapped[str]     = mapped_column(String(36), index=True)
    status: Mapped[str]        = mapped_column(String(20), default=AgentTaskStatus.PENDING, index=True)
    reasoning: Mapped[str | None]     = mapped_column(Text, nullable=True)   # Claude's explanation
    action_taken: Mapped[str | None]  = mapped_column(String(100), nullable=True)
    confidence: Mapped[float | None]  = mapped_column(Float, nullable=True)  # 0.0–1.0
    input_context: Mapped[dict | None]= mapped_column(JSON, nullable=True)   # snapshot of data sent to agent
    created_at: Mapped[datetime]       = mapped_column(DateTime(timezone=True), default=_now)
    resolved_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True), nullable=True)
    # Feedback half of the closed loop: did a human later correct this decision?
    # Set by case_flow.override_agent_review(); read by agent_tuning.retune_thresholds().
    overridden: Mapped[bool]           = mapped_column(Boolean, default=False)
    overridden_at: Mapped[datetime | None]=mapped_column(DateTime(timezone=True), nullable=True)

    run: Mapped[AgentRun] = relationship(back_populates="tasks")


class AgentConfig(Base):
    """Per-system (singleton row, owner_id=None) or per-owner agent configuration."""

    __tablename__ = "agent_configs"

    id: Mapped[str]                      = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str | None]         = mapped_column(ForeignKey("users.id"), nullable=True, unique=True, index=True)
    enabled: Mapped[bool]                = mapped_column(Boolean, default=True)
    auto_review_threshold: Mapped[float] = mapped_column(Float, default=0.85)   # similarity ≥ this → auto-approve
    auto_dismiss_threshold: Mapped[float]= mapped_column(Float, default=0.30)   # similarity ≤ this → auto-dismiss
    auto_deny_repeat_offenders: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_dmca_draft: Mapped[bool]        = mapped_column(Boolean, default=False)  # generate DMCA text automatically
    scan_interval_minutes: Mapped[int]   = mapped_column(Integer, default=30)
    model: Mapped[str]                   = mapped_column(String(60), default="claude-haiku-5-5")
    created_at: Mapped[datetime]         = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime]         = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
