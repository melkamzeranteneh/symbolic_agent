"""Rule-based triage node exports."""

from baseline import CATEGORY_PRIORITY, extract_synonym_keywords, is_urgent
from state import AgentState, AgentStateUpdate
from tools.petta import PettaEngine


_PETTA = PettaEngine()


def triage_node(state: AgentState) -> AgentStateUpdate:
    if is_urgent(state["message"]):
        return {
            "last_status": "skipped",
            "trace": ["triage: skipped PeTTa query for urgent request"],
        }

    query_keywords = list(
        dict.fromkeys(state["keywords"] + state["enriched_keywords"])
    )
    if state["strategy"] >= 3:
        query_keywords.extend(extract_synonym_keywords(state["message"]))
    result = _PETTA.query(state["case_id"], query_keywords)
    scores = {
        atom["value"]: (atom["strength"], atom["confidence"])
        for atom in result["results"]
        if atom["predicate"] == "category"
    }
    specific_candidates = [
        name for name in CATEGORY_PRIORITY if name != "general" and name in scores
    ]
    candidates = specific_candidates or (
        ["general"] if "general" in scores else []
    )
    if len(candidates) > 1:
        category = "mixed"
    elif candidates:
        category = candidates[0]
    else:
        category = ""
        if scores:
            category = max(
                scores,
                key=lambda item: (
                    scores[item][1],
                    scores[item][0],
                    -CATEGORY_PRIORITY.index(item),
                ),
            )
    score_trace = ",".join(
        f"{name}={scores[name][0]:.3f}/{scores[name][1]:.3f}"
        for name in CATEGORY_PRIORITY
        if name in scores
    ) or "(none)"
    detail = (
        f"triage: strategy={state['strategy']}; status={result['status']}; "
        f"category={category or '(none)'}; facts={','.join(query_keywords) or '(none)'}; "
        f"scores={score_trace}"
    )
    if result["error"]:
        detail += f"; error={result['error']}"
    return {
        "category": category,
        "candidate_categories": candidates,
        "scores": scores,
        "last_status": result["status"],
        "trace": [detail],
    }