from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aurions_ml.commonsenseqa_quality_audit import audit_commonsenseqa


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

    def test_rejects_empty_or_invalid_split(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("train", "validation", "test"):
                (root / f"{name}.jsonl").write_text("", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                audit_commonsenseqa(root, root / "audit.json")


if __name__ == "__main__":
    unittest.main()
