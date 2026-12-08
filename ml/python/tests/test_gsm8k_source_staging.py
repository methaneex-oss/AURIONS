from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aurions_ml.gsm8k_source_staging import (
    EXPECTED_COMMIT,
    GSM8KStagingError,
    stage_gsm8k,
    verify_calculation_annotations,
)


def _write_fixture(root: Path, train_question: str = "What is 2 plus 2?", test_question: str = "What is 3 plus 3?"):
    (root / "LICENSE").write_text(
        "MIT License\n\nCopyright (c) 2021 OpenAI\nPermission is hereby granted.\n",
        encoding="utf-8",
    )
    (root / "README.md").write_text(
        "GSM8K consists of 8.5K problems, 7.5K training problems and 1K test problems.",
        encoding="utf-8",
    )
    data = root / "grade_school_math" / "data"
    data.mkdir(parents=True)
    (data / "train.jsonl").write_text(
        json.dumps({"question": train_question, "answer": "2 + 2 = <<2+2=4>>4\n#### 4"}) + "\n",
        encoding="utf-8",
    )
    (data / "test.jsonl").write_text(
        json.dumps({"question": test_question, "answer": "3 + 3 = <<3+3=6>>6\n#### 6"}) + "\n",
        encoding="utf-8",
    )


class GSM8KSourceStagingTests(unittest.TestCase):
    def test_stages_separate_train_and_frozen_test_splits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            output = Path(directory) / "staged"
            root.mkdir()
            _write_fixture(root)
            manifest = stage_gsm8k(root, output)
            self.assertEqual(manifest["splits"]["train"]["record_count"], 1)
            self.assertEqual(manifest["splits"]["test"]["record_count"], 1)
            self.assertEqual(manifest["splits"]["test"]["usage"], "frozen_evaluation_only_never_training")
            self.assertFalse(manifest["review_state"]["training_authorized"])
            self.assertTrue((output / "LICENSE").exists())
            self.assertTrue((output / "train.jsonl").exists())
            self.assertTrue((output / "test.jsonl").exists())
            self.assertTrue((output / "staging-manifest.json").exists())


    def test_safe_calculation_annotation_verifier_checks_arithmetic(self):
        count, failures = verify_calculation_annotations(
            "First <<48/2=24>> and then <<24+48=72>>.\\n#### 72"
        )
        self.assertEqual(count, 2)
        self.assertEqual(failures, [])

        count, failures = verify_calculation_annotations("Wrong <<2+2=5>>")
        self.assertEqual(count, 1)
        self.assertEqual(len(failures), 1)

    def test_calculation_verifier_rejects_non_finite_values(self):
        count, failures = verify_calculation_annotations("<<1e309=1e309>>")
        self.assertEqual(count, 1)
        self.assertEqual(len(failures), 1)

    def test_calculation_verifier_rejects_executable_or_unsupported_expressions(self):
        count, failures = verify_calculation_annotations(
            "<<__import__('os').system('echo unsafe')=0>>"
        )
        self.assertEqual(count, 1)
        self.assertEqual(len(failures), 1)

    def test_rejects_train_test_question_leakage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            root.mkdir()
            _write_fixture(root, test_question="  WHAT is 2 PLUS 2? ")
            with self.assertRaisesRegex(GSM8KStagingError, "train/test question leakage"):
                stage_gsm8k(root, Path(directory) / "staged")

    def test_rejects_answer_without_final_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            root.mkdir()
            _write_fixture(root)
            train = root / "grade_school_math" / "data" / "train.jsonl"
            train.write_text(json.dumps({"question": "Question?", "answer": "Only an answer."}) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(GSM8KStagingError, "final-answer marker"):
                stage_gsm8k(root, Path(directory) / "staged")

    def test_rejects_unpinned_upstream_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "source"
            root.mkdir()
            _write_fixture(root)
            with self.assertRaisesRegex(GSM8KStagingError, "pinned upstream revision"):
                stage_gsm8k(root, Path(directory) / "staged", commit="not-the-reviewed-commit")


if __name__ == "__main__":
    unittest.main()
