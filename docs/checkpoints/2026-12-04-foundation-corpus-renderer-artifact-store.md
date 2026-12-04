# AURIONS Foundation Corpus v1 — Renderer Artifact-Store Checkpoint

**Date:** 2026-12-04  
**Branch:** \`impl/experience-continuity\`  
**Exact code/test revision:** \`3c9ba4fb817c780054e4b5ba8a1175810638d520\`  
**Base:** \`bdc8631e625b885c2e1483598d88ac3884e69955\`  
**Role:** Project Builder checkpoint; not independent clearance, manifest seal, admission, training authorization or Director acceptance.

## Implemented

\`training_text_renderer.py\` deterministically renders approved canonical records into separate train, validation and held-out text splits. It enforces public/original-source/approved quality, type-specific field completeness, blind held-out reasoning without invented labels, global ID uniqueness and source/content-digest split isolation. Governance metadata is excluded from model text.

\`store_rendered_training_splits\` stores the rendered bytes in the existing content-addressed ArtifactStore and verifies the returned SHA-256 and size. It returns artifact references only. It does not write manifest rows, create owner approvals, create source authorizations, or seal/admit a dataset.

The future manifest authoring step must include every rendered artifact in \`derived_artifact_refs\` and in the relevant source \`transformation_lineage_refs\`. The existing admission and training worker remain the authority boundary.

## Verification

- Owned-model baseline [47408730575](https://github.com/methaneex-oss/AURIONS/actions/runs/47408730575): **SUCCESS**; Python **151 passed, 18 subtests passed**; provider runtime **19 passed, 18 subtests passed**; C++ cognition/inference adapter, candidate preview, synthetic-only checkpoint, local inference and quarantined smoke publication passed.
- C++ Core [47408730621](https://github.com/methaneex-oss/AURIONS/actions/runs/47408730621): **SUCCESS**; CTest **13/13**.

## Current corpus status

The latest source candidate package remains artifact [15879778939](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047): 12,118 candidate records; 10,007 train, 268 validation, 1,843 held-out; 23 corpus-internal near-duplicate pairs, one phone-like flag and 1,850 short records. Cross-split coverage is incomplete. No candidate source is admitted.

## Remaining blockers

- Independent Reviewer and Blind Fresh Tester: pending, issues [#46](https://github.com/methaneex-oss/AURIONS/issues/46) and [#47](https://github.com/methaneex-oss/AURIONS/issues/47).
- Human quality review, rights applicability and benchmark contamination: pending.
- Source-specific owner approvals and authorization records: not created.
- Manifest authoring/sealing and rendered-artifact lineage registration: not implemented.
- Real-corpus admission/training: not started.
- Current model training code is a tiny random-initialized decoder smoke path, not a foundation model. The 1.15M-word train seed is far below the requested medium-sized corpus.

Next bounded objective: independent review and blind test, then implement the source-authorized manifest/seal handoff. No gate may be bypassed.
