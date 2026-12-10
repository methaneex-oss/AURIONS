# AURIONS Foundation Assurance Matrix — 2026-12-09

**Assessment:** Builder evidence only; not independent verification or Director acceptance.  
**Product code/test SHA:** `276a8ea568a5a4995f0224ab22a76e635cd8bb08`  
**PR #52 documentation HEAD at assessment:** `276a8ea568a5a4995f0224ab22a76e635cd8bb08`  
**PR #50 exact head:** `63fd9fff323c8e327ba6d51f24f0f5c6f7880667`

## Result

**45.5 / 100 capability-weighted evidence assurance. The 75% target is NOT achieved.** The shortfall is 29.5 weighted points. This is a measure of reproducible behavioral evidence for the stated foundation, not code completion, intelligence, or real-world readiness.

Scoring scale: 0.00 = no working evidence; 0.25 = interface or isolated component evidence; 0.50 = bounded behavior tested but integration/controls incomplete; 0.75 = integrated repeatable behavior with meaningful negative controls; 1.00 = independently verified integrated behavior across materially different contexts. Weighted assurance = sum(weight × score); weights total 100. Documentation, line count, mocked behavior, isolated tests, and synthetic-only results cannot establish unrelated capabilities.

| # | Dimension | Weight | Evidence score | Points |
|---:|---|---:|---:|---:|
| 1 | Integrated cognitive loop/orchestration | 12 | 0.65 | 7.80 |
| 2 | Experience representation/context | 7 | 0.65 | 4.55 |
| 3 | Persistent memory/evidence retrieval | 8 | 0.75 | 6.00 |
| 4 | Belief revision/contradiction handling | 6 | 0.45 | 2.70 |
| 5 | Prediction/uncertainty/error detection | 6 | 0.45 | 2.70 |
| 6 | Valuation/attention/decision selection | 6 | 0.20 | 1.20 |
| 7 | Action/capability discovery/execution | 12 | 0.10 | 1.20 |
| 8 | Outcome evaluation/cognitive adaptation | 8 | 0.55 | 4.40 |
| 9 | Reasoning/knowledge/transfer | 8 | 0.20 | 1.60 |
| 10 | Multi-provider orchestration/AURIONS identity | 5 | 0.55 | 2.75 |
| 11 | Owned-model training/evaluation/governance | 5 | 0.45 | 2.25 |
| 12 | Persistence/replay/recovery/multi-environment continuity | 6 | 0.65 | 3.90 |
| 13 | Security/provenance/privacy/rights/authority | 7 | 0.55 | 3.85 |
| 14 | Independent verification/leakage/contamination controls | 4 | 0.15 | 0.60 |
| | **Total** | **100** | | **45.50** |

## Evidence and limitations

1. **Integrated loop (0.65):** `core/cpp/tests/cognition_chat_integration.py` exercises the real C++ chat orchestration path: experience/representation/belief retrieval, strategy discovery/selection, provider instruction dispatch, decision trace/prediction persistence, explicit feedback, later strategy change, restart, changed public route and reversed-feedback control. The provider is deterministic and does not establish reasoning quality.

2. **Experience/context (0.65):** `experience_store.cpp`, `representation_store.cpp`, `memory_context.cpp` and the integration tests prove source-linked representations, bounded prompt construction, sensitivity filtering and omission accounting. Search remains lexical; semantic quality and broad modalities are unproven.

3. **Persistent memory (0.75):** SQLite process restarts preserve experiences, representations, beliefs, predictions, decision traces and strategy outcomes. Prompt record IDs and belief revision references are checked against persisted trace IDs. Long-horizon consolidation is incomplete.

4. **Beliefs (0.45):** belief creation, evidence attachment and revision persistence are tested in `belief_store.cpp` and its integration suite. Systematic contradiction adjudication and calibrated revision policies are not demonstrated.

5. **Prediction (0.45):** strategy prediction, posterior/Brier recording, evaluated status and failed-provider prediction cancellation exist in `strategy_store.cpp`. General world-state prediction and uncertainty calibration are absent.

6. **Valuation/attention (0.20):** empirical strategy selection/UCB is present. General appraisal, competing-goal valuation, attention allocation and resource-aware prioritization are not demonstrated.

7. **Capabilities (0.10):** only a bounded two-entry response-policy catalog is integrated. It has privacy-scope discovery and allowlisted provider-instruction dispatch. Unknown executors now fail closed and their newly created predictions are cancelled, preventing orphaned feedback targets. The general open-world capability descriptor, affordance/means discovery, arbitrary safe tool invocation, device interaction and cross-environment skill execution are not implemented. Architecture documents and schemas are not runtime evidence.

8. **Outcome/adaptation (0.55):** the fixture oracle scores observed provider responses; success/failure and reversed-feedback controls change later strategy selection. Production feedback remains caller-classified; no autonomous evaluator is established.

9. **Reasoning/transfer (0.20):** changed public local→cloud context receives aggregate public strategy history (0 local trials, 1 transferred trial, posterior 2/3). This is route-level strategy transfer, not broad reasoning, causal learning or transfer to a genuinely new environment.

10. **Providers (0.55):** provider runtime tests and process invocation are exercised, with provider identity recorded. Real-provider parity, failover quality and independent validation are incomplete.

11. **Model training (0.45):** C++ supervisor→Python worker→synthetic admission→training→checkpoint→inference preview is connected. On the exact code/test SHA, supervised validation loss fell 31.7071990967→12.6854559779 and held-out loss was 12.6691893339. A separate 60-step synthetic smoke held-out loss fell 30.6094501019→2.8043698967, with reload logit delta 0.0. These are pipeline smoke signals, not reasoning improvement or real-corpus readiness.

12. **Persistence/recovery (0.65):** SQLite restart and durable worker/task-run lifecycle, supervisor/worker identity, start-gate release, stale-supervisor recovery, process-group cleanup, boot-identity mismatch and incomplete-identity recovery are tested. Supervisor signal-handler and output-pipe nonblocking setup now complete before gate release; the integration test verifies both captured pipes are nonblocking at the release boundary. Full crash recovery, automatic retry/lease renewal semantics, resource quotas, Windows and cross-device continuity remain incomplete.

13. **Security/privacy/rights (0.55):** sensitive evidence is excluded before strategy discovery and prompt inclusion; private feedback is rejected from shared learning; prompt injection is escaped; strategy feedback requires matching prediction provenance; legacy and foreign-subsystem rows are excluded; worker environment is allowlisted. Caller-classified feedback, cross-store TOCTOU, source rights and item-level quality remain open.

14. **Independent assurance (0.15):** Builder negative controls include clean memory, private evidence, public-only scope, reversed outcomes, legacy-row/foreign-subsystem rejection, unknown-executor cancellation, worker failure/cancellation, pre-release setup ordering and synthetic-only quarantine. No Independent Reviewer or Blind Fresh Tester verdict is recorded for exact code/test SHA `276a8ea...`. Historical PR #50 blind testing applies to an older SHA, not current `63fd9ff...`.

## Exact evidence

- Product code/test SHA: `276a8ea568a5a4995f0224ab22a76e635cd8bb08`; PR #52 is draft/open/unmerged.
- C++ Core [48272807535](https://github.com/methaneex-oss/AURIONS/actions/runs/48272807535): **SUCCESS**, four configurations × 15/15 CTest = 60/60 (GCC 22.04, GCC 24.04, Clang, GCC ASan+UBSan). The 17.12-second worker-supervision integration test passed in the model workflow; the C++ matrix's worker-supervision test passed in all four configurations.
- Model/training + supervised synthetic worker [48272807467](https://github.com/methaneex-oss/AURIONS/actions/runs/48272807467): **SUCCESS**; provider runtime 20 passed + 19 subtests; Python suite 188 passed + 22 subtests; C++ 15/15; cognition preview; supervisor→worker→synthetic admission/training; checkpoint reload/inference; artifact publication.
- Schema validation [48272817282](https://github.com/methaneex-oss/AURIONS/actions/runs/48272817282): **SUCCESS**.
- Integrated `AURIONS_BRAIN_EVAL_JSON` is emitted in all four C++ matrix jobs: clean-memory control 0 observations/representations/beliefs; seeded decision 6 observations, 5 representations, 1 belief; success/failure feedback changes later strategy; reversed feedback changes it in the opposite direction; process restart between decisions; changed public cloud route uses 0 local and 1 transferred public trial (posterior 2/3); private-only capability discovery is excluded from private context.
- New unknown-executor negative control: unknown executor is rejected, the associated prediction is cancelled, and zero open strategy predictions remain.
- Worker start-gate hardening: output pipes are made nonblocking and SIGINT/SIGTERM handlers installed before the one-byte gate release; the integration interposer verifies both captured read pipes are nonblocking at the gate-write boundary. File-action close ordering also protects FD 3 from accidental closure/aliasing.
- Synthetic supervised task run: validation loss 31.7071990967 → 12.6854559779; held-out loss 12.6691893339. This validates the pipeline, not general reasoning capability.
- Context preview benchmark: 158,848 parameters; 2,048-token context; 1,589.025 ms child-process latency; 363,776 KiB peak RSS; 1 observation and 1 belief included; 2 sensitive and 1 unverified records omitted; no budget omission.
- Artifact 16267543459 downloaded and independently re-hashed: ZIP SHA-256 `3cbe1a134e2a441ba37617adf18df16718168b29b71e59a2ad0cdfa69fd86fde`, exact match to GitHub metadata. Candidate payload SHA-256 `af1c7597b895d87d5ea7e528a4885cec6c2c040366dc39f3e569132b1487646a`; baseline payload SHA-256 `e5abb324a9e748b358d91ad1454b602c6c7c06adab4bfb5a704e61c222b8b4c9`. Both payloads load via `torch.load(weights_only=True)`; both explicitly report `candidate_status=quarantined` and `activation_eligible=false`. Candidate lineage identifies `synthetic_generation`, `test-fixture:source-one` and `synthetic-test-terms`.
- PR #50 exact head `63fd9fff323c8e327ba6d51f24f0f5c6f7880667`; model workflow [48058716084](https://github.com/methaneex-oss/AURIONS/actions/runs/48058716084) passed. This does not establish source rights or real-corpus readiness.

## Highest-impact work remaining

1. General capability discovery/execution (12 weight points): durable runtime descriptors, evidence-derived discovery, preconditions, authority checks, allowlisted invocation, observable effects and reliability learning, integrated with cognition.
2. General appraisal/valuation/attention and resource-aware decision control.
3. Trusted outcome evaluation bound to observable execution/receipt evidence, beyond caller-supplied labels.
4. Reasoning and transfer on genuinely changed/held-out tasks and environments.
5. Exact-SHA independent review and blind fresh testing; correct findings and repeat.
6. Source-level rights authorization, item-level quality, contamination review, canonical admission and sealed manifest before real-corpus training.

No merge, deployment, checkpoint activation, real-source admission, real-corpus training or Director acceptance is implied.
