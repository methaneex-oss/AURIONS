# AURIONS Foundation Corpus v1 — Conversation Source and Candidate Conversion Checkpoint

**Date:** 2026-12-04  
**Branch:** `impl/experience-continuity`  
**Exact code/test revision:** `9e42d60e8d393cc9194aedd4619e5fa56e7dbbb1`  
**Latest documentation commit at checkpoint:** `da77de29a110ebbd8190378fad3ff4c0478d4e60`  
**Role:** Project Builder checkpoint. Not Independent Reviewer clearance, Blind Fresh Tester verdict, source authorization, dataset admission, training authorization or Project Director acceptance.

## 1. New work completed

### OASST1 conversation source

Pinned OpenAssistant OASST1 revision `fdf72ae0827c1cda404aff25b6603abec9e3399b` and staged the ready-for-export conversation trees under strict filters.

- Workflow [47348507931](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507931): **SUCCESS**.
- Artifact [15849410983](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507931), 14-day retention.
- 10,364 trees scanned; 1,086 messages retained; 441 conversation-path candidates.
- 364 train, 42 validation, 35 held-out candidates.
- Tree-level deterministic 80/10/10 split; a tree cannot cross splits.
- English only; `synthetic=false`; positive review; not deleted; at least three reviews; repeated PII/safety labels zero; toxicity <=0.10; quality >=0.70.
- Raw user IDs, model names, raw message/tree IDs and timestamps are not retained; internal IDs are SHA-256-derived.
- Apache-2.0 LICENSE SHA-256: `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4`.
- Original compressed source SHA-256: `2a9a8fd343e9b28e04a895a669d3253f82d93e9c174d440199ae19d5fafbdff7`.

Detailed source report: [OASST1 quality report](../dataset/AURIONS-FOUNDATION-CORPUS-V1-OASST1-QUALITY-REPORT.md).

Actual candidate quality-screen results:
- Train: 0 privacy flags, 0 exact duplicate groups, 4 near-duplicate pairs, 9 short records.
- Validation: 0 privacy flags, 0 exact duplicates, 0 near duplicates, 1 short record.
- Held out: 1 phone-like flag, 0 exact duplicates, 0 near duplicates, 1 short record.
- All three scans completed; all remain blocked pending review. The phone-like flag appears to be a public helpline; this is Builder triage, not independent clearance. The four near-duplicate pairs are related but distinct tasks in Builder inspection; they remain flagged.

OASST1 contributes human conversation examples and rating signals. It does not supply verified factual corrections or evidence citations for every answer.

### Candidate conversion and provenance binding

- `candidate_corpus.py` converts GSM8K, StrategyQA, Wikidata, OpenAlex and LOC inputs to strict unadmitted candidate records.
- `oasst_source_staging.py` handles nested conversation paths and human feedback.
- `candidate_record_binding.py` binds a candidate only to exactly one source identity and digest in an existing `AdmissionResult`, then copies licence, authorization, owner approval, source origin and transformation lineage.
- Candidate quality defaults to pending; the binder does not create approvals, admissions or training inputs.
- Package model exports are lazy, so data/provenance utilities do not require PyTorch on import.
- `corpus_quality.py` now has a JSONL CLI; the OASST workflow runs the scanner on all three candidate splits.

Detailed design: [Candidate conversion and admission binding](../dataset/AURIONS-FOUNDATION-CORPUS-V1-CANDIDATE-CONVERSION.md).

## 2. Current seed size

The natural-language training candidates currently measure approximately **1,014,702 word-like units** before tokenizer-specific tokenization:
- LOC *Thomas Jefferson*: 76,810
- GSM8K train: 779,321
- StrategyQA train: 68,109
- OASST1 train candidates: 90,462

This is still a small seed relative to the intended general-purpose foundation corpus. It excludes validation/held-out data and structured Wikidata/OpenAlex metadata. The 200 LOC discovery records are metadata-only and add no text.

## 3. Verification at exact code/test revision

Owned-model baseline [47348507887](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507887), exact revision `9e42d60e8d393cc9194aedd4619e5fa56e7dbbb1`:

- Full Python suite: **136 passed, 18 subtests passed**.
- Provider runtime: **19 passed, 18 subtests passed**.
- C++ cognition/inference adapter build, admitted-candidate preview, synthetic-only checkpoint, local inference and quarantined smoke publication: **SUCCESS**.
- Synthetic checkpoint remains non-activatable and is not real-corpus training.

C++ Core matrix [47348507919](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507919): **SUCCESS**; GCC/Ubuntu 24.04, GCC/Ubuntu 22.04, GCC/ASan+UBSan/Ubuntu 24.04 and Clang/Ubuntu 24.04; CTest **13/13 passed**.

## 4. Source and training status

| Workstream | State |
|---|---|
| Dataset questionnaire/specification | COMPLETE |
| Record schema, JSONL/Parquet and admitted-export boundary | IMPLEMENTED / CI-VERIFIED |
| Six source-family staging pilots | IMPLEMENTED / CI-VERIFIED |
| LOC metadata expansion (200 candidates) | IMPLEMENTED / CI-VERIFIED |
| Candidate source adapters | IMPLEMENTED / CI-VERIFIED |
| AdmissionResult provenance binder | IMPLEMENTED / CI-VERIFIED |
| Privacy/exact/near-duplicate scanner | IMPLEMENTED / CI-VERIFIED; run on OASST1 candidates |
| Independent source-rights review | PENDING |
| Blind fresh source/candidate test | PENDING |
| Human review of OASST1 screen flags and short records | PENDING |
| LOC author/edition authority review | PENDING |
| Full sensitive-content/privacy review across all sources | INCOMPLETE |
| Cross-source benchmark contamination audit | PENDING |
| Source-specific authorization and authenticated owner approvals | NOT CREATED |
| Canonical candidate conversion against real AdmissionResults | NOT RUN |
| Source-disjoint full dataset manifest and seal | NOT CREATED |
| Real-corpus admission | NOT STARTED |
| Real-corpus training | NOT STARTED |

## 5. Why real-corpus training is still gated

The candidate adapters now make it possible to prepare canonical records, but only after a genuine `AdmissionResult` exists for each exact source artifact. No such source-specific authorization/owner approval set exists yet. The candidate binder cannot invent it. The real corpus also needs human quality/privacy review, source-disjoint manifest assembly, a verified seal and the existing admission checks.

The only successful training smoke remains synthetic-only and quarantined. Claiming real-corpus training has started would be false.

## 6. Independent handoff

- Independent Reviewer: [issue #46](https://github.com/methaneex-oss/AURIONS/issues/46).
- Blind Fresh Tester: [issue #47](https://github.com/methaneex-oss/AURIONS/issues/47).
- Updated requests pin exact code/test revision `9e42d60e8d393cc9194aedd4619e5fa56e7dbbb1` and include OASST1, candidate conversion, provenance binding and real candidate quality-screen artifacts.
- No independent verdict has been received.

Next Builder work: complete real source-to-candidate conversion for the staged sources and assemble a review-ready source authorization package. Do not bypass owner approval or sealed-manifest admission, and do not start real-corpus training before a complete admission result exists.
