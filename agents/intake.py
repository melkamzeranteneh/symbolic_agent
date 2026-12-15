"""Input handling node exports."""

from baseline import extract_keywords
from state import AgentState, AgentStateUpdate


def input_node(state: AgentState) -> AgentStateUpdate:
    message = state["message"].strip()
    return {
        "message": message,
        "keywords": extract_keywords(message),
        "trace": ["input"],
    }