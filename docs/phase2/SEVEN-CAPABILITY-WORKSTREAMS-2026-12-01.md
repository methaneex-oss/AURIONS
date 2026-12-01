# AURIONS Phase 2 — Seven Capability Workstreams

**Authorization:** Project Director, 2026-12-01; Issue #41  
**Builder checkpoint:** 2026-12-01  
**Status:** Baseline reconciliation / execution plan. No source implementation or runtime acceptance is claimed by this document.

## Authority and boundaries

Issue #41 authorizes pursuit of seven workstreams. This authorization does not authorize merge, baseline adoption, destructive data operations, protected-governance changes, donor adoption/retirement, or architecture redesign. Work remains isolated in objective-specific branches and PRs. Accepted Capability Sprint outcomes are preserved.

## Baseline evidence (repository inspection)

- Repository default branch: `main`.
- Main README still describes the initial WP-00 foundation and points to planning status.
- PR #39 (checkpoint) is **open, draft, unmerged**; head `b46485fc2867b9bcf516b0277ccb4c9b7cbbaedf`; base `impl/experience-continuity` at `39865304b91aeb80f72d3dc8cf91e731cb2e76bd`. Its one changed file is a capability-sprint checkpoint document.
- Capability PRs #33, #35–#38 are separate open work branches; the bounded sprint acceptance is recorded on PR #39 and issue #40. This does not make their code part of `main`.
- Comparing `main` to `impl/experience-continuity` returns **diverged**, 1,583 commits ahead / 18 behind, with 216 changed files. The checkpoint branch is likewise diverged from main. These compare counts are evidence of history divergence, not a merge recommendation.
- PR #1 and PR #2 remain open/draft/unmerged. PR #2's planning record contains additional unresolved implementation and owner gates. Therefore neither `main` nor any capability branch is designated here as the integrated production baseline.

## Immediate reconciliation requirements

1. Preserve the exact accepted sprint checkpoint and Director decisions; don't merge PR #39 or capability PRs automatically.
2. Identify a Director-approved integration baseline and document its exact SHA, parent lineage and acceptance boundaries before integrating runtime code.
3. Reconcile README and status records only after the baseline decision; do not use a status-only change to imply implementation.
4. Review each capability PR's current exact head and CI status before reusing it. The documented accepted heads are historical references; branch heads may have moved.
5. Establish a clean, reproducible checkout/build/test path. GitHub connector file edits do not provide a local checkout or direct execution environment; until a runner or checkout is available, execution evidence must come from exact-head CI, not Builder claims.

## Seven workstreams

### WS-1 — Model foundation
**Target:** operational, reproducible model lifecycle from configuration and safe loading through inference, training job admission, worker execution, checkpoint save/resume and artifacts.  
**First objective:** MF-01 inventory and end-to-end pathway proof; use the existing model/checkpoint/resource-bound work instead of rebuilding.  
**Acceptance:** exact SHA, clean checkout, documented commands, real worker lifecycle, checkpoint round-trip, failure/recovery evidence, safe bounds, resource/device measurements. Synthetic smoke tests are explicitly distinct from useful model competence and real-corpus training.

### WS-2 — Learning and competence
**Target:** repeatable, held-out evaluation and evidence that training/experience improves performance over baseline.  
**Acceptance:** predeclared tasks/metrics, leakage controls, baseline vs candidate, held-out split, reproducible experiment lineage, regression and resource report. Negative results are valid; no improvement claim without measured evidence.

### WS-3 — Integrated cognitive loop
**Target:** runnable vertical cycle: experience/event → representation/context → memory/belief → prediction → prediction error → valuation/attention → decision → permitted action → observed outcome → persistent future behavior.  
**Acceptance:** integration test demonstrates an experience changes a later choice in a fresh process/session, without hardcoded stimulus-response mappings; provenance and state recovery verified. Strategy-feedback selector alone is not the full cognitive loop.

### WS-4 — Execution reliability
**Target:** safe action intent, authorization, idempotency, audit, effect and outcome finalization; recovery across process termination and uncertain external effects.  
**Acceptance:** kill/restart at defined transaction points, verify pending intent reconciliation and no duplicate effects, authorization denial, audit integrity, least-privilege action scope. Any executor expansion requires separate scope and permission.

### WS-5 — Offline/distributed continuity
**Target:** production-oriented transport and multi-device continuity, including authenticated peer identity, enrollment, keys/rotation/revocation, sync filtering, idempotency, conflict semantics and recovery.  
**Acceptance:** two independently running nodes, real transport, offline/online recovery, replay/duplicate/reordered/conflict/fault tests, key lifecycle and policy enforcement. Simulated envelope exchange is not production sync.

### WS-6 — Personal context and consent
**Target:** scoped context persistence with provenance, isolation, explicit grants, revocation, authorized deletion/erasure, indexes/backups/synced copies lifecycle and audit.  
**Acceptance:** deny-by-default tests; cross-scope isolation; revocation races; deletion propagation and recovery; verify data is no longer retrievable from stores/indexes/backups according to the approved retention policy. No destructive erasure until policy and authority are explicit.

### WS-7 — Adaptive strategy
**Target:** evaluate and improve strategy selection beyond the current bounded UCB selector only where evidence warrants.  
**Acceptance:** task-specific baseline, controlled feedback, context isolation, held-out tests, stable persistence, regression and manipulation-resistant feedback handling. Do not call this general reasoning unless broader competence is independently demonstrated.

## Dependency order and parallelism

- WS-1 provides model/training/evaluation substrate for WS-2.
- WS-3 consumes model and memory interfaces but can begin with a bounded non-model vertical proof.
- WS-4 is a prerequisite for safe real-world action use by WS-3.
- WS-5 depends on stable event/persistence/trust contracts; transport and cryptographic identity should not be bolted onto a simulation without contract review.
- WS-6 must define deletion/consent guarantees before personal data is synchronized.
- WS-7 uses WS-2 evaluation harness and WS-3 feedback evidence.

Parallelize analysis and independent test design, not incompatible runtime edits. Integration occurs only after a selected baseline and interfaces are established.

## Builder completion and independent gate

For each objective: inspect current code and tests at exact SHA → bounded implementation → run focused and regression tests → self-review → correct and repeat until Builder finds no unresolved Builder-fixable defect → record exact evidence and limitations → request Independent Reviewer and Blind Fresh Tester on exact SHA. No merge, baseline adoption, activation or acceptance is implied.

## Current execution limitation

At this checkpoint, connected GitHub tools allow repository inspection and file/branch/commit/PR operations, but no local checkout, compiler or test execution is available in this environment. This is a real blocker to code-level self-test here. Do not manufacture test evidence. The next implementation step must be performed through a verified runner/checkout path, or verified via exact-head CI after changes. This limitation is not permission to treat documentation as completion.

## Change log

- 2026-12-01: recorded Director authorization and reconciled open/unmerged branch topology. Initial checkpoint only; seven capabilities remain implementation/evidence objectives.
