import tempfile
import unittest
from pathlib import Path

from evaluate import EvaluationRow, accuracy, load_labelled_set


class EvaluationTests(unittest.TestCase):
    def test_labelled_set_covers_required_evaluation_slices(self) -> None:
        cases = load_labelled_set()
        groups = {case["group"] for case in cases}
        self.assertEqual(len(cases), 27)
        self.assertEqual(
            groups,
            {
                "clear",
                "ambiguous",
                "contradictory",
                "no_evidence",
                "urgent",
                "unseen",
            },
        )

    def test_loader_rejects_expected_label_not_in_acceptable_set(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "labels.json"
            path.write_text(
                '[{"id":"invalid","message":"help","expected_category":"billing",'
                '"acceptable_categories":["technical"],"group":"clear"}]',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "acceptable categories"):
                load_labelled_set(path)

    def test_accuracy_can_measure_exact_and_acceptable_ambiguous_outputs(self) -> None:
        rows: list[EvaluationRow] = [
            {
                "id": "ambiguous",
                "message": "invoice error",
                "group": "ambiguous",
                "expected": "mixed",
                "acceptable": ["mixed", "billing", "technical"],
                "baseline": "technical",
                "agent": "mixed",
                "agent_steps": 8,
                "trace": [],
            }
        ]
        self.assertEqual(accuracy(rows, "baseline", group="ambiguous"), (0, 1))
        self.assertEqual(
            accuracy(rows, "baseline", group="ambiguous", accepted=True), (1, 1)
        )
        self.assertEqual(accuracy(rows, "agent", group="ambiguous"), (1, 1))


if __name__ == "__main__":
    unittest.main()
