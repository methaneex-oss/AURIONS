# AURIONS Foundation Corpus v1 — StrategyQA Source Quality Report

**Source:** StrategyQA (question, answer and decomposition fields only)  
**Pinned repository commit:** `1ba1e97452e189569357876f2854b01357ffbe37`  
**Status:** Field-restricted train/dev and official blind-test data staged. Not source-authorized, not admitted, and not training-authorized.

## 1. Rights and content boundary

- Official dataset page: https://allenai.org/data/strategyqa
- Upstream repository: https://github.com/eladsegal/strategyqa
- Pinned MIT licence: https://github.com/eladsegal/strategyqa/blob/1ba1e97452e189569357876f2854b01357ffbe37/LICENSE
- Research paper: https://arxiv.org/abs/2101.02235
- Official dataset archive: https://storage.googleapis.com/ai2i/strategyqa/data/strategyqa_dataset.zip

The upstream repository contains an MIT licence. The 2023 ACL paper's dataset-use appendix also identifies StrategyQA as MIT. The licence is broad and permissive, but independent review of its application to the dataset's human-authored questions and annotations remains pending.

The original dataset contains fields that include or may derive from Wikipedia material. The AURIONS staging pipeline retains only:
- `qid`
- `question`
- `answer`
- `decomposition`

It excludes `facts`, `term`, `description` and `evidence`. The separately downloadable Wikipedia paragraph corpus is not acquired or staged. This prevents the repository MIT notice from being treated as an override of third-party Wikipedia rights.

## 2. Exact staged split inventory

The upstream repository README says its `train.json` and `dev.json` are an unofficial 90%/10% random split of the official training set. The official dataset archive contains a separate 490-item test set.

| Split | Raw records | Accepted | Excluded | Use |
|---|---:|---:|---:|---|
| Train | 2,061 | 2,044 | 17 | Training candidate only |
| Dev | 229 | 226 | 3 | Frozen validation only; never training |
| Official test | 490 | 489 | 1 | Blind question-only evaluation; never training |

The train split excluded 15 records without at least two valid decomposition steps and two records in one conflicting duplicate-question group. The dev split excluded three records without at least two valid decomposition steps. The official test split contained one exact duplicate question group; one source-order record was retained and the duplicate was removed.

Accepted train/dev records contain boolean answer labels and multi-step decompositions. Mean decomposition length is approximately 2.95 steps in train and 2.97 in dev.

The official test set contains no answer labels and no decomposition in the downloaded source. The staging output therefore preserves 489 questions with `answer=null` and an empty decomposition. It is a blind question-only evaluation set, not a gold-scored test set. An independent tester can answer the questions without seeing training labels; any qualitative scoring must use a separately approved rubric. Do not claim benchmark accuracy from this unlabeled split.

## 3. Split and duplicate safeguards

- No QID overlap between train, dev and official test.
- No exact normalized question overlap between any staged splits.
- One conflicting duplicate-question group in train was excluded in full because its two decompositions differ.
- One exact duplicate question in official test was deduplicated; first source-order record retained.
- All duplicate groups and their source records are retained in a separate review report, not in training JSONL.

The train/dev/test split assignments are preserved. No reshuffling or merging is permitted without a new versioned decision.

## 4. Acquisition and integrity evidence

- Workflow run: https://github.com/methaneex-oss/AURIONS/actions/runs/47331921769
- Artifact name: `aurions-strategyqa-quarantined-source`
- Artifact ID: `15839784175`
- Artifact SHA-256 (ZIP): `d59d728454b16448bbccdf1e86290eed4c5e32ee1d6cf11e7e0de230f5879b32`
- Artifact retention expiry: 2026-12-18

Source and staged-file digests:

| File | SHA-256 |
|---|---|
| MIT licence | `34ac234844793fe7926d21b5c5908b4639c905c33fcbced4bffadb38cdcf387d` |
| README | `80ab310e481985c8fdd8913b9e250c0d5e83fc9edde27d4770b6d08436bcd34e` |
| Raw train | `0f72560b8a6fad3db847d2f1a7524fb087297843bb45a8d3245ffd68cbe0de12` |
| Raw dev | `0d94842ffb022db8fd5ecd2168b785d5cf67f6faf64f665476bad544a3eb9dde` |
| Official test member | `268bec2605a45830ae7f1f3861d5ee2a4a10f4aeaca0358a076760b2eff3ed25` |
| Official dataset archive | `4911d85eb6721a93bed7645419df77e721808b32b9785dee14ad80e6249e0a90` |
| Staged train JSONL | `51ee5e2b4c0882fa5cbcd47e5e46a120ad281289f5644dcd6d00852733846301` |
| Staged dev JSONL | `4f7ce04603618af32768d5f48ca8a5ba69c708f4beab7394eac00f26903108de` |
| Staged test JSONL | `17b3e142833b5230e360c295d2cc52eed2ccfafe163c6d23b5e8c03779d89870` |
| Duplicate review report | `db178b004b793df1a4b935e9b63141b5072847dc5a3d51c80389768f6a3a0fc9` |

The official archive was used only to extract the single `strategyqa_test.json` member. The Wikipedia paragraph files were not extracted into the staging output or included in the artifact.

## 5. Quality limits

The original paper reports a crowd-sourced annotation process and removal of 55 incorrect questions from 2,835 candidates, leaving 2,780 examples. This does not prove that every remaining decomposition is correct. The staging pipeline validates field shape, answer types, minimum reasoning-step count for train/dev, duplicates and split isolation; it does not independently solve every question.

The following remain required:
- Independent answer and decomposition verification on selected training examples.
- Review of ambiguous or conflicting question groups.
- Near-duplicate detection beyond normalized exact matching.
- Benchmark-contamination audit against GSM8K and future sources.
- Bias/context review.
- Independent licence-scope review.

## 6. Current gates

- Repository MIT licence and dataset-use references captured: **yes**.
- Third-party Wikipedia-derived fields excluded: **yes**.
- Train/dev/test data staged with pinned provenance: **yes**.
- Official test set: **489 unique, unlabeled questions; blind only**.
- AURIONS source authorization and owner decision: **not created**.
- Canonical record conversion: **not started**.
- Dataset manifest sealing and admission: **not started**.
- Real-corpus training: **not started**.

StrategyQA adds multi-hop question/decomposition examples to the candidate corpus. It remains quarantined pending independent rights and content review.
