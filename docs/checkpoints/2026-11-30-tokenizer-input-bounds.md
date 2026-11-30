# AURIONS Capability Sprint Checkpoint — 2026-11-30

**Branch:** `impl/experience-continuity`
**HEAD:** `ac89c54d85fbda07ba07786e904cb9f558175f96`
**Objective completed in this run:** Harden owned-model tokenizer input bounds.

## Changes

- `ml/python/aurions_ml/model.py`
  - Added `ByteBPETokenizer.MAX_INPUT_BYTES = 16,777,216`.
  - `ByteBPETokenizer.train()` now rejects UTF-8 training text above the bound before sequence construction.
  - `ByteBPETokenizer.encode()` now rejects UTF-8 input above the bound before token allocation/merge passes.
- `ml/python/tests/test_model_smoke.py`
  - Added regression coverage for oversized training and encoding input.

## Why this objective

The BPE implementation had expansion-size protections for checkpoint metadata but no bound on raw training/encoding input. A malicious or accidental multi-gigabyte text input could allocate large byte/token sequences before downstream context limits were reached. The new bound aligns raw input admission with the tokenizer's existing 16 MiB internal expansion budget. This is a safety/resource correction, not a model-quality claim.

## Evidence

- Prior exact-head C++ workflow for `f9c5b7c`: SUCCESS, run `46257118312`.
- Prior exact-head model-baseline workflow for `f9c5b7c`: SUCCESS, run `46257118340`.
- New model-baseline run for `d2ab3255`: cancelled by the subsequent test commit.
- Current exact-head C++ run for `ac89c54`: pending, run `46385737804`.
- Current exact-head model-baseline run for `ac89c54`: queued, run `46385737807`.
- Local test execution was unavailable in this run.

## Five review passes

1. Functional/correctness: completed source review; bounds are checked before sequence/token allocation. Regression tests cover both train and encode paths.
2. Architecture/product: completed; bounded change improves robustness without introducing a new abstraction or changing model semantics.
3. Security/privacy/reliability: completed; prevents unbounded tokenizer memory work from untrusted/oversized text. No secrets or network behavior changed.
4. Test/CI/reproducibility: implemented regression test and triggered both CI workflows. Final exact-head results remain pending.
5. Hostile fresh review: completed; residual concern is that the 16 MiB limit is an engineering resource bound, not a user-configurable policy. It is intentionally conservative and far above current inference context limits.

## Release state

- Provider configuration and route policy: implemented, CI-tested on prior exact heads, live endpoint unverified.
- C++ cognition chat: implemented, deterministic fake-provider tested, live provider and Android/Termux unverified.
- Cross-process memory/context recall: implemented/tested in repository CI.
- Owned model training smoke path: implemented/tested on prior exact heads; current exact-head CI pending.
- Tokenizer input admission: implemented; current exact-head CI pending.
- Research/tools/OS action loop: missing.
- Durable goal/task cognition loop: partial and not user-ready.
- Independent reviewer and blind fresh tester: not completed.

## Next bounded objective

After exact-head CI settles, inspect and correct the C++ provider-process timeout versus the Python provider runtime's configured timeout/retry budget. Current evidence suggests the fixed C++ 185-second outer deadline may be inconsistent with configured provider retries and timeouts. Do not claim a fix until the budget is derived and tested.
