"""Shared state contract for the customer-service graph."""

import operator
from typing import Annotated, TypedDict
from uuid import uuid4


class AgentState(TypedDict):
    case_id: str
    message: str
    confirmed_category: str
    keywords: list[str]
    enriched_keywords: list[str]
    category: str
    candidate_categories: list[str]
    scores: dict[str, tuple[float, float]]
    strategy: int
    action: str
    response: str
    feedback_status: str
    retries: int
    last_status: str
    tool_status: str
    force_tool_failure: bool
    trace: Annotated[list[str], operator.add]
    done: bool


class AgentStateUpdate(TypedDict, total=False):
    case_id: str
    message: str
    confirmed_category: str
    keywords: list[str]
    enriched_keywords: list[str]
    category: str
    candidate_categories: list[str]
    scores: dict[str, tuple[float, float]]
    strategy: int
    action: str
    response: str
    feedback_status: str
    retries: int
    last_status: str
    tool_status: str
    force_tool_failure: bool
    trace: list[str]
    done: bool


def initial_state(
    message: str,
    *,
    force_tool_failure: bool = False,
    confirmed_category: str = "",
) -> AgentState:
    return {
        "case_id": f"case_{uuid4().hex}",
        "message": message,
        "confirmed_category": confirmed_category,
        "keywords": [],
        "enriched_keywords": [],
        "category": "",
        "candidate_categories": [],
        "scores": {},
        "strategy": 1,
        "action": "",
        "response": "",
        "feedback_status": "",
        "retries": 0,
        "last_status": "",
        "tool_status": "",
        "force_tool_failure": force_tool_failure,
        "trace": [],
        "done": False,
    }