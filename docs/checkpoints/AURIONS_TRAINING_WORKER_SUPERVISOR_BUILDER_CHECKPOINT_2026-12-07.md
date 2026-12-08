# AURIONS Training Worker Supervisor — Builder Checkpoint

**Date:** 2026-12-07  
**Branch:** `impl/aurions-training-worker-supervisor-20261207`  
**Exact code/workflow HEAD:** `e6565f7bbb0cf037d17a418486ce794bd758f4be`  
**Dependency:** PR #50 at `5f28ad1f670ea37758796cea033f64b8be7e80cf` (draft, open, unmerged)

## Objective

Connect the Python dataset-admission/training worker to the C++ AURIONS task-run control plane without making the model itself the owner of AURIONS identity, memory, or live cognitive state.

## Implemented

- Added `aurions model train` to the C++ CLI.
- The C++ supervisor creates a durable task-run record, transitions it through queued/running/completed/failed/cancelled, and stores the content-addressed checkpoint URI on completion.
- Launches `aurions_ml.training_worker` directly with `posix_spawnp`; no shell command is constructed.
- Passes a minimal environment allowlist rather than inheriting credentials and unrelated environment variables.
- Uses a dedicated process group, bounded stdout/stderr capture (1 MiB each), a caller-supplied timeout, and SIGINT/SIGTERM cancellation handling.
- Requires a versioned worker result contract and rejects any result that does not prove `candidate_status=quarantined`, `activation_eligible=false`, and a valid content-addressed checkpoint URI.
- Python worker output now includes schema version, worker job reference and explicit completion status.
- Added C++ lifecycle tests for success, failure, timeout, cancellation, secret-environment isolation, artifact reference persistence, and rejection of an activatable candidate result.
- Added a true C++ → Python worker → admission → training → checkpoint → C++ inference-preview synthetic end-to-end workflow step.

## Exact-head verification

### C++ Core

Workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47717835189

- GCC / Ubuntu 22.04: PASS
- GCC / Ubuntu 24.04: PASS
- GCC / ASan + UBSan / Ubuntu 24.04: PASS
- Clang / Ubuntu 24.04: PASS
- 14/14 CTest cases passed in each matrix job (56 successful executions across the four configurations).

### Model and training workflow

Workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47717835344

- Provider runtime tests: 19 passed, 18 subtests passed.
- Full Python suite: 180 passed, 21 subtests passed.
- C++ configure/build and CTest: PASS, 14/14.
- Existing C++ cognition preview using a quarantined candidate: PASS.
- New C++-supervised training end-to-end test: PASS.
- Synthetic smoke training and local inference: PASS.
- Quarantined artifacts published successfully.

### Actual supervised synthetic-training result

The new end-to-end test built canonical temporary governance and memory databases using the repository's real SQLite migrations and synthetic test-fixture records. It then invoked the C++ supervisor, which launched the actual Python training worker. The worker revalidated admission, persisted the admission decision, trained the AURIONS-owned model component, wrote a content-addressed checkpoint, and returned the versioned result.

Observed result:
- Task run: `12495ca1-4af7-4842-8f8e-67c5af69bcf9`
- Admission: `ce37b378-88e3-4c0b-b6b9-163c9e48c86a`
- Checkpoint SHA-256: `0018c986dd79925b2801938ba877c21bd6d3fea05d3b838680b0334b8b5f5ab0`
- Initial validation loss: `31.6984806060791`
- Final validation loss: `12.743523359298706`
- Final held-out loss: `12.667510747909546`
- Candidate state: `quarantined`
- Activation eligible: `false`
- The same checkpoint then loaded through the C++ model-preview path and remained quarantined.

This is a synthetic-fixture proof of the complete execution path and measurable loss reduction. It is **not** real-corpus training, general reasoning validation, or proof of production model quality.

## AURIONS architecture boundary

AURIONS remains the cognitive system. Persistent experiences, representations, beliefs, strategy feedback and outcome-based adaptation are held in the C++ cognitive/persistence layer. The owned language model is one trainable component. A training run changes candidate model parameters; it does not automatically rewrite AURIONS memory, identity, beliefs, policy, or active model state. The candidate must remain quarantined until separate evaluation and activation gates are implemented and accepted.

## Remaining blockers / limitations

1. PR #50 Independent Reviewer verdict on its exact head remains outstanding.
2. The current source set still has source-specific rights/quality decisions and final sealed real-corpus admission outstanding. Independent artifact hashes prove byte integrity, not rights or semantic correctness.
3. No real-corpus training has started. The successful run above uses synthetic fixture records only.
4. Supervisor crash recovery/reconciliation, automatic retry, heartbeat/lease renewal and resource quotas beyond thread limits and timeout are not implemented.
5. The supervisor is POSIX-oriented; Windows process supervision is not implemented or tested.
6. No candidate activation or automatic swap into live cognition is implemented.
7. No full model-quality benchmark or broad generalization claim is supported by this tiny baseline.

## Governance state

- No merge, rebase, deployment, model activation, source admission, or real-data training was performed.
- PR #50 remains draft/open/unmerged.
- This branch is a stacked implementation branch based on PR #50; it is not merged into `main`.
- Independent Reviewer and Blind Fresh Tester requests are required for this new supervisor delta before clearance.


## Builder hardening pass — 2026-12-07

**Code/test target:** `d5ed62dba83c2ecd1e6ce03ea25f404892f2675c`

A second self-review found additional failure-path and result-contract gaps in the C++ supervisor. The Builder corrected them:

- `posix_spawn_file_actions_init` and `posix_spawnattr_init` are now handled separately; a partially initialized spawn configuration is cleaned up.
- Every spawn file-action and attribute configuration call is checked. Any setup failure closes descriptors, records a failed task run, and stops before worker launch.
- Nonblocking pipe configuration is checked instead of silently continuing with potentially blocking reads.
- SIGINT and SIGTERM handler installation is checked. A partial signal-handler installation is rolled back, the child process group is terminated, and the task run is marked failed.
- The worker result check now requires the exact schema version, exact task-run/worker-job reference, completed status, non-empty admission ID, quarantined/non-activatable candidate flags, a content-addressed checkpoint URI, and a checkpoint digest matching the URI digest.
- Added regression cases for missing admission ID, mismatched worker reference, URI/digest mismatch, stdout overflow, and cancellation of a worker that has spawned a descendant process.

### Exact-head verification

- C++ Core workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47779106062 — all four configurations completed successfully: GCC Ubuntu 22.04, GCC Ubuntu 24.04, GCC ASan+UBSan Ubuntu 24.04, and Clang Ubuntu 24.04. Each ran the CTest suite successfully.
- Model/training workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/47779106093 — provider runtime, full Python model/training suite, C++ build, quarantined-candidate cognition preview, expanded supervisor lifecycle integration, real synthetic admission/training E2E, checkpoint production, local inference and artifact publication all completed successfully.
- The expanded supervisor lifecycle test is registered as `aurions.training.worker_supervision`; the exact-head C++ matrix exercised it under GCC, Clang and ASan/UBSan.
- The synthetic end-to-end training test remains a fixture-only proof of dispatch/admission/training/checkpoint/inference wiring. It does not authorize or represent real-corpus training.

### Current limitations remain

Supervisor crash recovery/reconciliation, retry policy, heartbeat/lease renewal, OS-level CPU/memory quotas, and non-POSIX process supervision remain unimplemented. The result contract is checked against the trusted in-repository worker's serialized output; it is not a general-purpose hostile-process protocol or a substitute for independent security review.

PR #52 remains draft/open/unmerged and stacked on PR #50. Independent Reviewer and Blind Fresh Tester reports for the new exact head are still required. No source authorization, real-data admission, real-corpus training, checkpoint activation, merge, or rebase has occurred.


## Executable-path hardening — 2026-12-07

**Exact code/test SHA:** `59afd2ea0e68223142f719cf643f85b96ba5c00d`.

A further self-review identified that `posix_spawnp` resolved the caller-supplied Python executable through inherited `PATH`. The supervisor now:
- Requires Python to be an absolute path to a regular executable file.
- Uses `posix_spawn` with that exact path; it no longer performs PATH lookup.
- Supplies a fixed minimal worker `PATH=/usr/bin:/bin`, rather than inheriting the caller's PATH.
- Rejects a relative executable path before creating a task-run record.
- Adds a regression test for this preflight rejection.

### Exact-head verification

- C++ Core run https://github.com/methaneex-oss/AURIONS/actions/runs/47779749173: all four matrix jobs SUCCESS (GCC Ubuntu 22.04, GCC Ubuntu 24.04, GCC ASan+UBSan Ubuntu 24.04, Clang Ubuntu 24.04). Each ran **14/14 CTest cases**, including the expanded worker-supervision test.
- Model/training run https://github.com/methaneex-oss/AURIONS/actions/runs/47779749097: SUCCESS. Provider runtime **19 passed + 18 subtests**; full Python suite **180 passed + 21 subtests**; C++ build/CTest **14/14**; C++ cognition preview, supervised worker lifecycle, synthetic admission/training E2E, checkpoint load, C++ preview and artifact publication all passed.
- Exact synthetic E2E output:
  - Task run: `5da81f4d-70b1-4172-aec4-37ff7c5f64f0`
  - Admission: `5d7327eb-b1cd-47dd-b46c-b36e4ec151dc`
  - Checkpoint SHA-256: `69eee3df1aeccf151f002cdc85b5667827c65f0b0d828709a2c684922e317cdb`
  - Validation loss: `31.6984806060791` → `12.743523359298706`
  - Final held-out loss: `12.667510747909546`
  - Candidate: `quarantined`; `activation_eligible=false`.

This remains a synthetic fixture run only. No real-source admission, real-corpus training, checkpoint activation, merge or rebase occurred. Supervisor crash recovery, retry, heartbeat/lease, OS resource quotas and non-POSIX support remain explicit limitations.

## Append-only task-run transition integrity — 2026-12-08

**Implementation/test target:** `6f957a7de38c044b28ef77a102673a7243aa951c`.

The durable task-run transition ledger now has SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers that abort with an explicit immutable-history error. Store initialization installs the triggers with `IF NOT EXISTS`, including when opening an existing schema-v1 database. The C++ lifecycle integration test now simulates an existing schema-v1 database by dropping the triggers, reopens it through `TaskRunStore`, and verifies that initialization reinstalls the triggers. It then attempts direct SQL UPDATE and DELETE operations and requires both to fail specifically with the immutable-history error. The subsequent store-reopen assertions confirm the original transition count remains intact.

This is append-only protection against ordinary SQL row mutation. It is not cryptographic tamper evidence and does not protect against an actor able to alter the SQLite schema or replace the database file.

### Verification status

- The C++ and model workflows triggered for the immediately preceding implementation commit were cancelled when overlapping workflow attempts superseded them.
- Reruns of those earlier workflows are in progress, but their checkout SHA predates the schema-v1 migration regression test.
- The exact final implementation/test SHA above has not yet received a completed CI result. Do not treat this change as tested until a fresh exact-head run completes.

### Remaining blockers

Supervisor crash recovery and stale-running-run reconciliation are still not implemented. The transition ledger can represent a run as `lost` and require an explicit reconciliation reference before resuming it, but the supervisor does not yet automatically detect and reconcile abandoned running tasks. Retry policy, leases/heartbeat, OS resource quotas and non-POSIX supervision also remain open. No merge, activation, deployment or real-corpus training occurred.
