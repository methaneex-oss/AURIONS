"""Bounded, deterministic quality audit for staged GSM8K JSONL splits.

This is a screening report, not factuality approval, source authorization, or
training admission. It never copies matched personal/secret values into output.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import statistics
import sys
import unicodedata
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "aurions.gsm8k-quality-audit.v1"
SHINGLE_SIZE = 5
HAMMING_THRESHOLD = 10
MIN_NEAR_DUPLICATE_TOKENS = 12
MIN_NEAR_DUPLICATE_JACCARD = 0.80
MAX_BAND_DOCUMENT_FREQUENCY = 200
MAX_CANDIDATE_PAIRS = 5_000_000
MIN_WORDS_FOR_REVIEW = 40
_EMAIL = re.compile(r"(?<![A-Z0-9._%+-])[A-Z0-9._%+-]{1,64}@(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,63}(?![A-Z0-9_-])", re.I)
_PHONE = re.compile(r"(?<![\w-])(?:\+\d{1,3}[ .()-]?)?\(?\d{3}\)?[ .()-]\d{3}[ .-]\d{4}(?!\w)")
_SSN = re.compile(r"(?<!\d)(?!000|666|9\d\d)\d{3}[- ](?!00)\d{2}[- ](?!0000)\d{4}(?!\d)")
_SECRET = re.compile(r"(?i)\b(?:api[_ -]?key|access[_ -]?token|secret|password|client[_ -]?secret)\b\s*[:=]\s*[\"']?[A-Za-z0-9_./+=-]{12,}")


class AuditError(ValueError):
    pass


def _verify_staged_inputs(source_dir: Path) -> tuple[bytes, dict[str, Any]]:
    """Fail closed if staged source bytes no longer match their manifest."""
    manifest_path = source_dir / "staging-manifest.json"
    try:
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
        source = manifest["source"]
        splits = manifest["splits"]
        for name, digest_field in (("LICENSE", "license_sha256"), ("README.md", "readme_sha256")):
            expected = source[digest_field]
            actual = hashlib.sha256((source_dir / name).read_bytes()).hexdigest()
            if not isinstance(expected, str) or actual != expected:
                raise AuditError(f"{name} digest does not match the staging manifest")
        for split in ("train", "test"):
            expected = splits[split]["sha256"]
            actual = hashlib.sha256((source_dir / f"{split}.jsonl").read_bytes()).hexdigest()
            if not isinstance(expected, str) or actual != expected:
                raise AuditError(f"{split} split digest does not match the staging manifest")
    except AuditError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as error:
        raise AuditError(f"invalid or incomplete GSM8K staging manifest: {type(error).__name__}") from error
    return manifest_bytes, manifest


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)?", normalize(text), flags=re.UNICODE)


def simhash(text: str) -> int | None:
    words = tokens(text)
    if len(words) < SHINGLE_SIZE:
        return None
    weights = [0] * 64
    for offset in range(len(words) - SHINGLE_SIZE + 1):
        shingle = " ".join(words[offset:offset + SHINGLE_SIZE]).encode("utf-8")
        value = int.from_bytes(hashlib.blake2b(shingle, digest_size=8, person=b"aurions-shingle").digest(), "big")
        for bit in range(64):
            weights[bit] += 1 if (value >> bit) & 1 else -1
    return sum(1 << bit for bit, weight in enumerate(weights) if weight >= 0)


def read_split(path: Path, split: str) -> list[dict[str, str]]:
    rows = []
    with path.open("r", encoding="utf-8", newline="") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                raise AuditError(f"{split} contains blank line {line_number}")
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise AuditError(f"{split} invalid JSON at line {line_number}") from error
            if not isinstance(row, dict) or set(row) != {"question", "answer"}:
                raise AuditError(f"{split} line {line_number} must contain question and answer only")
            if not all(isinstance(row.get(key), str) and row[key].strip() for key in ("question", "answer")):
                raise AuditError(f"{split} line {line_number} has missing text")
            rows.append({"question": row["question"], "answer": row["answer"], "record_id": f"{split}:{line_number:05d}"})
    if not rows:
        raise AuditError(f"{split} split is empty")
    return rows


def _duplicate_report(rows_by_split: dict[str, list[dict[str, str]]]) -> dict[str, Any]:
    exact_by_split = {}
    normalized_by_split = {}
    for split, rows in rows_by_split.items():
        groups: dict[str, list[str]] = collections.defaultdict(list)
        for row in rows:
            groups[hashlib.sha256(normalize(row["question"]).encode()).hexdigest()].append(row["record_id"])
        exact_by_split[split] = [sorted(ids) for ids in groups.values() if len(ids) > 1]
        normalized_by_split[split] = {normalize(row["question"]) for row in rows}
    cross_exact = sorted(normalized_by_split["train"] & normalized_by_split["test"])

    all_rows = [(split, row) for split, rows in rows_by_split.items() for row in rows]
    fingerprints = [simhash(row["question"]) for _, row in all_rows]
    postings: dict[tuple[int, int], list[int]] = collections.defaultdict(list)
    for index, fingerprint in enumerate(fingerprints):
        if fingerprint is None:
            continue
        for band in range(8):
            postings[(band, (fingerprint >> (band * 8)) & 0xFF)].append(index)
    pairs: set[tuple[int, int]] = set()
    skipped_common_bands = 0
    for indices in postings.values():
        if len(indices) > MAX_BAND_DOCUMENT_FREQUENCY:
            skipped_common_bands += 1
            continue
        for offset, left in enumerate(indices):
            for right in indices[offset + 1:]:
                pairs.add((left, right) if left < right else (right, left))
                if len(pairs) > MAX_CANDIDATE_PAIRS:
                    raise AuditError("near-duplicate candidate-pair budget exceeded; scan is incomplete")
    near_by_split = {"train": [], "test": []}
    cross_near = []
    for left, right in sorted(pairs):
        left_split, left_row = all_rows[left]
        right_split, right_row = all_rows[right]
        a, b = fingerprints[left], fingerprints[right]
        if a is None or b is None:
            continue
        distance = (a ^ b).bit_count()
        if distance > HAMMING_THRESHOLD:
            continue
        left_tokens = tokens(left_row["question"])
        right_tokens = tokens(right_row["question"])
        if min(len(left_tokens), len(right_tokens)) < MIN_NEAR_DUPLICATE_TOKENS:
            continue
        left_set, right_set = set(left_tokens), set(right_tokens)
        jaccard = len(left_set & right_set) / len(left_set | right_set)
        if jaccard < MIN_NEAR_DUPLICATE_JACCARD:
            continue
        finding = {
            "record_ids": sorted([left_row["record_id"], right_row["record_id"]]),
            "simhash_hamming_distance": distance,
            "token_set_jaccard": round(jaccard, 4),
            "review_required": True,
        }
        if left_split == right_split:
            near_by_split[left_split].append(finding)
        else:
            cross_near.append(finding)
    for values in near_by_split.values():
        values.sort(key=lambda item: (item["simhash_hamming_distance"], item["record_ids"]))
    cross_near.sort(key=lambda item: (item["simhash_hamming_distance"], item["record_ids"]))
    return {
        "exact_duplicate_question_groups": {key: value for key, value in exact_by_split.items()},
        "exact_normalized_question_overlap_train_test_count": len(cross_exact),
        "near_duplicate_method": {
            "normalization": "Unicode NFKC + casefold + whitespace collapse",
            "feature": f"{SHINGLE_SIZE}-word shingles",
            "fingerprint": "64-bit SimHash",
            "candidate_generation": "8 locality-sensitive bands of 8 bits",
            "hamming_threshold": HAMMING_THRESHOLD,
            "minimum_question_tokens": MIN_NEAR_DUPLICATE_TOKENS,
            "minimum_token_set_jaccard": MIN_NEAR_DUPLICATE_JACCARD,
            "candidate_pair_count": len(pairs),
            "max_candidate_pairs": MAX_CANDIDATE_PAIRS,
            "max_band_document_frequency": MAX_BAND_DOCUMENT_FREQUENCY,
            "skipped_common_band_count": skipped_common_bands,
        },
        "near_duplicate_question_pairs": near_by_split,
        "cross_split_near_duplicate_question_pairs": cross_near,
        "scan_complete": skipped_common_bands == 0,
        "limitations": [
            "SimHash is a heuristic; it can miss paraphrases and can flag related but distinct tasks.",
            "Near-duplicate findings require human adjudication; they are not automatically removed.",
            "Question-only similarity does not establish answer correctness or benchmark contamination.",
        ],
    }


def _quality_summary(rows: list[dict[str, str]]) -> dict[str, Any]:
    lengths = [len(tokens(row["question"] + "\n" + row["answer"])) for row in rows]
    privacy_flags = []
    for row in rows:
        text = row["question"] + "\n" + row["answer"]
        signals = {
            "email_like": len(_EMAIL.findall(text)),
            "phone_or_numeric_identifier_like": len(_PHONE.findall(text)),
            "ssn_like": len(_SSN.findall(text)),
            "credential_assignment_like": len(_SECRET.findall(text)),
        }
        signals = {key: value for key, value in signals.items() if value}
        if signals:
            privacy_flags.append({"record_id": row["record_id"], "signal_counts": signals, "review_required": True})
    markers = sum(bool(re.search(r"(?m)^####\s*\S+\s*$", row["answer"])) for row in rows)
    annotation_count = sum(row["answer"].count("<<") for row in rows)
    return {
        "record_count": len(rows),
        "question_unique_count": len({normalize(row["question"]) for row in rows}),
        "combined_question_answer_word_count": {
            "min": min(lengths), "median": statistics.median(lengths),
            "mean": round(statistics.mean(lengths), 3), "max": max(lengths),
            "below_40_words": sum(value < MIN_WORDS_FOR_REVIEW for value in lengths),
            "below_40_words_threshold": MIN_WORDS_FOR_REVIEW,
        },
        "final_answer_marker_count": markers,
        "missing_final_answer_marker_count": len(rows) - markers,
        "calculation_annotation_count": annotation_count,
        "privacy_flagged_record_count": len(privacy_flags),
        "privacy_flags": privacy_flags,
    }


def audit_gsm8k(source_dir: Path, output: Path) -> dict[str, Any]:
    manifest_bytes, _ = _verify_staged_inputs(source_dir)
    rows = {
        "train": read_split(source_dir / "train.jsonl", "train"),
        "test": read_split(source_dir / "test.jsonl", "test"),
    }
    report = {
        "schema_version": SCHEMA_VERSION,
        "source_staging_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "staged_input_digests_verified": True,
        "splits": {split: _quality_summary(items) for split, items in rows.items()},
        "duplicate_screen": _duplicate_report(rows),
        "review_state": {
            "quality_approval": "pending_independent_human_review",
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
            "test_split_usage": "frozen_evaluation_only_never_training",
        },
    }
    report["screening_state"] = "review_required" if (
        any(item["privacy_flagged_record_count"] for item in report["splits"].values())
        or any(report["duplicate_screen"]["exact_duplicate_question_groups"].values())
        or any(report["duplicate_screen"]["near_duplicate_question_pairs"].values())
        or report["duplicate_screen"]["exact_normalized_question_overlap_train_test_count"] > 0
        or report["duplicate_screen"]["cross_split_near_duplicate_question_pairs"]
        or not report["duplicate_screen"]["scan_complete"]
    ) else "screen_complete_pending_human_quality_approval"
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temporary.replace(output)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = audit_gsm8k(args.source_dir, args.output)
    except (AuditError, OSError, UnicodeDecodeError) as error:
        print(f"GSM8K quality audit failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "train_records": report["splits"]["train"]["record_count"],
        "test_records": report["splits"]["test"]["record_count"],
        "train_privacy_flags": report["splits"]["train"]["privacy_flagged_record_count"],
        "test_privacy_flags": report["splits"]["test"]["privacy_flagged_record_count"],
        "train_near_duplicates": len(report["duplicate_screen"]["near_duplicate_question_pairs"]["train"]),
        "cross_split_near_duplicates": len(report["duplicate_screen"]["cross_split_near_duplicate_question_pairs"]),
        "scan_complete": report["duplicate_screen"]["scan_complete"],
        "screening_state": report["screening_state"],
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
