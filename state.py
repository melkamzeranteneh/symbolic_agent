"""Shared state contract for the customer-service graph."""

import operator
from typing import Annotated, TypedDict


class AgentState(TypedDict):
    message: str
    keywords: list[str]
    category: str
    scores: dict[str, tuple[float, float]]
    keyword_scores: dict[str, int]
    strategy: int
    action: str
    response: str
    retries: int
    last_status: str
    trace: Annotated[list[str], operator.add]
    done: bool


class AgentStateUpdate(TypedDict, total=False):
    message: str
    keywords: list[str]
    category: str
    scores: dict[str, tuple[float, float]]
    keyword_scores: dict[str, int]
    strategy: int
    action: str
    response: str
    retries: int
    last_status: str
    trace: list[str]
    done: bool


def initial_state(message: str) -> AgentState:
    return {
        "message": message,
        "keywords": [],
        "category": "",
        "scores": {},
        "keyword_scores": {},
        "strategy": 1,
        "action": "",
        "response": "",
        "retries": 0,
        "last_status": "",
        "trace": [],
        "done": False,
    }