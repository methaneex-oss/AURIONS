from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aurions_ml.reasoning_source_staging import (
    AQUA_COMMIT,
    SVAMP_COMMIT,
    ReasoningStagingError,
    stage_reasoning_sources,
    _rationale_marker,
)


AQUA_LICENSE = b"Copyright 2017 Google Inc.\nLicensed under the Apache License, Version 2.0 (the License).\n"
SVAMP_LICENSE = b"MIT License\nCopyright (c) 2021 Arkil Patel\n"
AQUA_README = b"Dataset files train.json dev.json test.json; about 100,000 algebraic word problems.\n"
SVAMP_README = b"SVAMP.json is the Complete challenge set to be used for evaluation.\n"


def aqua_row(question: str, correct: str = "B") -> dict:
    return {
        "question": question,
        "options": ["A) 7", "B) 12", "C) 9", "D) 16", "E) 24"],
        "rationale": "Multiply 3 by 4 to obtain 12. Answer is B.",
        "correct": correct,
    }


def svamp_row(record_id: str, equation: str = "(12.0 - 5.0)", answer: float = 7.0) -> dict:
    return {
        "ID": record_id,
        "Body": f"There are 12 apples in a basket, scenario {record_id}.",
        "Question": f"How many remain after 5 are eaten in {record_id}?",
        "Equation": equation,
        "Answer": answer,
        "Type": "Subtraction",
    }


class ReasoningSourceStagingTests(unittest.TestCase):
    def _sources(self, root: Path):
        aqua = root / "aqua"
        svamp = root / "svamp"
        aqua.mkdir()
        svamp.mkdir()
        (aqua / "LICENSE").write_bytes(AQUA_LICENSE)
        (aqua / "README.md").write_bytes(AQUA_README)
        (aqua / "train.json").write_text(json.dumps(aqua_row("Train question one?")) + "\n", encoding="utf-8")
        (aqua / "dev.json").write_text(json.dumps(aqua_row("Validation question two?", "A")) + "\n", encoding="utf-8")
        (aqua / "test.json").write_text(json.dumps(aqua_row("Held out question three?", "C")) + "\n", encoding="utf-8")
        (svamp / "LICENSE").write_bytes(SVAMP_LICENSE)
        (svamp / "README.md").write_bytes(SVAMP_README)
        (svamp / "SVAMP.json").write_text(
            json.dumps([
                svamp_row("chal-1"),
                svamp_row("chal-2", equation="(12.0 - 5.0)", answer=9.0),
            ]),
            encoding="utf-8",
        )
        return aqua, svamp

    def test_stages_aqua_splits_and_svamp_only_as_verified_held_out(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            output = root / "out"
            manifest = stage_reasoning_sources(
                aqua_source_dir=aqua,
                svamp_source_dir=svamp,
                output_dir=output,
            )
            self.assertEqual(manifest["sources"]["aqua_rat"]["splits"]["train"]["record_count"], 1)
            self.assertEqual(manifest["sources"]["aqua_rat"]["splits"]["dev"]["usage"], "validation_candidate_only")
            self.assertEqual(manifest["sources"]["aqua_rat"]["splits"]["test"]["usage"], "frozen_held_out_never_training")
            self.assertEqual(manifest["sources"]["svamp"]["equation_answer_verified_count"], 1)
            self.assertEqual(manifest["sources"]["svamp"]["equation_answer_rejected_count"], 1)
            self.assertEqual(manifest["review_state"]["dataset_admission"], "not_admitted")
            self.assertFalse(manifest["review_state"]["training_authorized"])
            train = [json.loads(line) for line in (output / "train.jsonl").read_text(encoding="utf-8").splitlines()]
            validation = [json.loads(line) for line in (output / "validation.jsonl").read_text(encoding="utf-8").splitlines()]
            held_out = [json.loads(line) for line in (output / "held_out.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(train), 1)
            self.assertEqual(len(validation), 1)
            self.assertEqual(len(held_out), 2)
            self.assertTrue(all(row["split"] == "held_out" for row in held_out))
            self.assertTrue(any(row["record_id"] == "svamp-chal-1" for row in held_out))
            self.assertFalse(any(row["record_id"] == "svamp-chal-2" for row in held_out))

    def test_rationale_marker_uses_only_the_terminal_answer_line(self):
        self.assertEqual(
            _rationale_marker("Answer E: this option is eliminated.\nA"),
            "A",
        )
        self.assertIsNone(
            _rationale_marker("Answer D: this option is false.\n(D) is outside the possible range.")
        )

    def test_excludes_known_ocr_control_tokens_and_reports_source_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            corrupted = aqua_row("Corrupted question @SS with OCR control tokens?")
            (aqua / "train.json").write_text(
                json.dumps(corrupted) + "\n" + json.dumps(aqua_row("Clean train question?")) + "\n",
                encoding="utf-8",
            )
            output = root / "out"
            manifest = stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=output)
            metrics = manifest["sources"]["aqua_rat"]["splits"]["train"]
            self.assertEqual(metrics["ocr_artifact_excluded_record_count"], 1)
            self.assertEqual(metrics["record_count"], 1)
            audit = json.loads((output / "aqua-rat-duplicate-review.json").read_text(encoding="utf-8"))
            self.assertEqual(audit["ocr_artifact_exclusions"][0]["source_line_numbers"], [1])
            train = [json.loads(line) for line in (output / "train.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(train), 1)
            self.assertEqual(train[0]["task"], "Clean train question?")

    def test_answer_mismatch_and_privacy_flags_are_reported_not_silently_cleared(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            mismatch = aqua_row("A secret can be told only to two people; secret = 2+6+18+54+162. What is the total?")
            mismatch["rationale"] = "The final result is 12.\\nAnswer is A."
            (aqua / "train.json").write_text(
                json.dumps(mismatch) + "\n" + json.dumps(aqua_row("A secret is passed along; secret = 2+6+18+54+162. How many hear it?")) + "\n",
                encoding="utf-8",
            )
            output = root / "out"
            manifest = stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=output)
            self.assertEqual(manifest["review_artifacts"]["rationale_answer_mismatch_count"], 1)
            self.assertEqual(manifest["review_state"]["dataset_admission"], "not_admitted")
            self.assertEqual(manifest["sources"]["aqua_rat"]["splits"]["train"]["rationale_answer_marker_mismatch_excluded_record_count"], 1)
            train = [json.loads(line) for line in (output / "train.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(train), 1)
            self.assertIn("secret = 2+6+18+54+162", train[0]["task"])
            audit = json.loads((output / "aqua-rat-duplicate-review.json").read_text(encoding="utf-8"))
            self.assertEqual(audit["rationale_answer_mismatches"][0]["terminal_rationale_option"], "A")
            privacy = json.loads((output / "privacy-signal-review.json").read_text(encoding="utf-8"))
            self.assertTrue(all(item["review_state"] == "pending_independent_review" for item in privacy))
            self.assertTrue(all(item["admission_blocking"] for item in privacy))

    def test_rejects_wrong_source_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            with self.assertRaises(ReasoningStagingError):
                stage_reasoning_sources(
                    aqua_source_dir=aqua,
                    svamp_source_dir=svamp,
                    output_dir=root / "out",
                    aqua_commit="0" * 40,
                )

    def test_rejects_changed_license_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            (aqua / "LICENSE").write_text("unknown license", encoding="utf-8")
            with self.assertRaises(ReasoningStagingError):
                stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=root / "out")

    def test_same_correct_answer_duplicate_question_keeps_one_representative(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            first = aqua_row("Repeated question?")
            second = aqua_row("Repeated question?")
            second["options"] = ["A) 12", "B) 7", "C) 9", "D) 16", "E) 24"]
            second["correct"] = "A"
            second["rationale"] = "A different valid rationale for the same answer."
            (aqua / "train.json").write_text(
                json.dumps(first) + "\n" + json.dumps(second) + "\n" + json.dumps(aqua_row("Unique train question?")) + "\n",
                encoding="utf-8",
            )
            output = root / "out"
            manifest = stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=output)
            train_metrics = manifest["sources"]["aqua_rat"]["splits"]["train"]
            self.assertEqual(train_metrics["same_correct_answer_duplicate_removed_count"], 1)
            self.assertEqual(train_metrics["conflicting_duplicate_excluded_record_count"], 0)
            train = [json.loads(line) for line in (output / "train.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(train), 2)

    def test_conflicting_answer_duplicate_question_excludes_the_whole_group(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            first = aqua_row("Conflicting question?")
            second = aqua_row("Conflicting question?", "C")
            (aqua / "train.json").write_text(
                json.dumps(first) + "\n" + json.dumps(second) + "\n" + json.dumps(aqua_row("Unique train question?")) + "\n",
                encoding="utf-8",
            )
            output = root / "out"
            manifest = stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=output)
            train_metrics = manifest["sources"]["aqua_rat"]["splits"]["train"]
            self.assertEqual(train_metrics["conflicting_duplicate_excluded_record_count"], 2)
            train = [json.loads(line) for line in (output / "train.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(train), 1)
            self.assertEqual(train[0]["task"], "Unique train question?")

    def test_excludes_all_cross_split_question_occurrences_and_reports_them(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            (aqua / "train.json").write_text(
                json.dumps(aqua_row("Train question one?")) + "\n"
                + json.dumps(aqua_row("Unique train question four?")) + "\n",
                encoding="utf-8",
            )
            (aqua / "dev.json").write_text(
                json.dumps(aqua_row("Train question one?", "A")) + "\n"
                + json.dumps(aqua_row("Unique validation question five?", "C")) + "\n",
                encoding="utf-8",
            )
            output = root / "out"
            manifest = stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=output)
            self.assertEqual(len(manifest["sources"]["aqua_rat"]["duplicate_review"]["cross_split"]), 1)
            self.assertEqual(manifest["sources"]["aqua_rat"]["splits"]["train"]["cross_split_excluded_record_count"], 1)
            self.assertEqual(manifest["sources"]["aqua_rat"]["splits"]["dev"]["cross_split_excluded_record_count"], 1)
            train = [json.loads(line) for line in (output / "train.jsonl").read_text(encoding="utf-8").splitlines()]
            validation = [json.loads(line) for line in (output / "validation.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(train), 1)
            self.assertEqual(len(validation), 1)
            self.assertNotEqual(train[0]["task"], validation[0]["task"])

    def test_rejects_malformed_aqua_option_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            row = aqua_row("Bad options?")
            row["options"] = ["A) 1", "A) 2", "C) 3", "D) 4", "E) 5"]
            (aqua / "train.json").write_text(json.dumps(row) + "\n", encoding="utf-8")
            with self.assertRaises(ReasoningStagingError):
                stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=root / "out")

    def test_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            (aqua / "train.json").write_text(
                '{"question":"x","question":"y","options":["A)1","B)2","C)3","D)4","E)5"],"rationale":"r","correct":"A"}\n',
                encoding="utf-8",
            )
            with self.assertRaises(ReasoningStagingError):
                stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=root / "out")

    def test_rejects_unknown_svamp_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            aqua, svamp = self._sources(root)
            row = svamp_row("chal-3")
            row["private_metadata"] = "not reviewed"
            (svamp / "SVAMP.json").write_text(json.dumps([row]), encoding="utf-8")
            with self.assertRaises(ReasoningStagingError):
                stage_reasoning_sources(aqua_source_dir=aqua, svamp_source_dir=svamp, output_dir=root / "out")


if __name__ == "__main__":
    unittest.main()
