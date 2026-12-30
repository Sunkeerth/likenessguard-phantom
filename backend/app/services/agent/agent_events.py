"""
Agent Events — live pub/sub feed of the closed-loop agent's own activity.

Why Redis and not an in-process broadcast: run_agent_cycle() runs
synchronously today, inside the same process as the API — an in-process
queue would technically work right now. Redis pub/sub is still the right
choice: it's already running in this stack as Celery's broker, it's the
tool the project's own reference guide calls out for "low-latency...
streams and transient coordination," and it means the live dashboard keeps
working unchanged if the agent loop is ever moved to its own worker
process (scans already run in one, via Celery).

publish_event() is deliberately best-effort: a dashboard being closed, or
Redis being briefly unavailable, must never be able to break an agent
decision. The WebSocket side (routers/agent.py) subscribes to the same
channel with the async redis client.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

import redis

from ...config import settings

log = logging.getLogger(__name__)

CHANNEL = "agent:events"

_client: redis.Redis | None = None


def _get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2)
    return _client


def publish_event(event_type: str, **data: Any) -> None:
    """Publish one step of the agent's live flow. Never raises."""
    try:
        payload = {"type": event_type, "at": datetime.now(timezone.utc).isoformat(), **data}
        _get_client().publish(CHANNEL, json.dumps(payload, default=str))
    except Exception as exc:
        log.debug("agent events: publish failed (%s) — continuing without it", exc)
