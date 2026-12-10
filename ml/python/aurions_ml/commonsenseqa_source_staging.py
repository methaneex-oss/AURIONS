"""Stage CommonsenseQA as a quarantined candidate; never create training authorization."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXPECTED_HF_REVISION = "94630fe30dad47192a8546eb75f094926d47e155"
EXPECTED_HF_METADATA_REVISION = "d90214517943631510b39b7d2503b7ea93ec09c2"
MAX_SPLIT_BYTES = 16 * 1024 * 1024
SPLITS = {
    "train": {
        "filename": "train_rand_split.jsonl",
        "url": "https://s3.amazonaws.com/commensenseqa/train_rand_split.jsonl",
        "bytes": 3_785_890,
        "sha256": "58ffa3c8472410e24b8c43f423d89c8a003d8284698a6ed7874355dedd09a2fb",
        "expected_rows": 9_741,
        "labeled": True,
    },
    "validation": {
        "filename": "dev_rand_split.jsonl",
        "url": "https://s3.amazonaws.com/commensenseqa/dev_rand_split.jsonl",
        "bytes": 471_653,
        "sha256": "3210497fdaae614ac085d9eb873dd7f4d49b6f965a93adadc803e1229fd8a02a",
        "expected_rows": 1_221,
        "labeled": True,
    },
    "test": {
        "filename": "test_rand_split_no_answers.jsonl",
        "url": "https://s3.amazonaws.com/commensenseqa/test_rand_split_no_answers.jsonl",
        "bytes": 423_148,
        "sha256": "b426896d71a9cd064cf01cfaf6e920817c51701ef66028883ac1af2e73ad5f29",
        "expected_rows": 1_140,
        "labeled": False,
    },
}
EXPECTED_LABELS = ("A", "B", "C", "D", "E")
EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?1[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}(?!\w)")
SSN_RE = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")


class CommonsenseQAStagingError(RuntimeError):
    """CommonsenseQA source failed candidate-staging validation."""


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CommonsenseQAStagingError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_jsonl(path: Path, split: str, expected: dict[str, Any]) -> tuple[bytes, list[dict[str, Any]]]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise CommonsenseQAStagingError(f"cannot read {split}: {error}") from error
    if len(raw) != expected["bytes"] or len(raw) > MAX_SPLIT_BYTES:
        raise CommonsenseQAStagingError(f"{split} byte size differs from pinned source metadata")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected["sha256"]:
        raise CommonsenseQAStagingError(f"{split} SHA-256 differs from pinned source metadata")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CommonsenseQAStagingError(f"{split} is not UTF-8") from error

    rows = []
    seen_ids = set()
    seen_questions = set()
    duplicate_question_ids = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            raise CommonsenseQAStagingError(f"{split} contains blank line {line_number}")
        try:
            row = json.loads(line, object_pairs_hook=_reject_duplicate_keys)
        except (json.JSONDecodeError, CommonsenseQAStagingError) as error:
            raise CommonsenseQAStagingError(f"{split} line {line_number}: {error}") from error
        if not isinstance(row, dict):
            raise CommonsenseQAStagingError(f"{split} line {line_number} is not an object")
        required = {"id", "question"}
        allowed = required | ({"answerKey"} if expected["labeled"] else set())
        if set(row) != allowed:
            raise CommonsenseQAStagingError(
                f"{split} line {line_number} has unexpected/missing fields: {sorted(set(row) ^ allowed)}"
            )
        record_id = row["id"]
        question_payload = row["question"]
        if not isinstance(record_id, str) or not record_id.strip() or record_id in seen_ids:
            raise CommonsenseQAStagingError(f"{split} line {line_number} has missing/duplicate id")
        if not isinstance(question_payload, dict) or set(question_payload) != {"stem", "question_concept", "choices"}:
            raise CommonsenseQAStagingError(f"{split} line {line_number} has invalid nested question object")
        question = question_payload["stem"]
        concept = question_payload["question_concept"]
        raw_choices = question_payload["choices"]
        if not isinstance(question, str) or not question.strip() or len(question) > 10_000:
            raise CommonsenseQAStagingError(f"{split} line {line_number} has invalid question stem")
        if not isinstance(concept, str) or not concept.strip():
            raise CommonsenseQAStagingError(f"{split} line {line_number} has invalid question_concept")
        if not isinstance(raw_choices, list) or len(raw_choices) != 5:
            raise CommonsenseQAStagingError(f"{split} line {line_number} must contain five choices")
        if not all(isinstance(choice, dict) and set(choice) == {"label", "text"} for choice in raw_choices):
            raise CommonsenseQAStagingError(f"{split} line {line_number} has invalid choice record")
        labels = [choice["label"] for choice in raw_choices]
        texts = [choice["text"] for choice in raw_choices]
        if (tuple(labels) != EXPECTED_LABELS or
                not all(isinstance(item, str) and item.strip() for item in texts)):
            raise CommonsenseQAStagingError(f"{split} line {line_number} must contain five ordered A-E choices")
        if expected["labeled"]:
            if row["answerKey"] not in EXPECTED_LABELS:
                raise CommonsenseQAStagingError(f"{split} line {line_number} has invalid answerKey")
        elif "answerKey" in row:
            raise CommonsenseQAStagingError(f"{split} blind test must not contain answerKey")
        normalized_row = {
            "id": record_id,
            "question": question,
            "question_concept": concept,
            "choices": {"label": labels, "text": texts},
        }
        if expected["labeled"]:
            normalized_row["answerKey"] = row["answerKey"]
        normalized = " ".join(question.casefold().split())
        if normalized in seen_questions:
            duplicate_question_ids.append(record_id)
        seen_ids.add(record_id)
        seen_questions.add(normalized)
        rows.append(normalized_row)
    if len(rows) != expected["expected_rows"]:
        raise CommonsenseQAStagingError(f"{split} record count differs from pinned metadata")
    return raw, rows, duplicate_question_ids


def _privacy_flags(row: dict[str, Any]) -> list[str]:
    fields = [row["question"], row["question_concept"], *row["choices"]["text"]]
    joined = "\n".join(fields)
    flags = []
    if EMAIL_RE.search(joined):
        flags.append("email_pattern")
    if PHONE_RE.search(joined):
        flags.append("phone_pattern")
    if SSN_RE.search(joined):
        flags.append("ssn_pattern")
    return flags


def stage_commonsenseqa(source_dir: Path, output_dir: Path, *, revision: str = EXPECTED_HF_REVISION) -> dict[str, Any]:
    if revision != EXPECTED_HF_REVISION:
        raise CommonsenseQAStagingError("Hugging Face dataset revision differs from pinned revision")
    readme_path = source_dir / "README.md"
    infos_path = source_dir / "dataset_infos.json"
    try:
        readme_bytes = readme_path.read_bytes()
        infos_bytes = infos_path.read_bytes()
        readme = readme_bytes.decode("utf-8")
        infos = json.loads(infos_bytes.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, CommonsenseQAStagingError) as error:
        raise CommonsenseQAStagingError(f"cannot verify pinned dataset card/metadata: {error}") from error
    if not re.search(r"(?i)\bMIT(?: License)?\b", readme):
        raise CommonsenseQAStagingError("pinned dataset card does not identify the MIT license")
    if "https://github.com/jonathanherzig/commonsenseqa/issues/5" not in readme:
        raise CommonsenseQAStagingError("pinned dataset card no longer points to the maintainer licensing clarification")
    default = infos.get("default") if isinstance(infos, dict) else None
    if not isinstance(default, dict):
        raise CommonsenseQAStagingError("pinned dataset_infos.json has no default configuration")
    if default.get("download_checksums", {}).get(SPLITS["train"]["url"], {}).get("checksum") != SPLITS["train"]["sha256"]:
        raise CommonsenseQAStagingError("pinned metadata train checksum differs from reviewed source")
    for split_name, spec in SPLITS.items():
        path = source_dir / spec["filename"]
        if not path.is_file():
            raise CommonsenseQAStagingError(f"missing downloaded source file for {split_name}")

    split_rows: dict[str, list[dict[str, Any]]] = {}
    split_metrics: dict[str, dict[str, Any]] = {}
    rejected_privacy: list[dict[str, str]] = []
    duplicate_question_ids: dict[str, list[str]] = {}
    for split_name, spec in SPLITS.items():
        raw, rows, duplicate_ids = _read_jsonl(source_dir / spec["filename"], split_name, spec)
        duplicate_question_ids[split_name] = duplicate_ids
        clean_rows = []
        for row in rows:
            flags = _privacy_flags(row)
            if flags:
                rejected_privacy.append({
                    "split": split_name,
                    "record_id": row["id"],
                    "reason_codes": ",".join(flags),
                    "question_sha256": hashlib.sha256(row["question"].encode("utf-8")).hexdigest(),
                })
            else:
                clean_rows.append(row)
        if split_name == "test" and len(clean_rows) != len(rows):
            raise CommonsenseQAStagingError("blind test contains privacy-pattern flags; refusing to alter held-out benchmark")
        split_rows[split_name] = clean_rows
        split_metrics[split_name] = {
            "upstream_filename": spec["filename"],
            "upstream_url": spec["url"],
            "upstream_bytes": len(raw),
            "upstream_sha256": hashlib.sha256(raw).hexdigest(),
            "upstream_record_count": len(rows),
            "candidate_record_count": len(clean_rows),
            "privacy_pattern_rejected_count": len(rows) - len(clean_rows),
            "duplicate_normalized_question_count": len(duplicate_ids),
            "usage": {
                "train": "training_candidate_only",
                "validation": "validation_and_model_selection_only",
                "test": "blind_held_out_never_training_or_model_selection",
            }[split_name],
        }

    # Keep evaluation splits intact. Remove any exact question seen in validation/test
    # from the training candidate, then deduplicate train by question and full target.
    evaluation_questions = {
        " ".join(row["question"].casefold().split())
        for split_name in ("validation", "test")
        for row in split_rows[split_name]
    }
    train_overlap_ids = []
    train_groups: dict[str, list[dict[str, Any]]] = {}
    for row in split_rows["train"]:
        normalized = " ".join(row["question"].casefold().split())
        if normalized in evaluation_questions:
            train_overlap_ids.append(row["id"])
            continue
        train_groups.setdefault(normalized, []).append(row)

    train_deduplicated = []
    train_exact_duplicates_removed = 0
    train_conflicting_duplicate_ids = []
    for normalized, group in train_groups.items():
        signatures = {
            json.dumps(
                [row["question_concept"], row["choices"], row.get("answerKey")],
                ensure_ascii=False, sort_keys=True,
            )
            for row in group
        }
        if len(signatures) == 1:
            train_deduplicated.append(group[0])
            train_exact_duplicates_removed += len(group) - 1
        else:
            train_conflicting_duplicate_ids.extend(row["id"] for row in group)
    split_rows["train"] = train_deduplicated
    split_metrics["train"]["candidate_record_count"] = len(train_deduplicated)
    split_metrics["train"]["train_eval_overlap_removed_count"] = len(train_overlap_ids)
    split_metrics["train"]["exact_duplicate_removed_count"] = train_exact_duplicates_removed
    split_metrics["train"]["conflicting_duplicate_group_record_excluded_count"] = len(train_conflicting_duplicate_ids)
    if not split_rows["train"]:
        raise CommonsenseQAStagingError("no training candidates remain after duplicate/leakage controls")

    duplicate_rejections = {
        "train_evaluation_overlap_ids": train_overlap_ids,
        "train_conflicting_duplicate_ids": train_conflicting_duplicate_ids,
        "train_duplicate_question_record_ids": duplicate_question_ids.get("train", []),
    }
    all_ids: dict[str, str] = {}
    for split_name, rows in split_rows.items():
        for row in rows:
            if row["id"] in all_ids:
                raise CommonsenseQAStagingError(
                    f"record id overlap between {all_ids[row['id']]} and {split_name}"
                )
            all_ids[row["id"]] = split_name
    validation_questions = {
        " ".join(row["question"].casefold().split()) for row in split_rows["validation"]
    }
    test_questions = {
        " ".join(row["question"].casefold().split()) for row in split_rows["test"]
    }
    validation_test_overlap_count = len(validation_questions & test_questions)

    output_dir.mkdir(parents=True, exist_ok=True)
    for split_name, rows in split_rows.items():
        target = output_dir / f"{split_name}.jsonl"
        temp = target.with_suffix(".jsonl.tmp")
        temp.write_text(
            "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
            encoding="utf-8",
        )
        temp.replace(target)
    rejected_path = output_dir / "privacy-rejections.json"
    rejected_path.write_text(json.dumps(rejected_privacy, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    duplicate_path = output_dir / "duplicate-rejections.json"
    duplicate_path.write_text(json.dumps(duplicate_rejections, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    for filename, raw in (("README.md", readme_bytes), ("dataset_infos.json", infos_bytes)):
        (output_dir / filename).write_bytes(raw)

    output_digests = {}
    for split_name in SPLITS:
        path = output_dir / f"{split_name}.jsonl"
        output_digests[split_name] = {
            "candidate_bytes": path.stat().st_size,
            "candidate_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        split_metrics[split_name].update(output_digests[split_name])

    manifest = {
        "schema_version": "aurions.commonsenseqa-source-staging.v1",
        "staged_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "dataset": "tau/commonsense_qa",
            "revision": revision,
            "metadata_revision": EXPECTED_HF_METADATA_REVISION,
            "homepage": "https://www.tau-nlp.org/commonsenseqa",
            "original_repository": "https://github.com/jonathanherzig/commonsenseqa",
            "paper": "https://arxiv.org/abs/1811.00937",
            "license": "MIT",
            "license_evidence": [
                "https://huggingface.co/datasets/tau/commonsense_qa",
                "https://github.com/jonathanherzig/commonsenseqa/issues/5#issuecomment-694699706",
            ],
            "dataset_card_sha256": hashlib.sha256(readme_bytes).hexdigest(),
            "dataset_metadata_sha256": hashlib.sha256(infos_bytes).hexdigest(),
        },
        "splits": split_metrics,
        "privacy_screen": {
            "patterns": ["email", "US_phone", "US_SSN"],
            "rejected_count": len(rejected_privacy),
            "rejection_sidecar_contains_only_ids_reason_codes_and_question_digests": True,
        },
        "leakage_checks": {
            "cross_split_exact_id_overlap": 0,
            "train_evaluation_exact_question_overlap_remaining": 0,
            "train_evaluation_overlap_removed_count": len(train_overlap_ids),
            "train_exact_duplicate_rows_removed_count": train_exact_duplicates_removed,
            "train_conflicting_duplicate_rows_excluded_count": len(train_conflicting_duplicate_ids),
            "validation_test_exact_question_overlap_count": validation_test_overlap_count,
            "near_duplicate_screen": "pending_independent_quality_audit",
            "benchmark_contamination": "pending",
        },
        "quality_checks": {
            "schema_and_choice_integrity": "pass",
            "answer_key_membership": "pass",
            "training_exact_duplicates": "deduplicated; conflicting targets excluded",
            "evaluation_split_preservation": "validation/test records retained unchanged except canonical field projection",
            "semantic_answer_verification": "pending",
            "ambiguity_review": "pending",
            "crowd_annotation_quality_review": "pending",
        },
        "review_state": {
            "rights_screen": "MIT_dataset_card_and_original_maintainer_statement_candidate_pending_independent_review",
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
        },
    }
    manifest_path = output_dir / "staging-manifest.json"
    temp_manifest = manifest_path.with_suffix(".json.tmp")
    temp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temp_manifest.replace(manifest_path)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--revision", default=EXPECTED_HF_REVISION)
    args = parser.parse_args(argv)
    try:
        manifest = stage_commonsenseqa(args.source_dir, args.output_dir, revision=args.revision)
    except (CommonsenseQAStagingError, OSError) as error:
        print(f"CommonsenseQA staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "splits": {name: {
            "records": data["candidate_record_count"],
            "sha256": data["candidate_sha256"],
            "usage": data["usage"],
        } for name, data in manifest["splits"].items()},
        "privacy_rejected": manifest["privacy_screen"]["rejected_count"],
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
