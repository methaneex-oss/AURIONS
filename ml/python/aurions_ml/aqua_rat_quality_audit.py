"""Report lexical near-duplicate candidates in the AQuA-RAT candidate corpus."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

from aurions_ml.aqua_rat_source_staging import QUESTION_OPERATOR_TRANSLATION, QUESTION_SCRIPT_TRANSLATION

TOKEN_RE = re.compile(r"<=|>=|!=|==|\d+(?:\.\d+)?|[a-z]+|[+\-*/^=<>%.,:;?]|\(|\)|\[|\]|\{|\}")
MATH_OPERATOR_RE = re.compile(r"<=|>=|!=|==|[+\-*/^=<>≤≥×÷−]")
OPERATOR_TRANSLATION = QUESTION_OPERATOR_TRANSLATION
DEFAULT_THRESHOLD = 0.80
MAX_POSTINGS = 20
MIN_SHARED_SHINGLES = 2
MAX_CANDIDATE_PAIRS = 2_000_000


class AquaRatAuditError(RuntimeError):
    """Staged AQuA-RAT files failed quality-audit input checks."""


def _load_split(path: Path, split: str) -> list[dict[str, Any]]:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise AquaRatAuditError(f"cannot read {split} split: {error}") from error
    rows = []
    ids = set()
    for line_number, line in enumerate(raw.splitlines(), start=1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise AquaRatAuditError(f"{split} line {line_number} is invalid JSON") from error
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("question"), str):
            raise AquaRatAuditError(f"{split} line {line_number} has invalid record shape")
        if row["id"] in ids:
            raise AquaRatAuditError(f"{split} contains duplicate id {row['id']}")
        ids.add(row["id"])
        rows.append(row)
    if not rows:
        raise AquaRatAuditError(f"{split} split is empty")
    return rows


def _normalised_math_text(question: str) -> str:
    preserved_scripts = question.translate(QUESTION_SCRIPT_TRANSLATION)
    return unicodedata.normalize("NFKC", preserved_scripts).casefold().translate(OPERATOR_TRANSLATION)


def _math_operator_signature(question: str) -> tuple[str, ...]:
    return tuple(MATH_OPERATOR_RE.findall(_normalised_math_text(question)))


def _template_signature(question: str) -> str:
    tokens = TOKEN_RE.findall(_normalised_math_text(question))
    template = ["<num>" if re.fullmatch(r"\\d+(?:\\.\\d+)?", token) else token for token in tokens]
    return " ".join(template)


def _shingles(question: str) -> set[str]:
    tokens = TOKEN_RE.findall(_normalised_math_text(question))
    if len(tokens) < 3:
        return set(tokens)
    return {" ".join(tokens[index:index + 3]) for index in range(len(tokens) - 2)}


def audit_aqua_rat(source_dir: Path, output_path: Path, *, threshold: float = DEFAULT_THRESHOLD) -> dict[str, Any]:
    if not 0.5 <= threshold <= 1.0:
        raise AquaRatAuditError("threshold must be between 0.5 and 1.0")
    records = []
    input_digests = {}
    for split in ("train", "validation", "test"):
        split_path = source_dir / f"{split}.jsonl"
        input_digests[split] = hashlib.sha256(split_path.read_bytes()).hexdigest()
        for row in _load_split(split_path, split):
            shingles = _shingles(row["question"])
            if not shingles:
                raise AquaRatAuditError(f"record {row['id']} has no lexical shingles")
            records.append({
                "split": split,
                "id": row["id"],
                "shingles": shingles,
                "math_operator_signature": _math_operator_signature(row["question"]),
                "template_signature_sha256": hashlib.sha256(_template_signature(row["question"]).encode("utf-8")).hexdigest(),
                "question_sha256": hashlib.sha256(row["question"].encode("utf-8")).hexdigest(),
            })

    postings: dict[str, list[int]] = defaultdict(list)
    for index, record in enumerate(records):
        for shingle in record["shingles"]:
            postings[shingle].append(index)

    candidate_pair_overlap: dict[tuple[int, int], int] = defaultdict(int)
    for indices in postings.values():
        if len(indices) > MAX_POSTINGS:
            continue
        for offset, left in enumerate(indices):
            for right in indices[offset + 1:]:
                key = (left, right)
                candidate_pair_overlap[key] += 1
                if len(candidate_pair_overlap) > MAX_CANDIDATE_PAIRS:
                    raise AquaRatAuditError(
                        "near-duplicate candidate set exceeded the safe 2,000,000-pair bound"
                    )

    candidates = []
    for (left_index, right_index), shared_shingles in candidate_pair_overlap.items():
        if shared_shingles < MIN_SHARED_SHINGLES:
            continue
        left, right = records[left_index], records[right_index]
        # Mathematical operators change problem semantics. Do not label two
        # algebraically different expressions as near duplicates merely
        # because a lexical tokenizer discarded +, -, /, ^, or comparison signs.
        if left["math_operator_signature"] != right["math_operator_signature"]:
            continue
        union = left["shingles"] | right["shingles"]
        similarity = len(left["shingles"] & right["shingles"]) / len(union)
        if similarity < threshold:
            continue
        if left["split"] == "train" and right["split"] != "train":
            pair_type = "train_evaluation_near_duplicate"
        elif right["split"] == "train" and left["split"] != "train":
            pair_type = "train_evaluation_near_duplicate"
        elif left["split"] != right["split"]:
            pair_type = "evaluation_split_near_duplicate"
        else:
            pair_type = "within_split_near_duplicate"
        pair_class = (
            "same_template_parameter_variant"
            if left["template_signature_sha256"] == right["template_signature_sha256"]
            else "lexical_near_duplicate_candidate"
        )
        candidates.append({
            "pair_type": pair_type,
            "pair_class": pair_class,
            "template_family_sha256": left["template_signature_sha256"]
                if pair_class == "same_template_parameter_variant" else None,
            "left": {"split": left["split"], "id": left["id"], "question_sha256": left["question_sha256"]},
            "right": {"split": right["split"], "id": right["id"], "question_sha256": right["question_sha256"]},
            "shingle_jaccard": round(similarity, 6),
        })

    candidates.sort(key=lambda item: (-item["shingle_jaccard"], item["pair_type"], item["left"]["id"], item["right"]["id"]))
    counts = defaultdict(int)
    class_counts = defaultdict(int)
    template_family_counts: dict[str, int] = defaultdict(int)
    for candidate in candidates:
        counts[candidate["pair_type"]] += 1
        class_counts[candidate["pair_class"]] += 1
        if candidate["template_family_sha256"]:
            template_family_counts[candidate["template_family_sha256"]] += 1
    result = {
        "schema_version": "aurions.aqua-rat-near-duplicate-audit.v1",
        "threshold": threshold,
        "method": "Unicode-normalized token 3-shingle Jaccard preserving numeric literals and mathematical operators; candidates are classified as same-template parameter variants when numeric literals are masked, otherwise lexical near-duplicate candidates; requires identical ordered math-operator signatures, ignores shingles with document frequency above 20, requires at least two shared rare shingles; hard cap 2,000,000 candidate pairs",
        "record_count": len(records),
        "input_sha256": input_digests,
        "candidate_pair_count": len(candidates),
        "candidate_pair_counts_by_type": dict(sorted(counts.items())),
        "candidate_pair_counts_by_class": dict(sorted(class_counts.items())),
        "same_template_family_count": len(template_family_counts),
        "largest_template_families": [
            {"template_family_sha256": key, "candidate_pair_count": value}
            for key, value in sorted(template_family_counts.items(), key=lambda item: (-item[1], item[0]))[:20]
        ],
        "candidate_pairs": candidates,
        "review_state": "manual_adjudication_pending",
        "admission_effect": "none; this report does not authorize or modify dataset admission",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp = output_path.with_suffix(output_path.suffix + ".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temp.replace(output_path)
    return result


def exclude_training_near_duplicates(source_dir: Path, audit_input: Path) -> int:
    """Quarantine train records implicated in cross-split near-duplicate pairs.

    The audit must be bound to the exact current train/validation/test bytes.
    Evaluation splits are read-only and never rewritten.
    """
    try:
        audit = json.loads(audit_input.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AquaRatAuditError(f"cannot read prior near-duplicate audit: {error}") from error
    if not isinstance(audit, dict) or audit.get("schema_version") != "aurions.aqua-rat-near-duplicate-audit.v1":
        raise AquaRatAuditError("prior audit has an unsupported schema")
    expected = audit.get("input_sha256")
    if not isinstance(expected, dict):
        raise AquaRatAuditError("prior audit has no input digest map")
    for split in ("train", "validation", "test"):
        path = source_dir / f"{split}.jsonl"
        try:
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as error:
            raise AquaRatAuditError(f"cannot verify {split} split before exclusion: {error}") from error
        if expected.get(split) != actual:
            raise AquaRatAuditError(f"{split} split changed since near-duplicate audit; refusing stale exclusions")

    pairs = audit.get("candidate_pairs")
    if not isinstance(pairs, list):
        raise AquaRatAuditError("prior audit has no candidate-pair list")
    excluded_ids: set[str] = set()
    for pair in pairs:
        if not isinstance(pair, dict) or pair.get("pair_type") != "train_evaluation_near_duplicate":
            continue
        for side in ("left", "right"):
            endpoint = pair.get(side)
            if isinstance(endpoint, dict) and endpoint.get("split") == "train":
                record_id = endpoint.get("id")
                if not isinstance(record_id, str) or not record_id:
                    raise AquaRatAuditError("prior audit contains an invalid training record reference")
                excluded_ids.add(record_id)

    train_path = source_dir / "train.jsonl"
    train_rows = _load_split(train_path, "train")
    known_ids = {row["id"] for row in train_rows}
    if not excluded_ids.issubset(known_ids):
        raise AquaRatAuditError("prior audit references training IDs absent from current split")
    retained = [row for row in train_rows if row["id"] not in excluded_ids]
    if not retained:
        raise AquaRatAuditError("near-duplicate exclusions would remove the entire training split")

    excluded = [
        {"id": row["id"], "question_sha256": hashlib.sha256(row["question"].encode("utf-8")).hexdigest(),
         "reason": "cross_split_near_duplicate_pending_manual_adjudication"}
        for row in train_rows if row["id"] in excluded_ids
    ]
    sidecar = source_dir / "training-near-duplicate-exclusions.json"
    sidecar_tmp = sidecar.with_suffix(sidecar.suffix + ".tmp")
    sidecar_tmp.write_text(json.dumps({
        "schema_version": "aurions.aqua-rat-training-exclusions.v1",
        "source_audit_sha256": hashlib.sha256(audit_input.read_bytes()).hexdigest(),
        "excluded_count": len(excluded),
        "excluded_records": excluded,
        "evaluation_splits_modified": False,
    }, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    sidecar_tmp.replace(sidecar)

    train_tmp = train_path.with_suffix(train_path.suffix + ".tmp")
    train_tmp.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in retained),
        encoding="utf-8",
    )
    train_tmp.replace(train_path)
    return len(excluded)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--exclude-training-near-duplicates", action="store_true")
    parser.add_argument("--audit-input", type=Path)
    args = parser.parse_args(argv)
    try:
        excluded_count = 0
        if args.exclude_training_near_duplicates:
            if args.audit_input is None:
                raise AquaRatAuditError("--audit-input is required with training exclusion")
            excluded_count = exclude_training_near_duplicates(args.source_dir, args.audit_input)
        result = audit_aqua_rat(args.source_dir, args.output, threshold=args.threshold)
    except (AquaRatAuditError, OSError) as error:
        print(f"AQuA-RAT quality audit failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "record_count": result["record_count"],
        "candidate_pair_count": result["candidate_pair_count"],
        "candidate_pair_counts_by_type": result["candidate_pair_counts_by_type"],
        "review_state": result["review_state"],
        "training_near_duplicate_excluded_count": excluded_count,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
