import unittest

from baseline import classify
from graph import CATEGORY_RESPONSES, run


class ClassifierTests(unittest.TestCase):
    def test_slide_examples_and_ambiguous_tie_policy(self) -> None:
        cases = {
            "I was charged twice this month": "billing",
            "The app crashes when I open it": "technical",
            "What are your opening hours?": "general",
            "This is unacceptable, worst service ever": "complaint",
            "My refund failed with an error": "technical",
            "I can't log in to pay my invoice": "billing",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(classify(message), expected)

    def test_shipping_and_urgent_routing(self) -> None:
        self.assertEqual(classify("Where is my package delivery?"), "shipping")
        self.assertEqual(classify("urgent: my invoice is wrong"), "escalate")

    def test_no_evidence_uses_general_fallback(self) -> None:
        self.assertEqual(classify("asdf qwerty"), "general")


class AgentNodeTests(unittest.TestCase):
    def test_each_category_has_a_response(self) -> None:
        for category in ("billing", "technical", "general", "complaint", "shipping"):
            with self.subTest(category=category):
                self.assertTrue(CATEGORY_RESPONSES[category])

    def test_urgent_message_escalates_before_category_response(self) -> None:
        state, path = run("urgent: I need help with my invoice")
        self.assertEqual(path, ["input", "triage", "escalate", "output", "feedback"])
        self.assertEqual(state["action"], "escalate")
        self.assertTrue(state["done"])


if __name__ == "__main__":
    unittest.main()