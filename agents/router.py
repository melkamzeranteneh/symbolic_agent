"""Conditional routing logic exports."""

from baseline import is_urgent
from state import AgentState


def route(state: AgentState) -> str:
    if is_urgent(state["message"]):
        return "escalate"
    return state["category"]