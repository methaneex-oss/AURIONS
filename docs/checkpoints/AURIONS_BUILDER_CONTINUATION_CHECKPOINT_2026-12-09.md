# AURIONS Builder Continuation Checkpoint — 2026-12-09

**Role:** Project Builder  
**Director:** User  
**Repository:** https://github.com/methaneex-oss/AURIONS  
**PR #50:** draft / open / unmerged; exact HEAD `63fd9fff323c8e327ba6d51f24f0f5c6f7880667`  
**PR #52:** draft / open / unmerged; product code/test SHA `d2f6d572b76e2f8eba8f187357ecc90b6ab8e1cf` (later commits are documentation-only)  
**Checkpoint purpose:** preserve the live state, exact evidence, corrected learning-integrity contract, and next bounded work. This file is not Director acceptance.

## 1. Governing objective and boundaries

The Director's current target is at least 75% evidence-backed assurance of the actual AURIONS foundation by end of Wednesday, 9 December 2026 (UTC). This is a target, not a result. Do not invent a percentage or lower acceptance criteria to reach it.

Continue substantial implementation, research, integration, correction and testing without pausing for routine approval. Preserve repository history, PR stacking, and existing architecture. One bounded objective at a time; investigate root causes before repeating runs. No merge, deployment, checkpoint activation, real-source admission, real-corpus training, or irreversible governance change is authorized.

Status vocabulary remains: Implemented / Tested / Independently verified / Accepted / Blocked. Builder CI is not independent verification. Synthetic training is not real-corpus readiness. Training loss reduction is not proof of reasoning or general intelligence.

## 2. Updated Brain-building standard

Build the coordinated Brain, not line count, isolated classes, or a collection of passing tests. Prioritize a real integrated loop:

Experience → representation/context → evidence-linked memory/belief → prediction/uncertainty → valuation/attention/selection → action/capability execution → outcome → evaluation → adaptation → future decision.

A capability must be discoverable, selected, executed, evaluated, retained where appropriate, and useful in a later changed/held-out context. Prove persistence across process restarts, counterfactual/negative controls, context transfer, and leakage resistance. Keep test-only fixtures clearly separated from production claims.

## 3. PR #52 exact-head implementation

Branch: `impl/aurions-training-worker-supervisor-20261207`  
Code/test HEAD: `d2f6d572b76e2f8eba8f187357ecc90b6ab8e1cf`  
PR: https://github.com/methaneex-oss/AURIONS/pull/52

### Strategy-learning integrity correction

Builder review found a concrete integrity gap: previously, any active sensitivity-zero experience could be attached to a strategy prediction and labelled success/failure, even when the experience was unrelated to that prediction.

The current implementation now requires:
- outcome source type is `strategy_feedback` or `strategy_evaluation`;
- outcome experience provenance is exactly `prediction:<matching prediction UUID>`;
- experience is active and sensitivity zero;
- prediction is public and still open at write time;
- outcome experience has not already been consumed;
- aggregation only counts evaluated predictions with `caller_classified` evaluator, matching result/outcome values, sensitivity zero, allowed source type, and provenance that matches the prediction UUID.

Both local-context and cross-public-route strategy-history queries apply the eligibility checks. Cross-route transfer remains aggregate counts/probability only; it does not transfer experience content. Legacy generic/unattributed rows are excluded from local and transferred learning.

Regression coverage was updated in:
- `core/cpp/tests/strategy_feedback_integration.py`
- `core/cpp/tests/experience_store_integration.py`
- `core/cpp/tests/cognitive_persistence_integration.py`

The strategy-feedback test injects a legacy generic/unattributed row directly into SQLite and verifies it contributes neither local trials nor cross-route transferred trials.

A second shared-table boundary was closed: prediction records belonging to other subsystems are now excluded by `subject_ref='strategy-selection'` in prediction validation, cancellation, outcome recording, and both local/transfer aggregation queries. A regression test seeds a fully evaluated foreign-subsystem prediction with otherwise valid-looking public strategy metadata; it cannot accept strategy/cognition feedback and cannot influence local or transferred strategy counts.

### Precondition-based capability discovery and execution

The live cognition path now uses a persistent `capability_catalog` rather than a hard-coded candidate list. Discovery filters active capabilities by minimum evidence and privacy scope; the selected capability is then mapped to a trusted allowlisted provider-instruction executor. Current built-ins are `answer_with_evidence` (requires at least one eligible evidence item) and `clarify_or_abstain` (fallback requiring zero).

A privacy side channel was found and corrected: raw retrieved-memory counts included sensitive records even though the prompt builder would omit them. Capability preconditions now use the observations, representations and beliefs actually eligible for the bounded prompt, with a conservative instruction-budget reserve. Private, unverified, and budget-excluded records therefore cannot unlock a public capability. The exact-head test inserts a public-only capability using an existing allowlisted executor and verifies: private input discovers one capability and selects the clarification fallback; public input discovers two and can select the public-only capability. The trace reports the eligible evidence count.

Memory migration v11 adds the persisted capability catalog. Schema contract validation [run 48268273819](https://github.com/methaneex-oss/AURIONS/actions/runs/48268273819) passed all 22 ordered DDL files across the three stores, including the v11 capability-catalog constraints, foreign-key checks and integrity checks on host SQLite 3.46.1.

**Limitations:** discovery is precondition-based, not semantic or intent-conditioned; there is no dynamic registration API, generic tool invocation, or cross-environment skill execution. Only two built-in provider-instruction executors are allowlisted. The constructor still has an idempotent table-bootstrap path; migration-ledger enforcement at runtime remains a review item.

**Remaining trust limitation:** labels are still explicitly caller-supplied. The provenance contract improves attribution and rejects accidental/unrelated evidence, but it is not an authenticated autonomous evaluator and does not prevent a privileged local caller from deliberately forging a strategy-evaluation record. Keep this limitation explicit.

### Integrated cognition evidence

The real C++ cognition-chat orchestration path is exercised with a deterministic fake provider:
- experience, representations, and beliefs are retrieved into the prompt;
- the selected strategy changes the actual provider instruction;
- decision trace and learning state persist in SQLite across process invocations;
- explicit outcome feedback updates subsequent strategy selection;
- reversed feedback reverses the subsequent strategy choice;
- a changed public cloud route receives aggregate public transfer with zero local trials;
- private outcomes and public outcomes attached to private predictions are rejected.

Machine-readable `AURIONS_BRAIN_EVAL_JSON` from exact-head C++ workflow 48269631734:
- seeded decision included 6 observations, 5 representations, and 1 belief;
- clean-memory control included 0 observations, 0 representations, 0 beliefs;
- feedback sequence: answer-with-evidence success; clarify-or-abstain failure;
- subsequent decision selected answer-with-evidence with posterior 2/3;
- changed cloud context: 0 local trials, 1 transferred public trial, posterior 2/3, selection basis `public_transfer_ucb1`;
- reversed feedback control selected clarify-or-abstain;
- process restart between decisions: true.

Qualifications: this proves orchestration/strategy adaptation with a deterministic fake provider and fixture oracle, not real provider quality, general reasoning accuracy, semantic/intent-conditioned capability discovery, dynamic capability registration, generic tool invocation, cross-environment skill execution, or autonomous outcome evaluation.

## 4. Exact-head CI evidence

### C++ Core

Run [48269631734](https://github.com/methaneex-oss/AURIONS/actions/runs/48269631734) on exact SHA `d2f6d572b76e2f8eba8f187357ecc90b6ab8e1cf`: **SUCCESS**.

- GCC Ubuntu 22.04: 15/15 CTest passed.
- GCC Ubuntu 24.04: 15/15 CTest passed.
- GCC ASan+UBSan Ubuntu 24.04: 15/15 CTest passed.
- Clang Ubuntu 24.04: 15/15 CTest passed.
- Total: 60/60 CTest executions.

### Model/training and synthetic worker

Run [48269631704](https://github.com/methaneex-oss/AURIONS/actions/runs/48269631704) on exact SHA `d2f6d572b76e2f8eba8f187357ecc90b6ab8e1cf`: **SUCCESS**.

- Provider runtime: 20 passed, 19 subtests.
- Python suite: 188 passed, 22 subtests.
- C++ CTest: 15/15.
- C++ cognition preview against a quarantined candidate: PASS.
- C++ supervisor → Python worker → synthetic admission → training → checkpoint → C++ inference preview: PASS.
- Synthetic supervised task run: `f6a05623-2b71-42a6-9698-6e70caeb8145`.
- Synthetic admission: `be4e9d24-de03-4a2c-87e6-bf914a955cd2`.
- Supervised candidate validation loss: 31.7071990967 → 12.6854559779; held-out loss 12.6691893339.
- Candidate checkpoint SHA-256: `0591cf5c3f8f403dad8ff55b8f67a2b9afd50d236bad1e7fae642b016f183e70`.
- Separate 60-step synthetic smoke: held-out loss 30.6094501019 → 2.8043698967; 59,728 parameters; reload logit delta 0.0.
- Context preview benchmark: candidate has 158,848 parameters; 2,048-token context; 1,228.613 ms child-process latency; 364,508 KiB peak RSS; 1 observation and 1 belief included; 2 sensitive and 1 unverified records omitted; no budget omission.

### Artifact integrity and quarantine

- Artifact ID: `16266637471`.
- GitHub ZIP digest: `4920850f6f0b4ce1720420eee22dbda06622a4635dbc8ebcd4c9ea3162aa1f64`.
- Downloaded ZIP SHA-256 independently recomputed: exact match.
- ZIP contents: `aurions-admitted-candidate.pt`, `aurions-synthetic-baseline.pt`, `aurions-preview-benchmark.json`.
- Both checkpoint payloads loaded using `torch.load(weights_only=True)`.
- Admitted-candidate inner SHA-256: `4102799d542cfaa5bd9b3b12e0a5ce9d9cc6f355d4dc07574d010bb7d9b7b281`.
- Synthetic baseline inner SHA-256: `e5abb324a9e748b358d91ad1454b602c6c7c06adab4bfb5a704e61c222b8b4c9`.
- Both payloads explicitly report `candidate_status=quarantined` and `activation_eligible=false`.
- Candidate lineage explicitly records `synthetic_generation`, `test-fixture:source-one`, and `synthetic-test-terms`. The manifest and rights evidence are test fixtures/placeholders. This is not a real-corpus model, legal authorization, source admission, or permission to train on real data.

### Schema migration and validation

Memory migration v11 adds the persistent `capability_catalog` table used by precondition-based discovery. The canonical migration chain now contains 22 DDL files (three base schemas plus 19 additive migrations). Schema validation run 48268273819 passed on schema commit `6b057965e4993d9364915269b2f7f77048b74fab`; host-only validation, not yet tested on target Termux/Android SQLite.

## 5. Independent review / blind testing

Exact-head requests have been posted:
- PR #52 review request comment: [7546445791](https://github.com/methaneex-oss/AURIONS/pull/52#issuecomment-7546445791)
- Issue #51 retarget request: [7546446784](https://github.com/methaneex-oss/AURIONS/issues/51#issuecomment-7546446784)

Target SHA in both requests: `d2f6d572b76e2f8eba8f187357ecc90b6ab8e1cf`.

At checkpoint time, no Independent Reviewer verdict or Blind Fresh Tester verdict has been received for this SHA. Requests target the code/test SHA above; the documentation checkpoint commit is a subsequent documentation-only change. Requests are not verdicts. Do not claim independent clearance.

## 6. PR #50 and corpus readiness

PR #50 remains draft/open/unmerged at `63fd9fff323c8e327ba6d51f24f0f5c6f7880667`, and PR #52 remains stacked on it. Prior synthetic CI and artifact-hash evidence remains bounded to those exact SHAs.

Real-corpus training remains blocked: source-level rights authorization, item-level semantic quality verification, contamination review, canonical admission, and sealed real-data manifest are not complete. Public downloadability or a dataset repository license is not by itself proof that underlying content is authorized.

## 7. Foundation assurance method and current disposition

Use the 14-dimension weighted matrix from the 8 December checkpoint:
1. Integrated cognitive loop and orchestration.
2. Experience representation and context.
3. Persistent memory and evidence-linked retrieval.
4. Belief revision and contradiction handling.
5. Prediction, uncertainty, and error detection.
6. Valuation, attention, and decision selection.
7. Action/capability discovery and execution.
8. Outcome evaluation and cognitive adaptation.
9. Reasoning/knowledge and transfer.
10. Multi-LLM/provider orchestration while preserving AURIONS identity.
11. Owned-model training/evaluation and candidate governance.
12. Persistence, replay, recovery, and multi-environment continuity.
13. Security, provenance, privacy, rights, and authority controls.
14. Independent behavioral verification and leakage/contamination controls.

For each dimension record working behavior, source paths, integration path, exact tests/commands, exact SHA/CI evidence, independent verification, limitations, and score. Do not award material coverage for docs, empty interfaces, mocked pathways, isolated unit tests, or synthetic-only success where real-world readiness is claimed. Weight integrated end-to-end behavior more heavily than component count. Publish the formula and evidence links.

**No ≥75% score is claimed in this checkpoint.** Current-head Builder CI is strong evidence for the tested synthetic/integration slice, but independent review is outstanding and several major capabilities remain partial or unproven.

## 8. Next bounded execution sequence

1. Re-fetch exact live PR heads, workflows, comments and reviews before acting.
2. Obtain and address exact-SHA Independent Reviewer findings and Blind Fresh Tester results; re-run after each root-cause correction.
3. Build the next integrated capability-discovery/execution slice. Replace the two hard-coded strategy candidates only after defining a durable capability contract, discovery criteria, preconditions, execution semantics, outcome evidence, privacy scope, and negative controls. Integrate it into the real cognition path rather than a parallel demo.
4. Strengthen outcome evaluation beyond caller labels; preserve explicit trust boundaries and prevent unverified feedback from silently becoming shared learning.
5. Continue semantic retrieval/representation quality, valuation/attention, uncertainty calibration, and changed-environment behavioral evaluation.
6. Independently complete source authorization, item-level quality, contamination and admission gates before any real-corpus training.
7. Update the weighted foundation matrix only after exact evidence exists. Keep both PRs draft/open/unmerged pending Director acceptance.

## 9. Authority and resume instruction

Continue as Project Builder from the exact live repository state, not assumptions in this checkpoint. Preserve PR stacking, prior work, and the Director's authority boundaries. Do not merge, deploy, activate a checkpoint, admit real sources, or start real-corpus training. Report only evidence-backed states and blockers; no progress theater or unsupported completion claims.


## 10. Builder continuation update — 2026-12-09, exact product SHA `276a8ea568a5a4995f0224ab22a76e635cd8bb08`

PR #52 current HEAD at this checkpoint update is `24061febb7bb974a26e585e80fbc3febf4999109`; the product code/test SHA is `276a8ea568a5a4995f0224ab22a76e635cd8bb08`. The intervening commit updates the assurance matrix only.

### Implemented and tested corrections

1. **Prompt-eligible capability discovery:** discovery counts only observations, representations and beliefs that actually fit the bounded provider prompt after sensitivity and prompt-budget filtering. It no longer uses raw retrieval counts. Public-only negative control verifies private-only evidence is omitted before capability discovery.
2. **Unknown executor fail-closed cleanup:** capability selection, executor validation, prompt construction and provider invocation are inside one cancellation boundary. An unknown executor or pre-provider failure cancels the just-created prediction. New integration negative control verifies rejection, one cancelled prediction and zero open strategy predictions.
3. **Worker start-gate setup ordering:** signal handlers and nonblocking stdout/stderr pipe setup now complete while the worker is still blocked. Any setup failure closes the gate and kills/reaps the worker before admission/training can begin. A new interposer assertion verifies both captured output read pipes are nonblocking at the exact gate-write boundary.
4. **FD 3 file-action hardening:** start-gate descriptor close actions skip FD 3 after it becomes the worker's gate read end, preventing a close/alias edge case in unusual inherited-descriptor layouts.

### Exact-head CI

- C++ Core [48272807535](https://github.com/methaneex-oss/AURIONS/actions/runs/48272807535): **SUCCESS**, four configurations × 15/15 CTest = 60/60 (GCC 22.04, GCC 24.04, Clang 24.04, GCC ASan+UBSan). The 17.12-second worker-supervision integration test passed.
- Model/training + synthetic worker [48272807467](https://github.com/methaneex-oss/AURIONS/actions/runs/48272807467): **SUCCESS**; provider runtime 20 passed + 19 subtests; Python suite 188 passed + 22 subtests; C++ 15/15; model verification; quarantined-candidate cognition preview; real C++ supervisor→Python worker→synthetic admission→training→checkpoint→C++ inference preview.
- Schema validation [48272817282](https://github.com/methaneex-oss/AURIONS/actions/runs/48272817282): **SUCCESS**.

### Reproducible behavioral evidence

All four C++ matrix jobs emit the same integrated `AURIONS_BRAIN_EVAL_JSON` behavior:
- Clean-memory control includes zero observations, representations and beliefs.
- Seeded decision includes six observations, five representations and one belief.
- Success/failure feedback changes later strategy selection; reversed feedback changes it in the opposite direction.
- Process restart occurs between decisions.
- Changed public cloud context has zero local trials and one transferred public trial (posterior 2/3).
- Private-only capability is not discovered in private context; public context can discover the public-only probe.
- Unknown executor rejection leaves zero open predictions.

### Synthetic artifact verification

- Artifact ID 16267543459, GitHub ZIP digest and independently recomputed SHA-256 both equal `3cbe1a134e2a441ba37617adf18df16718168b29b71e59a2ad0cdfa69fd86fde`.
- Candidate payload SHA-256: `af1c7597b895d87d5ea7e528a4885cec6c2c040366dc39f3e569132b1487646a`.
- Synthetic baseline payload SHA-256: `e5abb324a9e748b358d91ad1454b602c6c7c06adab4bfb5a704e61c222b8b4c9`.
- Both payloads load via `torch.load(weights_only=True)`; both explicitly report `candidate_status=quarantined` and `activation_eligible=false`.
- Candidate lineage identifies synthetic generation, `test-fixture:source-one` and `synthetic-test-terms`; no real source was admitted and no real-corpus training occurred.
- Supervised synthetic training validation loss: 31.7071990967 → 12.6854559779; held-out loss 12.6691893339. This is pipeline smoke evidence only.

### Updated weighted assurance

The current 14-dimension Builder evidence matrix is `docs/evaluation/FOUNDATION_ASSURANCE_MATRIX_2026-12-09.md`: **45.5/100**, below the 75% target. No target percentage is claimed. The 0.3-point update from the earlier 45.2 reflects stronger tested supervisor recovery/setup ordering; it does not change the large capability/valuation/transfer gaps.

### Independent review and blind testing

New exact-SHA requests were posted to PR #52 and issue #51:
- PR comment: [7546898099](https://github.com/methaneex-oss/AURIONS/pull/52#issuecomment-7546898099)
- Issue #51 comment: [7546898944](https://github.com/methaneex-oss/AURIONS/issues/51#issuecomment-7546898944)

Both request review/testing of product code/test SHA `276a8ea568a5a4995f0224ab22a76e635cd8bb08`. No independent verdict or blind fresh test report is recorded yet. Requests are not verdicts.

### Next bounded implementation objective

Continue with the general open-world capability runtime: durable descriptors with provenance/lifecycle, context-dependent affordance hypotheses, explicit preconditions and authority checks, allowlisted typed invocation, observable effects/receipts, outcome evaluation and reliability learning. It must not be a renamed two-entry strategy catalog, a fixed task-to-action map, or documentation-only scaffolding. Integrate one real safe capability end-to-end first, including held-out context and negative controls, before expanding. Preserve the existing strategy catalog as a distinct response-policy subsystem.

Keep PRs #50 and #52 draft/open/unmerged. Do not deploy, activate a checkpoint, admit real sources or start real-corpus training. Continue to treat Builder CI, Independent Reviewer, Blind Fresh Tester and Director acceptance as separate states.
