from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurions_ml import commonsenseqa_source_staging as staging


def row(record_id: str, question: str, *, labeled: bool = True):
    result = {
        "id": record_id,
        "question": {
            "stem": question,
            "question_concept": "concept",
            "choices": [
                {"label": "A", "text": "one"},
                {"label": "B", "text": "two"},
                {"label": "C", "text": "three"},
                {"label": "D", "text": "four"},
                {"label": "E", "text": "five"},
            ],
        },
    }
    if labeled:
        result["answerKey"] = "A"
    return result


class CommonsenseQAStagingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.output = self.root / "output"
        self.source.mkdir()
        self.splits = {
            "train": {
                "filename": "train_rand_split.jsonl", "url": "https://example.test/train",
                "expected_rows": 2, "labeled": True,
            },
            "validation": {
                "filename": "dev_rand_split.jsonl", "url": "https://example.test/dev",
                "expected_rows": 1, "labeled": True,
            },
            "test": {
                "filename": "test_rand_split_no_answers.jsonl", "url": "https://example.test/test",
                "expected_rows": 1, "labeled": False,
            },
        }
        self.rows = {
            "train": [row("tr-1", "Why do birds fly?"), row("tr-2", "Why do fish swim?")],
            "validation": [row("va-1", "Why do plants grow?")],
            "test": [row("te-1", "Why does rain fall?", labeled=False)],
        }
        self._write_sources()
        self.patch_splits = patch.object(staging, "SPLITS", self.splits)
        self.patch_revision = patch.object(staging, "EXPECTED_HF_REVISION", "fixture-revision")
        self.patch_splits.start()
        self.patch_revision.start()
        self.addCleanup(self.patch_splits.stop)
        self.addCleanup(self.patch_revision.stop)

    def tearDown(self):
        self.temp.cleanup()

    def _write_sources(self):
        checksums = {}
        for name, spec in self.splits.items():
            raw = "".join(json.dumps(item, sort_keys=True) + "\n" for item in self.rows[name]).encode()
            spec["bytes"] = len(raw)
            spec["sha256"] = hashlib.sha256(raw).hexdigest()
            (self.source / spec["filename"]).write_bytes(raw)
            if name == "train":
                checksums[spec["url"]] = {"checksum": spec["sha256"]}
        (self.source / "README.md").write_text(
            "The dataset is licensed under the MIT License.\n"
            "https://github.com/jonathanherzig/commonsenseqa/issues/5\n",
            encoding="utf-8",
        )
        (self.source / "dataset_infos.json").write_text(
            json.dumps({"default": {"download_checksums": checksums}}), encoding="utf-8"
        )

    def test_stages_all_splits_and_keeps_test_unlabeled(self):
        manifest = staging.stage_commonsenseqa(
            self.source, self.output, revision="fixture-revision"
        )
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["validation"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["test"]["candidate_record_count"], 1)
        self.assertFalse(manifest["review_state"]["training_authorized"])
        test_rows = [
            json.loads(line) for line in (self.output / "test.jsonl").read_text().splitlines()
        ]
        self.assertNotIn("answerKey", test_rows[0])
        self.assertEqual(test_rows[0]["id"], "te-1")

    def test_rejects_duplicate_json_keys(self):
        path = self.source / self.splits["train"]["filename"]
        path.write_text(
            '{"id":"x","id":"y","question":"q","question_concept":"c",'
            '"choices":{"label":["A","B","C","D","E"],"text":["1","2","3","4","5"]},'
            '"answerKey":"A"}\n',
            encoding="utf-8",
        )
        self.splits["train"]["bytes"] = path.stat().st_size
        self.splits["train"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        infos_path = self.source / "dataset_infos.json"
        infos = json.loads(infos_path.read_text(encoding="utf-8"))
        infos["default"]["download_checksums"][self.splits["train"]["url"]]["checksum"] = self.splits["train"]["sha256"]
        infos_path.write_text(json.dumps(infos), encoding="utf-8")
        with self.assertRaisesRegex(staging.CommonsenseQAStagingError, "duplicate JSON key"):
            staging.stage_commonsenseqa(self.source, self.output, revision="fixture-revision")

    def test_rejects_test_labels(self):
        self.rows["test"][0]["answerKey"] = "A"
        self._write_sources()
        with self.assertRaises(staging.CommonsenseQAStagingError):
            staging.stage_commonsenseqa(self.source, self.output, revision="fixture-revision")

    def test_removes_train_question_that_overlaps_evaluation_split(self):
        self.rows["validation"][0]["question"]["stem"] = self.rows["train"][0]["question"]["stem"]
        self._write_sources()
        manifest = staging.stage_commonsenseqa(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["train_eval_overlap_removed_count"], 1)
        train_rows = [json.loads(line) for line in (self.output / "train.jsonl").read_text().splitlines()]
        self.assertEqual([item["id"] for item in train_rows], ["tr-2"])

    def test_deduplicates_identical_training_questions(self):
        duplicate = row("tr-duplicate", "Why do birds fly?")
        self.rows["train"].append(duplicate)
        self.splits["train"]["expected_rows"] = 3
        self._write_sources()
        manifest = staging.stage_commonsenseqa(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 2)
        self.assertEqual(manifest["splits"]["train"]["exact_duplicate_removed_count"], 1)

    def test_excludes_conflicting_duplicate_training_targets(self):
        conflicting = row("tr-conflict", "Why do birds fly?")
        conflicting["answerKey"] = "B"
        self.rows["train"].append(conflicting)
        self.splits["train"]["expected_rows"] = 3
        self._write_sources()
        manifest = staging.stage_commonsenseqa(self.source, self.output, revision="fixture-revision")
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)
        self.assertEqual(manifest["splits"]["train"]["conflicting_duplicate_group_record_excluded_count"], 2)

    def test_privacy_rejection_sidecar_does_not_retain_text(self):
        self.rows["train"][0]["question"]["stem"] = "Contact me at private.person@example.org"
        self._write_sources()
        manifest = staging.stage_commonsenseqa(
            self.source, self.output, revision="fixture-revision"
        )
        self.assertEqual(manifest["privacy_screen"]["rejected_count"], 1)
        sidecar = json.loads((self.output / "privacy-rejections.json").read_text())
        self.assertEqual(sidecar[0]["record_id"], "tr-1")
        self.assertNotIn("private.person@example.org", json.dumps(sidecar))
        self.assertEqual(manifest["splits"]["train"]["candidate_record_count"], 1)

    def test_rejects_wrong_pinned_revision(self):
        with self.assertRaises(staging.CommonsenseQAStagingError):
            staging.stage_commonsenseqa(self.source, self.output, revision="other-revision")


if __name__ == "__main__":
    unittest.main()
