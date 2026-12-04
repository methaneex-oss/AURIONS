# Independent Reviewer Request — AURIONS Foundation Corpus v1 Infrastructure

**Role requested:** Independent Reviewer  
**Repository:** `methaneex-oss/AURIONS`  
**Implementation branch:** `impl/experience-continuity`  
**Exact implementation/test revision:** `9009d612dd8b227247a32e7ddb6932f16e138d91`  
**Comparison base:** `b1dc97bc010867d2645560350ee95459fe41ed4a`  
**Scope:** Dataset record schema, source-rights/provenance binding, JSONL/Parquet serialization, admitted-export guard and tests.

## 1. Independence and pre-run requirements

Before starting, freshly retrieve and read:
- `docs/governance/PROJECT-DIRECTORSHIP-AND-TEAM-OPERATING-STANDARD.md`
- `docs/reviews/INDEPENDENT-REVIEWER-RULES.md`
- `docs/governance/CANONICAL-PROJECT-ROLE-NAMES.md`

Record the exact document revisions read. The role is **Independent Reviewer**. This request is not a request for Project Builder self-review or Director acceptance.

Do not read the Project Builder self-review or the implementation checkpoint's conclusions before preserving your independent understanding, findings and initial verdict. The self-review artifact is `docs/reviews/AURIONS-FOUNDATION-CORPUS-V1-PROJECT-BUILDER-SELF-REVIEW.md`; preserve your own report first, then compare and record agreement/disagreement.

## 2. Exact-revision rule

Review exactly `9009d612dd8b227247a32e7ddb6932f16e138d91` against `b1dc97bc010867d2645560350ee95459fe41ed4a`. Fetch both revisions directly, retrieve the complete comparison and record the actual changed-file inventory. Do not review the current moving branch head as a substitute for the specified revision.

The changed-file inventory is:

1. `.github/workflows/model-baseline.yml`
2. `README.md`
3. `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1.md`
4. `ml/python/aurions_ml/admission.py`
5. `ml/python/aurions_ml/dataset_records.py`
6. `ml/python/aurions_ml/schemas/dataset-record-v1.schema.json`
7. `ml/python/aurions_ml/training.py`
8. `ml/python/tests/test_admission.py`
9. `ml/python/tests/test_admission_persistence.py`
10. `ml/python/tests/test_dataset_records.py`

This task is a bounded change review on a long-lived implementation branch, not the original architecture PR #2. The current reviewer rules contain a PR #2 retrieval instruction written for that separate architecture review. Do not switch to unrelated PR #2 or silently broaden this assignment. Apply the same exact-revision, complete-diff and read-only review principles to the explicit base/head comparison above. If the generic PR #2 wording is considered an unavoidable workflow conflict, record that conflict as a process blocker and request direction rather than reviewing the wrong change.

## 3. Required source documents

Inspect the exact code diff and the relevant unchanged contracts independently:

- `docs/product/ONE-BRAIN-PRODUCT-CHARTER.md`
- `docs/architecture/BRAIN-INFERENCE-LOCAL-CLOUD-CONTRACT-V1.md`
- `docs/planning/DATASET-SOURCE-RIGHTS-AND-TRAINING-AUTHORIZATION-CONTRACT.md`
- `docs/planning/DATASET-RIGHTS-PERSISTENCE-AND-EVENT-CROSSWALK.md`
- `schemas/domain-payloads.v1.schema.json`
- `ml/python/aurions_ml/admission.py`
- `ml/python/aurions_ml/artifact_store.py`
- `ml/python/aurions_ml/training.py`
- `ml/python/aurions_ml/dataset_records.py`
- `ml/python/aurions_ml/schemas/dataset-record-v1.schema.json`
- all affected tests and the model-baseline workflow.

Independently establish how the existing admission gate, source authorization, immutable artifact store, sealed manifest, train/validation/held-out artifacts and quarantined candidate lifecycle work. Do not assume the new exporter is authoritative merely because it checks an `AdmissionResult`.

## 4. Review questions

Assess at minimum:

1. **Architecture preservation:** Does this add a bounded dataset layer without creating a parallel registry, alternate training path or competing cognitive architecture?
2. **MD-16 compatibility:** Does the source-origin object match the canonical contract exactly? Are origin, licence/terms, authorization, approval and transformation lineage bound correctly?
3. **Rights enforcement:** Can a record with a forged or stale rights reference enter admitted export? Does the public-only foundation-pretraining restriction preserve the general MD-16 private-source capability for other purposes?
4. **Owner-policy alignment:** The public-source-only foundation profile is a conservative Project Builder proposal, not a separately accepted owner decision. Does it properly implement the user's exclusion of private conversations without silently narrowing the broader requirement to use legally authorized sources? Is an explicit Director decision required before source acquisition?
5. **Record schema:** Are record types, source metadata, quality, provenance, sensitivity, language and split semantics complete and internally consistent? Can malformed or semantically incomplete reasoning/experience records be admitted?
6. **JSONL robustness:** Check duplicate keys/IDs, malformed encoding, unknown fields, line/record limits, deterministic serialization, atomic replacement and error behavior.
7. **Parquet robustness:** Check explicit Arrow schema, nested nullability, multi-batch consistency, metadata, read/write compatibility, duplicate detection, atomic replacement and optional dependency handling.
8. **Admission-bound export:** Check wrong purpose, missing/forged source, changed source digest, changed origin, licence/terms digest, authorization digest, owner decision, transformation lineage, unapproved quality, non-public sensitivity, absent split, empty split and source/content-hash leakage.
9. **Training integration:** Can JSONL/Parquet actually feed the existing `train_admitted_dataset` path? Is there a missing deterministic record-to-training-text renderer, split-artifact registration or manifest/seal bridge?
10. **Data safety:** Does the implementation overstate PII scanning, content quality, exact/near deduplication or benchmark contamination controls? Are those still blockers before any real corpus admission?
11. **Testing:** Do the tests prove the intended behavior, or merely assert metadata? Are there false positives, untested error paths, schema/runtime drift or hidden optional-dependency skips?
12. **Scope and maintainability:** Is the module proportionate, or does it duplicate responsibilities or create avoidable complexity?

Challenge both code and the design. Separate confirmed defects from risks, missing evidence, policy questions and optional improvements.

## 5. Required report

Create a separate Independent Reviewer report under `docs/reviews/` containing:
- Exact base/head SHA and changed-file list.
- Independently derived project understanding.
- Overall verdict: APPROVED, APPROVED WITH DOCUMENTED NON-BLOCKING ISSUES, or REJECTED — CORRECTIONS REQUIRED.
- Severity-ranked findings with exact paths/sections, evidence, impact, correction and closure criteria.
- Specific assessment of the review questions above.
- Explicit non-claims and validation limitations.
- A statement that the verdict applies only to the exact reviewed SHA.

The Independent Reviewer must not modify source files or perform implementation corrections. Preserve the independent report before reading/comparing the Project Builder self-review. Do not treat CI as independent review or owner acceptance.

## 6. Authority boundary

A reviewer verdict does not authorize source acquisition, data admission, real-corpus training, model activation, branch merge or milestone acceptance. Those remain separate gates.


---

## Addendum — follow-on source/candidate review assignment

This addendum supersedes the earlier exact-head requirement for the follow-on slice. Review exact revision \`b42a1dbfd7e4f112d1ff6d95381b95d0ce77b4a3\` against base \`9009d612dd8b227247a32e7ddb6932f16e138d91\`.

Candidate artifact: [workflow 47406936047](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047), artifact ID \`15879778939\`. Inspect the downloaded artifact, not just the manifest.

Review LOC, GSM8K, StrategyQA, Wikidata, OpenAlex and OASST1 source staging; candidate adapters; unified builder; source/licence digest checks; privacy/duplicate scanner; separate corpus-quality and cross-split reports; provenance binder; and existing admission/sealed-manifest boundary.

The package has 12,118 candidates (10,007/268/1,843), 23 near-duplicate pairs within the corpus, one phone-like flag and 1,850 short records. Zero cross-split exact/near pairs were detected, but coverage is incomplete because short records are excluded. Verify this, inspect all flagged pairs and short-record samples, and do not describe the scan as contamination clearance. Independently assess the OASST veterinary-poisoning answer and its public helpline number.

Review source rights, especially OASST1 contributor content, StrategyQA field exclusions, LOC author/edition/third-party content, and OpenAlex/Wikidata metadata-only scope. Source manifests still identify semantic verification and benchmark contamination as pending.

Read governance and reviewer rules first. Preserve an independent plan before reading Builder self-review. Read-only review; report exact evidence, severity and verdict in a separate review artifact.

Latest CI: candidate [47406936047](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047) SUCCESS; baseline [47406936084](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936084) SUCCESS (140 passed / 18 subtests; provider 19 / 18); C++ Core [47406936229](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936229) SUCCESS (CTest 13/13).

This is not Director acceptance, source authorization, dataset admission, real-corpus training authorization, model activation or merge.


---

## Addendum — renderer review scope at current exact head

Review current exact revision \`bdc8631e625b885c2e1483598d88ac3884e69955\` against base \`9009d612dd8b227247a32e7ddb6932f16e138d91\`. In addition to the prior source/candidate scope, inspect \`ml/python/aurions_ml/training_text_renderer.py\` and its tests.

Assess approved/public/original-source gates; type-specific field requirements; blind held-out reasoning behavior; deterministic serialization; metadata exclusion; all-split non-emptiness; global ID and source/digest split isolation; and the renderer's handoff to manifest construction. It must not create source authorization or bypass admission. Confirm that output artifacts are registered in both \`derived_artifact_refs\` and source \`transformation_lineage_refs\` before sealing.

Exact-head CI: baseline [47407907441](https://github.com/methaneex-oss/AURIONS/actions/runs/47407907441) SUCCESS (150 Python tests, 18 subtests; provider 19 tests, 18 subtests); C++ Core [47407907351](https://github.com/methaneex-oss/AURIONS/actions/runs/47407907351) SUCCESS (13/13 CTest).


---

## Addendum — content-addressed renderer storage review

Review exact current code/test revision \`3c9ba4fb817c780054e4b5ba8a1175810638d520\`. Include \`store_rendered_training_splits\`: exact three-split enforcement, deterministic content hash, record count, ArtifactStore persistence, receipt digest/size verification, and whether it avoids implying that an artifact-store write is a manifest registration or admission. Confirm manifest and source-lineage registration remain mandatory before sealing.

Exact-head CI: baseline [47408730575](https://github.com/methaneex-oss/AURIONS/actions/runs/47408730575) SUCCESS (151 passed / 18 subtests; provider 19 / 18); C++ Core [47408730621](https://github.com/methaneex-oss/AURIONS/actions/runs/47408730621) SUCCESS (CTest 13/13).
