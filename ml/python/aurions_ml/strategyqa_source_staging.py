"""Stage StrategyQA question/answer/decomposition fields under a strict field allowlist.

Wikipedia-derived fact text and potentially third-party metadata are excluded.
The upstream train/dev split is preserved; dev is frozen evaluation-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXPECTED_COMMIT = "1ba1e97452e189569357876f2854b01357ffbe37"
MAX_FILE_BYTES = 16 * 1024 * 1024
ALLOWED_FIELDS = ("qid", "question", "answer", "decomposition")
EXCLUDED_FIELDS = ("facts", "term", "description", "evidence")


class StrategyQAStagingError(RuntimeError):
    """StrategyQA source files failed the field-allowlist staging checks."""


def _load_array(path: Path, split: str) -> tuple[bytes, list[dict[str, Any]]]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise StrategyQAStagingError(f"cannot read {split} source file: {error}") from error
    if len(raw) > MAX_FILE_BYTES:
        raise StrategyQAStagingError(f"{split} source file exceeds 16 MiB limit")
    try:
        rows = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise StrategyQAStagingError(f"{split} source is not valid UTF-8 JSON") from error
    if not isinstance(rows, list) or not rows:
        raise StrategyQAStagingError(f"{split} source must be a non-empty JSON array")
    if not all(isinstance(row, dict) for row in rows):
        raise StrategyQAStagingError(f"{split} source contains a non-object record")
    return raw, rows


def _project_rows(rows: list[dict[str, Any]], split: str) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    candidates = []
    seen_qids = set()
    excluded_counts = {field: 0 for field in EXCLUDED_FIELDS}
    excluded_short_decomposition = 0
    excluded_invalid_decomposition = 0
    decomposition_steps = 0
    true_answers = 0
    false_answers = 0
    for index, row in enumerate(rows, start=1):
        qid = row.get("qid")
        question = row.get("question")
        answer = row.get("answer")
        decomposition = row.get("decomposition")
        if not isinstance(qid, str) or not qid.strip():
            raise StrategyQAStagingError(f"{split} record {index} has an invalid qid")
        if qid in seen_qids:
            raise StrategyQAStagingError(f"{split} contains duplicate qid {qid}")
        seen_qids.add(qid)
        if not isinstance(question, str) or not question.strip():
            raise StrategyQAStagingError(f"{split} record {index} has an empty question")
        if not isinstance(answer, bool):
            raise StrategyQAStagingError(f"{split} record {index} answer must be boolean")
        for field in EXCLUDED_FIELDS:
            if field in row:
                excluded_counts[field] += 1
        if not isinstance(decomposition, list) or len(decomposition) < 2:
            excluded_short_decomposition += 1
            continue
        if not all(isinstance(step, str) and step.strip() for step in decomposition):
            excluded_invalid_decomposition += 1
            continue
        candidates.append({
            "qid": qid,
            "question": question,
            "answer": answer,
            "decomposition": decomposition,
            "_normalized_question": " ".join(question.casefold().split()),
        })

    groups: dict[str, list[dict[str, Any]]] = {}
    for row in candidates:
        groups.setdefault(row["_normalized_question"], []).append(row)
    projected = []
    duplicate_review = []
    exact_duplicate_removed = 0
    conflicting_duplicate_excluded = 0
    for normalized, group in groups.items():
        if len(group) == 1:
            row = group[0]
            projected.append({key: value for key, value in row.items() if not key.startswith("_")})
            continue
        signatures = {
            json.dumps([row["answer"], row["decomposition"]], ensure_ascii=False, sort_keys=True)
            for row in group
        }
        if len(signatures) == 1:
            exact_duplicate_removed += len(group) - 1
            row = group[0]
            projected.append({key: value for key, value in row.items() if not key.startswith("_")})
            status = "exact_duplicate_deduplicated_keep_first"
        else:
            conflicting_duplicate_excluded += len(group)
            status = "conflicting_duplicate_group_excluded_all"
        duplicate_review.append({
            "split": split,
            "normalized_question": normalized,
            "status": status,
            "records": [
                {key: value for key, value in row.items() if not key.startswith("_")}
                for row in group
            ],
        })

    if not projected:
        raise StrategyQAStagingError(f"{split} has no records after multi-step and duplicate filtering")
    decomposition_steps = sum(len(row["decomposition"]) for row in projected)
    true_answers = sum(int(row["answer"]) for row in projected)
    false_answers = len(projected) - true_answers
    return projected, {
        "raw_record_count": len(rows),
        "record_count": len(projected),
        "excluded_short_decomposition_count": excluded_short_decomposition,
        "excluded_invalid_decomposition_count": excluded_invalid_decomposition,
        "excluded_exact_duplicate_count": exact_duplicate_removed,
        "excluded_conflicting_duplicate_record_count": conflicting_duplicate_excluded,
        "duplicate_group_count": len(duplicate_review),
        "excluded_record_count": (
            excluded_short_decomposition
            + excluded_invalid_decomposition
            + exact_duplicate_removed
            + conflicting_duplicate_excluded
        ),
        "unique_qid_count": len(seen_qids),
        "unique_question_count": len(projected),
        "decomposition_step_count": decomposition_steps,
        "mean_decomposition_steps": decomposition_steps / len(projected),
        "true_answer_count": true_answers,
        "false_answer_count": false_answers,
        "excluded_field_record_counts": excluded_counts,
    }, duplicate_review


def stage_strategyqa(source_dir: Path, output_dir: Path, *, commit: str = EXPECTED_COMMIT) -> dict[str, Any]:
    if commit != EXPECTED_COMMIT:
        raise StrategyQAStagingError("source commit does not match the pinned upstream revision")
    try:
        license_bytes = (source_dir / "LICENSE").read_bytes()
        readme_bytes = (source_dir / "README.md").read_bytes()
    except OSError as error:
        raise StrategyQAStagingError(f"missing upstream licence or README: {error}") from error
    if b"MIT License" not in license_bytes or b"Copyright (c) 2021 Elad Segal" not in license_bytes:
        raise StrategyQAStagingError("upstream MIT licence text did not match the reviewed repository")
    readme = readme_bytes.decode("utf-8", errors="strict")
    if "official StrategyQA dataset files" not in readme:
        raise StrategyQAStagingError("upstream README does not identify the official StrategyQA files")

    train_raw, train_source = _load_array(source_dir / "data/strategyqa/train.json", "train")
    dev_raw, dev_source = _load_array(source_dir / "data/strategyqa/dev.json", "dev")
    train, train_metrics, train_duplicates = _project_rows(train_source, "train")
    dev, dev_metrics, dev_duplicates = _project_rows(dev_source, "dev")
    train_qids = {row["qid"] for row in train}
    dev_qids = {row["qid"] for row in dev}
    train_questions = {" ".join(row["question"].casefold().split()) for row in train}
    dev_questions = {" ".join(row["question"].casefold().split()) for row in dev}
    if train_qids & dev_qids:
        raise StrategyQAStagingError("train/dev qid leakage detected")
    if train_questions & dev_questions:
        raise StrategyQAStagingError("train/dev normalized question leakage detected")

    output_dir.mkdir(parents=True, exist_ok=True)
    train_jsonl = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in train).encode("utf-8")
    dev_jsonl = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in dev).encode("utf-8")
    duplicate_report = {"train": train_duplicates, "dev": dev_duplicates}
    duplicate_report_bytes = json.dumps(
        duplicate_report, ensure_ascii=False, sort_keys=True, indent=2
    ).encode("utf-8") + b"\\n"
    for name, data in (
        ("LICENSE", license_bytes),
        ("README.md", readme_bytes),
        ("train-allowed.jsonl", train_jsonl),
        ("dev-allowed.jsonl", dev_jsonl),
        ("duplicate-review.json", duplicate_report_bytes),
    ):
        target = output_dir / name
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(target)

    manifest = {
        "schema_version": "aurions.strategyqa-field-allowlist-staging.v1",
        "staged_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "repository": "https://github.com/eladsegal/strategyqa",
            "commit": commit,
            "license": "MIT",
            "license_url": f"https://github.com/eladsegal/strategyqa/blob/{commit}/LICENSE",
            "license_sha256": hashlib.sha256(license_bytes).hexdigest(),
            "readme_sha256": hashlib.sha256(readme_bytes).hexdigest(),
            "paper_url": "https://arxiv.org/abs/2101.02235",
            "dataset_page": "https://allenai.org/data/strategyqa",
        },
        "field_policy": {
            "retained": list(ALLOWED_FIELDS),
            "excluded": list(EXCLUDED_FIELDS),
            "reason": "facts and associated term/description/evidence fields may include or derive from Wikipedia content under separate terms",
        },
        "splits": {
            "train": {
                **train_metrics,
                "source_file_sha256": hashlib.sha256(train_raw).hexdigest(),
                "staged_jsonl_sha256": hashlib.sha256(train_jsonl).hexdigest(),
                "staged_jsonl_bytes": len(train_jsonl),
                "usage": "training_candidate_only",
            },
            "dev": {
                **dev_metrics,
                "source_file_sha256": hashlib.sha256(dev_raw).hexdigest(),
                "staged_jsonl_sha256": hashlib.sha256(dev_jsonl).hexdigest(),
                "staged_jsonl_bytes": len(dev_jsonl),
                "usage": "frozen_validation_evaluation_only_never_training",
            },
        },
        "duplicates": {
            "train": {
                "duplicate_group_count": train_metrics["duplicate_group_count"],
                "exact_duplicate_removed_count": train_metrics["excluded_exact_duplicate_count"],
                "conflicting_duplicate_excluded_count": train_metrics["excluded_conflicting_duplicate_record_count"],
            },
            "dev": {
                "duplicate_group_count": dev_metrics["duplicate_group_count"],
                "exact_duplicate_removed_count": dev_metrics["excluded_exact_duplicate_count"],
                "conflicting_duplicate_excluded_count": dev_metrics["excluded_conflicting_duplicate_record_count"],
            },
            "review_report_sha256": hashlib.sha256(duplicate_report_bytes).hexdigest(),
        },
        "leakage_checks": {
            "qid_overlap_train_dev": 0,
            "normalized_question_overlap_train_dev": 0,
            "near_duplicate_audit": "pending",
        },
        "quality_checks": {
            "required_fields": "pass",
            "boolean_answer_labels": "pass",
            "minimum_two_decomposition_steps": "non-multi-step/invalid records excluded and counted",
            "exact_duplicate_questions": "deduplicated with first source-order record retained",
            "conflicting_duplicate_questions": "all records in conflicting groups excluded for review",
            "field_allowlist": "pass",
            "semantic_answer_verification": "pending",
            "decomposition_quality_review": "pending",
            "benchmark_contamination_audit": "pending",
        },
        "review_state": {
            "rights_screen": "MIT_repository_candidate_with_Wikipedia_field_exclusions_pending_independent_review",
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
        },
    }
    (output_dir / "staging-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--commit", default=EXPECTED_COMMIT)
    args = parser.parse_args(argv)
    try:
        manifest = stage_strategyqa(args.source_dir, args.output_dir, commit=args.commit)
    except (StrategyQAStagingError, OSError, UnicodeDecodeError) as error:
        print(f"StrategyQA staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "train_records": manifest["splits"]["train"]["record_count"],
        "dev_records": manifest["splits"]["dev"]["record_count"],
        "train_steps": manifest["splits"]["train"]["decomposition_step_count"],
        "dev_steps": manifest["splits"]["dev"]["decomposition_step_count"],
        "excluded_fields": list(EXCLUDED_FIELDS),
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
