import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from graph import resume_checkpointed_run, run_with_checkpoint_resume
from tools.checkpoints import (
    AtomSpaceCheckpointSaver,
    CheckpointStoreCorruptionError,
)
from tools.petta import PettaEngine


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class CheckpointTests(unittest.TestCase):
    def test_graph_resumes_after_a_fresh_process_reopens_atomspace(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            checkpoint_path = Path(temporary_directory) / "checkpoints.metta"
            first_process = """
import sys
from pathlib import Path
from graph import CheckpointInjectedFailure, create_app
from state import initial_state
from tools.checkpoints import AtomSpaceCheckpointSaver

config = {"configurable": {"thread_id": "checkpoint-process-test"}}
graph = create_app(
    checkpointer=AtomSpaceCheckpointSaver(Path(sys.argv[1])),
    fail_after_once="billing",
)
try:
    for _ in graph.stream(initial_state("I was charged twice this month"), config):
        pass
except CheckpointInjectedFailure:
    print("paused")
else:
    raise RuntimeError("The injected failure was not reached")
"""
            paused = subprocess.run(
                [sys.executable, "-c", first_process, str(checkpoint_path)],
                cwd=PROJECT_ROOT,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertIn("paused", paused.stdout)
            self.assertIn("workflow-event", checkpoint_path.read_text(encoding="utf-8"))
            atomspace_probe = PettaEngine(
                cases_path=checkpoint_path, timeout=60
            ).query("checkpoint_store_probe", ["refund"])
            self.assertEqual(
                atomspace_probe["status"], "ok", atomspace_probe["error"]
            )
            self.assertEqual(atomspace_probe["results"][0]["value"], "billing")

            second_process = """
import json
import sys
from pathlib import Path
from graph import GRAPH_NODES, create_app
from tools.checkpoints import AtomSpaceCheckpointSaver

config = {"configurable": {"thread_id": "checkpoint-process-test"}}
graph = create_app(checkpointer=AtomSpaceCheckpointSaver(Path(sys.argv[1])))
path = []
for update in graph.stream(None, config):
    path.extend(node for node in update if node in GRAPH_NODES)
snapshot = graph.get_state(config)
print(json.dumps({"state": snapshot.values, "path": path, "next": snapshot.next}))
"""
            resumed = subprocess.run(
                [sys.executable, "-c", second_process, str(checkpoint_path)],
                cwd=PROJECT_ROOT,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
            result = json.loads(resumed.stdout.splitlines()[-1])

        self.assertEqual(result["path"], ["output", "feedback"])
        self.assertEqual(result["next"], [])
        self.assertTrue(result["state"]["done"])
        self.assertEqual(result["state"]["action"], "respond_billing")
        self.assertIn("feedback: skipped", result["state"]["trace"][-1])

    def test_helper_reopens_atomspace_saver_before_resuming(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            checkpoint_path = Path(temporary_directory) / "checkpoints.metta"
            final_state, paused_path, resumed_path = run_with_checkpoint_resume(
                "I was charged twice this month",
                thread_id="checkpoint-helper-test",
                pause_after="billing",
                checkpoint_path=checkpoint_path,
            )

        self.assertEqual(paused_path, ["input", "triage", "billing"])
        self.assertEqual(resumed_path, ["output", "feedback"])
        self.assertTrue(final_state["done"])
        self.assertEqual(final_state["action"], "respond_billing")

    def test_resume_requires_an_existing_thread_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaisesRegex(ValueError, "No checkpoint exists"):
                resume_checkpointed_run(
                    thread_id="missing-thread",
                    checkpoint_path=Path(temporary_directory) / "checkpoints.metta",
                )

    def test_delete_thread_removes_its_atomspace_facts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            checkpoint_path = Path(temporary_directory) / "checkpoints.metta"
            run_with_checkpoint_resume(
                "I was charged twice this month",
                thread_id="checkpoint-delete-test",
                pause_after="billing",
                checkpoint_path=checkpoint_path,
            )
            saver = AtomSpaceCheckpointSaver(checkpoint_path)
            saver.delete_thread("checkpoint-delete-test")

            self.assertIsNone(
                AtomSpaceCheckpointSaver(checkpoint_path).get_tuple(
                    {"configurable": {"thread_id": "checkpoint-delete-test"}}
                )
            )
            self.assertEqual(checkpoint_path.read_text(encoding="utf-8"), "")

    def test_checkpoint_requires_a_thread_id(self) -> None:
        with self.assertRaises(ValueError):
            run_with_checkpoint_resume(
                "I was charged twice this month",
                thread_id="",
                pause_after="billing",
            )

    def test_unreached_pause_node_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaisesRegex(RuntimeError, "was not reached"):
                run_with_checkpoint_resume(
                    "What are your opening hours?",
                    thread_id="checkpoint-test-unreached",
                    pause_after="billing",
                    checkpoint_path=Path(temporary_directory) / "checkpoints.metta",
                )

    def test_corrupt_atomspace_graph_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            checkpoint_path = Path(temporary_directory) / "checkpoints.metta"
            checkpoint_path.write_text("not a MeTTa fact\n", encoding="utf-8")
            with self.assertRaises(CheckpointStoreCorruptionError):
                AtomSpaceCheckpointSaver(checkpoint_path).get_tuple(
                    {"configurable": {"thread_id": "corrupt-thread"}}
                )


if __name__ == "__main__":
    unittest.main()
