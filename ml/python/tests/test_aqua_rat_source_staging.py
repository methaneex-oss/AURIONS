from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurions_ml import aqua_rat_source_staging as staging


def record(question: str, *, answer: str = "A", rationale: str = "Step one. Step two."):
    return {
        "question": question,
        "options": ["A) 10", "B) 20", "C) 30", "D) 40", "E) 50"],
        "rationale": rationale,
        "correct": answer,
    }


class AquaRatStagingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.output = self.root / "output"
        self.source.mkdir()
        self.license_bytes = b"Apache License, Version 2.0\n"
        self.readme_bytes = b"This dataset is fully crowdsourced.\n"
        self.rows = {
            "train.json": [
                record("A worker makes 3 items per hour. How many in 4 hours?"),
                record("A shop has 5 boxes with 2 items each. How many items?", answer="B"),
            ],
            "dev.json": [record("A train travels 10 km in 2 hours. What is its speed?")],
            "test.json": [record("A car travels 30 km in 3 hours. What is its speed?")],
        }
        self.files = {}
        self._write_sources()
        self.patch_files = patch.object(staging, "FILES", self.files)
        self.patch_revision = patch.object(staging, "SOURCE_REVISION", "fixture-revision")
        self.patch_files.start()
        self.patch_revision.start()
        self.addCleanup(self.patch_files.stop)
        self.addCleanup(self.patch_revision.stop)

    def tearDown(self):
        self.temp.cleanup()

    def _write_sources(self):
        (self.source / "LICENSE").write_bytes(self.license_bytes)
        (self.source / "README.md").write_bytes(self.readme_bytes)
        self.files["LICENSE"] = {
            "bytes": len(self.license_bytes),
            "git_blob_sha1": staging.git_blob_sha1(self.license_bytes),
        }
        self.files["README.md"] = {
            "bytes": len(self.readme_bytes),
            "git_blob_sha1": staging.git_blob_sha1(self.readme_bytes),
        }
        for filename, rows in self.rows.items():
            raw = json.dumps(rows, ensure_ascii=False).encode("utf-8")
            (self.source / filename).write_bytes(raw)
            self.files[filename] = {
                "bytes": len(raw),
                "git_blob_sha1": staging.git_blob_sha1(raw),
            }

    def test_repairs_mojibake_in_question_and_rationale(self):
        self.rows["train.json"][0] = record(
            "What is 11â\x81„2 plus 1?",
            rationale="The fraction 11â\x81„2 is used here; the operation is xâˆ’3.",
        )
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        row = json.loads((self.output / "train.jsonl").read_text().splitlines()[0])
        self.assertIn("11⁄2", row["question"])
        self.assertIn("−", row["rationale"])
        self.assertNotIn("\x81", row["question"] + row["rationale"])
        self.assertEqual(manifest["encoding_screen"]["repaired_record_count"], 1)
        self.assertGreaterEqual(manifest["encoding_screen"]["repaired_field_count"], 2)
        repair_log = json.loads((self.output / "encoding-repairs.json").read_text())
        self.assertEqual(repair_log[0]["record_id"], "train:000001")
        self.assertIn("question", repair_log[0]["field_digests"])
        self.assertIn("rationale", repair_log[0]["field_digests"])
        self.assertNotIn("fraction", json.dumps(repair_log))

    def test_rejects_unresolved_mojibake_markers_after_repair(self):
        self.rows["train.json"][0] = record(
            "A clean English question.",
            rationale="Ânswer: the source rationale still contains a mojibake marker.",
        )
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["encoding_screen"]["unresolved_record_rejected_count"], 1)
        rejected = json.loads((self.output / "encoding-rejections.json").read_text())
        self.assertEqual(rejected[0]["reason"], "unresolved_control_replacement_or_mojibake_marker")

    def test_rejects_obvious_non_english_rationale_under_english_only_heuristic(self):
        self.rows["train.json"][0] = record(
            "A clean English question.",
            rationale="SOLUTION: Đây 1 time = T1. Dày 2 time = T2.",
        )
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["language_screen"]["rejected_record_count"], 1)
        rejected = json.loads((self.output / "language-rejections.json").read_text())
        self.assertEqual(rejected[0]["field_names"], ["rationale"])
        self.assertNotIn("Đây", json.dumps(rejected))

    def test_greek_math_symbols_do_not_trigger_language_review(self):
        rationale = "The area is πr², circumference is 2πr, and the result is 5π."
        for split in ("train.json", "dev.json", "test.json"):
            self.rows[split][0] = record(
                "A clean English question about a circle.",
                rationale=rationale,
            )
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["language_screen"]["rejected_record_count"], 0)
        self.assertTrue(manifest["splits"]["validation"]["evaluation_eligible"])
        self.assertTrue(manifest["splits"]["test"]["evaluation_eligible"])

    def test_preserves_flagged_evaluation_rows_and_marks_split_ineligible(self):
        self.rows["test.json"][0] = record(
            "A clean English question.",
            rationale="SOLUTION: Đây 1 time = T1. Dày 2 time = T2.",
        )
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertFalse(manifest["splits"]["test"]["evaluation_eligible"])
        self.assertEqual(
            manifest["splits"]["test"]["usage"],
            "quarantined_evaluation_language_review_required",
        )
        row = json.loads((self.output / "test.jsonl").read_text().splitlines()[0])
        self.assertEqual(row["rationale"], "SOLUTION: Đây 1 time = T1. Dày 2 time = T2.")
        rejected = json.loads((self.output / "language-rejections.json").read_text())
        self.assertEqual(rejected[0]["record_id"], "test:000001")
        self.assertFalse(manifest["quality_checks"]["test_evaluation_eligible"])

    def test_rejects_unresolved_control_characters_in_training(self):
        self.rows["train.json"][0] = record("A question with an invalid \x00 control character.")
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["encoding_screen"]["unresolved_record_rejected_count"], 1)
        rejected = json.loads((self.output / "encoding-rejections.json").read_text())
        self.assertEqual(rejected[0]["field_names"], ["question"])
        self.assertNotIn("invalid", json.dumps(rejected).lower())

    def test_rejects_unresolved_control_characters_in_evaluation(self):
        self.rows["test.json"][0] = record("A question with an invalid \x00 control character.")
        self._write_sources()
        with self.assertRaisesRegex(staging.AquaStagingError, "unresolved encoding/control"):
            staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")

    def test_stages_normalized_splits_and_keeps_test_labeled_but_sealed(self):
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["validation"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["test"]["candidate_record_count"], 1)
        self.assertFalse(manifest["review_state"]["training_authorized"])
        test_row = json.loads((self.output / "test.jsonl").read_text().splitlines()[0])
        self.assertEqual(test_row["answerKey"], "A")
        self.assertEqual(test_row["rationale_quality"], "crowdsourced_unverified")

    def test_accepts_jsonl_source_representation(self):
        raw = "".join(json.dumps(item) + "\n" for item in self.rows["train.json"]).encode("utf-8")
        (self.source / "train.json").write_bytes(raw)
        self.files["train.json"] = {
            "bytes": len(raw),
            "git_blob_sha1": staging.git_blob_sha1(raw),
        }
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)

    def test_rejects_wrong_pinned_revision(self):
        with self.assertRaisesRegex(staging.AquaStagingError, "revision"):
            staging.stage_aqua_rat(self.source, self.output, revision="other")

    def test_excludes_conflicting_duplicate_questions(self):
        self.rows["train.json"].append(record(self.rows["train.json"][0]["question"], answer="B"))
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["conflicting_duplicate_record_excluded_count"], 2)

    def test_same_target_rationale_variations_deduplicate_without_answer_conflict(self):
        self.rows["train.json"].append(
            record(self.rows["train.json"][0]["question"], answer="A", rationale="An alternate worked explanation.")
        )
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["conflicting_duplicate_record_excluded_count"], 0)
        self.assertEqual(manifest["splits"]["train"]["rationale_variation_group_count"], 1)

    def test_same_question_with_different_choices_but_same_target_deduplicates(self):
        variant = record(self.rows["train.json"][0]["question"], answer="B")
        variant["options"] = ["A) 11", "B) 10", "C) 33", "D) 44", "E) 55"]
        self.rows["train.json"].append(variant)
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["conflicting_duplicate_record_excluded_count"], 0)

    def test_question_punctuation_variants_are_deduplicated(self):
        variant = record(self.rows["train.json"][0]["question"].rstrip(".") + "?")
        self.rows["train.json"].append(variant)
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 1)

    def test_superscript_is_not_collapsed_into_an_ordinary_digit(self):
        self.rows["train.json"] = [
            record("Find x² when x is 3."),
            record("Find x2 when x is 3."),
            record("A separate unique problem."),
        ]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 3)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 0)

    def test_superscript_and_caret_notation_are_equivalent(self):
        self.rows["train.json"] = [
            record("Find x² when x is 3."),
            record("Find x^2 when x is 3."),
            record("A separate unique problem."),
        ]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 1)

    def test_superscript_letter_is_not_collapsed_into_plain_text(self):
        self.rows["train.json"] = [
            record("Find xᵃ when x is 3."),
            record("Find xa when x is 3."),
            record("A separate unique problem."),
        ]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 3)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 0)

    def test_superscript_letter_and_caret_notation_are_equivalent(self):
        self.rows["train.json"] = [
            record("Find xᵃ when x is 3."),
            record("Find x^a when x is 3."),
            record("A separate unique problem."),
        ]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 1)

    def test_subscript_is_not_collapsed_into_an_ordinary_digit(self):
        self.rows["train.json"] = [
            record("Find a₁ when a is 3."),
            record("Find a1 when a is 3."),
            record("A separate unique problem."),
        ]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 3)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 0)

    def test_fraction_slash_and_ascii_slash_normalize_to_same_question(self):
        self.rows["train.json"] = [
            record("A boat travels 11⁄2 hours downstream and 1 hour upstream."),
            record("A separate unique problem."),
            record("A boat travels 11/2 hours downstream and 1 hour upstream."),
        ]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 1)

    def test_number_unit_spacing_variants_are_deduplicated(self):
        self.rows["train.json"] = [
            record("A car travels 100 metres in 10 seconds. What is its speed?"),
            record("A car travels 100metres in 10seconds. What is its speed?"),
            record("A separate unique problem."),
        ]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 1)

    def test_currency_spacing_variants_with_conflicting_targets_are_excluded(self):
        question_a = "The length of a rectangular plot is 20 metres more than its breadth. If the cost of fencing the plot @ Rs. 26.50 per metre is Rs. 5300, what is the length of the plot in metres?"
        question_b = "The length of a rectangular plot is 20 metres more than its breadth. If the cost of fencing the plot @Rs.26.50 per metre is Rs.5300, what is the length of the plot in metres?"
        self.rows["train.json"] = [
            record(question_a, answer="A"),
            record(question_b, answer="B"),
            record("A unique unrelated problem with no duplicate question."),
        ]
        self.rows["train.json"][1]["options"] = ["A) 10", "B) 60", "C) 30", "D) 40", "E) 50"]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["conflicting_duplicate_record_excluded_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["conflicting_question_target_group_count"], 1)

    def test_unicode_math_operator_equivalents_normalize_without_changing_sign(self):
        self.rows["train.json"] = [
            record("Which values satisfy 4–x^2 ≥ 0?", answer="A"),
            record("A separate unique question about a number sequence.", answer="B"),
        ]
        self.rows["train.json"][0]["options"] = ["A) -2 <= x <= 2", "B) 2", "C) 3", "D) 4", "E) 5"]
        self.rows["train.json"].append(
            record("Which values satisfy 4-x^2 >= 0?", answer="A")
        )
        self.rows["train.json"][2]["options"] = ["A) -2 <= x <= 2", "B) 2", "C) 3", "D) 4", "E) 5"]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 1)

    def test_same_question_with_different_correct_targets_is_excluded(self):
        variant = record(self.rows["train.json"][0]["question"], answer="A")
        variant["options"] = ["A) 11", "B) 22", "C) 33", "D) 44", "E) 55"]
        self.rows["train.json"].append(variant)
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["conflicting_duplicate_record_excluded_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["conflicting_question_target_group_count"], 1)

    def test_removes_train_question_overlapping_blind_test(self):
        self.rows["train.json"][0]["question"] = self.rows["test.json"][0]["question"]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["train_eval_overlap_removed_count"], 1)

    def test_removes_train_question_overlap_even_when_evaluation_choices_differ(self):
        self.rows["train.json"][0]["question"] = self.rows["test.json"][0]["question"]
        self.rows["train.json"][0]["options"] = ["A) 11", "B) 22", "C) 33", "D) 44", "E) 55"]
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["train_eval_overlap_removed_count"], 1)

    def test_rejects_malformed_validation_instead_of_changing_eval_split(self):
        self.rows["dev.json"][0]["options"] = ["A) only one option"]
        self._write_sources()
        with self.assertRaisesRegex(staging.AquaStagingError, "validation split contains malformed"):
            staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")

    def test_rejects_pii_in_blind_test(self):
        self.rows["test.json"][0]["question"] = "Contact me at private.person@example.org"
        self._write_sources()
        with self.assertRaisesRegex(staging.AquaStagingError, "evaluation record"):
            staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")

    def test_does_not_join_multiple_choice_numbers_into_phone_number(self):
        values = [
            "ABC company pays an average of $240 per vehicle overall.",
            "The math is 240*8 cars-3*120=1340.",
            "300", "420", "912", "1340", "1500",
        ]
        self.assertEqual(staging._privacy_flags(values), [])

    def test_rejects_bad_license_blob(self):
        self.license_bytes = b"unknown license\n"
        self._write_sources()
        with self.assertRaisesRegex(staging.AquaStagingError, "Apache-2.0"):
            staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")

    def test_excludes_training_rows_without_rationales(self):
        self.rows["train.json"][0]["rationale"] = ""
        self._write_sources()
        manifest = staging.stage_aqua_rat(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["missing_rationale_rejected_count"], 1)


if __name__ == "__main__":
    unittest.main()
