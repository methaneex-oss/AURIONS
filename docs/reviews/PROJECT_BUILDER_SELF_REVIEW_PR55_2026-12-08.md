# Project Builder Self-Review — PR #55 Foundation Corpus Composition

Date: 2026-12-08  
Scope: `ml/python/aurions_ml/foundation_corpus_builder.py`, focused tests, and `.github/workflows/foundation-corpus-composition.yml`.

## Verdict

**Builder self-review: PARTIALLY CLEAR for deterministic candidate composition.** The builder can compose the exact staged GSM8K, CommonsenseQA and item-specific LOC artifacts into a unified train/validation/held-out candidate with JSONL, text and Parquet representations. This is not a source-rights verdict, corpus-quality approval, dataset admission, or training clearance.

## What was implemented

- Pinned GSM8K source commit and MIT license digest verification.
- CommonsenseQA dataset revision, metadata revision, dataset-card digest, dataset-level MIT declaration, and original-maintainer license evidence checks.
- Item-specific LOC public-domain statement, item URL, cleaned-text digest and word-count checks.
- Deterministic 90/10 partition of GSM8K's official training split using seed 1729; official GSM8K test remains held-out.
- CommonsenseQA official train, validation and unlabeled test remain in their respective candidate splits; the test projection rejects answer labels.
- LOC text is train-only.
- Exact normalized question leakage checks across composed splits.
- Canonical JSONL, plain-text training inputs and Parquet output for each split.
- Candidate manifest binds source-manifest digests, source rights evidence, split counts, word counts, output digests, and explicit non-admitted governance state.
- Workflow downloads the pinned successful source-staging artifacts by run ID and artifact name; it does not re-fetch mutable upstream branches.

## Defects found and corrected during Builder review

1. **Rendered-record digest mismatch:** the first implementation hashed pre-trim text but wrote trimmed text. The focused regression test exposed this. The builder now normalizes once and hashes exactly the text stored in JSONL/Parquet.
2. **LOC token-count mismatch risk:** whitespace token counting did not match the LOC acquisition manifest's Unicode word regex. The builder now uses the same regex contract for the word-count integrity check.
3. **Weak CommonsenseQA rights evidence check:** a generic MIT string was insufficient. The builder now requires both the pinned dataset-card evidence reference and the original-maintainer license statement reference, in addition to exact dataset and metadata revisions.
4. **Workflow lacked regression execution:** the first composition workflow built the artifact without running the new focused tests. The workflow now installs a pinned pytest runner and executes the builder tests before downloading/combining sources.

## Exact evidence

- Composition workflow [48041021531](https://github.com/methaneex-oss/AURIONS/actions/runs/48041021531): **SUCCESS**.
- Focused corpus-builder suite: **5 passed**.
- Source artifact inputs were downloaded by the workflow from the pinned GSM8K, CommonsenseQA and LOC staging runs.
- Unified output artifact ID: `16158408849`; size 10,243,481 bytes; SHA-256 `bb6a3bd535cded210d56e75749f4682a8e6d6be0ba1b9d1a36af28972b98a35d`.
- Independent download and digest verification matched the manifest for all 3 JSONL, all 3 text, and all 3 Parquet split files.
- Candidate split counts: train 16,463 / 1,062,075 words; validation 1,968 / 114,075 words; held-out 2,459 / 169,143 words.

## Residual risks and explicit non-claims

- GSM8K validation is a deterministic 10% subset of its training split, not an official upstream validation set.
- GSM8K has a documented residual answer-disagreement estimate; no item-by-item independent solver audit was performed here.
- CommonsenseQA answers are crowdsourced; semantic answer correctness and ambiguity have not been independently reviewed.
- The LOC component is one 1884 biography. It adds prose but is not broad, contemporary or domain-balanced.
- Near-duplicate screening is not performed across the combined sources; exact normalized question overlap is checked.
- Benchmark contamination is not audited.
- Historical-bias review is not complete.
- The corpus is rendered as next-token text. This does not implement instruction supervised fine-tuning, preference optimization, outcome training, or a reasoning verifier.
- The existing model remains a small prototype; this corpus does not establish general-purpose capability.
- The builder trusts the source staging manifests after verifying their bytes. It does not independently perform legal analysis or create canonical governance authorization records.

## Governance state

No source authorization records were created. No dataset manifest was sealed. No admission decision was recorded. No real-corpus training was started. The training worker must continue to reject this candidate until the independent review, source-specific Director authorization, manifest seal and admission gates pass.

## Required independent verification

An Independent Reviewer and Blind Fresh Tester should use a clean checkout and verify the exact PR head, reproduce the workflow, inspect source license scope, independently check the split boundaries and output digests, attempt tampering with each source manifest/payload, and confirm that no code path can mark the candidate admitted or training-authorized. Return a verdict with commands and evidence; do not infer clearance from this Builder self-review.


## Scope reconciliation — StrategyQA added after the recorded artifact

A Builder review of the current PR head found that the source composition implementation now includes StrategyQA train/dev, but this was added after the successful composition artifact cited in the earlier PR description. That artifact was produced from workflow SHA `1af7f81139edf313625d2a30ed86710d40c404f6`, whose builder included only GSM8K, CommonsenseQA and LOC. The current PR head `4f4179acbd3b45bd5f87f7a72e7bad867fd312c2` includes StrategyQA in code, tests and workflow inputs. The earlier artifact counts and digests must not be attributed to this current four-source implementation.

StrategyQA train/dev are retained from the pinned official repository tree with MIT license evidence co-located with the files. The strict field allowlist retains only qid, question, boolean answer and decomposition; facts, term, description and evidence are excluded. The official external test archive is not used. This rights evidence is not independent legal clearance or Director authorization.

**Revised Builder self-review status:** PARTIALLY CLEAR for source validation and deterministic composition logic only. Current-head workflow execution, output artifact reproduction, independent source-rights review, semantic answer verification, near-duplicate/contamination review and Director authorization remain open. No dataset admission or real training is authorized.


## Current-head verification update — 2026-12-08

Current code/test head: `370453a1858e9dea547e3a600186415bccacf0aa`.

The current builder includes four sources, not the three-source set used by the earlier artifact: GSM8K, CommonsenseQA, StrategyQA train/dev, and the item-specific LOC book. The current-head composition workflow [48055976444](https://github.com/methaneex-oss/AURIONS/actions/runs/48055976444) succeeded. The builder now reads each written Parquet split back and checks exact row equality before publishing.

Current artifact: ID `16165716089`, 10,981,735 bytes, ZIP SHA-256 `a8f5749f1b69c5333b2b6a4425a6d9b6280c8ad383bcf73e5a6c6bfb29ce9c69`. The artifact was downloaded independently; ZIP digest, candidate manifest, all JSONL/text/Parquet payload hashes, JSONL parseability, record-level content digests and StrategyQA train/dev-only projection were verified. Counts: train 18,507 / 1,150,365 words; validation 2,194 / 123,805 words; held-out 2,459 / 169,143 words.

**Revised Builder self-review verdict remains PARTIALLY CLEAR for deterministic composition and artifact integrity only.** This does not clear legal rights, semantic correctness, contamination, near-duplicate quality, historical bias or general-corpus sufficiency. No source authorization, sealed manifest, dataset admission, real-corpus training or checkpoint activation occurred. Independent Reviewer and Blind Fresh Tester verdicts remain absent.
