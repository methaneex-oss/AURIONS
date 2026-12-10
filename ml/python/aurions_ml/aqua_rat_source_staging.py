"""Stage the original AQuA-RAT files as a quarantined quantitative-reasoning candidate."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ftfy
from ftfy import fix_encoding

SOURCE_REVISION = "26b64ed1f22208c6742f47df547dfd65088ec30d"
SOURCE_TREE = "4a9cf24091ab1f000d43a3fc42debfabceaf6f21"
FILES = {
    "LICENSE": {"bytes": 552, "git_blob_sha1": "d7e363d0c7bf685f52c5a172d54aca328ca55d90"},
    "README.md": {"bytes": 1812, "git_blob_sha1": "b49262b8d368c0fb0981478b555fce30bd4afd9c"},
    "train.json": {"bytes": 47_570_935, "git_blob_sha1": "a805bddefde8d70fdb66ff7ab85a1999bdc3eece"},
    "dev.json": {"bytes": 132_008, "git_blob_sha1": "cfed85490f72da6bb4d108e040c510d3e0b22d2a"},
    "test.json": {"bytes": 130_192, "git_blob_sha1": "a62ef3e8bc0446de096c8384a0bf5c99867043b2"},
}
SPLITS = {"train": "train.json", "validation": "dev.json", "test": "test.json"}
OPTION_RE = re.compile(r"^\s*([A-E])\s*\)\s*(.*?)\s*$", re.DOTALL)
EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?1[ .-]?)?(?:\(?\d{3}\)?[ .-]?)\d{3}[ .-]?\d{4}(?!\w)")
SSN_RE = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
MOJIBAKE_MARKER_RE = re.compile(r"(?:Ânswer|(?<=[A-Za-z])âs\b|Ã[^\x00-\x7f]|â[^\x00-\x7f]|Â[^\x00-\x7f]|ï¿½|�)")


class AquaStagingError(RuntimeError):
    """AQuA-RAT candidate failed source or quality validation."""


def git_blob_sha1(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def _load_source(path: Path, filename: str) -> tuple[bytes, list[dict[str, Any]]]:
    spec = FILES[filename]
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise AquaStagingError(f"cannot read {filename}: {error}") from error
    if len(raw) != spec["bytes"]:
        raise AquaStagingError(f"{filename} byte size differs from pinned Git tree")
    if git_blob_sha1(raw) != spec["git_blob_sha1"]:
        raise AquaStagingError(f"{filename} Git blob SHA-1 differs from pinned Git tree")
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise AquaStagingError(f"{filename} is not valid UTF-8 at byte offset {error.start}") from error
    try:
        payload = json.loads(decoded)
    except json.JSONDecodeError as array_error:
        # The archived release may be represented as JSONL rather than a JSON array.
        payload = []
        try:
            for line_number, line in enumerate(decoded.splitlines(), start=1):
                if not line.strip():
                    continue
                payload.append(json.loads(line))
        except json.JSONDecodeError as line_error:
            raise AquaStagingError(
                f"{filename} is neither a JSON array nor valid JSONL "
                f"(array error at line {array_error.lineno}; JSONL error at line {line_number})"
            ) from line_error
    if not isinstance(payload, list):
        raise AquaStagingError(f"{filename} must contain a JSON array or JSONL objects")
    if not all(isinstance(item, dict) for item in payload):
        raise AquaStagingError(f"{filename} contains a non-object record")
    return raw, payload


def _normalise_options(value: Any) -> tuple[list[str], list[str]]:
    if not isinstance(value, list) or len(value) != 5:
        raise AquaStagingError("options must contain exactly five entries")
    labels, texts = [], []
    for option in value:
        if not isinstance(option, str):
            raise AquaStagingError("option entry must be a string")
        match = OPTION_RE.match(option)
        if not match:
            raise AquaStagingError("option must use an A) through E) prefix")
        label, text = match.groups()
        if not text.strip():
            raise AquaStagingError("option text is empty")
        labels.append(label)
        texts.append(text.strip())
    if tuple(labels) != ("A", "B", "C", "D", "E"):
        raise AquaStagingError("option labels must be ordered A through E")
    return labels, texts


QUESTION_TOKEN_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)
QUESTION_OPERATOR_TRANSLATION = str.maketrans({
    "×": "*", "÷": "/", "−": "-", "–": "-", "—": "-",
    "≤": "<=", "≥": ">=", "⁄": "/",
    "’": "'", "‘": "'", "“": '"', "”": '"',
})
# NFKC compatibility-folds superscript/subscript characters into ordinary
# digits/letters (for example x² -> x2). Preserve their mathematical role
# before applying NFKC so exact-question deduplication cannot merge distinct
# expressions. Caret/underscore spellings normalize to the same representation.
QUESTION_SCRIPT_TRANSLATION = str.maketrans({
    "⁰": "^0", "¹": "^1", "²": "^2", "³": "^3", "⁴": "^4",
    "⁵": "^5", "⁶": "^6", "⁷": "^7", "⁸": "^8", "⁹": "^9",
    "⁺": "^+", "⁻": "^-", "⁼": "^=", "⁽": "^(", "⁾": "^)",
    "ⁿ": "^n", "ⁱ": "^i",
    "ᵃ": "^a", "ᵇ": "^b", "ᶜ": "^c", "ᵈ": "^d", "ᵉ": "^e",
    "ᶠ": "^f", "ᵍ": "^g", "ʰ": "^h", "ʲ": "^j", "ᵏ": "^k",
    "ˡ": "^l", "ᵐ": "^m", "ᵒ": "^o", "ᵖ": "^p", "ʳ": "^r",
    "ˢ": "^s", "ᵗ": "^t", "ᵘ": "^u", "ᵛ": "^v", "ʷ": "^w",
    "ˣ": "^x", "ʸ": "^y", "ᶻ": "^z",
    "₀": "_0", "₁": "_1", "₂": "_2", "₃": "_3", "₄": "_4",
    "₅": "_5", "₆": "_6", "₇": "_7", "₈": "_8", "₉": "_9",
    "₊": "_+", "₋": "_-", "₌": "_=", "₍": "_(", "₎": "_)",
    "ₐ": "_a", "ₑ": "_e", "ₕ": "_h", "ᵢ": "_i", "ⱼ": "_j",
    "ₖ": "_k", "ₗ": "_l", "ₘ": "_m", "ₙ": "_n", "ₒ": "_o",
    "ₚ": "_p", "ᵣ": "_r", "ₛ": "_s", "ₜ": "_t", "ᵤ": "_u",
    "ᵥ": "_v", "ₓ": "_x",
})


def _normalise_question(value: str) -> str:
    preserved_scripts = value.translate(QUESTION_SCRIPT_TRANSLATION)
    text = unicodedata.normalize("NFKC", preserved_scripts).casefold().translate(QUESTION_OPERATOR_TRANSLATION)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)", " ", text)
    tokens = QUESTION_TOKEN_RE.findall(text)
    while tokens and tokens[-1] in {".", "?", "!", ":", ";"}:
        tokens.pop()
    return " ".join(tokens)

def _privacy_flags(values: list[str]) -> list[str]:
    joined = "\n".join(values)
    flags = []
    if EMAIL_RE.search(joined):
        flags.append("email_pattern")
    if PHONE_RE.search(joined):
        flags.append("US_phone_pattern")
    if SSN_RE.search(joined):
        flags.append("US_SSN_pattern")
    return flags

def _non_english_alpha_count(value: str) -> int:
    # Greek letters are common mathematical variables/constants (π, θ, α).
    # Do not classify them as natural-language evidence in this math corpus.
    return sum(
        1 for char in value
        if char.isalpha()
        and not char.isascii()
        and not unicodedata.name(char, "").startswith("GREEK ")
    )


def stage_aqua_rat(source_dir: Path, output_dir: Path, *, revision: str = SOURCE_REVISION) -> dict[str, Any]:
    if revision != SOURCE_REVISION:
        raise AquaStagingError("AQuA-RAT source revision differs from pinned commit")
    license_bytes = (source_dir / "LICENSE").read_bytes()
    readme_bytes = (source_dir / "README.md").read_bytes()
    if git_blob_sha1(license_bytes) != FILES["LICENSE"]["git_blob_sha1"]:
        raise AquaStagingError("LICENSE Git blob SHA-1 mismatch")
    if git_blob_sha1(readme_bytes) != FILES["README.md"]["git_blob_sha1"]:
        raise AquaStagingError("README Git blob SHA-1 mismatch")
    license_text = license_bytes.decode("utf-8")
    readme_text = readme_bytes.decode("utf-8")
    if "Apache License, Version 2.0" not in license_text:
        raise AquaStagingError("pinned repository LICENSE is not Apache-2.0")
    if "fully crowdsourced" not in readme_text:
        raise AquaStagingError("pinned README does not contain expected dataset description")

    split_rows: dict[str, list[dict[str, Any]]] = {}
    split_metrics: dict[str, dict[str, Any]] = {}
    privacy_rejections = []
    malformed_rejections = []
    missing_rationale_rejections = []
    encoding_rejections = []
    language_rejections = []
    encoding_repair_records = []
    encoding_repaired_records = 0
    encoding_repaired_fields = 0
    duplicate_question_ids: dict[str, list[str]] = {}

    for split, filename in SPLITS.items():
        raw, records = _load_source(source_dir / filename, filename)
        clean_rows = []
        seen_ids = set()
        seen_prompts = set()
        duplicate_ids = []
        for index, record in enumerate(records, start=1):
            required = {"question", "options", "rationale", "correct"}
            if not required.issubset(record):
                malformed_rejections.append({"split": split, "source_index": index, "reason": "missing_required_fields"})
                continue
            question, rationale, correct = record["question"], record["rationale"], record["correct"]
            if not isinstance(question, str) or not question.strip() or len(question) > 20_000:
                malformed_rejections.append({"split": split, "source_index": index, "reason": "invalid_question"})
                continue
            if not isinstance(rationale, str):
                malformed_rejections.append({"split": split, "source_index": index, "reason": "invalid_rationale_type"})
                continue
            try:
                labels, texts = _normalise_options(record["options"])
            except AquaStagingError as error:
                malformed_rejections.append({"split": split, "source_index": index, "reason": str(error)})
                continue
            answer = str(correct).strip().upper().rstrip(".")
            if answer not in labels:
                malformed_rejections.append({"split": split, "source_index": index, "reason": "invalid_correct_label"})
                continue
            record_id = f"{split}:{index:06d}"
            original_fields = [question, rationale, *texts]
            repaired_fields = [fix_encoding(value) for value in original_fields]
            field_names = ("question", "rationale", "choice_A", "choice_B", "choice_C", "choice_D", "choice_E")
            changed_fields = [
                name for name, original, repaired in zip(field_names, original_fields, repaired_fields)
                if original != repaired
            ]
            question, rationale, *texts = repaired_fields
            if changed_fields:
                encoding_repaired_records += 1
                encoding_repaired_fields += len(changed_fields)
                encoding_repair_records.append({
                    "split": split,
                    "record_id": record_id,
                    "field_digests": {
                        name: {
                            "before_sha256": hashlib.sha256(original.encode("utf-8", errors="surrogatepass")).hexdigest(),
                            "after_sha256": hashlib.sha256(repaired.encode("utf-8", errors="surrogatepass")).hexdigest(),
                        }
                        for name, original, repaired in zip(field_names, original_fields, repaired_fields)
                        if original != repaired
                    },
                })
            invalid_controls = [
                name for name, value in zip(field_names, repaired_fields)
                if any(unicodedata.category(char) == "Cc" and char not in "\n\r\t" for char in value)
                or "\ufffd" in value or MOJIBAKE_MARKER_RE.search(value)
            ]
            if invalid_controls:
                encoding_rejections.append({
                    "split": split, "record_id": record_id,
                    "field_names": invalid_controls,
                    "reason": "unresolved_control_replacement_or_mojibake_marker",
                    "question_sha256": hashlib.sha256(question.encode("utf-8", errors="surrogatepass")).hexdigest(),
                })
                continue
            non_english_fields = [
                name for name, value in zip(field_names, repaired_fields)
                if _non_english_alpha_count(value) >= 2
            ]
            if non_english_fields:
                language_rejections.append({
                    "split": split, "record_id": record_id,
                    "field_names": non_english_fields,
                    "reason": "multiple_non_ascii_letters_english_only_heuristic",
                    "question_sha256": hashlib.sha256(question.encode("utf-8", errors="surrogatepass")).hexdigest(),
                })
                if split == "train":
                    continue
            flags = _privacy_flags([question, rationale, *texts])
            if flags:
                if split in ("validation", "test"):
                    raise AquaStagingError(f"evaluation record {record_id} triggered privacy screen: {flags}")
                privacy_rejections.append({
                    "split": split, "record_id": record_id,
                    "reason_codes": ",".join(flags),
                    "question_sha256": hashlib.sha256(question.encode("utf-8")).hexdigest(),
                })
                continue
            if split == "train" and not rationale.strip():
                missing_rationale_rejections.append({
                    "split": split, "record_id": record_id,
                    "question_sha256": hashlib.sha256(question.encode("utf-8")).hexdigest(),
                })
                continue
            normalized = " ".join(question.casefold().split())
            prompt_key = json.dumps([normalized, labels, texts], ensure_ascii=False, sort_keys=True)
            if prompt_key in seen_prompts:
                duplicate_ids.append(record_id)
            seen_ids.add(record_id)
            seen_prompts.add(prompt_key)
            clean_rows.append({
                "id": record_id,
                "question": question.strip(),
                "choices": {"label": labels, "text": texts},
                "rationale": rationale.strip(),
                "answerKey": answer,
                "rationale_quality": "crowdsourced_unverified",
            })
        if split in ("validation", "test") and any(item["split"] == split for item in malformed_rejections):
            raise AquaStagingError(f"{split} split contains malformed records; refusing to alter evaluation split")
        if split in ("validation", "test") and any(item["split"] == split for item in encoding_rejections):
            raise AquaStagingError(f"{split} split contains unresolved encoding/control characters; refusing to alter evaluation split")
        if not clean_rows:
            raise AquaStagingError(f"{split} has no valid records after structural/privacy screening")
        split_rows[split] = clean_rows
        duplicate_question_ids[split] = duplicate_ids
        language_flag_count = sum(1 for item in language_rejections if item["split"] == split)
        evaluation_eligible = split == "train" or language_flag_count == 0
        split_usage = {
            "train": "training_candidate_only",
            "validation": "validation_and_model_selection_only",
            "test": "blind_held_out_never_training_or_model_selection",
        }[split]
        if split in ("validation", "test") and language_flag_count:
            split_usage = "quarantined_evaluation_language_review_required"
        split_metrics[split] = {
            "upstream_filename": filename,
            "upstream_bytes": len(raw),
            "upstream_git_blob_sha1": git_blob_sha1(raw),
            "upstream_sha256": hashlib.sha256(raw).hexdigest(),
            "upstream_record_count": len(records),
            "candidate_record_count": len(clean_rows),
            "privacy_pattern_rejected_count": sum(1 for item in privacy_rejections if item["split"] == split),
            "malformed_record_count": sum(1 for item in malformed_rejections if item["split"] == split),
            "missing_rationale_rejected_count": sum(1 for item in missing_rationale_rejections if item["split"] == split),
            "encoding_rejected_count": sum(1 for item in encoding_rejections if item["split"] == split),
            "language_heuristic_rejected_count": language_flag_count,
            "evaluation_eligible": evaluation_eligible,
            "duplicate_normalized_prompt_count": len(duplicate_ids),
            "usage": split_usage,
        }

    # Exclude exact question overlap with evaluation splits from training.
    evaluation_questions = {
        _normalise_question(row["question"])
        for split in ("validation", "test")
        for row in split_rows[split]
    }
    train_overlap_ids = []
    train_groups: dict[str, list[dict[str, Any]]] = {}
    for row in split_rows["train"]:
        normalized_question = _normalise_question(row["question"])
        if normalized_question in evaluation_questions:
            train_overlap_ids.append(row["id"])
            continue
        # Different answer-choice distractors do not make a repeated question
        # a new reasoning example. Group on the complete normalized question.
        train_groups.setdefault(normalized_question, []).append(row)

    def normalized_target(row: dict[str, Any]) -> str:
        answer_index = row["choices"]["label"].index(row["answerKey"])
        return " ".join(row["choices"]["text"][answer_index].casefold().split())

    train_clean = []
    conflicting_ids = []
    exact_duplicate_count = 0
    rationale_variation_groups = []
    conflicting_target_groups = []
    for normalized_question, group in train_groups.items():
        target_signatures = {normalized_target(row) for row in group}
        if len(target_signatures) == 1:
            train_clean.append(group[0])
            exact_duplicate_count += len(group) - 1
            rationale_digests = {
                hashlib.sha256(row["rationale"].encode("utf-8")).hexdigest()
                for row in group
            }
            if len(rationale_digests) > 1:
                rationale_variation_groups.append({
                    "record_ids": [row["id"] for row in group],
                    "rationale_sha256": sorted(rationale_digests),
                    "selected_record_id": group[0]["id"],
                })
        else:
            conflicting_ids.extend(row["id"] for row in group)
            conflicting_target_groups.append({
                "normalized_question_sha256": hashlib.sha256(normalized_question.encode("utf-8")).hexdigest(),
                "record_ids": [row["id"] for row in group],
                "answer_text_sha256": sorted(
                    hashlib.sha256(target.encode("utf-8")).hexdigest()
                    for target in target_signatures
                ),
            })
    if not train_clean:
        raise AquaStagingError("no training records remain after duplicate/leakage controls")
    split_rows["train"] = train_clean
    split_metrics["train"]["candidate_record_count"] = len(train_clean)
    split_metrics["train"]["train_eval_overlap_removed_count"] = len(train_overlap_ids)
    split_metrics["train"]["exact_duplicate_removed_count"] = exact_duplicate_count
    split_metrics["train"]["conflicting_duplicate_record_excluded_count"] = len(conflicting_ids)
    split_metrics["train"]["conflicting_question_target_group_count"] = len(conflicting_target_groups)
    split_metrics["train"]["rationale_variation_group_count"] = len(rationale_variation_groups)
    split_metrics["train"]["rationale_variation_record_count"] = sum(len(item["record_ids"]) for item in rationale_variation_groups)

    output_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in split_rows.items():
        path = output_dir / f"{split}.jsonl"
        temp = path.with_suffix(".jsonl.tmp")
        temp.write_text(
            "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
            encoding="utf-8",
        )
        temp.replace(path)
        raw = path.read_bytes()
        split_metrics[split]["candidate_bytes"] = len(raw)
        split_metrics[split]["candidate_sha256"] = hashlib.sha256(raw).hexdigest()

    (output_dir / "LICENSE").write_bytes(license_bytes)
    (output_dir / "README.md").write_bytes(readme_bytes)
    (output_dir / "privacy-rejections.json").write_text(json.dumps(privacy_rejections, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (output_dir / "malformed-rejections.json").write_text(json.dumps(malformed_rejections, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (output_dir / "missing-rationale-rejections.json").write_text(json.dumps(missing_rationale_rejections, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (output_dir / "encoding-rejections.json").write_text(json.dumps(encoding_rejections, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (output_dir / "language-rejections.json").write_text(json.dumps(language_rejections, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (output_dir / "encoding-repairs.json").write_text(json.dumps(encoding_repair_records, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (output_dir / "duplicate-rejections.json").write_text(json.dumps({
        "train_evaluation_question_overlap_ids": train_overlap_ids,
        "train_conflicting_duplicate_ids": conflicting_ids,
        "train_conflicting_question_target_groups": conflicting_target_groups,
        "train_rationale_variation_groups": rationale_variation_groups,
        "train_duplicate_prompt_record_ids": duplicate_question_ids.get("train", []),
    }, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    manifest = {
        "schema_version": "aurions.aqua-rat-source-staging.v1",
        "staged_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": {
            "dataset": "AQuA-RAT",
            "repository": "google-deepmind/AQuA",
            "revision": revision,
            "tree_sha": SOURCE_TREE,
            "license": "Apache-2.0",
            "license_scope": "LICENSE and dataset JSON files are all present in the same pinned upstream repository tree",
            "homepage": "https://github.com/google-deepmind/AQuA",
            "paper": "https://arxiv.org/abs/1705.04146",
            "license_file_sha256": hashlib.sha256(license_bytes).hexdigest(),
            "readme_sha256": hashlib.sha256(readme_bytes).hexdigest(),
        },
        "splits": split_metrics,
        "privacy_screen": {
            "patterns": ["email", "US_phone", "US_SSN"],
            "rejected_count": len(privacy_rejections),
            "sidecar_contains_only_ids_reason_codes_and_question_digests": True,
        },
        "encoding_screen": {
            "repair_library": "ftfy",
            "repair_library_version": ftfy.__version__,
            "repaired_record_count": encoding_repaired_records,
            "repaired_field_count": encoding_repaired_fields,
            "unresolved_record_rejected_count": len(encoding_rejections),
            "repair_sidecar_contains_only_ids_field_names_and_before_after_field_digests": True,
        },
        "language_screen": {
            "policy": "Conservative English-only heuristic: exclude training records with two or more non-ASCII alphabetic characters outside Greek script; preserve flagged evaluation rows unchanged but mark their split ineligible",
            "rejected_record_count": len(language_rejections),
            "training_rows_excluded_count": sum(1 for item in language_rejections if item["split"] == "train"),
            "evaluation_splits_with_flags": sorted({item["split"] for item in language_rejections if item["split"] in ("validation", "test")}),
            "not_a_full_language_identification_model": True,
            "sidecar_contains_only_ids_field_names_reason_codes_and_question_digests": True,
        },
        "quality_checks": {
            "json_schema_and_choice_integrity": "pass_for_retained_records",
            "answer_key_membership": "pass_for_retained_records",
            "exact_train_evaluation_question_overlap_remaining": 0,
            "exact_duplicate_training_records_removed": exact_duplicate_count,
            "same_question_same_target_variants_deduplicated": exact_duplicate_count,
            "conflicting_duplicate_training_records_excluded": len(conflicting_ids),
            "conflicting_question_target_groups_excluded": len(conflicting_target_groups),
            "same_target_rationale_variations_deduplicated": len(rationale_variation_groups),
            "rationales": "crowdsourced_unverified; independent correctness audit pending",
            "near_duplicate_screen": "pending",
            "semantic_answer_verification": "pending",
            "benchmark_contamination": "pending",
            "validation_evaluation_eligible": split_metrics["validation"]["evaluation_eligible"],
            "test_evaluation_eligible": split_metrics["test"]["evaluation_eligible"],
            "ambiguity_review": "pending",
        },
        "review_state": {
            "rights_screen": "Apache-2.0 repository license candidate pending independent review",
            "source_authorization": "not_created",
            "dataset_admission": "not_admitted",
            "training_authorized": False,
        },
    }
    temp_manifest = output_dir / "staging-manifest.json.tmp"
    temp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    temp_manifest.replace(output_dir / "staging-manifest.json")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--revision", default=SOURCE_REVISION)
    args = parser.parse_args(argv)
    try:
        manifest = stage_aqua_rat(args.source_dir, args.output_dir, revision=args.revision)
    except (AquaStagingError, OSError) as error:
        print(f"AQuA-RAT staging failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "splits": {name: {"records": value["candidate_record_count"], "sha256": value["candidate_sha256"]}
                   for name, value in manifest["splits"].items()},
        "privacy_rejected": manifest["privacy_screen"]["rejected_count"],
        "encoding_repaired_records": manifest["encoding_screen"]["repaired_record_count"],
        "encoding_rejected": manifest["encoding_screen"]["unresolved_record_rejected_count"],
        "language_rejected": manifest["language_screen"]["rejected_record_count"],
        "source_authorization": "not_created",
        "dataset_admission": "not_admitted",
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
