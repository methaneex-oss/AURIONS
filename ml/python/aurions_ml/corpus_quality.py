"""Deterministic corpus privacy-signal and duplicate screening.

This module is a high-precision triage layer, not a comprehensive PII,
sensitive-content, factuality, or legal-rights classifier. It never emits
matched personal/secret values. Any signal or incomplete scan requires review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "aurions.corpus-quality-screen.v1"
DEFAULT_SHINGLE_SIZE = 5
DEFAULT_NEAR_DUPLICATE_HAMMING_THRESHOLD = 10
DEFAULT_MAX_RECORDS = 100_000
DEFAULT_MAX_CANDIDATE_PAIRS = 1_000_000

_EMAIL = re.compile(
    r"(?<![A-Z0-9._%+-])[A-Z0-9._%+-]{1,64}@"
    r"(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,63}(?![A-Z0-9_-])",
    re.IGNORECASE,
)
_SSN = re.compile(r"(?<!\d)(?!000|666|9\d\d)\d{3}[- ](?!00)\d{2}[- ](?!0000)\d{4}(?!\d)")
# Require explicit phone-style separators and a 3-3-4 digit shape. Plain
# contiguous numeric strings are common in arithmetic, dates, IDs and counts;
# treating every 8-12 digit sequence as a phone number creates systematic
# false positives in mathematical reasoning corpora.
_PHONE = re.compile(
    r"(?<![\w-])(?:\+\d{1,3}[ .()-]?)?\(?\d{3}\)?[ .()-]\d{3}[ .-]\d{4}(?!\w)"
)
_SECRET_ASSIGNMENT = re.compile(
    r"""(?i)\b(?:api[_ -]?key|access[_ -]?token|secret|password|client[_ -]?secret)\b\s*[:=]\s*["']?[A-Za-z0-9_./+=-]{12,}"""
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



def screen_privacy_signals(
    records: Iterable[Mapping[str, Any]],
    *,
    max_records: int = DEFAULT_MAX_RECORDS,
) -> dict[str, Any]:
    """Run only the bounded privacy-pattern pass, without SimHash work."""
    if max_records < 1:
        raise CorpusQualityError("max_records must be positive")
    seen_ids: set[str] = set()
    flags: list[dict[str, Any]] = []
    count = 0
    for record in records:
        count += 1
        if count > max_records:
            raise CorpusQualityError("record count exceeds configured privacy scan bound")
        if not isinstance(record, Mapping):
            raise CorpusQualityError(f"record {count} is not an object")
        record_id = record.get("record_id")
        text = record.get("text")
        if not isinstance(record_id, str) or not record_id.strip():
            raise CorpusQualityError(f"record {count} has no stable record_id")
        if record_id in seen_ids:
            raise CorpusQualityError(f"duplicate record_id: {record_id}")
        seen_ids.add(record_id)
        if not isinstance(text, str) or not text.strip():
            raise CorpusQualityError(f"record {record_id} has no non-empty text")
        signals = _privacy_signals(text)
        if signals:
            flags.append({
                "record_id": record_id,
                "signal_counts": signals,
                "review_required": True,
            })
    return {
        "schema_version": "aurions.privacy-signal-screen.v1",
        "record_count": count,
        "privacy_flagged_record_count": len(flags),
        "privacy_flags": sorted(flags, key=lambda item: item["record_id"]),
        "approval_state": "blocked_pending_review" if flags else "screen_only_not_quality_approval",
        "limitations": [
            "Regex signals are triage indicators, not comprehensive PII or secret detection.",
            "A clean result does not establish privacy, sensitive-content, factuality, copyright or licence clearance.",
        ],
    }

def _tokens(normalized: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)?", normalized, flags=re.UNICODE)


def _simhash(tokens: list[str], shingle_size: int) -> int | None:
    """Compute a bounded 64-bit SimHash over word-shingle features."""
    if len(tokens) < shingle_size:
        return None
    weights = [0] * 64
    for index in range(len(tokens) - shingle_size + 1):
        shingle = " ".join(tokens[index:index + shingle_size]).encode("utf-8")
        value = int.from_bytes(
            hashlib.blake2b(shingle, digest_size=8, person=b"aurions-shingle").digest(),
            "big",
        )
        for bit in range(64):
            weights[bit] += 1 if (value >> bit) & 1 else -1
    return sum(1 << bit for bit, weight in enumerate(weights) if weight >= 0)


def _digest(normalized: str) -> str:
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def screen_corpus(
    records: Iterable[Mapping[str, Any]],
    *,
    shingle_size: int = DEFAULT_SHINGLE_SIZE,
    near_duplicate_hamming_threshold: int = DEFAULT_NEAR_DUPLICATE_HAMMING_THRESHOLD,
    min_tokens_for_near_duplicate: int = 40,
    max_records: int = DEFAULT_MAX_RECORDS,
    max_candidate_pairs: int = DEFAULT_MAX_CANDIDATE_PAIRS,
    max_band_document_frequency: int = 200,
) -> dict[str, Any]:
    """Return deterministic screening metadata without retaining source text.

    Exact duplicates use normalized SHA-256. Near duplicates use 64-bit SimHash
    over word shingles and eight 8-bit locality-sensitive bands. Hamming distance
    is a heuristic; flagged pairs require human review and unflagged pairs are
    not guaranteed to be unique.
    """
    if shingle_size < 3 or shingle_size > 12:
        raise CorpusQualityError("shingle_size must be between 3 and 12")
    if not 0 <= near_duplicate_hamming_threshold <= 32:
        raise CorpusQualityError("near_duplicate_hamming_threshold must be between 0 and 32")
    if min_tokens_for_near_duplicate < shingle_size:
        raise CorpusQualityError("minimum token count must be at least the shingle size")
    if max_records < 1 or max_candidate_pairs < 1 or max_band_document_frequency < 2:
        raise CorpusQualityError("scan bounds must be positive")

    prepared: list[tuple[str, str, int | None, int]] = []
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
            fingerprint = None
        else:
            fingerprint = _simhash(tokens, shingle_size)
        prepared.append((record_id, _digest(normalized), fingerprint, len(tokens)))

    exact_groups: dict[str, list[str]] = defaultdict(list)
    for record_id, digest, _, _ in prepared:
        exact_groups[digest].append(record_id)
    exact_duplicates = [
        {"normalized_sha256": digest, "record_ids": sorted(ids)}
        for digest, ids in sorted(exact_groups.items())
        if len(ids) > 1
    ]

    postings: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, (_, _, fingerprint, _) in enumerate(prepared):
        if fingerprint is None:
            continue
        for band in range(8):
            key = (band, (fingerprint >> (band * 8)) & 0xFF)
            postings[key].append(index)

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
            left_id, left_digest, left_fingerprint, _ = prepared[left]
            right_id, right_digest, right_fingerprint, _ = prepared[right]
            if left_digest == right_digest or left_fingerprint is None or right_fingerprint is None:
                continue
            distance = (left_fingerprint ^ right_fingerprint).bit_count()
            if distance <= near_duplicate_hamming_threshold:
                near_duplicates.append({
                    "record_ids": sorted((left_id, right_id)),
                    "simhash_hamming_distance": distance,
                    "review_required": True,
                })

    return {
        "schema_version": SCHEMA_VERSION,
        "scan_complete": not budget_exceeded and skipped_common_bands == 0,
        "record_count": record_count,
        "records_with_text": len(prepared),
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
            "fingerprint": "64-bit SimHash over word shingles",
            "candidate_generation": "8 locality-sensitive bands of 8 bits",
            "similarity": "Hamming distance",
            "hamming_threshold": near_duplicate_hamming_threshold,
            "candidate_pair_count": len(candidate_pairs),
            "max_candidate_pairs": max_candidate_pairs,
            "max_band_document_frequency": max_band_document_frequency,
            "skipped_common_band_count": skipped_common_bands,
        },
        "approval_state": "blocked_pending_review" if (
            privacy_flags or exact_duplicates or near_duplicates or missing_text_ids
            or short_text_ids or budget_exceeded or skipped_common_bands
        ) else "screen_only_not_quality_approval",
        "limitations": [
            "Regex signals are triage indicators, not comprehensive PII or secret detection.",
            "Phone detection requires explicit separators in a 3-3-4 pattern; contiguous numeric strings are not classified as phone numbers to avoid arithmetic false positives.",
            "No privacy, sensitive-content, factuality, copyright or licence clearance is established.",
            "SimHash/banding can miss near-duplicate pairs; absence of a flag does not prove uniqueness.",
            "Records below the configured minimum length and skipped high-frequency bands leave near-duplicate coverage incomplete."
            "A completed screen does not replace human review, benchmark-contamination analysis or source authorization.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Candidate JSONL file")
    parser.add_argument("--output", required=True, type=Path, help="JSON screening report path")
    args = parser.parse_args(argv)

    def records():
        with args.input.open("r", encoding="utf-8", newline="") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    raise CorpusQualityError(f"blank input line: {line_number}")
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as error:
                    raise CorpusQualityError(f"invalid JSON on line {line_number}") from error
                if not isinstance(row, dict):
                    raise CorpusQualityError(f"input line {line_number} is not an object")
                yield {"record_id": row.get("record_id"), "text": row.get("text")}

    try:
        report = screen_corpus(records())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(
            json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(args.output)
    except (CorpusQualityError, OSError) as error:
        print(f"corpus quality screen failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "record_count": report["record_count"],
        "scan_complete": report["scan_complete"],
        "privacy_flagged_record_count": report["privacy_flagged_record_count"],
        "exact_duplicate_group_count": report["exact_duplicate_group_count"],
        "near_duplicate_pair_count": report["near_duplicate_pair_count"],
        "approval_state": report["approval_state"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
