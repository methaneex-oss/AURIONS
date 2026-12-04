# Project Builder Self-Review — Foundation Corpus v1 Infrastructure

**Role:** Project Builder self-review  
**Code/test revision reviewed:** `9009d612dd8b227247a32e7ddb6932f16e138d91`  
**Checkpoint documentation commit:** `fe20c9760134e7b1e869d09f04bc016609aeb105`  
**Base revision:** `b1dc97bc010867d2645560350ee95459fe41ed4a`  
**Scope:** Phase 0 architecture reconciliation and Phase 1 dataset record/serialization/admission-bound export infrastructure.

This is Project Builder self-review. It is not an Independent Reviewer report, Blind Fresh Tester report or Project Director acceptance.

## 1. Scope and repository understanding

The Project Builder inspected the existing AURIONS README, One-Brain Product Charter, Brain/Inference Local-Cloud Contract, builder governance, MD-16 dataset rights contract, dataset rights persistence crosswalk, domain-payload schemas, existing admission code, artifact store, training implementation, and relevant tests before implementing the dataset slice.

The implementation preserves:
- C++ as the authoritative cognitive runtime.
- Python as the dataset/training/experiment environment.
- Existing memory, experience, belief, strategy and task state ownership.
- Existing source authorization, sealed-manifest admission and content-addressed artifact mechanisms.
- Existing owned-model training path and candidate quarantine.
- One AURIONS identity across local/cloud inference.
- Existing long-term multilingual decisions; English is a v1 release constraint only.

No alternate rights registry, duplicate training implementation, provider-owned cognitive identity or new runtime action authority was introduced.

## 2. Changed files

The exact comparison from predecessor `b1dc97bc010867d2645560350ee95459fe41ed4a` to implementation/test revision `9009d612dd8b227247a32e7ddb6932f16e138d91` contains ten changed files:

- `.github/workflows/model-baseline.yml`
- `README.md`
- `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1.md`
- `ml/python/aurions_ml/admission.py`
- `ml/python/aurions_ml/dataset_records.py`
- `ml/python/aurions_ml/schemas/dataset-record-v1.schema.json`
- `ml/python/aurions_ml/training.py`
- `ml/python/tests/test_admission.py`
- `ml/python/tests/test_admission_persistence.py`
- `ml/python/tests/test_dataset_records.py`

No C++ source file was modified. The C++ matrix was run as regression evidence against the exact branch revision.

## 3. Implementation review

### Record validator

The runtime validator enforces the published record field set, supported record types, English v1 scope, record IDs, byte limits, source-artifact URI/content-digest binding, exact MD-16 source-origin object, timezone-qualified acquisition timestamp, canonical authorization UUID, rights digests/references, public sensitivity, synthetic-status distinction, quality metadata, domain-tag shape and split labels.

Strict JSONL parsing rejects invalid UTF-8/JSON, duplicate object keys, duplicate record IDs, blank lines, oversized records and unknown fields. JSONL output uses canonical key ordering and atomic replacement.

### Parquet

Parquet support is optional and isolated behind lazy `pyarrow` import. The writer uses an explicit Arrow schema, bounded batches, a schema-version metadata key and atomic replacement. The explicit schema is necessary because an inferred first batch containing only null values would otherwise produce Arrow NullType columns and reject later non-null values.

CI installs pinned `pyarrow==21.0.0` for the dataset tests. The core runtime does not acquire a mandatory Parquet dependency.

### Admission boundary

Staging serialization does not authorize training. Admitted export requires the existing `AdmissionResult` for `foundation_pretraining`, approved record quality, sensitivity zero, exact source and rights evidence match, all three split labels, non-empty split coverage, and source/content-hash split separation.

The exporter streams records into JSONL/Parquet writers. If validation or final split coverage fails, the temporary file is not promoted over the destination.

### Existing admission and model lineage

The existing admission result now carries the canonical MD-16 source-origin JSON, licence/terms reference and digest. The training checkpoint lineage retains these fields. The foundation-pretraining policy is temporarily public-source-only, a conservative v1 builder proposal. It is narrower than MD-16's general private-source capability and must not be misrepresented as a separately owner-approved policy decision.

## 4. Defects found during implementation and corrected

1. **MD-16 source-origin mismatch:** The first draft assumed a top-level origin URI and acquisition timestamp. Repository inspection of the canonical domain-payload schema showed that MD-16 defines an exact `source_origin` object with `acquisition_method`, `origin_ref` and `acquired_at`. The implementation, admission result and tests were corrected to preserve and compare the exact object.
2. **Test fixture drift:** An existing persistence fixture added `synthetic_test_fixture` inside the source-origin object, which was not part of the canonical MD-16 payload. The fixture was corrected rather than weakening the schema.
3. **JSON Schema duplicate requirement:** The first schema transformation mapped two legacy origin fields to one new field but retained a duplicate `source_origin` entry in `required`. Schema validation exposed it; the duplicate was removed.
4. **Parquet nullability inference:** Review identified that inferring Arrow schema from the first batch could lock all-null optional fields to NullType. A fixed Arrow schema was added and the test deliberately populates optional fields only in a later batch.
5. **Source-level split aliasing:** Review identified that checking only source IDs could allow the same content digest under two source aliases to cross splits. Export now checks both source identity and source-content digest.

The early CI failure was preserved as evidence; the later exact-revision run passed after corrections. No failure was hidden or represented as a pass.

## 5. Verification evidence

### Exact revision `9009d612dd8b227247a32e7ddb6932f16e138d91`

**AURIONS owned-model baseline**
- Run [47325926720](https://github.com/methaneex-oss/AURIONS/actions/runs/47325926720), run #217.
- Conclusion: **SUCCESS**.
- Full Python suite: **78 passed, 18 subtests passed**, including dataset schema validation, JSONL validation, actual PyArrow Parquet round-trip and admitted-export checks, existing admission/persistence tests and training-worker regressions.
- Provider runtime suite: **19 passed, 18 subtests passed**.
- Model/causal masking/training/inference/resume tests passed.
- C++ cognition/inference adapter build and admitted-candidate preview passed; CTest: **13/13 passed**.
- Existing synthetic smoke training, local checkpoint inference and quarantined artifact publication passed.

**C++ Core**
- Run [47325926800](https://github.com/methaneex-oss/AURIONS/actions/runs/47325926800), run #379.
- Conclusion: **SUCCESS**.
- GCC / Ubuntu 24.04: PASS.
- Clang / Ubuntu 24.04: PASS.
- GCC / Ubuntu 22.04: PASS.
- GCC / ASan + UBSan / Ubuntu 24.04: PASS.

No local test run is claimed. CI uses controlled synthetic fixtures. The existing smoke-training artifact remains synthetic-only, quarantined and non-activatable.

## 6. Findings and residual risks

### SR-DATA-01 — structured records are not yet rendered into existing training split artifacts
**Severity:** High for end-to-end corpus training; not a defect in the bounded serialization milestone.  
**Impact:** JSONL/Parquet output cannot yet be passed directly to `train_admitted_dataset`, which expects sealed manifest split artifacts in its existing text representation.  
**Required next work:** deterministic record-to-training-text renderer, split-artifact registration, content digests and manifest/report/seal integration.  
**Status:** OPEN; real-corpus training remains blocked.

### SR-DATA-02 — no PII/sensitive-content scanner
**Severity:** High before source admission.  
**Impact:** A public source can still contain personal information or secrets. Sensitivity level zero is metadata, not proof that the content is safe.  
**Required next work:** content inspection/redaction policy, PII detection, adversarial fixtures and independent verification before source admission.  
**Status:** OPEN; no sources acquired or admitted.

### SR-DATA-03 — no content deduplication or contamination auditing
**Severity:** High before evaluation corpus construction.  
**Impact:** Source-level hash split separation cannot detect copied passages, semantic duplicates, benchmark contamination or near-duplicate leakage across source IDs.  
**Required next work:** normalized exact dedup, near-duplicate grouping, source-family split isolation, frozen held-out manifests and independent contamination report.  
**Status:** OPEN.

### SR-DATA-04 — no automatic quality scoring
**Severity:** Medium before large-scale curation.  
**Impact:** `quality.status=approved` and `quality.score` are externally supplied metadata; this module does not independently establish factual correctness, reasoning validity or source quality.  
**Required next work:** defined review rubric, source-type-specific checks, independent evaluation and traceable quality reports.  
**Status:** OPEN.

### SR-DATA-05 — per-record-type completeness is not conditionally enforced
**Severity:** Medium.  
**Impact:** The schema allows a record marked `reasoning` or `experience` without every semantically expected field; quality review must catch this until a later schema version adds conditional requirements.  
**Required next work:** add type-specific requirements for reasoning evidence, experience outcome and feedback correction fields, with matching JSON Schema and regression tests.  
**Status:** OPEN.

### SR-DATA-06 — public-only v1 profile is a conservative builder proposal
**Severity:** Director policy confirmation required before expanding source scope.  
**Impact:** The implementation rejects non-public sources for foundation pretraining even when a separate private-data authorization exists. This reduces privacy risk but is narrower than the user's broad answer "all legally authorized sources."  
**Current handling:** v1 remains public-source-only as a fail-closed implementation boundary; the existing MD-16 general private-source capability remains unchanged for other purposes.  
**Status:** PROPOSED V1 RESTRICTION; not represented as a new owner-approved policy decision.

### SR-DATA-07 — owner preference profile is separate from public foundation corpus
**Severity:** Informational boundary.  
**Impact:** User-specific response style/preferences must not be inferred by dumping private conversations into the foundation corpus.  
**Required next work:** separate owner-scoped preference/memory mechanism with consent, retention, privacy and revision controls.  
**Status:** OUTSIDE THIS MILESTONE.

### SR-DATA-08 — no actual corpus or capability result
**Severity:** Blocking for claiming dataset completion or useful model competence.  
**Impact:** No licensed sources were acquired, no real records admitted, no real corpus trained, and no held-out task-level capability improvement measured.  
**Required next work:** source discovery and rights review, curated acquisition, full contamination controls, manifest admission, real training and independent task evaluation.  
**Status:** OPEN / NOT STARTED.

## 7. Self-review verdict

**Project Builder self-review: BOUNDED IMPLEMENTATION SLICE VERIFIED.**

- Phase 0 architecture reconciliation: complete for this bounded task.
- Phase 1 record schema and JSONL/Parquet/admitted-export infrastructure: implemented and CI-verified.
- Existing C++ and model workflows: exact-head CI success.
- Full Foundation Corpus v1: not built.
- Real-corpus training: not started.
- Independent Reviewer: pending.
- Blind Fresh Tester: pending.
- Project Director acceptance: pending.

The next work package should be the reproducible preprocessing bridge, but it must not start source acquisition or real training until rights, PII, quality, deduplication, split-isolation and manifest-seal requirements are implemented and independently checked.


---

## Follow-on self-review — unified candidate package

**Exact code/test revision:** \`b42a1dbfd7e4f112d1ff6d95381b95d0ce77b4a3\`  
**Base:** \`9009d612dd8b227247a32e7ddb6932f16e138d91\`  
**Artifact:** [candidate package workflow 47406936047](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047), artifact ID \`15879778939\`.

Implemented source-specific candidate adapters for LOC, GSM8K, StrategyQA, Wikidata, OpenAlex and OASST1; a unified package builder; exact source and captured licence-evidence SHA-256 checks; and a quarantined receipt. A tampered-licence fixture fails closed. The provenance binder still requires an existing \`AdmissionResult\` and cannot create authorization or a seal.

The phone-pattern scanner was tightened to avoid arithmetic false positives. A first escaped-regex attempt failed CI; the failure was corrected and the exact revision below passed. Corpus-wide near-duplicate screening is now separate from cross-split contamination reporting; the prior \`cross_split_quality\` label incorrectly described a full-corpus scan.

The package contains 11 source entries across six source families and 12,118 globally unique candidates:

| Split | Records | Word-like units |
|---|---:|---:|
| Train | 10,007 | 1,149,995 |
| Validation | 268 | 20,436 |
| Held out | 1,843 | 160,409 |
| **Total** | **12,118** | **1,330,840** |

Package integrity inspection verified the manifest receipt digest, all 11 source artifact digests, split labels, global candidate ID uniqueness and unadmitted quarantine state.

Quality findings: 0 exact duplicate groups; 23 near-duplicate pairs within the corpus (all train); 1 phone-like flag in held-out; 1,850 records below the near-duplicate minimum length. Cross-split comparison detected zero exact/near pairs, but its coverage is explicitly incomplete because short records are excluded. The scan remains blocked pending review. The phone-like flag appears to be a publicly listed Pet Poison Helpline number; this does not clear the associated veterinary-poisoning answer's factual/safety quality.

The train seed is only about 1.15 million word-like units. This is a small pilot, not the requested medium-sized general-purpose corpus and not a defensible from-scratch foundation-pretraining corpus. The mix is heavily weighted toward GSM8K; no genuine experience/outcome trace corpus is staged. Do not use synthetic filler to hide these gaps.

**Exact-revision CI:**
- Candidate package [47406936047](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047): SUCCESS.
- Owned-model baseline [47406936084](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936084): SUCCESS; Python 140 passed / 18 subtests; provider 19 passed / 18 subtests; C++ adapter, candidate preview, synthetic-only checkpoint, local inference and quarantined smoke publication passed.
- C++ Core [47406936229](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936229): SUCCESS; CTest 13/13.

**Builder verdict:** candidate conversion/package infrastructure implemented and exact-revision CI-verified; corpus quality and rights remain BLOCKED. Independent Reviewer (#46), Blind Fresh Tester (#47), human review, source authorization, canonical admission/seal, real-corpus training and Director acceptance remain pending. The synthetic smoke checkpoint is not real-corpus training.


---

## Follow-on self-review — deterministic training-text renderer

**Exact code/test revision:** \`bdc8631e625b885c2e1483598d88ac3884e69955\`  
**Base:** \`b42a1dbfd7e4f112d1ff6d95381b95d0ce77b4a3\`

Added \`training_text_renderer.py\` and regression tests. The renderer:
- accepts only canonical records that validate, have approved quality, public sensitivity level zero and \`original_source\` status;
- enforces type-specific requirements for instruction, reasoning, experience and feedback records;
- allows blind held-out reasoning records to omit expected answers/evidence rather than inventing labels;
- requires all three non-empty splits and rejects duplicate IDs, source references or source-content digests across splits;
- deterministically renders semantic fields and source text while omitting source/licence/authorization metadata from model input;
- returns split bytes, SHA-256, record counts, source references/digests and the transformation reference \`aurions-record-to-training-text-v1\`.

Exact-head CI: [owned-model baseline 47407907441](https://github.com/methaneex-oss/AURIONS/actions/runs/47407907441) SUCCESS; Python **150 passed, 18 subtests passed**; provider runtime **19 passed, 18 subtests passed**; existing C++ adapter and synthetic-only quarantined smoke passed. [C++ Core 47407907351](https://github.com/methaneex-oss/AURIONS/actions/runs/47407907351) SUCCESS; CTest **13/13**.

The renderer is a pre-manifest transformation, not an admission bypass. Its outputs still need to be stored as content-addressed artifacts and referenced by both the sealed manifest's \`derived_artifact_refs\` and the source \`transformation_lineage_refs\`. The existing \`admit_dataset\` and \`train_admitted_dataset\` gates remain authoritative. No manifest authoring/sealing or source authorization was created by this slice.

The current training implementation remains a tiny random-initialized decoder smoke path (width 48, 2 layers, context 2048, 512-token vocabulary, 60 default steps), not a capable foundation model. This renderer does not change that architecture or establish JARVIS/FRIDAY-level capability.

**Builder verdict:** deterministic renderer implemented and exact-head CI-verified. Source authorization, manifest/seal assembly, real-corpus training and independent clearance remain pending.


---

## Follow-on self-review — content-addressed renderer artifacts

**Exact code/test revision:** \`3c9ba4fb817c780054e4b5ba8a1175810638d520\`  
**Base:** \`bdc8631e625b885c2e1483598d88ac3884e69955\`

Added \`store_rendered_training_splits\`. It requires exactly the three rendered splits, verifies each in-memory SHA-256 and non-empty record count, stores bytes through the existing content-addressed \`ArtifactStore\`, then verifies the returned artifact digest and size. It returns refs only; it does not write manifest rows or seals. The caller must register each returned artifact in manifest \`derived_artifact_refs\` and the relevant source \`transformation_lineage_refs\`.

Exact-head CI: baseline [47408730575](https://github.com/methaneex-oss/AURIONS/actions/runs/47408730575) SUCCESS; Python **151 passed, 18 subtests passed**; provider **19 passed, 18 subtests passed**; C++ adapter and quarantined synthetic smoke passed. C++ Core [47408730621](https://github.com/methaneex-oss/AURIONS/actions/runs/47408730621) SUCCESS; CTest **13/13**.

**Builder verdict:** renderer and content-addressed artifact storage are implemented and CI-verified. Manifest authoring/sealing, source-specific authorization, real AdmissionResults and real-corpus training remain unimplemented/not started.
