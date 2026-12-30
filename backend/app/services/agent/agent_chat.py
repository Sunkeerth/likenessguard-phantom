"""
Conversational chat for the LikenessGuard Agent — lets a logged-in user ask the
agent plain-language questions ("what's pending?", "is the agent working?") and
get a plain-language answer, grounded in that user's own live data.

This is a separate code path from agent_brain.decide(): that one is tool-calling
for autonomous case triage. This one is a free-form text reply for the chat
widget. Same provider priority (Anthropic -> Groq -> deterministic fallback),
so it degrades the same honest way the rest of the agent does when no API key
is configured — it still answers from real numbers, just without an LLM.
"""
from __future__ import annotations

import os
from typing import Any

from sqlalchemy.orm import Session

from ...models import AgentRun, Case, CaseStatus, OriginalContent, User

SYSTEM_PROMPT = (
    "You are the LikenessGuard Agent's chat assistant, embedded in the "
    "content-protection dashboard. You answer the logged-in user's questions "
    "about THEIR account: pending cases, protected content, and what the "
    "autonomous agent has been doing. Use only the live stats given to you — "
    "never invent numbers. Keep replies under 40 words, one short paragraph, "
    "plain conversational text with no markdown, suitable to be read aloud by "
    "a screen reader or speech synthesizer. If asked to take an action "
    "(block/allow/delete), say you can't act directly yet and point to the "
    "right page (Cases, My Content, Protect & Post, or Agent AI)."
)
# Keep the LLM reply short and the context/history small — the point is a snappy
# chat widget, not a long-form assistant. Fewer input + output tokens = faster
# time-to-first-token on both providers.
MAX_REPLY_TOKENS = 120
HISTORY_WINDOW = 6


def _build_user_context(db: Session, user: User) -> dict[str, Any]:
    cases = db.query(Case).filter(Case.owner_id == user.id)
    latest_run = db.query(AgentRun).order_by(AgentRun.started_at.desc()).first()
    return {
        "user_name": user.full_name,
        "role": user.role,
        "cases_total": cases.count(),
        "cases_awaiting_decision": cases.filter(Case.status == CaseStatus.AWAITING_OWNER).count(),
        "originals_protected": db.query(OriginalContent).filter(OriginalContent.owner_id == user.id).count(),
        "agent_last_run_status": latest_run.status if latest_run else "never run",
        "agent_last_run_resolved": latest_run.tasks_resolved if latest_run else 0,
    }


def _call_anthropic(api_key: str, context: dict, history: list[dict], message: str) -> str:
    import anthropic  # type: ignore[import]

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=MAX_REPLY_TOKENS,
        system=f"{SYSTEM_PROMPT}\n\nLive account stats (JSON): {context}",
        messages=[*history[-HISTORY_WINDOW:], {"role": "user", "content": message}],
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def _call_groq(api_key: str, context: dict, history: list[dict], message: str) -> str:
    from openai import OpenAI  # type: ignore[import]

    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    messages = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\nLive account stats (JSON): {context}"},
        *history[-HISTORY_WINDOW:],
        {"role": "user", "content": message},
    ]
    # gpt-oss-120b is a reasoning model — it burns completion tokens on a hidden
    # "reasoning" pass before the visible reply. reasoning_effort="low" keeps
    # that pass tiny so MAX_REPLY_TOKENS is spent on the actual answer, not
    # invisible scratch work (verified: default effort returns empty content
    # at this token budget).
    resp = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=messages,
        max_tokens=MAX_REPLY_TOKENS,
        reasoning_effort="low",
    )
    return (resp.choices[0].message.content or "").strip()


def _fallback_reply(context: dict, message: str) -> str:
    """No LLM key configured — still answer the common questions, from real numbers."""
    m = message.lower()
    if any(k in m for k in ("pending", "action", "awaiting", "decide", "review")):
        n = context["cases_awaiting_decision"]
        return (f"You have {n} case{'s' if n != 1 else ''} waiting for your decision right now — check the Cases page."
                if n else "Nothing is waiting on you right now — all clear.")
    if any(k in m for k in ("agent", "running", "working", "auto")):
        status = context["agent_last_run_status"]
        resolved = context["agent_last_run_resolved"]
        return (f"The agent's last run is '{status}' and it auto-resolved {resolved} task(s). "
                "See the full history on the Agent AI page.")
    if any(k in m for k in ("protect", "watermark", "content", "original")):
        n = context["originals_protected"]
        return f"You have {n} piece{'s' if n != 1 else ''} of protected content registered. Add more from Protect & Post."
    if any(k in m for k in ("case", "total", "how many")):
        return f"You have {context['cases_total']} case(s) total, {context['cases_awaiting_decision']} needing your decision."
    if any(k in m for k in ("hello", "hi", "hey")):
        return f"Hey {context['user_name'].split(' ')[0]}! Ask me about your pending cases, protected content, or the agent's activity."
    if any(k in m for k in ("thanks", "thank you", "cheers")):
        return "Anytime! I'm here whenever you want a status check."
    if any(k in m for k in ("download", "certificate", "cert")):
        return "Downloads and certificates live on the My Content page — every protected item has its own Download and Certificate buttons."
    if any(k in m for k in ("usage", "publish", "posting", "repost")):
        return "Anyone trying to post your protected content shows up on the Publish Requests page, where you can Allow or Block."
    return (
        "I can tell you about your pending cases, protected content, or what the agent has been "
        "doing — try \"what's pending?\" or \"is the agent working?\". For open-ended conversation, "
        "ask an admin to set ANTHROPIC_API_KEY or GROQ_API_KEY on the server."
    )


def reply(db: Session, user: User, message: str, history: list[dict] | None = None) -> dict[str, Any]:
    """Return {"reply": str, "source": "anthropic"|"groq"|"rules", "context": {...}}."""
    context = _build_user_context(db, user)
    history = history or []

    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
    groq_key = os.getenv("GROQ_API_KEY", "")

    if anthropic_key:
        try:
            return {"reply": _call_anthropic(anthropic_key, context, history, message), "source": "anthropic", "context": context}
        except Exception:
            pass
    if groq_key:
        try:
            return {"reply": _call_groq(groq_key, context, history, message), "source": "groq", "context": context}
        except Exception:
            pass
    return {"reply": _fallback_reply(context, message), "source": "rules", "context": context}
