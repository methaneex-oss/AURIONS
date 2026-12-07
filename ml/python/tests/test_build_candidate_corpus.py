from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from aurions_ml.build_candidate_corpus import CandidateBuildError, build_candidate_package
from aurions_ml.candidate_corpus import from_aqua_rat, from_svamp


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _jsonl(rows):
    return b"".join((json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode() for row in rows)


def _zip(path: Path, files: dict[str, bytes]):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)


def _oasst_candidate(split: str, source_ref: str, source_digest: str, suffix: str):
    return {
        "record_id": f"oasst1-{suffix * 24}",
        "record_type": "instruction",
        "language": "en",
        "text": f"User: Explain {suffix}. Assistant: This is a reviewed response about {suffix}.",
        "task": f"Explain {suffix}.",
        "expected_output": f"This is a reviewed response about {suffix}.",
        "feedback": "quality=0.900 (n=3); toxicity=0.000 (n=3)",
        "domain_tags": ["conversation", "instruction_following"],
        "source_ref": source_ref,
        "source_content_sha256": source_digest,
        "split": split,
        "synthetic_status": "original_source",
        "quality": {"status": "pending", "score": 0.0, "review_ref": None},
    }


class BuildCandidateCorpusTests(unittest.TestCase):
    def _make_inputs(self, root: Path):
        # LOC
        loc_text = ("Historical biography text. " * 12).encode()
        loc_manifest = {
            "acquired_at_utc": "2026-12-04T10:00:00Z",
            "derived_text": {"clean_sha256": _sha(loc_text), "transformation_version": "loc-clean-v1"},
            "source": {
                "source_ref": "https://www.loc.gov/item/unk12345678/",
                "source_item_id": "unk12345678",
                "text_url": "https://tile.loc.gov/example.txt",
                "rights_evidence_url": "https://www.loc.gov/item/unk12345678/",
                "rights_statement_text": "Public domain; free to use and reuse.",
                "rights_statement_sha256": _sha(b"Public domain; free to use and reuse."),
            },
        }
        loc_zip = root / "loc.zip"
        _zip(loc_zip, {
            "loc-unk83015035-staging-manifest.json": json.dumps(loc_manifest).encode(),
            "loc-unk83015035-clean.txt": loc_text,
        })

        # GSM8K
        gsm_train = _jsonl([{"question": "What is 1 plus 1?", "answer": "1 + 1 = <<1+1=2>>2.\n#### 2"}])
        gsm_test = _jsonl([{"question": "What is 2 plus 2?", "answer": "2 + 2 = <<2+2=4>>4.\n#### 4"}])
        gsm_manifest = {
            "source": {
                "commit": "1" * 40,
                "repository": "https://github.com/openai/grade-school-math",
                "license_url": "https://example.org/gsm8k/LICENSE",
                "license_sha256": _sha(b"MIT License"),
                "readme_sha256": _sha(b"GSM8K dataset"),
            },
            "staged_at_utc": "2026-12-04T10:00:00Z",
            "splits": {
                "train": {"sha256": _sha(gsm_train)},
                "test": {"sha256": _sha(gsm_test)},
            },
        }
        gsm_zip = root / "gsm8k.zip"
        _zip(gsm_zip, {
            "staging-manifest.json": json.dumps(gsm_manifest).encode(),
            "LICENSE": b"MIT License",
            "README.md": b"GSM8K dataset",
            "train.jsonl": gsm_train,
            "test.jsonl": gsm_test,
        })

        # StrategyQA
        strategy_rows = {
            "train-allowed.jsonl": _jsonl([{"qid": "s1", "question": "Is the sky blue?", "answer": True, "decomposition": ["Consider daylight.", "Assess sky colour."]}]),
            "dev-allowed.jsonl": _jsonl([{"qid": "s2", "question": "Is ice frozen water?", "answer": True, "decomposition": ["Define ice.", "Compare with water."]}]),
            "test-allowed.jsonl": _jsonl([{"qid": "s3", "question": "Can this test be scored?", "answer": None, "decomposition": []}]),
        }
        strategy_manifest = {
            "source": {
                "commit": "2" * 40,
                "repository": "https://github.com/eladsegal/strategyqa",
                "license_url": "https://example.org/strategyqa/LICENSE",
                "license_sha256": _sha(b"MIT License"),
                "readme_sha256": _sha(b"StrategyQA"),
                "official_test_archive_url": "https://example.org/strategyqa.zip",
            },
            "staged_at_utc": "2026-12-04T10:00:00Z",
            "splits": {
                "train": {"staged_jsonl_sha256": _sha(strategy_rows["train-allowed.jsonl"])},
                "dev": {"staged_jsonl_sha256": _sha(strategy_rows["dev-allowed.jsonl"])},
                "test": {"staged_jsonl_sha256": _sha(strategy_rows["test-allowed.jsonl"])},
            },
        }
        strategy_zip = root / "strategyqa.zip"
        _zip(strategy_zip, {
            "staging-manifest.json": json.dumps(strategy_manifest).encode(),
            "LICENSE": b"MIT License",
            "README.md": b"StrategyQA",
            "duplicate-review.json": b"{}",
            **strategy_rows,
        })

        # Wikidata
        wikidata_rows = _jsonl([{
            "entity_id": "Q42",
            "label_en": "Douglas Adams",
            "description_en": "English writer",
            "sourced_claims": [
                {"property_id": "P1", "statement": {"value": "A"}},
                {"property_id": "P2", "statement": {"value": "B"}},
                {"property_id": "P3", "statement": {"value": "C"}},
            ],
        }])
        wikidata_manifest = {
            "source": {
                "query_sha256": "d" * 64,
                "sparql_endpoint": "https://query.wikidata.org/sparql",
                "license_url": "https://www.wikidata.org/wiki/Wikidata:Licensing",
                "license_evidence_sha256": _sha(b"CC0"),
            },
            "staged_at_utc": "2026-12-04T10:00:00Z",
            "sample": {"jsonl_sha256": _sha(wikidata_rows)},
        }
        wikidata_zip = root / "wikidata.zip"
        _zip(wikidata_zip, {
            "staging-manifest.json": json.dumps(wikidata_manifest).encode(),
            "wikidata-structured.jsonl": wikidata_rows,
            "wikidata-license-source.txt": b"CC0",
        })

        # OpenAlex
        openalex_rows = _jsonl([{
            "title": "Systems Research",
            "doi": "https://doi.org/10.1234/systems",
            "publication_year": 2020,
            "primary_topic": {"display_name": "Systems Science", "domain": "Physical Sciences", "field": "Engineering"},
            "source_name": "Example Journal",
            "cited_by_count": 12,
            "referenced_works": ["https://openalex.org/W1"],
            "is_open_access": True,
        }])
        openalex_manifest = {
            "source": {
                "query_sha256": "f" * 64,
                "api_url": "https://api.openalex.org/works",
                "license_url": "https://example.org/openalex/license.md",
                "license_evidence_sha256": _sha(b"CC0"),
            },
            "staged_at_utc": "2026-12-04T10:00:00Z",
            "sample": {"jsonl_sha256": _sha(openalex_rows)},
        }
        openalex_zip = root / "openalex.zip"
        _zip(openalex_zip, {
            "staging-manifest.json": json.dumps(openalex_manifest).encode(),
            "openalex-works.jsonl": openalex_rows,
            "openalex-license-evidence.html": b"CC0",
        })

        # OASST1: each split has a distinct filtered source artifact and candidate file.
        oasst_splits = {}
        oasst_files = {
            "staging-manifest.json": b"",
            "LICENSE": b"Apache License Version 2.0",
            "README.md": b"OASST1",
        }
        for split, suffix in (("train", "a"), ("validation", "b"), ("held_out", "c")):
            source_ref = f"urn:aurions:source:oasst1:{split}"
            source_rows = _jsonl([{"tree_key": suffix * 64, "text": f"Human-reviewed {split} source text."}])
            source_digest = _sha(source_rows)
            candidate = _oasst_candidate(split, source_ref, source_digest, suffix)
            candidate_raw = _jsonl([candidate])
            candidate_digest = _sha(candidate_raw)
            source_name = f"filtered-messages-{split}.jsonl"
            candidate_name = f"candidates-{split}.jsonl"
            oasst_files[source_name] = source_rows
            oasst_files[candidate_name] = candidate_raw
            oasst_files[f"quality-screen-{split}.json"] = b"{}"
            oasst_splits[split] = {
                "source_ref": source_ref,
                "source_content_sha256": source_digest,
                "source_artifact_file": source_name,
                "source_artifact_record_count": 1,
                "candidate_artifact_file": candidate_name,
                "candidate_content_sha256": candidate_digest,
                "candidate_record_count": 1,
            }
        oasst_manifest = {
            "origin": {
                "acquisition_method": "pinned test source",
                "origin_ref": "https://example.org/oasst1/ready.trees.jsonl.gz",
                "acquired_at": "2026-12-04T10:00:00Z",
            },
            "license": {"license_ref": "https://example.org/oasst1/LICENSE", "license_sha256": _sha(b"Apache License Version 2.0")},
            "dataset_card": {"sha256": _sha(b"OASST1")},
            "transformations": ["oassst-filter-v1"],
            "splits": oasst_splits,
        }
        oasst_files["staging-manifest.json"] = json.dumps(oasst_manifest).encode()
        oasst_zip = root / "oasst.zip"
        _zip(oasst_zip, oasst_files)

        # Pinned reasoning-source staging artifact (AQuA-RAT plus SVAMP held-out only).
        aqua_repo = "https://github.com/google-deepmind/AQuA"
        aqua_commit = "26b64ed1f22208c6742f47df547dfd65088ec30d"
        svamp_repo = "https://github.com/arkilpatel/SVAMP"
        svamp_commit = "78e727689e1c1bebfc4be39c446898e8e10b0518"
        aqua_license = b"Copyright 2017 Google Inc.\\nLicensed under the Apache License, Version 2.0.\\n"
        svamp_license = b"MIT License\\nCopyright (c) 2021 Arkil Patel\\n"
        aqua_rows = {
            "train": {"question": "A train question?", "options": ["A) 1", "B) 2", "C) 3", "D) 4", "E) 5"], "rationale": "Answer is B.", "correct": "B"},
            "dev": {"question": "A validation question?", "options": ["A) 1", "B) 2", "C) 3", "D) 4", "E) 5"], "rationale": "Answer is C.", "correct": "C"},
            "test": {"question": "A held out question?", "options": ["A) 1", "B) 2", "C) 3", "D) 4", "E) 5"], "rationale": "Answer is D.", "correct": "D"},
        }
        aqua_raw = {split: _jsonl([row]) for split, row in aqua_rows.items()}
        aqua_refs = {split: f"{aqua_repo}/tree/{aqua_commit}#{split}.json" for split in aqua_rows}
        aqua_candidates = {
            "train": [from_aqua_rat(aqua_rows["train"], source_ref=aqua_refs["train"], source_content_sha256=_sha(aqua_raw["train"]), split="train")],
            "validation": [from_aqua_rat(aqua_rows["dev"], source_ref=aqua_refs["dev"], source_content_sha256=_sha(aqua_raw["dev"]), split="validation")],
        }
        svamp_row = {
            "ID": "chal-1",
            "Body": "There are 4 apples.",
            "Question": "How many remain after 2 are eaten?",
            "Equation": "4 - 2",
            "Answer": 2,
            "Type": "Subtraction",
        }
        svamp_raw = json.dumps([svamp_row], sort_keys=True).encode()
        svamp_ref = f"{svamp_repo}/tree/{svamp_commit}/SVAMP.json"
        aqua_candidates["held_out"] = [
            from_aqua_rat(aqua_rows["test"], source_ref=aqua_refs["test"], source_content_sha256=_sha(aqua_raw["test"]), split="held_out")
        ]
        aqua_candidates["held_out"].append(
            from_svamp(svamp_row, source_ref=svamp_ref, source_content_sha256=_sha(svamp_raw))
        )
        candidate_raw = {split: _jsonl(rows) for split, rows in aqua_candidates.items()}
        reasoning_manifest = {
            "schema_version": "aurions.reasoning-source-staging.v1",
            "staged_at_utc": "2026-12-07T10:00:00Z",
            "sources": {
                "aqua_rat": {
                    "repository": aqua_repo,
                    "commit": aqua_commit,
                    "license_evidence_sha256": _sha(aqua_license),
                    "splits": {
                        split: {"sha256": _sha(aqua_raw[split]), "record_count": 1}
                        for split in ("train", "dev", "test")
                    },
                },
                "svamp": {
                    "repository": svamp_repo,
                    "commit": svamp_commit,
                    "license_evidence_sha256": _sha(svamp_license),
                    "file_sha256": _sha(svamp_raw),
                    "equation_answer_verified_count": 1,
                },
            },
            "candidate_outputs": {
                split: {"sha256": _sha(raw), "record_count": len(aqua_candidates[split])}
                for split, raw in candidate_raw.items()
            },
            "review_artifacts": {"privacy_signal_count": 0, "rationale_answer_mismatch_count": 0},
            "quality_screen": {"approval_state": "blocked_pending_review"},
            "review_state": {
                "source_authorization": "not_created",
                "dataset_admission": "not_admitted",
                "training_authorized": False,
            },
        }
        reasoning_zip = root / "reasoning.zip"
        reasoning_files = {
            "staging-manifest.json": json.dumps(reasoning_manifest).encode(),
            "source-artifacts/aqua-rat/LICENSE": aqua_license,
            "source-artifacts/svamp/LICENSE": svamp_license,
            "rights-evidence/aqua-rat-LICENSE": aqua_license,
            "rights-evidence/svamp-LICENSE": svamp_license,
            "source-artifacts/svamp/SVAMP.json": svamp_raw,
            "aqua-rat-duplicate-review.json": b"{}",
            "privacy-signal-review.json": b"[]",
            "quality-screen.json": b"{}",
            "svamp-rejected-records.json": b"[]",
            **{f"source-artifacts/aqua-rat/{split}.json": raw for split, raw in aqua_raw.items()},
            **{f"{split}.jsonl": raw for split, raw in candidate_raw.items()},
        }
        _zip(reasoning_zip, reasoning_files)

        return loc_zip, gsm_zip, strategy_zip, wikidata_zip, openalex_zip, oasst_zip, reasoning_zip

    def test_builds_verified_unadmitted_candidate_package(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = self._make_inputs(root)
            output = root / "output"
            manifest = build_candidate_package(
                loc_zip=inputs[0],
                gsm8k_zip=inputs[1],
                strategyqa_zip=inputs[2],
                wikidata_zip=inputs[3],
                openalex_zip=inputs[4],
                oasst_zip=inputs[5],
                reasoning_zip=inputs[6],
                output_dir=output,
            )
            self.assertEqual(manifest["source_inventory"]["source_count"], 15)
            self.assertEqual(manifest["splits"]["train"]["record_count"], 7)
            self.assertEqual(manifest["splits"]["validation"]["record_count"], 3)
            self.assertEqual(manifest["splits"]["held_out"]["record_count"], 5)
            self.assertFalse(manifest["authorization_state"]["training_authorized"])
            self.assertFalse(manifest["authorization_state"]["dataset_admitted"])
            self.assertTrue((output / "candidates-train.jsonl").exists())
            self.assertTrue((output / "quality-screen-corpus.json").exists())
            self.assertTrue((output / "cross-split-contamination.json").exists())
            self.assertEqual(manifest["corpus_quality"]["near_duplicate_pair_count"], 0)
            self.assertEqual(manifest["cross_split_contamination"]["cross_split_near_duplicate_pair_count"], 0)
            self.assertFalse(manifest["cross_split_contamination"]["coverage_complete"])
            receipt = json.loads((output / "candidate-package-receipt.json").read_text())
            self.assertEqual(receipt["candidate_package_state"], "quarantined_unadmitted")
            manifest_bytes = (output / "candidate-package-manifest.json").read_bytes()
            self.assertEqual(receipt["candidate_package_manifest_sha256"], _sha(manifest_bytes))

    def test_rejects_licence_evidence_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = list(self._make_inputs(root))
            with zipfile.ZipFile(inputs[1], "r") as original:
                files = {name: original.read(name) for name in original.namelist()}
            files["LICENSE"] = b"tampered licence evidence"
            _zip(inputs[1], files)
            with self.assertRaisesRegex(CandidateBuildError, "GSM8K LICENSE: evidence digest mismatch"):
                build_candidate_package(
                    loc_zip=inputs[0],
                    gsm8k_zip=inputs[1],
                    strategyqa_zip=inputs[2],
                    wikidata_zip=inputs[3],
                    openalex_zip=inputs[4],
                    oasst_zip=inputs[5],
                    reasoning_zip=inputs[6],
                    output_dir=root / "output",
                )

    def test_rejects_reasoning_source_artifact_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = list(self._make_inputs(root))
            with zipfile.ZipFile(inputs[6], "r") as original:
                files = {name: original.read(name) for name in original.namelist()}
            files["source-artifacts/aqua-rat/train.json"] = b"tampered reasoning source"
            _zip(inputs[6], files)
            with self.assertRaisesRegex(CandidateBuildError, "AQuA-RAT train source artifact: evidence digest mismatch"):
                build_candidate_package(
                    loc_zip=inputs[0],
                    gsm8k_zip=inputs[1],
                    strategyqa_zip=inputs[2],
                    wikidata_zip=inputs[3],
                    openalex_zip=inputs[4],
                    oasst_zip=inputs[5],
                    reasoning_zip=inputs[6],
                    output_dir=root / "output",
                )

    def test_rejects_reasoning_artifact_that_claims_training_authorization(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = list(self._make_inputs(root))
            with zipfile.ZipFile(inputs[6], "r") as original:
                files = {name: original.read(name) for name in original.namelist()}
            manifest = json.loads(files["staging-manifest.json"])
            manifest["review_state"]["training_authorized"] = True
            files["staging-manifest.json"] = json.dumps(manifest).encode()
            _zip(inputs[6], files)
            with self.assertRaisesRegex(CandidateBuildError, "required unadmitted state"):
                build_candidate_package(
                    loc_zip=inputs[0],
                    gsm8k_zip=inputs[1],
                    strategyqa_zip=inputs[2],
                    wikidata_zip=inputs[3],
                    openalex_zip=inputs[4],
                    oasst_zip=inputs[5],
                    reasoning_zip=inputs[6],
                    output_dir=root / "output",
                )

    def test_rejects_source_artifact_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = list(self._make_inputs(root))
            # Replace the LOC text while leaving the pinned manifest digest unchanged.
            with zipfile.ZipFile(inputs[0], "w") as archive:
                loc_manifest = {
                    "acquired_at_utc": "2026-12-04T10:00:00Z",
                    "derived_text": {"clean_sha256": "a" * 64, "transformation_version": "loc-clean-v1"},
                    "source": {
                        "source_ref": "https://www.loc.gov/item/unk12345678/",
                        "source_item_id": "unk12345678",
                        "text_url": "https://tile.loc.gov/example.txt",
                        "rights_evidence_url": "https://www.loc.gov/item/unk12345678/",
                        "rights_statement_text": "Public domain.",
                        "rights_statement_sha256": _sha(b"Public domain."),
                    },
                }
                archive.writestr("loc-unk83015035-staging-manifest.json", json.dumps(loc_manifest))
                archive.writestr("loc-unk83015035-clean.txt", b"altered")
            with self.assertRaises(CandidateBuildError):
                build_candidate_package(
                    loc_zip=inputs[0],
                    gsm8k_zip=inputs[1],
                    strategyqa_zip=inputs[2],
                    wikidata_zip=inputs[3],
                    openalex_zip=inputs[4],
                    oasst_zip=inputs[5],
                    reasoning_zip=inputs[6],
                    output_dir=root / "output",
                )


if __name__ == "__main__":
    unittest.main()
