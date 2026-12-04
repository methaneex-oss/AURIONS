"""Canonical AURIONS Foundation Corpus v1 record and export boundary.

This module validates structured corpus records and supports JSONL plus optional
Parquet serialization. Serialization is not source authorization: training exports
must be checked against the existing sealed-manifest admission result.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import uuid
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "aurions.dataset-record.v1"
MAX_RECORD_BYTES = 1_048_576
MAX_TEXT_BYTES = 1_000_000
MAX_TAGS = 64
_RECORD_TYPES = {"knowledge", "instruction", "reasoning", "experience", "feedback"}
_SPLITS = {"train", "validation", "held_out"}
_SYNTHETIC = {"original_source", "simulation", "synthetic_example"}
_QUALITY_STATES = {"pending", "approved", "rejected"}
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ARTIFACT = re.compile(r"^artifact://sha256/([0-9a-f]{64})$")

_REQUIRED = {
    "schema_version", "record_id", "record_type", "language", "text",
    "source", "sensitivity", "synthetic_status", "quality",
}
_OPTIONAL = {
    "task", "context", "expected_output", "reasoning_evidence", "outcome",
    "feedback", "domain_tags", "split",
}
_SOURCE_FIELDS = {
    "source_ref", "source_content_sha256", "source_artifact_ref", "source_origin",
    "license_or_terms_ref", "license_or_terms_sha256",
    "authorization_id", "authorization_record_digest", "approval_decision_ref",
    "transformation_refs",
}
_QUALITY_FIELDS = {"status", "score", "review_ref"}


class DatasetRecordError(ValueError):
    """A corpus record violates the canonical schema or admission boundary."""


@dataclass(frozen=True)
class DatasetWriteResult:
    path: str
    record_count: int
    size_bytes: int
    sha256: str
    split_counts: dict[str, int]


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DatasetRecordError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _string(value: Any, field: str, *, maximum: int = 4096) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DatasetRecordError(f"{field} must be a non-empty string")
    if len(value.encode("utf-8")) > maximum:
        raise DatasetRecordError(f"{field} exceeds its byte limit")
    return value


def _digest(value: Any, field: str) -> str:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise DatasetRecordError(f"{field} must be a lowercase SHA-256 digest")
    return value


def _utc_timestamp(value: Any, field: str = "source.source_origin.acquired_at") -> str:
    raw = _string(value, field, maximum=64)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as error:
        raise DatasetRecordError("source.acquired_at_utc must be an ISO-8601 timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise DatasetRecordError("source.acquired_at_utc must explicitly use UTC")
    return raw


def validate_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and return a detached JSON-compatible record.

    This validates structure and metadata only. It does not grant training rights,
    verify a URL, establish factual accuracy, or replace dataset admission.
    """
    if not isinstance(record, Mapping):
        raise DatasetRecordError("record must be a JSON object")
    keys = set(record)
    missing = _REQUIRED - keys
    unknown = keys - _REQUIRED - _OPTIONAL
    if missing:
        raise DatasetRecordError(f"missing required fields: {', '.join(sorted(missing))}")
    if unknown:
        raise DatasetRecordError(f"unknown fields: {', '.join(sorted(unknown))}")

    result = dict(record)
    if result["schema_version"] != SCHEMA_VERSION:
        raise DatasetRecordError("unsupported dataset record schema_version")
    record_id = _string(result["record_id"], "record_id", maximum=128)
    if _ID.fullmatch(record_id) is None:
        raise DatasetRecordError("record_id contains unsupported characters")
    if not isinstance(result["record_type"], str) or result["record_type"] not in _RECORD_TYPES:
        raise DatasetRecordError("unsupported record_type")
    if result["language"] != "en":
        raise DatasetRecordError("Foundation Corpus v1 admits English records only")
    text = _string(result["text"], "text", maximum=MAX_TEXT_BYTES)
    if len(text.encode("utf-8")) > MAX_TEXT_BYTES:
        raise DatasetRecordError("text exceeds the one-megabyte limit")

    source = result["source"]
    if not isinstance(source, Mapping) or set(source) != _SOURCE_FIELDS:
        raise DatasetRecordError("source must contain exactly the canonical provenance and rights-reference fields")
    source = dict(source)
    _string(source["source_ref"], "source.source_ref", maximum=512)
    source_digest = _digest(source["source_content_sha256"], "source.source_content_sha256")
    artifact_ref = _string(source["source_artifact_ref"], "source.source_artifact_ref", maximum=256)
    artifact_match = _ARTIFACT.fullmatch(artifact_ref)
    if artifact_match is None or artifact_match.group(1) != source_digest:
        raise DatasetRecordError("source artifact URI must bind to source_content_sha256")
    source_origin = source["source_origin"]
    if not isinstance(source_origin, Mapping) or set(source_origin) != {
        "acquisition_method", "origin_ref", "acquired_at"
    }:
        raise DatasetRecordError("source.source_origin must match the MD-16 acquisition provenance contract")
    source_origin = dict(source_origin)
    _string(source_origin["acquisition_method"], "source.source_origin.acquisition_method", maximum=128)
    _string(source_origin["origin_ref"], "source.source_origin.origin_ref", maximum=2048)
    source_origin["acquired_at"] = _utc_timestamp(source_origin["acquired_at"])
    source["source_origin"] = source_origin
    _string(source["license_or_terms_ref"], "source.license_or_terms_ref", maximum=1024)
    _digest(source["license_or_terms_sha256"], "source.license_or_terms_sha256")
    auth_id = _string(source["authorization_id"], "source.authorization_id", maximum=36)
    try:
        if str(uuid.UUID(auth_id)) != auth_id:
            raise ValueError("non-canonical UUID")
    except ValueError as error:
        raise DatasetRecordError("source.authorization_id must be a canonical UUID") from error
    _digest(source["authorization_record_digest"], "source.authorization_record_digest")
    _string(source["approval_decision_ref"], "source.approval_decision_ref", maximum=512)
    lineage = source["transformation_refs"]
    if not isinstance(lineage, list) or any(
        not isinstance(item, str) or not item.strip() or len(item) > 512 for item in lineage
    ):
        raise DatasetRecordError("source.transformation_refs must be an array of non-empty references")
    result["source"] = source

    sensitivity = result["sensitivity"]
    if type(sensitivity) is not int or sensitivity != 0:
        raise DatasetRecordError("Foundation Corpus v1 only admits public sensitivity level 0")
    if not isinstance(result["synthetic_status"], str) or result["synthetic_status"] not in _SYNTHETIC:
        raise DatasetRecordError("synthetic_status must distinguish original, simulated and synthetic material")

    quality = result["quality"]
    if not isinstance(quality, Mapping) or set(quality) != _QUALITY_FIELDS:
        raise DatasetRecordError("quality must contain exactly status, score and review_ref")
    quality = dict(quality)
    if not isinstance(quality["status"], str) or quality["status"] not in _QUALITY_STATES:
        raise DatasetRecordError("unsupported quality.status")
    score = quality["score"]
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(float(score)) or not 0 <= score <= 1:
        raise DatasetRecordError("quality.score must be a finite number from 0 to 1")
    if quality["status"] == "approved":
        _string(quality["review_ref"], "quality.review_ref", maximum=512)
    elif quality["review_ref"] is not None:
        _string(quality["review_ref"], "quality.review_ref", maximum=512)
    result["quality"] = quality

    for field in ("task", "context", "expected_output", "reasoning_evidence", "outcome", "feedback"):
        if field in result and result[field] is not None:
            _string(result[field], field, maximum=MAX_TEXT_BYTES)
    tags = result.get("domain_tags", [])
    if not isinstance(tags, list) or len(tags) > MAX_TAGS:
        raise DatasetRecordError("domain_tags must be an array of at most 64 labels")
    if any(not isinstance(tag, str) or not tag.strip() or len(tag) > 128 for tag in tags):
        raise DatasetRecordError("domain_tags entries must be non-empty strings of at most 128 characters")
    if len(set(tags)) != len(tags):
        raise DatasetRecordError("domain_tags must not contain duplicates")
    result["domain_tags"] = tags

    for field in ("task", "context", "expected_output", "reasoning_evidence", "outcome", "feedback"):
        result.setdefault(field, None)
    split = result.get("split")
    if split is not None and (not isinstance(split, str) or split not in _SPLITS):
        raise DatasetRecordError("split must be train, validation, held_out or null")
    result["split"] = split
    return result


def _record_bytes(record: Mapping[str, Any]) -> bytes:
    validated = validate_record(record)
    encoded = json.dumps(
        validated, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    if len(encoded) > MAX_RECORD_BYTES:
        raise DatasetRecordError("serialized record exceeds the one-megabyte limit")
    return encoded


def iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """Read strict UTF-8 JSONL; blank lines, duplicate keys and duplicate IDs fail."""
    seen: set[str] = set()
    with Path(path).open("rb") as stream:
        line_number = 0
        while raw := stream.readline(MAX_RECORD_BYTES + 2):
            line_number += 1
            if len(raw) > MAX_RECORD_BYTES + 1 or (len(raw) == MAX_RECORD_BYTES + 1 and not raw.endswith(b"\n")):
                raise DatasetRecordError(f"line {line_number} exceeds the record byte limit")
            raw = raw.rstrip(b"\r\n")
            if not raw:
                raise DatasetRecordError(f"line {line_number} is blank")
            try:
                parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise DatasetRecordError(f"line {line_number} is not valid UTF-8 JSON") from error
            record = validate_record(parsed)
            if record["record_id"] in seen:
                raise DatasetRecordError(f"duplicate record_id: {record['record_id']}")
            seen.add(record["record_id"])
            yield record


def _atomic_path(path: Path) -> tuple[Path, Path]:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        dir=destination.parent, prefix=f".{destination.name}.", suffix=".tmp", delete=False
    )
    temporary = Path(handle.name)
    handle.close()
    return destination, temporary


def _write_result(destination: Path, temporary: Path, count: int, split_counts: dict[str, int]) -> DatasetWriteResult:
    os.replace(temporary, destination)
    data_digest = hashlib.sha256()
    size = 0
    with destination.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            data_digest.update(chunk)
            size += len(chunk)
    return DatasetWriteResult(str(destination), count, size, data_digest.hexdigest(), split_counts)


def _validated_records(records: Iterable[Mapping[str, Any]]) -> Iterator[dict[str, Any]]:
    seen: set[str] = set()
    for item in records:
        record = validate_record(item)
        if record["record_id"] in seen:
            raise DatasetRecordError(f"duplicate record_id: {record['record_id']}")
        seen.add(record["record_id"])
        yield record


def write_jsonl(records: Iterable[Mapping[str, Any]], path: Path) -> DatasetWriteResult:
    """Atomically write validated canonical JSONL. Does not authorize training."""
    destination, temporary = _atomic_path(Path(path))
    count = 0
    split_counts = {split: 0 for split in sorted(_SPLITS)}
    try:
        with temporary.open("wb") as stream:
            for record in _validated_records(records):
                encoded = _record_bytes(record)
                stream.write(encoded + b"\n")
                count += 1
                if record["split"] is not None:
                    split_counts[record["split"]] += 1
            if count == 0:
                raise DatasetRecordError("cannot write an empty dataset")
            stream.flush()
            os.fsync(stream.fileno())
        return _write_result(destination, temporary, count, split_counts)
    finally:
        temporary.unlink(missing_ok=True)


def _pyarrow():
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as error:
        raise DatasetRecordError(
            "Parquet support requires the optional pyarrow package; install it in the free local/cloud environment"
        ) from error
    return pa, pq


def _parquet_schema(pa):
    """Return a stable Arrow schema so all-null early batches do not freeze null types."""
    source_origin = pa.struct([
        pa.field("acquisition_method", pa.string(), nullable=False),
        pa.field("origin_ref", pa.string(), nullable=False),
        pa.field("acquired_at", pa.string(), nullable=False),
    ])
    source = pa.struct([
        pa.field("source_ref", pa.string(), nullable=False),
        pa.field("source_content_sha256", pa.string(), nullable=False),
        pa.field("source_artifact_ref", pa.string(), nullable=False),
        pa.field("source_origin", source_origin, nullable=False),
        pa.field("license_or_terms_ref", pa.string(), nullable=False),
        pa.field("license_or_terms_sha256", pa.string(), nullable=False),
        pa.field("authorization_id", pa.string(), nullable=False),
        pa.field("authorization_record_digest", pa.string(), nullable=False),
        pa.field("approval_decision_ref", pa.string(), nullable=False),
        pa.field("transformation_refs", pa.list_(pa.string()), nullable=False),
    ])
    quality = pa.struct([
        pa.field("status", pa.string(), nullable=False),
        pa.field("score", pa.float64(), nullable=False),
        pa.field("review_ref", pa.string()),
    ])
    fields = [
        pa.field("schema_version", pa.string(), nullable=False),
        pa.field("record_id", pa.string(), nullable=False),
        pa.field("record_type", pa.string(), nullable=False),
        pa.field("language", pa.string(), nullable=False),
        pa.field("text", pa.string(), nullable=False),
        pa.field("task", pa.string()),
        pa.field("context", pa.string()),
        pa.field("expected_output", pa.string()),
        pa.field("reasoning_evidence", pa.string()),
        pa.field("outcome", pa.string()),
        pa.field("feedback", pa.string()),
        pa.field("domain_tags", pa.list_(pa.string()), nullable=False),
        pa.field("source", source, nullable=False),
        pa.field("sensitivity", pa.int64(), nullable=False),
        pa.field("synthetic_status", pa.string(), nullable=False),
        pa.field("quality", quality, nullable=False),
        pa.field("split", pa.string()),
    ]
    return pa.schema(fields, metadata={b"aurions.schema_version": SCHEMA_VERSION.encode("ascii")})


def iter_parquet(path: Path, *, batch_size: int = 2048) -> Iterator[dict[str, Any]]:
    if type(batch_size) is not int or not 1 <= batch_size <= 65536:
        raise DatasetRecordError("batch_size must be between 1 and 65536")
    pa, pq = _pyarrow()
    parquet_file = pq.ParquetFile(Path(path))
    metadata = parquet_file.schema_arrow.metadata or {}
    if metadata.get(b"aurions.schema_version") != SCHEMA_VERSION.encode("ascii"):
        raise DatasetRecordError("Parquet file is missing the AURIONS schema-version metadata")
    seen: set[str] = set()
    for batch in parquet_file.iter_batches(batch_size=batch_size):
        for item in batch.to_pylist():
            record = validate_record(item)
            if record["record_id"] in seen:
                raise DatasetRecordError(f"duplicate record_id: {record['record_id']}")
            seen.add(record["record_id"])
            yield record


def write_parquet(
    records: Iterable[Mapping[str, Any]], path: Path, *, batch_size: int = 2048
) -> DatasetWriteResult:
    """Atomically write validated Parquet in bounded batches; pyarrow is optional."""
    if type(batch_size) is not int or not 1 <= batch_size <= 65536:
        raise DatasetRecordError("batch_size must be between 1 and 65536")
    pa, pq = _pyarrow()
    destination, temporary = _atomic_path(Path(path))
    writer = None
    count = 0
    split_counts = {split: 0 for split in sorted(_SPLITS)}
    batch: list[dict[str, Any]] = []
    schema = _parquet_schema(pa)
    try:
        for record in _validated_records(records):
            batch.append(record)
            if record["split"] is not None:
                split_counts[record["split"]] += 1
            if len(batch) >= batch_size:
                table = pa.Table.from_pylist(batch, schema=schema)
                if writer is None:
                    writer = pq.ParquetWriter(temporary, schema)
                writer.write_table(table)
                count += len(batch)
                batch.clear()
        if batch:
            table = pa.Table.from_pylist(batch, schema=schema)
            if writer is None:
                writer = pq.ParquetWriter(temporary, schema)
            writer.write_table(table)
            count += len(batch)
            batch.clear()
        if writer is None or count == 0:
            raise DatasetRecordError("cannot write an empty dataset")
        writer.close()
        writer = None
        return _write_result(destination, temporary, count, split_counts)
    finally:
        if writer is not None:
            writer.close()
        temporary.unlink(missing_ok=True)


def _iter_admitted_records(records: Iterable[Mapping[str, Any]], admission: Any) -> Iterator[dict[str, Any]]:
    """Stream records only when their source matches the sealed admission result."""
    if admission.training_purpose != "foundation_pretraining":
        raise DatasetRecordError("Foundation Corpus v1 export requires foundation_pretraining admission")
    admitted_sources = {}
    for source in admission.sources:
        if source.source_ref in admitted_sources:
            raise DatasetRecordError("admission result contains duplicate source references")
        admitted_sources[source.source_ref] = source
    if not admitted_sources:
        raise DatasetRecordError("admission result contains no authorized sources")

    seen_ids: set[str] = set()
    source_splits: dict[str, str] = {}
    content_splits: dict[str, str] = {}
    split_counts = {split: 0 for split in sorted(_SPLITS)}
    for item in records:
        record = validate_record(item)
        if record["record_id"] in seen_ids:
            raise DatasetRecordError(f"duplicate record_id: {record['record_id']}")
        seen_ids.add(record["record_id"])
        if record["quality"]["status"] != "approved":
            raise DatasetRecordError("training export requires an approved quality review for every record")
        split = record["split"]
        if split is None:
            raise DatasetRecordError("training export requires an explicit train/validation/held_out split")
        source = record["source"]
        admitted = admitted_sources.get(source["source_ref"])
        if admitted is None:
            raise DatasetRecordError("record source is absent from the sealed-manifest admission result")
        comparisons = (
            (source["source_content_sha256"], admitted.source_content_sha256),
            (json.dumps(source["source_origin"], sort_keys=True, separators=(",", ":")), admitted.source_origin_json),
            (source["license_or_terms_ref"], admitted.license_or_terms_ref),
            (source["license_or_terms_sha256"], admitted.license_or_terms_digest),
            (source["source_artifact_ref"], admitted.source_artifact_ref),
            (source["authorization_id"], admitted.authorization_id),
            (source["authorization_record_digest"], admitted.authorization_record_digest),
            (source["approval_decision_ref"], admitted.approval_decision_ref),
            (tuple(source["transformation_refs"]), tuple(admitted.transformation_lineage_refs)),
        )
        if any(actual != expected for actual, expected in comparisons):
            raise DatasetRecordError("record source provenance does not match the admitted manifest")
        previous_split = source_splits.setdefault(source["source_ref"], split)
        previous_content_split = content_splits.setdefault(source["source_content_sha256"], split)
        if previous_split != split or previous_content_split != split:
            raise DatasetRecordError("a source or identical source content appears in more than one split; source-level leakage detected")
        split_counts[split] += 1
        yield record

    if any(split_counts[split] == 0 for split in _SPLITS):
        raise DatasetRecordError("admitted dataset must contain train, validation and held_out records")


def validate_admitted_records(
    records: Iterable[Mapping[str, Any]], admission: Any
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Materializing convenience validator; streaming exports use the iterator above."""
    validated = list(_iter_admitted_records(records, admission))
    counts = {split: 0 for split in sorted(_SPLITS)}
    for record in validated:
        counts[record["split"]] += 1
    return validated, counts

def write_admitted_jsonl(
    records: Iterable[Mapping[str, Any]], path: Path, admission: Any
) -> DatasetWriteResult:
    return write_jsonl(_iter_admitted_records(records, admission), path)


def write_admitted_parquet(
    records: Iterable[Mapping[str, Any]], path: Path, admission: Any, *, batch_size: int = 2048
) -> DatasetWriteResult:
    return write_parquet(_iter_admitted_records(records, admission), path, batch_size=batch_size)
