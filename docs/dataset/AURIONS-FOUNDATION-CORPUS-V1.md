# AURIONS Foundation Corpus v1 — Dataset Infrastructure

**Status:** Phase 0 architecture reconciliation complete; first Phase 1 record and export boundary implemented. Not a corpus release, source approval, or training authorization.
**Branch:** `impl/experience-continuity`
**Scope:** English-first public foundation corpus; JSONL canonical interchange plus Parquet export.

## 1. Governing product and architecture

This work implements the dataset layer under the existing AURIONS One-Brain Product Charter. It does not redefine AURIONS as a chatbot, change the C++ cognitive runtime, replace the owned-model path, or create a separate memory/learning architecture.

The corpus supports four complementary record classes:

- `knowledge`: factual/reference material and explanations.
- `instruction`: objective-following, interaction and response examples.
- `reasoning`: problems with independently checkable solution evidence.
- `experience` and `feedback`: observations, predictions, outcomes and corrections.

Domain tags are descriptive metadata, not hard-coded cognitive behaviour. English is the only admitted language in v1; this narrows the initial release without superseding the longer-term multilingual direction in MD-06 and MD-14. Communication style is represented as contextual task behaviour, not one fixed persona.

The dataset is only one learning input. Persistent memory, evidence-linked beliefs, strategy feedback, task governance, tool authorization and observed outcomes remain owned by their existing AURIONS subsystems.

## 2. Existing mechanisms reused

The Project Builder inspected the existing implementation before adding a new data layer.

- `ml/python/aurions_ml/admission.py` already validates sealed dataset manifests, owner/model/project/dataset/policy scope, source-content and licence-term digests, training-purpose permission, active authorization status, owner approval evidence, expiry and revocation.
- `ml/python/aurions_ml/artifact_store.py` already provides immutable SHA-256-addressed artifacts with digest verification.
- `ml/python/aurions_ml/training.py` already consumes an `AdmissionResult`, verifies source and split artifact bytes, requires distinct train/validation/held-out artifacts, fits BPE on the training split only, evaluates validation and held-out loss, and stores the candidate as quarantined and non-activatable.
- The existing training path is only `foundation_pretraining` next-token prediction. Instruction SFT, preference optimization and outcome training are not implemented by that function.

This work extends the existing admission result with the exact source origin and licence/terms reference and digest. Those values are retained in model checkpoint lineage and compared against each record during admitted export. Foundation pretraining now rejects every non-public source, even if a separate private-data authorization exists. This implements the user's explicit exclusion of private conversations and personal/private source material without removing other training-purpose values from the general admission enum.

## 3. Record contract

The published interchange schema is:

`ml/python/aurions_ml/schemas/dataset-record-v1.schema.json`

The runtime validator and serializers are:

`ml/python/aurions_ml/dataset_records.py`

The contract requires:

- Stable record ID, record type, English language tag and text.
- Source identity, source-content digest, SHA-addressed source artifact, and the exact MD-16 source-origin object (acquisition method, origin reference and timezone-qualified acquisition timestamp).
- Licence/terms reference and digest.
- Authorization ID, authorization-record digest and owner-approval decision reference.
- Transformation lineage references.
- Public sensitivity level zero.
- Explicit distinction between original-source, simulated and synthetic-example material.
- Quality-review state, score and review reference.
- Optional task/context/reference answer/reasoning evidence/outcome/feedback, domain tags and split assignment.

The JSON Schema is the published interchange contract. The Python validator enforces the same field set and additional cross-field invariants that JSON Schema alone cannot express, including source-artifact URI/digest binding, canonical UUID formatting, timezone-qualified source timestamps and public-sensitivity restrictions. A test checks field-set alignment and validates positive/negative records against the Draft 2020-12 schema.

The record format is deliberately not a replacement for the existing governance tables. A record's embedded rights references are claims to be checked, not proof that rights were granted.

## 4. Serialization and admission boundary

### Staging serialization

- `write_jsonl` and `iter_jsonl` provide strict UTF-8 JSONL with duplicate-key and duplicate-record-ID rejection, canonical key ordering, bounded records and atomic output replacement.
- `write_parquet` and `iter_parquet` provide bounded-batch Parquet I/O through optional `pyarrow`. The core package has no mandatory Parquet dependency; the error is explicit if the optional package is unavailable.
- Both formats preserve the same logical record fields and schema version.
- Serialization alone never marks data admitted or training-eligible.

### Admitted export

`write_admitted_jsonl` and `write_admitted_parquet` require the result of the existing `admit_dataset` gate. They additionally require:

1. Every record to have an approved quality review.
2. Every record to be public sensitivity level zero.
3. Exact matching of source identity, source digest, source artifact, source-origin object, licence/terms reference and digest, authorization ID and digest, owner decision reference and transformation lineage.
4. An explicit train, validation or held-out assignment.
5. Source-level split separation: one source identity or identical source-content digest may not appear in multiple splits.
6. Non-empty coverage of all three splits.

Admitted exports stream records through the writers rather than retaining the entire medium-sized corpus in memory. A failed record or failed final split-coverage check prevents the temporary output from replacing the destination.

The admission result is produced from a sealed manifest and read-only governance checks. The new exporter does not create owner approvals, source authorizations, manifests, seals or admission decisions.

## 5. Rights and privacy policy

Foundation Corpus v1 currently uses a conservative public-source-only admission profile. A source must have an explicit, verified training permission in the existing governance record; public accessibility or a free download is not sufficient. The licence/terms evidence must be versioned and digest-bound. This is a Project Builder-proposed v1 restriction, not a separately owner-approved policy decision. It is narrower than MD-16's general capability to authorize certain private sources. It deliberately avoids private-source ingestion until a source-category policy can enforce the user's exclusion of private conversations without weakening the existing owner-approval controls. Project Director confirmation is required before broadening or treating this restriction as a settled long-term source policy.

Private conversations, personal files, credentials, secrets and non-public user data are excluded. The foundation-pretraining admission gate rejects non-public source classifications even when they have separate private-data authorization. The record validator independently requires sensitivity zero.

This is not yet a full PII or sensitive-content scanner. A public source can still contain personal information; content inspection and PII filtering remain required before source authorization and quality approval. No sources have been acquired or admitted by this implementation.

## 6. Train/validation/held-out separation

The exporter requires all three splits and prevents the same source from appearing in more than one split. This is a conservative source-level leakage control. It does not yet detect semantic near-duplicates across different source IDs, copied passages, benchmark contamination, or hidden evaluation leakage.

The future preprocessing phase must add normalized exact deduplication, near-duplicate detection, source-family grouping and contamination checks before a manifest is sealed. The held-out evaluation set must remain frozen and must not be used for training or iterative model selection.

## 7. Data size and compute

The user's requested medium-sized dataset is not converted into a fixed token quota in this phase. The earlier 25–50 million-token range is a planning hypothesis only. Final size must be selected after rights-approved source inventory, record-quality measurements, storage estimates and a free-compute benchmark. Quality and authorization take precedence over target size.

Parquet is optional at runtime and requires `pyarrow` in the environment where it is used. JSONL remains available with the Python standard library. No paid API, dataset, subscription or compute dependency is introduced.

## 8. Current implementation boundary

**Implemented in this slice:**

- Canonical v1 record schema.
- Strict runtime record validation.
- JSONL read/write.
- Optional batched Parquet read/write.
- Atomic output replacement and SHA-256 result reporting.
- Admission-bound JSONL/Parquet exports.
- Record-to-admission provenance and licence-evidence matching.
- Public-only foundation-pretraining admission rule.
- Source-level split-leakage rejection.
- Tests for schema alignment, validation, duplicate IDs/keys, admission mismatches, privacy boundary and serialization.

**Not implemented or not demonstrated yet:**

- Source discovery, acquisition or licence interpretation.
- PII/sensitive-content scanning and content-quality scoring.
- Deduplication and semantic contamination auditing.
- Train/validation/held-out split generation.
- Creation/sealing of dataset manifests and governance approvals.
- Conversion of structured JSONL/Parquet records into the existing plain-text split artifacts consumed by `train_admitted_dataset`.
- Parquet round-trip execution when `pyarrow` is absent from the test environment.
- Real-corpus training, task-level evaluation or model activation.

No data has been acquired, no source has been admitted, no training has been run and no model candidate has been activated by this work.

## 9. Next bounded objective

Implement the reproducible preprocessing bridge: ingest only source artifacts whose authorization is recorded, produce structured records under this schema, run quality/PII and exact/near-duplicate checks, assign source-disjoint splits, generate the existing training split artifacts, and create the manifest/report references required by the existing seal and admission lifecycle.

Do not acquire or train on candidate sources until their exact training rights have been reviewed and recorded. Do not bypass the existing admission gate. Keep candidate checkpoints quarantined pending independent task-level evaluation and owner approval.


## Owner-specific adaptation boundary

Owner-provided preferences about communication style, explanation depth and interaction behavior are not general foundation-corpus examples. They belong in a separate owner-scoped preference/memory mechanism with consent, provenance, correction, retention and deletion controls. Do not construct this profile by ingesting private conversation dumps. Do not use owner-specific data for model-weight training without separate explicit approval.


## 9. Privacy and duplicate screening

A reusable deterministic triage component now exists at `ml/python/aurions_ml/corpus_quality.py`. It scans canonical record text for high-level email/identifier/credential patterns, exact normalized duplicates and approximate SimHash near duplicates. Reports contain record IDs and signal counts, not matched personal or secret values.

The component is CI-verified, but it has not yet been run against a real canonical corpus. It is not a comprehensive PII or sensitive-content classifier. Records shorter than 40 words are exact-deduplicated but not near-duplicate screened; their presence blocks approval pending separate review. Skipped high-frequency bands or candidate-pair budget overflow also mark the scan incomplete. A clean result is triage evidence only, not quality approval or source authorization.

Detailed method and limitations: `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1-QUALITY-SCREENING.md`.


## 10. Human conversation and feedback source

OpenAssistant OASST1 is now staged as a candidate source at pinned revision `fdf72ae0827c1cda404aff25b6603abec9e3399b`. The workflow uses only ready-for-export trees and requires English, explicitly human-generated messages, positive review, zero PII/spam/safety labels with repeated ratings, and a minimum human quality rating. Raw user IDs, model names, message IDs, tree IDs and timestamps are not retained; internal IDs are hashed.

The source yielded 441 conversation-path candidates (364 train, 42 validation, 35 held-out) from 1,086 retained messages. The quality scanner found four near-duplicate train pairs, one phone-like held-out flag and eleven short records; all remain blocked pending review. Human quality ratings are feedback signals, not factual verification or evidence-backed corrections.

The source report, pinned license/readme digests, candidate hashes and actual quality-screen results are recorded in `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1-OASST1-QUALITY-REPORT.md`. Apache-2.0 rights scope over contributor content still requires independent review and owner source authorization.
