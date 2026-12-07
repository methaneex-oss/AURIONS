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

    def test_excludes_only_digest_bound_training_cross_split_candidates(self):
        from aurions_ml.aqua_rat_quality_audit import exclude_training_near_duplicates

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [
                {"id": "tr-1", "question": "A small brown dog runs quickly through the green field near the old stone bridge"},
                {"id": "tr-2", "question": "A mathematician solves a quadratic equation using the discriminant"},
            ]
            validation = [{"id": "va-1", "question": "A small brown dog runs quickly through the green field near the old stone bridge"}]
            test = [{"id": "te-1", "question": "A train travels from the station to the city in three hours"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            validation_before = (root / "validation.jsonl").read_bytes()
            test_before = (root / "test.jsonl").read_bytes()
            audit_path = root / "audit-before.json"
            audit_aqua_rat(root, audit_path)
            removed = exclude_training_near_duplicates(root, audit_path)
            self.assertEqual(removed, 1)
            remaining = [json.loads(line) for line in (root / "train.jsonl").read_text().splitlines()]
            self.assertEqual([row["id"] for row in remaining], ["tr-2"])
            self.assertEqual((root / "validation.jsonl").read_bytes(), validation_before)
            self.assertEqual((root / "test.jsonl").read_bytes(), test_before)
            sidecar = json.loads((root / "training-near-duplicate-exclusions.json").read_text())
            self.assertEqual(sidecar["excluded_count"], 1)
            self.assertFalse(sidecar["evaluation_splits_modified"])

    def test_refuses_stale_audit_before_training_exclusion(self):
        from aurions_ml.aqua_rat_quality_audit import AquaRatAuditError, exclude_training_near_duplicates

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, row in (
                ("train", {"id": "tr-1", "question": "A small brown dog runs quickly through the green field"}),
                ("validation", {"id": "va-1", "question": "A small brown dog runs quickly across the green field"}),
                ("test", {"id": "te-1", "question": "A train travels through the city in three hours"}),
            ):
                (root / f"{name}.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
            audit_path = root / "audit.json"
            audit_aqua_rat(root, audit_path)
            with (root / "train.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"id": "tr-2", "question": "New record after audit"}) + "\n")
            with self.assertRaisesRegex(AquaRatAuditError, "changed since"):
                exclude_training_near_duplicates(root, audit_path)

    def test_numeric_parameter_variants_are_classified_as_same_template(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [{"id": "tr-1", "question": "A car travels 100 km in 2 hours. What is its average speed in km per hour? Explain the calculation and choose the correct answer."}]
            validation = [{"id": "va-1", "question": "A car travels 120 km in 2 hours. What is its average speed in km per hour? Explain the calculation and choose the correct answer."}]
            test = [{"id": "te-1", "question": "A train travels from the station to the city in three hours"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            result = audit_aqua_rat(root, root / "audit.json", threshold=0.5)
            self.assertEqual(result["candidate_pair_count"], 1)
            self.assertEqual(result["candidate_pairs"][0]["pair_class"], "same_template_parameter_variant")
            self.assertEqual(result["candidate_pair_counts_by_class"]["same_template_parameter_variant"], 1)

    def test_math_operator_changes_do_not_count_as_near_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [{"id": "tr-1", "question": "If 2x^2 + y^2 = 2xy, then (x - y)^2 ="}]
            validation = [{"id": "va-1", "question": "If 2x^2 + y^2 = 2xy, then (x + y)^2 ="}]
            test = [{"id": "te-1", "question": "A train travels from the station to the city in three hours"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            result = audit_aqua_rat(root, root / "audit.json", threshold=0.5)
            self.assertEqual(result["candidate_pair_count"], 0)

    def test_superscript_and_plain_digit_are_not_near_duplicate_equivalents(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            train = [{"id": "tr-1", "question": "Find x² when x is 3"}]
            validation = [{"id": "va-1", "question": "Find x2 when x is 3"}]
            test = [{"id": "te-1", "question": "A train travels from one city to another"}]
            for name, rows in (("train", train), ("validation", validation), ("test", test)):
                (root / f"{name}.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
                )
            result = audit_aqua_rat(root, root / "audit.json", threshold=0.5)
            self.assertEqual(result["candidate_pair_count"], 0)

    def test_superscript_and_caret_notation_share_math_identity(self):
        from aurions_ml.aqua_rat_quality_audit import _normalised_math_text

        self.assertEqual(_normalised_math_text("Find x² when x is 3"),
                         _normalised_math_text("Find x^2 when x is 3"))
        self.assertNotEqual(_normalised_math_text("Find x² when x is 3"),
                            _normalised_math_text("Find x2 when x is 3"))

    def test_rejects_empty_split(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("train", "validation", "test"):
                (root / f"{name}.jsonl").write_text("", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                audit_aqua_rat(root, root / "audit.json")


if __name__ == "__main__":
    unittest.main()
