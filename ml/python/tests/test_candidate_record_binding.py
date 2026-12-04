from __future__ import annotations

import unittest

from aurions_ml.admission import AdmissionResult, AdmittedSource, DatasetSplit
from aurions_ml.candidate_record_binding import (
    CandidateBindingError,
    bind_candidate_record,
    bind_candidate_records,
)


def _admission(*, source_origin_json=None, purpose="foundation_pretraining"):
    digest = "a" * 64
    source = AdmittedSource(
        source_ref="https://example.org/dataset/train.jsonl",
        source_content_sha256=digest,
        source_origin_json=source_origin_json or (
            '{"acquisition_method":"official_release_download",'
            '"origin_ref":"https://example.org/dataset/train.jsonl",'
            '"acquired_at":"2026-12-04T10:00:00Z"}'
        ),
        license_or_terms_ref="https://example.org/LICENSE",
        license_or_terms_digest="b" * 64,
        authorization_id="12345678-1234-1234-1234-123456789abc",
        authorization_record_digest="c" * 64,
        approval_decision_ref="owner-approval:request-123",
        source_artifact_ref=f"artifact://sha256/{digest}",
        transformation_lineage_refs=("normalize-v1",),
    )
    return AdmissionResult(
        manifest_id="12345678-1234-1234-1234-123456789abc",
        manifest_digest="d" * 64,
        owner_ref="owner:test",
        model_family_ref="model:aurions",
        training_purpose=purpose,
        policy_version_ref="policy:v1",
        sources=(source,),
        splits=(
            DatasetSplit("train", "artifact://sha256/" + "1" * 64, "1" * 64),
            DatasetSplit("validation", "artifact://sha256/" + "2" * 64, "2" * 64),
            DatasetSplit("held_out", "artifact://sha256/" + "3" * 64, "3" * 64),
        ),
        derived_artifact_refs=(),
    )


def _candidate(**overrides):
    result = {
        "record_id": "gsm8k:train:0001",
        "record_type": "reasoning",
        "language": "en",
        "text": "A multi-step arithmetic question with a worked solution.",
        "task": "Solve the arithmetic problem.",
        "expected_output": "42",
        "reasoning_evidence": "The calculation gives 42.",
        "source_ref": "https://example.org/dataset/train.jsonl",
        "source_content_sha256": "a" * 64,
        "split": "train",
    }
    result.update(overrides)
    return result


class CandidateRecordBindingTests(unittest.TestCase):
    def test_binds_candidate_to_exact_admitted_source_and_defaults_quality_pending(self):
        record = bind_candidate_record(_candidate(), _admission())
        self.assertEqual(record["schema_version"], "aurions.dataset-record.v1")
        self.assertEqual(record["source"]["authorization_id"], "12345678-1234-1234-1234-123456789abc")
        self.assertEqual(record["source"]["license_or_terms_sha256"], "b" * 64)
        self.assertEqual(record["source"]["transformation_refs"], ["normalize-v1"])
        self.assertEqual(record["quality"], {"status": "pending", "score": 0.0, "review_ref": None})
        self.assertEqual(record["sensitivity"], 0)
        self.assertEqual(record["split"], "train")

    def test_rejects_source_identity_or_digest_mismatch(self):
        with self.assertRaises(CandidateBindingError):
            bind_candidate_record(_candidate(source_ref="https://wrong.example/source"), _admission())
        with self.assertRaises(CandidateBindingError):
            bind_candidate_record(_candidate(source_content_sha256="e" * 64), _admission())

    def test_rejects_missing_split_unknown_fields_and_non_pretraining_purpose(self):
        with self.assertRaises(CandidateBindingError):
            bind_candidate_record(_candidate(split="test"), _admission())
        with self.assertRaises(CandidateBindingError):
            bind_candidate_record(_candidate(unreviewed_extra="not allowed"), _admission())
        with self.assertRaises(CandidateBindingError):
            bind_candidate_record(_candidate(), _admission(purpose="instruction_sft"))

    def test_approved_quality_requires_review_reference(self):
        with self.assertRaises(CandidateBindingError):
            bind_candidate_record(
                _candidate(quality={"status": "approved", "score": 1.0, "review_ref": None}),
                _admission(),
            )
        record = bind_candidate_record(
            _candidate(quality={"status": "approved", "score": 1.0, "review_ref": "review:abc"}),
            _admission(),
        )
        self.assertEqual(record["quality"]["status"], "approved")

    def test_rejects_invalid_source_origin_and_duplicate_record_ids(self):
        with self.assertRaises(CandidateBindingError):
            bind_candidate_record(_candidate(), _admission(source_origin_json="not-json"))
        duplicate = _candidate()
        with self.assertRaises(CandidateBindingError):
            list(bind_candidate_records([duplicate, duplicate], _admission()))


if __name__ == "__main__":
    unittest.main()
