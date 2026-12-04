# AURIONS Foundation Corpus v1 — Source Discovery Register

**Snapshot date:** 2026-12-04  
**Scope:** English-first foundation corpus; public sources only under the current fail-closed Builder profile.  
**Status:** Discovery evidence only. No source is approved, acquired, admitted, or used for training by this register.

## 1. Admission rule

A source is not eligible merely because it is free to download, publicly visible, described as open access, or listed by a data portal. Before acquisition for training, the source record must identify the actual rights holder/source, exact item or dataset, version, applicable licence/terms, licence text and digest, intended training purpose, source origin, and the required AURIONS authorization and owner decision. Rights must cover the actual content being ingested, not only a portal, index, API, or metadata layer.

This register distinguishes:
- **Candidate — strong rights signal:** official source documentation states CC0/public-domain or equivalent broad reuse terms, but the exact content scope and AURIONS authorization still need item-level checks.
- **Metadata-only candidate:** source permits reuse of metadata, but that does not authorize the underlying full text, abstract, image, or linked content.
- **Hold / exclude:** material terms, jurisdiction, or rights-holder permission are insufficient or incompatible with the current corpus profile.
- **Not approved:** the only status that matters for training admission is an actual approved source authorization represented in AURIONS governance records and a sealed manifest. Nothing in this discovery register creates that approval.

A CC0/public-domain statement is a strong rights basis for reuse for any purpose, including model training, but it is not a source-specific AURIONS authorization. Where the rights evidence does not clearly cover the exact ingested material, the item remains excluded.

## 2. Candidate register

| Source | Potential corpus role | Official rights evidence | Current disposition | Constraints / next check |
|---|---|---|---|---|
| Wikidata structured data | Factual entities, relations, dates, quantities, provenance-linked knowledge records | Wikidata states that structured data in the main, property and lexeme namespaces is CC0; text in other namespaces is CC BY-SA 4.0. See https://www.wikidata.org/wiki/Wikidata:Licensing | **Candidate — structured data only** | Restrict extraction to structured statements and their qualifiers/references. Exclude wiki prose and other namespaces. Preserve statement rank, qualifiers, references and retrieval timestamp. Apply notability/quality filters; reject deprecated or unsupported claims. Review source-level and item-level provenance before authorization. |
| OpenAlex | Scholarly graph metadata: works, authors, venues, institutions, topics and citation relationships | OpenAlex states its data is CC0 and free to use, store, display and redistribute. See https://help.openalex.org/api/ and https://openalex.org/transparency | **Candidate — metadata only** | Do not assume CC0 on OpenAlex metadata licenses the underlying scholarly work or abstract text. Initially restrict to OpenAlex-authored metadata fields and graph relationships. Validate API/snapshot terms, field provenance, attribution preferences, privacy screening and API/snapshot access limits. |
| NASA Science Data repositories | Scientific measurements, observations and technical datasets; potentially useful for factual and quantitative knowledge | NASA says data from NASA-led missions are CC0 unless a file has a restrictive notice or licence; other data may have separate terms or no usage-rights representation. See https://science.data.nasa.gov/about/license | **Candidate — per-file CC0 only** | Check every file/dataset label and documentation. Exclude third-party data, restrictive notices, unclear rights, personal data and mixed-origin bundles. Preserve mission, instrument, version, units, calibration and provenance. |
| Data.gov / U.S. federal datasets | Government facts, statistics and reference material | Data.gov says most U.S. federal data is free and unrestricted, but each dataset's Access & Use Information must be checked; non-federal data can have different terms. See https://data.gov/privacy-policy/ and https://resources.data.gov/open-licenses/ | **Hold — dataset-specific review** | U.S. federal public-domain status is domestic and must not be assumed to settle foreign rights. Prefer an explicit CC0 or other clearly worldwide grant on the exact dataset. Exclude third-party and non-federal records without an explicit compatible licence. |
| arXiv | Scholarly metadata; potentially selected full text | arXiv says metadata is available under CC0, but its default article licence only grants arXiv a non-exclusive distribution licence and does not give arXiv the right to sublicense article rights to users. See https://info.arxiv.org/help/bulk_data.html | **Metadata-only candidate; full text held** | Use CC0 metadata only. Full text is eligible only after checking the licence of each individual article and confirming that it grants the intended reuse rights. Do not treat arXiv hosting or open access as permission to train on the paper. |
| Project Gutenberg | Literary language and long-form narrative | Project Gutenberg says most items are public domain in the U.S., but non-U.S. users must check local copyright; it disclaims assurance for other countries. Its website terms prohibit automated access to the main site and direct bulk users to mirrors/catalogues. See https://www.gutenberg.org/policy/permission.html and https://www.gutenberg.org/policy/terms_of_use.html | **Hold — not in initial acquisition batch** | The user's operating jurisdiction is outside the U.S.; U.S. public-domain status alone is insufficient. Rights must be checked work-by-work for relevant jurisdictions. Follow official mirror/catalogue guidance; do not scrape the main site. Project Gutenberg trademark conditions must not be confused with rights in the underlying work. |
| OpenStax textbooks | Structured educational explanations and textbook prose | OpenStax states its textbooks use CC BY-NC-SA 4.0, with non-commercial and share-alike conditions. See https://help.openstax.org/s/article/Licensing-information-of-OpenStax-textbooks | **Exclude from current foundation profile** | Non-commercial restriction is incompatible with preserving unrestricted future commercial use; share-alike and adaptation conditions also require a separate compatibility review. Free access is not a substitute for permission. |

## 3. Initial source strategy

The strongest first acquisition candidates are the narrow CC0 data layers from Wikidata and OpenAlex, plus individually labelled CC0 NASA scientific data. They can supply traceable factual and structured knowledge, but they do not by themselves provide the balanced natural-language, instruction, reasoning, experience and correction corpus the project requires.

Do not inflate corpus size by turning raw triples or bibliographic metadata into repetitive templated text. Any derived question/answer or explanation record must be marked as transformed or synthetic-example material, retain exact supporting source references, and pass independent factual verification. Derived examples must not be represented as human-authored or as direct source text.

A separate search is still required for high-quality reasoning/problem material and language-rich content whose rights explicitly cover the intended training use. Do not silently substitute CC BY-NC-SA, default arXiv full text, arbitrary web pages, or unverified public-domain claims.

## 4. Acquisition controls required before the first download

1. Pin the source, dataset/item identifier, version or snapshot, and exact endpoint or mirror.
2. Capture the official licence/terms page and the exact per-item licence/rights field; store a content digest of the captured evidence.
3. Confirm that the licence applies to the exact fields/files to be downloaded and covers the intended model-training use.
4. Check jurisdictional and third-party rights limitations; reject ambiguous, mixed-rights or restricted material.
5. Record source origin, acquisition method, timestamp, source-content digest, licence evidence, and transformation lineage using the canonical MD-16 source-origin contract.
6. Run privacy/sensitive-content screening, quality review, provenance checks and deduplication before source authorization and record approval.
7. Obtain the existing AURIONS owner/source authorization and seal the dataset manifest. Only then can the existing admission gate authorize export and training.

## 5. Explicit exclusions

- Private conversations, personal files, credentials, secrets and non-public user data.
- Any source whose licence or rights-holder permission is unknown, ambiguous, merely implied, or limited to viewing/access.
- Open-access articles whose full-text licence is not individually verified.
- Public portal listings that point to third-party content with separate terms.
- Unlabelled or mixed-origin datasets where rights cannot be separated.
- Spam, low-quality scraped material, unsupported claims, unreviewed generated filler and duplicate/near-duplicate passages.

## 6. Current execution status

- Candidate source discovery: **started**.
- Official rights evidence captured for the candidates above: **yes, at source-policy level only**.
- Item-level licence verification: **not started**.
- Source acquisition: **not started**.
- AURIONS source authorization / owner decision: **not created**.
- PII/sensitive-content screening: **not implemented for source ingestion**.
- Real records admitted: **zero**.
- Real-corpus training: **not started**.

This register is an evidence-backed discovery artifact, not legal advice, a rights clearance, or an authorization to ingest. It must not be used to bypass the existing sealed-manifest admission lifecycle.
