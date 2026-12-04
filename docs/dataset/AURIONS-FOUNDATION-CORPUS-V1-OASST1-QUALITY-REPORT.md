# OpenAssistant OASST1 — Foundation Corpus v1 Source Staging Report

**Date:** 2026-12-04  
**Pinned dataset revision:** `fdf72ae0827c1cda404aff25b6603abec9e3399b`  
**Workflow:** [47348507931](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507931) — SUCCESS  
**Artifact:** [15849410983](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507931) — `aurions-oasst1-human-reviewed-english-candidates`  
**State:** Quarantined candidate source; no source authorization or admission.

## 1. Why this source was selected

OASST1 adds a human-generated conversation and human-rating signal that was absent from the earlier source pilots. Its dataset card describes a public, human-generated and human-annotated corpus with quality ratings, language metadata, synthetic-message flags and PII/safety labels. The card declares Apache-2.0. See the [pinned dataset card](https://huggingface.co/datasets/OpenAssistant/oasst1/blob/fdf72ae0827c1cda404aff25b6603abec9e3399b/README.md) and [pinned LICENSE](https://huggingface.co/datasets/OpenAssistant/oasst1/blob/fdf72ae0827c1cda404aff25b6603abec9e3399b/LICENSE).

The selected input is only `2023-04-12_oasst_ready.trees.jsonl.gz`, pinned at the exact revision above. The source card describes 10,364 ready-for-export trees. The workflow does not use private ChatGPT conversations or any connected user inbox.

## 2. Rights and provenance evidence

- Dataset license declaration: Apache-2.0.
- Pinned LICENSE SHA-256: `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4`.
- Pinned README SHA-256: `68483ac2fcc2f3f7779f453352363827678070ef35b6d746ccb2ca6958540fff`.
- Original compressed source SHA-256: `2a9a8fd343e9b28e04a895a669d3253f82d93e9c174d440199ae19d5fafbdff7`.
- Original compressed size: 34,145,252 bytes; decompressed input: 166,284,779 bytes.
- Acquisition uses the unauthenticated public Hugging Face dataset download; no paid API or access key is used.

The data card's Apache-2.0 declaration and pinned LICENSE are captured, but the scope of the licence over all contributor-submitted message content still requires Independent Reviewer rights review. No source authorization was created.

## 3. Conservative filtering and privacy

A message is retained only when all of the following are true:
- its tree is marked `ready_for_export`;
- language is explicitly English;
- `synthetic` is explicitly false;
- `review_result` is true, `deleted` is false, and at least three human reviews exist;
- PII, spam, language-mismatch, not-appropriate, hate-speech and sexual-content labels are exactly zero, each with at least three ratings;
- toxicity is at most 0.10 with at least three ratings;
- quality rating is at least 0.70 with at least three ratings;
- optional Detoxify severe-toxicity, obscene, identity-attack and threat values, when present, are at most 0.10.

The filtered source artifacts exclude raw `user_id`, `model_name`, message IDs, parent IDs, tree IDs and timestamps. Internal message/tree identifiers are SHA-256-derived. Only role, English text, review count and selected numeric feedback labels are retained.

This is not a guarantee of zero PII. The separate AURIONS regex screen remains required, and any flag requires human review.

## 4. Output and split counts

The workflow scanned 10,364 ready-tree records and retained 1,086 eligible messages, expanding them into 441 conversation-path candidates.

| Split | Candidate conversations | Filtered messages | Source artifact SHA-256 | Candidate artifact SHA-256 |
|---|---:|---:|---|---|
| Train | 364 | 893 | `1450f06ee2b72fdf24c617244213edc78e3bd69a6fe880df7d4ff1fe2d5d3480` | `3304b1f3751c3d33a5d83d6603ee6114eca3205bd4d31363db1767fb13e7d497` |
| Validation | 42 | 101 | `f3a818bf0852b1afab156f873ff8351bb0739cb3a8d1fe894eeacfd91d9a2de7` | `2d8c5bdef1023eb1b0e9e0ca37ac1234c2e805b1839f6120e4f32871bb274619` |
| Held out | 35 | 92 | `ea9bb158ee02272e08d94c0be6a5b2f431cb254bd1e742c0445731c457bd20d8` | `367f33dbe11accb11b41779677ac52141043de4fc4a59bf6209c5029ac893be4` |

Splitting is deterministic by SHA-256 of the whole conversation-tree ID, with 80%/10%/10% hash buckets. A tree cannot cross splits. These are internal derived splits, not official benchmark splits.

## 5. Quality-screen results

The actual candidate JSONL files were run through the AURIONS privacy/exact/near-duplicate scanner. All three scans completed without pair-budget overflow or skipped high-frequency bands.

| Split | Privacy flags | Exact duplicate groups | Near-duplicate pairs | Records under 40 words | Screen state |
|---|---:|---:|---:|---:|---|
| Train | 0 | 0 | 4 | 9 | BLOCKED pending review |
| Validation | 0 | 0 | 0 | 1 | BLOCKED pending review |
| Held out | 1 | 0 | 0 | 1 | BLOCKED pending review |

Builder triage of the four train near-duplicate pairs found related but distinct tasks (for example, adjacent questions about the same topic), not obvious verbatim duplicates. They remain review flags; no records were silently removed.

The single held-out phone-like flag is in an answer that refers to a public poison-help helpline. It appears to be an organizational contact number rather than personal data, but it remains flagged until independently verified. Eleven short records are exact-deduplicated but did not receive near-duplicate coverage under the current 40-word threshold.

OASST1 human ratings are useful feedback signals, not factual verification. The dataset does not provide a verified correction or evidence citation for every answer. High-stakes medical, legal, financial and safety answers need separate domain review before any training admission.

## 6. What this source contributes — and does not

It contributes English human-generated instruction/conversation examples and repeated human quality/safety feedback. It excludes synthetic messages and strips user/model identifiers.

It does not establish factual correctness, evidence-grounded corrections, long-term experience/outcome learning, or model capability improvement. It is a modest conversation seed, not a medium-sized general corpus by itself.

## 7. Verification and current state

- OASST staging workflow: **SUCCESS**.
- Candidate split quality-screen workflow steps: **SUCCESS**; reports show the review flags above.
- The source artifact and candidate artifact digests are recorded in `staging-manifest.json`.
- Unit tests cover synthetic exclusion, PII-label filtering, tree-level split isolation, hashed identifiers, and candidate output shape.
- No source authorization, canonical admission, sealed manifest, real-corpus training or model activation has occurred.

**Verdict:** reproducible quarantined source staging is successful. Legal scope review, human review of quality-screen flags, source authorization and dataset admission remain pending.
