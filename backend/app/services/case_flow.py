"""
Case state machine. All status changes go through these functions so the
rules (who may do what, in which state) live in exactly one place.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..audit import audit
from ..models import AgentTask, AgentTaskStatus, Case, CaseStatus, User
from .notifier import notify_owner_of_case, notify_owner_decision_confirmed
from .report_generator import build_evidence_pdf


def _require_status(case: Case, *allowed: str) -> None:
    """Raise 409 if the case is not in one of the `allowed` states."""
    if case.status not in allowed:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Case is '{case.status}', expected one of {allowed}")


def review_case(db: Session, case: Case, reviewer: User, confirm: bool, note: str | None) -> str | None:
    """Reviewer confirms (→ owner is notified) or dismisses a detection.

    Returns the owner's decision link when confirmed, else None.
    """
    _require_status(case, CaseStatus.PENDING_REVIEW)
    case.reviewer_id, case.review_note = reviewer.id, note
    case.reviewed_at = datetime.now(timezone.utc)
    link = None
    if confirm:
        case.status = CaseStatus.AWAITING_OWNER
        link = notify_owner_of_case(case.owner, case)
    else:
        case.status = CaseStatus.DISMISSED
    audit(db, reviewer.id, "case.review", "case", case.id, confirm=confirm, note=note)
    db.commit()
    return link


def override_agent_review(db: Session, case: Case, reviewer: User, confirm: bool, note: str | None) -> str | None:
    """STAFF correction of a case the AGENT auto-resolved (reviewer_id == "agent").

    This is the half of the closed loop that didn't exist before: without it,
    staff had no way to correct an agent decision after the fact, so nothing
    could ever tell the agent it got one wrong. Marks the originating
    AgentTask as overridden so agent_tuning.retune_thresholds() can see it.
    A human reviewer's own decision (review_case above) is never touchable
    here — only the agent's.
    """
    if case.reviewer_id != "agent":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only an agent-auto-resolved case can be corrected here — a human reviewer's decision is final",
        )
    _require_status(case, CaseStatus.AWAITING_OWNER, CaseStatus.DISMISSED)

    task = (
        db.query(AgentTask)
        .filter(AgentTask.entity_type == "case", AgentTask.entity_id == case.id,
                AgentTask.status == AgentTaskStatus.RESOLVED)
        .order_by(AgentTask.created_at.desc())
        .first()
    )
    if task:
        task.overridden = True
        task.overridden_at = datetime.now(timezone.utc)

    case.reviewer_id = reviewer.id
    case.review_note = f"[STAFF OVERRIDE] {note}" if note else "[STAFF OVERRIDE]"
    case.reviewed_at = datetime.now(timezone.utc)
    link = None
    if confirm:
        case.status = CaseStatus.AWAITING_OWNER
        link = notify_owner_of_case(case.owner, case)
    else:
        case.status = CaseStatus.DISMISSED
    audit(db, reviewer.id, "case.override", "case", case.id, confirm=confirm, note=note)
    db.commit()
    return link


def owner_decide(db: Session, case: Case, owner_id: str, decision: str, note: str | None,
                 signature: str | None, declaration_accepted: bool) -> Case:
    """Record the owner's Allow / Block decision.

    Block requires a typed full-name signature + declaration, then generates
    the evidence PDF so the case becomes `report_ready`.
    """
    if case.owner_id != owner_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the affected person can decide this case")
    _require_status(case, CaseStatus.AWAITING_OWNER)
    case.owner_decision, case.owner_note = decision, note
    case.decided_at = datetime.now(timezone.utc)

    if decision == "allow":
        case.status = CaseStatus.ALLOWED
        audit(db, owner_id, "case.decision", "case", case.id, decision=decision)
        db.commit()
        notify_owner_decision_confirmed(case.owner, case)
        return case
    else:
        if not declaration_accepted or not signature or len(signature.strip()) < 3:
            raise HTTPException(422,
                                "Blocking requires your full-name signature and accepting the declaration")
        case.owner_signature = signature.strip()
        audit(db, owner_id, "case.decision", "case", case.id, decision=decision)
        db.flush()
        case.report_path = str(build_evidence_pdf(db, case, case.owner))
        case.status = CaseStatus.REPORT_READY
        db.commit()
        notify_owner_decision_confirmed(case.owner, case)
        return case


def update_platform_status(db: Session, case: Case, actor_id: str, new_status: str, reference: str | None) -> Case:
    """Track the platform outcome: submitted → removed / rejected."""
    allowed_from = {
        "submitted": (CaseStatus.REPORT_READY, CaseStatus.REJECTED),  # can re-submit after rejection
        "removed": (CaseStatus.SUBMITTED,),
        "rejected": (CaseStatus.SUBMITTED,),
    }[new_status]
    _require_status(case, *allowed_from)
    case.status = new_status
    if reference:
        case.platform_reference = reference
    audit(db, actor_id, f"case.platform_{new_status}", "case", case.id, reference=reference)
    db.commit()
    return case
