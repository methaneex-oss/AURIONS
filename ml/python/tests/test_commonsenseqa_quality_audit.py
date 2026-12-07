from __future__ import annotations

import json
import hashlib
import tempfile
import unittest
from pathlib import Path

from aurions_ml.commonsenseqa_quality_audit import audit_commonsenseqa, exclude_training_near_duplicates


class CommonsenseQANearDuplicateAuditTests(unittest.TestCase):
    def test_reports_cross_split_near_duplicate_without_modifying_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [{"id": "tr-1", "question": "A small brown dog runs quickly through the green field near the old stone bridge"}]
            validation = [{"id": "va-1", "question": "A small brown dog runs quickly across the green field near the old stone bridge"}]
            test = [{"id": "te-1", "question": "Why do clouds form high above the warm ocean?"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            before = (root / "train.jsonl").read_bytes()
            result = audit_commonsenseqa(root, root / "audit.json", threshold=0.5)
            self.assertEqual(result["record_count"], 3)
            self.assertEqual(result["candidate_pair_count"], 1)
            self.assertEqual(
                result["candidate_pairs"][0]["pair_type"],
                "train_evaluation_near_duplicate",
            )
            self.assertEqual((root / "train.jsonl").read_bytes(), before)
            report = (root / "audit.json").read_text()
            self.assertNotIn("small brown dog", report)

    def test_excludes_train_rows_flagged_against_evaluation_and_each_other(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [
                {"id": "tr-1", "question": "A small brown dog runs quickly through the green field near the old stone bridge"},
                {"id": "tr-2", "question": "A small brown dog runs quickly through the green field beside the old stone bridge"},
                {"id": "tr-3", "question": "Why do stars shine brightly in the night sky?"},
            ]
            validation = [{"id": "va-1", "question": "A small brown dog runs quickly across the green field near the old stone bridge"}]
            test = [{"id": "te-1", "question": "What causes the ocean tides to rise and fall?"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            manifest = {
                "splits": {"train": {"candidate_record_count": 3}},
                "leakage_checks": {},
                "quality_checks": {},
            }
            (root / "staging-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            audit = audit_commonsenseqa(root, root / "initial-audit.json", threshold=0.5)
            self.assertGreaterEqual(audit["candidate_pair_count"], 2)
            excluded = exclude_training_near_duplicates(root, root / "initial-audit.json")
            self.assertEqual(excluded, 2)
            retained = [json.loads(line) for line in (root / "train.jsonl").read_text().splitlines()]
            self.assertEqual([row["id"] for row in retained], ["tr-3"])
            self.assertEqual(len((root / "validation.jsonl").read_text().splitlines()), 1)
            self.assertEqual(len((root / "test.jsonl").read_text().splitlines()), 1)
            updated = json.loads((root / "staging-manifest.json").read_text())
            self.assertEqual(updated["splits"]["train"]["candidate_record_count"], 1)
            self.assertEqual(updated["leakage_checks"]["training_near_duplicate_excluded_count"], 2)

    def test_rejects_stale_near_duplicate_audit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [{"id": "tr-1", "question": "A small brown dog runs quickly through the green field near the old stone bridge"}]
            validation = [{"id": "va-1", "question": "A small brown dog runs quickly across the green field near the old stone bridge"}]
            test = [{"id": "te-1", "question": "Why do clouds form high above the warm ocean?"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            audit = audit_commonsenseqa(root, root / "initial-audit.json", threshold=0.5)
            changed = [{"id": "tr-1", "question": "A different train question now replaces the original audit target"}]
            (root / "train.jsonl").write_text(json.dumps(changed[0]) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "digest mismatch"):
                exclude_training_near_duplicates(root, root / "initial-audit.json")

    def test_rejects_stale_audit_when_evaluation_split_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [{"id": "tr-1", "question": "A small brown dog runs quickly through the green field near the old stone bridge"}]
            validation = [{"id": "va-1", "question": "A small brown dog runs quickly across the green field near the old stone bridge"}]
            test = [{"id": "te-1", "question": "Why do clouds form high above the warm ocean?"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            audit_commonsenseqa(root, root / "initial-audit.json", threshold=0.5)
            (root / "validation.jsonl").write_text(
                json.dumps({"id": "va-1", "question": "changed evaluation record"}) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "split digest mismatch for validation"):
                exclude_training_near_duplicates(root, root / "initial-audit.json")

    def test_rejects_flagged_record_question_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [{"id": "tr-1", "question": "A small brown dog runs quickly through the green field near the old stone bridge"}]
            validation = [{"id": "va-1", "question": "A small brown dog runs quickly across the green field near the old stone bridge"}]
            test = [{"id": "te-1", "question": "Why do clouds form high above the warm ocean?"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            audit_path = root / "initial-audit.json"
            audit_commonsenseqa(root, audit_path, threshold=0.5)
            changed_train = [{"id": "tr-1", "question": "A changed question retains the same record identifier"}]
            train_path = root / "train.jsonl"
            train_path.write_text(json.dumps(changed_train[0]) + "\n", encoding="utf-8")
            audit = json.loads(audit_path.read_text())
            audit["input_sha256"]["train"] = hashlib.sha256(train_path.read_bytes()).hexdigest()
            audit_path.write_text(json.dumps(audit), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "question digest mismatch"):
                exclude_training_near_duplicates(root, audit_path)

    def test_rejects_empty_or_invalid_split(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("train", "validation", "test"):
                (root / f"{name}.jsonl").write_text("", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                audit_commonsenseqa(root, root / "audit.json")


if __name__ == "__main__":
    unittest.main()
