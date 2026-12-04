# AURIONS Foundation Corpus v1 — Privacy and Duplicate Screening

**Code/test revision:** `c88f1ee0f54cb4167078bbd9602a0d62b460263c`  
**Implementation:** `ml/python/aurions_ml/corpus_quality.py`  
**Tests:** `ml/python/tests/test_corpus_quality.py`  
**Verification:** [Owned-model baseline run 47346141797](https://github.com/methaneex-oss/AURIONS/actions/runs/47346141797) — SUCCESS; full Python suite 118 passed, 18 subtests passed.

## Purpose

Provide a deterministic, bounded triage step for canonical corpus records before quality approval and manifest sealing. The scanner reports record IDs, signal categories/counts, duplicate groups and fingerprints; it never writes matched personal or secret values into its report.

## Privacy signal detection

The current pattern layer flags:
- email-like strings;
- US SSN-like strings;
- phone or numeric-identifier-like strings;
- credential assignments such as API key, token, secret or password fields;
- common credential-prefix patterns.

A signal is a review flag, not proof that the text contains a real identifier or credential. False positives are expected, particularly for phone/numeric patterns. The current patterns do not comprehensively detect names, postal addresses, national IDs, bank details, health data, sensitive topics or indirect identifiers. They are not a PII/sensitive-content clearance system.

Any signal places the report in `blocked_pending_review`. The report contains only the record ID and per-category counts; matched values are not emitted.

## Exact duplicate detection

Text is normalized using Unicode NFKC, casefolding and whitespace collapse. SHA-256 of the normalized text groups exact duplicates. Original source bytes and text remain unchanged; the report does not delete or rewrite records.

## Near-duplicate triage

For records with at least 40 word tokens:
- Generate five-word shingles.
- Compute a deterministic 64-bit BLAKE2b-based SimHash.
- Use eight locality-sensitive bands of eight bits to generate candidate pairs.
- Flag candidate pairs whose SimHash Hamming distance is at most 10.

The method is approximate. It can miss near duplicates. Very common bands are skipped above a configurable document-frequency limit; if any are skipped, the scan is marked incomplete. Candidate-pair budget overflow also marks the scan incomplete. Records below 40 tokens receive exact-duplicate checking only and are explicitly listed for separate review; their presence blocks approval.

## Fail-closed behaviour

The report blocks approval when it finds:
- privacy signals;
- exact duplicates;
- near-duplicate candidates;
- missing text;
- records below the near-duplicate minimum length;
- skipped high-frequency bands; or
- candidate-pair budget overflow.

A clean report is labelled `screen_only_not_quality_approval`. It is not a quality score, legal-rights decision, factuality check, source authorization or admission. It must be paired with human content review, benchmark-contamination analysis, canonical record validation and the existing sealed-manifest admission gate.

## Current limits

- The scanner is unit-tested but has **not yet been run over a real canonical corpus**, because canonical conversion and source authorization are not complete.
- Short records under 40 words need a separate near-duplicate strategy or documented human review.
- SimHash/banding is triage, not proof of uniqueness.
- Pattern screening is not comprehensive privacy protection.
- No source is authorized or admitted by this module.

**Status:** implemented and CI-verified as a reusable screening component; not yet integrated into an admitted-corpus build.
