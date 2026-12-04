"""Bind staged content candidates to a verified AURIONS admission result.

This is a provenance adapter, not an authorization or admission function.
It cannot create an AdmissionResult, source approval, manifest, seal or
quality approval. Real callers must pass the result returned by admit_dataset.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from aurions_ml.admission import AdmissionResult, AdmittedSource
from aurions_ml.dataset_records import DatasetRecordError, validate_record

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REQUIRED = {
    "record_id",
    "record_type",
    "language",
    "text",
    "source_ref",
    "source_content_sha256",
    "split",
}
_OPTIONAL = {
    "task",
    "context",
    "expected_output",
    "reasoning_evidence",
    "outcome",
    "feedback",
    "domain_tags",
    "synthetic_status",
    "quality",
}


class CandidateBindingError(ValueError):
    """A candidate cannot be safely bound to the supplied admission result."""


def _source_for_candidate(candidate: Mapping[str, Any], admission: AdmissionResult) -> AdmittedSource:
    source_ref = candidate.get("source_ref")
    digest = candidate.get("source_content_sha256")
    if not isinstance(source_ref, str) or not source_ref.strip():
        raise CandidateBindingError("candidate source_ref must be a non-empty string")
    if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
        raise CandidateBindingError("candidate source_content_sha256 must be a SHA-256 digest")
    matches = [
        source for source in admission.sources
        if source.source_ref == source_ref and source.source_content_sha256 == digest
    ]
    if len(matches) != 1:
        raise CandidateBindingError("candidate must match exactly one admitted source identity and digest")
    return matches[0]


def bind_candidate_record(
    candidate: Mapping[str, Any],
    admission: AdmissionResult,
) -> dict[str, Any]:
    """Bind one staged candidate to an existing AdmissionResult.

    Candidate quality defaults to pending. The returned canonical record is
    structurally valid but is not necessarily quality-approved or exportable.
    """
    if not isinstance(candidate, Mapping):
        raise CandidateBindingError("candidate must be an object")
    keys = set(candidate)
    missing = _REQUIRED - keys
    unknown = keys - _REQUIRED - _OPTIONAL
    if missing:
        raise CandidateBindingError(f"candidate is missing fields: {', '.join(sorted(missing))}")
    if unknown:
        raise CandidateBindingError(f"candidate has unknown fields: {', '.join(sorted(unknown))}")
    if admission.training_purpose != "foundation_pretraining":
        raise CandidateBindingError("candidate binding currently supports foundation_pretraining only")

    split = candidate["split"]
    admitted_splits = {item.split_type for item in admission.splits}
    if split not in {"train", "validation", "held_out"} or split not in admitted_splits:
        raise CandidateBindingError("candidate split is not present in the admitted manifest")

    source = _source_for_candidate(candidate, admission)
    try:
        source_origin = json.loads(source.source_origin_json)
    except (TypeError, json.JSONDecodeError) as error:
        raise CandidateBindingError("admitted source origin is not valid JSON") from error
    if not isinstance(source_origin, dict):
        raise CandidateBindingError("admitted source origin must be a JSON object")

    quality = candidate.get("quality", {
        "status": "pending",
        "score": 0.0,
        "review_ref": None,
    })
    if not isinstance(quality, Mapping):
        raise CandidateBindingError("candidate quality must be an object")
    if quality.get("status") == "approved" and not quality.get("review_ref"):
        raise CandidateBindingError("approved candidate quality requires a review_ref")

    record = {
        "schema_version": "aurions.dataset-record.v1",
        "record_id": candidate["record_id"],
        "record_type": candidate["record_type"],
        "language": candidate["language"],
        "text": candidate["text"],
        "source": {
            "source_ref": source.source_ref,
            "source_content_sha256": source.source_content_sha256,
            "source_artifact_ref": source.source_artifact_ref,
            "source_origin": source_origin,
            "license_or_terms_ref": source.license_or_terms_ref,
            "license_or_terms_sha256": source.license_or_terms_digest,
            "authorization_id": source.authorization_id,
            "authorization_record_digest": source.authorization_record_digest,
            "approval_decision_ref": source.approval_decision_ref,
            "transformation_refs": list(source.transformation_lineage_refs),
        },
        "sensitivity": 0,
        "synthetic_status": candidate.get("synthetic_status", "original_source"),
        "quality": dict(quality),
        "split": split,
    }
    for field in (
        "task",
        "context",
        "expected_output",
        "reasoning_evidence",
        "outcome",
        "feedback",
        "domain_tags",
    ):
        if field in candidate:
            record[field] = candidate[field]
    try:
        return validate_record(record)
    except DatasetRecordError as error:
        raise CandidateBindingError(f"candidate failed canonical record validation: {error}") from error


def bind_candidate_records(
    candidates: Iterable[Mapping[str, Any]],
    admission: AdmissionResult,
) -> Iterator[dict[str, Any]]:
    """Stream canonical records while rejecting duplicate record IDs."""
    seen: set[str] = set()
    for index, candidate in enumerate(candidates, start=1):
        record = bind_candidate_record(candidate, admission)
        record_id = record["record_id"]
        if record_id in seen:
            raise CandidateBindingError(f"duplicate candidate record_id: {record_id}")
        seen.add(record_id)
        yield record
