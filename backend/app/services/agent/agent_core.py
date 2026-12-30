"""
Agent Core — the closed-loop autonomous worker.

Loop (every N minutes):
  1. Scan DB for work:
       a) Cases stuck in pending_review  → run brain → approve / dismiss / skip
       b) Usage requests > 24h pending   → run brain → auto-deny or skip
       c) OriginalContent with broken    → run brain → regenerate PHANTOM cert
          PHANTOM certs
  2. For each task → build context → call brain (Claude / Groq / rules) → execute tool
  3. Write all decisions to agent_tasks + agent_runs in the database
  4. Sleep → repeat

The loop runs as a FastAPI lifespan asyncio background task.
Call get_agent_loop() to get the singleton.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from ...database import SessionLocal
from ...models import (
    AgentConfig, AgentRun, AgentRunStatus,
    AgentTask, AgentTaskStatus, AgentTaskType,
    Case, CaseStatus, OriginalContent, UsageRequest, UsageStatus,
)
from .agent_brain import decide
from .agent_events import publish_event
from .agent_tools import TOOL_DEFINITIONS, TOOL_EXECUTORS
from .agent_tuning import retune_thresholds

log = logging.getLogger(__name__)

_DEFAULT_INTERVAL_MINUTES = 30


# ── Context builders ──────────────────────────────────────────────────────────

def _build_case_context(case: Case, db: Session) -> dict[str, Any]:
    """Build the context dict sent to the agent brain for a case."""
    # Count prior violations by the same content URL domain
    prior = 0
    if case.content_url:
        try:
            from urllib.parse import urlparse
            domain = urlparse(case.content_url).netloc
            prior = db.query(Case).filter(
                Case.owner_id == case.owner_id,
                Case.status.in_([CaseStatus.REPORT_READY, CaseStatus.SUBMITTED, CaseStatus.REMOVED]),
                Case.content_url.contains(domain),
            ).count()
        except Exception:
            pass

    phantom_match = False
    if case.original and case.original.manifest:
        phantom_match = "phantom" in case.original.manifest

    age_hours = (datetime.now(timezone.utc) - case.created_at).total_seconds() / 3600

    return {
        "task_type":        "review_case",
        "entity_id":        case.id,
        "entity_type":      "case",
        "case_type":        case.case_type,
        "platform":         case.platform,
        "content_url":      case.content_url,
        "similarity":       case.similarity,
        "matched_frames":   case.matched_frames,
        "deepfake_score":   case.deepfake_score,
        "is_modified":      case.is_modified,
        "modified_ratio":   case.modified_ratio,
        "phantom_match":    phantom_match,
        "repeat_offender":  prior >= 2,
        "prior_violations": prior,
        "age_hours":        round(age_hours, 1),
    }


def _build_usage_context(req: UsageRequest, db: Session) -> dict[str, Any]:
    """Build context for a pending usage request."""
    prior_denials = db.query(UsageRequest).filter(
        UsageRequest.owner_id == req.owner_id,
        UsageRequest.uploader_handle == req.uploader_handle,
        UsageRequest.status == UsageStatus.DENIED,
    ).count()

    # Check if request violates content's stated terms
    terms_violated = False
    if req.original and req.original.manifest:
        terms = req.original.manifest.get("terms", {})
        if terms.get("ai_training") == "prohibited" and "ai" in req.intended_use.lower():
            terms_violated = True
        if terms.get("reupload") == "prohibited_without_owner_consent":
            terms_violated = True

    age_hours = (datetime.now(timezone.utc) - req.created_at).total_seconds() / 3600

    return {
        "task_type":        "auto_deny_usage",
        "entity_id":        req.id,
        "entity_type":      "usage_request",
        "uploader_handle":  req.uploader_handle,
        "platform":         req.platform,
        "intended_use":     req.intended_use,
        "detected_by":      req.detected_by,
        "prior_violations": prior_denials,
        "terms_violated":   terms_violated,
        "age_hours":        round(age_hours, 1),
    }


def _build_phantom_context(content: OriginalContent) -> dict[str, Any]:
    """Build context for a content with a broken PHANTOM cert."""
    manifest = content.manifest or {}
    return {
        "task_type":    "regenerate_phantom",
        "entity_id":    content.id,
        "entity_type":  "original_content",
        "title":        content.title,
        "media_type":   content.media_type,
        "has_manifest": bool(manifest),
        "cert_type":    manifest.get("type", "none"),
        "has_phantom":  "phantom" in manifest,
        "has_mark_id":  content.mark_id is not None,
        "has_protected_path": bool(content.protected_path),
    }


# ── Task discovery ────────────────────────────────────────────────────────────

def _find_pending_cases(db: Session, cfg: AgentConfig) -> list[Case]:
    """Cases in pending_review older than 1 hour."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=1)
    return (
        db.query(Case)
        .filter(Case.status == CaseStatus.PENDING_REVIEW, Case.created_at < cutoff)
        .order_by(Case.similarity.desc())
        .limit(50)
        .all()
    )


def _find_stale_usage_requests(db: Session) -> list[UsageRequest]:
    """Usage requests pending > 24 hours."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    return (
        db.query(UsageRequest)
        .filter(UsageRequest.status == UsageStatus.PENDING, UsageRequest.created_at < cutoff)
        .limit(20)
        .all()
    )


def _find_broken_certs(db: Session) -> list[OriginalContent]:
    """Registered content with missing or outdated PHANTOM certificates."""
    all_content = db.query(OriginalContent).filter(
        OriginalContent.protected_path.isnot(None)
    ).limit(20).all()

    broken = []
    for c in all_content:
        m = c.manifest or {}
        if not m or m.get("type") != "likenessguard.ownership.v3" or "phantom" not in m:
            broken.append(c)
    return broken


# ── Single-task processor ──────────────────────────────────────────────────────

def _process_task(
    db: Session,
    run: AgentRun,
    task_type: str,
    entity_type: str,
    entity_id: str,
    context: dict[str, Any],
    model: str,
    review_threshold: float,
    dismiss_threshold: float,
) -> bool:
    """Build a task record, call the brain, execute the tool. Returns True if resolved."""
    task = AgentTask(
        run_id=run.id,
        task_type=task_type,
        entity_type=entity_type,
        entity_id=entity_id,
        status=AgentTaskStatus.RUNNING,
        input_context=context,
    )
    db.add(task)
    db.commit()
    publish_event("task_found", task_id=task.id, task_type=task_type, entity_type=entity_type, entity_id=entity_id)

    try:
        result = decide(context, TOOL_DEFINITIONS, model=model,
                         review_threshold=review_threshold, dismiss_threshold=dismiss_threshold)
        tool_name = result["tool"]
        tool_input = result["input"]
        publish_event("decision_made", task_id=task.id, entity_id=entity_id, tool=tool_name,
                      brain=result.get("_brain", "unknown"), reasoning=tool_input.get("reasoning"),
                      confidence=tool_input.get("confidence"))

        executor = TOOL_EXECUTORS.get(tool_name)
        if not executor:
            task.status = AgentTaskStatus.FAILED
            task.action_taken = f"unknown tool: {tool_name}"
            db.commit()
            return False

        # Build executor kwargs — different tools have different signatures
        kwargs: dict[str, Any] = {}
        if tool_name == "review_case":
            kwargs = {
                "case_id":   tool_input["case_id"],
                "decision":  tool_input["decision"],
                "reasoning": tool_input["reasoning"],
                "confidence":float(tool_input.get("confidence", 0.7)),
            }
        elif tool_name == "auto_deny_usage_request":
            kwargs = {
                "request_id": tool_input["request_id"],
                "reasoning":  tool_input["reasoning"],
                "confidence": float(tool_input.get("confidence", 0.7)),
            }
        elif tool_name == "regenerate_phantom_cert":
            kwargs = {
                "content_id": tool_input["content_id"],
                "reasoning":  tool_input["reasoning"],
            }
        elif tool_name == "skip_task":
            kwargs = {"reason": tool_input["reason"]}

        executor(db, task, **kwargs)
        publish_event("action_executed", task_id=task.id, entity_id=entity_id,
                      status=task.status, action=task.action_taken)
        return task.status == AgentTaskStatus.RESOLVED

    except Exception as exc:
        log.exception("agent: task %s failed: %s", task.id, exc)
        task.status       = AgentTaskStatus.FAILED
        task.action_taken = f"error: {exc}"
        task.resolved_at  = datetime.now(timezone.utc)
        db.commit()
        publish_event("action_executed", task_id=task.id, entity_id=entity_id,
                      status=task.status, action=task.action_taken)
        return False


# ── Main run ──────────────────────────────────────────────────────────────────

def run_agent_cycle(trigger: str = "scheduled") -> dict[str, Any]:
    """
    Execute one full closed-loop agent cycle synchronously.
    Can be called from the background loop or from the REST API (manual trigger).
    """
    db: Session = SessionLocal()
    run = AgentRun(trigger=trigger, status=AgentRunStatus.RUNNING)
    db.add(run)
    db.commit()

    try:
        cfg = db.query(AgentConfig).filter(AgentConfig.owner_id.is_(None)).first()
        if not cfg:
            cfg = AgentConfig()  # defaults
            db.add(cfg)
            db.commit()

        if not cfg.enabled:
            run.status = AgentRunStatus.COMPLETED
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
            return {"run_id": run.id, "status": "disabled"}

        model = cfg.model

        # ── Discover work ──
        cases     = _find_pending_cases(db, cfg)
        usages    = _find_stale_usage_requests(db)
        broken    = _find_broken_certs(db)

        total = len(cases) + len(usages) + len(broken)
        run.tasks_found = total
        db.commit()
        publish_event("cycle_started", run_id=run.id, trigger=trigger, tasks_found=total)

        resolved = skipped = failed = 0

        # ── Process cases ──
        for case in cases:
            ctx = _build_case_context(case, db)
            ok = _process_task(db, run, AgentTaskType.REVIEW_CASE, "case", case.id, ctx, model,
                                cfg.auto_review_threshold, cfg.auto_dismiss_threshold)
            if ok:
                resolved += 1
            else:
                # check if skipped
                last_task = db.query(AgentTask).filter(
                    AgentTask.run_id == run.id,
                    AgentTask.entity_id == case.id,
                ).order_by(AgentTask.created_at.desc()).first()
                if last_task and last_task.status == AgentTaskStatus.SKIPPED:
                    skipped += 1
                else:
                    failed += 1

        # ── Process usage requests ──
        for req in usages:
            ctx = _build_usage_context(req, db)
            ok = _process_task(db, run, AgentTaskType.AUTO_DENY_USAGE, "usage_request", req.id, ctx, model,
                                cfg.auto_review_threshold, cfg.auto_dismiss_threshold)
            if ok:
                resolved += 1
            else:
                skipped += 1

        # ── Process broken certs ──
        for content in broken:
            ctx = _build_phantom_context(content)
            ok = _process_task(db, run, AgentTaskType.REGENERATE_PHANTOM, "original_content", content.id, ctx, model,
                                cfg.auto_review_threshold, cfg.auto_dismiss_threshold)
            if ok:
                resolved += 1
            else:
                skipped += 1

        run.tasks_resolved = resolved
        run.tasks_skipped  = skipped
        run.tasks_failed   = failed
        run.status         = AgentRunStatus.COMPLETED
        run.finished_at    = datetime.now(timezone.utc)
        db.commit()

        # Closed-loop feedback step: see how the agent's own recent decisions
        # held up against staff overrides, nudge the thresholds accordingly.
        retuned = retune_thresholds(db, cfg)

        publish_event("cycle_completed", run_id=run.id, tasks_found=total, tasks_resolved=resolved,
                      tasks_skipped=skipped, tasks_failed=failed, retuned=retuned)

        log.info(
            "agent run=%s trigger=%s found=%d resolved=%d skipped=%d failed=%d",
            run.id, trigger, total, resolved, skipped, failed,
        )
        return {
            "run_id": run.id,
            "trigger": trigger,
            "tasks_found": total,
            "tasks_resolved": resolved,
            "tasks_skipped": skipped,
            "tasks_failed": failed,
            "status": "completed",
        }

    except Exception as exc:
        log.exception("agent run %s crashed: %s", run.id, exc)
        run.status = AgentRunStatus.FAILED
        run.error  = str(exc)
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        return {"run_id": run.id, "status": "failed", "error": str(exc)}
    finally:
        db.close()


# ── Background loop ───────────────────────────────────────────────────────────

class AgentLoop:
    """Asyncio background loop that runs the agent on a configurable interval."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="likenessguard-agent")
        log.info("agent: background loop started")

    def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
        log.info("agent: background loop stopped")

    @property
    def is_running(self) -> bool:
        return self._running and (self._task is not None) and not self._task.done()

    async def _loop(self) -> None:
        while self._running:
            try:
                # Read interval from DB config
                db: Session = SessionLocal()
                try:
                    cfg = db.query(AgentConfig).filter(AgentConfig.owner_id.is_(None)).first()
                    interval = cfg.scan_interval_minutes if cfg else _DEFAULT_INTERVAL_MINUTES
                finally:
                    db.close()

                # Run in a thread so it doesn't block the event loop
                await asyncio.get_event_loop().run_in_executor(
                    None, lambda: run_agent_cycle("scheduled")
                )
                await asyncio.sleep(interval * 60)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                log.exception("agent loop error: %s — retrying in 60s", exc)
                await asyncio.sleep(60)


# ── Singleton ─────────────────────────────────────────────────────────────────

_loop_instance: AgentLoop | None = None


def get_agent_loop() -> AgentLoop:
    global _loop_instance
    if _loop_instance is None:
        _loop_instance = AgentLoop()
    return _loop_instance
