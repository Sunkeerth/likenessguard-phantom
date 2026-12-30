"""
Agent Brain — LangGraph orchestration (preferred path when available).

Why this exists: agent_brain.py's _run_claude_brain and _run_groq_brain were
two separate, nearly-identical hand-rolled API calls — one per provider,
each reimplementing "build messages, call the API, pull the first tool call
out of the response" on its own. That's exactly the kind of ad-hoc
orchestration a real framework replaces: LangGraph gives one explicit,
provider-agnostic graph (state carried through as LangChain messages,
compiled with a checkpointer so a run is inspectable afterward) instead of
two copies of the same logic that only differ in which SDK they call.

This module's graph has one node on purpose. The decision this agent makes
per task is single-turn — "look at this task, pick exactly one tool call" —
not a multi-step ReAct loop; the tool itself is executed afterward, outside
this graph, by agent_tools.py. A bigger graph here would be orchestration
for its own sake. What LangGraph still buys at this size: the same node
works unmodified with either Claude or Groq (swap the bound ChatModel, the
graph doesn't change), and the checkpointer makes each decision replayable
by its thread_id for debugging — both genuine production properties, not
just more code.

Model selection follows the same priority as agent_brain.decide(): Claude
first if ANTHROPIC_API_KEY is set, else Groq's free tier if GROQ_API_KEY is
set. If neither key is set, or langgraph/langchain aren't installed, the
caller's own try/except falls back to the hand-rolled brains and then the
rules engine — this module never needs to handle "no model available"
itself beyond raising, which it does by construction (the ImportError or a
clear RuntimeError propagates straight up).
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph

log = logging.getLogger(__name__)


def _select_model():
    """Same provider priority as agent_brain.decide(): Claude, then Groq."""
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
    groq_key = os.getenv("GROQ_API_KEY", "")

    if anthropic_key:
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model="claude-haiku-5-5", api_key=anthropic_key, max_tokens=512)

    if groq_key:
        from langchain_openai import ChatOpenAI

        # gpt-oss-120b is a reasoning model — see agent_brain.py's _run_groq_brain
        # for why reasoning_effort="low" matters at this token budget.
        return ChatOpenAI(
            model="openai/gpt-oss-120b",
            api_key=groq_key,
            base_url="https://api.groq.com/openai/v1",
            max_tokens=512,
            extra_body={"reasoning_effort": "low"},
        )

    raise RuntimeError("No model provider configured (ANTHROPIC_API_KEY / GROQ_API_KEY both unset)")


def _to_openai_tools(tool_definitions: list[dict]) -> list[dict]:
    """Anthropic-style {name, description, input_schema} -> OpenAI function-calling format.

    LangChain's bind_tools() normalizes this per provider internally, so one
    conversion here is enough for either ChatAnthropic or ChatOpenAI.
    """
    return [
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


def _build_graph(model_with_tools):
    def call_model(state: MessagesState) -> dict:
        return {"messages": [model_with_tools.invoke(state["messages"])]}

    graph = StateGraph(MessagesState)
    graph.add_node("call_model", call_model)
    graph.add_edge(START, "call_model")
    graph.add_edge("call_model", END)
    return graph.compile(checkpointer=MemorySaver())


def run_langgraph_brain(
    task_context: dict[str, Any],
    tool_definitions: list[dict],
    system_prompt: str,
) -> dict[str, Any]:
    """Decide one tool call for `task_context` via a LangGraph-orchestrated model call.

    Returns {"tool": str, "input": dict}, same contract as agent_brain's
    other brains. Raises on any failure — the caller falls back accordingly.
    """
    model = _select_model()
    model_with_tools = model.bind_tools(_to_openai_tools(tool_definitions), tool_choice="required") \
        if hasattr(model, "bind_tools") else model
    app = _build_graph(model_with_tools)

    thread_id = f"{task_context.get('task_type')}:{task_context.get('entity_id')}"
    result = app.invoke(
        {
            "messages": [
                SystemMessage(content=system_prompt),
                HumanMessage(content=(
                    "Here is the task you need to handle:\n\n"
                    f"```json\n{json.dumps(task_context, indent=2, default=str)}\n```\n\n"
                    "Call exactly one tool."
                )),
            ]
        },
        config={"configurable": {"thread_id": thread_id}},
    )

    final: AIMessage = result["messages"][-1]
    if final.tool_calls:
        tc = final.tool_calls[0]
        return {"tool": tc["name"], "input": tc["args"]}
    return {"tool": "skip_task", "input": {"reason": "No tool call from LangGraph-orchestrated model"}}
