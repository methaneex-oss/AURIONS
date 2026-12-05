"""Stage StrategyQA question/answer/decomposition fields under a strict field allowlist.

Wikipedia-derived fact text and potentially third-party metadata are excluded.
The upstream train/dev split is preserved; dev is frozen evaluation-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXPECTED_COMMIT = "1ba1e97452e189569357876f2854b01357ffbe37"
EXPECTED_TEST_ARCHIVE_SHA256 = "4911d85eb6721a93bed7645419df77e721808b32b9785dee14ad80e6249e0a90"
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
ALLOWED_FIELDS = ("qid", "question", "answer", "decomposition")
EXCLUDED_FIELDS = ("facts", "term", "description", "evidence")


class StrategyQAStagingError(RuntimeError):
    """StrategyQA source files failed the field-allowlist staging checks."""


def _reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise StrategyQAStagingError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _parse_array_bytes(raw: bytes, split: str) -> list[dict[str, Any]]:
    if len(raw) > MAX_FILE_BYTES:
        raise StrategyQAStagingError(f"{split} source file exceeds 16 MiB limit")
    try:
        rows = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_json_keys)
    except StrategyQAStagingError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise StrategyQAStagingError(f"{split} source is not valid UTF-8 JSON") from error
    if not isinstance(rows, list) or not rows:
        raise StrategyQAStagingError(f"{split} source must be a non-empty JSON array")
    if not all(isinstance(row, dict) for row in rows):
        raise StrategyQAStagingError(f"{split} source contains a non-object record")
    return rows


def _load_array(path: Path, split: str) -> tuple[bytes, list[dict[str, Any]]]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise StrategyQAStagingError(f"cannot read {split} source file: {error}") from error
    return raw, _parse_array_bytes(raw, split)


def _extract_official_test_archive(path: Path) -> tuple[bytes, str, list[dict[str, Any]], str]:
    try:
        if path.stat().st_size > MAX_ARCHIVE_BYTES:
            raise StrategyQAStagingError("official test archive exceeds 64 MiB limit")
        archive_digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                archive_digest.update(chunk)
        with zipfile.ZipFile(path) as archive:
            members = [
                name for name in archive.namelist()
                if name.rsplit("/", 1)[-1] == "strategyqa_test.json"
            ]
            if len(members) != 1:
                raise StrategyQAStagingError(
                    f"official archive must contain exactly one strategyqa_test.json; found {len(members)}"
                )
            info = archive.getinfo(members[0])
            if info.file_size > MAX_FILE_BYTES:
                raise StrategyQAStagingError("official test member exceeds 16 MiB limit")
            raw = archive.read(members[0])
    except (OSError, zipfile.BadZipFile) as error:
        raise StrategyQAStagingError(f"cannot read official StrategyQA test archive: {error}") from error
    actual_archive_sha256 = archive_digest.hexdigest()
    if actual_archive_sha256 != EXPECTED_TEST_ARCHIVE_SHA256:
        raise StrategyQAStagingError("official StrategyQA test archive digest differs from the pinned reviewed archive")
    rows = _parse_array_bytes(raw, "official test")
    return raw, members[0], rows, archive_digest.hexdigest()


def _project_rows(
    rows: list[dict[str, Any]],
    split: str,
    *,
    allow_unlabeled: bool = False,
    require_multistep: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    candidates = []
    seen_qids = set()
    excluded_counts = {field: 0 for field in EXCLUDED_FIELDS}
    excluded_short_decomposition = 0
    excluded_invalid_decomposition = 0
    decomposition_steps = 0
    true_answers = 0
    false_answers = 0
    for index, row in enumerate(rows, start=1):
        unknown_fields = set(row) - set(ALLOWED_FIELDS) - set(EXCLUDED_FIELDS)
        if unknown_fields:
            raise StrategyQAStagingError(
                f"{split} record {index} has unreviewed source fields: {', '.join(sorted(unknown_fields))}"
            )
        qid = row.get("qid")
        question = row.get("question")
        answer = row.get("answer")
        decomposition = row.get("decomposition")
        if allow_unlabeled and decomposition not in (None, []):
            raise StrategyQAStagingError(
                f"{split} record {index} must not contain a decomposition in the blind held-out split"
            )
        if allow_unlabeled:
            decomposition = []
        if not isinstance(qid, str) or not qid.strip():
            raise StrategyQAStagingError(f"{split} record {index} has an invalid qid")
        if qid in seen_qids:
            raise StrategyQAStagingError(f"{split} contains duplicate qid {qid}")
        seen_qids.add(qid)
        if not isinstance(question, str) or not question.strip():
            raise StrategyQAStagingError(f"{split} record {index} has an empty question")
        if allow_unlabeled:
            if answer is not None:
                raise StrategyQAStagingError(
                    f"{split} record {index} must remain unlabeled; answer labels are forbidden"
                )
            normalized_answer = None
        elif isinstance(answer, bool):
            normalized_answer = answer
        else:
            raise StrategyQAStagingError(
                f"{split} record {index} answer must be boolean"
                + (f" or null/yes/no for unlabeled evaluation, got {answer!r}" if allow_unlabeled else "")
            )
        for field in EXCLUDED_FIELDS:
            if field in row:
                excluded_counts[field] += 1
        if not isinstance(decomposition, list) or len(decomposition) < 2:
            if require_multistep:
                excluded_short_decomposition += 1
                continue
            decomposition = []
        elif not all(isinstance(step, str) and step.strip() for step in decomposition):
            if require_multistep:
                excluded_invalid_decomposition += 1
                continue
            excluded_invalid_decomposition += 1
            decomposition = []
        candidates.append({
            "qid": qid,
            "question": question,
            "answer": normalized_answer,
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
            "normalized_question_sha256": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
            "status": status,
            "record_ids": [row["qid"] for row in group],
            "record_count": len(group),
        })

    if not projected:
        raise StrategyQAStagingError(f"{split} has no records after multi-step and duplicate filtering")
    decomposition_steps = sum(len(row["decomposition"]) for row in projected)
    true_answers = sum(row["answer"] is True for row in projected)
    false_answers = sum(row["answer"] is False for row in projected)
    unlabeled_answers = sum(row["answer"] is None for row in projected)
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
        "unlabeled_answer_count": unlabeled_answers,
        "decomposition_missing_or_omitted_count": sum(not row["decomposition"] for row in projected),
        "excluded_field_record_counts": excluded_counts,
    }, duplicate_review


def stage_strategyqa(
    source_dir: Path,
    output_dir: Path,
    *,
    commit: str = EXPECTED_COMMIT,
    test_archive: Path | None = None,
) -> dict[str, Any]:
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
    test_raw = None
    test_member = None
    test_archive_sha256 = None
    test = None
    test_metrics = None
    test_duplicates = []
    if test_archive is not None:
        test_raw, test_member, test_source, test_archive_sha256 = _extract_official_test_archive(test_archive)
        test, test_metrics, test_duplicates = _project_rows(
            test_source, "test", allow_unlabeled=True, require_multistep=False
        )

    split_records = {"train": train, "dev": dev}
    if test is not None:
        split_records["test"] = test
    split_qids = {}
    split_questions = {}
    for split_name, records in split_records.items():
        split_qids[split_name] = {row["qid"] for row in records}
        split_questions[split_name] = {" ".join(row["question"].casefold().split()) for row in records}
    split_names = list(split_records)
    for index, left_name in enumerate(split_names):
        for right_name in split_names[index + 1:]:
            if split_qids[left_name] & split_qids[right_name]:
                raise StrategyQAStagingError(f"{left_name}/{right_name} qid leakage detected")
            if split_questions[left_name] & split_questions[right_name]:
                raise StrategyQAStagingError(f"{left_name}/{right_name} normalized question leakage detected")

    output_dir.mkdir(parents=True, exist_ok=True)
    train_jsonl = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in train).encode("utf-8")
    dev_jsonl = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in dev).encode("utf-8")
    test_jsonl = (
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in test).encode("utf-8")
        if test is not None else None
    )
    duplicate_report = {"train": train_duplicates, "dev": dev_duplicates, "test": test_duplicates}
    duplicate_report_bytes = json.dumps(
        duplicate_report, ensure_ascii=False, sort_keys=True, indent=2
    ).encode("utf-8") + b"\n"
    for name, data in (
        ("LICENSE", license_bytes),
        ("README.md", readme_bytes),
        ("train-allowed.jsonl", train_jsonl),
        ("dev-allowed.jsonl", dev_jsonl),
        *([("test-allowed.jsonl", test_jsonl)] if test_jsonl is not None else []),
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
            "official_test_archive_url": "https://storage.googleapis.com/ai2i/strategyqa/data/strategyqa_dataset.zip" if test_archive else None,
            "official_test_archive_sha256": test_archive_sha256,
            "official_test_member": test_member,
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
                "usage": "frozen_validation_only_never_training",
            },
            **({
                "test": {
                    **test_metrics,
                    "source_file_sha256": hashlib.sha256(test_raw).hexdigest(),
                    "staged_jsonl_sha256": hashlib.sha256(test_jsonl).hexdigest(),
                    "staged_jsonl_bytes": len(test_jsonl),
                    "usage": "frozen_blind_evaluation_only_never_training",
                }
            } if test is not None else {}),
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
            "test": {
                "duplicate_group_count": test_metrics["duplicate_group_count"],
                "exact_duplicate_removed_count": test_metrics["excluded_exact_duplicate_count"],
                "conflicting_duplicate_excluded_count": test_metrics["excluded_conflicting_duplicate_record_count"],
            } if test is not None else None,
            "review_report_sha256": hashlib.sha256(duplicate_report_bytes).hexdigest(),
        },
        "leakage_checks": {
            "qid_overlap_train_dev": 0,
            "normalized_question_overlap_between_all_staged_splits": 0,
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
            "official_test_gold_labels": "may_be_unavailable; unlabeled items require blind evaluation",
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
    parser.add_argument("--test-archive", type=Path, help="Official ZIP; only strategyqa_test.json is read")
    args = parser.parse_args(argv)
    try:
        manifest = stage_strategyqa(
            args.source_dir, args.output_dir, commit=args.commit, test_archive=args.test_archive
        )
    except (StrategyQAStagingError, OSError, UnicodeDecodeError) as error:
        print(f"StrategyQA staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "train_records": manifest["splits"]["train"]["record_count"],
        "dev_records": manifest["splits"]["dev"]["record_count"],
        "test_records": manifest["splits"].get("test", {}).get("record_count", 0),
        "train_steps": manifest["splits"]["train"]["decomposition_step_count"],
        "dev_steps": manifest["splits"]["dev"]["decomposition_step_count"],
        "excluded_fields": list(EXCLUDED_FIELDS),
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
