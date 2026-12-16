import unittest

from graph import run


class GraphTests(unittest.TestCase):
    def test_slide_examples_and_shipping_follow_expected_nodes(self) -> None:
        cases = {
            "I was charged twice this month": "billing",
            "The app crashes when I open it": "technical",
            "What are your opening hours?": "general",
            "This is unacceptable, worst service ever": "complaint",
            "My refund failed with an error": "mixed",
            "I can't log in to pay my invoice": "mixed",
            "Where is my package delivery?": "shipping",
        }
        for message, category in cases.items():
            with self.subTest(message=message):
                state, path = run(message)
                self.assertEqual(state["category"], category)
                if category == "mixed":
                    expected_path = [
                        "input",
                        "triage",
                        "enrich",
                        "triage",
                        "enrich",
                        "triage",
                        "mixed",
                        "output",
                    ]
                else:
                    expected_path = ["input", "triage", category, "output"]
                self.assertEqual(path[:-1], expected_path)
                self.assertEqual(path[-1], "feedback")

    def test_mixed_node_keeps_both_candidates_and_asks_for_clarification(self) -> None:
        state, path = run("I can't log in to pay my invoice")
        self.assertEqual(state["candidate_categories"], ["technical", "billing"])
        self.assertEqual(state["action"], "clarify_mixed")
        self.assertIn("Which issue should we address first?", state["response"])
        self.assertEqual(
            path[:-1],
            [
                "input",
                "triage",
                "enrich",
                "triage",
                "enrich",
                "triage",
                "mixed",
                "output",
            ],
        )
        self.assertEqual(path[-1], "feedback")

    def test_category_path_reaches_output(self) -> None:
        state, path = run("The app crashes when I open it")
        self.assertEqual(
            path, ["input", "triage", "technical", "output", "feedback"]
        )
        self.assertEqual(state["category"], "technical")
        self.assertEqual(state["action"], "respond_technical")
        self.assertTrue(state["response"])
        self.assertTrue(state["done"])

    def test_shipping_node_is_reachable(self) -> None:
        state, path = run("Where is my package?")
        self.assertEqual(
            path, ["input", "triage", "shipping", "output", "feedback"]
        )
        self.assertEqual(state["category"], "shipping")

    def test_trace_records_executed_nodes(self) -> None:
        state, path = run("What are your opening hours?")
        trace_nodes = [entry.partition(":")[0] for entry in state["trace"]]
        self.assertEqual(trace_nodes, path)

    def test_no_evidence_is_escalated_instead_of_guessed(self) -> None:
        state, path = run("gibberish without a support keyword")
        self.assertEqual(
            path[:-1],
            [
                "input",
                "triage",
                "enrich",
                "triage",
                "enrich",
                "triage",
                "escalate_human",
                "output",
            ],
        )
        self.assertEqual(path[-1], "feedback")
        self.assertEqual(state["last_status"], "empty")
        self.assertEqual(state["action"], "escalate_human")

    def test_customer_history_enrichment_resolves_no_keyword_case(self) -> None:
        state, path = run("customer-1042")
        self.assertEqual(state["category"], "shipping")
        self.assertEqual(state["enriched_keywords"], ["shipping", "tracking"])
        self.assertEqual(
            path,
            [
                "input",
                "triage",
                "enrich",
                "triage",
                "shipping",
                "output",
                "feedback",
            ],
        )

    def test_service_lookup_runs_after_empty_customer_history(self) -> None:
        state, path = run("service-503")
        self.assertEqual(state["category"], "technical")
        self.assertEqual(state["enriched_keywords"], ["app", "crash"])
        self.assertIn("service_status", " ".join(state["trace"]))
        self.assertEqual(
            path,
            [
                "input",
                "triage",
                "enrich",
                "triage",
                "enrich",
                "triage",
                "technical",
                "output",
                "feedback",
            ],
        )

    def test_tokenizer_matches_inflected_forms_without_enrichment(self) -> None:
        state, path = run("My screen keeps freezing")
        self.assertEqual(state["strategy"], 1)
        self.assertEqual(state["category"], "technical")
        self.assertEqual(path[-3:], ["technical", "output", "feedback"])
        self.assertIn("facts=freeze", " ".join(state["trace"]))

    def test_semantic_synonym_without_a_lexical_rule_is_not_guessed(self) -> None:
        state, path = run("Please give my money back")
        self.assertEqual(state["action"], "escalate_human")
        self.assertEqual(path[-3:], ["escalate_human", "output", "feedback"])

    def test_injected_lookup_failures_escalate_after_retry_limit(self) -> None:
        state, path = run("customer-1042", force_tool_failure=True)
        self.assertEqual(state["retries"], 2)
        self.assertEqual(state["tool_status"], "error")
        self.assertEqual(state["action"], "escalate_human")
        self.assertIn("enrichment service failed", state["response"])
        self.assertEqual(path[-3:], ["escalate_human", "output", "feedback"])


if __name__ == "__main__":
    unittest.main()