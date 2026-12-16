import tempfile
import unittest
from pathlib import Path

from tools.petta import PettaEngine, PettaQueryResult


class PettaEngineTests(unittest.TestCase):
    def test_keyword_facts_return_expected_pln_truth_values(self) -> None:
        result = PettaEngine().query("known_case", ["refund", "charged"])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["results"]), 1)
        billing = result["results"][0]
        self.assertEqual(billing["value"], "billing")
        self.assertAlmostEqual(billing["strength"], 0.86, places=3)
        self.assertAlmostEqual(billing["confidence"], 0.81, places=3)

    def test_inflected_charge_forms_share_one_normalized_rule_fact(self) -> None:
        engine = PettaEngine()
        charged = engine.query("charged_case", ["charged"])
        charge = engine.query("charge_case", ["charge"])
        both = engine.query("both_case", ["charge", "charged"])

        self.assertEqual(charged["status"], "ok")
        self.assertEqual(charge["status"], "ok")
        self.assertEqual(both["status"], "ok")

        def truth_values(result: PettaQueryResult) -> list[tuple[str, float, float]]:
            return [
                (atom["value"], atom["strength"], atom["confidence"])
                for atom in result["results"]
            ]

        self.assertEqual(truth_values(charged), truth_values(charge))
        self.assertEqual(truth_values(charged), truth_values(both))

    def test_two_level_goal_uses_backward_chaining(self) -> None:
        result = PettaEngine().query(
            "chain_case",
            ["refund", "charged"],
            goals=[("queue", None)],
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["results"]), 1)
        queue = result["results"][0]
        self.assertEqual(queue["value"], "finance")
        self.assertAlmostEqual(queue["strength"], 0.818, places=3)
        self.assertAlmostEqual(queue["confidence"], 0.759, places=3)

    def test_missing_evidence_is_reported_as_empty(self) -> None:
        result = PettaEngine().query("empty_case", [])
        self.assertEqual(result["status"], "empty")
        self.assertEqual(result["results"], [])
        self.assertEqual(result["error"], "")

    def test_process_failure_is_reported_explicitly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            project_root = Path(temporary_directory)
            (project_root / "kb").mkdir()
            (project_root / "PeTTa").mkdir()
            for name in ("pln_prelude.metta", "rules.metta", "cases.metta"):
                (project_root / "kb" / name).write_text("", encoding="utf-8")
            (project_root / "PeTTa" / "run.sh").write_text(
                "exit 23\n", encoding="utf-8"
            )

            result = PettaEngine(project_root).query("broken_case", ["refund"])

        self.assertEqual(result["status"], "error")
        self.assertIn("status 23", result["error"])

    def test_invalid_keyword_is_rejected_before_execution(self) -> None:
        result = PettaEngine().query("safe_case", ["refund) (evil"])
        self.assertEqual(result["status"], "error")
        self.assertIn("Unknown PeTTa keyword", result["error"])


if __name__ == "__main__":
    unittest.main()