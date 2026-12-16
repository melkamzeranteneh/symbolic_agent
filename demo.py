"""Run a small set of customer-service triage examples."""

from uuid import uuid4

from graph import run, run_with_checkpoint_resume


EXAMPLES = (
    ("I was charged twice this month", False),
    ("The app crashes when I open it", False),
    ("What are your opening hours?", False),
    ("This is unacceptable, worst service ever", False),
    ("My refund failed with an error", False),
    ("I can't log in to pay my invoice", False),
    ("Where is my package delivery?", False),
    ("This is urgent: I cannot access my account", False),
    ("customer-1042", False),
    ("My screen keeps freezing", False),
    ("customer-1042", True),
)


def main() -> None:
    for message, force_tool_failure in EXAMPLES:
        state, path = run(message, force_tool_failure=force_tool_failure)
        category = state["category"] or "(not classified)"
        print(f"Message: {message}")
        print(f"Path: {' -> '.join(path)}")
        print(f"Category: {category} | Action: {state['action']}")
        if state["retries"]:
            print(
                f"Retries: {state['retries']} | Strategy: {state['strategy']} "
                f"| Tool status: {state['tool_status']}"
            )
        print(f"Response: {state['response']}\n")

    state, paused_path, resumed_path = run_with_checkpoint_resume(
        "I was charged twice this month",
        thread_id=f"triage-demo-{uuid4().hex}",
        pause_after="billing",
    )
    print("Checkpoint recovery:")
    print(f"Failed after: {' -> '.join(paused_path)}")
    print(f"Resumed: {' -> '.join(resumed_path)}")
    print(f"Final response: {state['response']}\n")


if __name__ == "__main__":
    main()