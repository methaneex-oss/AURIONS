# AURIONS Foundation Corpus v1 — First Source Quality Report

**Source item:** Library of Congress LCCN `unk83015035`  
**Title:** *Thomas Jefferson*  
**Creator:** John Torrey Morse (1840–1937)  
**Publication:** 1884  
**Branch:** `impl/experience-continuity`  
**Status:** Acquired to quarantined staging; cleaned derivative produced and fingerprinted. Not source-authorized, not admitted, and not training-authorized.

## 1. Exact source evidence

- LOC item record: https://www.loc.gov/item/unk83015035/
- LOC Selected Digitized Books package: https://data.labs.loc.gov/digitized-books/
- LOC package README: https://data.labs.loc.gov/digitized-books/README.html
- Creator authority record: https://aspace.library.jhu.edu/agents/people/2745
- Nigerian Copyright Act 2022, official Gazette copy: https://www.copyright.gov.ng/CopyrightAct/CopyrightAct2023FinalPublication1.pdf
- Exact LOC OCR URL: https://tile.loc.gov/storage-services/public/gdcmassbookdig/thomasjefferson03mors/thomasjefferson03mors.text.txt

The LOC item response confirmed the requested LCCN, title, creator, date, English language, Selected Digitized Books membership, and a public-domain/free-reuse rights statement. The metadata-only response SHA-256 is:

`b67ae766b064cf5a32deb0dd811b47244a9366bc71eead980db246e140602f18`

The official LOC item page gives Morse as the sole named contributor, with lifespan 1840–1937. Johns Hopkins University Libraries' archival authority record independently identifies John T. Morse, Jr. (John Torrey) as 1840–1937.

## 2. Preliminary rights screen

The LOC item-level rights text states that books in this collection are public domain and free to use and reuse. The Nigerian Copyright Act 2022 section 8 provides copyright by reference to qualifying international agreements. Section 19(1)(a) gives literary works a term of 70 years after the end of the author's death year; section 19(3) uses the last surviving author for joint works.

For the named sole author who died in 1937, the ordinary life-plus-70 term ended on 31 December 2007. The item is therefore a high-confidence candidate for reuse in Nigeria, subject to final legal review of the exact text and any separately authored material. The book's title page and copyright notice identify John T. Morse, Jr.; the LOC record identifies no second author. The appendix note appears as the book author's own editorial clarification, but this has not received independent legal review.

**Rights status:** preliminary screen passed; independent legal review and AURIONS source authorization remain pending. This report is not a legal opinion and does not grant permission on behalf of AURIONS.

## 3. Acquisition evidence

The exact OCR file was downloaded from the metadata-declared LOC resource URL in a GitHub-hosted runner and uploaded as a quarantined workflow artifact.

- Workflow run: https://github.com/methaneex-oss/AURIONS/actions/runs/47329550424
- Artifact name: `aurions-loc-unk83015035-quarantined-source`
- Artifact ID: `15838237114`
- Artifact SHA-256 (ZIP): `32fb77ff881fcbd5bec1f0514fa09747394a3829541891dcb2ebef7063e4196a`
- Artifact retention expiry: 2026-12-18 (re-download/rebuild from the pinned source URL before expiry if needed)

Raw OCR file:
- Bytes: 484,303
- Characters: 479,895
- Words: 81,098
- SHA-256: `1493b04e2ceb36fe0091a8ec1d825b0e8f355d602bed154f3322c634c4256d58`

The acquisition manifest binds the source item, metadata response digest, rights statement digest, exact OCR URL and raw text digest. The staging state explicitly records `dataset_admission=not_admitted` and `training_authorized=false`.

## 4. Deterministic OCR cleanup

Inspection found that the OCR cover/front matter at the start of the file was substantially corrupted. The main prose begins at the exact marker:

`THOMAS JEFFERSON. / CHAPTER I. / YOUTH.`

The back-of-book index was also unsuitable for this prose sample. A source-specific, deterministic transformation therefore:
1. Excludes the first 3,576 characters before the first chapter.
2. Excludes the 23,514-character back-of-book index after its detected heading.
3. Retains the chapter text and appendix.
4. Does not rewrite, paraphrase, spell-correct or silently alter the source prose.

Transformation ID: `loc-thomas-jefferson-1884-clean-v1`

Cleaned derivative:
- Bytes: 456,873
- Characters: 452,805
- Words: 76,810
- SHA-256: `ea84b499efc8c4be3d6705df7d9702ca3be3b327ca620ede240c9208803da375`

## 5. Quality and screening measurements

The cleaned text was divided into 2,000-character windows for a conservative OCR-shape heuristic.

| Measure | Result |
|---|---:|
| Windows evaluated | 227 |
| Minimum alphabetic-token ratio | 0.9375 |
| Median alphabetic-token ratio | 0.9761 |
| Windows below 0.85 | 0 |
| Printable-character ratio | 1.0000 |
| Unicode replacement characters | 0 |
| NUL characters | 0 |
| Other control characters | 0 |
| Email-like patterns | 0 |
| Phone-like patterns | 0 |
| SSN-like patterns | 0 |

The alphabetic-token ratio is a structural heuristic, **not** an OCR accuracy percentage or proof of semantic correctness. The text still contains OCR errors, line-break hyphenation and historical spelling/typography. The front matter was removed because its OCR was poor; the body was not automatically spell-corrected.

The pattern scan is only a preliminary screen. It is not a comprehensive PII, privacy, sensitive-content or safety classifier.

## 6. Content limitations

This is a historical biography and political narrative, not a neutral modern reference work. It contains the author's interpretations and quotations from historical sources. It must not be treated as verified ground truth for historical claims. Historical terminology, racial attitudes, slavery-related material and period political framing require human content review and appropriate labels before any training use.

The source contributes language-rich historical prose. It does not provide verified instruction-following examples, multi-step reasoning solutions, experience/outcome trajectories, or corrective feedback. Those corpus requirements need other independently authorized source families and separately verified derived examples.

## 7. Remaining gates

- Independent legal review of exact item/edition and any separately authored content: **pending**.
- AURIONS source authorization and owner decision record: **not created**.
- Full privacy/sensitive-content scan: **pending**.
- Human OCR/content-quality review: **pending**.
- Historical-bias/context review: **pending**.
- Factual claim verification: **pending**.
- Exact/near-duplicate and source-family checks against the corpus: **pending**.
- Structured record creation under the canonical v1 schema: **not started**.
- Dataset manifest sealing and admission: **not started**.
- Real-corpus training: **not started**.

This is one successfully staged source item, not a populated medium-sized corpus. The raw and cleaned files remain quarantined workflow artifacts; no record has crossed the AURIONS admission boundary.
