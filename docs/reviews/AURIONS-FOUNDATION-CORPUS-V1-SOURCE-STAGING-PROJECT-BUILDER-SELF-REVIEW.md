# Project Builder Self-Review — Foundation Corpus v1 Source Staging

**Repository:** `methaneex-oss/AURIONS`  
**Branch:** `impl/experience-continuity`  
**Code/test revision under review:** `f01d294e55dd18775b58e299504c577464de5899`  
**Base infrastructure revision:** `9009d612dd8b227247a32e7ddb6932f16e138d91`  
**Review role:** Project Builder self-review; not Independent Reviewer clearance, Blind Fresh Tester verdict, or Project Director acceptance.

## 1. Bounded objective

Build a reproducible, free-only, source-specific staging layer for four candidate source families that complement the existing AURIONS Foundation Corpus v1 record and admission infrastructure:

1. Library of Congress historical prose.
2. GSM8K arithmetic reasoning.
3. Wikidata CC0 structured knowledge.
4. StrategyQA multi-hop reasoning.

The work stages source bytes and candidate splits with provenance, field restrictions and quality measurements. It does not create source authorizations, sealed manifests, admitted records, or training inputs.

## 2. Implementation inventory

### New source tooling

- `ml/python/aurions_ml/loc_source_inspection.py`
  - Fetches or inspects one exact LOC item metadata record.
  - Validates the returned item identity against the requested LCCN.
  - Fingerprints raw metadata and canonical record bytes.
  - Never downloads content in metadata-only mode.
  - Supports offline inspection of a previously downloaded JSON response.

- `ml/python/aurions_ml/loc_source_acquisition.py`
  - Enforces the reviewed LOC item metadata, exact creator/title/date, collection membership, rights statement and metadata-declared OCR URL.
  - Downloads only the single reviewed OCR text file.
  - Stores raw and deterministic cleaned derivatives with SHA-256 digests.
  - Removes OCR-corrupted front matter; removes the index only when a late-book index heading is reliably detected.
  - Records heuristic OCR and PII-pattern metrics, while leaving full review pending.

- `ml/python/aurions_ml/gsm8k_source_staging.py`
  - Pins upstream commit `3101c7d5072418e28b9008a6636bde82a006892c`.
  - Preserves train and test splits; test is frozen and never training.
  - Checks strict JSONL structure, unique questions, final-answer markers and split leakage.
  - Safely evaluates all `<<left=right>>` arithmetic annotations using a restricted AST and Decimal arithmetic; no `eval` or source-code execution.

- `ml/python/aurions_ml/wikidata_source_staging.py`
  - Captures the official Wikidata CC0 structured-data licensing text.
  - Retrieves English labels/descriptions and referenced, non-deprecated claims only.
  - Excludes human entity records and does not fetch wiki article prose or linked source content.
  - Marks the first endpoint sample as non-random and non-representative.

- `ml/python/aurions_ml/strategyqa_source_staging.py`
  - Pins the official repository revision.
  - Retains only `qid`, `question`, `answer` and `decomposition`.
  - Excludes `facts`, `term`, `description`, `evidence` and the separate Wikipedia paragraph corpus.
  - Filters records without multi-step decompositions, deduplicates identical questions, and excludes conflicting duplicate groups for review.
  - Extracts only the official `strategyqa_test.json` member from the official archive. It does not extract or stage the Wikipedia paragraph files.
  - Keeps the official test set as an unlabeled blind question set; no gold answers are invented.

### Workflows and tests

Four source-specific GitHub Actions workflows stage the LOC, GSM8K, Wikidata and StrategyQA candidates as quarantined artifacts. Unit tests cover metadata identity, rights gates, deterministic cleanup, JSONL validation, arithmetic annotation evaluation, split leakage, field allowlists, duplicate handling and blind-test extraction.

## 3. Staged source evidence

### Library of Congress

- Item: `unk83015035`, *Thomas Jefferson* (1884), John Torrey Morse (1840–1937).
- LOC item metadata response SHA-256: `b67ae766b064cf5a32deb0dd811b47244a9366bc71eead980db246e140602f18`.
- Raw OCR: 484,303 bytes; SHA-256 `1493b04e2ceb36fe0091a8ec1d825b0e8f355d602bed154f3322c634c4256d58`.
- Cleaned prose: 76,810 words; SHA-256 `ea84b499efc8c4be3d6705df7d9702ca3be3b327ca620ede240c9208803da375`.
- Workflow: [47329550424](https://github.com/methaneex-oss/AURIONS/actions/runs/47329550424), artifact ID `15838237114`.

Rights screen: LOC item/collection rights text states public domain and free reuse; Johns Hopkins authority record confirms Morse's 1840–1937 lifespan; the Nigerian life-plus-70 term ordinarily expired at the end of 2007. Independent legal review of the exact edition and any separate contributions remains pending.

### GSM8K

- Pinned repository commit: `3101c7d5072418e28b9008a6636bde82a006892c`.
- Train: 7,473 records; test: 1,319 records.
- Exact normalized train/test overlap: zero.
- Arithmetic annotations: 27,998 evaluated; zero mismatches.
- Workflow: [47330258091](https://github.com/methaneex-oss/AURIONS/actions/runs/47330258091), artifact ID `15837818267`.

The MIT licence is broad and the dataset card identifies MIT, but independent review of its application to all dataset contents remains pending. The dataset card/paper reports a residual disagreement/ambiguity rate around 1.7%; independent solution review is still required.

### Wikidata

- 25 English-labelled entities, 806 referenced non-deprecated statements.
- Human entity records and wiki article prose excluded.
- Initial endpoint sample is non-random and visibly skewed; it is a pipeline pilot, not representative general knowledge.
- Workflow: [47330830276](https://github.com/methaneex-oss/AURIONS/actions/runs/47330830276), artifact ID `15838728131`.

Official structured-data CC0 terms were captured and fingerprinted. Contribution provenance and factual accuracy still require review.

### StrategyQA

- Pinned repository commit: `1ba1e97452e189569357876f2854b01357ffbe37`.
- Accepted: 2,044 train, 226 frozen dev, 489 official blind test questions.
- Excluded: 15 train and 3 dev records without multi-step decompositions; two conflicting train duplicates; one exact test duplicate.
- Official test set has no labels/decompositions; it is blind-only, not scoreable for accuracy.
- Workflow: [47331921769](https://github.com/methaneex-oss/AURIONS/actions/runs/47331921769), artifact ID `15839784175`.

The repository MIT licence and research references support candidate status. Third-party Wikipedia-derived fields were excluded. Independent review of licence scope remains pending.

## 4. Root-cause corrections made during self-review

1. LOC package import initially loaded the full `aurions_ml` package and required PyTorch. The metadata workflow now invokes the standard-library-only script directly.
2. LOC item JSON wraps the bibliographic record under `item`; the preflight now validates that nested record rather than assuming a top-level ID.
3. The LOC metadata request initially timed out at 20 seconds. The successful workflow uses a bounded 90-second request timeout.
4. The LOC OCR index heading was not stable across fetches. The cleaner now trims the index only when a heading is detected near the end of the file; otherwise it retains the remaining text and records that no index was removed.
5. GSM8K arithmetic annotations included floor division and a fractional right-hand expression. The verifier was extended to support these with a restricted Decimal evaluator.
6. StrategyQA contains short decompositions and duplicate questions. Non-multi-step rows are excluded, exact duplicates are deduplicated, and conflicting duplicate groups are fully excluded into a separate review file.
7. The official StrategyQA test split has no gold labels. The pipeline now preserves it as an unlabeled blind question set instead of fabricating boolean labels.
8. A StrategyQA test assertion used the prior split-state label; the expected state was corrected to match the explicit frozen-validation policy.

## 5. Builder findings and residuals

The source staging implementation is bounded and reproducible, but the corpus is not complete.

- Independent legal review for LOC, GSM8K, Wikidata and StrategyQA: **pending**.
- AURIONS source authorization and owner decision records: **not created**.
- Full PII/sensitive-content scanning: **not implemented**. LOC's email/phone/SSN pattern scan is preliminary only.
- Human OCR/content review and historical-bias review: **pending**.
- GSM8K independent word-problem/solution verification: **pending** beyond arithmetic annotation consistency.
- Wikidata semantic fact/reference verification and representative sampling: **pending**.
- StrategyQA answer/decomposition verification and question-quality review: **pending**.
- Cross-source near-duplicate and benchmark-contamination audit: **pending**.
- Candidate record conversion to the canonical AURIONS v1 record schema: **not started**.
- Deterministic train/validation/held-out corpus assembly and manifest sealing: **not started**.
- Existing admission gate execution on real source records: **not started**.
- Real-corpus training and capability evaluation: **not started**.

All staged artifacts are quarantined GitHub workflow artifacts with 14-day retention, currently expiring 2026-12-18. The source URLs, pinned revisions and hashes are recorded in the source reports so the artifacts can be reproduced. No paid API, dataset or compute dependency was introduced.

## 6. Verification status

At the time this self-review was committed, the latest owned-model baseline run for the source-staging test suite was being rerun after correcting one stale StrategyQA split-state assertion. The previous run had 102 passed tests, 18 subtests passed and one assertion failure; the failure was in the expected test string, not in source processing. The exact revision `f01d294e55dd18775b58e299504c577464de5899` must receive a successful full baseline run before this self-review can be considered Builder-clear.

C++ Core matrix verification passed at the immediately preceding source/test revision; the latest run is pending. No independent verdict or Project Director acceptance is claimed.
