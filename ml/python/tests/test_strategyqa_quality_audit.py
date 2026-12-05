from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aurions_ml.strategyqa_quality_audit import (
    audit_strategyqa, duplicate_report, split_summary,
)


class StrategyQAQualityAuditTests(unittest.TestCase):
    def test_detects_exact_duplicates_and_cross_split_overlap(self):
        report = duplicate_report({
            "train": [
                {"record_id": "train:1", "qid": "q1", "question": "Will water freeze at zero Celsius?", "answer": True, "decomposition": ["What temperature freezes water?"]},
                {"record_id": "train:2", "qid": "q1", "question": "Will water freeze at zero Celsius?", "answer": True, "decomposition": ["What temperature freezes water?"]},
            ],
            "validation": [
                {"record_id": "validation:1", "qid": "q1", "question": "Will water freeze at zero Celsius?", "answer": True, "decomposition": ["What temperature freezes water?"]},
            ],
            "held_out": [
                {"record_id": "held_out:1", "qid": "q4", "question": "Is the sun a star?", "answer": None, "decomposition": []},
            ],
        })
        self.assertEqual(len(report["exact_duplicate_question_groups"]["train"]), 1)
        self.assertEqual(
            next(item["overlap_count"] for item in report["cross_split_exact_question_overlap"]
                 if item["split_a"] == "train" and item["split_b"] == "validation"),
            1,
        )
        self.assertEqual(len(report["exact_duplicate_qid_groups"]["train"]), 1)
        self.assertEqual(
            next(item["overlap_count"] for item in report["cross_split_qid_overlap"]
                 if item["split_a"] == "train" and item["split_b"] == "validation"),
            1,
        )

    def test_rejects_short_unrelated_questions_as_near_duplicates(self):
        report = duplicate_report({
            "train": [
                {"record_id": "train:1", "qid": "q1", "question": "Are anchovies associated with Italian food?", "answer": True, "decomposition": []},
            ],
            "validation": [
                {"record_id": "validation:1", "qid": "q2", "question": "Is hair a good source of protein for body building?", "answer": True, "decomposition": []},
            ],
            "held_out": [
                {"record_id": "held_out:1", "qid": "q3", "question": "Would a honey badger fit inside an oven?", "answer": None, "decomposition": []},
            ],
        })
        self.assertEqual(report["near_duplicate_question_pairs"], [])

    def test_flags_long_template_near_duplicates(self):
        report = duplicate_report({
            "train": [
                {"record_id": "train:1", "qid": "q1", "question": "Josie received fifty dollars as a gift. She plans to buy two cassette tapes that cost nine dollars each and a headphone set that costs twenty five dollars. How much money will she have left?", "answer": True, "decomposition": []},
                {"record_id": "train:2", "qid": "q2", "question": "Amanda received fifty dollars as a gift. She plans to buy two cassette tapes that cost nine dollars each and a headphone set that costs twenty five dollars. How much money will she have left?", "answer": True, "decomposition": []},
            ],
            "validation": [
                {"record_id": "validation:1", "qid": "q3", "question": "A separate question about rainfall over a week with several distinct measurements and a final total?", "answer": True, "decomposition": []},
            ],
            "held_out": [
                {"record_id": "held_out:1", "qid": "q4", "question": "Would a honey badger fit inside an oven?", "answer": None, "decomposition": []},
            ],
        })
        self.assertEqual(len(report["near_duplicate_question_pairs"]), 1)
        self.assertTrue(report["near_duplicate_question_pairs"][0]["review_required"])

    def test_privacy_flags_do_not_echo_matched_value(self):
        summary = split_summary([{
            "record_id": "train:1", "qid": "q1",
            "question": "Contact learner@example.com about the question.",
            "answer": True, "decomposition": ["A simple decomposition step."],
        }])
        self.assertEqual(summary["privacy_flagged_record_count"], 1)
        self.assertNotIn("learner@example.com", json.dumps(summary))

    def _write_staged_fixture(self, root: Path, *, train_question="Is water wet?"):
        import hashlib
        rows = {
            "train-allowed.jsonl": {
                "qid": "q1", "question": train_question, "answer": True,
                "decomposition": ["Water is a liquid.", "Liquid water wets surfaces."],
            },
            "dev-allowed.jsonl": {
                "qid": "q2", "question": "Is the moon a natural satellite?", "answer": True,
                "decomposition": ["The moon orbits Earth.", "A natural satellite orbits a planet."],
            },
            "test-allowed.jsonl": {
                "qid": "q3", "question": "Can birds fly?", "answer": None,
                "decomposition": [],
            },
        }
        files = {}
        for filename, row in rows.items():
            files[filename] = (json.dumps(row) + "\n").encode("utf-8")
            (root / filename).write_bytes(files[filename])
        license_bytes, readme_bytes = b"MIT License\n", b"StrategyQA README\n"
        (root / "LICENSE").write_bytes(license_bytes)
        (root / "README.md").write_bytes(readme_bytes)
        manifest = {
            "source": {
                "license_sha256": hashlib.sha256(license_bytes).hexdigest(),
                "readme_sha256": hashlib.sha256(readme_bytes).hexdigest(),
            },
            "splits": {
                "train": {"staged_jsonl_sha256": hashlib.sha256(files["train-allowed.jsonl"]).hexdigest()},
                "dev": {"staged_jsonl_sha256": hashlib.sha256(files["dev-allowed.jsonl"]).hexdigest()},
                "test": {"staged_jsonl_sha256": hashlib.sha256(files["test-allowed.jsonl"]).hexdigest()},
            },
        }
        (root / "staging-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_audit_writes_report_and_keeps_training_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_staged_fixture(root)
            output = root / "quality-audit.json"
            report = audit_strategyqa(root, output)
            self.assertTrue(output.exists())
            self.assertTrue(report["staged_input_digests_verified"])
            self.assertEqual(report["splits"]["held_out"]["answer_labels"]["unlabeled"], 1)
            self.assertEqual(report["review_state"]["dataset_admission"], "not_admitted")
            self.assertFalse(report["review_state"]["training_authorized"])

    def test_audit_marks_exact_cross_split_question_overlap_for_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_staged_fixture(root, train_question="Is the moon a natural satellite?")
            report = audit_strategyqa(root, root / "quality-audit.json")
            overlap = [
                item for item in report["duplicate_screen"]["cross_split_exact_question_overlap"]
                if item["split_a"] == "train" and item["split_b"] == "validation"
            ]
            self.assertEqual(overlap[0]["overlap_count"], 1)
            self.assertEqual(report["screening_state"], "review_required")

    def test_audit_rejects_staged_bytes_that_do_not_match_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self._write_staged_fixture(root)
            with (root / "train-allowed.jsonl").open("a", encoding="utf-8") as stream:
                stream.write("\n")
            with self.assertRaisesRegex(ValueError, "train staged split digest"):
                audit_strategyqa(root, root / "quality-audit.json")


if __name__ == "__main__":
    unittest.main()
