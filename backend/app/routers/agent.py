"""
AI Agent REST API — control and monitor the closed-loop agent.

Endpoints:
  POST /api/v1/agent/run          — trigger a manual run now
  GET  /api/v1/agent/status       — agent loop state + latest run summary
  GET  /api/v1/agent/runs         — paginated run history
  GET  /api/v1/agent/tasks        — paginated task history (filterable)
  GET  /api/v1/agent/config       — get current agent configuration
  PUT  /api/v1/agent/config       — update agent configuration
  POST /api/v1/agent/start        — start the background loop
  POST /api/v1/agent/stop         — stop the background loop
  WS   /api/v1/agent/ws           — live feed of the agent's decisions as they happen
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import AgentConfig, AgentRun, AgentRunStatus, AgentTask, AgentTaskStatus
from ..security import get_current_user, require_role
from ..models import Role, User
from ..services.agent import get_agent_loop
from ..services.agent.agent_core import run_agent_cycle
from ..services.agent.agent_events import CHANNEL as AGENT_EVENTS_CHANNEL

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])

AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]
AnyUser   = Annotated[User, Depends(get_current_user)]


# ── Schemas ───────────────────────────────────────────────────────────────────

class AgentConfigUpdate(BaseModel):
    enabled: Optional[bool]                 = None
    auto_review_threshold: Optional[float]  = Field(None, ge=0.0, le=1.0)
    auto_dismiss_threshold: Optional[float] = Field(None, ge=0.0, le=1.0)
    auto_deny_repeat_offenders: Optional[bool] = None
    auto_dmca_draft: Optional[bool]         = None
    scan_interval_minutes: Optional[int]    = Field(None, ge=1, le=1440)
    model: Optional[str]                    = None


class AgentConfigOut(BaseModel):
    id: str
    enabled: bool
    auto_review_threshold: float
    auto_dismiss_threshold: float
    auto_deny_repeat_offenders: bool
    auto_dmca_draft: bool
    scan_interval_minutes: int
    model: str
    updated_at: datetime

    class Config:
        from_attributes = True


class AgentRunOut(BaseModel):
    id: str
    trigger: str
    status: str
    tasks_found: int
    tasks_resolved: int
    tasks_skipped: int
    tasks_failed: int
    error: Optional[str]
    started_at: datetime
    finished_at: Optional[datetime]

    class Config:
        from_attributes = True


class AgentTaskOut(BaseModel):
    id: str
    run_id: str
    task_type: str
    entity_type: str
    entity_id: str
    status: str
    reasoning: Optional[str]
    action_taken: Optional[str]
    confidence: Optional[float]
    created_at: datetime
    resolved_at: Optional[datetime]
    overridden: bool
    overridden_at: Optional[datetime]

    class Config:
        from_attributes = True


class AgentStatusOut(BaseModel):
    loop_running: bool
    latest_run: Optional[AgentRunOut]
    total_runs: int
    total_tasks_resolved: int


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_or_create_config(db: Session) -> AgentConfig:
    cfg = db.query(AgentConfig).filter(AgentConfig.owner_id.is_(None)).first()
    if not cfg:
        cfg = AgentConfig()
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/status", response_model=AgentStatusOut, summary="Agent loop status and latest run")
def agent_status(user: AnyUser, db: Session = Depends(get_db)):
    loop = get_agent_loop()
    latest = db.query(AgentRun).order_by(AgentRun.started_at.desc()).first()
    total_runs = db.query(AgentRun).count()
    total_resolved = (
        db.query(AgentRun)
        .with_entities(__import__("sqlalchemy").func.sum(AgentRun.tasks_resolved))
        .scalar() or 0
    )
    return AgentStatusOut(
        loop_running=loop.is_running,
        latest_run=AgentRunOut.model_validate(latest) if latest else None,
        total_runs=total_runs,
        total_tasks_resolved=int(total_resolved),
    )


@router.post("/run", response_model=AgentRunOut, summary="Trigger an immediate agent run")
def trigger_run(user: AnyUser, db: Session = Depends(get_db)):
    """Start one agent cycle right now (runs in this request thread — may take a few seconds)."""
    result = run_agent_cycle(trigger="manual")
    run = db.get(AgentRun, result["run_id"])
    if not run:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Run record not found")
    return AgentRunOut.model_validate(run)


@router.get("/runs", response_model=list[AgentRunOut], summary="Paginated agent run history")
def list_runs(
    user: AnyUser,
    db: Session = Depends(get_db),
    limit: int  = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    runs = db.query(AgentRun).order_by(AgentRun.started_at.desc()).offset(offset).limit(limit).all()
    return [AgentRunOut.model_validate(r) for r in runs]


@router.get("/tasks", response_model=list[AgentTaskOut], summary="Paginated task history")
def list_tasks(
    user: AnyUser,
    db: Session = Depends(get_db),
    run_id:      Optional[str] = Query(None),
    task_type:   Optional[str] = Query(None),
    task_status: Optional[str] = Query(None, alias="status"),
    entity_id:   Optional[str] = Query(None),
    limit:  int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    q = db.query(AgentTask)
    if run_id:      q = q.filter(AgentTask.run_id == run_id)
    if task_type:   q = q.filter(AgentTask.task_type == task_type)
    if task_status: q = q.filter(AgentTask.status == task_status)
    if entity_id:   q = q.filter(AgentTask.entity_id == entity_id)
    tasks = q.order_by(AgentTask.created_at.desc()).offset(offset).limit(limit).all()
    return [AgentTaskOut.model_validate(t) for t in tasks]


@router.get("/config", response_model=AgentConfigOut, summary="Get agent configuration")
def get_config(user: AnyUser, db: Session = Depends(get_db)):
    return AgentConfigOut.model_validate(_get_or_create_config(db))


@router.put("/config", response_model=AgentConfigOut, summary="Update agent configuration")
def update_config(
    update: AgentConfigUpdate,
    user: AdminUser,
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db)
    for field, value in update.model_dump(exclude_none=True).items():
        setattr(cfg, field, value)
    cfg.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cfg)
    return AgentConfigOut.model_validate(cfg)


@router.post("/start", summary="Start the agent background loop (admin only)")
def start_loop(user: AdminUser):
    loop = get_agent_loop()
    if loop.is_running:
        return {"status": "already_running"}
    loop.start()
    return {"status": "started"}


@router.post("/stop", summary="Stop the agent background loop (admin only)")
def stop_loop(user: AdminUser):
    loop = get_agent_loop()
    if not loop.is_running:
        return {"status": "already_stopped"}
    loop.stop()
    return {"status": "stopped"}


# ── Chat ──────────────────────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class ChatOut(BaseModel):
    reply: str
    source: str  # "anthropic" | "groq" | "rules" — which brain answered


@router.post("/chat", response_model=ChatOut, summary="Ask the agent a plain-language question")
def chat(body: ChatIn, user: AnyUser, db: Session = Depends(get_db)):
    from ..services.agent.agent_chat import reply as agent_chat_reply  # local import avoids load at module import time
    result = agent_chat_reply(
        db, user, body.message,
        history=[m.model_dump() for m in body.history],
    )
    return ChatOut(reply=result["reply"], source=result["source"])


# ── Live feed ─────────────────────────────────────────────────────────────────

@router.websocket("/ws")
async def agent_live_feed(websocket: WebSocket, token: str, db: Session = Depends(get_db)) -> None:
    """Live feed of the agent's own decisions as they happen.

    Auth: pass the access token as ?token=... — a browser WebSocket can't
    set an Authorization header, so this takes the same JWT the REST
    endpoints accept as a query parameter instead. Any authenticated user
    can watch, same as the rest of the Agent AI page.
    """
    import redis.asyncio as aioredis

    try:
        get_current_user(token=token, db=db)
    except HTTPException:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    client = aioredis.Redis.from_url(settings.redis_url, decode_responses=True)
    pubsub = client.pubsub()
    await pubsub.subscribe(AGENT_EVENTS_CHANNEL)
    try:
        # The agent's scan interval defaults to 30 minutes, so real events
        # can be far apart — a short poll + heartbeat (rather than a plain
        # `async for message in pubsub.listen()`) keeps the connection alive
        # through any idle-timeout proxy sitting in front of this.
        while True:
            message = await pubsub.get_message(timeout=25.0)
            if message and message["type"] == "message":
                await websocket.send_text(message["data"])
            else:
                await websocket.send_json({"type": "heartbeat"})
    except WebSocketDisconnect:
        pass
    finally:
        await pubsub.unsubscribe(AGENT_EVENTS_CHANNEL)
        await pubsub.close()
        await client.close()
