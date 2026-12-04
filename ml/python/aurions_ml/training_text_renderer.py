"""Deterministically render approved canonical records into model text splits.

This is a preprocessing transform, not an admission or authorization gate.
The caller must obtain records from the existing admitted JSONL/Parquet export,
then include the rendered artifacts and this transformation reference in the
sealed manifest's derived-artifact and source-lineage fields.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .artifact_store import ArtifactRef, ArtifactStore
from .dataset_records import DatasetRecordError, validate_record

SPLITS = ("train", "validation", "held_out")
TRANSFORMATION_REF = "aurions-record-to-training-text-v1"


class TrainingTextRenderError(ValueError):
    """Canonical record set cannot be rendered safely for training."""


@dataclass(frozen=True)
class RenderedTrainingSplit:
    split_type: str
    content: bytes
    content_sha256: str
    record_count: int
    source_refs: tuple[str, ...]
    source_content_digests: tuple[str, ...]
    transformation_ref: str = TRANSFORMATION_REF


def _required_text(record: Mapping[str, object], field: str, *, split: str) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise TrainingTextRenderError(
            f"{record.get('record_id')}: {field} is required for {record['record_type']} in {split}"
        )
    return value.strip()


def _validate_semantics(record: Mapping[str, object], split: str) -> None:
    record_type = record["record_type"]
    if record["quality"]["status"] != "approved":
        raise TrainingTextRenderError(f"{record['record_id']}: quality must be approved before rendering")
    if record["sensitivity"] != 0:
        raise TrainingTextRenderError(f"{record['record_id']}: only public sensitivity level 0 is renderable")
    if record["synthetic_status"] != "original_source":
        raise TrainingTextRenderError(f"{record['record_id']}: v1 renderer accepts original-source records only")

    if record_type == "instruction":
        _required_text(record, "task", split=split)
        _required_text(record, "expected_output", split=split)
    elif record_type == "reasoning":
        _required_text(record, "task", split=split)
        # The official StrategyQA test partition is blind/unlabelled. Do not
        # invent a gold answer or decomposition for held-out examples.
        if split != "held_out":
            _required_text(record, "reasoning_evidence", split=split)
            _required_text(record, "expected_output", split=split)
    elif record_type == "experience":
        _required_text(record, "task", split=split)
        _required_text(record, "outcome", split=split)
    elif record_type == "feedback":
        _required_text(record, "task", split=split)
        _required_text(record, "feedback", split=split)
    elif record_type != "knowledge":
        raise TrainingTextRenderError(f"{record['record_id']}: unsupported record_type")


def _field(label: str, value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        value = ", ".join(value)
    if not isinstance(value, str):
        raise TrainingTextRenderError(f"render field {label} is not text")
    if not value.strip():
        return ""
    return f"{label}:\n{value.strip()}"


def render_record(record: Mapping[str, object], *, split: str) -> str:
    """Render one validated, approved record without source/authorization metadata."""
    if split not in SPLITS:
        raise TrainingTextRenderError("split must be train, validation or held_out")
    try:
        validated = validate_record(record)
    except DatasetRecordError as error:
        raise TrainingTextRenderError(str(error)) from error
    if validated["split"] != split:
        raise TrainingTextRenderError(
            f"{validated['record_id']}: record split does not match requested {split} output"
        )
    _validate_semantics(validated, split)

    sections = [
        "AURIONS corpus record",
        f"Record type: {validated['record_type']}",
        _field("Domains", validated.get("domain_tags", [])),
        _field("Task", validated.get("task")),
        _field("Context", validated.get("context")),
        _field("Reasoning evidence", validated.get("reasoning_evidence")),
        _field("Expected output", validated.get("expected_output")),
        _field("Outcome", validated.get("outcome")),
        _field("Feedback", validated.get("feedback")),
        _field("Source text", validated["text"]),
    ]
    return "\n\n".join(section for section in sections if section) + "\n\n"


def render_training_splits(
    records_by_split: Mapping[str, Iterable[Mapping[str, object]]],
) -> dict[str, RenderedTrainingSplit]:
    """Render all three non-empty splits with global ID and source isolation."""
    if set(records_by_split) != set(SPLITS):
        raise TrainingTextRenderError("exactly train, validation and held_out inputs are required")

    seen_ids: set[str] = set()
    source_splits: dict[str, str] = {}
    digest_splits: dict[str, str] = {}
    rendered: dict[str, RenderedTrainingSplit] = {}

    for split in SPLITS:
        chunks: list[bytes] = []
        source_refs: set[str] = set()
        source_digests: set[str] = set()
        count = 0
        for candidate in records_by_split[split]:
            try:
                record = validate_record(candidate)
            except DatasetRecordError as error:
                raise TrainingTextRenderError(str(error)) from error
            record_id = record["record_id"]
            if record_id in seen_ids:
                raise TrainingTextRenderError(f"duplicate record_id across rendered splits: {record_id}")
            seen_ids.add(record_id)

            source_ref = record["source"]["source_ref"]
            source_digest = record["source"]["source_content_sha256"]
            previous_split = source_splits.setdefault(source_ref, split)
            if previous_split != split:
                raise TrainingTextRenderError(f"source_ref appears in more than one split: {source_ref}")
            previous_digest_split = digest_splits.setdefault(source_digest, split)
            if previous_digest_split != split:
                raise TrainingTextRenderError("source content digest appears in more than one split")

            chunks.append(render_record(record, split=split).encode("utf-8"))
            source_refs.add(source_ref)
            source_digests.add(source_digest)
            count += 1

        if count == 0:
            raise TrainingTextRenderError(f"{split} split is empty")
        content = b"".join(chunks)
        rendered[split] = RenderedTrainingSplit(
            split_type=split,
            content=content,
            content_sha256=hashlib.sha256(content).hexdigest(),
            record_count=count,
            source_refs=tuple(sorted(source_refs)),
            source_content_digests=tuple(sorted(source_digests)),
        )

    return rendered


def store_rendered_training_splits(
    rendered_splits: Mapping[str, RenderedTrainingSplit],
    artifact_store: ArtifactStore,
) -> dict[str, ArtifactRef]:
    """Persist exact rendered bytes in the content-addressed artifact store.

    The caller must register each returned artifact reference in the sealed
    manifest's derived_artifact_refs and the relevant source transformation
    lineage before admission. This function does not create or seal a manifest.
    """
    if set(rendered_splits) != set(SPLITS):
        raise TrainingTextRenderError("exactly train, validation and held_out renders are required")
    stored: dict[str, ArtifactRef] = {}
    for split in SPLITS:
        rendered = rendered_splits[split]
        if rendered.split_type != split or rendered.transformation_ref != TRANSFORMATION_REF:
            raise TrainingTextRenderError(f"{split}: rendered split identity/transform mismatch")
        digest = hashlib.sha256(rendered.content).hexdigest()
        if digest != rendered.content_sha256 or rendered.record_count < 1:
            raise TrainingTextRenderError(f"{split}: rendered bytes failed digest/count verification")
        artifact = artifact_store.put_bytes(rendered.content)
        if artifact.sha256 != digest or artifact.size_bytes != len(rendered.content):
            raise TrainingTextRenderError(f"{split}: content-addressed artifact receipt mismatch")
        stored[split] = artifact
    return stored
