# AURIONS Foundation Corpus v1 — Unified Candidate Package Checkpoint

**Date:** 2026-12-04  
**Branch:** \`impl/experience-continuity\`  
**Exact code/test revision:** \`b42a1dbfd7e4f112d1ff6d95381b95d0ce77b4a3\`  
**Base:** \`9009d612dd8b227247a32e7ddb6932f16e138d91\`  
**Role:** Project Builder checkpoint. Not independent clearance, source authorization, admission, training authorization or Director acceptance.

## 1. Implemented

- Candidate adapters for LOC, GSM8K, StrategyQA, Wikidata, OpenAlex and OASST1.
- Unified candidate-package builder with source artifact and licence-evidence SHA-256 verification, source inventory, transformation lineage, split outputs and quarantined receipt.
- Tampered-licence fixture fails closed.
- Phone-number triage tightened to avoid plain and hyphenated arithmetic false positives.
- Separate corpus-quality and cross-split contamination reports. Short records explicitly make cross-split near-duplicate coverage incomplete.
- Candidate provenance binding still requires an existing \`AdmissionResult\`; no authorization, approval, seal or training input is created.

## 2. Candidate artifact and size

Candidate workflow [47406936047](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047) SUCCESS; artifact ID \`15879778939\`.

11 source entries across six source families; 12,118 globally unique candidate records:

| Split | Records | Word-like units |
|---|---:|---:|
| Train | 10,007 | 1,149,995 |
| Validation | 268 | 20,436 |
| Held out | 1,843 | 160,409 |
| **Total** | **12,118** | **1,330,840** |

Package integrity inspection verified the manifest receipt digest, all 11 source-artifact digests, split labels, global candidate IDs and quarantined/unadmitted state.

## 3. Quality and split findings

- 0 exact duplicate groups.
- 23 near-duplicate pairs within the corpus; all are within train.
- 1 phone-like flag in held-out. It appears to be a publicly listed Pet Poison Helpline number in an OASST1 veterinary-poisoning conversation; the answer's safety/factual quality remains for review.
- 1,850 records below the 40-token near-duplicate minimum.
- Cross-split report: 0 detected exact duplicate groups and 0 detected near-duplicate pairs, but \`coverage_complete=false\` because short records are excluded. This is not contamination clearance.

The 23 corpus-internal pairs still require review/deduplication. Short records and the phone-like flag require review. Semantic verification, benchmark contamination audit and frozen held-out governance remain incomplete.

## 4. Rights boundary

Licence evidence hashes are verified, but hash integrity does not prove legal applicability. Independent review remains required for GSM8K residual annotation disagreements; StrategyQA licence/field exclusions; Wikidata CC0 structured data only; OpenAlex CC0 metadata only; OASST1 contributor-content rights; and LOC author/edition/third-party rights. No source-specific authorization or owner approval exists.

## 5. Exact-revision CI

- Candidate package [47406936047](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936047): SUCCESS.
- Owned-model baseline [47406936084](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936084): SUCCESS; Python 140 passed / 18 subtests; provider runtime 19 passed / 18 subtests; C++ adapter, candidate preview, synthetic-only checkpoint, local inference and quarantined smoke publication passed.
- C++ Core [47406936229](https://github.com/methaneex-oss/AURIONS/actions/runs/47406936229): SUCCESS; CTest 13/13.

The smoke checkpoint is synthetic-only, quarantined and non-activatable. It is not real-corpus training.

## 6. Scale and capability reality

The train split is approximately 1.15 million word-like units. This is a small pilot seed, not the requested medium-sized general-purpose corpus and not sufficient evidence for from-scratch foundation pretraining or broad JARVIS/FRIDAY-level capability. It is weighted heavily toward GSM8K; no genuine experience/outcome trace corpus is staged. Synthetic filler will not be used to conceal these gaps.

## 7. Remaining gates

| Gate | Status |
|---|---|
| Candidate conversion/package builder | IMPLEMENTED / CI-VERIFIED |
| Source/licence digest checks | IMPLEMENTED / CI-VERIFIED |
| Corpus quality | BLOCKED PENDING HUMAN REVIEW |
| Cross-split scan | ZERO DETECTED; COVERAGE INCOMPLETE |
| Independent Reviewer | PENDING — [issue #46](https://github.com/methaneex-oss/AURIONS/issues/46) |
| Blind Fresh Tester | PENDING — [issue #47](https://github.com/methaneex-oss/AURIONS/issues/47) |
| Review 23 near-duplicate pairs | PENDING |
| Review one phone-like flag | PENDING |
| Review 1,850 short records | PENDING |
| Semantic verification/benchmark contamination audit | PENDING |
| Source-specific authorization/owner approval | NOT CREATED |
| Real AdmissionResults and sealed manifest | NOT CREATED |
| Renderer to admitted training split artifacts | NOT IMPLEMENTED |
| Real-corpus training/capability evaluation | NOT STARTED |
| Project Director acceptance | PENDING |

Next bounded objective: independent rights and behavioral verdicts on this exact revision and artifact, resolve blocking findings, then prepare source-specific authorization and the deterministic admitted-training renderer. Do not bypass the existing admission/sealed-manifest gate.
