"""Report lexical near-duplicate candidates without silently deleting source records."""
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
MAX_POSTINGS = 100


class CommonsenseQAAuditError(RuntimeError):
    """Staged CommonsenseQA files failed quality-audit input checks."""


def _load_split(path: Path, split: str) -> list[dict[str, Any]]:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise CommonsenseQAAuditError(f"cannot read {split} split: {error}") from error
    rows = []
    ids = set()
    for line_number, line in enumerate(raw.splitlines(), start=1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise CommonsenseQAAuditError(f"{split} line {line_number} is invalid JSON") from error
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("question"), str):
            raise CommonsenseQAAuditError(f"{split} line {line_number} has invalid record shape")
        if row["id"] in ids:
            raise CommonsenseQAAuditError(f"{split} contains duplicate id {row['id']}")
        ids.add(row["id"])
        rows.append(row)
    if not rows:
        raise CommonsenseQAAuditError(f"{split} split is empty")
    return rows


def _shingles(question: str) -> set[str]:
    tokens = TOKEN_RE.findall(question.casefold())
    if len(tokens) < 3:
        return set(tokens)
    return {" ".join(tokens[index:index + 3]) for index in range(len(tokens) - 2)}


def audit_commonsenseqa(source_dir: Path, output_path: Path, *, threshold: float = DEFAULT_THRESHOLD) -> dict[str, Any]:
    if not 0.5 <= threshold <= 1.0:
        raise CommonsenseQAAuditError("threshold must be between 0.5 and 1.0")
    records = []
    input_digests = {}
    for split in ("train", "validation", "test"):
        split_path = source_dir / f"{split}.jsonl"
        input_digests[split] = hashlib.sha256(split_path.read_bytes()).hexdigest()
        for row in _load_split(split_path, split):
            shingles = _shingles(row["question"])
            if not shingles:
                raise CommonsenseQAAuditError(f"record {row['id']} has no lexical shingles")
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

    candidate_pairs: set[tuple[int, int]] = set()
    for indices in postings.values():
        if len(indices) > MAX_POSTINGS:
            continue
        for offset, left in enumerate(indices):
            for right in indices[offset + 1:]:
                candidate_pairs.add((left, right))

    candidates = []
    for left_index, right_index in candidate_pairs:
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
        "schema_version": "aurions.commonsenseqa-near-duplicate-audit.v1",
        "threshold": threshold,
        "method": "token 3-shingle Jaccard; candidate generation ignores shingles with document frequency above 100",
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


def exclude_training_near_duplicates(source_dir: Path, audit_path: Path) -> int:
    try:
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CommonsenseQAAuditError(f"cannot read initial near-duplicate audit: {error}") from error
    if audit.get("schema_version") != "aurions.commonsenseqa-near-duplicate-audit.v1":
        raise CommonsenseQAAuditError("initial audit schema version is unsupported")
    excluded: dict[str, dict[str, Any]] = {}
    for pair in audit.get("candidate_pairs", []):
        if pair.get("pair_type") not in ("train_evaluation_near_duplicate", "within_split_near_duplicate"):
            continue
        for side in ("left", "right"):
            record = pair.get(side, {})
            if record.get("split") == "train":
                excluded[record["id"]] = {
                    "record_id": record["id"],
                    "question_sha256": record.get("question_sha256"),
                    "pair_type": pair["pair_type"],
                    "similarity": pair.get("shingle_jaccard"),
                    "paired_split": pair.get("right" if side == "left" else "left", {}).get("split"),
                    "paired_record_id": pair.get("right" if side == "left" else "left", {}).get("id"),
                }
    train_path = source_dir / "train.jsonl"
    expected_digests = audit.get("input_sha256")
    if not isinstance(expected_digests, dict) or set(expected_digests) != {"train", "validation", "test"}:
        raise CommonsenseQAAuditError("initial audit does not contain all input split digests")
    for split in ("train", "validation", "test"):
        current_path = source_dir / f"{split}.jsonl"
        current_digest = hashlib.sha256(current_path.read_bytes()).hexdigest()
        if current_digest != expected_digests[split]:
            raise CommonsenseQAAuditError(f"stale near-duplicate audit split digest mismatch for {split}")
    rows = _load_split(train_path, "train")
    rows_by_id = {row["id"]: row for row in rows}
    for record_id, evidence in excluded.items():
        current = rows_by_id.get(record_id)
        if current is None:
            raise CommonsenseQAAuditError(f"stale near-duplicate audit references missing train record {record_id}")
        current_digest = hashlib.sha256(current["question"].encode("utf-8")).hexdigest()
        if current_digest != evidence["question_sha256"]:
            raise CommonsenseQAAuditError(f"stale near-duplicate audit question digest mismatch for {record_id}")
    retained = [row for row in rows if row["id"] not in excluded]
    if not retained:
        raise CommonsenseQAAuditError("near-duplicate exclusion would remove every training record")
    removed_count = len(rows) - len(retained)
    if removed_count == 0:
        return 0
    temp = train_path.with_suffix(".jsonl.tmp")
    temp.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in retained),
        encoding="utf-8",
    )
    temp.replace(train_path)
    sidecar = source_dir / "near-duplicate-rejections.json"
    sidecar.write_text(
        json.dumps(sorted(excluded.values(), key=lambda item: item["record_id"]), sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    manifest_path = source_dir / "staging-manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CommonsenseQAAuditError(f"cannot update candidate manifest: {error}") from error
    raw = train_path.read_bytes()
    train_metrics = manifest["splits"]["train"]
    train_metrics["candidate_record_count"] = len(retained)
    train_metrics["candidate_bytes"] = len(raw)
    train_metrics["candidate_sha256"] = hashlib.sha256(raw).hexdigest()
    train_metrics["near_duplicate_excluded_count"] = removed_count
    manifest["leakage_checks"]["training_near_duplicate_excluded_count"] = removed_count
    manifest["leakage_checks"]["near_duplicate_screen"] = (
        "automated lexical screen complete; final candidate pair count zero; independent semantic adjudication pending"
    )
    manifest["quality_checks"]["near_duplicate_screen"] = (
        "lexical near-duplicate training records excluded; independent semantic adjudication pending"
    )
    temp_manifest = manifest_path.with_suffix(".json.tmp")
    temp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temp_manifest.replace(manifest_path)
    return removed_count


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
                raise CommonsenseQAAuditError("--audit-input is required with training exclusion")
            excluded_count = exclude_training_near_duplicates(args.source_dir, args.audit_input)
        result = audit_commonsenseqa(args.source_dir, args.output, threshold=args.threshold)
    except (CommonsenseQAAuditError, OSError) as error:
        print(f"CommonsenseQA quality audit failed: {error}", file=sys.stderr)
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
