"""
Agent Tuning — the feedback half of the closed loop.

Without this module, AgentConfig.auto_review_threshold / auto_dismiss_threshold
are set once by an admin and never change again, no matter how often staff
ends up correcting the agent's decisions — a timer that reacts to the database
each cycle, but never finds out whether its own past reactions were right.
That's an open loop wearing a closed-loop label.

This module closes it: every cycle, look at the agent's own recent
`review_case` decisions, see how many of them a staff member later overrode
via POST /cases/{id}/override (the dedicated endpoint for correcting an
agent-made call — see case_flow.override_agent_review), and nudge
auto_review_threshold / auto_dismiss_threshold a small, bounded step in
response. High override rate on approvals -> require more confidence before
auto-approving. Zero overrides over a big enough sample -> the agent can
afford to be a little less conservative.

Deliberately slow: one small step per cycle, clamped to a safe range, and
only once there's enough signal to mean something. These thresholds gate
real auto-approve/auto-deny actions, so this should drift like a thermostat,
never swing like a light switch.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ...models import AgentConfig, AgentTask, AgentTaskStatus, AgentTaskType

log = logging.getLogger(__name__)

MIN_SAMPLE = 10           # don't tune on a handful of decisions
GRACE_HOURS = 24          # give staff time to catch a bad call before judging it
STEP = 0.02               # how far to move a threshold per cycle
HIGH_OVERRIDE_RATE = 0.15 # overridden more than this often -> too aggressive here
LOW_OVERRIDE_RATE = 0.0   # never overridden over a full sample -> can relax a little

REVIEW_MIN, REVIEW_MAX = 0.60, 0.97
DISMISS_MIN, DISMISS_MAX = 0.10, 0.45

_APPROVE_ACTION = "auto_approved → awaiting_owner"
_DISMISS_ACTION = "auto_dismissed"


def retune_thresholds(db: Session, cfg: AgentConfig) -> dict[str, float]:
    """Inspect recent agent-made review_case decisions and nudge the two
    similarity thresholds toward whatever the override history says is right.

    Returns a dict of the fields that changed (empty if nothing moved).
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=GRACE_HOURS)
    decided = (
        db.query(AgentTask)
        .filter(
            AgentTask.task_type == AgentTaskType.REVIEW_CASE,
            AgentTask.status == AgentTaskStatus.RESOLVED,
            AgentTask.resolved_at.isnot(None),
            AgentTask.resolved_at < cutoff,
        )
        .order_by(AgentTask.resolved_at.desc())
        .limit(200)
        .all()
    )

    approvals  = [t for t in decided if t.action_taken == _APPROVE_ACTION]
    dismissals = [t for t in decided if t.action_taken == _DISMISS_ACTION]

    changed: dict[str, float] = {}

    if len(approvals) >= MIN_SAMPLE:
        rate = sum(1 for t in approvals if t.overridden) / len(approvals)
        new_val = cfg.auto_review_threshold
        if rate > HIGH_OVERRIDE_RATE:
            new_val = min(REVIEW_MAX, round(cfg.auto_review_threshold + STEP, 3))
        elif rate <= LOW_OVERRIDE_RATE:
            new_val = max(REVIEW_MIN, round(cfg.auto_review_threshold - STEP, 3))
        if new_val != cfg.auto_review_threshold:
            log.info(
                "agent tuning: auto_review_threshold %.3f -> %.3f (override_rate=%.0f%% over %d decisions)",
                cfg.auto_review_threshold, new_val, rate * 100, len(approvals),
            )
            cfg.auto_review_threshold = new_val
            changed["auto_review_threshold"] = new_val

    if len(dismissals) >= MIN_SAMPLE:
        rate = sum(1 for t in dismissals if t.overridden) / len(dismissals)
        new_val = cfg.auto_dismiss_threshold
        if rate > HIGH_OVERRIDE_RATE:
            # Overridden dismissals means the agent is throwing away real matches —
            # become more conservative by lowering the bar that triggers dismissal.
            new_val = max(DISMISS_MIN, round(cfg.auto_dismiss_threshold - STEP, 3))
        elif rate <= LOW_OVERRIDE_RATE:
            new_val = min(DISMISS_MAX, round(cfg.auto_dismiss_threshold + STEP, 3))
        if new_val != cfg.auto_dismiss_threshold:
            log.info(
                "agent tuning: auto_dismiss_threshold %.3f -> %.3f (override_rate=%.0f%% over %d decisions)",
                cfg.auto_dismiss_threshold, new_val, rate * 100, len(dismissals),
            )
            cfg.auto_dismiss_threshold = new_val
            changed["auto_dismiss_threshold"] = new_val

    if changed:
        cfg.updated_at = datetime.now(timezone.utc)
        db.commit()
    return changed
