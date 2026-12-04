# AURIONS Foundation Corpus v1 — Implementation Checkpoint

**Date:** 2026-12-04  
**Branch:** `impl/experience-continuity`  
**Exact implementation/test revision:** `9009d612dd8b227247a32e7ddb6932f16e138d91`  
**Previous checkpoint base:** `b1dc97bc010867d2645560350ee95459fe41ed4a`  
**Role:** Project Builder implementation and self-verification checkpoint. Not Independent Reviewer approval or Project Director acceptance.

## 1. Bounded objective

Implement the first dataset-infrastructure slice for AURIONS Foundation Corpus v1, after reconciling the proposed corpus design with the existing AURIONS training, artifact and rights-admission architecture.

Preserved the existing `impl/experience-continuity` branch and C++ cognitive architecture. No source corpus was acquired, no real data was admitted, no real-corpus training was run and no model was activated.

## 2. Repository change inventory

Compared exact code/test revision `9009d612dd8b227247a32e7ddb6932f16e138d91` against predecessor checkpoint `b1dc97bc010867d2645560350ee95459fe41ed4a`.

Ten changed files:

1. `.github/workflows/model-baseline.yml`
2. `README.md`
3. `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1.md`
4. `ml/python/aurions_ml/admission.py`
5. `ml/python/aurions_ml/dataset_records.py` (new)
6. `ml/python/aurions_ml/schemas/dataset-record-v1.schema.json` (new)
7. `ml/python/aurions_ml/training.py`
8. `ml/python/tests/test_admission.py`
9. `ml/python/tests/test_admission_persistence.py`
10. `ml/python/tests/test_dataset_records.py` (new)

The comparison reports 37 commits ahead of the predecessor due to the repository connector's per-file commit workflow; the actual changed-file inventory is the ten files listed above. No unrelated source files were changed.

## 3. Architecture reconciliation

The implementation reuses the existing mechanisms rather than creating a parallel registry or training path:

- Existing `admission.py` sealed-manifest admission and owner/source authorization checks.
- Existing content-addressed SHA-256 artifact store.
- Existing `train_admitted_dataset` pipeline, which verifies source/split artifacts, fits BPE on train only, evaluates validation/held-out loss and quarantines candidate checkpoints.
- Existing MD-16 source-origin payload contract and persistence records.

The `AdmittedSource` result now carries the canonical MD-16 source-origin object, licence/terms reference and digest. Those values are preserved in candidate lineage and checked against each structured record during admitted export. Foundation-pretraining admission uses a conservative public-source-only profile; the general MD-16 private-source authorization mechanism remains available for other purposes, but is not used by this v1 profile.

The user's English-only v1 scope does not supersede the longer-term multilingual direction in MD-06/MD-14. The public-source-only foundation profile is a conservative Project Builder proposal, not a separately owner-approved policy decision; Director confirmation is required before treating it as settled or broadening source scope.

## 4. Implemented infrastructure

### Canonical record contract

- Published JSON Schema Draft 2020-12 at `ml/python/aurions_ml/schemas/dataset-record-v1.schema.json`.
- Runtime validator at `ml/python/aurions_ml/dataset_records.py`.
- Five record types: knowledge, instruction, reasoning, experience and feedback.
- English-only language tag; open descriptive domain tags.
- Exact MD-16 source-origin fields: acquisition method, origin reference and timezone-qualified acquisition timestamp.
- Source content hash, SHA-addressed artifact reference, licence/terms evidence, authorization ID/digest, owner decision reference and transformation lineage.
- Public sensitivity level zero.
- Explicit original/simulation/synthetic-example distinction.
- Quality review status, score and review reference.
- Optional task/context/reference output/reasoning evidence/outcome/feedback and split.

### JSONL

- Strict UTF-8 parser.
- Duplicate JSON object keys and duplicate record IDs rejected.
- Unknown fields, malformed provenance, invalid digests, unsupported languages, non-public sensitivity and malformed metadata rejected.
- Canonical deterministic serialization.
- Bounded record size and atomic output replacement.
- SHA-256 and split counts returned for written artifacts.

### Parquet

- Optional `pyarrow` dependency at runtime; core package does not require Parquet for JSONL operation.
- Explicit Arrow schema prevents all-null early batches from fixing nullable columns to Arrow NullType.
- Bounded-batch writer and reader.
- Schema-version metadata required on read.
- Duplicate record IDs rejected.

### Admitted export boundary

`write_admitted_jsonl` and `write_admitted_parquet` require an existing `AdmissionResult` for `foundation_pretraining`. They additionally enforce:

- Approved quality review on every record.
- Public sensitivity zero.
- Exact source identity/content hash/artifact/source-origin/licence/authorization/decision/lineage match against the admission result.
- Explicit train, validation and held-out split labels.
- Source identity and identical source-content digest cannot cross splits.
- All three splits must be non-empty.
- Streaming output; failure before final validation does not replace the destination artifact.

Staging serializers are not admission functions. A record's embedded rights references are claims, not proof of permission. The existing sealed-manifest admission gate remains authoritative.

## 5. Verification evidence

### AURIONS owned-model baseline

- Workflow run: [47325926720](https://github.com/methaneex-oss/AURIONS/actions/runs/47325926720)
- Run number: 217
- Exact head: `9009d612dd8b227247a32e7ddb6932f16e138d91`
- Result: **SUCCESS**
- Python test step passed, including the new dataset tests, existing admission/persistence tests and training-worker regressions.
- CI installed `jsonschema[format]==4.26.0` and `pyarrow==21.0.0`.
- Actual JSONL tests and Parquet round-trip tests executed; the Parquet path was not merely skipped for missing dependency.
- Provider runtime tests passed.
- Model/causal masking/training/inference/resumable-checkpoint tests passed.
- C++ cognition/inference adapter build and admitted-candidate preview passed; CTest: **13/13 passed**.
- Existing synthetic-only training smoke, local checkpoint inference and quarantined artifact publication passed.

The workflow's synthetic smoke is not real-corpus training. It remains explicitly synthetic-only, quarantined and non-activatable.

### C++ Core matrix

- Workflow run: [47325926800](https://github.com/methaneex-oss/AURIONS/actions/runs/47325926800)
- Run number: 379
- Exact head: `9009d612dd8b227247a32e7ddb6932f16e138d91`
- Result: **SUCCESS**
- GCC / Ubuntu 24.04 — PASS
- Clang / Ubuntu 24.04 — PASS
- GCC / Ubuntu 22.04 — PASS
- GCC / ASan + UBSan / Ubuntu 24.04 — PASS

No local test run is claimed. No Android/Termux validation is claimed.

## 6. Builder self-review findings and residuals

The implementation is a bounded record/serialization/export layer, not a complete corpus pipeline.

Not implemented or not demonstrated:

- Source discovery, acquisition or legal interpretation of candidate licences.
- Source-content PII/sensitive-content scanning.
- Semantic content-quality scoring.
- Exact/near-duplicate detection across source records.
- Benchmark contamination detection and frozen held-out evaluation governance.
- Train/validation/held-out split generation.
- Creation/sealing of a real dataset manifest and all required governance reports.
- Deterministic rendering of structured JSONL/Parquet records into the plain-text split artifacts consumed by `train_admitted_dataset`.
- Real licensed-corpus training or task-level capability improvement.
- Owner preference profile or personal-context adaptation.

The corpus remains blocked pending authorized source acquisition and full source/record quality controls. No data has been admitted by this checkpoint.

## 7. Privacy and owner-style separation

Private conversations, personal files, credentials, secrets and non-public user data are not foundation-corpus material. The v1 profile is public-source-only.

The owner's interaction preferences (for example, response depth, communication style and preference for evidence-backed disagreement) belong in a separate owner-scoped preference/memory mechanism, not in a bulk public pretraining corpus or a dump of private conversations. Model-weight training on owner-specific data requires its own explicit data/rights/retention approval.

## 8. Status

- Phase 0 architecture reconciliation: **COMPLETE** for this bounded dataset-infrastructure task.
- Phase 1 record schema, validation, JSONL and Parquet serialization, and admission-bound export: **IMPLEMENTED AND CI-VERIFIED** at the exact revision above.
- Source acquisition and rights verification: **NOT STARTED**.
- Real-corpus construction and admission: **BLOCKED / NOT STARTED**.
- Real-corpus training: **NOT STARTED**.
- Independent Reviewer: **PENDING**.
- Blind Fresh Tester: **PENDING**.
- Project Director acceptance: **PENDING**
- Independent Reviewer request: [issue #44](https://github.com/methaneex-oss/AURIONS/issues/44)
- Blind Fresh Tester request: [issue #45](https://github.com/methaneex-oss/AURIONS/issues/45)
- No pull request was opened: the implementation branch is a long-lived branch with no clean integration PR base for this bounded change. Review is requested against the exact predecessor/head comparison recorded above..

This checkpoint records the exact implementation and evidence. It does not claim that AURIONS Foundation Corpus v1 exists as a populated dataset or that the full dataset execution plan is complete.
