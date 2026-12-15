"""Conditional routing logic exports."""

from baseline import is_urgent
from agents.enrichment import MAX_RETRIES
from state import AgentState


MIN_CONFIDENCE = 0.6
MIN_MARGIN = 0.15


def route(state: AgentState) -> str:
    if is_urgent(state["message"]):
        return "escalate"
    decision_scores = dict(state["scores"])
    if any(category != "general" for category in decision_scores):
        decision_scores.pop("general", None)
    ranked = sorted(
        (confidence for _, confidence in decision_scores.values()), reverse=True
    )
    confidence = ranked[0] if ranked else 0.0
    margin = confidence - ranked[1] if len(ranked) > 1 else confidence
    uncertain = (
        state["last_status"] != "ok"
        or confidence < MIN_CONFIDENCE
        or margin < MIN_MARGIN
        or state["category"] == "mixed"
    )
    if uncertain and state["retries"] < MAX_RETRIES:
        return "enrich"
    if state["last_status"] != "ok" or confidence < MIN_CONFIDENCE:
        return "escalate_human"
    if state["category"] == "mixed":
        return "mixed"
    if not state["category"]:
        raise ValueError("PLN triage succeeded without selecting a category")
    return state["category"]