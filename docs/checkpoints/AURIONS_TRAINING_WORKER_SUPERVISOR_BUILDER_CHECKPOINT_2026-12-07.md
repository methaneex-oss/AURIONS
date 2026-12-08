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

## Transition-ledger and task-record integrity hardening — 2026-12-08

**Exact code/test SHA:** `5264b0b2bac985e0e6585e8d40eff976f8ba3f1d`.

The task-run store now installs four SQLite integrity triggers:
1. Transition rows cannot be updated.
2. Transition rows cannot be deleted.
3. A task-run state/revision update requires a previously appended transition row matching the exact prior state/revision and new state/revision.
4. Task-run records cannot be deleted.

The C++ lifecycle integration test simulates a legacy schema-v1 database by dropping all four triggers, reopens it through `TaskRunStore`, verifies all triggers are reinstalled, then attempts direct SQL transition-row UPDATE/DELETE, task-run state/revision mutation without a matching event, and task-run deletion. All four operations must fail with their specific integrity error. Normal C++ lifecycle operations, revision checks, lost-run reconciliation, persistence/restart and cancellation/failure-reference behavior remain tested.

### Exact-head verification — SHA 5264b0b

- C++ Core workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/48030219155 — **SUCCESS** across GCC Ubuntu 22.04, GCC Ubuntu 24.04, Clang Ubuntu 24.04, and GCC ASan+UBSan Ubuntu 24.04. Each passed **15/15 CTest tests** (60/60 total). The task-run lifecycle integrity/migration test passed in all four configurations. No ASan/UBSan finding was reported.
- Model/training workflow: https://github.com/methaneex-oss/AURIONS/actions/runs/48030219135 — **SUCCESS**.
  - Provider tests: **19 passed + 18 subtests**.
  - Full Python suite: **180 passed + 21 subtests**.
  - C++ build/CTest: **15/15 passed**, including the task-run integrity test.
  - C++ cognition preview: PASS; one public observation and one belief included, two sensitive items and one unverified belief omitted; candidate remains quarantined.
  - C++ supervisor → synthetic admission → 30-step training → checkpoint → C++ preview: PASS. Task run `f862bb95-c341-4a67-8892-6df494bf22c2`; admission `5bc6aee3-a0d7-45c1-bb9c-408c2db838b3`; checkpoint SHA-256 `1fa6b726e3a844ae9881cbef9dbe22c8e01002de87f786f9544b1fb0677d5331`; validation loss `31.69848084449768` → `12.743523478507996`; held-out loss `12.667510509490967`. Candidate remained quarantined and non-activatable.
  - Separate 60-step synthetic smoke training and local checkpoint inference: PASS. Held-out loss `30.609450101852417` → `2.804369956254959`; max reload logit delta `0.0`. Artifact kind explicitly `synthetic-training-smoke-only`.
- Published artifact ID `16153718264`, size 2,463,303 bytes. Downloaded and independently recomputed ZIP SHA-256 `a031c7090565d455ed31c0fd9fae5372f9dd2e3b5d19557e2604b09c977c216e`, matching GitHub's artifact digest exactly.
- Both checkpoint payloads loaded with `torch.load(weights_only=True)`. The admitted-candidate lineage explicitly records `acquisition_method=synthetic_generation`, `origin_ref=test-fixture:source-one`, and `license_or_terms_ref=synthetic-test-terms`; both checkpoints state `candidate_status=quarantined` and `activation_eligible=false`.

The four triggers are protection against ordinary SQL mutation, not cryptographic tamper evidence against an actor able to alter the schema or replace the database. They do not implement supervisor crash recovery.

### Remaining blockers / governance

Supervisor parent-crash recovery and automatic stale-running reconciliation, retries, leases/heartbeat, OS resource quotas and non-POSIX supervision remain incomplete. Independent Reviewer and Blind Fresh Tester verdicts for this exact head remain outstanding. No real-source authorization, real-corpus admission/training, checkpoint activation, merge, rebase or deployment occurred. PR #52 remains draft/open/unmerged.

## Nonterminal task-run inventory — 2026-12-08

**Exact code/test SHA:** `f649a2d7884460801484dbb01b6c70dcc8b83faa`.

Added `TaskRunStore::list_nonterminal()`, returning queued/running/paused/blocked/lost runs in deterministic creation order. Added `aurions task list <database>`, which emits one JSON object per line (NDJSON) for each unresolved task run. This gives the next recovery component an explicit, supported way to discover durable unresolved work without knowing task-run IDs or querying SQLite internals. The C++ store integration test verifies completed tasks are excluded and a reconciled running task is returned. The CLI integration test verifies the returned ID and state.

### Exact-head verification — SHA f649a2d

- C++ Core [48031118862](https://github.com/methaneex-oss/AURIONS/actions/runs/48031118862): **SUCCESS** across GCC 22.04, GCC 24.04, Clang 24.04 and GCC ASan+UBSan 24.04; 15/15 tests each, 60/60 total. Both `aurions.task_run.lifecycle` and `aurions.task_run.cli` passed in all four configurations.
- Model/training [48031118654](https://github.com/methaneex-oss/AURIONS/actions/runs/48031118654): **SUCCESS**. Provider 19 + 18 subtests; Python 180 + 21 subtests; C++ 15/15; cognition preview; supervised synthetic training; checkpoint reload/inference; artifact upload all passed.
- Supervised synthetic run: 30 steps; task `5de4f4e7-c8fb-4e2f-9feb-0385eb31dc65`; admission `1b7d9c72-3129-4e16-a39b-5ef351611c05`; checkpoint SHA-256 `7bdb8e504597cb7c52f3e549c8d6e7134348e87d8c4d583489ae0a2a4504eb97`; validation loss `31.6984806060791` → `12.743523359298706`; held-out loss `12.667510509490967`. Candidate remained quarantined and non-activatable.
- Synthetic smoke: 60 steps; held-out loss `30.609450101852417` → `2.804369956254959`; reload logit delta `0.0`.
- Artifact ID `16153383334`, size 2,463,356 bytes. Downloaded and independently hashed: `e1336172d5071bad36539803be08a04899845462df4dc4a84c1a58ffab90358d`, matching GitHub's artifact digest. Both checkpoints were loaded with `torch.load(weights_only=True)`; both remained quarantined/non-activatable. The admitted-candidate lineage identifies `synthetic_generation`, `test-fixture:source-one`, and `synthetic-test-terms`.

### Remaining recovery gap

The inventory primitive does not detect abandoned supervisors, identify/terminate orphan worker process groups, reconcile stale running tasks, or restart work. It must not be mistaken for crash recovery. Those remain the next execution-reliability target, alongside retry policy, leases/heartbeat, OS resource quotas and non-POSIX supervision. Independent Reviewer and Blind Fresh Tester verdicts remain outstanding. No real-corpus training, activation, merge or deployment occurred.

## Supervisor crash recovery — 2026-12-08

**Exact code/test SHA:** `511d28305ed7349041b4e836340d8fa53676d0d0`.

The task-run store is now schema v2. New `task_run_execution` rows persist supervisor PID + Linux process start ticks, then worker PID + start ticks + process-group ID. Registration is revision/state checked. Existing schema-v1 task databases migrate transactionally by creating the execution table and advancing `PRAGMA user_version` to 2; schema versions newer than 2 are rejected.

The supervisor records its own identity while the task is queued, transitions to running, spawns the worker in its own process group, then records the worker identity before it starts consuming output. If identity registration fails, it kills the worker and fails the task rather than continuing without recovery metadata.

Recovery is available explicitly via `aurions task recover <database>` and automatically at the start of a new supervised `model train` invocation. It enumerates nonterminal runs, compares persisted supervisor PID/start ticks against Linux `/proc`, leaves the same live process untouched, and treats unverifiable live PIDs as active (fail closed). For an abandoned supervisor, it validates the worker PID/start ticks/process group, terminates the recorded worker group with SIGTERM then SIGKILL if needed, ignores zombie-only groups as terminated, and transitions the task to `lost` with a durable `supervisor_crash_recovery` event. It never resumes a lost task automatically. Legacy/unregistered runs are left untouched for explicit operator reconciliation.

This recovery implementation is Linux-specific because process identity verification uses `/proc`. On systems without Linux `/proc`, supervised training continues without automatic process-identity recovery and the explicit recovery command refuses to modify task state. A live but hung supervisor is not detected; heartbeat/lease expiry, retry orchestration, OS resource quotas and non-POSIX process supervision remain incomplete.

### Crash-recovery regression

The integration test starts a fake worker that records its PID and sleeps, waits until both supervisor and worker identities are durably registered, sends SIGKILL to the supervisor, then invokes `task recover` from a fresh process. It asserts:
- the orphan worker process group is terminated;
- the durable task transitions from `running` to `lost`;
- the recovery output identifies the run and confirms group termination;
- a second recovery is idempotent and returns no recovered runs;
- the task remains `lost` and is not automatically restarted.

### Exact-head verification — SHA 511d283

- C++ Core [48032995133](https://github.com/methaneex-oss/AURIONS/actions/runs/48032995133): **SUCCESS** across GCC 22.04, GCC 24.04, Clang 24.04 and GCC ASan+UBSan 24.04. All four passed **15/15 CTest tests (60/60 executions)**. The new process-crash recovery integration passed in every configuration, including ASan/UBSan.
- Model/training [48032995121](https://github.com/methaneex-oss/AURIONS/actions/runs/48032995121): **SUCCESS**. Provider 19 + 18 subtests; Python 180 + 21 subtests; C++ 15/15; cognition preview; supervised synthetic admission/training; checkpoint reload/inference; artifact publication all passed.
- Supervised synthetic training: 30 steps; task `ce9f0468-aedc-4565-b6a9-621ad3da8c61`; admission `01c9b60e-2e8a-468f-9b8c-9f9981dd6a7d`; checkpoint SHA-256 `a910cb57e758a7b07901f574edf7a6b45f3458de7fa2385680943c415606c9ff`; validation loss `31.6984806060791` → `12.743523359298706`; held-out loss `12.667510509490967`. Candidate remained quarantined/non-activatable.
- Separate synthetic smoke training: 60 steps; held-out loss `30.609450101852417` → `2.804369956254959`; checkpoint reload logit delta `0.0`.
- Artifact ID `16155995672`, size 2,463,349 bytes. Downloaded and independently hashed: `3b257b7cc36a54a8bb8c124f47288140ea35187376aa524752834cd7bd49adc9`, matching GitHub's artifact digest. Both checkpoint payloads loaded with `torch.load(weights_only=True)`; both remain quarantined/non-activatable. Dataset-trained checkpoint lineage explicitly identifies `synthetic_generation`, `test-fixture:source-one`, and `synthetic-test-terms`.

### Remaining limitations

No lease/heartbeat or recovery of a live-but-hung supervisor; no automatic retry or restart; no OS CPU/memory quota; no non-Linux recovery. A task with no persisted process identity (legacy or crash before identity registration) is not guessed at or modified. Independent Reviewer and Blind Fresh Tester verdicts remain outstanding. No real-corpus admission/training, checkpoint activation, merge or deployment occurred.

## Boot-scoped process identity and cross-reboot safety — 2026-12-08

**Exact code/test SHA:** `7f51871e1688bd489c01d9d54be561372f9ffe8f`.

The task-run schema is now **v3**. Every supervisor execution record stores the Linux boot UUID from `/proc/sys/kernel/random/boot_id` alongside PID and process start ticks. Recovery compares the recorded boot UUID before inspecting or signalling any PID:
- Same boot: require matching PID start ticks and worker process-group identity before termination.
- Different boot: treat the old processes as gone because a reboot ended them; mark the task `lost` without signalling any current process that may have reused the same PID/PGID.
- Legacy v2 records receive an explicit all-zero boot-ID sentinel during migration and are left untouched for operator reconciliation because their original boot cannot be established.
- Existing v1 databases create the new execution table directly with boot identity; v2 databases add the column transactionally. Versions newer than v3 are rejected.

Added a regression that creates an unrelated live worker process in its own process group, records a different boot UUID against that PID/PGID, runs recovery, and verifies the task is marked lost while the unrelated process remains alive. This specifically guards against cross-reboot PID/PGID reuse signalling.

### Exact-head verification — SHA 7f51871

- C++ Core [48034558332](https://github.com/methaneex-oss/AURIONS/actions/runs/48034558332): **SUCCESS** across GCC 22.04, GCC 24.04, Clang 24.04 and GCC ASan+UBSan 24.04. All four passed 15/15 CTest (60/60 total), including schema-v1/v2 migration, execution identity persistence, supervisor SIGKILL recovery, worker-group cleanup, boot-ID mismatch safety and idempotent recovery.
- Model/training [48034558139](https://github.com/methaneex-oss/AURIONS/actions/runs/48034558139): **SUCCESS**. Provider 19 + 18 subtests; Python 180 + 21 subtests; C++ 15/15; cognition preview; supervised synthetic admission/training; checkpoint reload/inference; artifact upload.
- Supervised synthetic training: 30 steps; task `6a26e23b-5776-452b-aa60-52e2b373a991`; admission `b85e8822-fc09-4b6a-bca3-cad956a6a51e`; checkpoint SHA-256 `6276862a420ab2a7675dcaa2854318bf109a0abb3670a53b4997330de568941b`; validation loss `31.69848084449768` → `12.743523478507996`; held-out loss `12.667510509490967`. Candidate remained quarantined/non-activatable.
- Artifact ID `16156425814`, size 2,463,302 bytes. Downloaded and independently hashed: `1691c64aa6c738ad9e3ecf079ba64f09690a9b2d5beee64e70a6c54f51e73fda`, matching GitHub metadata. Both checkpoint payloads loaded with `torch.load(weights_only=True)`; both remain quarantined/non-activatable. Candidate lineage explicitly records synthetic generation, `test-fixture:source-one`, and `synthetic-test-terms`.

### Remaining limitations

Recovery still does not detect a live-but-hung supervisor (no heartbeat/lease), does not automatically retry/restart a lost task, and has no OS resource quotas or non-Linux implementation. Legacy v2 records without boot identity are deliberately not guessed at. Independent Reviewer and Blind Fresh Tester verdicts remain outstanding. No real-corpus admission/training, checkpoint activation, merge or deployment occurred.


## Integrated cognition, retrieval and supervised-training verification — 2026-12-08

**Current PR #52 HEAD:** `c26803f2175618304d0fdf8fcc7eb6658f1f7791`.

### Exact-head CI

- C++ Core [48058881921](https://github.com/methaneex-oss/AURIONS/actions/runs/48058881921): **SUCCESS** across GCC 22.04, GCC 24.04, Clang 24.04 and GCC ASan+UBSan 24.04. Each configuration passed **15/15 CTest tests**, 60/60 total executions. The durable-chat, integrated persistence/learning, worker-supervision, BM25 and automatic representation tests passed in all four configurations.
- Model/training [48058881927](https://github.com/methaneex-oss/AURIONS/actions/runs/48058881927): **SUCCESS**. Provider suite: 20 passed, 19 subtests. Full Python suite: 184 passed, 22 subtests. C++ build, real C++ to quarantined-candidate cognition preview, synthetic supervised C++ worker end-to-end, checkpoint reload/inference and artifact publication all passed.

### Cognitive-path additions

**BM25 experience retrieval:** the bounded lexical candidate set (at most 500 recent candidates) is now ranked by term rarity, frequency and document-length normalization rather than raw substring hit counts. Metadata-only matches receive a small ranking contribution below content evidence. The regression inserts an older concise record and a newer verbose record containing the same single term and verifies that the concise evidence ranks higher. This is improved lexical retrieval, not semantic/vector retrieval.

**Optional automatic interaction representation:** `cognition chat ... [--auto-represent] --stdin` can invoke the configured provider a second time to produce a structured interaction representation. Output is bounded and validated against a strict schema; each claim requires an exact evidence substring from its declared speaker, and salient terms must occur in the supplied interaction. The representation is attached to the user experience, labelled as an unverified provider interpretation, and explicitly cannot update beliefs automatically. Extraction has a 30-second timeout. Invalid output is rejected without discarding the answer. The integration test verifies persistence and malformed-output rejection. This is opt-in and still depends on the configured provider; real-provider semantic quality has not been independently evaluated.

Decision traces now preserve provider model identity, representation status/ID, included evidence identifiers and omitted-evidence counters (sensitive, unverified, overall budget and representation budget). The integration test checks the counters in the durable trace against the response packet.

### Supervised training evidence — synthetic fixtures only

The exact-head C++ supervisor-to-Python-worker run succeeded using a synthetic admission fixture:
- task run: `d197991b-1028-4f2f-abb2-4aa41672bade`
- admission: `87393f67-18d5-4d76-96a8-6433e8de4541`
- checkpoint SHA-256: `ea7b1c91bd6fcf8b9d6b6b392a0e203ec7bc5c95c3265fa9c0a92d859d4e9ac1`
- validation loss: `31.707199096679688` → `12.685455977916718`
- held-out loss: `12.66918933391571`
- candidate status: quarantined; activation eligible: false.

Separate synthetic smoke training ran 60 steps: held-out loss `30.609450101852417` → `2.8043698966503143`; checkpoint reload logit delta `0.0`. These results demonstrate the synthetic execution and reload path only. They are not real-corpus training, general reasoning evaluation, or production-quality evidence.

Artifact ID `16166097867`, size 2,463,489 bytes, ZIP SHA-256 `c7cd4a10a83ec2c07e7ce9f0ac3d5b74dbfb09b4d8b8ba593ef2c5a41fb81711`. I downloaded it independently and recomputed the ZIP digest; it matched GitHub's artifact digest. Both checkpoint payloads loaded locally with `torch.load(weights_only=True)`. The purported dataset-trained candidate's lineage explicitly identifies `synthetic_generation`, `test-fixture:source-one`, and `synthetic-test-terms`; it is a synthetic test fixture, not a candidate trained on Foundation Corpus v1. Both checkpoints remain quarantined and non-activatable.

### Recovery status correction

The earlier sections above that say heartbeat/lease support is absent are superseded by the current code. The current supervisor loop updates a durable heartbeat every 2 seconds; recovery treats a matching supervisor identity with a heartbeat age of at most 30 seconds as live. On lease expiry, recovery verifies PID/start-ticks/boot identity, terminates the supervisor and recorded worker process group where safe, and transitions abandoned runs to `lost`. This remains Linux `/proc`-specific and is covered by the SIGKILL/orphan-worker and cross-reboot PID/PGID reuse tests.

**Still incomplete:** automatic retry/restart; OS CPU/memory quotas; non-Linux process supervision/recovery; recovery for legacy records without process identity (left untouched); full multi-provider registry/selection/fallback orchestration; semantic retrieval; automatic contradiction discovery; real-provider representation-quality evaluation; real-corpus admission/training; independent reviewer and blind fresh tester verdicts. No merge, activation or deployment occurred.
