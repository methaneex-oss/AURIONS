# Project Builder Self-Review — AURIONS PR #50

**Review role:** Project Builder (self-review only; not an Independent Reviewer verdict)  
**Repository:** `methaneex-oss/AURIONS`  
**Branch:** `fix/training-text-and-heldout-isolation-20261204`  
**Code self-review target:** `8100c817753063f82d06698349d2815984ce1964`  
**Final exact-head verification:** `2c83d8239edcee134ba15f7db066135a52d07ff1`  
**PR:** [#50](https://github.com/methaneex-oss/AURIONS/pull/50)  
**Independent handoff:** [Issue #51](https://github.com/methaneex-oss/AURIONS/issues/51)

## 1. Governance and review scope

Before this review run, the current governance files were freshly retrieved from the target branch and read:

- `docs/governance/BUILDER-OPERATING-PROTOCOL.md` — blob SHA `c5b569b5d924432476335230c2d609c7ca9ee8c9`.
- `docs/governance/PROJECT-DIRECTORSHIP-AND-TEAM-OPERATING-STANDARD.md` — blob SHA `6d904a076e126546cd63b6a5b6959f7cafbff218`.

Applicable requirements: Project Builder owns implementation, integration, self-review, relevant tests, correction, regression checks and evidence-complete handoff. Owner-reserved source authorization and final acceptance remain with the Project Director. Self-review is not independent review.

Review covered the complete PR diff against base commit `c65da8150a1f0244565aac7b25f4846157c40855`, including the training path, source-staging workflows, GSM8K and StrategyQA staging/audit logic, canonical record admission/renderer boundaries, artifact storage, inference quarantine, tests, and corpus evidence.

## 2. Builder verdict

**PARTIALLY CLEAR — all eleven in-scope defects found during Builder self-review were corrected and final exact-head CI passed. Real-corpus training is not ready or authorized.**

The code-level corrections below are implemented. The remaining blockers are not matters that a Builder may silently waive: source authorization and record-quality approval require owner decisions; end-to-end worker dispatch and general-purpose model readiness remain unimplemented capabilities.

## 3. Findings discovered and corrected

### F-01 — GSM8K exact train/test overlap did not affect the audit decision

**Severity:** High  
**Defect:** The audit reported exact normalized train/test overlap but did not include that count in its `screening_state` decision. A contaminated split could therefore have been reported as screen-complete.  
**Correction:** Exact cross-split overlap now forces `review_required`. Added a regression test that injects the same normalized question into both splits and asserts the audit blocks clearance.  
**Evidence:** `ml/python/aurions_ml/gsm8k_quality_audit.py`; `ml/python/tests/test_gsm8k_quality_audit.py`; correction commit `68f024c4dcf9648c82e7e3916159c6fe5a3f27c9`, regression coverage `16983d4cac6c61fb4d91aaab362d485a8a2a397a`.

### F-02 — Quality audits trusted staged files without binding them to staged manifest digests

**Severity:** High  
**Defect:** Both audit scripts hashed the manifest but did not verify that the LICENSE, README and split files still matched the digests recorded in that manifest. A changed artifact could be screened under stale provenance.  
**Correction:** GSM8K and StrategyQA audits now fail closed unless every staged input digest matches its staging manifest. Added tamper tests for both datasets.  
**Evidence:** `gsm8k_quality_audit.py`, `strategyqa_quality_audit.py`, and their tests; commits `68f024c4dcf9648c82e7e3916159c6fe5a3f27c9`, `553e72ef6091a67d340d10b31cb7d59771109c7d`, `6ff288911d084f5deecf41842673ee4a1f210f8f`, `140d7342abacf610a42aa00bdf6729d569f14879`.

### F-03 — StrategyQA blind test could retain labels or reasoning decompositions

**Severity:** Critical  
**Defect:** The held-out staging path accepted boolean and yes/no labels and could retain a non-empty decomposition. That contradicted the stated blind, unlabeled test boundary.  
**Correction:** Held-out answers must be null; any answer label is rejected. Held-out decompositions must be absent or empty and are normalized to an empty array. Added negative tests for boolean/string labels and rationale leakage.  
**Evidence:** `strategyqa_source_staging.py`, `test_strategyqa_source_staging.py`; commits `fed2fc7ac23e3f7c7a1aba5e56ee0c98a13a64e1`, `6b66cdc597e50de49de7b286e5da7204e3109aeb`, `7a5d24fe0f920650d0257d3357d2c0cfca010a9a`.

### F-04 — StrategyQA schema drift and duplicate JSON keys were silently tolerated

**Severity:** High  
**Defect:** Unknown source fields were silently discarded and duplicate JSON keys could be resolved by last-value-wins parsing.  
**Correction:** Staging now rejects fields outside the reviewed retained/excluded allowlist and rejects duplicate JSON object keys. Added tests for both cases.  
**Evidence:** `strategyqa_source_staging.py`, `test_strategyqa_source_staging.py`; commits `4829d5f726e25e248b6db3d34cf77927d22ad580`, `72b83deb11b0ae147560c70ec9dee1743da8db02`.

### F-05 — StrategyQA official test archive was fetched from a mutable URL without a pinned digest

**Severity:** High  
**Defect:** The manifest recorded the archive digest after download, but a future workflow run could silently acquire different bytes from the same URL.  
**Correction:** Pinned the reviewed official archive SHA-256 to `4911d85eb6721a93bed7645419df77e721808b32b9785dee14ad80e6249e0a90`; staging rejects any other archive. Added a 64 MiB compressed archive limit and a digest-mismatch test.  
**Evidence:** `strategyqa_source_staging.py`, `test_strategyqa_source_staging.py`; commits `2cd9a4e95c690a7b047a865745581669822516b7`, `00eac4cb7c7bd9b33aa7aad80efbbda2976e9c0c`, `c9ede942c58cdf22306c8255b654e7741b2d986d`, `de9a6fee6cef0e7167ab8928717a3c17233dc9d7`, `fd23c7ff0544aebd59c227c11527c1fafdc2c9b3`.

### F-06 — Large-corpus training-window selection sampled with replacement

**Severity:** Medium  
**Defect:** The large-corpus branch used random draws with replacement, so duplicate windows could be selected within a sampling cycle.  
**Correction:** Replaced it with Floyd's deterministic sampling algorithm, which samples without replacement using O(steps) auxiliary memory. The small-corpus path retains bounded permutations. Added a 2,000,001-window reproducibility/uniqueness/coverage test.  
**Evidence:** `training.py`, `test_admission.py`; commits `723525061a3aa5b95bc975167e87c3c1a2634f39`, `f86da01f0e527f1dd17b02dcf4b51da76203733e`.

### F-07 — Training mutated process-global PyTorch runtime state

**Severity:** Medium  
**Defect:** Training seeded the process CPU RNG and changed deterministic-algorithm and thread settings without restoring them. The original implementation also used `torch.manual_seed`, which can affect accelerator RNGs even though this path is CPU-only.  
**Correction:** Training now seeds only the CPU default generator and restores CPU RNG state, deterministic-algorithm enabled/warn-only flags, and thread count in a `finally` wrapper. Added regression assertions.  
**Evidence:** `training.py`, `test_admission.py`; commits `723525061a3aa5b95bc975167e87c3c1a2634f39`, `163dd3248845a82583e472dadd766474cbf138a5`, `ef6ffc9ff079a231a4cd181530e1691621b842dd`, `3cf94e0557ac6b8fe48a8ebcfbb31e03d517b162`.

### F-08 — Training controls and held-out metrics lacked explicit type/finiteness guards

**Severity:** Medium  
**Defect:** Non-integer step/seed values were not rejected at the API boundary, and a non-finite held-out loss could be serialized into a candidate artifact.  
**Correction:** Require integer steps and seed; reject non-finite initial validation, final validation, or held-out metrics before checkpoint creation. Added invalid-control tests.  
**Evidence:** `training.py`, `test_admission.py`; commits `163dd3248845a82583e472dadd766474cbf138a5`, `0b09b1f5a170d1a37a791baa4a9f239c951a32b0`, `344a1671954e2cf8fc8e12c30e48ce96de6430e8`.

### F-10 — StrategyQA duplicate-review sidecar retained raw excluded question/answer content

**Severity:** Medium  
**Defect:** The duplicate-review sidecar repeated full question, answer and decomposition content for records excluded or deduplicated by the staging filter. The quality audit screened the admitted split files, not this sidecar. That created an unnecessary secondary copy outside the audited training text.  
**Correction:** The sidecar now stores only split, status, qid list, record count and a SHA-256 of the normalized question. It no longer repeats raw text. Also corrected duplicate-key parser exception handling so the original duplicate-key failure is preserved and asserted by its regression test.  
**Evidence:** `strategyqa_source_staging.py`, `test_strategyqa_source_staging.py`; commits `460301b49c5282794459d0d2b161c860ce02ad43`, `b17ffc78b8e478b244960198455786f500c7da0d`.

### F-09 — GSM8K arithmetic annotation verifier accepted non-finite numeric literals

**Severity:** Medium  
**Defect:** A huge exponent such as `1e309` can parse to Decimal Infinity; comparing non-finite values can evade an ordinary tolerance check.  
**Correction:** Both sides of each arithmetic annotation must be finite before tolerance comparison. Added a regression test.  
**Evidence:** `gsm8k_source_staging.py`, `test_gsm8k_source_staging.py`; commits `72bd7b2e6536704ab71bbc20568f2445d174fc3e`, `b469178d77d303d6a508d785c197a3023e43a883`.

### F-11 — Training worker did not revalidate admission after recording the decision

**Severity:** High  
**Defect:** The standalone worker checked authorization once, recorded the admission decision, then proceeded to training using the original result. A revocation, expiry or manifest/scope change between those operations could leave the worker using stale admission state.  
**Correction:** The worker now re-reads governance and manifest state immediately after the initial check and before recording admission acceptance or invoking the trainer, canonicalizes source/split ordering, and refuses to proceed if the admission snapshot changed. A failed recheck is neither recorded as an admitted decision nor trained. Added tests for recheck failure and changed snapshots. This narrows the time-of-check/time-of-use window; it does not provide an atomic cross-database transaction or replace C++ supervisor dispatch/recovery.  
**Evidence:** `training_worker.py`, `test_training_worker.py`; commits `9a9fcbd123cadd4432a85d2375c6bac3dd95c50d`, `f03ce1f0211f014ed1e9f878e129f34089933452`, `890a4b1f364a185fe79313bdad8f9b74b7fc7161`, `8ce139ae75d0be7d2b49779f88b107e00c2c32b5`, `ff60e671cb0acedbe2a4f2bbbb4fd70970f52af6`, `8100c817753063f82d06698349d2815984ce1964`.

## 4. Cross-component integration review

- **Admission and worker:** `admission.py` reads governance and memory databases read-only and checks sealed manifest state, source authorization, owner/model/project/dataset/policy scopes, approval evidence, expiry, revocation, private/public classification, source digests, and the three split references. The standalone `training_worker.py` CLI performs admission, re-reads and compares admission state immediately before recording the admission decision, then records and invokes training. Training re-hashes source and split artifacts again. The worker is not yet connected to the C++ supervisor/worker dispatch path; it requires an operator to supply the approved database, manifest, scope and policy references. The new `test_training_worker.py` verifies initial admission, just-in-time revalidation, and refusal to train if revalidation fails.
- **Canonical records:** `dataset_records.py` requires complete provenance and approved quality for admitted export. It requires explicit splits and blocks a source or identical source content from appearing in multiple splits.
- **Renderer:** `training_text_renderer.py` requires quality status `approved`, public sensitivity level 0, and `original_source`; synthetic records are not silently relabeled or admitted.
- **Artifact storage:** `artifact_store.py` uses SHA-256-addressed immutable paths and re-verifies bytes on read.
- **Inference and activation:** `inference.py` accepts quarantined candidates for preview only and rejects activation-eligible checkpoints. The C++ integration job is a candidate-preview test, not active-model replacement.
- **Held-out contract:** The real-data training function performs two validation evaluations, makes the validation-loss acceptance decision, then evaluates held-out once. It does not calculate or require a held-out baseline score.
- **Workflow accuracy:** CI run naming now explicitly says model tests and synthetic-checkpoint smoke verification; it no longer suggests that CI has performed real-corpus training. The GSM8K and StrategyQA acquisition workflows also execute their source-staging unit tests and quality-audit tests before publishing quarantined source artifacts.

## 5. Dataset self-review

### GSM8K
7,473 training and 1,319 frozen test records. The staging validator evaluated 23,716 train and 4,282 test arithmetic annotations with zero mismatches. Exact split overlap is zero in the acquired artifact. Two train-only near-duplicate pairs remain for human adjudication. The source reports an approximately 1.7% residual answer-disagreement rate; item-level solution verification and benchmark-contamination review remain open.

### StrategyQA
2,044 training, 226 validation and 489 unlabeled held-out records. Two conflicting duplicate train records, 15 short-decomposition train records, three short-decomposition dev records and one exact duplicate test record were excluded. The official test archive is now digest-pinned. Test labels and decompositions are rejected. The acquired artifact's audit found no exact question/qid split overlap, no qualifying near-duplicate pairs and no privacy-pattern flags. Semantic answer and decomposition review remain open.

### Other source families
- Library of Congress: one 1884 Thomas Jefferson biography, 76,810 cleaned words. OCR heuristics passed, but historical line-wrap artifacts remain; rights/jurisdiction and historical-bias review are pending.
- Wikidata: 24 non-human entities and 470 referenced claims. The sample is non-random and exploratory; external-reference and semantic fact verification are pending. It remains structured-knowledge candidate material, not broad prose.
- OpenAlex: 100 metadata-only records; excluded from initial language-model text.
- OASST1 was not acquired or included. Synthetic sources were not relabeled as original-source data.

The acquired candidate material is roughly 866,245 word-like units before optional structured Wikidata material. It is not broad enough to substantiate the requested general English language, knowledge and reasoning capability.

## 6. Remaining blockers — not Builder-waivable

1. **No source authorizations exist.** No source-level owner authorization, record-level quality approvals, canonical admitted records, sealed manifest, or successful admission result has been created. These must not be fabricated.
2. **Training orchestration is only partially integrated.** A standalone Python worker CLI exists and performs admission, records the admission decision, and invokes real-data training. However, it is not wired to the C++ supervisor/worker dispatch path. The Python worker performs a just-in-time recheck, but this is not an atomic cross-database transaction; cross-store recovery and dispatcher-level revalidation remain unimplemented. Manual execution requires already-created approved governance/memory records, a sealed manifest, and the exact scope/policy references; none currently exist for these candidate sources.
3. **The model is a small prototype, not a general-purpose foundation model.** Current configuration: 2 Transformer layers, width 48, 4 heads, context 2,048, vocabulary 512, approximately 167,104 parameters. The admitted-data training function defaults to 60 steps and caps at 500, with one sampled 2,048-token window per step. Instruction SFT is not implemented.
4. **Evaluation is limited.** Validation and held-out loss each use at most eight evenly spaced windows. This is a smoke/pilot signal, not comprehensive validation. The unlabeled StrategyQA test partition can only contribute question-text next-token loss; it cannot provide answer-accuracy evidence.
5. **Corpus adequacy remains insufficient.** The mix is dominated by grade-school mathematics and a small multi-hop QA set plus one historical biography. It lacks diverse contemporary English prose and conversational coverage. A bounded pilot could demonstrate the data path; it cannot establish the intended general-purpose capability.
6. **Independent review and blind testing remain separate mandatory gates.** Builder CI and this self-review do not substitute for those roles.

## 7. Final exact-head verification evidence

**Exact SHA:** `2c83d8239edcee134ba15f7db066135a52d07ff1`  
**Model/integration CI:** [47570250147](https://github.com/methaneex-oss/AURIONS/actions/runs/47570250147) — SUCCESS  
**Schema contract CI:** [47570253923](https://github.com/methaneex-oss/AURIONS/actions/runs/47570253923) — SUCCESS

The model/integration workflow at this exact SHA completed successfully. Its job log records:

- Provider runtime: 19 tests passed, 18 subtests passed.
- Complete Python ML suite: 180 tests passed, 21 subtests passed.
- C++ build and candidate-preview integration steps succeeded.
- CTest: 13/13 tests passed.
- Synthetic-only checkpoint production and local checkpoint inference succeeded.
- The current run published `aurions-quarantined-model-checkpoints`, artifact [15954205611](https://github.com/methaneex-oss/AURIONS/actions/runs/47570250147), size 2,463,270 bytes, expiring 2026-12-19. It was produced by the workflow's synthetic-only smoke-checkpoint path. **The ZIP bytes for this newer artifact have not been independently re-hashed in this review.**
- The predecessor exact-head artifact [15953483708](https://github.com/methaneex-oss/AURIONS/actions/runs/47570013112) was downloaded and verified at SHA-256 `7179cde01684fcd1a750a428fe47a931153796fe2d7f8c9ffc55f77ba12d4672`; both checkpoints were inspected. That artifact is from the preceding code/documentation checkpoint, not the current run.
- In that inspected predecessor artifact, `aurions-synthetic-baseline.pt` identified itself as `synthetic-training-smoke-only`, was quarantined and had `activation_eligible=false`.
- Its `aurions-admitted-candidate.pt` was also only a test fixture: lineage identified `acquisition_method=synthetic_generation` and `origin_ref=test-fixture:source-one`; it was quarantined and had `activation_eligible=false`. It was not trained on GSM8K, StrategyQA, LOC, Wikidata or OpenAlex.

This is successful Builder CI and synthetic integration evidence. It is not real-corpus training, source authorization, dataset admission or checkpoint activation.

## 8. Training and activation boundary

At this review checkpoint:

- Source artifacts are quarantined candidates.
- No canonical dataset admission has occurred.
- No real-corpus training has started.
- CI's model checkpoint artifacts use synthetic test fixtures only.
- No checkpoint is activated or eligible for activation.
- PR #50 remains a draft; no merge is requested by this self-review.

**Builder recommendation:** Do not approve general-purpose training readiness. After the Independent Reviewer and Blind Fresh Tester report on the exact final SHA, the Project Director may decide whether to authorize a tightly bounded real-data pilot. A separate worker-dispatch integration and broader corpus milestone are required before claiming an operational or general-purpose AURIONS training system.
