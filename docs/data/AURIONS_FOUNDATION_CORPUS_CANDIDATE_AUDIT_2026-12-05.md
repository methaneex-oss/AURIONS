# AURIONS Foundation Corpus Candidate Audit — 2026-12-05

## Executive decision

**Not ready for general-purpose foundation training.** The first acquisition and screening pass is complete, and the training-window sampler has been corrected and covered by tests. The resulting candidate package is useful for a small, controlled learning pilot, but it is not yet a clean, independently approved corpus and is too narrow for the stated English-general, knowledge-and-reasoning objective.

No source authorization records were created. No canonical training records were admitted. No dataset manifest was sealed. No real-corpus training was started. The only model checkpoint produced by CI is explicitly synthetic-only and quarantined.

## Acquired and verified source artifacts

All five source-staging workflows completed successfully on the training branch. The artifacts below were downloaded and their ZIP SHA-256 digests were independently checked against the GitHub artifact digests. Retention is 90 days (through 2027-03-05).

| Source | Staged material | Candidate split use | Artifact evidence |
|---|---:|---|---|
| GSM8K | 7,473 train; 1,319 test | Train / frozen held-out | [Run 47569423480](https://github.com/methaneex-oss/AURIONS/actions/runs/47569423480), artifact 15952684624, SHA-256 b8c7b858014670d06cea57fc1e143b9eb77f92338f7ec78b1020cf144cbc743b |
| StrategyQA | 2,044 train; 226 dev; 489 unlabeled test | Train / validation / blind held-out | [Run 47569431893](https://github.com/methaneex-oss/AURIONS/actions/runs/47569431893), artifact 15952369768, SHA-256 11db6c078f1d9eb21bc8b7ee96d3e1fff2f42cb6fa0cec905e15ca313cf54a9d |
| Library of Congress | One cleaned 1884 Thomas Jefferson biography; 76,810 words | Train-only candidate | [Run 47566873496](https://github.com/methaneex-oss/AURIONS/actions/runs/47566873496), artifact 15951879729, SHA-256 19f2f216200b2aefa4c124a6cacbe08d4fbf68ad11e6c0cd4525c8664282aed7 |
| Wikidata | 24 non-human entities; 470 referenced claims | Structured-knowledge candidate only | [Run 47566882289](https://github.com/methaneex-oss/AURIONS/actions/runs/47566882289), artifact 15952327622, SHA-256 24be3645c34b02fbc4e42d18b73dfa85e1ec2177234aeb00f56ed4a2b7053471 |
| OpenAlex | 100 scholarly metadata records; no abstracts or author fields | Exclude from initial language-model text | [Run 47566885892](https://github.com/methaneex-oss/AURIONS/actions/runs/47566885892), artifact 15952054486, SHA-256 4c7f7dc94a8d2edfbb006fa750e4d9a5ea935e81aeb89ff921f882c939222fde |

The GSM8K, StrategyQA, LOC, and Wikidata artifacts remain quarantined candidates. OpenAlex is retained as metadata evidence, not treated as a prose corpus. OASST1 was not acquired or included, per Project Director instruction. Synthetic sources such as SmolTalk and Cosmopedia were not forced into the original-source renderer.

## Quality and leakage findings

### GSM8K

- 7,473 train and 1,319 test records; all records have the required fields and final-answer markers.
- 23,716 train and 4,282 test arithmetic annotations were independently evaluated by the staging validator; zero arithmetic-annotation mismatches.
- Zero exact duplicate questions within either split; zero normalized train/test question overlap.
- The added full scan completed with zero privacy-pattern flags and zero skipped near-duplicate buckets.
- Two train-only near-duplicate candidates remain for independent adjudication:
  - train:02484 / train:06692: strong template duplicate (token-set Jaccard 0.931); likely retain one and exclude the other after reviewer confirmation.
  - train:01180 / train:02400: similar wording (Jaccard 0.840), but the questions differ; do not auto-delete either.
- The dataset card/paper reports a residual answer-disagreement rate of approximately 1.7%; item-level independent solution verification and benchmark-contamination review remain pending.
- The official test split is frozen and never used for training.

### StrategyQA

- 2,044 train, 226 dev, and 489 test records. Test labels and decompositions are absent; it remains blind held-out material.
- The staging allowlist retains only qid, question, answer, and decomposition. Wikipedia-derived facts, term, description, and evidence fields were excluded.
- Two records in one conflicting duplicate train-question group were excluded; one exact duplicate test question was deduplicated; 15 short-decomposition records were excluded.
- No exact question or qid overlap within or across staged splits. The complete cross-split near-duplicate screen, with a minimum 12-token and 0.80 token-set-Jaccard gate to avoid short-question false positives, found no qualifying near duplicates. No privacy-pattern flags were found. The reproducible StrategyQA quality-audit script and JSON report are included in the latest quarantined artifact. The duplicate-review sidecar contains only record IDs and normalized-question digests, not duplicate question/answer/decomposition text.
- Semantic answer verification, decomposition-quality review, and benchmark-contamination review remain pending.

### Library of Congress

- One source only: *Thomas Jefferson* (1884), by John Torrey Morse.
- The cleaned text contains 76,810 words. OCR heuristics report a 1.0 printable-character ratio, no replacement/control/NUL characters, no low-alpha windows, and no email/phone/SSN-pattern hits.
- Front matter and a reliably detected index were removed. The text still contains historical line-wrap hyphenation and a small number of repeated lines; it is not a broad or fully normalized language corpus.
- The Library of Congress item states that the collection is public domain and free to use/reuse. Rights review is still preliminary; independent review of the source statement and jurisdiction evidence remains pending. Historical-bias review is also pending.

### Wikidata

- 24 accepted non-human entities and 470 referenced claims; English labels; deprecated claims and wiki-article prose excluded.
- The sample is the first bounded result set from a live SPARQL query, not a representative sample. The result can change as Wikidata changes.
- Duplicate-claim review, external-reference verification, and semantic fact verification remain pending. It is too small to materially solve the language-corpus shortfall.

### OpenAlex

- 100 unique-DOI records, limited to titles and scholarly metadata. Abstracts, author names, ORCIDs, affiliations, and full-text URLs were excluded.
- This is a top-cited, non-random pilot sample, not a language corpus; exclude it from the initial language-model text.
- The one unauthenticated list request reported cost_usd: 0.0001. It used no API key and no paid service. OpenAlex documents a free no-key daily allowance; the reported amount is usage against that allowance, not evidence of a paid charge. No paid API plan or prepaid credits were used.

## Candidate split plan

Subject to independent review and Director authorization:

- **Train:** GSM8K train; StrategyQA train; the LOC text; optionally a separately reviewed structured Wikidata representation.
- **Validation:** StrategyQA dev.
- **Held-out:** GSM8K test and unlabeled StrategyQA test. Neither test split enters training or tokenizer fitting.
- **Exclude from initial language-model text:** OpenAlex metadata. Do not use OASST1. Do not relabel synthetic sources as original-source material.

This plan respects source-file separation: each acquired split is a distinct source artifact. No record-level authorization, quality approval, or sealed-manifest admission has been fabricated.

## Training-pipeline self-review

The Builder found and corrected a real sampling defect: the previous fixed stride selected heavily overlapping context windows, so many steps revisited almost the same token span. Training now uses deterministic, seeded corpus-wide window sampling; bounded permutations are used for corpora up to one million windows, with Floyd's deterministic sampling without replacement for larger corpora, using O(steps) auxiliary memory. Tests cover reproducibility, corpus coverage, cycling behavior, large-corpus uniqueness, runtime-state restoration, and non-integer control rejection.

The current owned model is still a small randomly initialized decoder: 2 Transformer layers, width 48, context 2,048, and approximately 167,104 parameters at vocabulary size 512. train_admitted_dataset defaults to 60 steps and caps runs at 500 steps. It implements only foundation_pretraining; instruction SFT is not implemented. A trained checkpoint remains quarantined and non-activatable.

The full model-baseline workflow passed on the code revision that introduced the sampler: Python model/admission/training/inference tests, C++ build and tests, C++ candidate-preview integration, synthetic-only checkpoint production, and local inference. That CI run used synthetic test data; it did not train on the acquired source artifacts.

At 500 steps, the current worker processes at most 500 sampled windows of 2,048 token positions. That is a controlled pilot, not evidence of a generally capable language model. The acquired prose/reasoning material is roughly 866,245 word-like units before optional structured Wikidata material; the current mix is still dominated by grade-school mathematics and a small multi-hop QA set. It lacks broad, diverse, contemporary English prose and conversational coverage. It is not enough to claim the requested general-purpose capability.

## Larger-corpus candidate not admitted

WikiText-103 is a plausible scale candidate: its dataset card describes over 100 million tokens and 1,801,350 training examples. It was not acquired because its repository metadata lists CC-BY-SA-3.0 and GFDL tags while the dataset metadata/README also describes CC-BY-SA 4.0. That licensing discrepancy, together with the need for a fresh privacy, quality, and benchmark-contamination audit, prevents calling it a clean admitted source today. See the [dataset card](https://huggingface.co/datasets/Salesforce/wikitext) and [dataset metadata](https://huggingface.co/datasets/Salesforce/wikitext/tree/main).

## Project Builder self-review

The complete Project Builder self-review is recorded in [PROJECT_BUILDER_SELF_REVIEW_PR50_2026-12-05.md](../reviews/PROJECT_BUILDER_SELF_REVIEW_PR50_2026-12-05.md). It records eleven defects found and corrected during Builder scrutiny, including exact split-leakage decision handling, staged-input digest verification, blind-test label/rationale exclusion, StrategyQA schema hardening, archive pinning and duplicate-review sidecar redaction, large-corpus sampling, PyTorch process-state restoration, just-in-time admission revalidation, finite metric checks, and non-finite arithmetic annotation rejection.

The self-review also records remaining non-Builder-waivable gates: no source authorization/admission/sealed manifest, no worker-dispatch integration, a small prototype model, limited eight-window evaluation, and insufficient breadth for general-purpose training.

## Gates still open

1. Independent Reviewer: verify source provenance/terms, GSM8K residual-error and duplicate findings, StrategyQA semantic quality, LOC rights/OCR/bias, and Wikidata claim quality.
2. Blind Fresh Tester: execute the exact-head acquisition, quality-screen, split-isolation, training-window-sampling, and quarantined-checkpoint tests without relying on Builder conclusions.
3. Project Director: after those reports, decide which source artifacts to authorize, whether to exclude Wikidata/LOC, and whether to approve a bounded 500-step pilot or require a larger broad-English corpus first.
4. Only after authorization records, approved record-level quality, a sealed manifest, and a successful admission result may real-corpus training start.

**Current state:** acquisition completed; source artifacts hash-verified; Builder self-tests passed at the recorded code revision; corpus quality and rights approvals pending; dataset not admitted; real training not started.

## Source-rights evidence refresh — 2026-12-08

This is a source-level evidence inventory, not a fabricated authorization record. A license on a repository's code is not automatically assumed to license an externally hosted dataset. The canonical governance authorizations, record-level approvals, sealed manifest and training admission remain absent.

| Candidate source | Evidence pinned or inspected | Rights finding | Gate |
|---|---|---|---|
| GSM8K | Upstream repository `openai/grade-school-math`, commit `3101c7d5072418e28b9008a6636bde82a006892c`; root LICENSE blob `9e84fcbc4d81a1f433c90caf9f1cef373c12edae`; dataset card identifies MIT. | MIT license is present in the exact source repository containing the staged dataset files. Retain required copyright/license notice and attribution. | **Rights evidence provisionally sufficient for Director authorization**; source-level approval and quality review still required. |
| StrategyQA train/dev | Official repository `eladsegal/strategyqa`, commit `1ba1e97452e189569357876f2854b01357ffbe37`; LICENSE blob `48ca3c975810a2eebbe3621ddb7516386e761c1f`; README explicitly identifies the official dataset files, and the staged train/dev files are inside this exact repository tree. | The MIT LICENSE and official dataset files are co-located in the pinned repository. The staging allowlist retains only qid/question/answer/decomposition and excludes facts, term, description and evidence fields that may contain or derive from Wikipedia content. The separate official test archive is excluded from this candidate; no rights assumption is made for it. | **Rights evidence sufficient to proceed to independent review and Director authorization for train/dev only**; external test archive remains excluded. |
| Library of Congress 1884 book | Item-specific LOC record: https://www.loc.gov/item/unk83015035/ | The exact item record states the book is public domain and free to use and reuse. This is stronger than inferring status from publication year alone. | **Rights evidence provisionally sufficient for Director authorization**; retain the item record, acquisition URL and text digest. |
| Wikidata structured claims | Official Wikidata licensing policy: https://www.wikidata.org/wiki/Wikidata:Licensing and https://www.wikidata.org/wiki/Help:About_data | Wikidata structured data is released under CC0 / public-domain dedication. Do not extend that conclusion to text in other Wikidata namespaces or third-party linked sources. | **Rights evidence provisionally sufficient for the staged structured data**; preserve entity/claim references and external-source provenance. |
| AQuA-RAT | Pinned upstream `google-deepmind/AQuA` commit `26b64ed1f22208c6742f47df547dfd65088ec30d`; LICENSE blob `d7e363d0c7bf685f52c5a172d54aca328ca55d90`; archived repo includes the dataset files; external literature also identifies AQuA as Apache-2.0. | The root license is Apache-2.0, but its text uses the term “software”; a distinct dataset-content grant was not found in the README. Do not treat the repository license alone as conclusive for crowdsourced content. | **Conditional**; obtain dataset-specific rights confirmation or exclude from admitted training. |
| CommonsenseQA | PR #53 stages the dataset as a quarantined candidate; direct dataset-content rights have not yet been captured as an exact pinned evidence artifact in this repository. | Do not infer a dataset license from the staging code or an unrelated mirror. | **Blocked pending direct source rights evidence**. |

### Consequence for real-corpus training

The current evidence supports progressing the rights-review workflow for GSM8K, the LOC item, and the staged Wikidata structured claims. StrategyQA train/dev now have pinned repository-level MIT evidence and are included in the unified candidate; its separate test archive remains excluded. AQuA-RAT remains outside pending independent content-rights/semantic review. CommonsenseQA has pinned dataset-card and maintainer MIT evidence. All sources still require canonical source authorization and manifest admission.

No source authorization, training authorization, dataset admission, manifest seal or training run is created by this evidence refresh. The Director's broad build authorization does not turn an uncertain third-party grant into a verified license. The source authorization must bind the exact source bytes, terms evidence digest, intended purpose, scope, expiry/revocation status and decision reference before admission can pass.

### External evidence references

- GSM8K dataset card: https://huggingface.co/datasets/openai/gsm8k
- GSM8K exact pinned license: https://github.com/openai/grade-school-math/blob/3101c7d5072418e28b9008a6636bde82a006892c/LICENSE
- StrategyQA exact pinned official code license: https://github.com/eladsegal/strategyqa/blob/1ba1e97452e189569357876f2854b01357ffbe37/LICENSE
- StrategyQA official dataset location: https://allenai.org/data/strategyqa
- StrategyQA published license attribution: https://papers.nips.cc/paper_files/paper/2022/file/9d5609613524ecf4f15af0f7b31abca4-Supplemental-Conference.pdf
- AQuA exact pinned upstream license: https://github.com/google-deepmind/AQuA/blob/26b64ed1f22208c6742f47df547dfd65088ec30d/LICENSE
- LOC item-specific rights statement: https://www.loc.gov/item/unk83015035/
- Wikidata structured-data license: https://www.wikidata.org/wiki/Wikidata:Licensing

## Unified foundation-corpus candidate — 2026-12-08

A deterministic composition pass now combines the three source artifacts with source-level rights evidence that is sufficiently explicit to continue through independent review: GSM8K (MIT), CommonsenseQA (MIT dataset card plus original-maintainer evidence), and the item-specific LOC public-domain book. It deliberately excludes StrategyQA pending direct dataset-host terms capture, AQuA-RAT pending independent content-rights/semantic review, and Wikidata from language-model text because the current sample is a small structured-claims set.

**Composition workflow:** [Run 48041021531](https://github.com/methaneex-oss/AURIONS/actions/runs/48041021531) — SUCCESS. The workflow first ran the focused corpus-builder regression suite (**5 passed**), downloaded the exact pinned staging artifacts, verified source and derived digests, composed the splits, built JSONL, plain-text and Parquet outputs, and asserted that no authorization, seal, admission, or training state was created.

**Candidate artifact:** `aurions-foundation-corpus-candidate-v1`, artifact ID `16158408849`, 10,243,481 bytes, SHA-256 `bb6a3bd535cded210d56e75749f4682a8e6d6be0ba1b9d1a36af28972b98a35d`. Downloaded independently and verified every JSONL, text and Parquet file against the candidate manifest.

| Split | Records | Word-like units | Training text bytes | Parquet |
|---|---:|---:|---:|---|
| Train | 16,463 | 1,062,075 | 5,977,425 | Built and digest-verified |
| Validation | 1,968 | 114,075 | 638,238 | Built and digest-verified |
| Held-out | 2,459 | 169,143 | 943,557 | Built and digest-verified |
| **Total** | **20,890** | **1,345,293** | **7,559,220** | **All three splits built** |

The training split contains GSM8K train records after a deterministic 90/10 train/validation partition, all admitted-candidate CommonsenseQA train records, and the LOC book as train-only prose. Validation contains the held-back GSM8K records plus CommonsenseQA validation. Held-out contains the official GSM8K test split plus the unlabeled CommonsenseQA test split. The CommonsenseQA test rows are checked to contain no answer label. Exact normalized question leakage across the composed train/validation/held-out sets is zero. The original held-out source files remain unchanged; only the composed training text and JSONL projections are created.

**Integrity evidence**
- Candidate manifest SHA-256: `44d834a5820eaef99732065c2c1e831f28e8e64568a45b16af0e05302732e7be`.
- Train text SHA-256: `faa61c3513c98150bd3e461b0ad22049c9c4a5cb68ad01e37a952bdd50f37b12`.
- Validation text SHA-256: `06f4854a6bbfff444d31e192f9513fe2d40bec714064ae1897fe989aa4dbef19`.
- Held-out text SHA-256: `b6424064dc488bd4d5358553f2d0213429aa7f2430b4adb25f1e08ebe839fd3a`.
- The artifact manifest and all three JSONL/text/Parquet payload digests matched after independent artifact download.

### What this candidate does and does not establish

This is a real, source-derived, split-isolated corpus candidate, not a synthetic CI fixture. It materially improves the foundation corpus from the earlier ~866k word-like units of narrow candidates to approximately 1.345M word-like units across arithmetic reasoning, commonsense multiple-choice QA, and one historical prose source. It is still too narrow and historically skewed to be called a general-purpose foundation corpus. Semantic answer verification, near-duplicate review, benchmark-contamination audit, and historical-bias review remain open.

**No real training has started.** The artifact is not a sealed dataset manifest; no source authorization records were created; no training admission passed; no model weights were updated. The training worker must continue to reject this candidate until independent rights/quality review, source-specific Director authorization, a sealed manifest, and the canonical admission gate all pass. The candidate is an input to that process, not a bypass around it.


## Composition-head reconciliation — 2026-12-08

**Correction to the earlier composition note above:** the original successful artifact `16158408849` was produced from workflow head `1af7f81139edf313625d2a30ed86710d40c404f6`. At that exact SHA, the builder composed GSM8K, CommonsenseQA and the LOC item; StrategyQA was not yet included. The current PR #55 builder head `4f4179acbd3b45bd5f87f7a72e7bad867fd312c2` adds StrategyQA train/dev, using the pinned official repository commit and strict field allowlist. Therefore the earlier artifact and its split counts/digests are **not evidence for the current PR head** and must not be presented as the current four-source corpus artifact.

The current builder composes four sources: GSM8K, CommonsenseQA, StrategyQA train/dev, and the item-specific LOC book. StrategyQA's external unlabeled test archive remains excluded; only qid, question, answer and decomposition fields are retained, while facts, term, description and evidence fields are excluded. The candidate manifest binds the StrategyQA staging-manifest digest, repository commit, MIT license digest and source record IDs. This is a Builder-verified rights-evidence path only; independent legal/quality review and Director authorization remain outstanding.

**Current-head status:** a fresh composition workflow and artifact are required for `4f4179acbd3b45bd5f87f7a72e7bad867fd312c2`. Until that workflow succeeds and its output digests are independently checked, the current four-source candidate has no verified artifact-level counts or hashes. The earlier three-source artifact remains historical evidence only.


## Current four-source artifact verification — 2026-12-08

**Current PR #55 builder/test head:** `370453a1858e9dea547e3a600186415bccacf0aa`.

**Current-head composition workflow:** [48055976444](https://github.com/methaneex-oss/AURIONS/actions/runs/48055976444) — SUCCESS. The workflow ran the focused corpus-builder tests, downloaded the exact pinned GSM8K, CommonsenseQA, StrategyQA train/dev and LOC source artifacts, composed all splits, reopened each Parquet file and compared the persisted rows with the source rows, asserted all governance flags remain false, and published the artifact.

**Current four-source artifact:** `aurions-foundation-corpus-candidate-v1`, artifact ID `16165716089`, 10,981,735 bytes, SHA-256 `a8f5749f1b69c5333b2b6a4425a6d9b6280c8ad383bcf73e5a6c6bfb29ce9c69`. I downloaded the artifact independently and recomputed the ZIP SHA-256; it matched the Actions artifact digest. I independently checked the candidate manifest and all nine split payload digests (JSONL, text and Parquet); all matched. All three JSONL files parse using LF-delimited JSONL framing, and every record's `content_sha256` matches its normalized text.

| Split | Records | Word-like units | Source composition |
|---|---:|---:|---|
| Train | 18,507 | 1,150,365 | GSM8K 6,726; CommonsenseQA 9,736; StrategyQA 2,044; LOC 1 |
| Validation | 2,194 | 123,805 | GSM8K 747; CommonsenseQA 1,221; StrategyQA 226 |
| Held-out | 2,459 | 169,143 | GSM8K 1,319; unlabeled CommonsenseQA 1,140 |
| **Total** | **23,160** | **1,443,313** | **Four sources; StrategyQA has no held-out rows** |

- Candidate manifest SHA-256: `722a7583aad48b5d5a68887f3a58ea0dfdc4f91cae0bb46f3d94bbb0c5336f5c`.
- Train text SHA-256: `2c94d7ffd49a9101330eb360d315d08ef3e67c46452745d9a9c13752be8efa42`.
- Validation text SHA-256: `7838dd7f8540a7b4c7950a42bda4f00acd517801110b8ba09854277440160f25`.
- Held-out text SHA-256: `b6424064dc488bd4d5358553f2d0213429aa7f2430b4adb25f1e08ebe839fd3a`.

Independent structural checks found 2,270 StrategyQA rows across train/dev only (2,044 train, 226 validation), zero StrategyQA held-out rows, and 1,140 held-out CommonsenseQA rows with zero answer labels. All 23,160 JSONL records parsed and all per-record content digests matched. The ZIP and all payload digests were verified locally; Parquet was also reopened and row-compared in the exact-head CI workflow. The artifact manifest still explicitly states: no source authorization, no sealed manifest, no dataset admission, no training authorization and no real training.

**Quality remains a blocker:** near-duplicate review, semantic answer verification, benchmark-contamination audit, historical-bias review and independent source-rights review remain pending. The corpus is still a narrow pilot, not the general English corpus specified by the Director.
