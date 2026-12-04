# AURIONS Capability Sprint — Builder Evidence Checkpoint (2026-11-30)

**Role:** Project Builder  
**Base / no-merge boundary:** `impl/experience-continuity` at `39865304b91aeb80f72d3dc8cf91e731cb2e76bd`  
**Status:** Builder implementation slices committed to isolated branches and draft PRs. Independent review and Blind Fresh Tester are requested but not yet returned. No merge or acceptance.

## Track evidence

| Track | Head | PR | Builder tests | Builder status |
|---|---|---|---|---|
| 1 — Model foundation | `17b9d8ec181ad56c1c5ef0d2454627b81a989f01` | #38 | Python suite: 60 passed, 10 subtests passed. New invalid-control test: 1 passed. | Partial |
| 2 — Cognitive strategy feedback | `dc9c21a79a47b8689b928f349bb0ff558f5d047f` | #33 | Python suite: 59 passed, 10 subtests passed. | Bounded slice previously independently CLEAR; tester execution limitation remains documented |
| 3 — Controlled execution | `c4bcbc737dbf138c3ff288b846afe4ef9a6a769d` | #36 | Python suite: 63 passed, 10 subtests passed at prior head `42374c9aaf5293577ce5b5b32d883ca2828d0df8`; latest changes add dry-run no-directory regression and cross-instance idempotency serialization; cloud sandbox is blocked by 402 snapshot-storage quota. Latest head CI run 46519972030 is IN PROGRESS; previous run failed and root-cause fixes are included in latest commits. | Partial pending rerun |
| 4 — Distributed continuity | `45c569b97f83feb8ef89b85be8f6a497fdf058c8` | #37 | Python suite: 61 passed, 10 subtests passed. | Builder tests clear for simulated offline event exchange |
| 5 — Personal context | `d8e6b291bb179e5aea5155a7e6bd2c082436f20a` | #35 | Latest head CI run 46520147562 **SUCCESS**: Python suite **63 passed, 10 subtests passed**, C++ build/CTest passed. Subject/scope isolation correction verified; previous stale-provenance assertion fixed. | Partial pending latest CI |

GitHub Actions run status on the PR heads at checkpoint: PR #33 run 46430989891 SUCCESS; PR #35 run 46517772050 SUCCESS; PR #37 run 46517381681 SUCCESS; PR #38 run 46517474448 SUCCESS; PR #36 latest run 46519291263 IN PROGRESS (latest Track 3 patch). The #36 CI result is not yet known. PR #39 documentation-only branch has no run.

All full-suite runs used `PYTHONPATH=ml/python python3 -m pytest ml/python/tests -q`. Environment emitted a non-blocking PyTorch warning that NumPy is unavailable.

## Implemented bounded slices

### Track 1
Training worker validates steps (2–500) and seed (0–4294967295) before dataset admission/persistence side effects. Invalid CLI values fail fast. This does **not** prove real licensed corpus pretraining, useful language competence, production dispatch, or target-device performance.

### Track 2
Existing persistent outcome-feedback selector demonstrates bounded strategy changes from caller-provided feedback. It is not general reasoning, cognition, or model training. Independent Reviewer previously marked this slice CLEAR. Blind tester's behavioral/static verdict was CLEAR but binary execution was constrained by missing SQLite development headers.

### Track 3
Only registered `append_note` exists. Caller authorization and allowlist both required; dry-run defaults true; workspace-relative target; symlink components and path escapes rejected; payload/file size caps; idempotency key and SQLite audit. No shell, network, Android control, arbitrary code, or broad file-write permission. This is a controlled primitive, not autonomous action dispatch.

### Track 4
Versioned signed envelope; HMAC-SHA256 with caller-provided shared key; event ID, origin, sequence, digest; durable event/outbox; duplicate and sequence collision checks; out-of-order ingest with stable event ordering. Tests simulate two peers offline and exchange messages. No actual transport, peer discovery, key lifecycle/rotation, or deployed multi-device sync.

### Track 5
Scoped capture/retrieval consent ledger, audit history, revocation, input validation, and retrieval bounds. Revocation blocks gated operations; existing content is **not erased**. No correction/deletion integration with underlying experience storage or complete user consent UI lifecycle.

## Independent gate

Requests for Independent Reviewer and Blind Fresh Tester were posted on PRs #35–#38. Independent testing must use latest PR heads. PRs remain draft and unmerged. Reports must cite exact tested head, commands, evidence, defects, limitations, and verdict (CLEAR / PARTIALLY CLEAR / NOT CLEAR).

Track 2 prior report is retained as bounded evidence, not expanded into a whole-system claim.

## Project Director decisions

No new Director decision is requested yet. The final gate is blocked on independent evidence. No baseline selection, donor adoption/retirement/deletion, runtime acceptance, merge, or wider foundation acceptance is implied by this checkpoint.


---

## Builder remediation update — post Independent Reviewer findings (2026-12-01)

Independent Reviewer report returned **PARTIALLY CLEAR overall**. Track 1 PARTIALLY CLEAR, Track 2 CLEAR (bounded selector only), Tracks 3–5 PARTIALLY CLEAR. Confirmed findings IR-T3-01, IR-T4-01/02, IR-T5-01/02 were assigned to Builder correction.

### Corrected exact heads and verification

| Track | Corrected head | CI run | Python tests | C++ |
|---|---|---|---|---|
| 3 — Controlled executor | `e43f83fc772f2cd46bc2bc67cab271ff6f51781a` | 46535174488 | 66 passed, 10 subtests passed | Build + CTest success |
| 4 — Offline sync | `4a09e322b826d1ea7209377ca9a05ff56ab6a4e7` | 46535067498 | 63 passed, 10 subtests passed | Build + CTest success |
| 5 — Consent / scoped context | `94bdec61034663d6ed5b3053b80d8c9c6c1cab52` | 46534977143 | 65 passed, 10 subtests passed | Build + CTest success |

All above exact-head Actions runs concluded SUCCESS.

### Builder corrections

**Track 3:** Durable `pending` intent is committed before authorized filesystem action; audit finalization records completed/failed. Crash/finalization failure leaves a durable pending record, and idempotent retry does not repeat the uncertain effect. Added audit-table migration preserving existing records and failure-injection/schema migration tests. This is a two-phase intent/confirm pattern, not atomic filesystem+SQLite commit. Path/symlink TOCTOU remains residual.

**Track 4:** Sequence allocation is inside `BEGIN IMMEDIATE`; ingest duplicate/collision checks and insertion share a transaction; connection access and critical sections support concurrent calls. Added multi-connection concurrent publisher and same-envelope ingest tests. A first run exposed SQLite thread-affinity errors; correction was applied and latest exact-head CI is green.

**Track 5:** Consent decision and gated store operation are held inside a ledger transaction, serializing revocation against capture/retrieval. Grant/revoke/guard are locally locked. Retrieval candidate search uses a hashed scope token before user-query filtering, avoiding unrelated-scope candidate starvation. Added mixed-scope and revoke-vs-in-flight capture tests. Retrieval remains bounded to 100 candidates/results and the underlying store candidate cap; it is not paginated or exhaustive. Revocation still does not erase stored content.

### Builder self-review status and independent gate

Builder re-review of the corrected source found no additional Builder-resolvable defect within the bounded PR scope. The limitations above remain explicit; they are not claimed solved.

Independent Reviewer re-review and Blind Fresh Tester requests were posted to PRs #35, #36, and #37 against the exact SHAs above. Their evidence is **pending**. No acceptance, merge, baseline selection, donor adoption/retirement, or runtime/foundation acceptance is authorized or implied.


## Project Director final-gate decisions — 2026-12-01

The Project Director selected the recommended decisions:

- **D1-A:** Track 1 accepted as PARTIALLY CLEAR; remains open for future model-foundation competence work.
- **D2-A:** Track 2 accepted and closed within its independently verified bounded strategy-feedback scope.
- **D3-A:** Track 3 accepted with documented non-blocking residuals.
- **D4-A:** Track 4 accepted as a bounded demo protocol, not production multi-device sync.
- **D5-A:** Track 5 accepted with documented non-blocking residuals.
- **D6-A:** Accept the capability sprint with documented limitations.

Independent Reviewer + Blind Fresh Tester re-review (2026-12-01) confirmed Tracks 3–5 **CLEAR WITH NON-BLOCKING RESIDUALS** on the corrected exact heads listed above. Track 1 remains PARTIALLY CLEAR; Track 2 remains CLEAR within bounded scope. No Critical or High defects were identified in corrected Tracks 3–5. Full process-kill testing, heavier concurrency stress, and broader independent execution were not performed; those residuals remain documented.

### Deferred upgrade preservation

Future upgrades are explicitly **not abandoned or forgotten**. Tracking issue #40, “Capability Sprint — Preserve Deferred Upgrades and Residuals Backlog,” preserves the deferred work for future Project Director prioritization:
- Track 1: meaningful corpus/training pipeline, worker-dispatched training, competence benchmarks, target-device feasibility.
- Track 3: genuine process-kill crash recovery tests; any executor expansion remains separately authorized.
- Track 4: production transport/device integration, peer identity and key management/rotation, stronger concurrency/recovery stress.
- Track 5: authorized deletion/erasure lifecycle and stronger retrieval completeness/pagination guarantees.
- Track 2: any expansion beyond bounded UCB selection must be separately scoped and evaluated.

Issue #40 is a backlog record only; it does not authorize implementation or scope expansion. No merge, baseline adoption, donor adoption/retirement, or wider system acceptance is authorized by these decisions.

**Final Gate decision recorded: ACCEPT WITH DOCUMENTED LIMITATIONS.** This is sprint-level acceptance only, not a claim that AURIONS as a whole is complete or that all future capabilities are implemented.
