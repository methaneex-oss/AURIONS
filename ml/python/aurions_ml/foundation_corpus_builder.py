"""Compose verified quarantined sources into one reproducible foundation-corpus candidate.

This builder never creates source authorization, seals a dataset manifest, or
starts training. It composes only sources with directly inspectable source-level
rights evidence: GSM8K (MIT), CommonsenseQA (MIT dataset card/maintainer evidence),
StrategyQA's pinned train/dev files under the repository MIT license, and one item-specific Library of Congress public-domain book. The external unlabeled StrategyQA test archive is deliberately excluded.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any


class FoundationCorpusBuildError(RuntimeError):
    """A staged source or cross-split corpus invariant failed."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FoundationCorpusBuildError(f"cannot read valid JSON manifest {path}: {error}") from error
    if not isinstance(value, dict):
        raise FoundationCorpusBuildError(f"manifest must be a JSON object: {path}")
    return value


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise FoundationCorpusBuildError(f"cannot read UTF-8 JSONL {path}: {error}") from error
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            raise FoundationCorpusBuildError(f"blank JSONL line in {path.name}:{line_number}")
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise FoundationCorpusBuildError(f"invalid JSONL {path.name}:{line_number}: {error}") from error
        if not isinstance(row, dict):
            raise FoundationCorpusBuildError(f"JSONL row is not an object: {path.name}:{line_number}")
        rows.append(row)
    if not rows:
        raise FoundationCorpusBuildError(f"empty JSONL split: {path}")
    return rows


def _normalized_question(value: str) -> str:
    return " ".join(value.casefold().split())


def _record(
    *, source_ref: str, source_split: str, record_id: str,
    rights_evidence_ref: str, text: str, split: str,
) -> dict[str, str]:
    normalized_text = text.strip()
    if not normalized_text:
        raise FoundationCorpusBuildError(f"empty rendered record: {source_ref}/{record_id}")
    return {
        "split": split,
        "source_ref": source_ref,
        "source_split": source_split,
        "source_record_id": record_id,
        "rights_evidence_ref": rights_evidence_ref,
        "content_sha256": _sha256(normalized_text.encode("utf-8")),
        "text": normalized_text,
    }


def _render_gsm8k(row: dict[str, Any]) -> tuple[str, str]:
    question, answer = row.get("question"), row.get("answer")
    if not isinstance(question, str) or not question.strip() or not isinstance(answer, str) or not answer.strip():
        raise FoundationCorpusBuildError("GSM8K row has invalid question/answer fields")
    return question, f"Question: {question.strip()}\nWorked solution:\n{answer.strip()}"


def _render_commonsenseqa(row: dict[str, Any], *, include_answer: bool) -> tuple[str, str]:
    question = row.get("question")
    choices = row.get("choices")
    if not isinstance(question, str) or not question.strip() or not isinstance(choices, dict):
        raise FoundationCorpusBuildError("CommonsenseQA row has invalid question/choices")
    labels, texts = choices.get("label"), choices.get("text")
    if not isinstance(labels, list) or not isinstance(texts, list) or len(labels) != 5 or len(texts) != 5:
        raise FoundationCorpusBuildError("CommonsenseQA row must contain five aligned choices")
    if labels != ["A", "B", "C", "D", "E"] or not all(isinstance(x, str) and x.strip() for x in texts):
        raise FoundationCorpusBuildError("CommonsenseQA choices must be ordered A-E with non-empty text")
    concept = row.get("question_concept")
    if not isinstance(concept, str) or not concept.strip():
        raise FoundationCorpusBuildError("CommonsenseQA question concept is missing")
    rendered = (
        f"Question: {question.strip()}\nConcept: {concept.strip()}\nChoices:\n"
        + "\n".join(f"{label}. {text.strip()}" for label, text in zip(labels, texts))
    )
    answer = row.get("answerKey")
    if include_answer:
        if answer not in labels:
            raise FoundationCorpusBuildError("labeled CommonsenseQA split has no valid answerKey")
        rendered += f"\nAnswer: {answer}"
    elif answer is not None:
        raise FoundationCorpusBuildError("blind CommonsenseQA test unexpectedly contains answerKey")
    return question, rendered


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def _write_json(path: Path, value: dict[str, Any]) -> None:
    _write_atomic(path, (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))


def _validate_gsm8k(source_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    manifest = _read_json(source_dir / "staging-manifest.json")
    if manifest.get("schema_version") != "aurions.gsm8k-source-staging.v1":
        raise FoundationCorpusBuildError("unsupported GSM8K staging manifest")
    source = manifest.get("source", {})
    if source.get("license") != "MIT" or source.get("commit") != "3101c7d5072418e28b9008a6636bde82a006892c":
        raise FoundationCorpusBuildError("GSM8K source revision/license differs from reviewed evidence")
    license_bytes = (source_dir / "LICENSE").read_bytes()
    readme_bytes = (source_dir / "README.md").read_bytes()
    if _sha256(license_bytes) != source.get("license_sha256") or b"MIT License" not in license_bytes:
        raise FoundationCorpusBuildError("GSM8K pinned MIT license digest mismatch")
    if _sha256(readme_bytes) != source.get("readme_sha256"):
        raise FoundationCorpusBuildError("GSM8K README digest mismatch")
    train_bytes = (source_dir / "train.jsonl").read_bytes()
    test_bytes = (source_dir / "test.jsonl").read_bytes()
    if _sha256(train_bytes) != manifest["splits"]["train"]["sha256"]:
        raise FoundationCorpusBuildError("GSM8K train source digest mismatch")
    if _sha256(test_bytes) != manifest["splits"]["test"]["sha256"]:
        raise FoundationCorpusBuildError("GSM8K test source digest mismatch")
    train_rows = _read_jsonl(source_dir / "train.jsonl")
    test_rows = _read_jsonl(source_dir / "test.jsonl")
    return manifest, train_rows, test_rows


def _validate_commonsenseqa(source_dir: Path) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    manifest = _read_json(source_dir / "staging-manifest.json")
    if manifest.get("schema_version") != "aurions.commonsenseqa-source-staging.v1":
        raise FoundationCorpusBuildError("unsupported CommonsenseQA staging manifest")
    source = manifest.get("source", {})
    if (source.get("license") != "MIT" or source.get("dataset") != "tau/commonsense_qa" or
            source.get("revision") != "94630fe30dad47192a8546eb75f094926d47e155" or
            source.get("metadata_revision") != "d90214517943631510b39b7d2503b7ea93ec09c2"):
        raise FoundationCorpusBuildError("CommonsenseQA dataset revision or MIT evidence differs from the pinned source")
    evidence = source.get("license_evidence")
    if (not isinstance(evidence, list) or
            not any("huggingface.co/datasets/tau/commonsense_qa" in str(item) for item in evidence) or
            not any("issuecomment-694699706" in str(item) for item in evidence)):
        raise FoundationCorpusBuildError("CommonsenseQA dataset card and original-maintainer license evidence are both required")
    readme_bytes = (source_dir / "README.md").read_bytes()
    metadata_bytes = (source_dir / "dataset_infos.json").read_bytes()
    if _sha256(readme_bytes) != source.get("dataset_card_sha256"):
        raise FoundationCorpusBuildError("CommonsenseQA dataset-card digest mismatch")
    if _sha256(metadata_bytes) != source.get("dataset_metadata_sha256"):
        raise FoundationCorpusBuildError("CommonsenseQA dataset metadata digest mismatch")
    if b"MIT" not in readme_bytes:
        raise FoundationCorpusBuildError("CommonsenseQA pinned dataset card does not declare MIT")
    splits = {}
    for name in ("train", "validation", "test"):
        path = source_dir / f"{name}.jsonl"
        rows = _read_jsonl(path)
        expected = manifest["splits"][name]
        if _sha256(path.read_bytes()) != expected["candidate_sha256"]:
            raise FoundationCorpusBuildError(f"CommonsenseQA {name} candidate digest mismatch")
        splits[name] = rows
    return manifest, splits


def _validate_strategyqa(source_dir: Path) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    manifest = _read_json(source_dir / "staging-manifest.json")
    if manifest.get("schema_version") != "aurions.strategyqa-field-allowlist-staging.v1":
        raise FoundationCorpusBuildError("unsupported StrategyQA staging manifest")
    source = manifest.get("source", {})
    if (source.get("commit") != "1ba1e97452e189569357876f2854b01357ffbe37" or
            source.get("license") != "MIT" or
            source.get("repository") != "https://github.com/eladsegal/strategyqa"):
        raise FoundationCorpusBuildError("StrategyQA source revision/license differs from reviewed repository")
    license_bytes = (source_dir / "LICENSE").read_bytes()
    readme_bytes = (source_dir / "README.md").read_bytes()
    if _sha256(license_bytes) != source.get("license_sha256") or b"MIT License" not in license_bytes:
        raise FoundationCorpusBuildError("StrategyQA pinned MIT license digest mismatch")
    if _sha256(readme_bytes) != source.get("readme_sha256"):
        raise FoundationCorpusBuildError("StrategyQA README digest mismatch")
    if b"official StrategyQA dataset files" not in readme_bytes:
        raise FoundationCorpusBuildError("StrategyQA README does not identify the official dataset files")
    if source.get("license_url") != "https://github.com/eladsegal/strategyqa/blob/1ba1e97452e189569357876f2854b01357ffbe37/LICENSE":
        raise FoundationCorpusBuildError("StrategyQA license evidence is not bound to the pinned repository commit")
    if manifest.get("field_policy", {}).get("retained") != ["qid", "question", "answer", "decomposition"]:
        raise FoundationCorpusBuildError("StrategyQA retained-field allowlist differs from the reviewed policy")
    if manifest.get("field_policy", {}).get("excluded") != ["facts", "term", "description", "evidence"]:
        raise FoundationCorpusBuildError("StrategyQA third-party/Wikipedia-derived field exclusions differ from policy")
    leakage = manifest.get("leakage_checks", {})
    if leakage.get("qid_overlap_train_dev") != 0 or leakage.get("normalized_question_overlap_between_all_staged_splits") != 0:
        raise FoundationCorpusBuildError("StrategyQA source manifest reports cross-split leakage")
    splits: dict[str, list[dict[str, Any]]] = {}
    for name, filename in (("train", "train-allowed.jsonl"), ("dev", "dev-allowed.jsonl")):
        path = source_dir / filename
        rows = _read_jsonl(path)
        if _sha256(path.read_bytes()) != manifest["splits"][name]["staged_jsonl_sha256"]:
            raise FoundationCorpusBuildError(f"StrategyQA {name} staged digest mismatch")
        seen_qids: set[str] = set()
        for row in rows:
            if set(row) != {"qid", "question", "answer", "decomposition"}:
                raise FoundationCorpusBuildError("StrategyQA row violates the strict field allowlist")
            if not isinstance(row["qid"], str) or not row["qid"] or row["qid"] in seen_qids:
                raise FoundationCorpusBuildError(f"StrategyQA {name} contains a missing/duplicate qid")
            if not isinstance(row["question"], str) or not row["question"].strip():
                raise FoundationCorpusBuildError(f"StrategyQA {name} contains an empty question")
            if not isinstance(row["answer"], bool):
                raise FoundationCorpusBuildError(f"StrategyQA {name} answer must be boolean")
            steps = row["decomposition"]
            if not isinstance(steps, list) or len(steps) < 2 or not all(
                isinstance(step, str) and step.strip() for step in steps
            ):
                raise FoundationCorpusBuildError(f"StrategyQA {name} requires at least two non-empty decomposition steps")
            seen_qids.add(row["qid"])
        splits[name] = rows
    return manifest, splits


def _render_strategyqa(row: dict[str, Any]) -> tuple[str, str]:
    question = row["question"]
    steps = row["decomposition"]
    answer = "yes" if row["answer"] else "no"
    rendered = (
        f"Question: {question.strip()}\nReasoning decomposition:\n"
        + "\n".join(f"Step {index}: {step.strip()}" for index, step in enumerate(steps, start=1))
        + f"\nAnswer: {answer}"
    )
    return question, rendered


def _validate_loc(source_dir: Path) -> tuple[dict[str, Any], str]:
    manifest = _read_json(source_dir / "loc-unk83015035-staging-manifest.json")
    if manifest.get("schema_version") != "aurions.loc-source-staging.v1":
        raise FoundationCorpusBuildError("unsupported LOC staging manifest")
    source = manifest.get("source", {})
    rights = str(source.get("rights_statement_text", "")).casefold()
    if "public domain" not in rights or "free to use and reuse" not in rights:
        raise FoundationCorpusBuildError("LOC item-specific public-domain rights statement is missing")
    if source.get("rights_evidence_url") != "https://www.loc.gov/item/unk83015035/":
        raise FoundationCorpusBuildError("LOC rights evidence is not bound to the reviewed item")
    clean_path = source_dir / "loc-unk83015035-clean.txt"
    clean_bytes = clean_path.read_bytes()
    derived = manifest.get("derived_text", {})
    if _sha256(clean_bytes) != derived.get("clean_sha256"):
        raise FoundationCorpusBuildError("LOC cleaned-text digest mismatch")
    text = clean_bytes.decode("utf-8")
    if len(re.findall(r"\b[\w’'-]+\b", text, flags=re.UNICODE)) != derived.get("clean_word_count"):
        raise FoundationCorpusBuildError("LOC cleaned-text word count mismatch")
    return manifest, text


def build_foundation_corpus(
    gsm8k_dir: Path, commonsenseqa_dir: Path, strategyqa_dir: Path, loc_dir: Path, output_dir: Path,
    *, seed: int = 1729, validation_fraction: float = 0.10,
) -> dict[str, Any]:
    if type(seed) is not int:
        raise FoundationCorpusBuildError("seed must be an integer")
    if not 0.05 <= validation_fraction <= 0.20:
        raise FoundationCorpusBuildError("validation_fraction must be between 0.05 and 0.20")

    gsm_manifest, gsm_train, gsm_test = _validate_gsm8k(gsm8k_dir)
    csqa_manifest, csqa_splits = _validate_commonsenseqa(commonsenseqa_dir)
    strategyqa_manifest, strategyqa_splits = _validate_strategyqa(strategyqa_dir)
    loc_manifest, loc_text = _validate_loc(loc_dir)

    indices = list(range(len(gsm_train)))
    random.Random(seed).shuffle(indices)
    validation_count = max(1, min(len(indices) - 1, round(len(indices) * validation_fraction)))
    gsm_validation_indices = set(indices[:validation_count])

    records: dict[str, list[dict[str, str]]] = {"train": [], "validation": [], "held_out": []}
    questions_by_split: dict[str, set[str]] = {name: set() for name in records}

    for index, row in enumerate(gsm_train):
        source_split = "train"
        target_split = "validation" if index in gsm_validation_indices else "train"
        question, rendered = _render_gsm8k(row)
        normalized = _normalized_question(question)
        if normalized in questions_by_split["train"] or normalized in questions_by_split["validation"]:
            raise FoundationCorpusBuildError("duplicate GSM8K question detected during split composition")
        questions_by_split[target_split].add(normalized)
        record_id = str(row.get("id") or f"train:{index:05d}")
        records[target_split].append(_record(
            source_ref="https://github.com/openai/grade-school-math",
            source_split=source_split, record_id=record_id,
            rights_evidence_ref=gsm_manifest["source"]["license_url"],
            text=rendered, split=target_split,
        ))

    for source_name, target_name in (("train", "train"), ("validation", "validation"), ("test", "held_out")):
        include_answer = source_name != "test"
        for row in csqa_splits[source_name]:
            question, rendered = _render_commonsenseqa(row, include_answer=include_answer)
            normalized = _normalized_question(question)
            if normalized in questions_by_split[target_name]:
                raise FoundationCorpusBuildError(
                    f"duplicate normalized question in composed {target_name} split"
                )
            questions_by_split[target_name].add(normalized)
            records[target_name].append(_record(
                source_ref="https://huggingface.co/datasets/tau/commonsense_qa",
                source_split=source_name, record_id=str(row["id"]),
                rights_evidence_ref="https://huggingface.co/datasets/tau/commonsense_qa",
                text=rendered, split=target_name,
            ))

    for source_name, target_name in (("train", "train"), ("dev", "validation")):
        for row in strategyqa_splits[source_name]:
            question, rendered = _render_strategyqa(row)
            normalized = _normalized_question(question)
            if normalized in questions_by_split[target_name]:
                raise FoundationCorpusBuildError(
                    f"duplicate normalized question in composed {target_name} split"
                )
            questions_by_split[target_name].add(normalized)
            records[target_name].append(_record(
                source_ref="https://github.com/eladsegal/strategyqa",
                source_split=source_name, record_id=row["qid"],
                rights_evidence_ref=strategyqa_manifest["source"]["license_url"],
                text=rendered, split=target_name,
            ))

    for index, row in enumerate(gsm_test):
        question, rendered = _render_gsm8k(row)
        normalized = _normalized_question(question)
        if normalized in questions_by_split["held_out"]:
            raise FoundationCorpusBuildError("GSM8K held-out question overlaps another held-out source")
        questions_by_split["held_out"].add(normalized)
        records["held_out"].append(_record(
            source_ref="https://github.com/openai/grade-school-math",
            source_split="test", record_id=str(row.get("id") or f"test:{index:05d}"),
            rights_evidence_ref=gsm_manifest["source"]["license_url"],
            text=rendered, split="held_out",
        ))

    records["train"].append(_record(
        source_ref="https://www.loc.gov/item/unk83015035/",
        source_split="single_item_full_text",
        record_id="unk83015035",
        rights_evidence_ref="https://www.loc.gov/item/unk83015035/",
        text="Source: John Torrey Morse, Thomas Jefferson (1884).\n\n" + loc_text,
        split="train",
    ))

    for split_name, rows in records.items():
        if not rows:
            raise FoundationCorpusBuildError(f"composed {split_name} split is empty")
        normalized_texts = [row["content_sha256"] for row in rows]
        if len(normalized_texts) != len(set(normalized_texts)):
            raise FoundationCorpusBuildError(f"exact duplicate rendered record in {split_name} split")

    # Cross-split question leakage is checked independently of source-level checks.
    cross_split_leakage = (
        (questions_by_split["train"] & questions_by_split["validation"]) |
        (questions_by_split["train"] & questions_by_split["held_out"]) |
        (questions_by_split["validation"] & questions_by_split["held_out"])
    )
    if cross_split_leakage:
        raise FoundationCorpusBuildError(
            f"exact normalized question leakage across composed splits: {len(cross_split_leakage)}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    split_metrics: dict[str, Any] = {}
    for split_name, rows in records.items():
        jsonl = b"".join(
            (json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
            for row in rows
        )
        text_bytes = ("\n\n".join(row["text"] for row in rows) + "\n").encode("utf-8")
        _write_atomic(output_dir / f"{split_name}.jsonl", jsonl)
        _write_atomic(output_dir / f"{split_name}.txt", text_bytes)
        split_metrics[split_name] = {
            "record_count": len(rows),
            "word_count": sum(len(row["text"].split()) for row in rows),
            "jsonl_bytes": len(jsonl),
            "jsonl_sha256": _sha256(jsonl),
            "training_text_bytes": len(text_bytes),
            "training_text_sha256": _sha256(text_bytes),
            "source_counts": dict(sorted(Counter(row["source_ref"] for row in rows).items())),
        }
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError:
            split_metrics[split_name]["parquet_status"] = "not_built_pyarrow_unavailable"
        else:
            table = pa.Table.from_pylist(rows)
            parquet_path = output_dir / f"{split_name}.parquet"
            temporary = output_dir / f"{split_name}.parquet.tmp"
            pq.write_table(table, temporary, compression="zstd")
            temporary.replace(parquet_path)
            # A successful writer call is not enough: reopen the artifact and
            # verify that the persisted Parquet rows round-trip exactly.
            try:
                restored = pq.read_table(parquet_path)
            except Exception as error:
                raise FoundationCorpusBuildError(
                    f"Parquet read-back failed for {split_name}: {type(error).__name__}"
                ) from error
            if restored.num_rows != len(rows) or restored.to_pylist() != rows:
                raise FoundationCorpusBuildError(
                    f"Parquet read-back content mismatch for {split_name}"
                )
            parquet_bytes = parquet_path.read_bytes()
            split_metrics[split_name]["parquet_status"] = "built"
            split_metrics[split_name]["parquet_bytes"] = len(parquet_bytes)
            split_metrics[split_name]["parquet_sha256"] = _sha256(parquet_bytes)

    manifest = {
        "schema_version": "aurions.foundation-corpus-candidate.v1",
        "built_from": {
            "gsm8k_staging_manifest_sha256": _sha256((gsm8k_dir / "staging-manifest.json").read_bytes()),
            "commonsenseqa_staging_manifest_sha256": _sha256((commonsenseqa_dir / "staging-manifest.json").read_bytes()),
            "strategyqa_staging_manifest_sha256": _sha256((strategyqa_dir / "staging-manifest.json").read_bytes()),
            "loc_staging_manifest_sha256": _sha256((loc_dir / "loc-unk83015035-staging-manifest.json").read_bytes()),
        },
        "sources": [
            {
                "source_ref": "https://github.com/openai/grade-school-math",
                "source_revision": gsm_manifest["source"]["commit"],
                "license": "MIT",
                "license_evidence_ref": gsm_manifest["source"]["license_url"],
                "license_digest": gsm_manifest["source"]["license_sha256"],
                "rights_state": "source_level_license_evidence_present_authorization_not_created",
            },
            {
                "source_ref": "https://huggingface.co/datasets/tau/commonsense_qa",
                "source_revision": csqa_manifest["source"]["revision"],
                "license": "MIT",
                "license_evidence_ref": "https://huggingface.co/datasets/tau/commonsense_qa",
                "license_digest": csqa_manifest["source"]["dataset_card_sha256"],
                "rights_state": "dataset_card_and_maintainer_evidence_present_authorization_not_created",
            },
            {
                "source_ref": "https://github.com/eladsegal/strategyqa",
                "source_revision": strategyqa_manifest["source"]["commit"],
                "license": "MIT",
                "license_evidence_ref": strategyqa_manifest["source"]["license_url"],
                "license_digest": strategyqa_manifest["source"]["license_sha256"],
                "rights_state": "pinned_repository_contains_official_train_dev_files_authorization_not_created",
            },
            {
                "source_ref": "https://www.loc.gov/item/unk83015035/",
                "source_revision": "unk83015035",
                "license": "Public Domain",
                "license_evidence_ref": "https://www.loc.gov/item/unk83015035/",
                "license_digest": _sha256(str(loc_manifest["source"]["rights_statement_text"]).encode("utf-8")),
                "rights_state": "item_specific_rights_evidence_present_authorization_not_created",
            },
        ],
        "splits": split_metrics,
        "split_policy": {
            "seed": seed,
            "gsm8k_validation_fraction": validation_fraction,
            "official_gsm8k_test": "held_out_never_training",
            "commonsenseqa_validation": "validation_never_training",
            "commonsenseqa_test": "blind_held_out_never_training",
            "loc_book": "train_only",
            "cross_split_exact_question_overlap": 0,
        },
        "quality_gates": {
            "source_byte_digests": "verified",
            "exact_duplicate_rendered_records": "zero_within_each_split",
            "exact_normalized_question_leakage": "zero_across_splits",
            "near_duplicate_review": "pending",
            "semantic_answer_verification": "pending",
            "benchmark_contamination_audit": "pending",
            "historical_bias_review": "pending",
            "independent_source_rights_review": "pending",
        },
        "governance": {
            "source_authorizations_created": False,
            "dataset_manifest_sealed": False,
            "dataset_admitted": False,
            "training_authorized": False,
            "real_training_started": False,
            "required_next_gate": "independent_review_then_director_source_authorization_and_sealed_manifest_admission",
        },
    }
    _write_json(output_dir / "candidate-manifest.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gsm8k-dir", type=Path, required=True)
    parser.add_argument("--commonsenseqa-dir", type=Path, required=True)
    parser.add_argument("--strategyqa-dir", type=Path, required=True)
    parser.add_argument("--loc-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=1729)
    parser.add_argument("--validation-fraction", type=float, default=0.10)
    args = parser.parse_args(argv)
    try:
        manifest = build_foundation_corpus(
            args.gsm8k_dir, args.commonsenseqa_dir, args.strategyqa_dir, args.loc_dir, args.output_dir,
            seed=args.seed, validation_fraction=args.validation_fraction,
        )
    except (FoundationCorpusBuildError, OSError, UnicodeDecodeError) as error:
        print(f"foundation corpus build failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "schema_version": manifest["schema_version"],
        "splits": {name: {
            "records": data["record_count"],
            "words": data["word_count"],
            "training_text_sha256": data["training_text_sha256"],
            "parquet_status": data["parquet_status"],
        } for name, data in manifest["splits"].items()},
        "dataset_admitted": False,
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
