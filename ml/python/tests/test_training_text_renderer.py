from __future__ import annotations

import hashlib
import uuid

import pytest

from aurions_ml.artifact_store import ArtifactStore
from aurions_ml.dataset_records import SCHEMA_VERSION
from aurions_ml.training_text_renderer import (
    TRANSFORMATION_REF,
    TrainingTextRenderError,
    render_record,
    render_training_splits,
    store_rendered_training_splits,
)


def _record(index: int, split: str, *, record_type: str = "reasoning", quality: str = "approved"):
    digest = f"{index:064x}"
    return {
        "schema_version": SCHEMA_VERSION,
        "record_id": f"renderer-{index}",
        "record_type": record_type,
        "language": "en",
        "text": f"Source passage for example {index}.",
        "task": f"Solve example {index}.",
        "context": None,
        "expected_output": f"Answer {index}.",
        "reasoning_evidence": f"Independent calculation for {index}.",
        "outcome": f"Outcome {index}." if record_type == "experience" else None,
        "feedback": f"Correction feedback {index}." if record_type == "feedback" else None,
        "domain_tags": ["reasoning", "general"],
        "source": {
            "source_ref": f"source:{index}",
            "source_content_sha256": digest,
            "source_artifact_ref": f"artifact://sha256/{digest}",
            "source_origin": {
                "acquisition_method": "pinned_source",
                "origin_ref": f"https://example.org/source/{index}",
                "acquired_at": "2026-12-04T00:00:00Z",
            },
            "license_or_terms_ref": f"https://example.org/license/{index}",
            "license_or_terms_sha256": "b" * 64,
            "authorization_id": str(uuid.UUID(int=index + 1)),
            "authorization_record_digest": "c" * 64,
            "approval_decision_ref": f"decision:{index}",
            "transformation_refs": ["source-normalization-v1"],
        },
        "sensitivity": 0,
        "synthetic_status": "original_source",
        "quality": {
            "status": quality,
            "score": 0.95,
            "review_ref": f"quality-review:{index}" if quality == "approved" else None,
        },
        "split": split,
    }


def test_renders_three_deterministic_splits_without_governance_metadata():
    records = {
        "train": [_record(1, "train")],
        "validation": [_record(2, "validation")],
        "held_out": [_record(3, "held_out")],
    }
    first = render_training_splits(records)
    second = render_training_splits(records)

    assert set(first) == {"train", "validation", "held_out"}
    for split, result in first.items():
        assert result.content == second[split].content
        assert result.content_sha256 == hashlib.sha256(result.content).hexdigest()
        assert result.record_count == 1
        assert result.transformation_ref == TRANSFORMATION_REF
        decoded = result.content.decode("utf-8")
        assert "Source text:" in decoded
        assert "source_ref" not in decoded
        assert "authorization_id" not in decoded
        assert "license_or_terms" not in decoded


def test_blind_held_out_reasoning_can_omit_gold_answer_and_evidence():
    record = _record(4, "held_out")
    record["expected_output"] = None
    record["reasoning_evidence"] = None
    rendered = render_record(record, split="held_out")
    assert "Task:" in rendered
    assert "Expected output:" not in rendered
    assert "Reasoning evidence:" not in rendered


def test_train_reasoning_requires_evidence_and_expected_output():
    record = _record(5, "train")
    record["reasoning_evidence"] = None
    with pytest.raises(TrainingTextRenderError, match="reasoning_evidence is required"):
        render_record(record, split="train")


@pytest.mark.parametrize("quality", ["pending", "rejected"])
def test_unapproved_quality_is_not_renderable(quality):
    record = _record(6, "train", quality=quality)
    with pytest.raises(TrainingTextRenderError, match="quality must be approved"):
        render_record(record, split="train")


def test_non_original_source_is_not_renderable():
    record = _record(7, "train")
    record["synthetic_status"] = "synthetic_example"
    with pytest.raises(TrainingTextRenderError, match="original-source"):
        render_record(record, split="train")


def test_record_split_must_match_requested_output():
    record = _record(8, "train")
    with pytest.raises(TrainingTextRenderError, match="does not match"):
        render_record(record, split="validation")


def test_renderer_rejects_duplicate_ids_and_source_leakage_across_splits():
    duplicate = _record(9, "validation")
    with pytest.raises(TrainingTextRenderError, match="duplicate record_id"):
        render_training_splits({
            "train": [_record(9, "train")],
            "validation": [duplicate],
            "held_out": [_record(10, "held_out")],
        })

    shared_source_train = _record(11, "train")
    shared_source_validation = _record(12, "validation")
    shared_source_validation["source"]["source_ref"] = shared_source_train["source"]["source_ref"]
    with pytest.raises(TrainingTextRenderError, match="source_ref appears"):
        render_training_splits({
            "train": [shared_source_train],
            "validation": [shared_source_validation],
            "held_out": [_record(13, "held_out")],
        })

    shared_digest_train = _record(14, "train")
    shared_digest_validation = _record(15, "validation")
    shared_digest_validation["source"]["source_content_sha256"] = shared_digest_train["source"]["source_content_sha256"]
    shared_digest_validation["source"]["source_artifact_ref"] = shared_digest_train["source"]["source_artifact_ref"]
    with pytest.raises(TrainingTextRenderError, match="source content digest"):
        render_training_splits({
            "train": [shared_digest_train],
            "validation": [shared_digest_validation],
            "held_out": [_record(16, "held_out")],
        })


def test_experience_and_feedback_records_require_outcome_and_feedback():
    experience = _record(17, "train", record_type="experience")
    experience["outcome"] = None
    with pytest.raises(TrainingTextRenderError, match="outcome is required"):
        render_record(experience, split="train")

    feedback = _record(18, "train", record_type="feedback")
    feedback["feedback"] = None
    with pytest.raises(TrainingTextRenderError, match="feedback is required"):
        render_record(feedback, split="train")


def test_all_three_splits_must_be_present_and_non_empty():
    with pytest.raises(TrainingTextRenderError, match="exactly train"):
        render_training_splits({"train": [], "validation": []})
    with pytest.raises(TrainingTextRenderError, match="train split is empty"):
        render_training_splits({"train": [], "validation": [_record(19, "validation")], "held_out": [_record(20, "held_out")]})


def test_persists_rendered_splits_with_exact_content_addressed_receipts(tmp_path):
    rendered = render_training_splits({
        "train": [_record(21, "train")],
        "validation": [_record(22, "validation")],
        "held_out": [_record(23, "held_out")],
    })
    store = ArtifactStore(tmp_path / "artifacts")
    refs = store_rendered_training_splits(rendered, store)

    assert set(refs) == {"train", "validation", "held_out"}
    for split, ref in refs.items():
        assert ref.sha256 == rendered[split].content_sha256
        assert store.get_bytes(ref.uri, expected_sha256=ref.sha256) == rendered[split].content
