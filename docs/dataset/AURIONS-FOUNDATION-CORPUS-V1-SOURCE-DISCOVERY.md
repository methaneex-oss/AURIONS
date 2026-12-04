# AURIONS Foundation Corpus v1 — Source Discovery Register

**Snapshot date:** 2026-12-04  
**Scope:** English-first foundation corpus; public sources only under the current fail-closed Builder profile.  
**Status:** One LOC text item, GSM8K train/test splits, a 25-entity Wikidata sample, field-restricted StrategyQA train/dev/official-test questions, and 100 OpenAlex metadata records have been acquired to quarantined staging. None is source-authorized, admitted, or used for training.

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
| Wikidata structured data | Factual entities, relations, dates, quantities, provenance-linked knowledge records | Wikidata states that structured data in the main, property, lexeme and EntitySchema namespaces is CC0; text in other namespaces is CC BY-SA 4.0. See https://www.wikidata.org/wiki/Wikidata:Licensing | **25-entity pilot staged; candidate only** | The pilot retained 806 referenced, non-deprecated statements and English labels/descriptions; it excludes human entities and wiki prose. The initial endpoint sample is non-random and media/government-skewed, so it is not representative. Expand and stratify before treating it as general-domain coverage. Verify references and conflicting claims; preserve statement rank, qualifiers, references and retrieval timestamp. See the [Wikidata quality report](AURIONS-FOUNDATION-CORPUS-V1-WIKIDATA-QUALITY-REPORT.md). |
| OpenAlex | Scholarly graph metadata: works, authors, venues, institutions, topics and citation relationships | OpenAlex states its data is CC0 and free to use, store, display and redistribute. See https://help.openalex.org/api/ and https://openalex.org/transparency | **Candidate — metadata only** | Do not assume CC0 on OpenAlex metadata licenses the underlying scholarly work or abstract text. Initially restrict to OpenAlex-authored metadata fields and graph relationships. Validate API/snapshot terms, field provenance, attribution preferences, privacy screening and API/snapshot access limits. |
| NASA Science Data repositories | Scientific measurements, observations and technical datasets; potentially useful for factual and quantitative knowledge | NASA says data from NASA-led missions are CC0 unless a file has a restrictive notice or licence; other data may have separate terms or no usage-rights representation. See https://science.data.nasa.gov/about/license | **Candidate — per-file CC0 only** | Check every file/dataset label and documentation. Exclude third-party data, restrictive notices, unclear rights, personal data and mixed-origin bundles. Preserve mission, instrument, version, units, calibration and provenance. |
| Data.gov / U.S. federal datasets | Government facts, statistics and reference material | Data.gov says most U.S. federal data is free and unrestricted, but each dataset's Access & Use Information must be checked; non-federal data can have different terms. See https://data.gov/privacy-policy/ and https://resources.data.gov/open-licenses/ | **Hold — dataset-specific review** | U.S. federal public-domain status is domestic and must not be assumed to settle foreign rights. Prefer an explicit CC0 or other clearly worldwide grant on the exact dataset. Exclude third-party and non-federal records without an explicit compatible licence. |
| arXiv | Scholarly metadata; potentially selected full text | arXiv says metadata is available under CC0, but its default article licence only grants arXiv a non-exclusive distribution licence and does not give arXiv the right to sublicense article rights to users. See https://info.arxiv.org/help/bulk_data.html | **Metadata-only candidate; full text held** | Use CC0 metadata only. Full text is eligible only after checking the licence of each individual article and confirming that it grants the intended reuse rights. Do not treat arXiv hosting or open access as permission to train on the paper. |
| Library of Congress Selected Digitized Books | Long-form English prose, fiction and non-fiction across multiple subjects | The official dataset page and README state that the books in this collection are public domain and free to use and reuse. See https://data.labs.loc.gov/digitized-books/ and https://data.labs.loc.gov/digitized-books/README.html | **Conditional candidate — item-level Nigeria rights screen required** | For known authors, verify identity and death year; under Nigeria Copyright Act 2022 section 19(1)(a), literary-work term is 70 years after the end of the author's death year, and section 19(3) uses the last surviving author for joint works. The 2026 screen is ordinarily death year 1955 or earlier, subject to exact facts. Exclude uncertain authors, later surviving joint authors, later translations/editions, third-party inserts and unclear rights advisories. Audit OCR quality and preserve item/file IDs and checksums. |
| OpenAI GSM8K | Human-written multi-step arithmetic reasoning problems with worked solutions and answer evidence | Upstream repository includes an MIT License; the dataset card also identifies MIT. See https://github.com/openai/grade-school-math/blob/3101c7d5072418e28b9008a6636bde82a006892c/LICENSE and https://huggingface.co/datasets/openai/gsm8k | **Strong candidate — stage train split; freeze test split** | Upstream README describes 8.5K human-written problems (7.5K train, 1K test), generally requiring 2–8 steps. Pin upstream commit `3101c7d5072418e28b9008a6636bde82a006892c`; preserve MIT notice. Do not train on test split. Independently re-solve/verify answers, inspect the 1.7% residual disagreement reported in the dataset card/paper, detect duplicate/near-duplicate benchmark items, and retain source split lineage. MIT is broad and permissive but does not literally mention model training; treat as a candidate pending exact content-rights review, not an automatic authorization. |
| StrategyQA (question, answer and decomposition fields only) | Implicit multi-hop reasoning questions with decompositions and binary answers | Official repository has MIT License; research papers also identify StrategyQA as MIT. See https://github.com/eladsegal/strategyqa/blob/1ba1e97452e189569357876f2854b01357ffbe37/LICENSE and https://allenai.org/data/strategyqa | **Field-restricted train/dev/test staged; rights review pending** | The repo data also contains `facts`, `term`, `description` and evidence fields that may derive from Wikipedia. Only `qid`, `question`, `answer` and crowdworker `decomposition` are retained; `facts`, `term`, `description`, `evidence` and the separate Wikipedia corpus are excluded. Pin commit `1ba1e97452e189569357876f2854b01357ffbe37`. Staged: 2,044 train, 226 frozen dev, 489 unique official test questions (unlabeled, blind-only); 20 train/dev records and one duplicate test record excluded. Paper reports 2,780 verified questions from 2,835 candidates, with 55 rejected as incorrect; audit split provenance, question/decomposition quality, and benchmark contamination. MIT coverage of the question/annotation fields still requires independent review. See the [StrategyQA quality report](AURIONS-FOUNDATION-CORPUS-V1-STRATEGYQA-QUALITY-REPORT.md). |
| Project Gutenberg | Literary language and long-form narrative | Project Gutenberg says most items are public domain in the U.S., but non-U.S. users must check local copyright; it disclaims assurance for other countries. Its website terms prohibit automated access to the main site and direct bulk users to mirrors/catalogues. See https://www.gutenberg.org/policy/permission.html and https://www.gutenberg.org/policy/terms_of_use.html | **Hold — not in initial acquisition batch** | The user's operating jurisdiction is outside the U.S.; U.S. public-domain status alone is insufficient. Rights must be checked work-by-work for relevant jurisdictions. Follow official mirror/catalogue guidance; do not scrape the main site. Project Gutenberg trademark conditions must not be confused with rights in the underlying work. |
| OpenStax textbooks | Structured educational explanations and textbook prose | OpenStax states its textbooks use CC BY-NC-SA 4.0, with non-commercial and share-alike conditions. See https://help.openstax.org/s/article/Licensing-information-of-OpenStax-textbooks | **Exclude from current foundation profile** | Non-commercial restriction is incompatible with preserving unrestricted future commercial use; share-alike and adaptation conditions also require a separate compatibility review. Free access is not a substitute for permission. |

## 3. Initial source strategy

The first language-rich source (one LOC historical biography), reasoning sources (GSM8K and StrategyQA), and structured-knowledge pilots (Wikidata and OpenAlex) are now staged as quarantined artifacts. GSM8K test, StrategyQA dev and StrategyQA blind test are frozen and excluded from training. Individually labelled CC0 NASA scientific data remains a candidate for further scientific coverage. These sources do not yet provide the full instruction, experience and correction corpus required.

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


## 7. Language-rich corpus candidates and jurisdictional checks

### Library of Congress — Selected Digitized Books

**Status: conditional candidate; item-level rights and OCR quality screening required.**

The Library of Congress Selected Digitized Books package provides 84,058 OCR full-text files associated with 90,414 book records, with a 1,000-item sample and machine-readable metadata/manifest. The official package states that the books in this collection are public domain and free to use and reuse. It covers fiction and non-fiction across subjects including history, travel, sports, cooking, agriculture, children's literature, philosophy, government publications and poetry. Official dataset page and README:
- https://data.labs.loc.gov/digitized-books/
- https://data.labs.loc.gov/digitized-books/README.html

The collection-level rights statement is useful evidence, but it does not alone settle the rights position for every work in Nigeria. Under Nigeria's Copyright Act 2022:
- Section 8 provides copyright by reference to international agreements for qualifying works and countries.
- Section 19(1)(a) sets the term for literary works at 70 years after the end of the year in which the author dies; joint works use the last surviving author under section 19(3).
- The official Act is published by the Nigerian Copyright Commission: https://www.copyright.gov.ng/CopyrightAct/CopyrightAct2023FinalPublication1.pdf

For a 2026 acquisition, a known individual author who died in 1955 or earlier will ordinarily have passed the section 19(1)(a) term in Nigeria, subject to the exact work, authorship, publication, treaty and other-rights facts. This is a screening rule, not a legal conclusion for every record. Unknown authors, pseudonymous/anonymous works, joint works with a later surviving author, later translations, modern editorial contributions, separately protected illustrations, third-party inserts and unclear rights advisories must be held out. Do not infer author death year from publication year.

The dataset metadata includes item-level contributors, creators, dates, languages, rights advisory and access fields, but may not provide reliable author death dates. A candidate pipeline must resolve authors to authoritative biographical evidence and retain the exact evidence; ambiguous identity matches must be rejected. The package is OCR-derived, so page-level OCR quality and text corruption must also be measured before inclusion. Preserve Library of Congress item identifiers, file manifest identifiers, source URLs and checksums.

### Harvard Library Public Domain Corpus

**Status: conditional hold; explicit LLM-training use case but restricted access/use.**

Harvard describes a corpus of approximately one million digitized public-domain books, including machine-readable text, and explicitly identifies LLM training as a possible use. However, access is by request and limited to nonprofit, educational and research uses under binding terms presented to requestors. The metadata is separately CC0. Official page: https://library.harvard.edu/services-tools/harvard-library-public-domain-corpus

This is not currently cleared for AURIONS. Before any request or acquisition, the project purpose must fit the corpus's permitted use category and the actual binding terms must be reviewed. Harvard's broader public-domain policy also warns that a work public domain in the U.S. may remain protected in other countries; item-level foreign-rights assessment remains necessary:
https://library.harvard.edu/about/policies/policy-access-digital-reproductions-works-public-domain

Do not treat the corpus's explicit LLM-training use case as permission to disregard its non-profit/educational/research limitation or jurisdictional caveats.

## 8. Updated source strategy

The Library of Congress package is the strongest currently identified public, language-rich candidate for a small first text batch. One item has now passed a preliminary item-level screen and been acquired to quarantined staging; it is not source-authorized or admitted. See [the first-source quality report](AURIONS-FOUNDATION-CORPUS-V1-FIRST-SOURCE-QUALITY-REPORT.md). Harvard's corpus may provide a broader research-only option if its request terms fit the project. Wikidata and OpenAlex remain structured factual/metadata candidates; NASA remains a per-file scientific-data candidate.

The first corpus batch should be deliberately small and inspectable: a limited set of individually rights-screened Library of Congress works, alongside a limited CC0 structured-data sample. It must not be expanded to a medium-scale token target until rights yield, OCR quality, duplication, source diversity and training/evaluation utility have been measured.

## 9. Revised execution status

- Candidate source discovery: **started**.
- Official source-policy evidence captured: **yes**.
- Nigeria copyright-term screening rule documented for known authors: **yes; requires item-level verification**.
- Exact item-level rights clearance: **preliminary high-confidence screen documented; independent legal review pending**.
- Exact item-level author identity/death verification: **verified against the Johns Hopkins University Libraries archival authority record**.
- Source acquisition: **one LOC OCR item, GSM8K train/test splits, StrategyQA train/dev/blind-test fields, a 25-entity Wikidata sample, and 100 OpenAlex metadata records acquired to quarantined staging**.
- AURIONS source authorization / owner decision: **not created**.
- PII/sensitive-content and OCR quality screening: **heuristic pattern scan and OCR-shape assessment executed; full privacy and human content review pending**.
- Real records admitted: **zero**.
- Real-corpus training: **not started**.


## 10. First item-level screening candidate

### Library of Congress item: *Thomas Jefferson* (1884), John Torrey Morse

**Item:** https://www.loc.gov/item/unk83015035/  
**LCCN:** `unk83015035`  
**Creator:** John Torrey Morse (1840–1937)  
**Publication:** Boston and New York, Houghton, Mifflin and Company, 1884  
**Language:** English  
**Format:** Book/printed material; Library of Congress page exposes complete online text, image and PDF formats.  
**Collection membership:** Selected Digitized Books.  
**Item rights statement:** Library of Congress states that books in this collection are public domain and free to use and reuse.

**Creator identity/death evidence:** Johns Hopkins University Libraries' archival authority record identifies John T. Morse, Jr. (John Torrey) as 1840–1937: https://aspace.library.jhu.edu/agents/people/2745. The Library of Congress item record independently gives the same creator name and dates.

**Preliminary Nigerian term screen:** The Nigerian Copyright Act 2022, section 8, provides copyright by reference to qualifying international agreements; section 19(1)(a) sets the literary-work term at 70 years after the end of the author's death year, and section 19(3) uses the last surviving author for joint works. For this single named author who died in 1937, the ordinary life-plus-70 term ended on 31 December 2007, subject to verification that no separate later contribution or other right is included in the exact digitized text. This is a preliminary statutory screen, not legal advice or final clearance.

**Disposition: ACQUIRED TO QUARANTINED STAGING — NOT SOURCE-AUTHORIZED, NOT ADMITTED, AND NOT TRAINING-AUTHORIZED.**

The exact OCR file is now staged and fingerprinted. The deterministic cleanup removes the OCR-corrupted cover/front matter and, when reliably detected, the back-of-book index. See the first-source quality report for the raw and cleaned digests, measured metrics and limitations.

Remaining before admission:
1. Independent legal review of the exact work/edition and any separately authored material.
2. Human inspection of the title page, appendix, OCR quality and historical content.
3. Full privacy/sensitive-content scan and contextual/bias review.
4. Exact/near-duplicate and source-family checks against the complete corpus.
5. AURIONS source authorization, owner decision, manifest sealing and existing admission gate.

The source bytes are acquired, but this does not establish final legal clearance or permission for AURIONS to train on them.

## 11. Acquisition execution constraint

The local container's direct download path to LOC was unavailable, but a GitHub-hosted runner successfully retrieved the exact item metadata and OCR text from LOC. The quarantined workflow artifact is run [47329550424](https://github.com/methaneex-oss/AURIONS/actions/runs/47329550424), artifact ID `15838237114`, with retention through 2026-12-18. The artifact contains the raw OCR, cleaned derivative, preflight metadata and staging manifest. The content hashes and quality results are recorded in the first-source quality report. The source remains quarantined and is not admitted.


## 12. Reasoning-source candidate: OpenAI GSM8K

**Upstream repository:** https://github.com/openai/grade-school-math  
**Pinned upstream commit:** `3101c7d5072418e28b9008a6636bde82a006892c` (master, archived repository)  
**Dataset files:** `grade_school_math/data/train.jsonl`, `grade_school_math/data/test.jsonl`  
**License:** MIT; upstream `LICENSE` blob SHA `9e84fcbc4d81a1f433c90caf9f1cef373c12edae`. The Hugging Face dataset card also identifies MIT.  
**README blob SHA:** `f5d12ef45cc7b78dbc148cbd060994decbc3159d`.  
**Train JSONL blob SHA:** `7d97154b91aef28d01c3301741c81ce90039a4b1`.  
**Test JSONL blob SHA:** `e4c2ff4942b9a78bd74f04141224c11e28d12dc9`.

The upstream README describes approximately 8,500 linguistically diverse grade-school math problems created by human problem writers: 7,500 train and 1,000 test. The problems typically require 2–8 reasoning steps. Each row has a question and a worked answer, with explicit arithmetic annotations and a final answer marker. The data therefore has a useful structured reasoning shape and can map naturally to the v1 `reasoning` record type.

The dataset card reports that workers re-solved problems to check answer agreement and that 1.7% of problems still produced disagreements in a later smaller agreement check. That is a documented residual-quality risk, not a reason to reject the entire source. Every selected training item still requires independent answer verification before record approval.

**Proposed split policy:** the upstream train split is the only candidate for training. Keep the upstream test split frozen and separate for evaluation; never concatenate it into training data. Do not tune repeatedly against the public test set. Audit exact/near duplicates across the LOC and other source families, and check whether any benchmark material appears in the broader corpus.

The MIT grant is broad and permissive, including use, modification, distribution and sale, and the dataset card labels the dataset MIT. The licence does not literally mention machine-learning training. Under the user's instruction to use only verified licences that permit the intended use, this is a strong candidate pending independent review of the precise licence scope and dataset contents. The license file must be retained with every redistributed copy and all derived records must preserve provenance and attribution.

**Current status:** pinned upstream repository and MIT licence inspected; train/test JSONL files acquired to quarantined staging; no AURIONS source authorization; no dataset records admitted; no training performed from GSM8K. The test split is frozen and never used for training.

## 13. Wikidata pilot staging

A 25-entity CC0 structured-data pilot was acquired and fingerprinted. It contains 806 referenced, non-deprecated statements, English labels/descriptions, and no human entity records. Wiki article prose and external source contents were not acquired. The SPARQL sample is non-random and visibly skewed; it is a pipeline pilot, not representative general knowledge. Full details and digests are in [the Wikidata quality report](AURIONS-FOUNDATION-CORPUS-V1-WIKIDATA-QUALITY-REPORT.md).

No source authorization or dataset admission has been created for this pilot.


## 14. Multi-hop reasoning candidate: StrategyQA

**Upstream repository:** https://github.com/eladsegal/strategyqa  
**Pinned upstream commit:** `1ba1e97452e189569357876f2854b01357ffbe37`  
**Data files:** `data/strategyqa/train.json`, `data/strategyqa/dev.json`  
**Repository MIT licence blob:** `48ca3c975810a2eebbe3621ddb7516386e761c1f`  
**Train file blob:** `df79706e10671bebebb87a610fdd434576c27a18`  
**Dev file blob:** `32932a11f4d7033bb700cacf5826d85607ba868c`

The research paper describes 2,780 verified strategy questions, each with implicit multi-step reasoning, a decomposition into intermediate questions, and per-step evidence. It reports 2,835 collected questions, of which 55 were rejected as incorrect. The paper describes 29 question writers, 19 decomposers and 54 evidence matchers. It covers varied domains and reasoning operations, making it a useful candidate for reasoning beyond arithmetic.

The repository README states that its train/dev files are an unofficial 90%/10% random split of the official train set. The paper describes an annotator-based split. Preserve the original train/dev files and their provenance; do not merge or reshuffle them until the exact split lineage has been reconciled.

**Strict field allowlist for a first pilot:** retain only `qid`, `question`, `answer` and `decomposition`. Exclude `facts`, `term`, `description`, `evidence` and the separately downloadable Wikipedia paragraph corpus. The excluded fields may contain or derive from Wikipedia material under separate terms; the repository's MIT licence must not be assumed to override those third-party rights. The allowed fields are the crowdworker-authored question, answer label and decomposition annotations, but their exact licence scope still needs independent review.

**Current status:** repository MIT licence and paper examined; train/dev files and official test questions acquired to quarantined staging; only the question/answer/decomposition field allowlist is retained. The official test set is unlabeled and used only as a blind question set. No AURIONS source authorization; no records admitted; no training performed from this source. See the [StrategyQA quality report](AURIONS-FOUNDATION-CORPUS-V1-STRATEGYQA-QUALITY-REPORT.md).


## 15. StrategyQA staging result

The pinned repository train/dev split and the official dataset archive's `strategyqa_test.json` member were staged. The pipeline did not extract or retain the Wikipedia paragraph corpus. Accepted records: 2,044 train, 226 frozen dev and 489 unique official test questions. The official test file has no gold answer labels or decomposition; its 489 questions are reserved for blind qualitative testing only. One duplicate test question was deduplicated, and one conflicting train duplicate group was excluded in full. See the [StrategyQA source quality report](AURIONS-FOUNDATION-CORPUS-V1-STRATEGYQA-QUALITY-REPORT.md).

No StrategyQA source authorization, dataset admission or training permission has been created.


## 16. OpenAlex CC0 metadata pilot

A 100-record OpenAlex API sample was staged from the unauthenticated public API tier. The pinned official OpenAlex data licence is CC0; the MAG Format snapshot's ODC-BY exception was explicitly excluded. The output retains only DOI/title/year/type/language/topic/citation/reference metadata and source display name. Abstracts, author names, ORCIDs, affiliations, full-text URLs and article content were not acquired.

The sample has 100 unique DOIs and no rejected or duplicate records. Primary-topic distribution is 50 Physical Sciences, 25 Social Sciences, 20 Life Sciences and 5 Health Sciences. It is top-cited and non-random, so it is not representative. The provider response's `cost_usd` metadata is recorded; no API key or paid service was used. See the [OpenAlex quality report](AURIONS-FOUNDATION-CORPUS-V1-OPENALEX-QUALITY-REPORT.md).

No source authorization, dataset admission or training permission has been created for OpenAlex.
