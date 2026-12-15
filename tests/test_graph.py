import unittest

from graph import run


class GraphTests(unittest.TestCase):
    def test_slide_examples_and_shipping_follow_expected_nodes(self) -> None:
        cases = {
            "I was charged twice this month": "billing",
            "The app crashes when I open it": "technical",
            "What are your opening hours?": "general",
            "This is unacceptable, worst service ever": "complaint",
            "My refund failed with an error": "technical",
            "I can't log in to pay my invoice": "technical",
            "Where is my package delivery?": "shipping",
        }
        for message, category in cases.items():
            with self.subTest(message=message):
                state, path = run(message)
                self.assertEqual(state["category"], category)
                self.assertEqual(path, ["input", "triage", category, "output"])

    def test_category_path_reaches_output(self) -> None:
        state, path = run("The app crashes when I open it")
        self.assertEqual(path, ["input", "triage", "technical", "output"])
        self.assertEqual(state["category"], "technical")
        self.assertEqual(state["action"], "respond_technical")
        self.assertTrue(state["response"])
        self.assertTrue(state["done"])

    def test_shipping_node_is_reachable(self) -> None:
        state, path = run("Where is my package?")
        self.assertEqual(path, ["input", "triage", "shipping", "output"])
        self.assertEqual(state["category"], "shipping")

    def test_trace_records_executed_nodes(self) -> None:
        state, path = run("What are your opening hours?")
        self.assertEqual(state["trace"], path)


if __name__ == "__main__":
    unittest.main()