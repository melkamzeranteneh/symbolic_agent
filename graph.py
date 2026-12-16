"""LangGraph implementation of the deterministic triage workflow."""

from copy import deepcopy
from collections.abc import Callable
from pathlib import Path
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from agents.enrichment import enrichment_node
from agents.feedback import feedback_node
from agents.intake import input_node
from agents.router import route
from agents.triage import triage_node
from baseline import is_urgent
from state import AgentState, AgentStateUpdate, initial_state
from tools.checkpoints import AtomSpaceCheckpointSaver
from tools.memory import CaseMemory


CATEGORY_RESPONSES = {
    "billing": "A billing specialist can help with charges, invoices, and refunds.",
    "technical": "Please share the device and steps that led to the technical issue.",
    "general": "Please tell us a little more about the information you need.",
    "complaint": "I’m sorry about your experience. A support specialist will review it.",
    "shipping": "Please provide your order number so we can check its shipping status.",
}

Node = Callable[[AgentState], AgentStateUpdate]


class CheckpointInjectedFailure(RuntimeError):
    """One-shot test failure raised immediately after a completed graph node."""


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


GRAPH_NODES = frozenset(
    {
        "input",
        "triage",
        "enrich",
        "billing",
        "technical",
        "general",
        "complaint",
        "shipping",
        "mixed",
        "escalate",
        "escalate_human",
        "output",
        "feedback",
    }
)


def create_app(
    memory: CaseMemory | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    fail_after_once: str | None = None,
):
    builder = StateGraph(AgentState)
    failure_injected = False

    def add_node(name: str, action: Node) -> None:
        def guarded_action(state: AgentState) -> AgentStateUpdate:
            nonlocal failure_injected
            if (
                fail_after_once is not None
                and not failure_injected
                and state["trace"]
                and state["trace"][-1].partition(":")[0] == fail_after_once
            ):
                failure_injected = True
                raise CheckpointInjectedFailure(
                    f"Injected failure after node {fail_after_once!r}"
                )
            return action(state)

        builder.add_node(name, guarded_action)

    add_node("input", input_node)
    add_node("triage", triage_node)
    add_node("enrich", enrichment_node)
    add_node("feedback", lambda state: feedback_node(state, memory))
    for category in CATEGORY_RESPONSES:
        add_node(category, _category_node(category))
    add_node("mixed", mixed_issues_node)
    add_node("escalate", escalation_node)
    add_node("escalate_human", human_escalation_node)
    add_node("output", output_node)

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
    builder.add_edge("output", "feedback")
    builder.add_edge("feedback", END)
    return builder.compile(checkpointer=checkpointer)


app = create_app()


def run(
    message: str,
    *,
    force_tool_failure: bool = False,
    confirmed_category: str | None = None,
    memory: CaseMemory | None = None,
) -> tuple[AgentState, list[str]]:
    if confirmed_category is not None and confirmed_category not in CATEGORY_RESPONSES:
        raise ValueError(f"Unknown confirmed category: {confirmed_category!r}")
    state = initial_state(
        message,
        force_tool_failure=force_tool_failure,
        confirmed_category=confirmed_category or "",
    )
    node_path: list[str] = []
    final_state = deepcopy(state)
    graph = app if memory is None else create_app(memory)
    for update in graph.stream(state):
        for node, values in update.items():
            node_path.append(node)
            for key, value in values.items():
                if key == "trace":
                    final_state[key].extend(value)
                else:
                    final_state[key] = value
    return final_state, node_path


def run_with_checkpoint_resume(
    message: str,
    *,
    thread_id: str,
    pause_after: str,
    checkpoint_path: Path | None = None,
    confirmed_category: str | None = None,
    memory: CaseMemory | None = None,
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Persist a paused run in AtomSpace, reopen the saver, and resume it."""
    if not thread_id:
        raise ValueError("A non-empty thread_id is required for checkpointing")
    if pause_after not in GRAPH_NODES or pause_after == "feedback":
        raise ValueError(f"Cannot pause after unknown or terminal node {pause_after!r}")
    if confirmed_category is not None and confirmed_category not in CATEGORY_RESPONSES:
        raise ValueError(f"Unknown confirmed category: {confirmed_category!r}")

    checkpointer = AtomSpaceCheckpointSaver(checkpoint_path)
    config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    if checkpointer.get_tuple(config) is not None:
        raise ValueError(
            f"Thread {thread_id!r} already has a checkpoint; resume it or use a new ID"
        )
    graph = create_app(
        memory=memory,
        checkpointer=checkpointer,
        fail_after_once=pause_after,
    )
    state = initial_state(
        message, confirmed_category=confirmed_category or ""
    )
    first_path: list[str] = []
    failure_injected = False
    try:
        for update in graph.stream(state, config=config):
            first_path.extend(node for node in update if node in GRAPH_NODES)
    except CheckpointInjectedFailure:
        failure_injected = True
    if not failure_injected:
        raise RuntimeError(
            f"Injected failure after node {pause_after!r} was not reached"
        )

    checkpoint = graph.get_state(config)
    if pause_after not in first_path:
        raise RuntimeError(
            f"Checkpoint node {pause_after!r} was not reached; ran {first_path!r}"
        )
    if not checkpoint.next:
        raise RuntimeError("Graph did not pause with resumable work in the checkpoint")

    final_state, resumed_path = resume_checkpointed_run(
        thread_id=thread_id,
        checkpoint_path=checkpoint_path,
        memory=memory,
    )
    return final_state, first_path, resumed_path


def resume_checkpointed_run(
    *,
    thread_id: str,
    checkpoint_path: Path | None = None,
    memory: CaseMemory | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Resume a pending thread from its durable AtomSpace checkpoint."""
    if not thread_id:
        raise ValueError("A non-empty thread_id is required for checkpointing")

    checkpointer = AtomSpaceCheckpointSaver(checkpoint_path)
    config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    if checkpointer.get_tuple(config) is None:
        raise ValueError(f"No checkpoint exists for thread {thread_id!r}")

    graph = create_app(memory=memory, checkpointer=checkpointer)
    resumed_path: list[str] = []
    for update in graph.stream(None, config=config):
        resumed_path.extend(node for node in update if node in GRAPH_NODES)

    final_snapshot = graph.get_state(config)
    if final_snapshot.next:
        raise RuntimeError(
            f"Checkpoint resume did not finish; remaining nodes: {final_snapshot.next!r}"
        )
    return final_snapshot.values, resumed_path