# AURIONS Foundation Assurance Matrix — 2026-12-10

**Assessment:** Builder evidence only; not independent verification or Director acceptance.  
**Product code/test SHA:** `169fa36e741a93fbf0f6040cee057880f608ffe5`  
**PR #52 product code/test HEAD:** `169fa36e741a93fbf0f6040cee057880f608ffe5` (this matrix update is documentation-only)  
**PR #50 HEAD:** `63fd9fff323c8e327ba6d51f24f0f5c6f7880667`

## Result

**57.9 / 100 capability-weighted Builder evidence assurance.** This exceeds the Director's current 25% minimum evidence milestone. It does **not** constitute independent assurance or Director acceptance. The earlier 75% stretch target remains unachieved (17.1 weighted points short). This measures reproducible behavioral evidence for the stated foundation, not code completion, general intelligence, or real-world readiness.

Scoring scale: 0.00 = no working evidence; 0.25 = interface or isolated component evidence; 0.50 = bounded behavior tested but integration/controls incomplete; 0.75 = integrated repeatable behavior with meaningful negative controls; 1.00 = independently verified integrated behavior across materially different contexts. Weighted assurance = sum(weight × score); weights total 100. Documentation, line count, mocked behavior, isolated tests, and synthetic-only results cannot establish unrelated capabilities.

| # | Dimension | Weight | Evidence score | Points |
|---:|---|---:|---:|---:|
| 1 | Integrated cognitive loop/orchestration | 12 | 0.75 | 9.00 |
| 2 | Experience representation/context | 7 | 0.70 | 4.90 |
| 3 | Persistent memory/evidence retrieval | 8 | 0.80 | 6.40 |
| 4 | Belief revision/contradiction handling | 6 | 0.60 | 3.60 |
| 5 | Prediction/uncertainty/error detection | 6 | 0.55 | 3.30 |
| 6 | Valuation/attention/decision selection | 6 | 0.50 | 3.00 |
| 7 | Action/capability discovery/execution | 12 | 0.50 | 6.00 |
| 8 | Outcome evaluation/cognitive adaptation | 8 | 0.60 | 4.80 |
| 9 | Reasoning/knowledge/transfer | 8 | 0.25 | 2.00 |
| 10 | Multi-provider orchestration/AURIONS identity | 5 | 0.60 | 3.00 |
| 11 | Owned-model training/evaluation/governance | 5 | 0.45 | 2.25 |
| 12 | Persistence/replay/recovery/multi-environment continuity | 6 | 0.75 | 4.50 |
| 13 | Security/provenance/privacy/rights/authority | 7 | 0.65 | 4.55 |
| 14 | Independent behavioral verification/leakage/contamination controls | 4 | 0.15 | 0.60 |
| | **Total** | **100** | | **57.90** |

## Evidence supporting the revised assessment

1. **Integrated loop (0.75):** `core/cpp/tests/cognition_chat_integration.py` drives the real C++ cognition chat path. It now covers experience/representation/belief retrieval, strategy selection, provider execution, a provider-requested capability, actual capability execution, result reinjection, post-result strategy reselection, durable decision traces, explicit outcome feedback, process restart, changed public route, reversed-feedback control, and belief-conditioned strategy changes. The provider is deterministic and does not establish reasoning quality.

2. **Experience/context (0.70):** `experience_store.cpp`, `representation_store.cpp`, `memory_context.cpp`, and the cognition integration test prove source-linked representations, bounded prompt construction, representation-assisted retrieval, sensitivity filtering, and omission accounting. Search remains lexical; semantic retrieval quality and broad modalities are unproven.

3. **Persistent memory (0.80):** SQLite process restarts preserve experiences, representations, beliefs, predictions, decision traces, strategy outcomes and capability invocation records. The capability test inspects the invocation after the C++ process exits and checks request/result evidence references against persisted records. Long-horizon consolidation and cross-device continuity remain incomplete.

4. **Beliefs (0.60):** belief revisions and evidence links persist. Integrated tests show a strongly supported belief (confidence approximately 0.95) supporting evidence-based strategy selection, while a disputed low-confidence revision (approximately 0.009) remains attributed in context and causes an abstention/clarification strategy. Systematic contradiction adjudication and calibrated revision policies are not demonstrated.

5. **Prediction (0.55):** strategy prediction, posterior/Brier recording, evaluated status and failed-provider prediction cancellation exist. Capability retrieval cancels the provisional prediction and creates a fresh prediction after new evidence changes the available strategy set. General world-state prediction and uncertainty calibration remain absent.

6. **Valuation/attention (0.50):** the real cognition path now retrieves query-relevant persistent goals, computes normalized lexical attention, and applies goal-specific success value, failure cost and resource cost to strategy selection. The new end-to-end test creates a risk-averse goal, observes `clarify_or_abstain`, revises its utility profile in a separate process, and observes `answer_with_evidence` at revision 2. An unrelated query receives no goal context. This is bounded goal-directed appraisal/attention with persistence; multi-goal arbitration, long-horizon resource budgeting, dynamic goal formation and general value learning remain incomplete.

7. **Capabilities (0.50):** `capability_runtime.cpp` persists a verified descriptor and invocation lifecycle. `main.cpp` discovers a public-only read capability, accepts a typed provider invocation, checks the allowlisted executor and privacy scope, retrieves owner-local public evidence, records provenance-linked results, reselects strategy, and sends a second prompt. The integration test proves an initial zero-evidence state becomes one observation + one representation + one supported belief; the final strategy changes from clarify/abstain to answer-with-evidence. Negative controls cover private-data exclusion, empty results, unknown capability rejection and repeated invocation rejection. Both adapters are compiled-in and narrowly allowlisted. Dynamic capability registration, semantic/affordance discovery, arbitrary safe tools, general external effects and cross-environment skill execution are not established.

8. **Outcome/adaptation (0.60):** deterministic fixture evaluation derives feedback from observed provider responses; success/failure and reversed-feedback controls change later strategy selection. Capability results also change the current turn's strategy after retrieval. Production feedback remains caller-classified; autonomous, independently calibrated outcome evaluation is absent.

9. **Reasoning/transfer (0.25):** supported/disputed belief context changes response policy, and public local-route strategy history transfers to a changed public cloud route without transferring experience content. This is bounded policy transfer, not broad reasoning, causal learning or transfer to a genuinely new environment.

10. **Providers (0.60):** provider process execution records configured model identity and SHA-256 digests of the exact initial and post-capability prompts. Tests bind those digests to captured prompt bytes and prove that the follow-up prompt differs after capability execution. Real-provider parity, model quality, robust failover and independent validation remain incomplete.

11. **Model training (0.45):** C++ supervisor → Python worker → synthetic admission → training → checkpoint → inference preview is connected. Synthetic validation loss improvements are pipeline smoke signals, not evidence of reasoning improvement or real-corpus readiness. Real-source authorization, item-level quality, contamination audit and a sealed real-data manifest remain blocked.

12. **Persistence/recovery (0.75):** SQLite restart preserves experiences, representations, beliefs, predictions, decision traces, capability invocations and now immutable goal revisions/utility profiles; the integrated goal scenario revises a goal in one process and proves the next cognition process uses revision 2. Durable worker/task-run lifecycle, supervisor/worker identity, start-gate release, stale-supervisor recovery, process-group cleanup, boot-identity mismatch and incomplete-identity recovery are also tested. Full crash recovery, automatic retry/lease renewal semantics, resource quotas, Android/Termux execution and cross-device continuity remain incomplete.

13. **Security/privacy/rights (0.65):** sensitive evidence is excluded before capability discovery and prompt inclusion; private feedback is rejected from shared learning; private-only memory does not enter capability results; prompt injection is escaped; strategy feedback requires matching prediction provenance; legacy and foreign-subsystem rows are excluded; worker environment is allowlisted. Cross-store TOCTOU, source rights and item-level quality remain open.

14. **Independent assurance (0.15):** Builder negative controls are extensive, but no Independent Reviewer verdict or Blind Fresh Tester report is recorded for exact code/test SHA `d72bbfe92179537268fd476b173a0d997a003575`. Builder CI is not independent verification.

## Exact-head CI and behavioral evidence

- C++ Core [48515489590](https://github.com/methaneex-oss/AURIONS/actions/runs/48515489590): **SUCCESS**, four configurations × 17/17 CTest = 68/68 (GCC Ubuntu 22.04, GCC Ubuntu 24.04, GCC ASan+UBSan Ubuntu 24.04, Clang Ubuntu 24.04). The new goal store and real cognition goal-valuation assertions pass in all four configurations.
- Model/training + synthetic worker [48515489771](https://github.com/methaneex-oss/AURIONS/actions/runs/48515489771): **SUCCESS**. Provider runtime 20 passed + 19 subtests; Python suite 188 passed + 22 subtests; C++ 17/17; model/causal-mask/training/checkpoint validation; admitted-candidate cognition preview; real C++ supervisor→Python worker→synthetic admission/training→checkpoint→local inference; quarantined artifact publication.
- Schema validation [48515502678](https://github.com/methaneex-oss/AURIONS/actions/runs/48515502678): **SUCCESS**; all schema/DDL and governance-contract steps passed. All three SQLite stores and 22 ordered DDL files executed; foreign-key/integrity checks and migration invariants passed. Host-only; Android/Termux and cross-store runtime behavior remain unverified.
- Integrated `AURIONS_BRAIN_EVAL_JSON` from C++ matrix logs: clean-memory control 0 observations/representations/beliefs; seeded decision 7 observations, 4 representations, 1 belief; success/failure feedback changes later strategy; reversed-feedback control changes it oppositely; process restart; changed public cloud context 0 local and 1 transferred public trial (posterior 2/3); supported/disputed belief control; runtime memory-search capability execution; zero initial evidence → three post-capability evidence items; one observation, one representation, one belief; private marker not leaked; zero private invocations; empty search causes abstention; unknown capability invocation count 0; repeated invocation blocked.
- Capability prompt integrity: SHA-256 digests match captured initial and follow-up prompt bytes; the digests differ after capability result injection and strategy reselection.
- Synthetic artifact ID `16389760991` was downloaded and independently re-hashed. GitHub ZIP digest and recomputed ZIP SHA-256 both equal `92ba3c671e6df2a6f726b717a59cf06bc16895dad9e46bae262395d5dac1a32b`. Candidate payload SHA-256 `5cddbd1c128e187ca1c612dd5267b5a0cf2e3929349860023e302bc41d84a268`; baseline payload SHA-256 `e5abb324a9e748b358d91ad1454b602c6c7c06adab4bfb5a704e61c222b8b4c9`. Both load via `torch.load(weights_only=True)` and both report `candidate_status=quarantined`, `activation_eligible=false`. The candidate's final validation loss is 12.6854559779 (initial 31.7071990967), held-out loss 12.6691893339. Separate 60-step synthetic smoke held-out loss 30.6094501019→2.8043698967; reload logit delta 0.0. No real-corpus training or checkpoint activation occurred.

## Highest-impact remaining work

1. General capability discovery and safe execution beyond one compiled-in read-only adapter, including independently verified effect receipts and reliability learning.
2. General appraisal, attention allocation and multi-objective/resource-aware decision control.
3. Trusted outcome evaluation beyond caller-classified labels.
4. Reasoning and transfer on genuinely held-out tasks and changed environments.
5. Exact-SHA Independent Reviewer and Blind Fresh Tester verdicts; correct findings and rerun.
6. Source-level rights authorization, item-level quality, contamination review and canonical admission before real-corpus training.
7. Android/Termux runtime verification, crash/restore and multi-device continuity.

No merge, deployment, checkpoint activation, real-source admission, real-corpus training or Director acceptance is implied.


## Goal-directed valuation evidence — product SHA `169fa36e741a93fbf0f6040cee057880f608ffe5`

- Source: `core/cpp/src/goal_store.cpp`, `core/cpp/include/aurions/goal_store.hpp`, `core/cpp/src/strategy_store.cpp`, `core/cpp/src/main.cpp`.
- Tests: `core/cpp/tests/goal_store_integration.cpp` and the real cognition-path extension in `core/cpp/tests/cognition_chat_integration.py`.
- Machine-readable `AURIONS_GOAL_EVAL_JSON` is emitted in all four compiler/sanitizer jobs: goal revision 1 with attention score 0.6 selects `strategy:clarify_or_abstain`; after a separate-process revision to 2, the next cognition turn selects `strategy:answer_with_evidence` with expected utility 0.5; unrelated context has an empty goal ID; revision 2 survives process restart.
- Negative controls: paused goals do not receive attention; stale revisions, out-of-range priority/utility and duplicate utility profiles are rejected; unrelated context does not inherit the goal.
- This is Builder CI evidence, not an Independent Reviewer or Blind Fresh Tester verdict.


### Exact artifact verification at product SHA `169fa36e741a93fbf0f6040cee057880f608ffe5`

The Builder workflow artifact `16389760991` was downloaded and inspected outside the workflow runner. Recomputed ZIP SHA-256 `92ba3c671e6df2a6f726b717a59cf06bc16895dad9e46bae262395d5dac1a32b` exactly matches GitHub artifact metadata. The archive contains the admitted candidate, synthetic baseline and preview benchmark. Both checkpoint payloads were loaded with `weights_only=True`; both are quarantined and non-activatable. Candidate payload SHA-256 is `5cddbd1c128e187ca1c612dd5267b5a0cf2e3929349860023e302bc41d84a268`; baseline payload SHA-256 is `e5abb324a9e748b358d91ad1454b602c6c7c06adab4bfb5a704e61c222b8b4c9`. This is independent artifact-integrity checking by the Builder, not an Independent Reviewer verdict.
