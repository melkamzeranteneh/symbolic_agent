import unittest

from graph import run_with_checkpoint_resume


class CheckpointTests(unittest.TestCase):
    def test_graph_resumes_same_thread_after_billing_failure(self) -> None:
        final_state, paused_path, resumed_path = run_with_checkpoint_resume(
            "I was charged twice this month",
            thread_id="checkpoint-test-1",
            pause_after="billing",
        )

        self.assertEqual(paused_path, ["input", "triage", "billing"])
        self.assertEqual(resumed_path, ["output", "feedback"])
        self.assertTrue(final_state["done"])
        self.assertEqual(final_state["action"], "respond_billing")
        self.assertIn("feedback: skipped", final_state["trace"][-1])

    def test_checkpoint_requires_a_thread_id(self) -> None:
        with self.assertRaises(ValueError):
            run_with_checkpoint_resume(
                "I was charged twice this month",
                thread_id="",
                pause_after="billing",
            )

    def test_unreached_pause_node_is_reported(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "was not reached"):
            run_with_checkpoint_resume(
                "What are your opening hours?",
                thread_id="checkpoint-test-2",
                pause_after="billing",
            )


if __name__ == "__main__":
    unittest.main()
