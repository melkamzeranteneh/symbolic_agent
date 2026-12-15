"""Run a small set of customer-service triage examples."""

from graph import run


EXAMPLES = (
    "I was charged twice this month",
    "The app crashes when I open it",
    "What are your opening hours?",
    "This is unacceptable, worst service ever",
    "My refund failed with an error",
    "I can't log in to pay my invoice",
    "Where is my package delivery?",
    "This is urgent: I cannot access my account",
)


def main() -> None:
    for message in EXAMPLES:
        state, path = run(message)
        print(f"Message: {message}")
        print(f"Path: {' -> '.join(path)}")
        print(f"Category: {state['category']} | Action: {state['action']}")
        print(f"Response: {state['response']}\n")


if __name__ == "__main__":
    main()