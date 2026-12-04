# Project Builder Self-Review — Foundation Corpus v1 Source Staging

**Repository:** `methaneex-oss/AURIONS`  
**Branch:** `impl/experience-continuity`  
**Code/test revision under review:** `9e42d60e8d393cc9194aedd4619e5fa56e7dbbb1`  
**Base infrastructure revision:** `9009d612dd8b227247a32e7ddb6932f16e138d91`  
**Review role:** Project Builder self-review; not Independent Reviewer clearance, Blind Fresh Tester verdict, or Project Director acceptance.

## 1. Bounded objective

Build a reproducible, free-only, source-specific staging layer for six candidate source families plus a metadata-only LOC expansion pilot that complement the existing AURIONS Foundation Corpus v1 record and admission infrastructure:

1. Library of Congress historical prose.
2. GSM8K arithmetic reasoning.
3. Wikidata CC0 structured knowledge.
4. StrategyQA multi-hop reasoning.
5. OpenAlex CC0 scholarly metadata.
6. OpenAssistant OASST1 human-generated conversation and human-rating signals.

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

- `ml/python/aurions_ml/oasst_source_staging.py`
  - Pins OpenAssistant/OASST1 revision `fdf72ae0827c1cda404aff25b6603abec9e3399b` and captures the dataset card and Apache-2.0 LICENSE digests.
  - Uses only ready-for-export conversation trees; requires English, explicit human-generated status, positive review, no deletion, at least three human reviews, zero PII/spam/language-mismatch/safety labels and quality >= 0.70.
  - Excludes raw user IDs, model names, message/tree IDs and timestamps; retained internal IDs are SHA-256-derived.
  - Splits by complete conversation tree into 80/10/10 hash partitions and emits separate filtered-source and unadmitted candidate artifacts.
  - Preserves human rating summaries as feedback signals; does not claim factual verification or correction evidence.
  - Runs the corpus privacy/exact/near-duplicate scanner over all three candidate splits.

- `ml/python/aurions_ml/candidate_corpus.py`
  - Converts GSM8K, StrategyQA, Wikidata, OpenAlex and LOC content into strict unadmitted candidate records.
  - Preserves source refs, source-content digests, split, language, record type and structured task/answer/reasoning/feedback fields.
  - Rejects malformed final-answer markers, insufficient structured claims, invalid DOIs and duplicate candidate IDs.
  - Candidate JSONL remains explicitly not admitted and not training-authorized.

- `ml/python/aurions_ml/candidate_record_binding.py`
  - Binds a staged candidate only to exactly one matching source identity and digest in an existing `AdmissionResult`.
  - Copies source origin, licence, authorization, owner approval and transformation lineage from the admitted source.
  - Defaults quality to pending and rejects mismatched sources/splits; it cannot create an admission result or source approval.

- `ml/python/aurions_ml/__init__.py`
  - Lazily imports model classes so dataset/provenance utilities do not require PyTorch merely to import the package.
  - Existing model exports remain available on explicit access.

- `ml/python/aurions_ml/corpus_quality.py`
  - Scans record text for email-like, phone/numeric-identifier-like, SSN-like and common credential patterns.
  - Emits only record IDs and signal counts; it does not emit matched values.
  - Detects normalized exact duplicates with SHA-256.
  - Uses bounded 64-bit SimHash plus locality-sensitive bands for near-duplicate triage.
  - Fails closed for short records that have not received near-duplicate coverage, skipped common bands and pair-budget overflow.
  - Is explicitly not a comprehensive PII/sensitive-content scanner or quality-approval mechanism; it has not yet been run on a real canonical corpus.

- `ml/python/aurions_ml/openalex_source_staging.py`
  - Pins the official OpenAlex data-licence text to a commit in the OpenAlex documentation repository.
  - Uses the unauthenticated public API tier without an API key.
  - Retains DOI/title/year/topic/citation/reference metadata only; excludes abstracts, author names, ORCIDs, affiliations, full-text URLs and article content.
  - Explicitly excludes the separate MAG Format snapshot, whose licence is ODC-BY rather than CC0.
  - Records the provider-reported `cost_usd` metadata and the fact that no paid key/account was used.

- `ml/python/aurions_ml/loc_collection_discovery.py`
  - Scans the official LOC Selected Digitized Books metadata sample without downloading OCR or full text.
  - Applies English, single-catalog-contributor, publication-date, declared-text-resource and collection-rights filters.
  - Excludes known creator death dates after 1955; keeps unknown lifespans explicitly pending authority lookup.
  - Emits deterministic JSONL plus source/manifest/README digests and explicit not-authorized/not-acquired state.
  - Does not treat catalog creator dates as independent authority verification or collection-level rights as item-level legal clearance.

### Workflows and tests

Six source-specific GitHub Actions workflows stage LOC, GSM8K, Wikidata, StrategyQA, OpenAlex and OASST1 candidates as quarantined artifacts. A seventh LOC collection-discovery workflow scans the official 1,000-record metadata sample and emits 200 additional metadata-only candidates; it does not download text. Unit tests cover metadata identity, rights gates, deterministic cleanup, JSONL validation, arithmetic annotation evaluation, split leakage, field allowlists, duplicate handling, blind-test extraction, metadata-only OpenAlex output and LOC metadata-shape handling.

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



### OpenAlex

- Pinned official data licence: `ourresearch/openalex-docs` commit `8cec9dba1ee17af56e5de4666f63650a02fb798b`.
- 100 works with unique DOI; no abstracts, author names, ORCIDs, affiliation strings, full-text URLs or article content retained.
- Primary-topic distribution: 50 Physical Sciences, 25 Social Sciences, 20 Life Sciences, 5 Health Sciences. This is a top-cited non-random pilot, not representative.
- The official API was used without an API key or paid account; the provider response reported `cost_usd=0.0001`, retained in the manifest.
- Workflow: [47332963927](https://github.com/methaneex-oss/AURIONS/actions/runs/47332963927), artifact ID `15840285564`.

The pinned official OpenAlex licence states API data is CC0 and identifies the MAG Format snapshot as a separate ODC-BY exception. The staging uses the API, not the MAG snapshot. Independent review of the licence scope and API access tier remains pending.

## 4. Root-cause corrections made during self-review

1. LOC package import initially loaded the full `aurions_ml` package and required PyTorch. The metadata workflow now invokes the standard-library-only script directly.
2. LOC item JSON wraps the bibliographic record under `item`; the preflight now validates that nested record rather than assuming a top-level ID.
3. The LOC metadata request initially timed out at 20 seconds. The successful workflow uses a bounded 90-second request timeout.
4. The LOC OCR index heading was not stable across fetches. The cleaner now trims the index only when a heading is detected near the end of the file; otherwise it retains the remaining text and records that no index was removed.
5. GSM8K arithmetic annotations included floor division and a fractional right-hand expression. The verifier was extended to support these with a restricted Decimal evaluator.
6. StrategyQA contains short decompositions and duplicate questions. Non-multi-step rows are excluded, exact duplicates are deduplicated, and conflicting duplicate groups are fully excluded into a separate review file.
7. The official StrategyQA test split has no gold labels. The pipeline now preserves it as an unlabeled blind question set instead of fabricating boolean labels.
8. A StrategyQA test assertion used the prior split-state label; the expected state was corrected to match the explicit frozen-validation policy.
9. The OpenAlex transparency page returned HTTP 403 from the GitHub runner. The workflow now captures the pinned official OpenAlex documentation licence file directly from the official GitHub repository and verifies both the CC0 grant and the separate MAG snapshot exception. The API request uses no API key; its reported cost metric is retained rather than treated as a user charge.
10. LOC collection discovery initially assumed every catalog contributor had lifespan dates and misread the nested item/contributor metadata shape. The filter now retains one catalog contributor when lifespan is unknown, labels authority verification as pending, and reads the actual row/item date/resource fields.
11. The LOC discovery output then exposed a sort-key comparison between null and integer death years. Unknown lifespan values now sort after known dates. The multi-contributor negative-test expectation was aligned with the actual fail-closed reason.

## 5. Builder findings and residuals

The source staging implementation is bounded and reproducible, but the corpus is not complete.

- Independent legal review for LOC, GSM8K, Wikidata and StrategyQA: **pending**.
- AURIONS source authorization and owner decision records: **not created**.
- Full PII/sensitive-content scanning: **not implemented**. LOC's email/phone/SSN pattern scan is preliminary only.
- Human OCR/content review and historical-bias review: **pending**.
- GSM8K independent word-problem/solution verification: **pending** beyond arithmetic annotation consistency.
- Wikidata semantic fact/reference verification and representative sampling: **pending**.
- OpenAlex semantic metadata verification and representative topic sampling: **pending**.
- StrategyQA answer/decomposition verification and question-quality review: **pending**.
- The deterministic privacy/exact/near-duplicate triage component is implemented and CI-verified. It has been run against OASST1 candidate splits, but not yet against all canonical source candidates.
- OASST1: 441 conversation candidates (364 train, 42 validation, 35 held-out); the quality screen found four near-duplicate train pairs, one phone-like held-out flag, and eleven short records. All remain blocked pending human review.
- Human review of privacy signals, short records and near-duplicate candidates: **pending**.
- Cross-source benchmark-contamination audit: **pending**.
- Candidate record conversion to the canonical AURIONS v1 record schema: **not started**.
- Deterministic train/validation/held-out corpus assembly and manifest sealing: **not started**.
- Existing admission gate execution on real source records: **not started**.
- Real-corpus training and capability evaluation: **not started**.

All staged artifacts are quarantined GitHub workflow artifacts with 14-day retention, currently expiring 2026-12-18. The source URLs, pinned revisions and hashes are recorded in the source reports so the artifacts can be reproduced. No paid API, dataset or compute dependency was introduced.

## 6. Verification status

- Owned-model baseline run: [47332983564](https://github.com/methaneex-oss/AURIONS/actions/runs/47332983564), exact code/test head `597b1fdb78c47c74b687d3ae57a03cf93c05281c` — **SUCCESS**.
- Full Python suite: **107 passed, 18 subtests passed**.
- Provider runtime: **19 passed, 18 subtests passed**.
- C++ Core matrix: [47333150936](https://github.com/methaneex-oss/AURIONS/actions/runs/47333150936) — **SUCCESS** on a later docs-only branch head; GCC/Ubuntu 24.04, GCC/Ubuntu 22.04, GCC/ASan+UBSan/Ubuntu 24.04, and Clang/Ubuntu 24.04 all passed; CTest **13/13 passed**.
- Source staging workflows: LOC [47329550424](https://github.com/methaneex-oss/AURIONS/actions/runs/47329550424), GSM8K [47330258091](https://github.com/methaneex-oss/AURIONS/actions/runs/47330258091), Wikidata [47330830276](https://github.com/methaneex-oss/AURIONS/actions/runs/47330830276), StrategyQA [47331921769](https://github.com/methaneex-oss/AURIONS/actions/runs/47331921769), OpenAlex [47332963927](https://github.com/methaneex-oss/AURIONS/actions/runs/47332963927), and LOC metadata discovery [47344523144](https://github.com/methaneex-oss/AURIONS/actions/runs/47344523144) — all **SUCCESS**.
- Latest owned-model baseline [47348507887](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507887), exact code/test revision `9e42d60e8d393cc9194aedd4619e5fa56e7dbbb1`: **SUCCESS**; full Python suite **136 passed, 18 subtests passed**; provider runtime **19 passed, 18 subtests passed**.
- Privacy/duplicate tests cover privacy-value non-disclosure, exact duplicates, near-duplicate triage, pair-budget overflow, short-record blocking, JSONL CLI and duplicate-ID rejection.
- OASST1 staging [47348507931](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507931): **SUCCESS**; filtered 1,086 messages into 441 candidates and ran all three split quality scans.
- C++ Core matrix [47348507919](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507919): **SUCCESS**; GCC/Ubuntu 24.04, GCC/Ubuntu 22.04, GCC/ASan+UBSan/Ubuntu 24.04 and Clang/Ubuntu 24.04 passed; CTest **13/13 passed**.

The source code and tests at the exact code/test head are CI-verified. This is Builder verification only. No independent verdict, source authorization, dataset admission, real-corpus training, model activation, or Project Director acceptance is claimed.
