from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path

from aurions_ml.strategyqa_source_staging import (
    EXPECTED_COMMIT,
    StrategyQAStagingError,
    stage_strategyqa,
)


def _row(qid: str, question: str):
    return {
        "qid": qid,
        "term": "Wikipedia term to exclude",
        "description": "Potentially third-party description to exclude",
        "question": question,
        "answer": True,
        "facts": ["Wikipedia-derived fact to exclude"],
        "decomposition": ["What is the first intermediate fact?", "Does it imply the answer?"],
        "evidence": [["Wikipedia paragraph id"]],
    }


def _stage_with_test_archive(source: Path, output: Path, archive_path: Path):
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    with patch("aurions_ml.strategyqa_source_staging.EXPECTED_TEST_ARCHIVE_SHA256", digest):
        return stage_strategyqa(source, output, test_archive=archive_path)


def _fixture(root: Path, train_qid: str = "train-1", dev_qid: str = "dev-1"):
    (root / "LICENSE").write_text(
        "MIT License\n\nCopyright (c) 2021 Elad Segal\nPermission is hereby granted.\n",
        encoding="utf-8",
    )
    (root / "README.md").write_text(
        "The official StrategyQA dataset files are documented here.",
        encoding="utf-8",
    )
    data = root / "data" / "strategyqa"
    data.mkdir(parents=True)
    (data / "train.json").write_text(json.dumps([_row(train_qid, "Does A imply B?")]), encoding="utf-8")
    (data / "dev.json").write_text(json.dumps([_row(dev_qid, "Does C imply D?")]), encoding="utf-8")


class StrategyQASourceStagingTests(unittest.TestCase):
    def test_stages_only_question_answer_and_decomposition(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            output = Path(directory) / "output"
            source.mkdir()
            _fixture(source)
            manifest = stage_strategyqa(source, output)
            train = json.loads((output / "train-allowed.jsonl").read_text().splitlines()[0])
            self.assertEqual(set(train), {"qid", "question", "answer", "decomposition"})
            self.assertEqual(manifest["splits"]["train"]["record_count"], 1)
            self.assertEqual(manifest["splits"]["dev"]["usage"], "frozen_validation_only_never_training")
            self.assertEqual(manifest["field_policy"]["excluded"], ["facts", "term", "description", "evidence"])
            self.assertFalse(manifest["review_state"]["training_authorized"])


    def test_stages_only_official_test_json_from_archive_and_freezes_it(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source)
            archive_path = Path(directory) / "official.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("strategyqa_test.json", json.dumps([{
                    "qid": "test-1",
                    "question": "Does G imply H?",
                    "answer": None,
                    "facts": ["excluded source fact"],
                }]))
                archive.writestr("strategyqa_train_paragraphs.json", "Wikipedia paragraph text must not be staged")
            output = Path(directory) / "output"
            manifest = _stage_with_test_archive(source, output, archive_path)
            test_row = json.loads((output / "test-allowed.jsonl").read_text().splitlines()[0])
            self.assertEqual(set(test_row), {"qid", "question", "answer", "decomposition"})
            self.assertEqual(manifest["splits"]["test"]["record_count"], 1)
            self.assertEqual(manifest["splits"]["test"]["usage"], "frozen_blind_evaluation_only_never_training")
            self.assertEqual(manifest["splits"]["test"]["unlabeled_answer_count"], 1)
            self.assertEqual(manifest["splits"]["test"]["decomposition_missing_or_omitted_count"], 1)
            self.assertEqual(manifest["source"]["official_test_member"], "strategyqa_test.json")
            self.assertTrue(manifest["source"]["official_test_archive_sha256"])
            self.assertNotIn("Wikipedia paragraph text", (output / "test-allowed.jsonl").read_text())

    def test_rejects_labeled_answers_in_blind_test_archive(self):
        for answer in (True, "yes", "no"):
            with self.subTest(answer=answer), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "source"
                source.mkdir()
                _fixture(source)
                archive_path = Path(directory) / "official.zip"
                with zipfile.ZipFile(archive_path, "w") as archive:
                    archive.writestr("strategyqa_test.json", json.dumps([{
                        "qid": "test-1",
                        "question": "Does G imply H?",
                        "answer": answer,
                    }]))
                with self.assertRaisesRegex(StrategyQAStagingError, "must remain unlabeled"):
                    _stage_with_test_archive(source, Path(directory) / "output", archive_path)

    def test_rejects_unreviewed_source_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source)
            train_path = source / "data" / "strategyqa" / "train.json"
            row = _row("train-1", "Does A imply B?")
            row["contact_email"] = "person@example.com"
            train_path.write_text(json.dumps([row]), encoding="utf-8")
            with self.assertRaisesRegex(StrategyQAStagingError, "unreviewed source fields"):
                stage_strategyqa(source, Path(directory) / "output")

    def test_rejects_duplicate_json_object_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source)
            train_path = source / "data" / "strategyqa" / "train.json"
            train_path.write_text(
                '[{"qid":"first","qid":"second","question":"Does A imply B?",'
                '"answer":true,"decomposition":["Step one","Step two"]}]',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(StrategyQAStagingError, "duplicate JSON key"):
                stage_strategyqa(source, Path(directory) / "output")

    def test_rejects_decomposition_in_blind_test_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source)
            archive_path = Path(directory) / "official.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("strategyqa_test.json", json.dumps([{
                    "qid": "test-1",
                    "question": "Does G imply H?",
                    "answer": None,
                    "decomposition": ["Leaked rationale step one", "Leaked rationale step two"],
                }]))
            with self.assertRaisesRegex(StrategyQAStagingError, "must not contain a decomposition"):
                _stage_with_test_archive(source, Path(directory) / "output", archive_path)

    def test_rejects_unpinned_official_test_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source)
            archive_path = Path(directory) / "official.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("strategyqa_test.json", json.dumps([{
                    "qid": "test-1", "question": "Does G imply H?", "answer": None,
                }]))
            with patch("aurions_ml.strategyqa_source_staging.EXPECTED_TEST_ARCHIVE_SHA256", "0" * 64):
                with self.assertRaisesRegex(StrategyQAStagingError, "digest differs from the pinned"):
                    stage_strategyqa(source, Path(directory) / "output", test_archive=archive_path)

    def test_rejects_train_dev_qid_leakage(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source, train_qid="same", dev_qid="same")
            with self.assertRaisesRegex(StrategyQAStagingError, "qid leakage"):
                stage_strategyqa(source, Path(directory) / "output")

    def test_rejects_non_boolean_answer_and_short_decomposition(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source)
            data = source / "data" / "strategyqa" / "train.json"
            row = _row("train-1", "Does A imply B?")
            row["answer"] = "true"
            data.write_text(json.dumps([row]), encoding="utf-8")
            with self.assertRaisesRegex(StrategyQAStagingError, "answer must be boolean"):
                stage_strategyqa(source, Path(directory) / "output")

            row = _row("train-1", "Does A imply B?")
            row["decomposition"] = ["Only one step"]
            valid = _row("train-2", "Does E imply F?")
            data.write_text(json.dumps([row, valid]), encoding="utf-8")
            manifest = stage_strategyqa(source, Path(directory) / "output")
            self.assertEqual(manifest["splits"]["train"]["record_count"], 1)
            self.assertEqual(manifest["splits"]["train"]["excluded_short_decomposition_count"], 1)


    def test_deduplicates_identical_questions_and_quarantines_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source)
            train_path = source / "data" / "strategyqa" / "train.json"
            exact_a = _row("train-a", "Same normalized question?")
            exact_b = _row("train-b", "  SAME NORMALIZED QUESTION? ")
            conflict = _row("train-c", "Conflicting question?")
            conflict_answer = _row("train-d", "Conflicting question?")
            conflict_answer["answer"] = False
            unique = _row("train-e", "Unique question?")
            train_path.write_text(
                json.dumps([exact_a, exact_b, conflict, conflict_answer, unique]),
                encoding="utf-8",
            )
            output = Path(directory) / "output"
            manifest = stage_strategyqa(source, output)
            self.assertEqual(manifest["splits"]["train"]["record_count"], 2)
            self.assertEqual(manifest["splits"]["train"]["excluded_exact_duplicate_count"], 1)
            self.assertEqual(manifest["splits"]["train"]["excluded_conflicting_duplicate_record_count"], 2)
            report = json.loads((output / "duplicate-review.json").read_text())
            self.assertEqual(len(report["train"]), 2)
            serialized_review = json.dumps(report)
            self.assertNotIn("Same normalized question", serialized_review)
            self.assertNotIn("Conflicting question", serialized_review)
            self.assertIn("record_ids", report["train"][0])

    def test_rejects_unpinned_source_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.mkdir()
            _fixture(source)
            with self.assertRaisesRegex(StrategyQAStagingError, "pinned upstream revision"):
                stage_strategyqa(source, Path(directory) / "output", commit="wrong")


if __name__ == "__main__":
    unittest.main()
