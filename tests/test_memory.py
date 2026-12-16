import tempfile
import unittest
from pathlib import Path

from graph import run
from tools.memory import CaseMemory


class CaseMemoryTests(unittest.TestCase):
    def test_confirmed_graph_result_is_persisted_and_queryable(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            cases_path = Path(temporary_directory) / "cases.metta"
            cases_path.write_text("", encoding="utf-8")
            memory = CaseMemory(cases_path)

            state, path = run(
                "I was charged twice this month",
                confirmed_category="billing",
                memory=memory,
            )

            self.assertEqual(state["feedback_status"], "saved")
            self.assertEqual(state["confirmed_category"], "billing")
            self.assertEqual(path[-2:], ["output", "feedback"])
            self.assertEqual(memory.find_by_keyword("charged"), [state["case_id"]])
            self.assertEqual(memory.find_by_keyword("charge"), [state["case_id"]])
            atoms = cases_path.read_text(encoding="utf-8")
            self.assertIn(f"(case-keyword {state['case_id']} charg)", atoms)
            self.assertNotIn(f"(case-keyword {state['case_id']} my)", atoms)
            self.assertIn(f"(case-category {state['case_id']} billing)", atoms)

    def test_saving_same_case_twice_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            cases_path = Path(temporary_directory) / "cases.metta"
            cases_path.write_text("", encoding="utf-8")
            memory = CaseMemory(cases_path)

            self.assertTrue(memory.save_case("case_repeat", ["refund"], "billing"))
            self.assertFalse(memory.save_case("case_repeat", ["refund"], "billing"))

    def test_invalid_labels_and_keywords_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            cases_path = Path(temporary_directory) / "cases.metta"
            cases_path.write_text("", encoding="utf-8")
            memory = CaseMemory(cases_path)

            with self.assertRaises(ValueError):
                memory.save_case("case_bad", ["refund"], "mixed")
            with self.assertRaises(ValueError):
                memory.save_case("case_bad", ["refund) (evil"], "billing")

    def test_feedback_requires_an_explicit_confirmed_category(self) -> None:
        state, _ = run("I was charged twice this month")
        self.assertEqual(state["feedback_status"], "skipped")


if __name__ == "__main__":
    unittest.main()
