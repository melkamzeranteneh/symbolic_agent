"""Rule-based triage node exports."""

from baseline import classify_category, keyword_scores
from state import AgentState, AgentStateUpdate


def triage_node(state: AgentState) -> AgentStateUpdate:
    scores = keyword_scores(state["message"])
    category = classify_category(state["message"])
    return {
        "category": category,
        "keyword_scores": scores,
        "trace": ["triage"],
    }