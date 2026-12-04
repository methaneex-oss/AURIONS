# AURIONS Foundation Corpus v1 — GSM8K Source Quality Report

**Source:** OpenAI GSM8K (Grade School Math 8K)  
**Pinned upstream commit:** `3101c7d5072418e28b9008a6636bde82a006892c`  
**Status:** Acquired to quarantined staging; structural and arithmetic-annotation checks passed. Not source-authorized, not admitted, and not training-authorized.

## 1. Source and rights evidence

- Upstream repository: https://github.com/openai/grade-school-math
- Upstream README at pinned commit: https://github.com/openai/grade-school-math/blob/3101c7d5072418e28b9008a6636bde82a006892c/README.md
- Upstream MIT licence: https://github.com/openai/grade-school-math/blob/3101c7d5072418e28b9008a6636bde82a006892c/LICENSE
- Dataset card: https://huggingface.co/datasets/openai/gsm8k
- Research paper: https://arxiv.org/abs/2110.14168

The repository's MIT licence file SHA-256 is `86bbb73e855821d7c401912fd4bf82e34313e6e3b6fd6f909f2b6cc9e209a53b`. The pinned README SHA-256 is `27e1676d572f2289210170ff6dbb8c2ef7d9f6950c0f08c978ea8ee6b39dca29`.

The MIT grant is broad and permissive, but it does not literally name machine-learning training. The dataset card labels GSM8K as MIT. This is a strong candidate under the user's intended-use rule, but independent review of the licence's application to the question/answer content remains pending. The MIT notice must accompany any redistributed source or derivative.

## 2. Dataset structure and staging

The upstream README describes approximately 8.5K human-written grade-school math word problems, divided into train and test splits. The exact pinned files contain:

| Split | Records | Bytes | SHA-256 | Staging use |
|---|---:|---:|---|---|
| Train | 7,473 | 4,166,206 | `17f347dc51477c50d4efb83959dbb7c56297aba886e5544ee2aaed3024813465` | Training candidate only |
| Test | 1,319 | 749,738 | `3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14` | Frozen evaluation only; never training |

Each row contains a `question` and a worked `answer`, including calculation annotations and a final-answer marker. This maps naturally to AURIONS' structured `reasoning` record type.

The upstream test split is kept separate and marked frozen. The staging pipeline never concatenates it into the training split. Exact normalized question overlap between train and test is zero; every question is unique within its own split.

## 3. Automated content checks

The staging pipeline checked both files and all 8,792 rows.

| Check | Result |
|---|---:|
| Valid UTF-8 JSONL | Pass |
| Exact required fields (`question`, `answer`) | Pass |
| Empty records / blank lines | 0 |
| Duplicate questions within train/test | 0 |
| Exact normalized train/test question overlap | 0 |
| Missing final-answer markers | 0 |
| Arithmetic annotations in train | 23,716 |
| Arithmetic annotations in test | 4,282 |
| Arithmetic annotations safely evaluated | 27,998 / 27,998 |
| Arithmetic annotation mismatches | 0 |

The arithmetic verifier parses expressions into a restricted Python AST and evaluates only numeric constants, unary signs, addition, subtraction, multiplication, division and floor division using decimal arithmetic. It does not call `eval`, execute code, or import dataset-supplied functions. Both sides of each annotation are evaluated and compared with a relative tolerance of `1e-8`.

This check proves only that the explicit arithmetic annotations are internally consistent. It does not prove that each natural-language problem was interpreted correctly, that the reasoning is complete, or that the final answer follows from the question. Those require independent solution review.

## 4. Known limitations and evaluation safeguards

The dataset card/paper reports that a later smaller agreement check still found disagreements on approximately 1.7% of problems. The authors describe these as potential breaking errors or ambiguities. Therefore:

- Do not mark every answer approved solely because its arithmetic annotations pass.
- Independently re-solve the selected training examples and investigate ambiguous wording.
- Keep the official test split frozen and never use it for training or iterative prompt/model selection.
- Perform near-duplicate and benchmark-contamination checks against the LOC source and all future corpus sources.
- Treat this as grade-school arithmetic reasoning, not broad scientific, logical, planning or causal reasoning.
- Review names, cultural assumptions, financial contexts and other possible dataset biases before admission.

## 5. Acquisition evidence

- Workflow run: https://github.com/methaneex-oss/AURIONS/actions/runs/47330258091
- Artifact name: `aurions-gsm8k-quarantined-source`
- Artifact ID: `15837818267`
- Artifact SHA-256 (ZIP): `3895fd815876a84795f2737177821514b6d744ffea7cab40fe52ee1fc23c0c42`
- Artifact retention expiry: 2026-12-18

The staging manifest pins the upstream repository commit, records licence/README and split digests, and records that the dataset is not admitted and not training-authorized.

## 6. Remaining gates

- Independent review of MIT licence coverage for the exact dataset contents: **pending**.
- AURIONS source authorization and owner decision: **not created**.
- Independent solution verification of selected records: **pending**.
- Near-duplicate and benchmark-contamination audit: **pending**.
- Bias/context review: **pending**.
- Conversion to canonical AURIONS v1 records: **not started**.
- Dataset manifest sealing and admission: **not started**.
- Real-corpus training: **not started**.

GSM8K is a successfully staged reasoning-source candidate, not an admitted dataset. Its test split remains frozen and excluded from training.
