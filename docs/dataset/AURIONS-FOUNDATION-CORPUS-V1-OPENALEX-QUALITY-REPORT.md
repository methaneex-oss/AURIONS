# AURIONS Foundation Corpus v1 — OpenAlex Metadata Quality Report

**Source:** OpenAlex scholarly metadata API  
**Rights:** CC0 for OpenAlex data; MAG Format snapshot exception excluded  
**Sample:** 100 top-cited works with DOI and primary topic  
**Status:** Acquired to quarantined staging. Not source-authorized, not admitted, and not training-authorized.

## 1. Rights and access evidence

- Official OpenAlex data licence file, pinned repository commit: https://github.com/ourresearch/openalex-docs/blob/8cec9dba1ee17af56e5de4666f63650a02fb798b/license.md
- Licence source repository: https://github.com/ourresearch/openalex-docs
- Official API reference: https://help.openalex.org/api/
- Official transparency page: https://openalex.org/transparency

The pinned OpenAlex licence file states that OpenAlex data is made available under CC0 and is free to use in any way. It separately identifies the MAG Format snapshot as ODC-BY. This staging uses the OpenAlex API and explicitly excludes the MAG Format snapshot.

The API was queried without an API key or paid account, using the public unauthenticated tier. The response's `meta.cost_usd` field reported `0.0001`; this provider-reported field is preserved in the manifest. No paid key, paid service, or payment was used or authorized.

## 2. Metadata-only field boundary

The query returned works with:
- A DOI.
- A publication year between 1900 and 2025.
- A primary topic.
- More than 50 citations.
- A non-retracted status.

The staging output retains work ID, DOI, title, year, type, language, citation count, primary topic, topic taxonomy, source/journal display name, open-access boolean and referenced-work IDs.

It does **not** retain abstracts, author names, ORCIDs, affiliation strings, author identifiers, PDF URLs, landing-page URLs or full-text content. No scholarly article text was downloaded.

## 3. Sample and quality measurements

| Measure | Result |
|---|---:|
| API works returned | 100 |
| Accepted metadata records | 100 |
| Unique DOI count | 100 |
| Duplicate DOI records | 0 |
| Missing required metadata | 0 |
| Retracted works accepted | 0 |
| Abstracts retained | 0 |
| Author personal fields retained | 0 |
| Full-text URLs retained | 0 |

Primary-topic domain distribution:

| Domain | Records |
|---|---:|
| Physical Sciences | 50 |
| Social Sciences | 25 |
| Life Sciences | 20 |
| Health Sciences | 5 |

This is a top-cited, non-random pilot, not a representative sample of OpenAlex or general knowledge. It is biased toward highly cited works and Physical Sciences. The topic taxonomy is OpenAlex's classification, not independently verified ground truth. Titles and citation relationships are metadata, not the underlying research findings.

## 4. Acquisition and integrity evidence

- Workflow run: https://github.com/methaneex-oss/AURIONS/actions/runs/47332963927
- Artifact name: `aurions-openalex-cc0-quarantined-source`
- Artifact ID: `15840285564`
- Artifact SHA-256 (ZIP): `baf0a03eb908f507c91fe0859df0987941c5ccb0e134955a6cfc73ffa9c28d9f`
- Artifact retention expiry: 2026-12-18
- JSONL bytes: 281,834
- JSONL SHA-256: `1c3fc7ce933f36446d953dd715ecf4cb52cc1eddea2a098ba14587819635c56e`
- Captured CC0 licence evidence SHA-256: `db91f1f49db497f62f6b3899457d6600848671357d050926b3c3f350d2c78db4`
- API response SHA-256: `9f53d8599d85b984f010c2bfe9eb5bf4d23a607a4d71093f61453c8bcb0657f1`

## 5. Remaining gates

- Independent review of CC0 scope and MAG snapshot exclusion: **pending**.
- Representative sampling across OpenAlex topics: **pending**.
- Semantic verification of selected metadata and citation links: **pending**.
- Duplicate/merged-work and source-family audit: **pending**.
- AURIONS source authorization and owner decision: **not created**.
- Canonical record conversion, manifest sealing and admission: **not started**.
- Real-corpus training: **not started**.

OpenAlex adds a traceable scholarly knowledge graph layer. It does not supply article content or replace the need for factual source material and independently verified explanations.
