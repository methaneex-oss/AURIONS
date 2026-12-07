"""Report lexical near-duplicate candidates in the AQuA-RAT candidate corpus."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

TOKEN_RE = re.compile(r"[a-z0-9]+")
DEFAULT_THRESHOLD = 0.80
MAX_POSTINGS = 50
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


def _shingles(question: str) -> set[str]:
    tokens = TOKEN_RE.findall(question.casefold())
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
        candidates.append({
            "pair_type": pair_type,
            "left": {"split": left["split"], "id": left["id"], "question_sha256": left["question_sha256"]},
            "right": {"split": right["split"], "id": right["id"], "question_sha256": right["question_sha256"]},
            "shingle_jaccard": round(similarity, 6),
        })

    candidates.sort(key=lambda item: (-item["shingle_jaccard"], item["pair_type"], item["left"]["id"], item["right"]["id"]))
    counts = defaultdict(int)
    for candidate in candidates:
        counts[candidate["pair_type"]] += 1
    result = {
        "schema_version": "aurions.aqua-rat-near-duplicate-audit.v1",
        "threshold": threshold,
        "method": "token 3-shingle Jaccard; ignores shingles with document frequency above 50 and requires at least two shared rare shingles; hard cap 2,000,000 candidate pairs",
        "record_count": len(records),
        "input_sha256": input_digests,
        "candidate_pair_count": len(candidates),
        "candidate_pair_counts_by_type": dict(sorted(counts.items())),
        "candidate_pairs": candidates,
        "review_state": "manual_adjudication_pending",
        "admission_effect": "none; this report does not authorize or modify dataset admission",
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp = output_path.with_suffix(output_path.suffix + ".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temp.replace(output_path)
    return result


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
