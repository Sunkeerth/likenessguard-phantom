"""
Agent Tools — the executable actions Claude can call.

Each function maps 1:1 to a Claude tool definition. The tool executor
in agent_brain.py calls these after Claude picks an action.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ...models import (
    AgentTask, AgentTaskStatus, Case, CaseStatus,
    OriginalContent, UsageRequest, UsageStatus,
)

log = logging.getLogger(__name__)


# ── Tool definitions (sent to Claude) ────────────────────────────────────────

TOOL_DEFINITIONS = [
    {
        "name": "review_case",
        "description": (
            "Auto-review a pending case. Use 'approve' to move it to awaiting_owner "
            "(owner gets notified). Use 'dismiss' if it is a clear false positive."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "case_id":   {"type": "string", "description": "UUID of the case"},
                "decision":  {"type": "string", "enum": ["approve", "dismiss"]},
                "reasoning": {"type": "string", "description": "Why you made this decision"},
                "confidence":{"type": "number", "description": "0.0–1.0 confidence in the decision"},
            },
            "required": ["case_id", "decision", "reasoning", "confidence"],
        },
    },
    {
        "name": "auto_deny_usage_request",
        "description": (
            "Auto-deny a pending usage request. Only use when the uploader has a "
            "documented history of violations or the request clearly violates policy."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "request_id": {"type": "string", "description": "UUID of the usage request"},
                "reasoning":  {"type": "string", "description": "Policy justification"},
                "confidence": {"type": "number", "description": "0.0–1.0"},
            },
            "required": ["request_id", "reasoning", "confidence"],
        },
    },
    {
        "name": "regenerate_phantom_cert",
        "description": (
            "Regenerate a broken, incomplete, or outdated PHANTOM certificate for "
            "a registered piece of content. Use when phantom or manifest is missing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "content_id": {"type": "string", "description": "UUID of the OriginalContent"},
                "reasoning":  {"type": "string"},
            },
            "required": ["content_id", "reasoning"],
        },
    },
    {
        "name": "skip_task",
        "description": "Skip this task — it needs human review or more information.",
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "description": "Why human review is needed"},
            },
            "required": ["reason"],
        },
    },
]


# ── Tool executors ────────────────────────────────────────────────────────────

def execute_review_case(
    db: Session,
    agent_task: AgentTask,
    case_id: str,
    decision: str,
    reasoning: str,
    confidence: float,
) -> dict[str, Any]:
    case = db.get(Case, case_id)
    if not case:
        return {"ok": False, "error": f"Case {case_id} not found"}

    if decision == "approve":
        case.status = CaseStatus.AWAITING_OWNER
        case.review_note = f"[AGENT AUTO-APPROVED] {reasoning}"
        action = "auto_approved → awaiting_owner"
    else:
        case.status = CaseStatus.DISMISSED
        case.review_note = f"[AGENT AUTO-DISMISSED] {reasoning}"
        action = "auto_dismissed"

    case.reviewed_at = datetime.now(timezone.utc)
    case.reviewer_id = "agent"

    agent_task.action_taken = action
    agent_task.reasoning    = reasoning
    agent_task.confidence   = confidence
    agent_task.status       = AgentTaskStatus.RESOLVED
    agent_task.resolved_at  = datetime.now(timezone.utc)

    db.commit()
    log.info("agent: %s case=%s confidence=%.2f", action, case_id, confidence)
    return {"ok": True, "action": action, "case_id": case_id}


def execute_auto_deny_usage_request(
    db: Session,
    agent_task: AgentTask,
    request_id: str,
    reasoning: str,
    confidence: float,
) -> dict[str, Any]:
    req = db.get(UsageRequest, request_id)
    if not req:
        return {"ok": False, "error": f"UsageRequest {request_id} not found"}

    req.status    = UsageStatus.DENIED
    req.owner_note = f"[AGENT AUTO-DENIED] {reasoning}"
    req.decided_at = datetime.now(timezone.utc)

    agent_task.action_taken = "auto_denied"
    agent_task.reasoning    = reasoning
    agent_task.confidence   = confidence
    agent_task.status       = AgentTaskStatus.RESOLVED
    agent_task.resolved_at  = datetime.now(timezone.utc)

    db.commit()
    log.info("agent: auto_denied usage_request=%s confidence=%.2f", request_id, confidence)
    return {"ok": True, "action": "auto_denied", "request_id": request_id}


def execute_regenerate_phantom_cert(
    db: Session,
    agent_task: AgentTask,
    content_id: str,
    reasoning: str,
) -> dict[str, Any]:
    content = db.get(OriginalContent, content_id)
    if not content:
        return {"ok": False, "error": f"OriginalContent {content_id} not found"}
    if not content.protected_path:
        agent_task.status = AgentTaskStatus.SKIPPED
        agent_task.action_taken = "skipped — no protected_path"
        db.commit()
        return {"ok": False, "error": "No protected_path; file must be re-protected manually"}

    from pathlib import Path
    from ...services.phantom import run_phantom
    from ...services.signing import sign_manifest
    from ...config import settings

    protected = Path(content.protected_path)
    if not protected.exists():
        agent_task.status = AgentTaskStatus.SKIPPED
        agent_task.action_taken = "skipped — protected file missing"
        db.commit()
        return {"ok": False, "error": "Protected file not found on disk"}

    registered_at_iso = content.created_at.astimezone(timezone.utc).isoformat()
    phantom = run_phantom(
        file_path=protected,
        owner_id=content.owner_id,
        mark_id=content.mark_id or 0,
        registered_at_iso=registered_at_iso,
        title=content.title,
        original_url=content.original_url,
    )

    # Preserve existing manifest fields, replace phantom + derived
    existing = content.manifest or {}
    existing.update({
        "type": "likenessguard.ownership.v3",
        "content_dna":  phantom["content_dna_v2"],
        "merkle_chain": phantom["merkle_chain_v2"],
        "phantom":      phantom,
        "protection_layers": phantom["protection_stack"] + ["ed25519_signature", "audit_trail"],
        "verify_url": f"{settings.public_base_url}/api/v1/verify",
    })
    content.manifest  = existing
    content.signature = sign_manifest(existing)

    agent_task.action_taken = "phantom_cert_regenerated"
    agent_task.reasoning    = reasoning
    agent_task.confidence   = 1.0
    agent_task.status       = AgentTaskStatus.RESOLVED
    agent_task.resolved_at  = datetime.now(timezone.utc)

    db.commit()
    log.info("agent: regenerated PHANTOM cert for content=%s", content_id)
    return {"ok": True, "action": "phantom_cert_regenerated", "content_id": content_id}


def execute_skip_task(
    db: Session,
    agent_task: AgentTask,
    reason: str,
) -> dict[str, Any]:
    agent_task.status       = AgentTaskStatus.SKIPPED
    agent_task.action_taken = "skipped"
    agent_task.reasoning    = reason
    agent_task.resolved_at  = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "action": "skipped", "reason": reason}


TOOL_EXECUTORS = {
    "review_case":              execute_review_case,
    "auto_deny_usage_request":  execute_auto_deny_usage_request,
    "regenerate_phantom_cert":  execute_regenerate_phantom_cert,
    "skip_task":                execute_skip_task,
}
