# Blind Fresh Tester Request — Foundation Corpus v1 Source Staging

**Repository:** `methaneex-oss/AURIONS`  
**Branch:** `impl/experience-continuity`  
**Exact code/test revision:** `c88f1ee0f54cb4167078bbd9602a0d62b460263c`  
**Test role:** Blind Fresh Tester. Read-only.

## Blindness requirement

Read current project governance and Blind Fresh Tester rules first. Do not read the Project Builder self-review, prior CI results, source-quality reports or reviewer findings before writing and preserving your own test plan. Inspect the source code and source artifacts independently. Keep your initial plan/evidence separate before comparing against any Builder documentation.

This is behavioral verification of the source-staging slice. It does not authorize source ingestion beyond the pinned workflows, dataset admission, real-corpus training, model activation or merge.

## Required fresh-run checks

1. Check out exact revision `597b1fdb78c47c74b687d3ae57a03cf93c05281c`.
2. Run the Python source-staging unit suite from a clean environment and record exact commands, versions and counts.
3. Run all five source-staging workflows from scratch using their pinned upstream sources:
   - LOC item inspection/acquisition.
   - GSM8K pinned repository checkout.
   - Wikidata CC0 structured-data query.
   - StrategyQA pinned repository and official archive test-member extraction.
   - OpenAlex unauthenticated API metadata sample and pinned CC0 licence file.
4. Independently inspect produced artifacts:
   - verify every recorded SHA-256;
   - confirm the LOC text is the exact selected OCR item and cleanup did not remove substantive text;
   - confirm GSM8K train/test boundaries and all arithmetic annotations;
   - confirm Wikidata contains only referenced non-deprecated structured claims and no wiki prose;
   - confirm StrategyQA output contains only the four allowed fields, the Wikipedia paragraph corpus is absent, duplicates are handled, and official test answers remain null;
   - confirm OpenAlex output contains no abstracts, author names, ORCIDs, affiliations, full-text URLs or MAG snapshot data.
   - LOC metadata discovery: verify the 200-record output digest, 132 catalog lifespan entries, 68 unresolved author identities, and that no OCR/full text or authorization is present.
5. Re-run applicable C++ Core tests and the owned-model baseline. Do not treat the synthetic smoke checkpoint as real-corpus training.
6. Test negative paths: malformed source rows, duplicate keys/IDs, split overlap, non-multi-step StrategyQA records, conflicting duplicates, missing licence evidence, invalid source pins and unexpected API fields. Also test privacy-pattern value non-disclosure, exact/near duplicate detection, short-record blocking, skipped common bands and candidate-pair budget overflow.

## Evidence anchors

The workflows are dispatchable on `impl/experience-continuity`:
- LOC: https://github.com/methaneex-oss/AURIONS/actions/workflows/loc-source-staging.yml
- GSM8K: https://github.com/methaneex-oss/AURIONS/actions/workflows/gsm8k-source-staging.yml
- Wikidata: https://github.com/methaneex-oss/AURIONS/actions/workflows/wikidata-source-staging.yml
- StrategyQA: https://github.com/methaneex-oss/AURIONS/actions/workflows/strategyqa-source-staging.yml
- OpenAlex: https://github.com/methaneex-oss/AURIONS/actions/workflows/openalex-source-staging.yml

## Deliverable

Create a separate report under `docs/reviews/` with:
- exact revision and environment;
- blind test plan preserved before consulting Builder material;
- exact commands and source workflow run IDs;
- raw test output and artifact hash verification;
- positive and negative behavioral test results;
- failures, reproduction steps and limitations;
- verdict: PASS / PASS WITH NON-BLOCKING RESIDUALS / PARTIAL / FAIL.

Do not modify source code, change data policy, create source authorizations, admit data, train on the corpus, activate models or merge/rebase the branch.
