"""Deterministic corpus privacy-signal and duplicate screening.

This module is a high-precision triage layer, not a comprehensive PII,
sensitive-content, factuality, or legal-rights classifier. It never emits
matched personal/secret values. Any signal or incomplete scan requires review.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

SCHEMA_VERSION = "aurions.corpus-quality-screen.v1"
DEFAULT_SHINGLE_SIZE = 5
DEFAULT_NEAR_DUPLICATE_THRESHOLD = 0.85
DEFAULT_MAX_RECORDS = 100_000
DEFAULT_MAX_CANDIDATE_PAIRS = 1_000_000

_EMAIL = re.compile(
    r"(?<![A-Z0-9._%+-])[A-Z0-9._%+-]{1,64}@"
    r"(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,63}(?![A-Z0-9_-])",
    re.IGNORECASE,
)
_SSN = re.compile(r"(?<!\d)(?!000|666|9\d\d)\d{3}[- ](?!00)\d{2}[- ](?!0000)\d{4}(?!\d)")
_PHONE = re.compile(r"(?<!\w)(?:\+\d{1,3}[ .()-]?)?(?:\(?\d{2,4}\)?[ .()-]?)\d{3,4}[ .-]?\d{3,4}(?!\w)")
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(?:api[_ -]?key|access[_ -]?token|secret|password|client[_ -]?secret)\b"
    r"\s*[:=]\s*['\"]?[A-Za-z0-9_./+\-=]{12,}"
)
_SECRET_PREFIX = re.compile(r"(?i)\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b")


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
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)?", normalized, flags=re.UNICODE)


def _shingles(tokens: list[str], size: int) -> set[tuple[str, ...]]:
    if len(tokens) < size:
        return set()
    return {tuple(tokens[index:index + size]) for index in range(len(tokens) - size + 1)}


def _digest(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def screen_corpus(
    records: Iterable[Mapping[str, Any]],
    *,
    shingle_size: int = DEFAULT_SHINGLE_SIZE,
    near_duplicate_threshold: float = DEFAULT_NEAR_DUPLICATE_THRESHOLD,
    max_records: int = DEFAULT_MAX_RECORDS,
    max_candidate_pairs: int = DEFAULT_MAX_CANDIDATE_PAIRS,
    max_shingle_document_frequency: int = 100,
) -> dict[str, Any]:
    """Return deterministic screening metadata without copying source text.

    Exact duplicates are detected over NFKC/casefold/whitespace-normalized text.
    Near duplicates use five-word shingles and an inverted index. Very common
    shingles are excluded from candidate generation; pair-budget overflow marks
    the entire scan incomplete and must block approval.
    """
    if shingle_size < 3 or shingle_size > 12:
        raise CorpusQualityError("shingle_size must be between 3 and 12")
    if not 0.5 <= near_duplicate_threshold <= 1.0:
        raise CorpusQualityError("near_duplicate_threshold must be between 0.5 and 1.0")
    if max_records < 1 or max_candidate_pairs < 1 or max_shingle_document_frequency < 2:
        raise CorpusQualityError("scan bounds must be positive")

    prepared: list[tuple[str, str, list[str], set[tuple[str, ...]]]] = []
    seen_ids: set[str] = set()
    privacy_flags: list[dict[str, Any]] = []
    missing_text_ids: list[str] = []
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
        prepared.append((record_id, normalized, tokens, _shingles(tokens, shingle_size)))

    exact_groups: dict[str, list[str]] = defaultdict(list)
    for record_id, normalized, _, _ in prepared:
        exact_groups[_digest(normalized)].append(record_id)
    exact_duplicates = [
        {"normalized_sha256": digest, "record_ids": sorted(ids)}
        for digest, ids in sorted(exact_groups.items())
        if len(ids) > 1
    ]

    postings: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for index, (_, _, _, shingles) in enumerate(prepared):
        for shingle in shingles:
            postings[shingle].append(index)

    candidate_pairs: set[tuple[int, int]] = set()
    skipped_common_shingles = 0
    budget_exceeded = False
    for indices in postings.values():
        if len(indices) > max_shingle_document_frequency:
            skipped_common_shingles += 1
            continue
        for offset, left in enumerate(indices):
            for right in indices[offset + 1:]:
                if left == right:
                    continue
                pair = (left, right) if left < right else (right, left)
                candidate_pairs.add(pair)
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
            left_id, _, _, left_shingles = prepared[left]
            right_id, _, _, right_shingles = prepared[right]
            if not left_shingles or not right_shingles:
                continue
            union = left_shingles | right_shingles
            similarity = len(left_shingles & right_shingles) / len(union)
            if similarity >= near_duplicate_threshold:
                near_duplicates.append({
                    "record_ids": sorted((left_id, right_id)),
                    "shingle_jaccard": round(similarity, 6),
                    "review_required": True,
                })

    return {
        "schema_version": SCHEMA_VERSION,
        "scan_complete": not budget_exceeded,
        "record_count": record_count,
        "records_with_text": len(prepared),
        "records_without_text": sorted(missing_text_ids),
        "privacy_flagged_record_count": len(privacy_flags),
        "privacy_flags": sorted(privacy_flags, key=lambda item: item["record_id"]),
        "exact_duplicate_group_count": len(exact_duplicates),
        "exact_duplicate_groups": exact_duplicates,
        "near_duplicate_pair_count": len(near_duplicates),
        "near_duplicate_pairs": near_duplicates,
        "near_duplicate_method": {
            "normalization": "Unicode NFKC + casefold + whitespace collapse",
            "shingle_size_words": shingle_size,
            "similarity": "Jaccard over unique word shingles",
            "threshold": near_duplicate_threshold,
            "candidate_pair_count": len(candidate_pairs),
            "max_candidate_pairs": max_candidate_pairs,
            "max_shingle_document_frequency": max_shingle_document_frequency,
            "skipped_common_shingle_count": skipped_common_shingles,
        },
        "approval_state": "blocked_pending_review" if (
            privacy_flags or exact_duplicates or near_duplicates or missing_text_ids or budget_exceeded
        ) else "screen_only_not_quality_approval",
        "limitations": [
            "Regex signals are triage indicators, not comprehensive PII or secret detection.",
            "No privacy, sensitive-content, factuality, copyright or licence clearance is established.",
            "Near-duplicate search can miss pairs when common shingles are skipped or scan bounds are exceeded.",
            "A completed screen does not replace human review, benchmark-contamination analysis or source authorization.",
        ],
    }
