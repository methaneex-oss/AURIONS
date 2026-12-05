from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aurions_ml.gsm8k_quality_audit import audit_gsm8k, _duplicate_report, _quality_summary


class GSM8KQualityAuditTests(unittest.TestCase):
    def test_detects_exact_question_duplicates_and_cross_split_overlap(self):
        report = _duplicate_report({
            "train": [
                {"record_id": "train:1", "question": "What is 2 plus 2?", "answer": "4"},
                {"record_id": "train:2", "question": " WHAT is 2 PLUS 2? ", "answer": "4"},
            ],
            "test": [
                {"record_id": "test:1", "question": "What is 2 plus 2?", "answer": "4"},
            ],
        })
        self.assertEqual(len(report["exact_duplicate_question_groups"]["train"]), 1)
        self.assertEqual(report["exact_normalized_question_overlap_train_test_count"], 1)
        self.assertTrue(report["scan_complete"])

    def test_flags_near_duplicate_template_questions_for_human_review(self):
        report = _duplicate_report({
            "train": [
                {"record_id": "train:1", "question": "Josie received fifty dollars as a gift. She plans to buy two cassette tapes that cost nine dollars each and a headphone set that costs twenty five dollars. How much money will she have left?", "answer": "7"},
                {"record_id": "train:2", "question": "Amanda received fifty dollars as a gift. She plans to buy two cassette tapes that cost nine dollars each and a headphone set that costs twenty five dollars. How much money will she have left?", "answer": "7"},
            ],
            "test": [
                {"record_id": "test:1", "question": "A separate question about rainfall over a week with several distinct measurements and a final total?", "answer": "8"},
            ],
        })
        self.assertEqual(len(report["near_duplicate_question_pairs"]["train"]), 1)
        self.assertTrue(report["near_duplicate_question_pairs"]["train"][0]["review_required"])

    def test_rejects_short_unrelated_questions_as_near_duplicates(self):
        report = _duplicate_report({
            "train": [
                {"record_id": "train:1", "question": "Are anchovies associated with Italian food?", "answer": "yes"},
                {"record_id": "train:2", "question": "Is hair a good source of protein for body building?", "answer": "yes"},
            ],
            "test": [
                {"record_id": "test:1", "question": "Would a honey badger fit inside an oven?", "answer": "no"},
            ],
        })
        self.assertEqual(report["near_duplicate_question_pairs"]["train"], [])
        self.assertEqual(report["cross_split_near_duplicate_question_pairs"], [])

    def test_quality_summary_flags_privacy_without_echoing_value(self):
        summary = _quality_summary([{
            "record_id": "train:1",
            "question": "Email me at learner@example.com about this problem.",
            "answer": "#### 42",
        }])
        self.assertEqual(summary["privacy_flagged_record_count"], 1)
        self.assertNotIn("learner@example.com", json.dumps(summary))

    def test_exact_cross_split_question_overlap_is_counted(self):
        report = _duplicate_report({
            "train": [{"record_id": "train:1", "question": "Will water freeze at zero Celsius?", "answer": "yes"}],
            "test": [{"record_id": "test:1", "question": "Will water freeze at zero Celsius?", "answer": "yes"}],
        })
        self.assertEqual(report["exact_normalized_question_overlap_train_test_count"], 1)

    def test_audit_requires_review_for_exact_cross_split_overlap(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train_bytes = (json.dumps({
                "question": "Will water freeze at zero Celsius?", "answer": "#### yes"
            }) + "\n").encode("utf-8")
            test_bytes = (json.dumps({
                "question": "Will water freeze at zero Celsius?", "answer": "#### yes"
            }) + "\n").encode("utf-8")
            license_bytes, readme_bytes = b"MIT License\n", b"README\n"
            (root / "train.jsonl").write_bytes(train_bytes)
            (root / "test.jsonl").write_bytes(test_bytes)
            (root / "LICENSE").write_bytes(license_bytes)
            (root / "README.md").write_bytes(readme_bytes)
            import hashlib
            manifest = {
                "source": {
                    "license_sha256": hashlib.sha256(license_bytes).hexdigest(),
                    "readme_sha256": hashlib.sha256(readme_bytes).hexdigest(),
                },
                "splits": {
                    "train": {"sha256": hashlib.sha256(train_bytes).hexdigest()},
                    "test": {"sha256": hashlib.sha256(test_bytes).hexdigest()},
                },
            }
            (root / "staging-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            report = audit_gsm8k(root, root / "report.json")
            self.assertEqual(
                report["duplicate_screen"]["exact_normalized_question_overlap_train_test_count"], 1
            )
            self.assertEqual(report["screening_state"], "review_required")

    def test_audit_rejects_staged_bytes_that_do_not_match_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train_bytes = b'{"question":"What is 2 plus 2?","answer":"#### 4"}\n'
            test_bytes = b'{"question":"What is 3 plus 3?","answer":"#### 6"}\n'
            license_bytes = b"MIT License\n"
            readme_bytes = b"README\n"
            (root / "train.jsonl").write_bytes(train_bytes)
            (root / "test.jsonl").write_bytes(test_bytes)
            (root / "LICENSE").write_bytes(license_bytes)
            (root / "README.md").write_bytes(readme_bytes)
            manifest = {
                "source": {
                    "license_sha256": __import__("hashlib").sha256(license_bytes).hexdigest(),
                    "readme_sha256": __import__("hashlib").sha256(readme_bytes).hexdigest(),
                },
                "splits": {
                    "train": {"sha256": "0" * 64},
                    "test": {"sha256": __import__("hashlib").sha256(test_bytes).hexdigest()},
                },
            }
            (root / "staging-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "train split digest"):
                audit_gsm8k(root, root / "report.json")

    def test_audit_writes_report_and_keeps_training_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train_bytes = (json.dumps({
                "question": "What is 2 plus 2?", "answer": "2+2=<<2+2=4>>4\n#### 4"
            }) + "\n").encode("utf-8")
            test_bytes = (json.dumps({
                "question": "What is 3 plus 3?", "answer": "3+3=<<3+3=6>>6\n#### 6"
            }) + "\n").encode("utf-8")
            license_bytes = b"MIT License\n"
            readme_bytes = b"GSM8K source README\n"
            (root / "train.jsonl").write_bytes(train_bytes)
            (root / "test.jsonl").write_bytes(test_bytes)
            (root / "LICENSE").write_bytes(license_bytes)
            (root / "README.md").write_bytes(readme_bytes)
            import hashlib
            manifest = {
                "source": {
                    "license_sha256": hashlib.sha256(license_bytes).hexdigest(),
                    "readme_sha256": hashlib.sha256(readme_bytes).hexdigest(),
                },
                "splits": {
                    "train": {"sha256": hashlib.sha256(train_bytes).hexdigest()},
                    "test": {"sha256": hashlib.sha256(test_bytes).hexdigest()},
                },
            }
            (root / "staging-manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
            output = root / "quality-audit.json"
            report = audit_gsm8k(root, output)
            self.assertTrue(output.exists())
            self.assertTrue(report["staged_input_digests_verified"])
            self.assertEqual(report["splits"]["train"]["record_count"], 1)
            self.assertEqual(report["review_state"]["dataset_admission"], "not_admitted")
            self.assertFalse(report["review_state"]["training_authorized"])


if __name__ == "__main__":
    unittest.main()
