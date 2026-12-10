import tempfile
import unittest
from pathlib import Path

from aurions_ml.model_performance import ModelCandidate, ModelPerformanceStore


class ModelPerformanceStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "model-performance.sqlite3"
        self.candidates = [ModelCandidate("provider/model-a"), ModelCandidate("provider/model-b")]

    def tearDown(self):
        self.temp.cleanup()

    def test_outcomes_change_later_selection_and_survive_restart(self):
        store = ModelPerformanceStore(self.database)
        first = store.choose("code_generation", self.candidates)
        self.assertEqual(first.model_ref, "provider/model-a")
        self.assertEqual(first.trials, 0)

        self.assertTrue(store.record_outcome(
            evaluation_ref="eval-1", task_domain="code_generation",
            model_ref="provider/model-a", success=False, source_ref="task:1",
        ))
        second = store.choose("code_generation", self.candidates)
        self.assertEqual(second.model_ref, "provider/model-b")
        self.assertEqual(second.trials, 0)

        for index in range(4):
            self.assertTrue(store.record_outcome(
                evaluation_ref=f"eval-b-{index}", task_domain="code_generation",
                model_ref="provider/model-b", success=True, source_ref=f"task:b:{index}",
            ))
        # Reopen the database as a new process would.
        restarted = ModelPerformanceStore(self.database)
        scores = {score.model_ref: score for score in restarted.scores("code_generation", self.candidates)}
        self.assertEqual(scores["provider/model-a"].trials, 1)
        self.assertEqual(scores["provider/model-b"].successes, 4)
        self.assertEqual(restarted.choose("code_generation", self.candidates).model_ref, "provider/model-b")

    def test_evidence_does_not_leak_between_task_domains(self):
        store = ModelPerformanceStore(self.database)
        for index in range(5):
            store.record_outcome(
                evaluation_ref=f"eval-{index}", task_domain="summarization",
                model_ref="provider/model-a", success=True, source_ref=f"summary:{index}",
            )
        scores = store.scores("translation", self.candidates)
        self.assertTrue(all(score.trials == 0 for score in scores))
        self.assertEqual(store.choose("translation", self.candidates).trials, 0)

    def test_duplicate_evaluation_reference_is_idempotent(self):
        store = ModelPerformanceStore(self.database)
        args = dict(evaluation_ref="same-eval", task_domain="reasoning",
                    model_ref="provider/model-a", success=True, source_ref="task:7")
        self.assertTrue(store.record_outcome(**args))
        self.assertFalse(store.record_outcome(**args))
        scores = {score.model_ref: score for score in store.scores("reasoning", self.candidates)}
        self.assertEqual(scores["provider/model-a"].trials, 1)
        self.assertEqual(scores["provider/model-a"].successes, 1)

    def test_ephemeral_memory_database_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "persistent SQLite database"):
            ModelPerformanceStore(":memory:")

    def test_invalid_feedback_and_empty_candidate_set_are_rejected(self):
        store = ModelPerformanceStore(self.database)
        with self.assertRaises(ValueError):
            store.record_outcome(
                evaluation_ref="bad", task_domain="reasoning",
                model_ref="provider/model-a", success=1, source_ref="task:1",
            )
        with self.assertRaises(ValueError):
            store.choose("reasoning", [])
        with self.assertRaises(ValueError):
            store.record_outcome(
                evaluation_ref="bad", task_domain="reasoning",
                model_ref="provider/model-a", success=True, source_ref="",
            )


if __name__ == "__main__":
    unittest.main()
