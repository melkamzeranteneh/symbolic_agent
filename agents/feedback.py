"""Store explicitly confirmed cases after graph output."""

from state import AgentState, AgentStateUpdate
from tools.memory import CaseMemory


_CASE_MEMORY = CaseMemory()


def feedback_node(
    state: AgentState, memory: CaseMemory | None = None
) -> AgentStateUpdate:
    confirmed_category = state["confirmed_category"]
    if not confirmed_category:
        return {
            "feedback_status": "skipped",
            "trace": ["feedback: skipped; no confirmed category provided"],
        }

    case_memory = memory or _CASE_MEMORY
    keywords = list(
        dict.fromkeys(state["keywords"] + state["enriched_keywords"])
    )
    saved = case_memory.save_case(
        state["case_id"], keywords, confirmed_category
    )
    status = "saved" if saved else "duplicate"
    return {
        "feedback_status": status,
        "trace": [
            f"feedback: {status}; confirmed_category={confirmed_category}"
        ],
    }