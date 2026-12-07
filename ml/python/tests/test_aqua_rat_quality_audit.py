from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aurions_ml.aqua_rat_quality_audit import audit_aqua_rat


class AquaRatNearDuplicateAuditTests(unittest.TestCase):
    def test_reports_cross_split_near_duplicates_without_mutating_splits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [{"id": "tr-1", "question": "A small brown dog runs quickly through the green field near the old stone bridge"}]
            validation = [{"id": "va-1", "question": "A small brown dog runs quickly across the green field near the old stone bridge"}]
            test = [{"id": "te-1", "question": "A train travels from the station to the city in three hours"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            before = (root / "train.jsonl").read_bytes()
            result = audit_aqua_rat(root, root / "audit.json", threshold=0.5)
            self.assertEqual(result["record_count"], 3)
            self.assertEqual(result["candidate_pair_count"], 1)
            self.assertEqual(result["candidate_pairs"][0]["pair_type"], "train_evaluation_near_duplicate")
            self.assertEqual((root / "train.jsonl").read_bytes(), before)
            self.assertNotIn("small brown dog", (root / "audit.json").read_text())

    def test_rejects_empty_split(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("train", "validation", "test"):
                (root / f"{name}.jsonl").write_text("", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                audit_aqua_rat(root, root / "audit.json")


if __name__ == "__main__":
    unittest.main()
