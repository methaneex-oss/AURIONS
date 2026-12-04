import hashlib
import importlib.util
import json
import uuid
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker, ValidationError

from aurions_ml.admission import AdmittedSource, AdmissionResult
from aurions_ml.dataset_records import (
    SCHEMA_VERSION,
    DatasetRecordError,
    iter_jsonl,
    iter_parquet,
    validate_record,
    write_admitted_jsonl,
    write_admitted_parquet,
    write_jsonl,
    write_parquet,
)


def _record(index: int, split: str, *, quality="approved", source_ref=None):
    digest = f"{index:064x}"
    return {
        "schema_version": SCHEMA_VERSION,
        "record_id": f"record-{index:04d}",
        "record_type": "reasoning",
        "language": "en",
        "text": f"An independently checkable example number {index}.",
        "task": "Solve and verify the example.",
        "context": None,
        "expected_output": f"result-{index}",
        "reasoning_evidence": "The result is checked against an independent calculation.",
        "outcome": None,
        "feedback": None,
        "domain_tags": ["reasoning", "general"],
        "source": {
            "source_ref": source_ref or f"source:{index}",
            "source_content_sha256": digest,
            "source_artifact_ref": f"artifact://sha256/{digest}",
            "source_origin": {
                "acquisition_method": "https_fetch",
                "origin_ref": f"https://example.org/dataset/{index}",
                "acquired_at": "2026-12-04T00:00:00Z",
            },
            "license_or_terms_ref": f"license:verified-{index}",
            "license_or_terms_sha256": "b" * 64,
            "authorization_id": str(uuid.UUID(int=index + 1)),
            "authorization_record_digest": "c" * 64,
            "approval_decision_ref": f"decision:{index}",
            "transformation_refs": ["transform:normalize-v1"],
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


def _admission(records):
    sources = tuple(
        AdmittedSource(
            source_ref=record["source"]["source_ref"],
            source_content_sha256=record["source"]["source_content_sha256"],
            source_origin_json=json.dumps(
                record["source"]["source_origin"], sort_keys=True, separators=(",", ":")
            ),
            license_or_terms_ref=record["source"]["license_or_terms_ref"],
            license_or_terms_digest=record["source"]["license_or_terms_sha256"],
            authorization_id=record["source"]["authorization_id"],
            authorization_record_digest=record["source"]["authorization_record_digest"],
            approval_decision_ref=record["source"]["approval_decision_ref"],
            source_artifact_ref=record["source"]["source_artifact_ref"],
            transformation_lineage_refs=tuple(record["source"]["transformation_refs"]),
        )
        for record in records
    )
    return AdmissionResult(
        manifest_id=str(uuid.uuid4()),
        manifest_digest="d" * 64,
        owner_ref="owner:aurions-test",
        model_family_ref="model:aurions",
        training_purpose="foundation_pretraining",
        policy_version_ref="policy:dataset-v1",
        sources=sources,
        splits=(),
        derived_artifact_refs=(),
    )


def test_jsonl_round_trip_is_canonical_and_digest_bound(tmp_path: Path):
    records = [_record(1, "train"), _record(2, "validation"), _record(3, "held_out")]
    path = tmp_path / "corpus.jsonl"
    result = write_jsonl(records, path)

    loaded = list(iter_jsonl(path))
    assert loaded == [validate_record(record) for record in records]
    assert result.record_count == 3
    assert result.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert result.split_counts == {"held_out": 1, "train": 1, "validation": 1}


def test_jsonl_rejects_duplicate_ids_and_duplicate_object_keys(tmp_path: Path):
    record = _record(1, "train")
    with pytest.raises(DatasetRecordError, match="duplicate record_id"):
        write_jsonl([record, record], tmp_path / "duplicates.jsonl")

    path = tmp_path / "duplicate-keys.jsonl"
    path.write_text('{"record_id":"x","record_id":"y"}\n', encoding="utf-8")
    with pytest.raises(DatasetRecordError, match="duplicate JSON object key"):
        list(iter_jsonl(path))


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda item: item.update(language="fr"), "English records only"),
        (lambda item: item.update(sensitivity=1), "public sensitivity level 0"),
        (lambda item: item["source"].update(license_or_terms_sha256="not-a-digest"), "SHA-256"),
        (lambda item: item["source"].update(source_artifact_ref="artifact://sha256/" + "f" * 64), "must bind"),
    ],
)
def test_record_validation_fails_closed(mutation, message):
    record = _record(1, "train")
    mutation(record)
    with pytest.raises(DatasetRecordError, match=message):
        validate_record(record)


def test_admitted_export_requires_quality_review_and_manifest_match(tmp_path: Path):
    records = [_record(1, "train"), _record(2, "validation"), _record(3, "held_out")]
    admission = _admission(records)
    result = write_admitted_jsonl(records, tmp_path / "admitted.jsonl", admission)
    assert result.record_count == 3
    assert len(list(iter_jsonl(tmp_path / "admitted.jsonl"))) == 3

    pending = [_record(4, "train", quality="pending"),
               _record(5, "validation"), _record(6, "held_out")]
    with pytest.raises(DatasetRecordError, match="approved quality review"):
        write_admitted_jsonl(pending, tmp_path / "must-not-exist.jsonl", _admission(pending))
    assert not (tmp_path / "must-not-exist.jsonl").exists()

    changed = [_record(7, "train"), _record(8, "validation"), _record(9, "held_out")]
    admission_before_mutation = _admission(changed)
    changed[0]["source"]["authorization_record_digest"] = "e" * 64
    with pytest.raises(DatasetRecordError, match="does not match"):
        write_admitted_jsonl(changed, tmp_path / "mismatch.jsonl", admission_before_mutation)


def test_admitted_export_rejects_source_level_split_leakage(tmp_path: Path):
    first = _record(10, "train", source_ref="source:shared")
    second = _record(10, "validation", source_ref="source:shared")
    second["record_id"] = "record-0011"
    third = _record(12, "held_out", source_ref="source:third")
    admission = _admission([first, third])
    with pytest.raises(DatasetRecordError, match="more than one split"):
        write_admitted_jsonl([first, second, third], tmp_path / "leak.jsonl", admission)
    assert not (tmp_path / "leak.jsonl").exists()


def test_parquet_round_trip_or_clear_optional_dependency_error(tmp_path: Path):
    records = [_record(20, "train"), _record(21, "validation"), _record(22, "held_out")]
    records[2]["context"] = "A later batch supplies a previously null optional field."
    records[2]["outcome"] = "Verified by an independent calculation."
    records[2]["feedback"] = "Correction accepted after verification."
    path = tmp_path / "corpus.parquet"
    if importlib.util.find_spec("pyarrow") is None:
        with pytest.raises(DatasetRecordError, match="optional pyarrow"):
            write_parquet(records, path)
        assert not path.exists()
        return

    result = write_parquet(records, path, batch_size=2)
    assert result.record_count == 3
    assert list(iter_parquet(path, batch_size=2)) == [validate_record(item) for item in records]


def test_admitted_parquet_export_requires_admission(tmp_path: Path):
    records = [_record(30, "train"), _record(31, "validation"), _record(32, "held_out")]
    if importlib.util.find_spec("pyarrow") is None:
        with pytest.raises(DatasetRecordError, match="optional pyarrow"):
            write_admitted_parquet(records, tmp_path / "corpus.parquet", _admission(records))
    else:
        result = write_admitted_parquet(records, tmp_path / "corpus.parquet", _admission(records))
        assert result.record_count == 3



def test_admitted_export_binds_exact_origin_and_license_digest(tmp_path: Path):
    records = [_record(40, "train"), _record(41, "validation"), _record(42, "held_out")]
    admission = _admission(records)
    records[0]["source"]["source_origin"]["origin_ref"] = "https://different.example/source"
    with pytest.raises(DatasetRecordError, match="does not match"):
        write_admitted_jsonl(records, tmp_path / "origin-mismatch.jsonl", admission)

    records = [_record(43, "train"), _record(44, "validation"), _record(45, "held_out")]
    admission = _admission(records)
    records[0]["source"]["license_or_terms_sha256"] = "f" * 64
    with pytest.raises(DatasetRecordError, match="does not match"):
        write_admitted_jsonl(records, tmp_path / "licence-mismatch.jsonl", admission)



def test_published_json_schema_matches_runtime_record_contract():
    schema_path = Path(__file__).parents[1] / "aurions_ml" / "schemas" / "dataset-record-v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    example = _record(99, "train")
    assert set(schema["properties"]) == set(example)
    assert set(schema["properties"]["source"]["properties"]) == set(example["source"])
    assert set(schema["properties"]["quality"]["properties"]) == set(example["quality"])
    assert set(schema["required"]) == {
        "schema_version", "record_id", "record_type", "language", "text",
        "source", "sensitivity", "synthetic_status", "quality",
    }
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.validate(example)
    invalid = _record(100, "train")
    invalid["sensitivity"] = 2
    with pytest.raises(ValidationError):
        validator.validate(invalid)



def test_identical_source_content_cannot_cross_splits_under_alias_ids(tmp_path: Path):
    first = _record(50, "train", source_ref="source:canonical")
    second = _record(50, "validation", source_ref="source:alias")
    second["record_id"] = "record-0051"
    third = _record(52, "held_out")
    admission = _admission([first, second, third])
    with pytest.raises(DatasetRecordError, match="more than one split"):
        write_admitted_jsonl([first, second, third], tmp_path / "alias-leak.jsonl", admission)
    assert not (tmp_path / "alias-leak.jsonl").exists()



def test_foundation_export_rejects_other_training_purposes(tmp_path: Path):
    from dataclasses import replace

    records = [_record(60, "train"), _record(61, "validation"), _record(62, "held_out")]
    admission = replace(_admission(records), training_purpose="evaluation")
    with pytest.raises(DatasetRecordError, match="requires foundation_pretraining"):
        write_admitted_jsonl(records, tmp_path / "wrong-purpose.jsonl", admission)
    assert not (tmp_path / "wrong-purpose.jsonl").exists()



def test_source_origin_accepts_timezone_qualified_non_utc_timestamp():
    record = _record(101, "train")
    record["source"]["source_origin"]["acquired_at"] = "2026-12-04T01:00:00+01:00"
    assert validate_record(record)["source"]["source_origin"]["acquired_at"].endswith("+01:00")
