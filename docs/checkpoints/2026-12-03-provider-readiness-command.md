# AURIONS Capability Sprint — Provider Readiness Command

**Date:** 2026-12-03; verification update 2026-12-04  
**Branch:** `impl/experience-continuity`  
**Checkpoint evidence predecessor:** `90b4dea8bd6645624d89320b98be3ae3b71a250a`  
**Provider-check implementation commit:** `e03c22d115ab3efc408a84c46b2d916dd519e402`  
**Base inspected:** `e876a591714ea0883b05179662a189b79384aa65`

## Objective

Expose the existing Python provider `--check` diagnostic through the actual C++ AURIONS CLI so a user can validate route, configuration and credential availability before sending a prompt.

## Changes

- `core/cpp/src/main.cpp`
  - Added `cognition provider-check`.
  - Spawns the same isolated Python runtime boundary used by chat.
  - Passes only the selected credential environment variable.
  - Enforces local/cloud route syntax and explicit cloud opt-in.
  - Bounds diagnostic output to 64 KiB and runtime to 10 seconds.
  - Returns sanitized readiness JSON on success.
  - Returns bounded diagnostics for credential/authentication, route and configuration failures.
- `core/cpp/tests/provider_check_integration.py`
  - Covers successful local readiness check.
  - Covers cloud opt-in denial.
  - Covers bad credential and missing credential diagnostics.
- `CMakeLists.txt`
  - Registers the new integration test.
- `README.md`
  - Documents the command and its limits.

## Research / decision

The existing Python runtime already had a no-network `--check` path. Two integration options were considered:

1. Ask users to invoke Python directly: lower implementation cost, but inconsistent with the primary C++ product entry point and harder to use on target devices.
2. Expose the check through the C++ CLI: small bounded wrapper cost, consistent onboarding, same credential/route boundary as chat.

Option 2 was selected. The wrapper does not implement a second provider validator; it delegates to the existing Python validator, avoiding semantic drift.

## Acceptance criteria

- `aurions cognition provider-check ...` is reachable from the built CLI.
- It makes no provider request and accepts no prompt.
- It honors local/cloud route rules and explicit cloud opt-in.
- It never prints credential values or raw provider error bodies.
- It returns non-zero on invalid configuration or missing/bad credentials.
- Integration test is registered in CTest.

## Validation — 2026-12-04

A source review caught and corrected a credential handoff defect in the first implementation: the child process cleared its environment before reading the selected credential. The corrected version snapshots the selected value before `clearenv()` and passes only that value into the child.

A subsequent exact-head CI run initially failed because the new handler was not wired into `run_cognition` and the handler used incorrect `argc`/`argv` positions. The failure was reproduced; the dispatch and argument positions were corrected in `e03c22d115ab3efc408a84c46b2d916dd519e402`.

**Owned-model baseline workflow:** [run 47293259922](https://github.com/methaneex-oss/AURIONS/actions/runs/47293259922), exact implementation commit `e03c22d115ab3efc408a84c46b2d916dd519e402` — **SUCCESS**.
- Provider runtime tests: **19 passed, 18 subtests passed**.
- Full ML Python suite: **62 passed, 18 subtests passed**.
- C++ CTest: **13/13 passed**, including `aurions.cognition.provider_check`.
- C++ to admitted-candidate cognition preview completed.
- Synthetic smoke training completed: **60 steps**, **59,728 parameters**; held-out synthetic loss changed from **30.6094501** to **2.8043700**; checkpoint reload max-logit delta **0.0**.
- The smoke result explicitly reports `artifact_kind=synthetic-training-smoke-only`, `candidate_status=quarantined`, and `activation_eligible=false`.
- Published artifact: `aurions-quarantined-model-checkpoints`, artifact ID `15821156324`, 2,463,822 bytes; retention expiry **2026-12-18 07:58 UTC**.

**C++ Core workflow on the checkpoint evidence predecessor:** [run 47293286656](https://github.com/methaneex-oss/AURIONS/actions/runs/47293286656), commit `90b4dea8bd6645624d89320b98be3ae3b71a250a` — **SUCCESS** across four build/test matrix jobs; CTest reported **13/13 passed**. That predecessor changed only checkpoint documentation relative to the provider-check implementation commit. This checkpoint update is also documentation-only; no source code changed.

The earlier C++ Core run [47293259773](https://github.com/methaneex-oss/AURIONS/actions/runs/47293259773) was cancelled during dependency installation; the later run above completed successfully.

## Training evidence boundary and remaining blocker

The 2026-12-04 run completed the repository's synthetic training smoke, not production or meaningful real-corpus pretraining. The synthetic corpus is generated inside `ml/python/aurions_ml/smoke_train.py`; its loss reduction proves only that the tiny randomly initialized model can optimize this fixture and reload its checkpoint.

The admitted-candidate path also uses controlled test fixtures in CI. The candidate remains quarantined and non-activatable.

**Real-corpus training remains BLOCKED:** no licensed real corpus has been admitted through a rights/provenance manifest. No meaningful language competence, general reasoning, production-scale training, target-device feasibility, live provider request, Android or Termux validation is claimed. Dataset acquisition, retention and model-training approval remain separate decisions.

## Five review passes

1. Functional/correctness: completed by source inspection and targeted integration-test design.
2. Architecture/product: completed; this is a direct usability improvement at the existing product entry point.
3. Security/privacy/reliability: completed; selected credential only, no prompt, bounded output/runtime, no raw error-body forwarding.
4. Test/CI/reproducibility: **PASS** for the corrected implementation commit and the current branch C++ Core head, with the evidence boundaries above.
5. Hostile fresh review: completed; malformed/unknown failures remain bounded, and cloud checks cannot be run without explicit opt-in.

## Next bounded objective

For real model training, first identify and authorize a genuinely licensed multilingual/multi-domain corpus, preserve source/license/provenance and processing lineage, create disjoint train/validation/held-out splits, and pass the existing admission gate. Do not substitute the synthetic fixture or promote the quarantined smoke checkpoint. Provider startup/onboarding details and a real local loopback smoke test remain separate work; the latter requires an available local model endpoint.
