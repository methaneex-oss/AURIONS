"""Stage AQuA-RAT reasoning data and the SVAMP evaluation-only challenge set.

The two sources retain independent licence/provenance evidence. AQuA-RAT's
official train/dev/test splits are preserved; SVAMP is never used for training.
This module produces only unadmitted candidate JSONL and audit metadata.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Any

from aurions_ml.candidate_corpus import (
    CandidateCorpusError,
    from_aqua_rat,
    from_svamp,
    write_candidate_jsonl,
)
from aurions_ml.corpus_quality import CorpusQualityError, screen_corpus

AQUA_REPOSITORY = "https://github.com/google-deepmind/AQuA"
AQUA_COMMIT = "26b64ed1f22208c6742f47df547dfd65088ec30d"
SVAMP_REPOSITORY = "https://github.com/arkilpatel/SVAMP"
SVAMP_COMMIT = "78e727689e1c1bebfc4be39c446898e8e10b0518"
MAX_AQUA_TRAIN_BYTES = 64 * 1024 * 1024
MAX_AQUA_EVAL_BYTES = 2 * 1024 * 1024
MAX_SVAMP_BYTES = 2 * 1024 * 1024


class ReasoningStagingError(RuntimeError):
    """Reasoning source files failed deterministic staging checks."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReasoningStagingError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _read_jsonl(path: Path, label: str, maximum_bytes: int) -> tuple[bytes, list[dict[str, Any]]]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise ReasoningStagingError(f"cannot read {label}: {error}") from error
    if not raw or len(raw) > maximum_bytes:
        raise ReasoningStagingError(f"{label} is empty or exceeds {maximum_bytes} bytes")
    rows = []
    for line_number, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            raise ReasoningStagingError(f"{label} contains blank line {line_number}")
        try:
            row = json.loads(line.decode("utf-8"), object_pairs_hook=_reject_duplicate_json_keys)
        except (UnicodeDecodeError, json.JSONDecodeError, ReasoningStagingError) as error:
            raise ReasoningStagingError(f"{label} line {line_number} is invalid JSON: {error}") from error
        if not isinstance(row, dict):
            raise ReasoningStagingError(f"{label} line {line_number} is not an object")
        rows.append(row)
    if not rows:
        raise ReasoningStagingError(f"{label} contains no records")
    return raw, rows


def _read_json_array(path: Path, label: str, maximum_bytes: int) -> tuple[bytes, list[dict[str, Any]]]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise ReasoningStagingError(f"cannot read {label}: {error}") from error
    if not raw or len(raw) > maximum_bytes:
        raise ReasoningStagingError(f"{label} is empty or exceeds {maximum_bytes} bytes")
    try:
        rows = json.loads(raw.decode("utf-8"), object_pairs_hook=_reject_duplicate_json_keys)
    except (UnicodeDecodeError, json.JSONDecodeError, ReasoningStagingError) as error:
        raise ReasoningStagingError(f"{label} is invalid JSON: {error}") from error
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise ReasoningStagingError(f"{label} must be a non-empty JSON array of objects")
    return raw, rows


def _normalized(text: str) -> str:
    return " ".join(text.casefold().split())


def _evaluate_arithmetic(node: ast.AST) -> Decimal:
    if isinstance(node, ast.Expression):
        return _evaluate_arithmetic(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _evaluate_arithmetic(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp):
        left = _evaluate_arithmetic(node.left)
        right = _evaluate_arithmetic(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
    raise ValueError("equation contains an unsupported arithmetic operation")


def _verify_svamp_equation(expression: str, answer: Any) -> tuple[bool, str | None]:
    if isinstance(answer, bool) or not isinstance(answer, (int, float)):
        return False, "answer_not_numeric"
    try:
        expected = Decimal(str(answer))
        with localcontext() as context:
            context.prec = 32
            actual = _evaluate_arithmetic(ast.parse(expression, mode="eval"))
        if not actual.is_finite() or not expected.is_finite():
            return False, "non_finite_equation_or_answer"
        tolerance = Decimal("1e-8") * max(Decimal(1), abs(expected))
        if abs(actual - expected) > tolerance:
            return False, "equation_answer_mismatch"
    except (SyntaxError, ValueError, InvalidOperation, ZeroDivisionError, ArithmeticError):
        return False, "invalid_or_unsupported_equation"
    return True, None


def _validate_aqua_row(row: dict[str, Any], label: str, line_number: int) -> None:
    if set(row) != {"question", "options", "rationale", "correct"}:
        raise ReasoningStagingError(f"{label} record {line_number} has an unexpected field set")
    question, rationale, correct, options = (
        row["question"], row["rationale"], row["correct"], row["options"]
    )
    if not isinstance(question, str) or not question.strip():
        raise ReasoningStagingError(f"{label} record {line_number} has no question")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ReasoningStagingError(f"{label} record {line_number} has no rationale")
    if not isinstance(correct, str) or correct not in set("ABCDE"):
        raise ReasoningStagingError(f"{label} record {line_number} has an invalid correct option")
    if not isinstance(options, list) or len(options) != 5:
        raise ReasoningStagingError(f"{label} record {line_number} must have exactly five options")
    labels = []
    values = []
    for option in options:
        if not isinstance(option, str):
            raise ReasoningStagingError(f"{label} record {line_number} option is not a string")
        match = re.match(r"^([A-E])[)\].:-]\s*(.+)$", option.strip())
        if match is None or not match.group(2).strip():
            raise ReasoningStagingError(f"{label} record {line_number} has a malformed option")
        labels.append(match.group(1))
        values.append(match.group(2).strip().casefold())
    if set(labels) != set("ABCDE") or len(set(labels)) != 5:
        raise ReasoningStagingError(f"{label} record {line_number} option labels are not unique A-E")


def _rationale_marker(rationale: str) -> str | None:
    lines = [line.strip() for line in rationale.splitlines() if line.strip()]
    if not lines:
        return None
    terminal = lines[-1]
    patterns = (
        r"(?i)^(?:correct\s+answer|correct\s+option|answer(?:\s+is)?|ans(?:wer)?|my answer is|hence(?:,)?\s+our answer(?:\s+will be)?|so (?:the )?answer is)\s*[-:]*\s*[\(\[]?([A-E])[\)\].]?\s*$",
        r"(?i)^final\s+answer\s*[:\-]?\s*[\(\[]?([A-E])[\)\].]?\s*$",
        r"^\(?([A-E])\)?[.)]?$",
    )
    for pattern in patterns:
        match = re.match(pattern, terminal)
        if match:
            return match.group(1).upper()
    return None

def _validate_aqua_splits(
    split_rows: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, Any]]:
    metrics: dict[str, dict[str, Any]] = {}
    prepared: dict[str, list[tuple[int, dict[str, Any], str]]] = {}
    duplicate_report: dict[str, Any] = {"within_split": [], "cross_split": [], "ocr_artifact_exclusions": [], "rationale_answer_mismatches": []}

    # Validate every raw record before duplicate handling. Exact duplicate rows
    # are collapsed; same-question records with differing labels/options/rationales
    # are excluded as a group and recorded for human review.
    for split, rows in split_rows.items():
        groups: dict[str, list[tuple[int, dict[str, Any]]]] = {}
        ocr_excluded_lines = []
        for index, row in enumerate(rows, start=1):
            if not isinstance(row, dict):
                raise ReasoningStagingError(f"{split} record {index} is not an object")
            _validate_aqua_row(row, split, index)
            question_text = row["question"]
            rationale_text = row["rationale"]
            if "@SS" in question_text or "@CC" in question_text or "@SS" in rationale_text or "@CC" in rationale_text:
                ocr_excluded_lines.append(index)
                continue
            normalized = _normalized(row["question"])
            groups.setdefault(normalized, []).append((index, row))
        if ocr_excluded_lines:
            duplicate_report["ocr_artifact_exclusions"].append({
                "split": split,
                "status": "excluded_known_ocr_control_tokens",
                "source_line_numbers": ocr_excluded_lines,
            })
        prepared[split] = []
        exact_removed = 0
        same_answer_removed = 0
        conflicting_excluded = 0
        rationale_markers = 0
        rationale_mismatches = 0
        rationale_mismatch_excluded = 0
        for normalized, group in groups.items():
            if len(group) == 1:
                selected = group[0]
            else:
                signatures = {
                    json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                    for _, row in group
                }
                answer_values = set()
                for _, row in group:
                    option_values = {}
                    for option in row["options"]:
                        match = re.match(r"^([A-E])[)\].:-]\s*(.+)$", option.strip())
                        option_values[match.group(1)] = _normalized(match.group(2))
                    answer_values.add(option_values[row["correct"]])
                if len(signatures) == 1:
                    selected = group[0]
                    exact_removed += len(group) - 1
                    status = "exact_duplicate_deduplicated_keep_first"
                elif len(answer_values) == 1:
                    selected = group[0]
                    same_answer_removed += len(group) - 1
                    status = "same_correct_answer_deduplicated_keep_first"
                else:
                    conflicting_excluded += len(group)
                    duplicate_report["within_split"].append({
                        "split": split,
                        "question_sha256": _sha256(normalized.encode("utf-8")),
                        "status": "conflicting_correct_answer_group_excluded_all",
                        "source_line_numbers": [line for line, _ in group],
                    })
                    continue
                duplicate_report["within_split"].append({
                    "split": split,
                    "question_sha256": _sha256(normalized.encode("utf-8")),
                    "correct_answer_sha256": _sha256(next(iter(answer_values)).encode("utf-8")),
                    "status": status,
                    "source_line_numbers": [line for line, _ in group],
                })
            line_number, row = selected
            marker = _rationale_marker(row["rationale"])
            if marker is not None:
                rationale_markers += 1
                if marker != row["correct"]:
                    rationale_mismatches += 1
                    rationale_mismatch_excluded += 1
                    duplicate_report["rationale_answer_mismatches"].append({
                        "split": split,
                        "source_line_number": line_number,
                        "record_id": "aqua-rat-" + hashlib.sha256(row["question"].strip().encode("utf-8")).hexdigest()[:24],
                        "source_correct_option": row["correct"],
                        "terminal_rationale_option": marker,
                        "status": "excluded_from_candidate_split_pending_review",
                        "review_required": True,
                    })
                    continue
            prepared[split].append((line_number, row, normalized))
        metrics[split] = {
            "raw_record_count": len(rows),
            "ocr_artifact_excluded_record_count": len(ocr_excluded_lines),
            "record_count_before_cross_split_exclusion": len(prepared[split]),
            "exact_duplicate_removed_count": exact_removed,
            "same_correct_answer_duplicate_removed_count": same_answer_removed,
            "conflicting_duplicate_excluded_record_count": conflicting_excluded,
            "rationale_answer_marker_found_count": rationale_markers,
            "rationale_answer_marker_mismatch_count": rationale_mismatches,
            "rationale_answer_marker_mismatch_excluded_record_count": rationale_mismatch_excluded,
            "rationale_answer_marker_coverage": round(rationale_markers / max(1, len(prepared[split]) + rationale_mismatch_excluded), 6),
            "quality_approval": "pending_independent_review",
        }

    # Never leave an exact question in both training/validation and held-out
    # splits. Exclude every cross-split occurrence, preserve only hashes and
    # source line numbers in the audit, and keep the original source bytes.
    occurrences: dict[str, list[tuple[str, int]]] = {}
    for split, rows in prepared.items():
        for line_number, _row, normalized in rows:
            occurrences.setdefault(normalized, []).append((split, line_number))
    cross_split_excluded: dict[str, set[int]] = {split: set() for split in prepared}
    for normalized, group in occurrences.items():
        splits = sorted({split for split, _ in group})
        if len(splits) > 1:
            for split, line_number in group:
                cross_split_excluded[split].add(line_number)
            duplicate_report["cross_split"].append({
                "question_sha256": _sha256(normalized.encode("utf-8")),
                "splits": splits,
                "source_records": [
                    {"split": split, "source_line_number": line_number}
                    for split, line_number in sorted(group)
                ],
                "status": "all_cross_split_occurrences_excluded",
            })

    converted: dict[str, list[dict[str, Any]]] = {}
    for split, rows in prepared.items():
        excluded_lines = cross_split_excluded[split]
        kept = [row for line_number, row, _ in rows if line_number not in excluded_lines]
        converted[split] = kept
        metrics[split]["cross_split_excluded_record_count"] = len(excluded_lines)
        metrics[split]["record_count"] = len(kept)
        metrics[split]["unique_question_count"] = len(kept)
        if not kept:
            raise ReasoningStagingError(f"AQuA-RAT {split} has no records after duplicate/leakage screening")
    return metrics, converted, duplicate_report

def stage_reasoning_sources(
    *,
    aqua_source_dir: Path,
    svamp_source_dir: Path,
    output_dir: Path,
    aqua_commit: str = AQUA_COMMIT,
    svamp_commit: str = SVAMP_COMMIT,
) -> dict[str, Any]:
    if aqua_commit != AQUA_COMMIT or svamp_commit != SVAMP_COMMIT:
        raise ReasoningStagingError("one or more source commits do not match pinned revisions")
    try:
        aqua_license = (aqua_source_dir / "LICENSE").read_bytes()
        aqua_readme = (aqua_source_dir / "README.md").read_bytes()
        svamp_license = (svamp_source_dir / "LICENSE").read_bytes()
        svamp_readme = (svamp_source_dir / "README.md").read_bytes()
    except OSError as error:
        raise ReasoningStagingError(f"missing upstream license or README: {error}") from error
    if b"Licensed under the Apache License, Version 2.0" not in aqua_license or b"Copyright 2017 Google Inc." not in aqua_license:
        raise ReasoningStagingError("AQuA-RAT explicit Apache-2.0 license evidence did not match")
    if b"MIT License" not in svamp_license or b"Copyright (c) 2021 Arkil Patel" not in svamp_license:
        raise ReasoningStagingError("SVAMP explicit MIT license evidence did not match")
    aqua_text = aqua_readme.decode("utf-8", errors="strict")
    svamp_text = svamp_readme.decode("utf-8", errors="strict")
    if "train.json" not in aqua_text or "dev.json" not in aqua_text or "test.json" not in aqua_text:
        raise ReasoningStagingError("AQuA-RAT README does not document the expected official splits")
    if "Complete challenge set to be used for evaluation" not in svamp_text:
        raise ReasoningStagingError("SVAMP README no longer describes SVAMP.json as evaluation-only")

    aqua_raw: dict[str, bytes] = {}
    aqua_rows: dict[str, list[dict[str, Any]]] = {}
    for split, maximum in (
        ("train", MAX_AQUA_TRAIN_BYTES),
        ("dev", MAX_AQUA_EVAL_BYTES),
        ("test", MAX_AQUA_EVAL_BYTES),
    ):
        aqua_raw[split], aqua_rows[split] = _read_jsonl(
            aqua_source_dir / f"{split}.json", f"AQuA-RAT {split}", maximum
        )
    aqua_metrics, validated_aqua_rows, aqua_duplicate_report = _validate_aqua_splits(aqua_rows)

    svamp_raw, svamp_rows = _read_json_array(
        svamp_source_dir / "SVAMP.json", "SVAMP challenge set", MAX_SVAMP_BYTES
    )
    svamp_seen_ids = set()
    svamp_seen_questions = set()
    svamp_valid = []
    svamp_rejected: list[dict[str, Any]] = []
    for index, row in enumerate(svamp_rows, start=1):
        if set(row) != {"ID", "Body", "Question", "Equation", "Answer", "Type"}:
            raise ReasoningStagingError(f"SVAMP record {index} has an unexpected field set")
        record_id = row["ID"]
        if not isinstance(record_id, str) or not record_id.strip() or record_id in svamp_seen_ids:
            raise ReasoningStagingError(f"SVAMP record {index} has a missing or duplicate ID")
        svamp_seen_ids.add(record_id)
        if not isinstance(row["Body"], str) or not row["Body"].strip():
            raise ReasoningStagingError(f"SVAMP record {index} has an empty Body")
        if not isinstance(row["Question"], str) or not row["Question"].strip():
            raise ReasoningStagingError(f"SVAMP record {index} has an empty Question")
        if not isinstance(row["Equation"], str) or not row["Equation"].strip():
            raise ReasoningStagingError(f"SVAMP record {index} has an empty Equation")
        if not isinstance(row["Type"], str) or not row["Type"].strip():
            raise ReasoningStagingError(f"SVAMP record {index} has an empty Type")
        normalized_question = _normalized(row["Body"] + " " + row["Question"])
        if normalized_question in svamp_seen_questions:
            raise ReasoningStagingError(f"SVAMP contains duplicate normalized question at {record_id}")
        svamp_seen_questions.add(normalized_question)
        valid, reason = _verify_svamp_equation(row["Equation"], row["Answer"])
        if valid:
            svamp_valid.append(row)
        else:
            svamp_rejected.append({"record_id": record_id, "reason": reason})
    if not svamp_valid:
        raise ReasoningStagingError("SVAMP has no rows with verified equation/answer pairs")

    output = Path(output_dir)
    if output.exists() and any(output.iterdir()):
        raise ReasoningStagingError("output directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    source_artifacts = output / "source-artifacts"
    rights_dir = output / "rights-evidence"
    for split, raw in aqua_raw.items():
        target = source_artifacts / "aqua-rat" / f"{split}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    (source_artifacts / "aqua-rat").mkdir(parents=True, exist_ok=True)
    (source_artifacts / "aqua-rat" / "LICENSE").write_bytes(aqua_license)
    (source_artifacts / "aqua-rat" / "README.md").write_bytes(aqua_readme)
    (source_artifacts / "svamp").mkdir(parents=True, exist_ok=True)
    (source_artifacts / "svamp" / "SVAMP.json").write_bytes(svamp_raw)
    (source_artifacts / "svamp" / "LICENSE").write_bytes(svamp_license)
    (source_artifacts / "svamp" / "README.md").write_bytes(svamp_readme)
    rights_dir.mkdir(parents=True, exist_ok=True)
    (rights_dir / "aqua-rat-LICENSE").write_bytes(aqua_license)
    (rights_dir / "svamp-LICENSE").write_bytes(svamp_license)

    aqua_refs = {
        split: f"{AQUA_REPOSITORY}/tree/{AQUA_COMMIT}#{split}.json"
        for split in ("train", "dev", "test")
    }
    candidates: dict[str, list[dict[str, Any]]] = {"train": [], "validation": [], "held_out": []}
    split_map = {"train": "train", "dev": "validation", "test": "held_out"}
    for source_split, target_split in split_map.items():
        digest = _sha256(aqua_raw[source_split])
        candidates[target_split].extend(
            from_aqua_rat(
                row,
                source_ref=aqua_refs[source_split],
                source_content_sha256=digest,
                split=target_split,
            )
            for row in validated_aqua_rows[source_split]
        )
    svamp_ref = f"{SVAMP_REPOSITORY}/tree/{SVAMP_COMMIT}/SVAMP.json"
    svamp_digest = _sha256(svamp_raw)
    candidates["held_out"].extend(
        from_svamp(row, source_ref=svamp_ref, source_content_sha256=svamp_digest)
        for row in svamp_valid
    )

    quality = screen_corpus(
        (record for split in ("train", "validation", "held_out") for record in candidates[split]),
        max_records=100_000,
        max_candidate_pairs=1_000_000,
        max_band_document_frequency=200,
    )
    outputs = {}
    for split, records in candidates.items():
        outputs[split] = write_candidate_jsonl(records, output / f"{split}.jsonl")
    (output / "aqua-rat-duplicate-review.json").write_text(
        json.dumps(aqua_duplicate_report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    privacy_review = []
    for flag in quality["privacy_flags"]:
        categories = sorted(flag["signal_counts"])
        if categories == ["phone_or_numeric_identifier_like"]:
            assessment = "likely_numeric_pattern_in_math_problem_false_positive"
        elif categories == ["credential_assignment_like"]:
            assessment = "likely_ordinary_word_problem_uses_secret_as_noun_false_positive"
        else:
            assessment = "unresolved_privacy_signal"
        privacy_review.append({
            "record_id": flag["record_id"],
            "signal_categories": categories,
            "builder_assessment": assessment,
            "review_state": "pending_independent_review",
            "admission_blocking": True,
        })
    (output / "privacy-signal-review.json").write_text(
        json.dumps(privacy_review, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    quality_path = output / "quality-screen.json"
    quality_path.write_text(
        json.dumps(quality, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    rejected_path = output / "svamp-rejected-records.json"
    rejected_path.write_text(
        json.dumps(svamp_rejected, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )

    manifest = {
        "schema_version": "aurions.reasoning-source-staging.v1",
        "staged_at_utc": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "aqua_rat": {
                "repository": AQUA_REPOSITORY,
                "commit": AQUA_COMMIT,
                "license": "Apache-2.0 repository license notice",
                "license_terms_url": "https://www.apache.org/licenses/LICENSE-2.0",
                "license_scope_status": "repository notice present; dataset-content scope not independently verified",
                "rights_review_required": True,
                "repository_license_api_metadata": "NOASSERTION; explicit LICENSE text references Apache-2.0",
                "license_evidence_sha256": _sha256(aqua_license),
                "readme_sha256": _sha256(aqua_readme),
                "duplicate_review": aqua_duplicate_report,
                "splits": {
                    split: {
                        "sha256": _sha256(aqua_raw[split]),
                        "size_bytes": len(aqua_raw[split]),
                        **aqua_metrics[split],
                        "usage": {
                            "train": "training_candidate_only",
                            "dev": "validation_candidate_only",
                            "test": "frozen_held_out_never_training",
                        }[split],
                    }
                    for split in aqua_raw
                },
            },
            "svamp": {
                "repository": SVAMP_REPOSITORY,
                "commit": SVAMP_COMMIT,
                "license": "MIT repository LICENSE",
                "license_scope_status": "repository license file present; dataset-content scope not independently verified",
                "rights_review_required": True,
                "license_evidence_sha256": _sha256(svamp_license),
                "readme_sha256": _sha256(svamp_readme),
                "file_sha256": svamp_digest,
                "file_size_bytes": len(svamp_raw),
                "raw_record_count": len(svamp_rows),
                "equation_answer_verified_count": len(svamp_valid),
                "equation_answer_rejected_count": len(svamp_rejected),
                "usage": "evaluation_only_never_training",
            },
        },
        "candidate_outputs": outputs,
        "quality_screen": {
            "sha256": _sha256(quality_path.read_bytes()),
            "scan_complete": quality["scan_complete"],
            "privacy_flagged_record_count": quality["privacy_flagged_record_count"],
            "exact_duplicate_group_count": quality["exact_duplicate_group_count"],
            "near_duplicate_pair_count": quality["near_duplicate_pair_count"],
            "approval_state": quality["approval_state"],
        },
        "review_artifacts": {
            "rationale_answer_mismatch_count": len(aqua_duplicate_report["rationale_answer_mismatches"]),
            "rationale_answer_mismatch_report": "aqua-rat-duplicate-review.json",
            "privacy_signal_count": len(privacy_review),
            "privacy_signal_review_report": "privacy-signal-review.json",
        },
        "review_state": {
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
            "quality_approval": "pending_independent_review",
            "svamp_usage": "held_out_evaluation_only",
        },
    }
    manifest_path = output / "staging-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aqua-source-dir", required=True, type=Path)
    parser.add_argument("--svamp-source-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--aqua-commit", default=AQUA_COMMIT)
    parser.add_argument("--svamp-commit", default=SVAMP_COMMIT)
    args = parser.parse_args(argv)
    try:
        manifest = stage_reasoning_sources(
            aqua_source_dir=args.aqua_source_dir,
            svamp_source_dir=args.svamp_source_dir,
            output_dir=args.output_dir,
            aqua_commit=args.aqua_commit,
            svamp_commit=args.svamp_commit,
        )
    except (ReasoningStagingError, CandidateCorpusError, CorpusQualityError, OSError, UnicodeDecodeError) as error:
        print(f"reasoning source staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "aqua_train_records": manifest["sources"]["aqua_rat"]["splits"]["train"]["record_count"],
        "aqua_validation_records": manifest["sources"]["aqua_rat"]["splits"]["dev"]["record_count"],
        "aqua_held_out_records": manifest["sources"]["aqua_rat"]["splits"]["test"]["record_count"],
        "svamp_held_out_records": manifest["sources"]["svamp"]["equation_answer_verified_count"],
        "svamp_equation_rejections": manifest["sources"]["svamp"]["equation_answer_rejected_count"],
        "quality_screen_complete": manifest["quality_screen"]["scan_complete"],
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
