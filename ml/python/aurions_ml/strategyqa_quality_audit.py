"""Quality and split-leakage screen for staged StrategyQA JSONL splits.

This is a deterministic screening report, not factuality approval, source
authorization, or dataset admission. Sensitive matched values are never emitted.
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

SCHEMA_VERSION = "aurions.strategyqa-quality-audit.v1"
SHINGLE_SIZE = 5
HAMMING_THRESHOLD = 10
MIN_NEAR_DUPLICATE_TOKENS = 12
MIN_NEAR_DUPLICATE_JACCARD = 0.80
MAX_BAND_DOCUMENT_FREQUENCY = 200
MAX_CANDIDATE_PAIRS = 5_000_000
_EMAIL = re.compile(r"(?<![A-Z0-9._%+-])[A-Z0-9._%+-]{1,64}@(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,63}(?![A-Z0-9_-])", re.I)
_PHONE = re.compile(r"(?<![\w-])(?:\+\d{1,3}[ .()-]?)?\(?\d{3}\)?[ .()-]\d{3}[ .-]\d{4}(?!\w)")
_SSN = re.compile(r"(?<!\d)(?!000|666|9\d\d)\d{3}[- ](?!00)\d{2}[- ](?!0000)\d{4}(?!\d)")
_SECRET = re.compile(r"(?i)\b(?:api[_ -]?key|access[_ -]?token|secret|password|client[_ -]?secret)\b\s*[:=]\s*[\"']?[A-Za-z0-9_./+=-]{12,}")


class AuditError(ValueError):
    pass


def _verify_staged_inputs(source_dir: Path) -> tuple[bytes, dict[str, Any]]:
    """Fail closed if staged StrategyQA bytes no longer match their manifest."""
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
        for split, filename in (
            ("train", "train-allowed.jsonl"),
            ("dev", "dev-allowed.jsonl"),
            ("test", "test-allowed.jsonl"),
        ):
            expected = splits[split]["staged_jsonl_sha256"]
            actual = hashlib.sha256((source_dir / filename).read_bytes()).hexdigest()
            if not isinstance(expected, str) or actual != expected:
                raise AuditError(f"{split} staged split digest does not match the staging manifest")
    except AuditError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as error:
        raise AuditError(f"invalid or incomplete StrategyQA staging manifest: {type(error).__name__}") from error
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


def read_split(path: Path, split: str) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8", newline="") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                raise AuditError(f"{split} contains blank line {line_number}")
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise AuditError(f"{split} invalid JSON at line {line_number}") from error
            if not isinstance(row, dict) or set(row) != {"qid", "question", "answer", "decomposition"}:
                raise AuditError(f"{split} line {line_number} has an unexpected field set")
            if not isinstance(row["qid"], str) or not row["qid"].strip():
                raise AuditError(f"{split} line {line_number} has no qid")
            if not isinstance(row["question"], str) or not row["question"].strip():
                raise AuditError(f"{split} line {line_number} has no question")
            if row["answer"] is not None and type(row["answer"]) is not bool:
                raise AuditError(f"{split} line {line_number} answer must be boolean or null")
            if not isinstance(row["decomposition"], list) or any(
                not isinstance(item, str) or not item.strip() for item in row["decomposition"]
            ):
                raise AuditError(f"{split} line {line_number} decomposition must be a string array")
            rows.append({
                "record_id": f"{split}:{line_number:05d}:{row['qid']}",
                "qid": row["qid"],
                "question": row["question"],
                "answer": row["answer"],
                "decomposition": row["decomposition"],
            })
    if not rows:
        raise AuditError(f"{split} split is empty")
    return rows


def duplicate_report(rows_by_split: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    exact_groups: dict[str, list[list[str]]] = {}
    qid_groups: dict[str, list[list[str]]] = {}
    normalized_questions: dict[str, set[str]] = {}
    qids_by_split: dict[str, set[str]] = {}
    for split, rows in rows_by_split.items():
        groups: dict[str, list[str]] = collections.defaultdict(list)
        qid_records: dict[str, list[str]] = collections.defaultdict(list)
        for row in rows:
            normalized = normalize(row["question"])
            groups[hashlib.sha256(normalized.encode("utf-8")).hexdigest()].append(row["record_id"])
            qid_records[row["qid"]].append(row["record_id"])
        exact_groups[split] = [sorted(group) for group in groups.values() if len(group) > 1]
        qid_groups[split] = [sorted(group) for group in qid_records.values() if len(group) > 1]
        normalized_questions[split] = {normalize(row["question"]) for row in rows}
        qids_by_split[split] = {row["qid"] for row in rows}

    cross_exact = []
    cross_qid = []
    split_names = list(rows_by_split)
    for index, left in enumerate(split_names):
        for right in split_names[index + 1:]:
            overlap = normalized_questions[left] & normalized_questions[right]
            cross_exact.append({
                "split_a": left,
                "split_b": right,
                "overlap_count": len(overlap),
            })
            qid_overlap = qids_by_split[left] & qids_by_split[right]
            cross_qid.append({
                "split_a": left,
                "split_b": right,
                "overlap_count": len(qid_overlap),
            })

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

    near = []
    for left, right in sorted(pairs):
        left_split, left_row = all_rows[left]
        right_split, right_row = all_rows[right]
        a, b = fingerprints[left], fingerprints[right]
        if a is None or b is None or (a ^ b).bit_count() > HAMMING_THRESHOLD:
            continue
        left_tokens = tokens(left_row["question"])
        right_tokens = tokens(right_row["question"])
        if min(len(left_tokens), len(right_tokens)) < MIN_NEAR_DUPLICATE_TOKENS:
            continue
        left_set, right_set = set(left_tokens), set(right_tokens)
        jaccard = len(left_set & right_set) / len(left_set | right_set)
        if jaccard < MIN_NEAR_DUPLICATE_JACCARD:
            continue
        near.append({
            "split_a": left_split,
            "record_a": left_row["record_id"],
            "split_b": right_split,
            "record_b": right_row["record_id"],
            "simhash_hamming_distance": (a ^ b).bit_count(),
            "token_set_jaccard": round(jaccard, 4),
            "review_required": True,
        })
    near.sort(key=lambda item: (
        item["simhash_hamming_distance"], item["token_set_jaccard"],
        item["record_a"], item["record_b"],
    ))
    return {
        "exact_duplicate_question_groups": exact_groups,
        "exact_duplicate_qid_groups": qid_groups,
        "cross_split_exact_question_overlap": cross_exact,
        "cross_split_qid_overlap": cross_qid,
        "near_duplicate_question_pairs": near,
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
        "scan_complete": skipped_common_bands == 0,
        "limitations": [
            "SimHash and token-set Jaccard are lexical heuristics; paraphrases can be missed.",
            "Near-duplicate findings require human adjudication; they are not automatically removed.",
            "A lexical match does not establish answer correctness or benchmark contamination.",
        ],
    }


def split_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lengths = [len(tokens(row["question"] + " " + " ".join(row["decomposition"])) ) for row in rows]
    true_count = sum(row["answer"] is True for row in rows)
    false_count = sum(row["answer"] is False for row in rows)
    unlabeled_count = sum(row["answer"] is None for row in rows)
    privacy_flags = []
    for row in rows:
        text = row["question"] + "\n" + "\n".join(row["decomposition"])
        if row["answer"] is not None:
            text += "\n" + str(row["answer"])
        signals = {
            "email_like": len(_EMAIL.findall(text)),
            "phone_or_numeric_identifier_like": len(_PHONE.findall(text)),
            "ssn_like": len(_SSN.findall(text)),
            "credential_assignment_like": len(_SECRET.findall(text)),
        }
        signals = {key: value for key, value in signals.items() if value}
        if signals:
            privacy_flags.append({"record_id": row["record_id"], "signal_counts": signals, "review_required": True})
    step_counts = [len(row["decomposition"]) for row in rows]
    return {
        "record_count": len(rows),
        "unique_qid_count": len({row["qid"] for row in rows}),
        "unique_question_count": len({normalize(row["question"]) for row in rows}),
        "answer_labels": {"true": true_count, "false": false_count, "unlabeled": unlabeled_count},
        "decomposition_steps": {
            "min": min(step_counts), "median": statistics.median(step_counts),
            "mean": round(statistics.mean(step_counts), 3), "max": max(step_counts),
            "missing_or_empty": sum(count == 0 for count in step_counts),
        },
        "question_and_decomposition_word_count": {
            "min": min(lengths), "median": statistics.median(lengths),
            "mean": round(statistics.mean(lengths), 3), "max": max(lengths),
        },
        "privacy_flagged_record_count": len(privacy_flags),
        "privacy_flags": privacy_flags,
    }


def audit_strategyqa(source_dir: Path, output: Path) -> dict[str, Any]:
    manifest_bytes, _ = _verify_staged_inputs(source_dir)
    rows = {
        "train": read_split(source_dir / "train-allowed.jsonl", "train"),
        "validation": read_split(source_dir / "dev-allowed.jsonl", "validation"),
        "held_out": read_split(source_dir / "test-allowed.jsonl", "held_out"),
    }
    report = {
        "schema_version": SCHEMA_VERSION,
        "source_staging_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "staged_input_digests_verified": True,
        "splits": {split: split_summary(items) for split, items in rows.items()},
        "duplicate_screen": duplicate_report(rows),
        "review_state": {
            "quality_approval": "pending_independent_human_review",
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
            "held_out_usage": "blind_unlabeled_test_never_training",
        },
    }
    duplicate = report["duplicate_screen"]
    exact_duplicates = any(duplicate["exact_duplicate_question_groups"].values())
    duplicate_qids = any(duplicate["exact_duplicate_qid_groups"].values())
    cross_exact = any(item["overlap_count"] for item in duplicate["cross_split_exact_question_overlap"])
    cross_qid = any(item["overlap_count"] for item in duplicate["cross_split_qid_overlap"])
    report["screening_state"] = "review_required" if (
        exact_duplicates or duplicate_qids or cross_exact or cross_qid or duplicate["near_duplicate_question_pairs"]
        or any(item["privacy_flagged_record_count"] for item in report["splits"].values())
        or not duplicate["scan_complete"]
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
        report = audit_strategyqa(args.source_dir, args.output)
    except (AuditError, OSError, UnicodeDecodeError) as error:
        print(f"StrategyQA quality audit failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "train_records": report["splits"]["train"]["record_count"],
        "validation_records": report["splits"]["validation"]["record_count"],
        "held_out_records": report["splits"]["held_out"]["record_count"],
        "privacy_flags": sum(item["privacy_flagged_record_count"] for item in report["splits"].values()),
        "near_duplicate_pairs": len(report["duplicate_screen"]["near_duplicate_question_pairs"]),
        "scan_complete": report["duplicate_screen"]["scan_complete"],
        "screening_state": report["screening_state"],
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
