# AURIONS Foundation Corpus v1 — LOC Expansion and Verification Checkpoint

**Date:** 2026-12-04  
**Branch:** `impl/experience-continuity`  
**Source-staging code/test revision:** `b84383fd93f089b8b1a01f6c92c6126e949f258c`  
**Latest documentation commit at checkpoint:** `5d42bade007801027b8702fde9765c92aa8adac8`  
**Role:** Project Builder checkpoint. Not Independent Reviewer clearance, Blind Fresh Tester verdict, source authorization, dataset admission, training authorization, or Project Director acceptance.

## 1. Bounded progress

The source-staging phase now has five source families plus a sixth metadata-only LOC expansion workflow:

1. Library of Congress historical prose.
2. GSM8K arithmetic reasoning.
3. Wikidata CC0 structured knowledge.
4. StrategyQA multi-hop reasoning.
5. OpenAlex CC0 scholarly metadata.
6. LOC Selected Digitized Books metadata discovery, expanding the candidate pool without acquiring full text.

The earlier four source workflows and OpenAlex remain reproducible quarantined candidates. The LOC metadata expansion adds a candidate inventory, not new training tokens.

## 2. LOC discovery result

Workflow [47344523144](https://github.com/methaneex-oss/AURIONS/actions/runs/47344523144) succeeded at code revision `0ca0f2ceeb493a02eebf08248df90a5b699e16e3`.

- Official LOC metadata records scanned: 1,000.
- Metadata-only candidates emitted: 200.
- 132 have a creator lifespan date in LOC catalog metadata and a recorded death year at or before 1955.
- 68 have unresolved creator lifespan and require authority lookup.
- Known creator death years after 1955: 20 excluded.
- Non-English: 55 excluded.
- Multiple catalog contributors: 260 excluded.
- No metadata-declared text file: 10 excluded.
- Publication after 1955: 4 excluded.

The candidate artifact is [ID 15845744600](https://github.com/methaneex-oss/AURIONS/actions/runs/47344523144). The JSONL has 200 records and SHA-256 `8f28e2f0bce6e87e97323e17f909b738612913a1d8fa869d3d1786ba768c23b0`. The downloaded ZIP SHA-256 is `f3e50082fa86d6405ff4fbf2d652f1f41554e76a05fbd58f2a02f2800aa4c652`.

No OCR/full text was downloaded. The 132 dates are catalog evidence only, not independently authority-verified. Collection-level rights statements are not item-level legal clearance. All 200 remain quarantined and unapproved.

Detailed report: [LOC candidate discovery report](../dataset/AURIONS-FOUNDATION-CORPUS-V1-LOC-CANDIDATE-DISCOVERY-REPORT.md).

## 3. Root-cause corrections

The LOC discovery workflow initially failed because the parser assumed creator lifespan dates were present, did not fully account for LOC's actual row/item metadata envelope, and attempted to sort null lifespan values against integers. The implementation now:
- reads creator and date fields from the observed LOC metadata shapes;
- allows a single catalog contributor with unknown lifespan only as an unresolved candidate;
- excludes known author deaths after the conservative 1955 cutoff;
- sorts unknown lifespans after known values;
- keeps text acquisition and training authorization explicitly false.

A fresh real-metadata run passed. A test covers the observed LOC metadata envelope. The full Python baseline subsequently passed.

## 4. Verification

Owned-model baseline [run 47344878602](https://github.com/methaneex-oss/AURIONS/actions/runs/47344878602), exact code/test revision `b84383fd93f089b8b1a01f6c92c6126e949f258c`:

- Full Python suite: **111 passed, 18 subtests passed**.
- Provider runtime: **19 passed, 18 subtests passed**.
- C++ cognition/inference adapter build, admitted-candidate preview, synthetic-only checkpoint, local inference and quarantined smoke publication: **SUCCESS**.
- The smoke checkpoint is synthetic-only, quarantined and non-activatable. It is not real-corpus training.

C++ Core matrix [run 47345010929](https://github.com/methaneex-oss/AURIONS/actions/runs/47345010929): **SUCCESS**; GCC/Ubuntu 24.04, GCC/Ubuntu 22.04, GCC/ASan+UBSan/Ubuntu 24.04 and Clang/Ubuntu 24.04 passed; CTest **13/13 passed**.

The exact source-staging code/test revision is CI-verified. This does not constitute independent verification.

## 5. Why real-corpus training has not started

The questionnaire established the corpus objective, language, quality bar, source policy and budget. It did not itself create admitted training inputs.

The existing AURIONS training path accepts only a sealed dataset manifest and an `AdmissionResult`. Admission requires:
- exact source bytes and rights/terms digests;
- active source-specific authorization records scoped to owner, project, model, dataset and policy;
- a matching owner approval request and authenticated approval decision;
- source provenance and transformation lineage;
- quality, deduplication, language/domain and curriculum artifacts;
- distinct train, validation and held-out splits;
- a sealed manifest whose digest matches the stored seal.

Those records and artifacts have not been created for the real candidate sources. Source rights/quality reviews are also pending. Bypassing those controls to make training start would violate the user's own evidence, privacy and rights requirements.

## 6. Current status

| Workstream | State |
|---|---|
| Dataset objective and v1 questionnaire | COMPLETE |
| Record schema / JSONL / Parquet / admitted-export boundary | IMPLEMENTED / CI-VERIFIED |
| Five source-family staging pilots | IMPLEMENTED / CI-VERIFIED |
| LOC metadata expansion | IMPLEMENTED / CI-VERIFIED; 200 candidates |
| Independent source-rights review | PENDING |
| Blind fresh source-staging test | PENDING |
| Author/edition verification for LOC candidates | PENDING |
| Full PII/sensitive-content scan | INCOMPLETE |
| Cross-source near-duplicate / benchmark contamination audit | NOT IMPLEMENTED |
| Canonical record conversion | NOT STARTED |
| Source-specific authorization and owner approval | NOT CREATED |
| Dataset manifest, split artifacts and seal | NOT CREATED |
| Real-corpus admission | NOT STARTED |
| Real-corpus training | NOT STARTED |

## 7. Independent handoff

- Independent Reviewer request: [issue #46](https://github.com/methaneex-oss/AURIONS/issues/46).
- Blind Fresh Tester request: [issue #47](https://github.com/methaneex-oss/AURIONS/issues/47).
- Updated task-specific request documents pin exact source-staging code/test revision `b84383fd93f089b8b1a01f6c92c6126e949f258c`.
- No independent verdict has been received.

The next bounded Builder work is to implement corpus-wide deterministic privacy/duplicate screening and canonical candidate conversion without bypassing source authorization or the sealed-manifest admission gate. Source acquisition beyond the already staged pilots remains held pending rights review and owner authorization.
