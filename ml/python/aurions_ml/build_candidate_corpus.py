"""Build a unified, unadmitted AURIONS Foundation Corpus v1 candidate package.

Consumes pinned source-staging artifacts, verifies every source digest, converts
rows into strict candidate records, copies the exact source artifacts and
rights evidence, and runs privacy/duplicate screening. It never creates source
authorizations, AdmissionResults, a sealed manifest, or training inputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aurions_ml.candidate_corpus import (
    from_gsm8k,
    from_loc_book,
    from_openalex,
    from_strategyqa,
    from_wikidata,
    write_candidate_jsonl,
)
from aurions_ml.corpus_quality import screen_corpus, screen_privacy_signals

_SPLITS = ("train", "validation", "held_out")


class CandidateBuildError(RuntimeError):
    """Candidate package construction failed closed."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(raw: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CandidateBuildError(f"{label} is not valid UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise CandidateBuildError(f"{label} must be a JSON object")
    return value


def _lines(raw: bytes, label: str) -> list[dict[str, Any]]:
    rows = []
    for index, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            raise CandidateBuildError(f"{label} contains blank line {index}")
        row = _json(line, f"{label} line {index}")
        rows.append(row)
    return rows


def _zip(path: Path) -> zipfile.ZipFile:
    if not path.is_file():
        raise CandidateBuildError(f"missing source artifact: {path}")
    return zipfile.ZipFile(path, "r")


def _entry(archive: zipfile.ZipFile, name: str) -> bytes:
    try:
        return archive.read(name)
    except KeyError as error:
        raise CandidateBuildError(f"source artifact is missing {name}") from error


def _copy_evidence(output: Path, relative: str, raw: bytes) -> str:
    destination = output / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(raw)
    return relative

def _verify_evidence(raw: bytes, expected_sha256: str, label: str) -> None:
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise CandidateBuildError(f"{label}: expected SHA-256 is malformed")
    actual = _sha256(raw)
    if actual != expected_sha256:
        raise CandidateBuildError(f"{label}: evidence digest mismatch")




def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text, flags=re.UNICODE))


def _origin(method: str, reference: str, acquired_at: str) -> dict[str, str]:
    return {
        "acquisition_method": method,
        "origin_ref": reference,
        "acquired_at": acquired_at,
    }


def _source_entry(
    *,
    source_id: str,
    source_ref: str,
    source_content_sha256: str,
    split: str,
    artifact_path: str,
    artifact_bytes: bytes,
    license_ref: str,
    license_sha256: str,
    origin: dict[str, str],
    transformations: list[str],
    record_count: int,
) -> dict[str, Any]:
    if _sha256(artifact_bytes) != source_content_sha256:
        raise CandidateBuildError(f"{source_id}: source artifact digest does not match manifest")
    if split not in _SPLITS:
        raise CandidateBuildError(f"{source_id}: invalid split")
    if not license_ref or not re.fullmatch(r"[0-9a-f]{64}", license_sha256):
        raise CandidateBuildError(f"{source_id}: licence/terms evidence is incomplete")
    return {
        "source_id": source_id,
        "source_ref": source_ref,
        "source_content_sha256": source_content_sha256,
        "source_artifact_file": artifact_path,
        "source_artifact_size_bytes": len(artifact_bytes),
        "split": split,
        "license_or_terms_ref": license_ref,
        "license_or_terms_sha256": license_sha256,
        "source_origin": origin,
        "transformation_refs": transformations,
        "record_count": record_count,
        "authorization_state": "not_created",
        "admission_state": "not_admitted",
    }


def _write_json(path: Path, value: Any) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(raw)
    temporary.replace(path)
    return _sha256(raw)



def _append_reasoning_source_candidates(
    archive: zipfile.ZipFile,
    *,
    output: Path,
    candidates: dict[str, list[dict[str, Any]]],
    sources: list[dict[str, Any]],
    rights_evidence: dict[str, str],
) -> dict[str, Any]:
    manifest_raw = _entry(archive, "staging-manifest.json")
    manifest = _json(manifest_raw, "reasoning source staging manifest")
    if manifest.get("schema_version") != "aurions.reasoning-source-staging.v1":
        raise CandidateBuildError("reasoning source staging schema is unsupported")
    review_state = manifest.get("review_state", {})
    if review_state.get("source_authorization") != "not_created" or \
        review_state.get("dataset_admission") != "not_admitted" or \
        review_state.get("training_authorized") is not False:
        raise CandidateBuildError("reasoning source artifact is not in the required unadmitted state")

    aqua = manifest.get("sources", {}).get("aqua_rat", {})
    svamp = manifest.get("sources", {}).get("svamp", {})
    aqua_repo = aqua.get("repository")
    aqua_commit = aqua.get("commit")
    svamp_repo = svamp.get("repository")
    svamp_commit = svamp.get("commit")
    if not all(isinstance(value, str) and value for value in (aqua_repo, aqua_commit, svamp_repo, svamp_commit)):
        raise CandidateBuildError("reasoning source repository identity is incomplete")
    aqua_license = _entry(archive, "source-artifacts/aqua-rat/LICENSE")
    svamp_license = _entry(archive, "source-artifacts/svamp/LICENSE")
    _verify_evidence(aqua_license, aqua.get("license_evidence_sha256"), "AQuA-RAT repository LICENSE")
    _verify_evidence(svamp_license, svamp.get("license_evidence_sha256"), "SVAMP repository LICENSE")
    _copy_evidence(output, "rights-evidence/reasoning-aqua-rat-LICENSE", aqua_license)
    _copy_evidence(output, "rights-evidence/reasoning-svamp-LICENSE", svamp_license)
    rights_evidence["reasoning_aqua_rat_repository_license_notice"] = _sha256(aqua_license)
    rights_evidence["reasoning_svamp_repository_license"] = _sha256(svamp_license)

    candidate_bytes = {}
    for split in _SPLITS:
        raw = _entry(archive, f"{split}.jsonl")
        meta = manifest.get("candidate_outputs", {}).get(split, {})
        _verify_evidence(raw, meta.get("sha256"), f"reasoning {split} candidate JSONL")
        rows = _lines(raw, f"reasoning {split} candidate JSONL")
        if len(rows) != meta.get("record_count"):
            raise CandidateBuildError(f"reasoning {split}: candidate count does not match staging manifest")
        candidate_bytes[split] = rows
        _copy_evidence(output, f"source-artifacts/reasoning/candidates-{split}.jsonl", raw)

    source_artifacts = {
        "aqua_train": ("train", "train", "train.json"),
        "aqua_dev": ("dev", "validation", "dev.json"),
        "aqua_test": ("test", "held_out", "test.json"),
    }
    aqua_candidate_rows: dict[str, list[dict[str, Any]]] = {
        "train": [], "validation": [], "held_out": []
    }
    for key, (source_split, target_split, filename) in source_artifacts.items():
        split_meta = aqua.get("splits", {}).get(source_split, {})
        raw = _entry(archive, f"source-artifacts/aqua-rat/{filename}")
        digest = split_meta.get("sha256")
        _verify_evidence(raw, digest, f"AQuA-RAT {source_split} source artifact")
        source_ref = f"{aqua_repo}/tree/{aqua_commit}#{filename}"
        selected = [
            row for row in candidate_bytes[target_split]
            if row.get("record_id", "").startswith("aqua-rat-")
        ]
        for row in selected:
            if row.get("source_ref") != source_ref or \
                row.get("source_content_sha256") != digest or row.get("split") != target_split:
                raise CandidateBuildError(f"AQuA-RAT {source_split}: candidate provenance/split mismatch")
        if len(selected) != split_meta.get("record_count"):
            raise CandidateBuildError(f"AQuA-RAT {source_split}: candidate count mismatch")
        aqua_candidate_rows[target_split].extend(selected)
        artifact_path = f"source-artifacts/reasoning/aqua-rat/{filename}"
        _copy_evidence(output, artifact_path, raw)
        license_ref = f"{aqua_repo}/blob/{aqua_commit}/LICENSE"
        sources.append(_source_entry(
            source_id=f"aqua-rat-{source_split}",
            source_ref=source_ref,
            source_content_sha256=digest,
            split=target_split,
            artifact_path=artifact_path,
            artifact_bytes=raw,
            license_ref=license_ref,
            license_sha256=aqua["license_evidence_sha256"],
            origin=_origin(
                "pinned GitHub source checkout with deterministic split, duplicate, OCR and rationale screening",
                f"{aqua_repo}/tree/{aqua_commit}#{filename}",
                manifest["staged_at_utc"],
            ),
            transformations=[
                "aqua-rat-original-official-split-v1",
                "aqua-rat-normalized-question-dedup-v1",
                "aqua-rat-same-correct-answer-deduplication-v1",
                "aqua-rat-conflicting-answer-exclusion-v1",
                "aqua-rat-cross-split-exact-question-exclusion-v1",
                "aqua-rat-ocr-control-token-exclusion-v1",
                "aqua-rat-terminal-rationale-answer-mismatch-exclusion-v1",
            ],
            record_count=len(selected),
        ))

    svamp_raw = _entry(archive, "source-artifacts/svamp/SVAMP.json")
    svamp_digest = svamp.get("file_sha256")
    _verify_evidence(svamp_raw, svamp_digest, "SVAMP source artifact")
    svamp_ref = f"{svamp_repo}/tree/{svamp_commit}/SVAMP.json"
    svamp_rows = [
        row for row in candidate_bytes["held_out"]
        if row.get("record_id", "").startswith("svamp-")
    ]
    for row in svamp_rows:
        if row.get("source_ref") != svamp_ref or \
            row.get("source_content_sha256") != svamp_digest or row.get("split") != "held_out":
            raise CandidateBuildError("SVAMP candidate provenance/split mismatch")
    if len(svamp_rows) != svamp.get("equation_answer_verified_count"):
        raise CandidateBuildError("SVAMP verified candidate count mismatch")
    classified_candidate_count = (
        sum(len(rows) for rows in aqua_candidate_rows.values()) + len(svamp_rows)
    )
    expected_candidate_count = sum(
        manifest.get("candidate_outputs", {}).get(split, {}).get("record_count", -1)
        for split in _SPLITS
    )
    if classified_candidate_count != expected_candidate_count:
        raise CandidateBuildError("reasoning candidate package contains unclassified or missing records")
    candidates["train"].extend(aqua_candidate_rows["train"])
    candidates["validation"].extend(aqua_candidate_rows["validation"])
    candidates["held_out"].extend(aqua_candidate_rows["held_out"])
    candidates["held_out"].extend(svamp_rows)
    svamp_artifact = "source-artifacts/reasoning/svamp/SVAMP.json"
    _copy_evidence(output, svamp_artifact, svamp_raw)
    sources.append(_source_entry(
        source_id="svamp-evaluation-only",
        source_ref=svamp_ref,
        source_content_sha256=svamp_digest,
        split="held_out",
        artifact_path=svamp_artifact,
        artifact_bytes=svamp_raw,
        license_ref=f"{svamp_repo}/blob/{svamp_commit}/LICENSE",
        license_sha256=svamp["license_evidence_sha256"],
        origin=_origin(
            "pinned GitHub evaluation-only challenge source with arithmetic equation verification",
            svamp_ref,
            manifest["staged_at_utc"],
        ),
        transformations=[
            "svamp-official-challenge-set-preserved-held-out-v1",
            "svamp-safe-arithmetic-expression-evaluation-v1",
            "svamp-equation-answer-mismatch-exclusion-v1",
        ],
        record_count=len(svamp_rows),
    ))

    for name in (
        "staging-manifest.json",
        "aqua-rat-duplicate-review.json",
        "privacy-signal-review.json",
        "quality-screen.json",
        "svamp-rejected-records.json",
    ):
        raw = _entry(archive, name)
        destination = (
            "source-artifacts/reasoning/staging-manifest.json"
            if name == "staging-manifest.json"
            else f"quality-reports/reasoning-{name}"
        )
        _copy_evidence(output, destination, raw)
    return {
        "staging_manifest_sha256": _sha256(manifest_raw),
        "candidate_zip_schema": manifest["schema_version"],
        "aqua_rat": {
            split: manifest["sources"]["aqua_rat"]["splits"][split]["record_count"]
            for split in ("train", "dev", "test")
        },
        "svamp_held_out_verified_count": len(svamp_rows),
        "privacy_signal_count": manifest["review_artifacts"]["privacy_signal_count"],
        "rationale_mismatch_count": manifest["review_artifacts"]["rationale_answer_mismatch_count"],
        "aqua_quality_screen_state": manifest["quality_screen"]["approval_state"],
        "rights_scope_review_required": True,
    }



def _exclude_privacy_flagged_candidates(
    *,
    candidates: dict[str, list[dict[str, Any]]],
    sources: list[dict[str, Any]],
    output: Path,
) -> dict[str, Any]:
    all_records = [record for split in _SPLITS for record in candidates[split]]
    privacy_scan = screen_privacy_signals(
        ({"record_id": record["record_id"], "text": record["text"]} for record in all_records),
        max_records=100_000,
    )
    flagged = {
        item["record_id"]: item["signal_counts"]
        for item in privacy_scan["privacy_flags"]
    }
    source_lookup = {
        (source["source_ref"], source["split"]): source
        for source in sources
    }
    exclusions = []
    excluded_counts: Counter[str] = Counter()
    for split in _SPLITS:
        kept = []
        for record in candidates[split]:
            record_id = record["record_id"]
            if record_id not in flagged:
                kept.append(record)
                continue
            source = source_lookup.get((record.get("source_ref"), split))
            if source is None:
                raise CandidateBuildError(f"{record_id}: privacy-flagged record has no source inventory entry")
            excluded_counts[source["source_id"]] += 1
            exclusions.append({
                "record_id": record_id,
                "split": split,
                "source_id": source["source_id"],
                "signal_categories": sorted(flagged[record_id]),
                "signal_counts": flagged[record_id],
                "action": "excluded_from_unified_candidate_package",
                "reason": "privacy pattern signal; conservative exclusion without assuming whether the value is public or private",
                "independent_review_required": True,
            })
        candidates[split] = kept

    if len(exclusions) != len(flagged):
        raise CandidateBuildError("not all privacy signals were mapped to candidate records")
    for source in sources:
        removed = excluded_counts[source["source_id"]]
        source["pre_privacy_filter_record_count"] = source["record_count"]
        source["privacy_flagged_excluded_record_count"] = removed
        source["record_count"] -= removed
        if removed:
            source["transformation_refs"] = list(source["transformation_refs"]) + [
                "privacy-pattern-signal-conservative-exclusion-v1"
            ]

    report_path = output / "quality-reports/privacy-excluded-records.json"
    report_sha = _write_json(report_path, {
        "schema_version": "aurions.privacy-exclusion-report.v1",
        "record_count_scanned": privacy_scan["record_count"],
        "excluded_record_count": len(exclusions),
        "exclusions": sorted(exclusions, key=lambda item: (item["split"], item["record_id"])),
        "approval_state": "exclusions_applied; independent review and source authorization still required",
        "limitations": privacy_scan["limitations"],
    })
    return {
        "record_count_scanned": privacy_scan["record_count"],
        "excluded_record_count": len(exclusions),
        "source_exclusion_counts": dict(sorted(excluded_counts.items())),
        "report": "quality-reports/privacy-excluded-records.json",
        "report_sha256": report_sha,
        "policy": "exclude every record flagged by the privacy regex pass; preserve source bytes and signal evidence; do not infer public/private status",
    }


def build_candidate_package(
    *,
    loc_zip: Path,
    gsm8k_zip: Path,
    strategyqa_zip: Path,
    wikidata_zip: Path,
    openalex_zip: Path,
    oasst_zip: Path,
    reasoning_zip: Path,
    output_dir: Path,
    inputs_manifest: Path | None = None,
) -> dict[str, Any]:
    output = Path(output_dir)
    if output.exists() and any(output.iterdir()):
        raise CandidateBuildError("output directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    source_dir = output / "source-artifacts"
    evidence_dir = output / "rights-evidence"

    archives = {
        "loc": _zip(Path(loc_zip)),
        "gsm8k": _zip(Path(gsm8k_zip)),
        "strategyqa": _zip(Path(strategyqa_zip)),
        "wikidata": _zip(Path(wikidata_zip)),
        "openalex": _zip(Path(openalex_zip)),
        "oasst1": _zip(Path(oasst_zip)),
        "reasoning": _zip(Path(reasoning_zip)),
    }
    input_artifacts = {}
    for name, path in (
        ("loc", loc_zip),
        ("gsm8k", gsm8k_zip),
        ("strategyqa", strategyqa_zip),
        ("wikidata", wikidata_zip),
        ("openalex", openalex_zip),
        ("oasst1", oasst_zip),
        ("reasoning", reasoning_zip),
    ):
        raw = Path(path).read_bytes()
        input_artifacts[name] = {"zip_sha256": _sha256(raw), "zip_size_bytes": len(raw)}
    if inputs_manifest is not None:
        input_artifacts["workflow_artifact_ids"] = _json(Path(inputs_manifest).read_bytes(), "inputs manifest")

    candidates: dict[str, list[dict[str, Any]]] = {split: [] for split in _SPLITS}
    sources: list[dict[str, Any]] = []
    rights_evidence: dict[str, str] = {}

    try:
        # LOC historical prose
        loc = archives["loc"]
        loc_manifest_name = "loc-unk83015035-staging-manifest.json"
        loc_manifest = _json(_entry(loc, loc_manifest_name), "LOC staging manifest")
        loc_text = _entry(loc, "loc-unk83015035-clean.txt")
        loc_digest = loc_manifest["derived_text"]["clean_sha256"]
        loc_ref = loc_manifest["source"]["source_ref"]
        loc_rights_ref = loc_manifest["source"]["rights_evidence_url"]
        loc_rights_digest = loc_manifest["source"]["rights_statement_sha256"]
        _verify_evidence(
            loc_manifest["source"]["rights_statement_text"].encode("utf-8"),
            loc_rights_digest,
            "LOC rights statement",
        )
        loc_origin = _origin(
            "LOC item OCR download and deterministic text cleanup",
            loc_manifest["source"]["text_url"],
            loc_manifest["acquired_at_utc"],
        )
        loc_artifact = "source-artifacts/loc/loc-unk83015035-clean.txt"
        _copy_evidence(output, loc_artifact, loc_text)
        sources.append(_source_entry(
            source_id="loc-thomas-jefferson-clean",
            source_ref=loc_ref,
            source_content_sha256=loc_digest,
            split="train",
            artifact_path=loc_artifact,
            artifact_bytes=loc_text,
            license_ref=loc_rights_ref,
            license_sha256=loc_rights_digest,
            origin=loc_origin,
            transformations=[loc_manifest["derived_text"]["transformation_version"]],
            record_count=1,
        ))
        candidates["train"].append(from_loc_book(
            loc_text.decode("utf-8"),
            source_id=loc_manifest["source"]["source_item_id"],
            source_ref=loc_ref,
            source_content_sha256=loc_digest,
        ))
        _copy_evidence(output, "rights-evidence/loc-staging-manifest.json", _entry(loc, loc_manifest_name))
        rights_evidence["loc_rights_statement"] = _write_json(
            evidence_dir / "loc-rights-statement.json",
            {
                "rights_statement_text": loc_manifest["source"]["rights_statement_text"],
                "rights_statement_sha256": loc_rights_digest,
                "rights_evidence_url": loc_rights_ref,
            },
        )

        # GSM8K arithmetic reasoning
        gsm = archives["gsm8k"]
        gsm_manifest_raw = _entry(gsm, "staging-manifest.json")
        gsm_manifest = _json(gsm_manifest_raw, "GSM8K staging manifest")
        gsm_source = gsm_manifest["source"]
        gsm_license = _entry(gsm, "LICENSE")
        gsm_readme = _entry(gsm, "README.md")
        _verify_evidence(gsm_license, gsm_source["license_sha256"], "GSM8K LICENSE")
        _verify_evidence(gsm_readme, gsm_source["readme_sha256"], "GSM8K README")
        _copy_evidence(output, "rights-evidence/gsm8k-LICENSE", gsm_license)
        _copy_evidence(output, "rights-evidence/gsm8k-README.md", gsm_readme)
        for source_split, target_split in (("train", "train"), ("test", "held_out")):
            filename = f"{source_split}.jsonl"
            raw = _entry(gsm, filename)
            split_meta = gsm_manifest["splits"][source_split]
            digest = split_meta["sha256"]
            rows = _lines(raw, f"GSM8K {source_split}")
            source_ref = f"urn:aurions:source:gsm8k@{gsm_source['commit']}:{source_split}"
            artifact_path = f"source-artifacts/gsm8k/{filename}"
            _copy_evidence(output, artifact_path, raw)
            origin = _origin(
                "pinned GitHub dataset repository split acquisition",
                f"{gsm_source['repository']}/tree/{gsm_source['commit']}#{filename}",
                gsm_manifest["staged_at_utc"],
            )
            sources.append(_source_entry(
                source_id=f"gsm8k-{source_split}",
                source_ref=source_ref,
                source_content_sha256=digest,
                split=target_split,
                artifact_path=artifact_path,
                artifact_bytes=raw,
                license_ref=gsm_source["license_url"],
                license_sha256=gsm_source["license_sha256"],
                origin=origin,
                transformations=["gsm8k-preserved-official-split-v1", "gsm8k-arithmetic-annotation-verification-v1"],
                record_count=len(rows),
            ))
            candidates[target_split].extend(
                from_gsm8k(row, source_ref=source_ref, source_content_sha256=digest, split=target_split)
                for row in rows
            )
        _copy_evidence(output, "rights-evidence/gsm8k-staging-manifest.json", gsm_manifest_raw)

        # StrategyQA multi-hop reasoning
        strategy = archives["strategyqa"]
        strategy_manifest_raw = _entry(strategy, "staging-manifest.json")
        strategy_manifest = _json(strategy_manifest_raw, "StrategyQA staging manifest")
        strategy_source = strategy_manifest["source"]
        strategy_license = _entry(strategy, "LICENSE")
        strategy_readme = _entry(strategy, "README.md")
        _verify_evidence(strategy_license, strategy_source["license_sha256"], "StrategyQA LICENSE")
        _verify_evidence(strategy_readme, strategy_source["readme_sha256"], "StrategyQA README")
        _copy_evidence(output, "rights-evidence/strategyqa-LICENSE", strategy_license)
        _copy_evidence(output, "rights-evidence/strategyqa-README.md", strategy_readme)
        for source_split, target_split, filename in (
            ("train", "train", "train-allowed.jsonl"),
            ("dev", "validation", "dev-allowed.jsonl"),
            ("test", "held_out", "test-allowed.jsonl"),
        ):
            raw = _entry(strategy, filename)
            split_meta = strategy_manifest["splits"][source_split]
            digest = split_meta["staged_jsonl_sha256"]
            rows = _lines(raw, f"StrategyQA {source_split}")
            source_ref = f"urn:aurions:source:strategyqa@{strategy_source['commit']}:{source_split}-allowed"
            artifact_path = f"source-artifacts/strategyqa/{filename}"
            _copy_evidence(output, artifact_path, raw)
            origin_ref = (
                strategy_source["official_test_archive_url"]
                if source_split == "test"
                else f"{strategy_source['repository']}/tree/{strategy_source['commit']}#{source_split}"
            )
            origin = _origin(
                "pinned StrategyQA repository/archive field-allowlist staging",
                origin_ref,
                strategy_manifest["staged_at_utc"],
            )
            sources.append(_source_entry(
                source_id=f"strategyqa-{source_split}",
                source_ref=source_ref,
                source_content_sha256=digest,
                split=target_split,
                artifact_path=artifact_path,
                artifact_bytes=raw,
                license_ref=strategy_source["license_url"],
                license_sha256=strategy_source["license_sha256"],
                origin=origin,
                transformations=[
                    "strategyqa-four-field-allowlist-v1",
                    "strategyqa-multi-step-filter-v1",
                    "strategyqa-duplicate-conflict-handling-v1",
                ] + (["strategyqa-official-blind-test-member-extraction-v1"] if source_split == "test" else []),
                record_count=len(rows),
            ))
            candidates[target_split].extend(
                from_strategyqa(row, source_ref=source_ref, source_content_sha256=digest, split=target_split)
                for row in rows
            )
        _copy_evidence(output, "rights-evidence/strategyqa-staging-manifest.json", strategy_manifest_raw)
        _copy_evidence(output, "rights-evidence/strategyqa-duplicate-review.json", _entry(strategy, "duplicate-review.json"))

        # Wikidata CC0 structured knowledge
        wikidata = archives["wikidata"]
        wikidata_manifest_raw = _entry(wikidata, "staging-manifest.json")
        wikidata_manifest = _json(wikidata_manifest_raw, "Wikidata staging manifest")
        wikidata_source = wikidata_manifest["source"]
        wikidata_raw = _entry(wikidata, "wikidata-structured.jsonl")
        wikidata_digest = wikidata_manifest["sample"]["jsonl_sha256"]
        wikidata_rows = _lines(wikidata_raw, "Wikidata structured claims")
        wikidata_ref = f"urn:aurions:source:wikidata:query:{wikidata_source['query_sha256']}"
        wikidata_artifact = "source-artifacts/wikidata/wikidata-structured.jsonl"
        _copy_evidence(output, wikidata_artifact, wikidata_raw)
        sources.append(_source_entry(
            source_id="wikidata-structured-claims",
            source_ref=wikidata_ref,
            source_content_sha256=wikidata_digest,
            split="train",
            artifact_path=wikidata_artifact,
            artifact_bytes=wikidata_raw,
            license_ref=wikidata_source["license_url"],
            license_sha256=wikidata_source["license_evidence_sha256"],
            origin=_origin(
                "Wikidata SPARQL and entity API structured-data query",
                f"{wikidata_source['sparql_endpoint']}#query-sha256={wikidata_source['query_sha256']}",
                wikidata_manifest["staged_at_utc"],
            ),
            transformations=["wikidata-english-label-description-v1", "wikidata-referenced-nondeprecated-claims-only-v1"],
            record_count=len(wikidata_rows),
        ))
        candidates["train"].extend(
            from_wikidata(row, source_ref=wikidata_ref, source_content_sha256=wikidata_digest)
            for row in wikidata_rows
        )
        _copy_evidence(output, "rights-evidence/wikidata-staging-manifest.json", wikidata_manifest_raw)
        wikidata_license = _entry(wikidata, "wikidata-license-source.txt")
        _verify_evidence(wikidata_license, wikidata_source["license_evidence_sha256"], "Wikidata licence evidence")
        _copy_evidence(output, "rights-evidence/wikidata-license-source.txt", wikidata_license)

        # OpenAlex CC0 scholarly metadata
        openalex = archives["openalex"]
        openalex_manifest_raw = _entry(openalex, "staging-manifest.json")
        openalex_manifest = _json(openalex_manifest_raw, "OpenAlex staging manifest")
        openalex_source = openalex_manifest["source"]
        openalex_raw = _entry(openalex, "openalex-works.jsonl")
        openalex_digest = openalex_manifest["sample"]["jsonl_sha256"]
        openalex_rows = _lines(openalex_raw, "OpenAlex works")
        openalex_ref = f"urn:aurions:source:openalex:query:{openalex_source['query_sha256']}"
        openalex_artifact = "source-artifacts/openalex/openalex-works.jsonl"
        _copy_evidence(output, openalex_artifact, openalex_raw)
        sources.append(_source_entry(
            source_id="openalex-scholarly-metadata",
            source_ref=openalex_ref,
            source_content_sha256=openalex_digest,
            split="train",
            artifact_path=openalex_artifact,
            artifact_bytes=openalex_raw,
            license_ref=openalex_source["license_url"],
            license_sha256=openalex_source["license_evidence_sha256"],
            origin=_origin(
                "OpenAlex unauthenticated public API metadata query",
                f"{openalex_source['api_url']}#query-sha256={openalex_source['query_sha256']}",
                openalex_manifest["staged_at_utc"],
            ),
            transformations=["openalex-metadata-only-field-allowlist-v1", "openalex-author-abstract-and-mag-snapshot-exclusion-v1"],
            record_count=len(openalex_rows),
        ))
        candidates["train"].extend(
            from_openalex(row, source_ref=openalex_ref, source_content_sha256=openalex_digest)
            for row in openalex_rows
        )
        _copy_evidence(output, "rights-evidence/openalex-staging-manifest.json", openalex_manifest_raw)
        openalex_license = _entry(openalex, "openalex-license-evidence.html")
        _verify_evidence(openalex_license, openalex_source["license_evidence_sha256"], "OpenAlex licence evidence")
        _copy_evidence(output, "rights-evidence/openalex-license-evidence.html", openalex_license)

        # OASST1 human conversation and rating signals (already converted)
        oasst = archives["oasst1"]
        oasst_manifest_raw = _entry(oasst, "staging-manifest.json")
        oasst_manifest = _json(oasst_manifest_raw, "OASST1 staging manifest")
        oasst_splits = oasst_manifest["splits"]
        _copy_evidence(output, "rights-evidence/oasst1-staging-manifest.json", oasst_manifest_raw)
        oasst_license = _entry(oasst, "LICENSE")
        oasst_readme = _entry(oasst, "README.md")
        _verify_evidence(oasst_license, oasst_manifest["license"]["license_sha256"], "OASST1 LICENSE")
        _verify_evidence(oasst_readme, oasst_manifest["dataset_card"]["sha256"], "OASST1 dataset card")
        _copy_evidence(output, "rights-evidence/oasst1-LICENSE", oasst_license)
        _copy_evidence(output, "rights-evidence/oasst1-README.md", oasst_readme)
        for split in _SPLITS:
            source_meta = oasst_splits[split]
            source_raw = _entry(oasst, source_meta["source_artifact_file"])
            candidate_raw = _entry(oasst, source_meta["candidate_artifact_file"])
            if _sha256(source_raw) != source_meta["source_content_sha256"]:
                raise CandidateBuildError(f"OASST1 {split} source digest mismatch")
            if _sha256(candidate_raw) != source_meta["candidate_content_sha256"]:
                raise CandidateBuildError(f"OASST1 {split} candidate digest mismatch")
            source_artifact = f"source-artifacts/oasst1/filtered-messages-{split}.jsonl"
            _copy_evidence(output, source_artifact, source_raw)
            source_origin = oasst_manifest["origin"]
            sources.append(_source_entry(
                source_id=f"oasst1-{split}",
                source_ref=source_meta["source_ref"],
                source_content_sha256=source_meta["source_content_sha256"],
                split=split,
                artifact_path=source_artifact,
                artifact_bytes=source_raw,
                license_ref=oasst_manifest["license"]["license_ref"],
                license_sha256=oasst_manifest["license"]["license_sha256"],
                origin=source_origin,
                transformations=oasst_manifest["transformations"],
                record_count=source_meta["source_artifact_record_count"],
            ))
            candidates[split].extend(_lines(candidate_raw, f"OASST1 {split} candidates"))
            _copy_evidence(output, f"source-artifacts/oasst1/candidates-{split}.jsonl", candidate_raw)
            quality_raw = _entry(oasst, f"quality-screen-{split}.json")
            _copy_evidence(output, f"quality-reports/oasst1-{split}.json", quality_raw)

        # AQuA-RAT math reasoning and SVAMP evaluation-only challenge set.
        reasoning_summary = _append_reasoning_source_candidates(
            archives["reasoning"],
            output=output,
            candidates=candidates,
            sources=sources,
            rights_evidence=rights_evidence,
        )

        # Preserve source manifests and original input artifact hashes.
        for name, archive in archives.items():
            manifest_name = (
                "loc-unk83015035-staging-manifest.json" if name == "loc" else "staging-manifest.json"
            )
            _copy_evidence(
                output,
                f"source-artifacts/manifests/{name}-staging-manifest.json",
                _entry(archive, manifest_name),
            )
    finally:
        for archive in archives.values():
            archive.close()

    # Validate source-level split isolation before any candidate output is written.
    source_split: dict[str, str] = {}
    digest_split: dict[str, str] = {}
    for source in sources:
        previous = source_split.setdefault(source["source_ref"], source["split"])
        if previous != source["split"]:
            raise CandidateBuildError("one source_ref crosses dataset splits")
        previous_digest = digest_split.setdefault(source["source_content_sha256"], source["split"])
        if previous_digest != source["split"]:
            raise CandidateBuildError("one source content digest crosses dataset splits")

    result_by_split: dict[str, dict[str, Any]] = {}
    for split in _SPLITS:
        candidate_path = output / f"candidates-{split}.jsonl"
        result = write_candidate_jsonl(candidates[split], candidate_path)
        candidate_bytes = candidate_path.read_bytes()
        records = _lines(candidate_bytes, f"combined {split} candidate file")
        word_count = sum(_word_count(record["text"]) for record in records)
        screening = screen_corpus(
            ({"record_id": record["record_id"], "text": record["text"]} for record in records),
            max_candidate_pairs=3_000_000,
            max_band_document_frequency=500,
        )
        screening_path = output / f"quality-screen-{split}.json"
        _write_json(screening_path, screening)
        source_rows = [item for item in sources if item["split"] == split]
        source_summaries = [
            {
                "source_id": item["source_id"],
                "source_ref": item["source_ref"],
                "source_content_sha256": item["source_content_sha256"],
                "record_count": item["record_count"],
            }
            for item in source_rows
        ]
        result.update({
            "word_like_units": word_count,
            "source_count": len(source_rows),
            "quality_report": screening_path.name,
            "quality_report_sha256": _sha256(screening_path.read_bytes()),
            "quality_screen_state": screening["approval_state"],
            "source_summaries": source_summaries,
        })
        # Replace the initial candidate output metadata with the enriched form.
        candidates[split] = records
        if result["record_count"] != len(records):
            raise CandidateBuildError(f"{split}: candidate count changed during validation")
        candidates[split] = records
        if not result["record_count"]:
            raise CandidateBuildError(f"{split}: candidate split is empty")
        result_by_split[split] = result

    all_records = [record for split in _SPLITS for record in candidates[split]]
    record_split = {
        record["record_id"]: split
        for split in _SPLITS
        for record in candidates[split]
    }
    all_screen = screen_corpus(
        ({"record_id": record["record_id"], "text": record["text"]} for record in all_records),
        max_candidate_pairs=3_000_000,
        max_band_document_frequency=500,
    )
    corpus_quality_path = output / "quality-screen-corpus.json"
    _write_json(corpus_quality_path, all_screen)

    cross_split_exact_groups = [
        group for group in all_screen["exact_duplicate_groups"]
        if len({record_split[record_id] for record_id in group["record_ids"]}) > 1
    ]
    cross_split_near_pairs = [
        pair for pair in all_screen["near_duplicate_pairs"]
        if len({record_split[record_id] for record_id in pair["record_ids"]}) > 1
    ]
    cross_split_coverage_complete = (
        all_screen["scan_complete"]
        and not all_screen["records_below_near_duplicate_minimum_length"]
    )
    cross_split_report = {
        "schema_version": "aurions.cross-split-contamination-screen.v1",
        "split_policy": "source-disjoint split artifacts; exact and SimHash near-duplicate comparisons across distinct splits",
        "scan_complete": all_screen["scan_complete"],
        "coverage_complete": cross_split_coverage_complete,
        "records_below_near_duplicate_minimum_length": len(
            all_screen["records_below_near_duplicate_minimum_length"]
        ),
        "cross_split_exact_duplicate_group_count": len(cross_split_exact_groups),
        "cross_split_exact_duplicate_groups": cross_split_exact_groups,
        "cross_split_near_duplicate_pair_count": len(cross_split_near_pairs),
        "cross_split_near_duplicate_pairs": cross_split_near_pairs,
        "approval_state": (
            "blocked_pending_review"
            if cross_split_exact_groups or cross_split_near_pairs or not cross_split_coverage_complete
            else "no_cross_split_duplicates_detected_not_clearance"
        ),
        "limitations": [
            "SimHash is heuristic and can miss semantic or paraphrased contamination.",
            "Records below the near-duplicate minimum length are not covered by the near-duplicate comparison.",
            "A clean report is not benchmark-contamination clearance or source authorization.",
        ],
    }
    cross_split_path = output / "cross-split-contamination.json"
    _write_json(cross_split_path, cross_split_report)

    source_summary = {
        "source_count": len(sources),
        "sources": sources,
        "split_source_counts": {
            split: sum(1 for source in sources if source["split"] == split)
            for split in _SPLITS
        },
    }
    manifest = {
        "schema_version": "aurions.foundation-corpus-candidate-package.v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "corpus": "AURIONS Foundation Corpus v1",
        "language_scope": ["en"],
        "source_policy": "candidate sources with captured repository/source license evidence; dataset-content rights scope, independent review and owner authorization remain pending",
        "input_artifacts": input_artifacts,
        "source_inventory": source_summary,
        "reasoning_source_staging": reasoning_summary,
        "rights_evidence": rights_evidence,
        "splits": {
            split: {
                "record_count": result_by_split[split]["record_count"],
                "size_bytes": result_by_split[split]["size_bytes"],
                "candidate_jsonl_sha256": result_by_split[split]["sha256"],
                "word_like_units": result_by_split[split]["word_like_units"],
                "source_count": result_by_split[split]["source_count"],
                "quality_report": result_by_split[split]["quality_report"],
                "quality_report_sha256": result_by_split[split]["quality_report_sha256"],
                "quality_screen_state": result_by_split[split]["quality_screen_state"],
            }
            for split in _SPLITS
        },
        "corpus_quality": {
            "report": corpus_quality_path.name,
            "report_sha256": _sha256(corpus_quality_path.read_bytes()),
            "scan_complete": all_screen["scan_complete"],
            "approval_state": all_screen["approval_state"],
            "privacy_flagged_record_count": all_screen["privacy_flagged_record_count"],
            "exact_duplicate_group_count": all_screen["exact_duplicate_group_count"],
            "near_duplicate_pair_count": all_screen["near_duplicate_pair_count"],
            "short_record_count": len(all_screen["records_below_near_duplicate_minimum_length"]),
        },
        "cross_split_contamination": {
            "report": cross_split_path.name,
            "report_sha256": _sha256(cross_split_path.read_bytes()),
            "scan_complete": cross_split_report["scan_complete"],
            "coverage_complete": cross_split_report["coverage_complete"],
            "approval_state": cross_split_report["approval_state"],
            "cross_split_exact_duplicate_group_count": cross_split_report["cross_split_exact_duplicate_group_count"],
            "cross_split_near_duplicate_pair_count": cross_split_report["cross_split_near_duplicate_pair_count"],
        },
        "authorization_state": {
            "source_authorizations_created": False,
            "owner_approvals_created": False,
            "dataset_manifest_sealed": False,
            "dataset_admitted": False,
            "training_authorized": False,
        },
        "limitations": [
            "All sources remain candidate-only pending Independent Reviewer rights/quality verdict and Project Director source authorization.",
            "Quality screen is pattern/SimHash triage, not comprehensive PII detection or factuality verification.",
            "OASST human quality ratings are not factual corrections or evidence citations.",
            "OpenAlex and Wikidata pilots are small/non-random metadata samples, not general language corpora.",
            "LOC is one historical book; author/edition/third-party contributions and historical bias need human review.",
            "StrategyQA official test is unlabeled; blind evaluation cannot use invented gold answers.",
            "AQuA-RAT is a math-heavy reasoning supplement, not broad-domain coverage; its repository license notice does not independently settle dataset-content rights scope.",
            "AQuA-RAT staging excluded 13,413 records in conflicting-answer duplicate groups, 6,319 same-answer duplicate copies, 5 OCR-corrupted rows, 16 cross-split duplicate occurrences and 10 terminal rationale/label mismatches; 13 privacy-pattern signals and 80 near-duplicate pairs remain in the review queue, and the SimHash scan is incomplete.",
            "SVAMP is evaluation-only; 999 of 1,000 annotated equations matched the supplied answer and one mismatch was excluded.",
            "No real-corpus training has been run.",
        ],
    }
    manifest_path = output / "candidate-package-manifest.json"
    manifest_sha = _write_json(manifest_path, manifest)
    manifest["manifest_sha256"] = manifest_sha
    # Store the self-digest in a separate final receipt to avoid a self-referential manifest.
    _write_json(output / "candidate-package-receipt.json", {
        "candidate_package_manifest_sha256": manifest_sha,
        "candidate_package_state": "quarantined_unadmitted",
        "training_authorized": False,
    })
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loc-zip", required=True, type=Path)
    parser.add_argument("--gsm8k-zip", required=True, type=Path)
    parser.add_argument("--strategyqa-zip", required=True, type=Path)
    parser.add_argument("--wikidata-zip", required=True, type=Path)
    parser.add_argument("--openalex-zip", required=True, type=Path)
    parser.add_argument("--oasst-zip", required=True, type=Path)
    parser.add_argument("--reasoning-zip", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--inputs-manifest", type=Path)
    args = parser.parse_args(argv)
    try:
        manifest = build_candidate_package(
            loc_zip=args.loc_zip,
            gsm8k_zip=args.gsm8k_zip,
            strategyqa_zip=args.strategyqa_zip,
            wikidata_zip=args.wikidata_zip,
            openalex_zip=args.openalex_zip,
            oasst_zip=args.oasst_zip,
            reasoning_zip=args.reasoning_zip,
            output_dir=args.output_dir,
            inputs_manifest=args.inputs_manifest,
        )
    except (CandidateBuildError, OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"candidate corpus build failed: {error}", file=sys.stderr)
        return 2
    print(json.dumps({
        "splits": manifest["splits"],
        "source_count": manifest["source_inventory"]["source_count"],
        "training_authorized": False,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
