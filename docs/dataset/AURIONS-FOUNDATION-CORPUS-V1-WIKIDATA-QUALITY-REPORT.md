# AURIONS Foundation Corpus v1 — Wikidata Structured Source Quality Report

**Source:** Wikidata structured data only  
**Licence:** Creative Commons CC0 1.0  
**Sample:** 25 English-labelled entities  
**Status:** Acquired to quarantined staging; structural/provenance filters passed. Not source-authorized, not admitted, and not training-authorized.

## 1. Rights boundary

Official Wikidata licensing policy: https://www.wikidata.org/wiki/Wikidata:Licensing

The captured policy states that structured data in the main, Property, Lexeme and EntitySchema namespaces is released into the public domain under CC0. Text in other namespaces is under CC BY-SA 4.0. This staging pipeline uses only entity labels, descriptions and structured claims returned by the Wikidata entity API. It does not retrieve article prose, talk-page content, or linked external source documents.

The official policy also acknowledges that individual data contributions can be challenged and that Wikidata cannot guarantee the validity of every copyright claim. The CC0 policy is a strong rights signal for structured data, but source provenance and item quality still require review. The exact captured licensing text is retained with the staging artifact and fingerprinted.

## 2. Sampling and content scope

A bounded SPARQL query selected entities with at least 20 statements and an English Wikipedia article, excluding entities directly classified as human. The first 25 eligible endpoint results were used. This is a non-random exploratory sample and is **not statistically representative** of Wikidata or general knowledge.

For each accepted entity, the pipeline retained:
- Entity QID, English label and English description.
- Non-deprecated statements with at least one reference.
- Original statement rank, qualifiers, mainsnak and reference structures.
- Wikidata entity URL and property IDs.

It excluded:
- Human entities.
- Statements without references.
- Deprecated statements.
- Wikipedia article prose and external source contents.

The sample contains 25 entities and 806 referenced statements in 921,985 JSONL bytes. It includes geography, history, government, organizations, media and a mathematical concept. The observed sample has a noticeable media/government skew; expand and re-sample before treating it as broad general-domain coverage.

## 3. Acquisition and integrity evidence

- Workflow run: https://github.com/methaneex-oss/AURIONS/actions/runs/47330830276
- Artifact name: `aurions-wikidata-cc0-quarantined-source`
- Artifact ID: `15838728131`
- Artifact SHA-256 (ZIP): `b7879b2ad989c82bab96895926984ef0db99680ed5b1d9231e7a44d199cc9d35`
- Artifact retention expiry: 2026-12-18
- Structured JSONL SHA-256: `57282ea1689f3c62e5d55fd5b2b3da7c7e075e85f956787dba8d313a80bb6806`
- Captured licence evidence SHA-256: `f371157d3d900fd8fa0c1802e5e4eccb4a577ca1f6a7428609ff8fa2dc3ec185`
- SPARQL response SHA-256: `f0828d58f9f24a4c930941bd4eabb64d43c67592259649adedee16f3e88b2328`
- Entity API response SHA-256: `51e7c5d58ebb99b74f72a7ef2207a334c45a2a838e07d5d534d9e57be1468799`

## 4. Automated checks

| Check | Result |
|---|---:|
| English label present | 25 / 25 |
| Minimum three referenced claims per entity | Pass |
| Referenced, non-deprecated claims only | Pass |
| Human entities excluded | 0 included |
| Article prose acquired | No |
| External source documents acquired | No |
| Referenced claims retained | 806 |

These checks establish structural provenance, not truth. A reference attached to a Wikidata statement is not itself proof that the claim is correct. Semantic verification, external-reference review, duplicate-claim checks and conflicting-statement handling remain pending.

## 5. Remaining gates

- Independent review of CC0 scope and contribution provenance: **pending**.
- Representative sampling across knowledge areas: **pending**.
- External-reference and factual verification: **pending**.
- Duplicate entity/claim and contradiction audit: **pending**.
- AURIONS source authorization and owner decision: **not created**.
- Canonical record conversion, manifest sealing and admission: **not started**.
- Real-corpus training: **not started**.

This is a small structured-knowledge pilot, not a complete knowledge corpus. It is quarantined and must not be used for training until the existing AURIONS rights-admission lifecycle is completed.
