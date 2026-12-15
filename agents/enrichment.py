"""Enrichment node: fetch one deterministic mock fact source per retry."""

from state import AgentState, AgentStateUpdate
from tools.lookup import lookup_customer_history, lookup_service_status


MAX_RETRIES = 2


def enrichment_node(state: AgentState) -> AgentStateUpdate:
    if state["retries"] >= MAX_RETRIES:
        raise ValueError("Enrichment retry limit has already been reached")

    next_attempt = state["retries"] + 1
    if next_attempt == 1:
        tool_name = "customer_history"
        result = lookup_customer_history(
            state["message"], force_error=state["force_tool_failure"]
        )
    else:
        tool_name = "service_status"
        result = lookup_service_status(
            state["message"], force_error=state["force_tool_failure"]
        )

    new_keywords = result["data"].get("keywords", [])
    if not isinstance(new_keywords, list):
        raise TypeError("Enrichment lookup keywords must be a list")
    accumulated = list(dict.fromkeys(state["enriched_keywords"] + new_keywords))
    strategy = min(next_attempt + 1, 3)
    detail = (
        f"enrich: tool={tool_name}; status={result['status']}; "
        f"strategy={strategy}; added={','.join(new_keywords) or '(none)'}"
    )
    if result["error"]:
        detail += f"; error={result['error']}"
    return {
        "enriched_keywords": accumulated,
        "retries": next_attempt,
        "strategy": strategy,
        "tool_status": result["status"],
        "trace": [detail],
    }