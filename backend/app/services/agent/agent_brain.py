"""
Agent Brain — decision engine for the LikenessGuard AI agent.

Two modes, auto-selected:
  1. Claude AI (claude-haiku-5-5)   — when ANTHROPIC_API_KEY is set in .env
                                      Uses real tool calling. Best decisions.
  2. Rules engine (free, no API)    — when no key is configured.
                                      Uses PHANTOM similarity scores + heuristics.
                                      Still handles 90%+ of clear cases automatically.

To use Groq (free, 14,400 req/day) instead of Anthropic, install:
  pip install openai
And set in .env:
  GROQ_API_KEY=your_key
"""
from __future__ import annotations

import json
import logging
from typing import Any

log = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _build_system_prompt(review_threshold: float, dismiss_threshold: float) -> str:
    # These two numbers come from AgentConfig, not a hardcoded guess — they're the
    # same thresholds agent_tuning.py nudges over time based on how often staff
    # overrides the agent's own decisions. Keeping the prompt in sync with the DB
    # value is what makes that feedback loop actually change behavior.
    return (
        "You are the LikenessGuard AI Agent — an autonomous content-protection system. "
        "Your job is to review pending cases, usage requests, and content certificates, "
        "then take the most appropriate action using the tools available to you.\n\n"
        "Decision guidelines:\n"
        f"- review_case APPROVE: similarity ≥ {review_threshold:.2f}, or strong PHANTOM match, or repeat offender\n"
        f"- review_case DISMISS: similarity ≤ {dismiss_threshold:.2f}, no PHANTOM match, likely false positive\n"
        f"- review_case SKIP: borderline similarity ({dismiss_threshold:.2f}–{review_threshold:.2f}), ambiguous evidence\n"
        "- auto_deny_usage_request: uploader has 2+ prior violations, or the request "
        "clearly violates the owner's stated terms (ai_training: prohibited, etc.)\n"
        "- regenerate_phantom_cert: manifest is None, or type ≠ likenessguard.ownership.v3, "
        "or phantom key is missing\n\n"
        "Always call exactly ONE tool per task. Be conservative — when in doubt, skip."
    )


# ── Claude AI brain ───────────────────────────────────────────────────────────

def _run_claude_brain(
    task_context: dict[str, Any],
    tool_definitions: list[dict],
    model: str,
    api_key: str,
    review_threshold: float,
    dismiss_threshold: float,
) -> dict[str, Any]:
    """Call Claude with tool use and return the first tool call result."""
    try:
        import anthropic  # type: ignore[import]
    except ImportError:
        raise RuntimeError(
            "anthropic package not installed — run: pip install anthropic\n"
            "Or leave ANTHROPIC_API_KEY unset to use the free rules engine."
        )

    client = anthropic.Anthropic(api_key=api_key)

    user_message = (
        "Here is the task you need to handle:\n\n"
        f"```json\n{json.dumps(task_context, indent=2, default=str)}\n```\n\n"
        "Call the most appropriate tool to handle this task."
    )

    response = client.messages.create(
        model=model,
        max_tokens=512,
        system=_build_system_prompt(review_threshold, dismiss_threshold),
        tools=tool_definitions,
        tool_choice={"type": "any"},
        messages=[{"role": "user", "content": user_message}],
    )

    for block in response.content:
        if block.type == "tool_use":
            return {"tool": block.name, "input": block.input}

    # Fallback if no tool was called (shouldn't happen with tool_choice=any)
    return {"tool": "skip_task", "input": {"reason": "No tool selected by model"}}


# ── Groq brain (free alternative) ────────────────────────────────────────────

def _run_groq_brain(
    task_context: dict[str, Any],
    tool_definitions: list[dict],
    api_key: str,
    review_threshold: float,
    dismiss_threshold: float,
) -> dict[str, Any]:
    """Call Groq (openai/gpt-oss-120b) using the OpenAI-compatible endpoint."""
    try:
        from openai import OpenAI  # type: ignore[import]
    except ImportError:
        raise RuntimeError("openai package not installed — run: pip install openai")

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.groq.com/openai/v1",
    )

    # Convert Anthropic tool format → OpenAI tool format
    openai_tools = [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in tool_definitions
    ]

    messages = [
        {"role": "system", "content": _build_system_prompt(review_threshold, dismiss_threshold)},
        {
            "role": "user",
            "content": (
                f"Handle this task:\n\n```json\n"
                f"{json.dumps(task_context, indent=2, default=str)}\n```\n\n"
                "Call exactly one tool."
            ),
        },
    ]

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=messages,
        tools=openai_tools,
        tool_choice="required",
        max_tokens=512,
        reasoning_effort="low",
    )

    msg = response.choices[0].message
    if msg.tool_calls:
        tc = msg.tool_calls[0]
        return {
            "tool": tc.function.name,
            "input": json.loads(tc.function.arguments),
        }
    return {"tool": "skip_task", "input": {"reason": "No tool call from Groq model"}}


# ── Rules engine (completely free, no API) ────────────────────────────────────

def _run_rules_engine(
    task_context: dict[str, Any],
    review_threshold: float,
    dismiss_threshold: float,
) -> dict[str, Any]:
    """
    Deterministic rules-based decision engine — no LLM required.

    Uses PHANTOM similarity scores, case age, and usage request history
    to make a decision. Handles ~90% of clear-cut cases automatically.
    """
    task_type = task_context.get("task_type")

    if task_type == "review_case":
        sim = float(task_context.get("similarity", 0.5))
        phantom = task_context.get("phantom_match", False)
        repeat = task_context.get("repeat_offender", False)
        # A strong PHANTOM match is treated as corroborating evidence, so it can
        # tip an approval a bit below the plain-similarity bar — but never below
        # the dismiss threshold, and never by more than 0.15.
        phantom_assisted = max(dismiss_threshold, review_threshold - 0.15)

        if sim >= review_threshold or (sim >= phantom_assisted and phantom) or repeat:
            return {
                "tool": "review_case",
                "input": {
                    "case_id":    task_context["entity_id"],
                    "decision":   "approve",
                    "reasoning":  (
                        f"Rules engine: similarity={sim:.2f}, phantom_match={phantom}, "
                        f"repeat_offender={repeat} → high confidence match"
                    ),
                    "confidence": min(0.95, sim + (0.10 if phantom else 0)),
                },
            }
        elif sim <= dismiss_threshold and not phantom:
            return {
                "tool": "review_case",
                "input": {
                    "case_id":   task_context["entity_id"],
                    "decision":  "dismiss",
                    "reasoning": f"Rules engine: similarity={sim:.2f}, no PHANTOM match → likely false positive",
                    "confidence": 0.80,
                },
            }
        else:
            return {
                "tool": "skip_task",
                "input": {
                    "reason": (
                        f"Rules engine: borderline similarity={sim:.2f} "
                        "— needs human review to decide"
                    ),
                },
            }

    elif task_type == "auto_deny_usage":
        violations = int(task_context.get("prior_violations", 0))
        terms_violated = task_context.get("terms_violated", False)

        if violations >= 2 or terms_violated:
            return {
                "tool": "auto_deny_usage_request",
                "input": {
                    "request_id": task_context["entity_id"],
                    "reasoning": (
                        f"Rules engine: prior_violations={violations}, "
                        f"terms_violated={terms_violated} → auto-deny policy"
                    ),
                    "confidence": 0.90,
                },
            }
        return {"tool": "skip_task", "input": {"reason": "Rules engine: not enough evidence to auto-deny"}}

    elif task_type == "regenerate_phantom":
        return {
            "tool": "regenerate_phantom_cert",
            "input": {
                "content_id": task_context["entity_id"],
                "reasoning": "Rules engine: PHANTOM certificate missing or outdated — regenerating",
            },
        }

    return {"tool": "skip_task", "input": {"reason": f"Rules engine: unknown task_type={task_type}"}}


# ── Public API ────────────────────────────────────────────────────────────────

def decide(
    task_context: dict[str, Any],
    tool_definitions: list[dict],
    model: str = "claude-haiku-5-5",
    review_threshold: float = 0.85,
    dismiss_threshold: float = 0.30,
) -> dict[str, Any]:
    """
    Main entry point. Auto-selects the best available brain.

    review_threshold / dismiss_threshold come from AgentConfig (DB), not a
    hardcoded default here — agent_core.py passes the live values on every
    call, and agent_tuning.py adjusts them based on staff overrides. This is
    what makes the loop closed: the same two numbers drive the LLM prompt AND
    the rules-engine fallback, so a tuning step actually changes behavior
    regardless of which brain is active.

    Priority:
      1. LangGraph-orchestrated call (same Claude/Groq keys, via agent_langgraph.py)
      2. Anthropic Claude, hand-rolled (ANTHROPIC_API_KEY in env)
      3. Groq gpt-oss-120b, hand-rolled (GROQ_API_KEY in env)
      4. Rules engine (always available, free)

    Returns: {"tool": str, "input": dict}
    """
    import os

    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
    groq_key      = os.getenv("GROQ_API_KEY", "")

    if anthropic_key or groq_key:
        try:
            from .agent_langgraph import run_langgraph_brain

            log.debug("agent brain: using LangGraph orchestration")
            result = run_langgraph_brain(
                task_context, tool_definitions,
                _build_system_prompt(review_threshold, dismiss_threshold),
            )
            return {**result, "_brain": "langgraph"}
        except Exception as exc:
            log.warning("agent brain: LangGraph path failed (%s) — falling back to hand-rolled brain", exc)

    if anthropic_key:
        try:
            log.debug("agent brain: using Anthropic Claude (%s)", model)
            result = _run_claude_brain(task_context, tool_definitions, model, anthropic_key,
                                        review_threshold, dismiss_threshold)
            return {**result, "_brain": "claude"}
        except Exception as exc:
            log.warning("agent brain: Claude failed (%s) — falling back to rules engine", exc)

    if groq_key:
        try:
            log.debug("agent brain: using Groq gpt-oss-120b (free)")
            result = _run_groq_brain(task_context, tool_definitions, groq_key,
                                      review_threshold, dismiss_threshold)
            return {**result, "_brain": "groq"}
        except Exception as exc:
            log.warning("agent brain: Groq failed (%s) — falling back to rules engine", exc)

    log.debug("agent brain: using rules engine (free, no API key)")
    return {**_run_rules_engine(task_context, review_threshold, dismiss_threshold), "_brain": "rules"}
