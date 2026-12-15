"""LangGraph implementation of the deterministic triage workflow."""

from langgraph.graph import END, START, StateGraph

from agents.enrichment import enrichment_node
from agents.intake import input_node
from agents.router import route
from agents.triage import triage_node
from baseline import is_urgent
from state import AgentState, AgentStateUpdate, initial_state


CATEGORY_RESPONSES = {
    "billing": "A billing specialist can help with charges, invoices, and refunds.",
    "technical": "Please share the device and steps that led to the technical issue.",
    "general": "Please tell us a little more about the information you need.",
    "complaint": "I’m sorry about your experience. A support specialist will review it.",
    "shipping": "Please provide your order number so we can check its shipping status.",
}


def _category_node(category: str):
    def respond(state: AgentState) -> AgentStateUpdate:
        if state["category"] != category:
            raise ValueError(f"Expected {category} category, got {state['category']}")
        return {
            "action": f"respond_{category}",
            "response": CATEGORY_RESPONSES[category],
            "trace": [category],
        }

    return respond


def escalation_node(state: AgentState) -> AgentStateUpdate:
    if not is_urgent(state["message"]):
        raise ValueError("Only urgent requests can be escalated by this route")
    return {
        "action": "escalate",
        "response": "This request is marked urgent and has been forwarded to a human agent.",
        "trace": ["escalate"],
    }


def human_escalation_node(state: AgentState) -> AgentStateUpdate:
    if state["tool_status"] == "error":
        reason = "The enrichment service failed"
    elif state["last_status"] == "empty":
        reason = "The knowledge base could not classify this request"
    else:
        reason = "The knowledge base was unavailable"
    return {
        "action": "escalate_human",
        "response": f"{reason}. The request has been referred to a human agent.",
        "trace": [
            f"escalate_human: petta={state['last_status']}; tool={state['tool_status']}"
        ],
    }


def mixed_issues_node(state: AgentState) -> AgentStateUpdate:
    if len(state["candidate_categories"]) < 2:
        raise ValueError("Mixed-issues route requires at least two candidates")
    candidates = " and ".join(state["candidate_categories"])
    return {
        "action": "clarify_mixed",
        "response": (
            f"This request appears to involve {candidates} support. "
            "Which issue should we address first?"
        ),
        "trace": [f"mixed: candidates={','.join(state['candidate_categories'])}"],
    }


def output_node(state: AgentState) -> AgentStateUpdate:
    if not state["response"]:
        raise ValueError("Cannot complete a request without a response")
    return {"done": True, "trace": ["output"]}


def create_app():
    builder = StateGraph(AgentState)
    builder.add_node("input", input_node)
    builder.add_node("triage", triage_node)
    builder.add_node("enrich", enrichment_node)
    builder.add_node("billing", _category_node("billing"))
    builder.add_node("technical", _category_node("technical"))
    builder.add_node("general", _category_node("general"))
    builder.add_node("complaint", _category_node("complaint"))
    builder.add_node("shipping", _category_node("shipping"))
    builder.add_node("mixed", mixed_issues_node)
    builder.add_node("escalate", escalation_node)
    builder.add_node("escalate_human", human_escalation_node)
    builder.add_node("output", output_node)

    builder.add_edge(START, "input")
    builder.add_edge("input", "triage")
    builder.add_conditional_edges(
        "triage",
        route,
        {
            "billing": "billing",
            "technical": "technical",
            "general": "general",
            "complaint": "complaint",
            "shipping": "shipping",
            "mixed": "mixed",
            "enrich": "enrich",
            "escalate": "escalate",
            "escalate_human": "escalate_human",
        },
    )
    for category in CATEGORY_RESPONSES:
        builder.add_edge(category, "output")
    builder.add_edge("mixed", "output")
    builder.add_edge("enrich", "triage")
    builder.add_edge("escalate", "output")
    builder.add_edge("escalate_human", "output")
    builder.add_edge("output", END)
    return builder.compile()


app = create_app()


def run(
    message: str, *, force_tool_failure: bool = False
) -> tuple[AgentState, list[str]]:
    state = initial_state(message, force_tool_failure=force_tool_failure)
    node_path: list[str] = []
    final_state: AgentState = initial_state(
        message, force_tool_failure=force_tool_failure
    )
    for update in app.stream(state):
        for node, values in update.items():
            node_path.append(node)
            for key, value in values.items():
                if key == "trace":
                    final_state[key].extend(value)
                else:
                    final_state[key] = value
    return final_state, node_path