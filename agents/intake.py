"""Input handling node exports."""

from baseline import extract_keywords
from state import AgentState, AgentStateUpdate


def input_node(state: AgentState) -> AgentStateUpdate:
    message = state["message"].strip()
    keywords = extract_keywords(message)
    return {
        "message": message,
        "keywords": keywords,
        "trace": [f"input: matched={','.join(keywords) or '(none)'}"],
    }