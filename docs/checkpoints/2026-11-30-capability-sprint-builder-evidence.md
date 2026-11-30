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
| 5 — Personal context | `d8e6b291bb179e5aea5155a7e6bd2c082436f20a` | #35 | Python suite: 62 passed, 10 subtests passed at prior head `c3336acc44c5c94af40cfd813eb0ff16506e0d1a`; latest subject/scope isolation correction and regression test are **pending CI**; prior CI failed only on stale provenance expectation, corrected in latest commit. | Partial pending latest CI |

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
