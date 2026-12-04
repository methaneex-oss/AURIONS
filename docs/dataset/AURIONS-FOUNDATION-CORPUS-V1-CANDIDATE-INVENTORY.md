# AURIONS Foundation Corpus v1 — Candidate Source Inventory

**Branch:** `impl/experience-continuity`  
**Snapshot:** 2026-12-04  
**Status:** Quarantined candidate inventory only. No source authorization, dataset admission, or real-corpus training.

## 1. Current source coverage

| Source | Training candidate | Validation / held-out material | Main contribution |
|---|---:|---:|---|
| LOC *Thomas Jefferson* | 1 cleaned work; 76,810 words | None yet | Historical English prose and long-form narrative |
| LOC book discovery pilot | 200 metadata-only candidates; no text acquired | None | Candidate pool for author/edition rights screening; 132 catalog lifespan dates present, 68 require authority lookup |
| GSM8K | 7,473 problems; 779,321 question/answer words | 1,319 frozen test problems | Multi-step arithmetic reasoning with worked solutions |
| StrategyQA | 2,044 questions; 68,109 question/decomposition words | 226 frozen dev; 489 unlabeled blind test questions | Multi-hop reasoning and human-written decompositions |
| Wikidata | 25 entities; 806 referenced non-deprecated claims | Not split yet | CC0 structured factual relations and provenance |
| OpenAlex | 100 unique scholarly works; DOI/title/topics/citation/reference metadata | Not split yet | CC0 scholarly knowledge graph metadata; abstracts and author personal fields excluded |
| OpenAssistant OASST1 | 364 human-generated English conversation candidates; 90,462 word-like units | 42 validation; 35 held-out | Human-reviewed instruction/conversation examples with numeric feedback labels; user IDs, model names and synthetic messages excluded |

The natural-language training candidates now total approximately **1,014,702 word-like units** before tokenizer-specific tokenization: LOC 76,810 + GSM8K 779,321 + StrategyQA 68,109 + OASST1 90,462. This excludes Wikidata and OpenAlex structured metadata and all validation/test material. The count is a reproducible word-pattern metric, not a tokenizer token count. OASST1 is still pending human review and source authorization.

## 2. Exact source reports and artifacts

- LOC: [First-source quality report](AURIONS-FOUNDATION-CORPUS-V1-FIRST-SOURCE-QUALITY-REPORT.md)
  - Workflow run [47329550424](https://github.com/methaneex-oss/AURIONS/actions/runs/47329550424), artifact ID `15838237114`.
  - Metadata-only candidate discovery: [LOC candidate discovery report](AURIONS-FOUNDATION-CORPUS-V1-LOC-CANDIDATE-DISCOVERY-REPORT.md).
  - Workflow run [47344523144](https://github.com/methaneex-oss/AURIONS/actions/runs/47344523144), artifact ID `15845744600`; 1,000 records scanned, 200 candidates emitted. No full text acquired.
  - Raw OCR SHA-256: `1493b04e2ceb36fe0091a8ec1d825b0e8f355d602bed154f3322c634c4256d58`.
  - Cleaned text SHA-256: `ea84b499efc8c4be3d6705df7d9702ca3be3b327ca620ede240c9208803da375`.

- GSM8K: [GSM8K quality report](AURIONS-FOUNDATION-CORPUS-V1-GSM8K-QUALITY-REPORT.md)
  - Workflow run [47330258091](https://github.com/methaneex-oss/AURIONS/actions/runs/47330258091), artifact ID `15837818267`.
  - Train SHA-256: `17f347dc51477c50d4efb83959dbb7c56297aba886e5544ee2aaed3024813465`.
  - Test SHA-256: `3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14`.

- Wikidata: [Wikidata quality report](AURIONS-FOUNDATION-CORPUS-V1-WIKIDATA-QUALITY-REPORT.md)
  - Workflow run [47330830276](https://github.com/methaneex-oss/AURIONS/actions/runs/47330830276), artifact ID `15838728131`.
  - Structured JSONL SHA-256: `57282ea1689f3c62e5d55fd5b2b3da7c7e075e85f956787dba8d313a80bb6806`.

- OpenAlex: [OpenAlex quality report](AURIONS-FOUNDATION-CORPUS-V1-OPENALEX-QUALITY-REPORT.md)
  - Workflow run [47332963927](https://github.com/methaneex-oss/AURIONS/actions/runs/47332963927), artifact ID `15840285564`.
  - 100 metadata records; JSONL SHA-256: `1c3fc7ce933f36446d953dd715ecf4cb52cc1eddea2a098ba14587819635c56e`.

- OpenAssistant OASST1: [OASST1 source quality report](AURIONS-FOUNDATION-CORPUS-V1-OASST1-QUALITY-REPORT.md)
  - Pinned revision: `fdf72ae0827c1cda404aff25b6603abec9e3399b`.
  - Workflow run [47348507931](https://github.com/methaneex-oss/AURIONS/actions/runs/47348507931), artifact ID `15849410983`.
  - 10,364 ready trees scanned; 1,086 messages retained; 441 conversation candidates.
  - Candidate counts: 364 train, 42 validation, 35 held-out.
  - Train candidate JSONL SHA-256: `3304b1f3751c3d33a5d83d6603ee6114eca3205bd4d31363db1767fb13e7d497`.
  - Validation candidate JSONL SHA-256: `2d8c5bdef1023eb1b0e9e0ca37ac1234c2e805b1839f6120e4f32871bb274619`.
  - Held-out candidate JSONL SHA-256: `367f33dbe11accb11b41779677ac52141043de4fc4a59bf6209c5029ac893be4`.
  - Privacy/duplicate screen: all splits scan-complete; four near-duplicate train pairs, one phone-like held-out flag, eleven short records; no exact duplicates. All splits remain blocked pending review.
  - Pinned LICENSE SHA-256: `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4`.

- StrategyQA: [StrategyQA quality report](AURIONS-FOUNDATION-CORPUS-V1-STRATEGYQA-QUALITY-REPORT.md)
  - Workflow run [47331921769](https://github.com/methaneex-oss/AURIONS/actions/runs/47331921769), artifact ID `15839784175`.
  - Train JSONL SHA-256: `51ee5e2b4c0882fa5cbcd47e5e46a120ad281289f5644dcd6d00852733846301`.
  - Dev JSONL SHA-256: `4f7ce04603618af32768d5f48ca8a5ba69c708f4beab7394eac00f26903108de`.
  - Blind test JSONL SHA-256: `17b3e142833b5230e360c295d2cc52eed2ccfafe163c6d23b5e8c03779d89870`.

All four artifacts are quarantined workflow outputs with 14-day retention through 2026-12-18. The source URLs, upstream revisions, manifests and checksums are recorded so the acquisition workflows can reproduce them.

## 3. What this inventory does not establish

This is a useful seed, but it is **not yet a medium-sized, training-ready corpus**. The current candidate text volume is small relative to the intended general-purpose foundation objective. Wikidata is a non-random exploratory sample and should not be treated as broad domain coverage. LOC currently has only one book, so it does not yet provide source-disjoint prose splits. GSM8K is primarily arithmetic; StrategyQA adds multi-hop reasoning but has an unlabeled official blind test set.

No real record has passed AURIONS source authorization or the sealed-manifest admission gate. The candidate files are not consumed by `train_admitted_dataset`. No real-corpus training has occurred.

## 4. Next expansion priorities

1. Resolve the 200 LOC metadata candidates through creator-authority and edition/third-party contribution review. Acquire additional books only after item-level rights screening, OCR inspection and source-family deduplication. Build enough distinct works to keep prose train/validation/held-out sources separate.
2. Stage OpenAlex CC0 scholarly metadata without abstracts or personal author fields, then measure topic distribution and provenance.
3. Expand Wikidata using a reproducible, less-skewed sample and verify referenced claims.
4. Add only further reasoning datasets whose exact data licence and third-party content rights are verified; do not accept an upstream code licence as proof that embedded third-party text is covered.
5. Implement full privacy/content screening, cross-source near-duplicate and benchmark-contamination audits, and canonical record conversion.
6. Seal a source-disjoint dataset manifest and run the existing admission gate before any real-corpus training.

The current inventory is a measured starting point, not a completion claim.
