# AURIONS Foundation Corpus v1 — Training-Text Renderer Checkpoint

**Date:** 2026-12-04  
**Branch:** \`impl/experience-continuity\`  
**Exact code/test revision:** \`bdc8631e625b885c2e1483598d88ac3884e69955\`  
**Base:** \`b42a1dbfd7e4f112d1ff6d95381b95d0ce77b4a3\`  
**Role:** Project Builder checkpoint. Not independent clearance, admission, training authorization or Director acceptance.

## 1. Implemented

New module: \`ml/python/aurions_ml/training_text_renderer.py\`.

It deterministically renders canonical records into separate train, validation and held-out text split bytes. It requires approved quality, public sensitivity level zero and original-source status. It enforces task/evidence/answer requirements for labelled reasoning, permits blind held-out reasoning without invented gold answers, and enforces task/outcome or task/feedback fields for experience and feedback records.

It rejects:
- non-canonical or invalid records;
- pending/rejected quality;
- private/sensitive or synthetic/simulated records;
- record/split mismatch;
- duplicate record IDs across splits;
- source references or source-content digests crossing splits;
- missing or empty split partitions.

It omits source references, licence details, authorization IDs and approval metadata from the rendered model text. It returns deterministic split bytes and SHA-256 values plus source and transformation lineage summaries.

## 2. Verification

Exact-head owned-model baseline [47407907441](https://github.com/methaneex-oss/AURIONS/actions/runs/47407907441): **SUCCESS**; Python **150 passed, 18 subtests passed**; provider runtime **19 passed, 18 subtests passed**; C++ cognition/inference adapter, candidate preview, synthetic-only checkpoint, local inference and quarantined smoke publication passed.

C++ Core [47407907351](https://github.com/methaneex-oss/AURIONS/actions/runs/47407907351): **SUCCESS**; CTest **13/13**.

## 3. Admission boundary

The renderer is a preprocessing transform, not an admission function. It does not create source authorization, owner approval, an AdmissionResult, a manifest or a seal. The rendered split artifacts must be stored in the content-addressed ArtifactStore and registered in both the manifest's \`derived_artifact_refs\` and source \`transformation_lineage_refs\` before sealing. The existing \`admit_dataset\` and \`train_admitted_dataset\` gates remain authoritative.

Manifest authoring/sealing and source authorization are not implemented by this slice. No real-corpus training has started.

## 4. Capability reality

The current training implementation is a small random-initialized decoder smoke path (width 48, 2 layers, context 2048, vocabulary 512, 60 default steps). The renderer does not alter that model or turn it into a foundation model. The current train candidate seed is only approximately 1.15 million word-like units, weighted heavily toward GSM8K. No genuine experience/outcome trace corpus is staged. This is not the requested medium-sized general-purpose corpus and does not substantiate broad JARVIS/FRIDAY-level capability.

## 5. Remaining gates

| Gate | Status |
|---|---|
| Source candidate package | BUILT / CI-VERIFIED at \`b42a1db...\` |
| Deterministic training-text renderer | IMPLEMENTED / CI-VERIFIED at \`bdc8631...\` |
| Independent Reviewer | PENDING — [issue #46](https://github.com/methaneex-oss/AURIONS/issues/46) |
| Blind Fresh Tester | PENDING — [issue #47](https://github.com/methaneex-oss/AURIONS/issues/47) |
| Human review of corpus quality flags | PENDING |
| Source-specific owner authorization | NOT CREATED |
| Manifest authoring/sealing with rendered artifact lineage | NOT IMPLEMENTED |
| Real-corpus admission/training | NOT STARTED |
| Capability evaluation | NOT STARTED |
| Project Director acceptance | PENDING |

Next bounded objective: independent review and blind testing of the source/candidate pipeline and renderer; then implement the manifest/authorization handoff without bypassing owner approval or sealed admission.
