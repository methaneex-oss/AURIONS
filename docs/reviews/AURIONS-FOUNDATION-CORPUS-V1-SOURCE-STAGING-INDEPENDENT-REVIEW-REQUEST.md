# Independent Reviewer Request — Foundation Corpus v1 Source Staging

**Repository:** `methaneex-oss/AURIONS`  
**Branch:** `impl/experience-continuity`  
**Exact code/test revision:** `9e42d60e8d393cc9194aedd4619e5fa56e7dbbb1`  
**Base dataset-infrastructure revision:** `9009d612dd8b227247a32e7ddb6932f16e138d91`  
**Review role:** Independent Reviewer. Read-only.

## Independence requirement

Read the current project governance and Independent Reviewer rules first. Preserve an independent understanding, review plan and initial findings before reading the Project Builder self-review or the source-quality reports. Do not rely on the Builder's conclusions. Review the actual code, exact upstream data, licences, workflow artifacts and evidence.

This is a source-staging and candidate-quality review. It is not Project Director acceptance, source authorization, dataset admission, training authorization, model activation or permission to merge.

## Review scope

Review the exact diff from `9009d612dd8b227247a32e7ddb6932f16e138d91` to `597b1fdb78c47c74b687d3ae57a03cf93c05281c`, plus the associated source reports and staging workflows.

Source tools:
- `ml/python/aurions_ml/loc_source_inspection.py`
- `ml/python/aurions_ml/loc_source_acquisition.py`
- `ml/python/aurions_ml/gsm8k_source_staging.py`
- `ml/python/aurions_ml/wikidata_source_staging.py`
- `ml/python/aurions_ml/strategyqa_source_staging.py`
- `ml/python/aurions_ml/openalex_source_staging.py`

Inspect corresponding workflows and tests under `.github/workflows/` and `ml/python/tests/`.

## Required independent checks

1. **Rights/provenance**
   - LOC: exact item, collection rights, creator identity/lifespan, edition and Nigerian life-plus-70 screening assumptions.
   - GSM8K: MIT licence coverage for the exact dataset content, not merely repository code.
   - Wikidata: CC0 scope limited to structured data; no wiki prose or external content.
   - StrategyQA: MIT coverage for retained question/answer/decomposition fields; confirm Wikipedia-derived fields and paragraph corpus are excluded; confirm official test set is unlabeled.
   - OpenAlex: pinned CC0 API-data licence and explicit exclusion of the ODC-BY MAG Format snapshot; verify no abstracts/authors/full-text URLs are retained and no paid API key was used.
2. **Data integrity and quality**
   - Verify source revisions, file hashes, manifest hashes and artifact outputs.
   - Recheck GSM8K split isolation and the arithmetic annotation verifier; assess what it does and does not prove.
   - Recheck Wikidata referenced-claim filtering and non-random sampling bias.
   - Recheck StrategyQA multi-step filtering, exact/conflicting duplicate handling and train/dev/test boundaries.
   - Recheck LOC OCR cleanup and the limitations of heuristic OCR/PII metrics.
   - Assess whether the OpenAlex top-cited sample is fit only for a metadata graph, not general natural-language pretraining.
3. **Security and governance**
   - Confirm no private conversations, personal files, credentials or secrets are ingested.
   - Inspect `corpus_quality.py`: verify reports never contain matched privacy/secret values; verify exact duplicate grouping, SimHash bands, short-record blocking, skipped-band incompleteness and pair-budget fail-closed behaviour. Confirm the scanner is not represented as comprehensive PII clearance.
   - Independently inspect OASST1 licence scope, pinned files, message filters, omission of user/model identifiers, tree-disjoint split integrity, label thresholds, and whether 441 candidates/quality-screen flags are accurately reported. Verify the dataset's human ratings are not misrepresented as factual corrections.
   - Confirm all outputs remain quarantined and no source authorization, sealed manifest, admission or training bypass is created.
   - Identify any licence incompatibility, provenance gaps, leakage, privacy issue, brittle assumptions or false completion claim.
4. **Architecture**
   - Confirm the work reuses existing AURIONS schema/admission boundaries and does not create a parallel training authority.
   - Identify the exact missing bridge from source staging to canonical records and the existing sealed-manifest admission flow.

## Evidence anchors

- LOC workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47329550424
- GSM8K workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47330258091
- Wikidata workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47330830276
- StrategyQA workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47331921769
- OpenAlex workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47332963927
- LOC metadata discovery workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47344523144
- LOC candidate discovery report: `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1-LOC-CANDIDATE-DISCOVERY-REPORT.md`
- Quality screening method: `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1-QUALITY-SCREENING.md`
- OASST1 source report: `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1-OASST1-QUALITY-REPORT.md`
- OASST1 workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47348507931
- Owned-model baseline: https://github.com/methaneex-oss/AURIONS/actions/runs/47348507887
- C++ Core matrix: https://github.com/methaneex-oss/AURIONS/actions/runs/47348507919
- Owned-model baseline: https://github.com/methaneex-oss/AURIONS/actions/runs/47332983564
- C++ Core matrix: https://github.com/methaneex-oss/AURIONS/actions/runs/47333150936

Source-specific quality reports are under `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1-*-QUALITY-REPORT.md`. The candidate inventory is `docs/dataset/AURIONS-FOUNDATION-CORPUS-V1-CANDIDATE-INVENTORY.md`.

## Deliverable

Create a separate read-only report under `docs/reviews/` containing:
- exact base/head and changed-file inventory;
- independent review method and evidence;
- findings with severity, exact paths/lines and reproduction steps;
- source-specific rights/provenance verdicts and caveats;
- data quality, privacy, contamination and split findings;
- a clear verdict: CLEAR / CLEAR WITH NON-BLOCKING RESIDUALS / PARTIALLY CLEAR / NOT CLEAR;
- explicit limitations and required corrections.

Do not edit source code, create owner approvals, authorize any source, admit any dataset, train a real corpus, activate a model or merge/rebase the branch.
