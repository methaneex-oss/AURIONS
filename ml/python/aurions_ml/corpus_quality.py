"""Deterministic corpus privacy-signal and duplicate screening.

This module is a high-precision triage layer, not a comprehensive PII,
sensitive-content, factuality, or legal-rights classifier. It never emits
matched personal/secret values. Any signal or incomplete scan requires review.
"""
from __future__ import annotations

import hashlib
import heapq
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

SCHEMA_VERSION = "aurions.corpus-quality-screen.v1"
DEFAULT_SHINGLE_SIZE = 5
DEFAULT_SKETCH_SIZE = 128
DEFAULT_NEAR_DUPLICATE_THRESHOLD = 0.85
DEFAULT_MAX_RECORDS = 100_000
DEFAULT_MAX_CANDIDATE_PAIRS = 1_000_000

_EMAIL = re.compile(
    r"(?<![A-Z0-9._%+-])[A-Z0-9._%+-]{1,64}@"
    r"(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\\.)+[A-Z]{2,63}(?![A-Z0-9_-])",
    re.IGNORECASE,
)
_SSN = re.compile(r"(?<!\\d)(?!000|666|9\\d\\d)\\d{3}[- ](?!00)\\d{2}[- ](?!0000)\\d{4}(?!\\d)")
_PHONE = re.compile(r"(?<!\\w)(?:\\+\\d{1,3}[ .()-]?)?(?:\\(?\\d{2,4}\\)?[ .()-]?)\\d{3,4}[ .-]?\\d{3,4}(?!\\w)")
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\\b(?:api[_ -]?key|access[_ -]?token|secret|password|client[_ -]?secret)\\b"
    r"\\s*[:=]\\s*['\\"]?[A-Za-z0-9_./+\\-=]{12,}"
)
_SECRET_PREFIX = re.compile(r"(?i)\\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\\b")


class CorpusQualityError(ValueError):
    """Input or scan bounds are invalid."""


def normalize_text(text: str) -> str:
    if not isinstance(text, str):
        raise CorpusQualityError("record text must be a string")
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(normalized.split())


def _privacy_signals(text: str) -> dict[str, int]:
    patterns = {
        "email_like": _EMAIL,
        "ssn_like": _SSN,
        "phone_or_numeric_identifier_like": _PHONE,
        "credential_assignment_like": _SECRET_ASSIGNMENT,
        "credential_prefix_like": _SECRET_PREFIX,
    }
    return {
        category: sum(1 for _ in pattern.finditer(text))
        for category, pattern in patterns.items()
        if pattern.search(text) is not None
    }


def _tokens(normalized: str) -> list[str]:
    return re.findall(r"[^\\W_]+(?:['’][^\\W_]+)?", normalized, flags=re.UNICODE)


def _bottom_k_shingle_sketch(tokens: list[str], *, shingle_size: int, sketch_size: int) -> tuple[int, ...]:
    """Return the bottom-k distinct 64-bit hashes of word shingles."""
    if len(tokens) < shingle_size:
        return ()
    heap: list[int] = []
    in_heap: set[int] = set()
    for index in range(len(tokens) - shingle_size + 1):
        shingle = " ".join(tokens[index:index + shingle_size]).encode("utf-8")
        value = int.from_bytes(
            hashlib.blake2b(shingle, digest_size=8, person=b"aurions-shingle").digest(),
            "big",
        )
        if value in in_heap:
            continue
        if len(heap) < sketch_size:
            heapq.heappush(heap, -value)
            in_heap.add(value)
        elif value < -heap[0]:
            removed = -heapq.heapreplace(heap, -value)
            in_heap.remove(removed)
            in_heap.add(value)
    return tuple(sorted(in_heap))


def _digest(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def screen_corpus(
    records: Iterable[Mapping[str, Any]],
    *,
    shingle_size: int = DEFAULT_SHINGLE_SIZE,
    sketch_size: int = DEFAULT_SKETCH_SIZE,
    near_duplicate_threshold: float = DEFAULT_NEAR_DUPLICATE_THRESHOLD,
    min_tokens_for_near_duplicate: int = 40,
    max_records: int = DEFAULT_MAX_RECORDS,
    max_candidate_pairs: int = DEFAULT_MAX_CANDIDATE_PAIRS,
    max_band_document_frequency: int = 500,
) -> dict[str, Any]:
    """Return deterministic screening metadata without retaining source text.

    Exact duplicates use NFKC/casefold/whitespace-normalized SHA-256. Near
    duplicates use bounded bottom-k sketches of distinct five-word shingles,
    locality-sensitive bands, and an approximate sketch-overlap score. This
    keeps per-record duplicate state bounded independently of source length.
    """
    if shingle_size < 3 or shingle_size > 12:
        raise CorpusQualityError("shingle_size must be between 3 and 12")
    if sketch_size < 32 or sketch_size > 512:
        raise CorpusQualityError("sketch_size must be between 32 and 512")
    if not 0.5 <= near_duplicate_threshold <= 1.0:
        raise CorpusQualityError("near_duplicate_threshold must be between 0.5 and 1.0")
    if min_tokens_for_near_duplicate < shingle_size:
        raise CorpusQualityError("minimum token count must be at least the shingle size")
    if max_records < 1 or max_candidate_pairs < 1 or max_band_document_frequency < 2:
        raise CorpusQualityError("scan bounds must be positive")

    prepared: list[tuple[str, str, tuple[int, ...], int]] = []
    seen_ids: set[str] = set()
    privacy_flags: list[dict[str, Any]] = []
    missing_text_ids: list[str] = []
    short_text_ids: list[str] = []
    record_count = 0

    for record in records:
        record_count += 1
        if record_count > max_records:
            raise CorpusQualityError("record count exceeds configured scan bound")
        if not isinstance(record, Mapping):
            raise CorpusQualityError(f"record {record_count} is not an object")
        record_id = record.get("record_id")
        text = record.get("text")
        if not isinstance(record_id, str) or not record_id.strip():
            raise CorpusQualityError(f"record {record_count} has no stable record_id")
        if record_id in seen_ids:
            raise CorpusQualityError(f"duplicate record_id: {record_id}")
        seen_ids.add(record_id)
        if not isinstance(text, str) or not text.strip():
            missing_text_ids.append(record_id)
            continue
        signals = _privacy_signals(text)
        if signals:
            privacy_flags.append({
                "record_id": record_id,
                "signal_counts": signals,
                "review_required": True,
            })
        normalized = normalize_text(text)
        tokens = _tokens(normalized)
        if len(tokens) < min_tokens_for_near_duplicate:
            short_text_ids.append(record_id)
        signature = _bottom_k_shingle_sketch(
            tokens, shingle_size=shingle_size, sketch_size=sketch_size
        )
        prepared.append((record_id, _digest(normalized), signature, len(tokens)))

    exact_groups: dict[str, list[str]] = defaultdict(list)
    for record_id, digest, _, _ in prepared:
        exact_groups[digest].append(record_id)
    exact_duplicates = [
        {"normalized_sha256": digest, "record_ids": sorted(ids)}
        for digest, ids in sorted(exact_groups.items())
        if len(ids) > 1
    ]

    postings: dict[tuple[int, ...], list[int]] = defaultdict(list)
    band_size = 8
    for index, (_, _, signature, _) in enumerate(prepared):
        for start in range(0, len(signature) - band_size + 1, band_size):
            band = signature[start:start + band_size]
            postings[band].append(index)

    candidate_pairs: set[tuple[int, int]] = set()
    skipped_common_bands = 0
    budget_exceeded = False
    for indices in postings.values():
        if len(indices) > max_band_document_frequency:
            skipped_common_bands += 1
            continue
        for offset, left in enumerate(indices):
            for right in indices[offset + 1:]:
                if left == right:
                    continue
                candidate_pairs.add((left, right) if left < right else (right, left))
                if len(candidate_pairs) > max_candidate_pairs:
                    budget_exceeded = True
                    break
            if budget_exceeded:
                break
        if budget_exceeded:
            break

    near_duplicates: list[dict[str, Any]] = []
    if not budget_exceeded:
        for left, right in sorted(candidate_pairs):
            left_id, left_digest, left_signature, _ = prepared[left]
            right_id, right_digest, right_signature, _ = prepared[right]
            if left_digest == right_digest or not left_signature or not right_signature:
                continue
            overlap = len(set(left_signature).intersection(right_signature))
            similarity = overlap / min(len(left_signature), len(right_signature))
            if similarity >= near_duplicate_threshold:
                near_duplicates.append({
                    "record_ids": sorted((left_id, right_id)),
                    "estimated_shingle_similarity": round(similarity, 6),
                    "review_required": True,
                })

    return {
        "schema_version": SCHEMA_VERSION,
        "scan_complete": not budget_exceeded,
        "record_count": record_count,
        "records_with_text": len(prepared) - len(missing_text_ids),
        "records_without_text": sorted(missing_text_ids),
        "records_below_near_duplicate_minimum_length": sorted(short_text_ids),
        "privacy_flagged_record_count": len(privacy_flags),
        "privacy_flags": sorted(privacy_flags, key=lambda item: item["record_id"]),
        "exact_duplicate_group_count": len(exact_duplicates),
        "exact_duplicate_groups": exact_duplicates,
        "near_duplicate_pair_count": len(near_duplicates),
        "near_duplicate_pairs": near_duplicates,
        "near_duplicate_method": {
            "normalization": "Unicode NFKC + casefold + whitespace collapse",
            "shingle_size_words": shingle_size,
            "sketch": f"bottom-{sketch_size} distinct 64-bit BLAKE2b shingle hashes",
            "candidate_generation": "8-entry locality-sensitive bands",
            "similarity": "intersection size divided by smaller sketch size; approximate",
            "threshold": near_duplicate_threshold,
            "candidate_pair_count": len(candidate_pairs),
            "max_candidate_pairs": max_candidate_pairs,
            "max_band_document_frequency": max_band_document_frequency,
            "skipped_common_band_count": skipped_common_bands,
        },
        "approval_state": "blocked_pending_review" if (
            privacy_flags or exact_duplicates or near_duplicates or missing_text_ids or budget_exceeded
        ) else "screen_only_not_quality_approval",
        "limitations": [
            "Regex signals are triage indicators, not comprehensive PII or secret detection.",
            "No privacy, sensitive-content, factuality, copyright or licence clearance is established.",
            "Approximate near-duplicate screening can miss pairs due to sketch/banding limits or skipped common bands.",
            "A completed screen does not replace human review, benchmark-contamination analysis or source authorization.",
        ],
    }
