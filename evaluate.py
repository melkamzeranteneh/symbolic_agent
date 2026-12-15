"""Compare the LangGraph/PLN agent with the fixed keyword baseline."""

import json
from pathlib import Path
from statistics import fmean
from typing import Any, Literal, TypedDict

from baseline import classify
from graph import run


ROOT = Path(__file__).resolve().parent
LABELLED_SET = ROOT / "tests" / "labelled_set.json"
SHOWCASE_ID = "unseen-freezing"
VALID_CATEGORIES = {
    "billing",
    "technical",
    "shipping",
    "complaint",
    "general",
    "mixed",
    "escalate",
    "escalate_human",
}
VALID_GROUPS = {
    "clear",
    "ambiguous",
    "contradictory",
    "no_evidence",
    "urgent",
    "unseen",
}


class LabelledCase(TypedDict):
    id: str
    message: str
    expected_category: str
    acceptable_categories: list[str]
    group: str


class EvaluationRow(TypedDict):
    id: str
    message: str
    group: str
    expected: str
    acceptable: list[str]
    baseline: str
    agent: str
    agent_steps: int
    trace: list[str]


def load_labelled_set(path: Path = LABELLED_SET) -> list[LabelledCase]:
    with path.open(encoding="utf-8") as labelled_file:
        raw: Any = json.load(labelled_file)
    if not isinstance(raw, list) or not raw:
        raise ValueError("The labelled set must be a non-empty JSON list")

    cases: list[LabelledCase] = []
    seen_ids: set[str] = set()
    for index, value in enumerate(raw):
        if not isinstance(value, dict):
            raise ValueError(f"Labelled case {index} must be a JSON object")
        case_id = value.get("id")
        message = value.get("message")
        expected = value.get("expected_category")
        acceptable = value.get("acceptable_categories")
        group = value.get("group")
        if not isinstance(case_id, str) or not case_id:
            raise ValueError(f"Labelled case {index} has no valid id")
        if case_id in seen_ids:
            raise ValueError(f"Duplicate labelled case id: {case_id}")
        if not isinstance(message, str) or not message.strip():
            raise ValueError(f"Labelled case {case_id} has no message")
        if not isinstance(expected, str) or expected not in VALID_CATEGORIES:
            raise ValueError(f"Labelled case {case_id} has an invalid expected category")
        if (
            not isinstance(acceptable, list)
            or not acceptable
            or any(
                not isinstance(category, str) or category not in VALID_CATEGORIES
                for category in acceptable
            )
            or expected not in acceptable
        ):
            raise ValueError(f"Labelled case {case_id} has invalid acceptable categories")
        if not isinstance(group, str) or group not in VALID_GROUPS:
            raise ValueError(f"Labelled case {case_id} has an invalid evaluation group")
        seen_ids.add(case_id)
        cases.append(
            {
                "id": case_id,
                "message": message,
                "message": message,
                "expected_category": expected,
                "acceptable_categories": acceptable,
                "group": group,
            }
        )
    return cases


def predict_agent(message: str) -> tuple[str, list[str], list[str]]:
    state, path = run(message)
    if state["action"] == "escalate":
        prediction = "escalate"
    elif state["action"] == "escalate_human":
        prediction = "escalate_human"
    else:
        prediction = state["category"]
    return prediction, path, state["trace"]


def evaluate(cases: list[LabelledCase]) -> list[EvaluationRow]:
    rows: list[EvaluationRow] = []
    for case in cases:
        agent_prediction, path, trace = predict_agent(case["message"])
        rows.append(
            {
                "id": case["id"],
                "message": case["message"],
                "group": case["group"],
                "expected": case["expected_category"],
                "acceptable": case["acceptable_categories"],
                "baseline": classify(case["message"]),
                "agent": agent_prediction,
                "agent_steps": len(path),
                "trace": trace,
            }
        )
    return rows


def accuracy(
    rows: list[EvaluationRow],
    predictor: Literal["agent", "baseline"],
    *,
    group: str | None = None,
    accepted: bool = False,
) -> tuple[int, int]:
    selected = [row for row in rows if group is None or row["group"] == group]
    correct = sum(
        row[predictor] in row["acceptable"]
        if accepted
        else row[predictor] == row["expected"]
        for row in selected
    )
    return correct, len(selected)


def _format_accuracy(
    rows: list[EvaluationRow],
    predictor: Literal["agent", "baseline"],
    **filters: Any,
) -> str:
    correct, total = accuracy(rows, predictor, **filters)
    return f"{correct}/{total} ({correct / total:.1%})" if total else "n/a"


def print_report(rows: list[EvaluationRow]) -> None:
    print(f"Labelled cases: {len(rows)}")
    print()
    print("| Metric | Fixed workflow | Agent |")
    print("|---|---:|---:|")
    print(
        "| Overall exact accuracy | "
        f"{_format_accuracy(rows, 'baseline')} | "
        f"{_format_accuracy(rows, 'agent')} |"
    )
    print(
        "| Clear-case accuracy | "
        f"{_format_accuracy(rows, 'baseline', group='clear')} | "
        f"{_format_accuracy(rows, 'agent', group='clear')} |"
    )
    print(
        "| Ambiguous exact accuracy | "
        f"{_format_accuracy(rows, 'baseline', group='ambiguous')} | "
        f"{_format_accuracy(rows, 'agent', group='ambiguous')} |"
    )
    print(
        "| Ambiguous acceptable accuracy | "
        f"{_format_accuracy(rows, 'baseline', group='ambiguous', accepted=True)} | "
        f"{_format_accuracy(rows, 'agent', group='ambiguous', accepted=True)} |"
    )
    print(
        "| Contradictory acceptable accuracy | "
        f"{_format_accuracy(rows, 'baseline', group='contradictory', accepted=True)} | "
        f"{_format_accuracy(rows, 'agent', group='contradictory', accepted=True)} |"
    )
    print(
        "| Urgent escalation | "
        f"{_format_accuracy(rows, 'baseline', group='urgent')} | "
        f"{_format_accuracy(rows, 'agent', group='urgent')} |"
    )

    unknown_cases = [row for row in rows if row["group"] == "no_evidence"]
    agent_human = sum(row["agent"] == "escalate_human" for row in unknown_cases)
    baseline_fallback = sum(row["baseline"] == "general" for row in unknown_cases)
    print(
        "| No-evidence behavior | "
        f"general fallback {baseline_fallback}/{len(unknown_cases)} | "
        f"human escalation {agent_human}/{len(unknown_cases)} |"
    )
    print(
        "| Average steps per inquiry | "
        f"1.0 | {fmean(row['agent_steps'] for row in rows):.2f} |"
    )

    state, _ = run("unrecognized failure probe", force_tool_failure=True)
    print(
        "\nInjected lookup-failure probe: "
        f"action={state['action']}, retries={state['retries']}, "
        f"tool_status={state['tool_status']}."
    )
    if state["action"] != "escalate_human":
        raise RuntimeError("Injected tool-failure probe did not escalate to a human")

    showcase = next((row for row in rows if row["id"] == SHOWCASE_ID), None)
    if showcase is None:
        raise ValueError(f"Misclassification showcase {SHOWCASE_ID!r} is missing")
    print("\nMisclassification and manual rule fix:")
    print(f"  Inquiry: {showcase['message']}")
    print(f"  Expected: {showcase['expected']}")
    print(f"  Fixed workflow before strategy-3 synonym rules: {showcase['baseline']}")
    print(f"  Agent after strategy-3 synonym rules: {showcase['agent']}")
    for entry in showcase["trace"]:
        if entry.startswith("triage:"):
            print(f"  Fired-rule evidence: {entry}")


def main() -> None:
    labelled_cases = load_labelled_set()
    rows = evaluate(labelled_cases)
    print_report(rows)


if __name__ == "__main__":
    main()
