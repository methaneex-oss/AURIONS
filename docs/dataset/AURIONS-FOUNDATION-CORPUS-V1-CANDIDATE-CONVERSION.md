# Foundation Corpus v1 — Candidate Conversion and Admission Binding

**Code/test revision:** `9e42d60e8d393cc9194aedd4619e5fa56e7dbbb1`  
**Implementation:** `candidate_corpus.py`, `candidate_record_binding.py`, `oasst_source_staging.py`.

## 1. Two distinct record states

The pipeline now distinguishes:

1. **Unadmitted candidate record** — source-specific transformation output containing record content, source reference, source-content digest, language, record type, task/context/answer/reasoning/feedback fields, and a proposed split. Candidate quality defaults to `pending`. It is not canonical admitted training data.
2. **Canonical record bound to an AdmissionResult** — the candidate is matched to exactly one source identity and content digest in an existing `AdmissionResult`. The binder copies the exact source artifact reference, source-origin object, licence digest, source authorization ID/digest, owner approval decision reference and transformation lineage. The canonical record is then validated against the v1 record schema.

The binder does not create source authorization, owner approval, an AdmissionResult, a manifest, a seal or a training artifact. It must be given the actual result returned by the existing `admit_dataset` path.

## 2. Source adapters

`candidate_corpus.py` provides deterministic adapters for:
- GSM8K: question, worked solution and parsed `####` final answer.
- StrategyQA: question, boolean answer and multi-step decomposition; unlabeled blind test examples retain no invented answer.
- Wikidata: English entity label/description and serialized referenced structured claims.
- OpenAlex: title, year, topic, source and citation/reference metadata only; no abstracts or author personal fields.
- LOC: exact source text with the item identifier and source digest.

OASST1 has a dedicated tree-aware adapter because it must filter nested conversation paths, preserve human rating signals and strip contributor identifiers.

## 3. Source identity and split boundaries

Each candidate records the exact source reference and SHA-256 digest of the filtered source artifact from which it was derived. The candidate JSONL is a separate derivative artifact. Source-origin and transformation lineage are attached only from the admitted source record.

Official split files remain separate where supplied. OASST1 uses deterministic whole-tree 80/10/10 partitions; no conversation tree crosses splits. A later dataset build must still run cross-source contamination and near-duplicate checks.

## 4. Quality state and admission

The candidate writer strictly validates fields, IDs, hashes, language, split and quality metadata. The candidate binder defaults quality to pending. A candidate marked approved must include a review reference. The existing admitted exporter still rejects non-approved quality and validates source identity/digest and split separation.

The candidate conversion layer is therefore a preparation bridge, not an admission bypass. No current candidate source has been bound to a real AdmissionResult, and no real corpus has been admitted.

## 5. Verification

The owned-model baseline at the exact code/test revision passed:
- Python suite: 136 passed, 18 subtests passed.
- Provider runtime: 19 passed, 18 subtests passed.
- C++ Core matrix: 13/13 CTest tests passed across GCC, Clang and sanitizer configurations.

The candidate adapter tests cover deterministic source conversion, unlabelled StrategyQA test handling, OASST identifier exclusion, candidate JSONL digest stability, duplicate IDs, exact source binding, provenance copying and fail-closed source/split mismatch.

**Status:** candidate conversion and provenance-binding infrastructure implemented and CI-verified. Actual source authorization, canonical dataset admission and real-corpus training remain pending.
