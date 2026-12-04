# LOC Book Candidate Discovery — Foundation Corpus v1

**Date:** 2026-12-04  
**Branch:** `impl/experience-continuity`  
**Workflow:** [47344523144](https://github.com/methaneex-oss/AURIONS/actions/runs/47344523144)  
**Artifact:** `aurions-loc-book-candidates`, ID `15845744600`  
**Code revision:** `0ca0f2ceeb493a02eebf08248df90a5b699e16e3`  
**State:** Metadata-only discovery; all candidates remain quarantined and unapproved.

## Results

The official LOC Selected Digitized Books metadata sample was scanned: **1,000 records**. A deterministic filter produced **200 English-language, single-catalog-contributor, pre-1956 candidate records** with a metadata-declared OCR text URL. The LOC collection README was captured and hashed as rights-scope evidence.

| Check | Count |
|---|---:|
| Metadata records scanned | 1,000 |
| Candidate records emitted | 200 |
| Candidates with creator lifespan dates in catalog metadata and death year at or before 1955 | 132 |
| Candidates requiring creator authority/lifespan lookup | 68 |
| Rejected: non-single creator | 260 |
| Rejected: known author death after 1955 | 20 |
| Rejected: not English | 55 |
| Rejected: no declared text file | 10 |
| Rejected: publication after 1955 | 4 |

The 132 are still **catalog-derived candidate evidence**, not independently authority-verified author records. The other 68 remain unresolved and must not be acquired until their author identity/lifespan is verified. The output is sorted deterministically by publication year, known death year (unknown last), and item identifier. It is not a random or representative sample.

## Integrity evidence

- Metadata source SHA-256: `8db583e5d1e57f0f4ed3ce37979d98a9cb287a176d31d41fa03e148574d2b861`
- Collection manifest SHA-256: `dd72e2dc6f65139267245c172a115fabf2c0eeec032e9bdaac80380ad8c1a57b`
- Collection README SHA-256: `6539f26b42b7c6f1c6e15321986a177f7281dac84813a65010cf9ad68eb7aabf`
- Candidate JSONL SHA-256: `8f28e2f0bce6e87e97323e17f909b738612913a1d8fa869d3d1786ba768c23b0`
- Candidate JSONL: 200 records, 153,949 bytes.
- Downloaded artifact ZIP SHA-256: `f3e50082fa86d6405ff4fbf2d652f1f41554e76a05fbd58f2a02f2800aa4c652`

The downloaded ZIP was independently inspected in the Builder environment. Its three files were `discovery-manifest.json`, `loc-book-candidates.jsonl`, and the captured collection README. The JSONL contains 200 parseable records. The manifest's candidate digest matches the extracted JSONL bytes.

## Rights and content limitations

The LOC collection README says the collection is public domain and free to use and reuse. This is collection-level evidence, not a substitute for item-level examination. The metadata filter excludes known authors whose recorded death year is after 1955, using a conservative Nigeria life-plus-70 screening cutoff. It does not independently establish that a catalog creator string identifies the original author, nor that every edition has no separately authored introduction, translation, illustrations, editorial additions or other third-party contributions.

No OCR or full text was downloaded by this discovery workflow. It did not create AURIONS source authorizations, canonical dataset records, sealed manifests, admission records or training inputs. The candidates are not approved for training.

## Next actions

1. Resolve author identity and lifespan for the 68 unknown-lifespan candidates, and independently verify the 132 catalog lifespan entries.
2. Select a small, diverse subset of known-author items for item/edition and third-party contribution review.
3. Human-review the exact item page, title page, edition and OCR quality before any text acquisition.
4. Obtain the required source authorization through the existing AURIONS governance and admission process.
5. Only then acquire a bounded sample and run privacy, OCR, content-quality and cross-source duplication checks.

**Result:** metadata discovery succeeded. Legal clearance, acquisition authorization, canonical conversion, dataset admission and real-corpus training remain pending.
