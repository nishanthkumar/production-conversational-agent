"""LangGraph agent for the TPS perfume finder.

Architecture: Single-model approach with tool escalation.
- Haiku handles ALL initial responses (fast)
- If Haiku invokes tools, Sonnet processes tool results (smarter reasoning)
"""

import logging
import os
from typing import Annotated, TypedDict

from langchain_aws import ChatBedrockConverse
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from .prompts import PERFUME_FINDER_SYSTEM
from .tools import ALL_TOOLS

logger = logging.getLogger(__name__)


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    user_id: int | None


def _get_model(model_id: str, temperature: float = 0.7):
    return ChatBedrockConverse(
        model=model_id,
        region_name=os.environ.get("AWS_REGION", "us-west-2"),
        temperature=temperature,
        max_tokens=1024,
    )


def _fast_model():
    return _get_model(
        os.environ.get("MODEL_FAST", "us.anthropic.claude-haiku-4-5-20251001-v1:0"),
        temperature=0.5,
    )


def _smart_model():
    return _get_model(
        os.environ.get("MODEL_SMART", "us.anthropic.claude-sonnet-4-6"),
        temperature=0.7,
    )


# ── Nodes ──────────────────────────────────────────────────


def respond(state: AgentState) -> AgentState:
    """Haiku responds with tool access — fast for simple queries,
    can invoke tools for complex ones."""
    model = _fast_model().bind_tools(ALL_TOOLS)
    result = model.invoke(
        [SystemMessage(content=PERFUME_FINDER_SYSTEM)] + state["messages"]
    )
    return {"messages": [result]}


def process_tool_results(state: AgentState) -> AgentState:
    """After tools run, use Sonnet to synthesize a thoughtful response."""
    model = _smart_model().bind_tools(ALL_TOOLS)
    result = model.invoke(
        [SystemMessage(content=PERFUME_FINDER_SYSTEM)] + state["messages"]
    )
    return {"messages": [result]}


def should_use_tools(state: AgentState) -> str:
    """Check if the last AI message has tool calls."""
    last = state["messages"][-1]
    if isinstance(last, AIMessage) and last.tool_calls:
        return "tools"
    return END


# ── Build Graph ────────────────────────────────────────────


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("respond", respond)
    graph.add_node("tools", ToolNode(ALL_TOOLS))
    graph.add_node("synthesize", process_tool_results)

    # Start → Haiku responds
    graph.add_edge(START, "respond")

    # If tools needed → run tools → Sonnet synthesizes
    graph.add_conditional_edges("respond", should_use_tools, {
        "tools": "tools",
        END: END,
    })
    graph.add_edge("tools", "synthesize")

    # Synthesize might call tools again (rare)
    graph.add_conditional_edges("synthesize", should_use_tools, {
        "tools": "tools",
        END: END,
    })

    return graph.compile()


_agent = None


def get_agent():
    global _agent
    if _agent is None:
        _agent = build_graph()
    return _agent
