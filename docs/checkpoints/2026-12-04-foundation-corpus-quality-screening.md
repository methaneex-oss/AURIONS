# AURIONS Foundation Corpus v1 — Quality Screening and Current Gate Checkpoint

**Date:** 2026-12-04  
**Branch:** `impl/experience-continuity`  
**Source-staging / screening code-test revision:** `c88f1ee0f54cb4167078bbd9602a0d62b460263c`  
**Latest documentation commit at checkpoint:** `225d023b7247b4856839e05b29f548f556001760`  
**Role:** Project Builder checkpoint. Not Independent Reviewer clearance, Blind Fresh Tester verdict, source authorization, dataset admission, training authorization or Project Director acceptance.

## 1. Newly implemented bounded component

Added `ml/python/aurions_ml/corpus_quality.py` and `ml/python/tests/test_corpus_quality.py`.

The component:
- flags email-like, SSN-like, phone/numeric-identifier-like and common credential patterns;
- emits record IDs and signal counts only, never matched personal/secret values;
- detects normalized exact duplicates using SHA-256;
- triages near duplicates with 64-bit SimHash and locality-sensitive bands;
- blocks approval for privacy flags, duplicates, short records without near-duplicate coverage, skipped common bands, missing text and pair-budget overflow.

It is a bounded triage layer, not a comprehensive PII/sensitive-content classifier, legal-rights review, quality approval or benchmark-contamination audit. It has not yet been run over real canonical records because canonical conversion and source authorization are not complete.

Detailed method and limits: [Quality screening report](../dataset/AURIONS-FOUNDATION-CORPUS-V1-QUALITY-SCREENING.md).

## 2. LOC metadata expansion

LOC discovery workflow [47344523144](https://github.com/methaneex-oss/AURIONS/actions/runs/47344523144) scanned 1,000 official LOC Selected Digitized Books metadata records and emitted 200 metadata-only candidates.

- 132 catalog records include a creator lifespan date and death year at or before 1955.
- 68 require creator authority/lifespan lookup.
- Known author deaths after 1955, non-English records, multi-contributor records, missing text resources and later publication dates were excluded.
- No OCR/full text was downloaded and no source authorization was created.
- Candidate JSONL SHA-256: `8f28e2f0bce6e87e97323e17f909b738612913a1d8fa869d3d1786ba768c23b0`.
- Artifact ID: `15845744600`.

The candidate report and inventory explicitly state that catalog dates are not independent authority verification and collection-level rights text is not item-level legal clearance.

## 3. Verification

Owned-model baseline [run 47346141797](https://github.com/methaneex-oss/AURIONS/actions/runs/47346141797), exact code/test revision `c88f1ee0f54cb4167078bbd9602a0d62b460263c`:

- Full Python suite: **118 passed, 18 subtests passed**.
- Provider runtime: **19 passed, 18 subtests passed**.
- C++ cognition/inference adapter build, admitted-candidate preview, synthetic-only checkpoint, local inference and quarantined smoke publication: **SUCCESS**.
- The synthetic checkpoint is not real-corpus training and remains quarantined/non-activatable.

C++ Core matrix [run 47346141662](https://github.com/methaneex-oss/AURIONS/actions/runs/47346141662): **SUCCESS** across GCC/Ubuntu 24.04, GCC/Ubuntu 22.04, GCC/ASan+UBSan/Ubuntu 24.04 and Clang/Ubuntu 24.04; CTest **13/13 passed**.

This is Builder CI verification. No independent verdict is claimed.

## 4. Current corpus and training status

The earlier source inventory still measures approximately 924,240 word-like units across the LOC Thomas Jefferson, GSM8K and StrategyQA training candidates. The 200 new LOC items are metadata only and add no training text.

- Dataset questionnaire/specification: **COMPLETE**.
- Record schema, JSONL/Parquet and admitted-export boundary: **IMPLEMENTED / CI-VERIFIED**.
- Five source-family staging pilots: **IMPLEMENTED / CI-VERIFIED**.
- LOC metadata candidate expansion: **IMPLEMENTED / CI-VERIFIED**.
- Privacy/exact/near-duplicate triage: **IMPLEMENTED / CI-VERIFIED; not run on real canonical records**.
- Independent rights review and blind fresh test: **PENDING**.
- Canonical conversion: **NOT STARTED**.
- Source-specific authorization and authenticated owner approval records: **NOT CREATED**.
- Full privacy/sensitive-content review and cross-source contamination audit: **INCOMPLETE**.
- Source-disjoint split artifacts, manifest and seal: **NOT CREATED**.
- Real-corpus admission: **NOT STARTED**.
- Real-corpus training: **NOT STARTED**.

## 5. Why real-corpus training remains gated

The questionnaire defined the target corpus. It did not itself create the exact source-level authorization records or sealed dataset manifest required by the existing training boundary.

The current admission path checks active authorization against exact source-content and licence digests, owner/project/model/dataset/policy scope, a matching owner approval request and authenticated decision, and source provenance. It then requires sealed manifest evidence, source-disjoint train/validation/held-out splits, and quality/deduplication/language/curriculum artifacts. No such complete real-corpus manifest has been created.

The training workflow's current successful smoke path is synthetic-only. Claiming that real-corpus training has started would be false.

## 6. Independent handoff

- Independent Reviewer: [issue #46](https://github.com/methaneex-oss/AURIONS/issues/46).
- Blind Fresh Tester: [issue #47](https://github.com/methaneex-oss/AURIONS/issues/47).
- Both requests now pin `c88f1ee0f54cb4167078bbd9602a0d62b460263c` and include the LOC metadata expansion and quality scanner.
- Both issues remain open with no independent findings yet.

Next bounded work: build the canonical candidate conversion and split/manifest preparation path while preserving the existing source-authorization and sealed-manifest admission requirements. Do not start real-corpus training until the complete admission result exists.
