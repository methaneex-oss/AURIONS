# AURIONS Foundation Corpus v1 — Source Staging Checkpoint

**Date:** 2026-12-04  
**Branch:** `impl/experience-continuity`  
**Code/test revision:** `597b1fdb78c47c74b687d3ae57a03cf93c05281c`  
**Latest documentation/review-request commit:** `1e2e685036961a6687c16ac50af82383b4e0cc63`  
**Role:** Project Builder checkpoint. Not Independent Reviewer clearance, Blind Fresh Tester verdict, source authorization, dataset admission, training authorization, or Project Director acceptance.

## 1. Bounded objective completed

The Builder implemented and CI-verified reproducible staging for five candidate source families, using the existing AURIONS dataset record and admission infrastructure as the eventual authority. All source outputs remain quarantined.

1. Library of Congress — one historical OCR book.
2. GSM8K — arithmetic reasoning.
3. Wikidata — CC0 structured factual data.
4. StrategyQA — field-restricted multi-hop reasoning.
5. OpenAlex — CC0 scholarly metadata only.

The work does not create source authorization records, sealed dataset manifests, admitted records, or training artifacts.

## 2. Source inventory

| Source | Staged training candidate | Frozen evaluation material | Key limits |
|---|---:|---:|---|
| LOC *Thomas Jefferson* (1884) | 76,810 cleaned words | None yet | One book only; item/author rights screen documented, independent legal review pending |
| GSM8K | 7,473 problems; 779,321 question/answer words | 1,319 test problems | 27,998 arithmetic annotations pass internal consistency checks; source reports ~1.7% residual disagreement/ambiguity |
| Wikidata | 25 entities; 806 referenced non-deprecated claims | Not split | CC0 structured data only; no prose; non-random, visibly skewed pilot |
| StrategyQA | 2,044 questions; 68,109 question/decomposition words | 226 frozen dev; 489 unlabeled blind test questions | Wikipedia-derived fields excluded; conflicting duplicate group excluded; test has no gold labels |
| OpenAlex | 100 scholarly metadata records | Not split | CC0 API metadata only; no abstracts, author personal fields or full-text URLs; top-cited non-random pilot |

The three natural-language training candidates total approximately **924,240 word-like units** before tokenizer-specific tokenization (LOC 76,810 + GSM8K 779,321 + StrategyQA 68,109). This is a reproducible word-pattern count, not a model-token count. It excludes structured metadata and evaluation splits.

**Important:** this is a measured seed, not a medium-sized general-purpose corpus. Additional rights-cleared language sources and broader knowledge/reasoning material are required before the user's medium-sized objective is met.

Detailed inventory: [Candidate source inventory](../dataset/AURIONS-FOUNDATION-CORPUS-V1-CANDIDATE-INVENTORY.md).

## 3. Source reports and workflow evidence

- LOC: [quality report](../dataset/AURIONS-FOUNDATION-CORPUS-V1-FIRST-SOURCE-QUALITY-REPORT.md), [workflow 47329550424](https://github.com/methaneex-oss/AURIONS/actions/runs/47329550424), artifact `15838237114`.
- GSM8K: [quality report](../dataset/AURIONS-FOUNDATION-CORPUS-V1-GSM8K-QUALITY-REPORT.md), [workflow 47330258091](https://github.com/methaneex-oss/AURIONS/actions/runs/47330258091), artifact `15837818267`.
- Wikidata: [quality report](../dataset/AURIONS-FOUNDATION-CORPUS-V1-WIKIDATA-QUALITY-REPORT.md), [workflow 47330830276](https://github.com/methaneex-oss/AURIONS/actions/runs/47330830276), artifact `15838728131`.
- StrategyQA: [quality report](../dataset/AURIONS-FOUNDATION-CORPUS-V1-STRATEGYQA-QUALITY-REPORT.md), [workflow 47331921769](https://github.com/methaneex-oss/AURIONS/actions/runs/47331921769), artifact `15839784175`.
- OpenAlex: [quality report](../dataset/AURIONS-FOUNDATION-CORPUS-V1-OPENALEX-QUALITY-REPORT.md), [workflow 47332963927](https://github.com/methaneex-oss/AURIONS/actions/runs/47332963927), artifact `15840285564`.

All five staging workflows succeeded. Artifacts have 14-day retention through 2026-12-18. Source pins, rights evidence, hashes and reproduction workflows are documented.

## 4. Verification

- Owned-model baseline [run 47332983564](https://github.com/methaneex-oss/AURIONS/actions/runs/47332983564), exact code/test head `597b1fdb78c47c74b687d3ae57a03cf93c05281c`: **SUCCESS**.
- Full Python suite: **107 passed, 18 subtests passed**.
- Provider runtime: **19 passed, 18 subtests passed**.
- C++ Core matrix [run 47333150936](https://github.com/methaneex-oss/AURIONS/actions/runs/47333150936): **SUCCESS** across GCC/Ubuntu 24.04, GCC/Ubuntu 22.04, GCC/ASan+UBSan/Ubuntu 24.04 and Clang/Ubuntu 24.04; CTest **13/13 passed**.
- Existing synthetic-only training smoke and local inference passed in the owned-model workflow. That is not real-corpus training; the resulting checkpoint remains quarantined and non-activatable.

No local/Android/Termux validation is claimed.

## 5. Builder self-review

Completed and recorded in [Project Builder self-review](AURIONS-FOUNDATION-CORPUS-V1-SOURCE-STAGING-PROJECT-BUILDER-SELF-REVIEW.md).

Key self-review residuals:
- Independent rights review remains pending for all five source families.
- The LOC email/phone/SSN pattern scan is preliminary, not a full PII/sensitive-content scanner.
- OCR quality and historical-content review are incomplete.
- GSM8K arithmetic consistency does not prove natural-language answer correctness.
- Wikidata and OpenAlex samples are non-random and not representative.
- StrategyQA test is unlabeled and can support only blind qualitative evaluation.
- Cross-source near-duplicate and benchmark-contamination audit is not implemented.
- Canonical record conversion, source-disjoint split assembly, manifest sealing and admission are not implemented.
- No real-corpus training or task-level capability improvement has been demonstrated.

## 6. Independent review and blind testing

New requests created:
- Independent Reviewer: [issue #46](https://github.com/methaneex-oss/AURIONS/issues/46)
- Blind Fresh Tester: [issue #47](https://github.com/methaneex-oss/AURIONS/issues/47)

Task-specific requests:
- [Independent review request](AURIONS-FOUNDATION-CORPUS-V1-SOURCE-STAGING-INDEPENDENT-REVIEW-REQUEST.md)
- [Blind fresh test request](AURIONS-FOUNDATION-CORPUS-V1-SOURCE-STAGING-BLIND-TEST-REQUEST.md)

The earlier infrastructure requests #44 and #45 remain separate and pending. No independent verdict has been received for this source-staging slice.

## 7. Current status and next bounded work

- Source discovery and quarantined acquisition: **IMPLEMENTED / CI-VERIFIED** for the five pilots.
- Independent source-rights and quality review: **PENDING**.
- Blind fresh testing: **PENDING**.
- Owner/source authorization: **NOT CREATED**.
- Canonical candidate record conversion: **NOT STARTED**.
- Full PII/quality/near-duplicate/contamination controls: **INCOMPLETE**.
- Dataset manifest sealing and admission: **NOT STARTED**.
- Real-corpus training: **NOT STARTED**.

Next Builder work after this checkpoint: expand the LOC language source using a batch of independently screened authors/editions, improve the OpenAlex/Wikidata sample coverage, implement cross-source duplicate and privacy screening, and build the canonical record conversion/manifest path. Do not bypass the existing sealed-manifest admission gate. Keep all current artifacts quarantined until rights review and owner authorization are complete.
