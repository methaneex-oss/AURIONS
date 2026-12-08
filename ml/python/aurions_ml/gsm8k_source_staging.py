"""Stage the upstream GSM8K reasoning dataset without admitting it to training.

The upstream training and test splits are kept separate. The test split is marked
evaluation-only and is never exported as training data by this tool.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from decimal import Decimal, InvalidOperation, localcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXPECTED_COMMIT = "3101c7d5072418e28b9008a6636bde82a006892c"
MAX_FILE_BYTES = 32 * 1024 * 1024


class GSM8KStagingError(RuntimeError):
    """GSM8K source files failed staging validation."""


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise GSM8KStagingError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _evaluate_numeric_expression(node: ast.AST) -> Decimal:
    if isinstance(node, ast.Expression):
        return _evaluate_numeric_expression(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _evaluate_numeric_expression(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp):
        left = _evaluate_numeric_expression(node.left)
        right = _evaluate_numeric_expression(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
    raise ValueError("unsupported expression node")


def verify_calculation_annotations(answer: str) -> tuple[int, list[str]]:
    """Verify every <<left=right>> numeric annotation without executing code."""
    if answer.count("<<") != answer.count(">>"):
        return 0, ["unbalanced calculation annotation delimiters"]
    annotations = re.findall(r"<<([^<>]+)>>", answer)
    failures = []
    for annotation in annotations:
        try:
            left, right = annotation.split("=", 1)
            with localcontext() as context:
                context.prec = 28
                actual = _evaluate_numeric_expression(ast.parse(left.strip(), mode="eval"))
                expected = _evaluate_numeric_expression(ast.parse(right.strip(), mode="eval"))
            if not actual.is_finite() or not expected.is_finite():
                raise ValueError("non-finite arithmetic annotation")
            tolerance = Decimal("1e-8") * max(Decimal(1), abs(expected))
            if abs(actual - expected) > tolerance:
                failures.append(f"{annotation!r}: evaluated {actual} but annotated {expected}")
        except (SyntaxError, ValueError, InvalidOperation, ZeroDivisionError, ArithmeticError) as error:
            failures.append(f"{annotation!r}: {type(error).__name__}")
    return len(annotations), failures


def _read_jsonl(path: Path, split: str) -> tuple[bytes, list[dict[str, Any]], dict[str, Any]]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise GSM8KStagingError(f"cannot read {split} split: {error}") from error
    if len(raw) > MAX_FILE_BYTES:
        raise GSM8KStagingError(f"{split} split exceeds 32 MiB limit")
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise GSM8KStagingError(f"{split} split is not UTF-8") from error
    rows = []
    seen_questions = set()
    calculation_annotations = 0
    verified_calculation_annotations = 0
    for line_number, line in enumerate(content.splitlines(), start=1):
        if not line.strip():
            raise GSM8KStagingError(f"{split} split contains blank line {line_number}")
        try:
            row = json.loads(line, object_pairs_hook=_reject_duplicate_keys)
        except (json.JSONDecodeError, GSM8KStagingError) as error:
            raise GSM8KStagingError(f"{split} line {line_number}: {error}") from error
        if not isinstance(row, dict) or set(row) != {"question", "answer"}:
            raise GSM8KStagingError(f"{split} line {line_number} must contain exactly question and answer")
        question = row.get("question")
        answer = row.get("answer")
        if not isinstance(question, str) or not question.strip():
            raise GSM8KStagingError(f"{split} line {line_number} has an empty/non-string question")
        if not isinstance(answer, str) or not answer.strip():
            raise GSM8KStagingError(f"{split} line {line_number} has an empty/non-string answer")
        if "####" not in answer or not re.search(r"(?m)^####\s*\S+\s*$", answer):
            raise GSM8KStagingError(f"{split} line {line_number} lacks the final-answer marker")
        normalized = " ".join(question.casefold().split())
        if normalized in seen_questions:
            raise GSM8KStagingError(f"{split} split contains duplicate normalized question at line {line_number}")
        seen_questions.add(normalized)
        annotation_count, annotation_failures = verify_calculation_annotations(answer)
        if annotation_failures:
            raise GSM8KStagingError(
                f"{split} line {line_number} has invalid calculation annotations: "
                + "; ".join(annotation_failures[:3])
            )
        calculation_annotations += annotation_count
        verified_calculation_annotations += annotation_count
        rows.append(row)
    if not rows:
        raise GSM8KStagingError(f"{split} split is empty")
    metrics = {
        "record_count": len(rows),
        "file_size_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "unique_question_count": len(seen_questions),
        "calculation_annotation_count": calculation_annotations,
        "calculation_annotation_verified_count": verified_calculation_annotations,
        "calculation_annotation_mismatch_count": 0,
        "blank_line_count": 0,
    }
    return raw, rows, metrics


def stage_gsm8k(source_dir: Path, output_dir: Path, *, commit: str = EXPECTED_COMMIT) -> dict[str, Any]:
    if commit != EXPECTED_COMMIT:
        raise GSM8KStagingError("source commit does not match the pinned upstream revision")
    license_path = source_dir / "LICENSE"
    readme_path = source_dir / "README.md"
    train_path = source_dir / "grade_school_math" / "data" / "train.jsonl"
    test_path = source_dir / "grade_school_math" / "data" / "test.jsonl"
    try:
        license_bytes = license_path.read_bytes()
        readme_bytes = readme_path.read_bytes()
    except OSError as error:
        raise GSM8KStagingError(f"missing upstream licence or README: {error}") from error
    if b"MIT License" not in license_bytes or b"Copyright (c) 2021 OpenAI" not in license_bytes:
        raise GSM8KStagingError("upstream MIT licence text did not match the reviewed source")
    readme = readme_bytes.decode("utf-8", errors="strict")
    if "7.5K training problems" not in readme or "1K test problems" not in readme:
        raise GSM8KStagingError("upstream README split description differs from the reviewed source")
    train_raw, train_rows, train_metrics = _read_jsonl(train_path, "train")
    test_raw, test_rows, test_metrics = _read_jsonl(test_path, "test")
    train_questions = {" ".join(row["question"].casefold().split()) for row in train_rows}
    test_questions = {" ".join(row["question"].casefold().split()) for row in test_rows}
    overlap = train_questions & test_questions
    if overlap:
        raise GSM8KStagingError(f"train/test question leakage: {len(overlap)} exact normalized duplicates")
    manifest = {
        "schema_version": "aurions.gsm8k-source-staging.v1",
        "staged_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "repository": "https://github.com/openai/grade-school-math",
            "commit": commit,
            "license": "MIT",
            "license_url": f"https://github.com/openai/grade-school-math/blob/{commit}/LICENSE",
            "license_sha256": hashlib.sha256(license_bytes).hexdigest(),
            "readme_sha256": hashlib.sha256(readme_bytes).hexdigest(),
            "dataset_card_url": "https://huggingface.co/datasets/openai/gsm8k",
        },
        "splits": {
            "train": {**train_metrics, "usage": "training_candidate_only"},
            "test": {**test_metrics, "usage": "frozen_evaluation_only_never_training"},
        },
        "leakage_checks": {
            "exact_normalized_question_overlap_train_test": 0,
            "near_duplicate_check": "pending",
            "benchmark_contamination_check": "pending",
        },
        "quality_checks": {
            "jsonl_structure": "pass",
            "required_fields": "pass",
            "final_answer_marker": "pass",
            "calculation_annotations": "all arithmetic annotations independently evaluated and matched",
            "duplicate_question_within_split": "pass",
            "independent_solution_verification": "pending",
            "documented_source_residual_disagreement": "1.7% reported in dataset card/paper; exact item review required",
        },
        "review_state": {
            "rights_screen": "MIT_repository_and_dataset_card_candidate_pending_independent_review",
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
            "test_split_frozen": True,
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in (
        ("LICENSE", license_bytes),
        ("README.md", readme_bytes),
        ("train.jsonl", train_raw),
        ("test.jsonl", test_raw),
    ):
        target = output_dir / name
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(target)
    manifest_path = output_dir / "staging-manifest.json"
    temporary = manifest_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temporary.replace(manifest_path)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--commit", default=EXPECTED_COMMIT)
    args = parser.parse_args(argv)
    try:
        manifest = stage_gsm8k(args.source_dir, args.output_dir, commit=args.commit)
    except (GSM8KStagingError, OSError, UnicodeDecodeError) as error:
        print(f"GSM8K staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "train_records": manifest["splits"]["train"]["record_count"],
        "test_records": manifest["splits"]["test"]["record_count"],
        "train_sha256": manifest["splits"]["train"]["sha256"],
        "test_sha256": manifest["splits"]["test"]["sha256"],
        "exact_split_overlap": manifest["leakage_checks"]["exact_normalized_question_overlap_train_test"],
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
