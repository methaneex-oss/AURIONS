from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from aurions_ml.foundation_corpus_builder import (
    FoundationCorpusBuildError,
    build_foundation_corpus,
)


GSM_COMMIT = "3101c7d5072418e28b9008a6636bde82a006892c"
CSQA_REVISION = "94630fe30dad47192a8546eb75f094926d47e155"
CSQA_METADATA_REVISION = "d90214517943631510b39b7d2503b7ea93ec09c2"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _json(path: Path, value: dict) -> None:
    _write(path, (json.dumps(value, sort_keys=True, indent=2) + "\n").encode())


def _jsonl(path: Path, rows: list[dict]) -> bytes:
    raw = "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in rows).encode()
    _write(path, raw)
    return raw


def _csqa_row(index: int, split: str, *, question: str | None = None, labeled: bool = True) -> dict:
    row = {
        "id": f"{split}-{index}",
        "question": question or f"What everyday object is associated with concept {split} {index}?",
        "question_concept": f"concept-{index}",
        "choices": {
            "label": ["A", "B", "C", "D", "E"],
            "text": [f"choice {index}-{letter}" for letter in "ABCDE"],
        },
    }
    if labeled:
        row["answerKey"] = "C"
    return row


def _fixtures(root: Path, *, csqa_validation_question: str | None = None):
    gsm = root / "gsm8k"
    license_bytes = b"MIT License\nCopyright (c) 2021 OpenAI\n"
    readme_bytes = b"GSM8K: 7.5K training problems and 1K test problems.\n"
    _write(gsm / "LICENSE", license_bytes)
    _write(gsm / "README.md", readme_bytes)
    gsm_train = [
        {"question": f"GSM training question {i}?", "answer": f"Work {i}.\n#### {i}"}
        for i in range(20)
    ]
    gsm_test = [
        {"question": f"GSM held-out question {i}?", "answer": f"Work test {i}.\n#### {i}"}
        for i in range(3)
    ]
    gsm_train_bytes = _jsonl(gsm / "train.jsonl", gsm_train)
    gsm_test_bytes = _jsonl(gsm / "test.jsonl", gsm_test)
    _json(gsm / "staging-manifest.json", {
        "schema_version": "aurions.gsm8k-source-staging.v1",
        "source": {
            "repository": "https://github.com/openai/grade-school-math",
            "commit": GSM_COMMIT,
            "license": "MIT",
            "license_url": f"https://github.com/openai/grade-school-math/blob/{GSM_COMMIT}/LICENSE",
            "license_sha256": _sha(license_bytes),
            "readme_sha256": _sha(readme_bytes),
        },
        "splits": {
            "train": {"sha256": _sha(gsm_train_bytes)},
            "test": {"sha256": _sha(gsm_test_bytes)},
        },
    })

    csqa = root / "commonsenseqa"
    card = b"CommonsenseQA dataset card. License: MIT.\n"
    metadata = b'{"name":"tau/commonsense_qa","version":1}\n'
    _write(csqa / "README.md", card)
    _write(csqa / "dataset_infos.json", metadata)
    csqa_rows = {
        "train": [_csqa_row(i, "train") for i in range(8)],
        "validation": [
            _csqa_row(i, "validation", question=csqa_validation_question if i == 0 else None)
            for i in range(3)
        ],
        "test": [_csqa_row(i, "test", labeled=False) for i in range(3)],
    }
    csqa_metrics = {}
    for name, rows in csqa_rows.items():
        raw = _jsonl(csqa / f"{name}.jsonl", rows)
        csqa_metrics[name] = {"candidate_sha256": _sha(raw)}
    _json(csqa / "staging-manifest.json", {
        "schema_version": "aurions.commonsenseqa-source-staging.v1",
        "source": {
            "dataset": "tau/commonsense_qa",
            "revision": CSQA_REVISION,
            "metadata_revision": CSQA_METADATA_REVISION,
            "license": "MIT",
            "license_evidence": [
                "https://huggingface.co/datasets/tau/commonsense_qa",
                "https://github.com/jonathanherzig/commonsenseqa/issues/5#issuecomment-694699706",
            ],
            "dataset_card_sha256": _sha(card),
            "dataset_metadata_sha256": _sha(metadata),
        },
        "splits": csqa_metrics,
    })

    strategy = root / "strategyqa"
    strategy_license = b"MIT License\nCopyright (c) 2021 Elad Segal\n"
    strategy_readme = b"This repository contains the official StrategyQA dataset files.\n"
    _write(strategy / "LICENSE", strategy_license)
    _write(strategy / "README.md", strategy_readme)
    strategy_rows = {
        "train": [
            {"qid": f"strategy-train-{i}", "question": f"Can reasoning step {i} be verified?",
             "answer": bool(i % 2), "decomposition": [f"Check premise {i}.", f"Compare evidence {i}."]}
            for i in range(4)
        ],
        "dev": [
            {"qid": f"strategy-dev-{i}", "question": f"Does validation premise {i} hold?",
             "answer": bool(i % 2), "decomposition": [f"Inspect premise {i}.", f"Evaluate result {i}."]}
            for i in range(2)
        ],
    }
    strategy_metrics = {}
    for name, rows in strategy_rows.items():
        raw = _jsonl(strategy / ("train-allowed.jsonl" if name == "train" else "dev-allowed.jsonl"), rows)
        strategy_metrics[name] = {"staged_jsonl_sha256": _sha(raw)}
    _json(strategy / "staging-manifest.json", {
        "schema_version": "aurions.strategyqa-field-allowlist-staging.v1",
        "source": {
            "repository": "https://github.com/eladsegal/strategyqa",
            "commit": "1ba1e97452e189569357876f2854b01357ffbe37",
            "license": "MIT",
            "license_url": "https://github.com/eladsegal/strategyqa/blob/1ba1e97452e189569357876f2854b01357ffbe37/LICENSE",
            "license_sha256": _sha(strategy_license),
            "readme_sha256": _sha(strategy_readme),
        },
        "field_policy": {
            "retained": ["qid", "question", "answer", "decomposition"],
            "excluded": ["facts", "term", "description", "evidence"],
        },
        "leakage_checks": {
            "qid_overlap_train_dev": 0,
            "normalized_question_overlap_between_all_staged_splits": 0,
        },
        "splits": strategy_metrics,
    })

    loc = root / "loc"
    loc_text = ("A historical public-domain paragraph with stable prose and useful facts. " * 30).encode()
    _write(loc / "loc-unk83015035-clean.txt", loc_text)
    _json(loc / "loc-unk83015035-staging-manifest.json", {
        "schema_version": "aurions.loc-source-staging.v1",
        "source": {
            "rights_statement_text": "The books in this collection are in the public domain and are free to use and reuse.",
            "rights_evidence_url": "https://www.loc.gov/item/unk83015035/",
        },
        "derived_text": {
            "clean_sha256": _sha(loc_text),
            "clean_word_count": len(re.findall(r"\b[\w’'-]+\b", loc_text.decode(), flags=re.UNICODE)),
        },
    })
    return gsm, csqa, strategy, loc


def test_builds_one_reproducible_candidate_with_real_source_boundaries(tmp_path: Path):
    gsm, csqa, strategy, loc = _fixtures(tmp_path)
    first_dir, second_dir = tmp_path / "first", tmp_path / "second"
    first = build_foundation_corpus(gsm, csqa, strategy, loc, first_dir, seed=17)
    second = build_foundation_corpus(gsm, csqa, strategy, loc, second_dir, seed=17)

    assert first["governance"]["dataset_admitted"] is False
    assert first["governance"]["training_authorized"] is False
    assert first["governance"]["real_training_started"] is False
    assert first["splits"]["train"]["record_count"] == 31  # 18 GSM + 8 CSQA + 4 StrategyQA + LOC
    assert first["splits"]["validation"]["record_count"] == 7  # 2 GSM + 3 CSQA + 2 StrategyQA
    assert first["splits"]["held_out"]["record_count"] == 6  # 3 GSM + 3 blind CSQA
    assert first["split_policy"]["cross_split_exact_question_overlap"] == 0
    for name in ("train", "validation", "held_out"):
        assert (first_dir / f"{name}.jsonl").read_bytes() == (second_dir / f"{name}.jsonl").read_bytes()
        assert (first_dir / f"{name}.txt").read_bytes() == (second_dir / f"{name}.txt").read_bytes()
        rows = [json.loads(line) for line in (first_dir / f"{name}.jsonl").read_text().splitlines()]
        assert all(row["content_sha256"] == _sha(row["text"].encode()) for row in rows)
    held_out_rows = [json.loads(line) for line in (first_dir / "held_out.jsonl").read_text().splitlines()]
    blind_csqa = [row for row in held_out_rows if row["source_ref"].endswith("tau/commonsense_qa")]
    assert blind_csqa and all("Answer:" not in row["text"] for row in blind_csqa)
    assert "Thomas Jefferson (1884)" in (first_dir / "train.txt").read_text()
    assert "Reasoning decomposition" in (first_dir / "train.txt").read_text()


def test_rejects_cross_split_question_leakage(tmp_path: Path):
    duplicate = "GSM training question 0?"
    gsm, csqa, strategy, loc = _fixtures(tmp_path, csqa_validation_question=duplicate)
    with pytest.raises(FoundationCorpusBuildError, match="duplicate normalized question|leakage"):
        build_foundation_corpus(gsm, csqa, strategy, loc, tmp_path / "out", seed=17)


def test_rejects_tampered_staged_bytes(tmp_path: Path):
    gsm, csqa, strategy, loc = _fixtures(tmp_path)
    with (gsm / "train.jsonl").open("ab") as stream:
        stream.write(b'{"question":"tampered","answer":"tampered"}\n')
    with pytest.raises(FoundationCorpusBuildError, match="GSM8K train source digest mismatch"):
        build_foundation_corpus(gsm, csqa, strategy, loc, tmp_path / "out")


def test_rejects_loc_rights_or_cleaned_text_digest_mismatch(tmp_path: Path):
    gsm, csqa, strategy, loc = _fixtures(tmp_path)
    manifest_path = loc / "loc-unk83015035-staging-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["source"]["rights_statement_text"] = "All rights reserved."
    _json(manifest_path, manifest)
    with pytest.raises(FoundationCorpusBuildError, match="public-domain rights"):
        build_foundation_corpus(gsm, csqa, strategy, loc, tmp_path / "out")


def test_rejects_unpinned_commonsenseqa_revision(tmp_path: Path):
    gsm, csqa, strategy, loc = _fixtures(tmp_path)
    manifest_path = csqa / "staging-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["source"]["revision"] = "unreviewed"
    _json(manifest_path, manifest)
    with pytest.raises(FoundationCorpusBuildError, match="revision or MIT evidence"):
        build_foundation_corpus(gsm, csqa, strategy, loc, tmp_path / "out")



def test_strategyqa_is_manifested_as_train_dev_only_with_strict_field_projection(tmp_path: Path):
    gsm, csqa, strategy, loc = _fixtures(tmp_path)
    output = tmp_path / "out"
    manifest = build_foundation_corpus(gsm, csqa, strategy, loc, output, seed=17)

    source = next(
        item for item in manifest["sources"]
        if item["source_ref"] == "https://github.com/eladsegal/strategyqa"
    )
    assert source["source_revision"] == "1ba1e97452e189569357876f2854b01357ffbe37"
    assert source["license"] == "MIT"
    assert "authorization_not_created" in source["rights_state"]

    rows = [
        json.loads(line)
        for split in ("train", "validation", "held_out")
        for line in (output / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    strategy_rows = [row for row in rows if row["source_ref"].endswith("/strategyqa")]
    assert len(strategy_rows) == 6
    assert {row["source_split"] for row in strategy_rows} == {"train", "dev"}
    assert all(row["split"] in {"train", "validation"} for row in strategy_rows)
    assert all("Answer:" in row["text"] and "Reasoning decomposition:" in row["text"]
               for row in strategy_rows)
    assert all("facts" not in row["text"].lower() for row in strategy_rows)


def test_rejects_strategyqa_rows_outside_the_reviewed_field_allowlist(tmp_path: Path):
    gsm, csqa, strategy, loc = _fixtures(tmp_path)
    train_path = strategy / "train-allowed.jsonl"
    rows = [json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines()]
    rows[0]["facts"] = ["unreviewed third-party evidence"]
    raw = _jsonl(train_path, rows)
    manifest_path = strategy / "staging-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["splits"]["train"]["staged_jsonl_sha256"] = _sha(raw)
    _json(manifest_path, manifest)

    with pytest.raises(FoundationCorpusBuildError, match="strict field allowlist"):
        build_foundation_corpus(gsm, csqa, strategy, loc, tmp_path / "out")


def test_rejects_strategyqa_license_or_source_manifest_tampering(tmp_path: Path):
    gsm, csqa, strategy, loc = _fixtures(tmp_path)
    with (strategy / "LICENSE").open("ab") as stream:
        stream.write(b"altered license text")
    with pytest.raises(FoundationCorpusBuildError, match="StrategyQA pinned MIT license digest mismatch"):
        build_foundation_corpus(gsm, csqa, strategy, loc, tmp_path / "out")
