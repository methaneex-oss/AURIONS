# AURIONS Provider Timeout-Budget Sprint

**Date:** 2026-12-01
**Branch:** `impl/experience-continuity`
**Checkpoint HEAD:** `225d9dddf7bc743cf8d132279cba228837b2eeba`
**Objective:** Make local/cloud provider retries obey one coherent end-to-end timeout budget.

## Live startup evidence

- Repository: `methaneex-oss/AURIONS`
- Working branch: `impl/experience-continuity`
- Existing open draft PR #42 is documentation-only on a different work branch; this sprint did not modify, merge, or retarget it.
- Prior exact-head source/test work is present through the tokenizer and provider-reliability checkpoints.
- No local build/test environment was available in this run.

## Research and decision

Python `urllib.request` applies a timeout to blocking operations for an individual request attempt, not automatically to a whole retry sequence. Current API reliability guidance recommends limiting both attempts and total retry time, and treating a cancellation/deadline separately from retryable HTTP failures.

Sources:
- https://docs.python.org/3/library/urllib.request.html
- https://developers.openai.com/api/docs/guides/rate-limits
- https://developers.openai.com/api/docs/guides/agents-api/errors

Decision:
- Keep the existing stdlib provider runtime.
- Add an explicit `total_timeout_seconds` configuration, default 180 seconds and bounded to 1–180.
- Require total timeout >= per-attempt timeout.
- Clamp each attempt timeout to remaining total budget.
- Clamp retry backoff and Retry-After delay to remaining total budget.
- Keep the C++ provider launcher outer deadline at 185 seconds, giving a small process/teardown margin above the provider's 180-second maximum.

## Changes

- `ml/python/aurions_ml/provider_runtime.py`
  - accepted `total_timeout_seconds`
  - validates range and relationship to `timeout_seconds`
  - enforces one monotonic total deadline across attempts and backoff
  - exposes total timeout in `--check` diagnostics
- `ml/python/tests/test_provider_runtime.py`
  - invalid total-timeout relationship test
  - attempt/backoff clamping regression test
  - diagnostics output coverage
- `ml/python/examples/provider-openai-compatible.json`
  - documents `total_timeout_seconds`
- `README.md`
  - documents end-to-end timeout semantics

## Acceptance criteria

1. A retry sequence cannot exceed configured total timeout.
2. Per-attempt timeout is reduced when only part of the total budget remains.
3. Backoff and Retry-After cannot sleep beyond the remaining budget.
4. Existing non-transient/auth/redirect handling remains unchanged.
5. C++ outer process deadline remains longer than the provider's maximum configured total deadline.

## Evidence

- Source edits were applied sequentially with exact-file replacement and repository SHA checks.
- Current branch HEAD is `225d9dddf7bc743cf8d132279cba228837b2eeba`.
- Exact-head CI results must be rechecked after this checkpoint commit. No live provider endpoint was available.

## Five review passes

1. Functional/correctness: completed by source inspection and targeted regression additions. The deadline is monotonic and shared by attempt, backoff and Retry-After handling.
2. Architecture/product: completed. This fixes a real reliability mismatch without adding dependencies or a new provider abstraction.
3. Security/privacy/reliability: completed. Deadline logic does not expose credentials; auth/configuration errors remain non-retryable; redirect blocking remains unchanged.
4. Test/CI/reproducibility: implementation complete; exact-head CI pending. Local execution unavailable.
5. Hostile fresh review: completed. Remaining concern is that the C++ outer timeout is still a fixed 185 seconds rather than derived from config. It is intentionally kept above the provider's maximum allowed 180-second total budget; if that maximum changes, the two values must be updated together.

## Release impact

- Provider configuration: stronger, tested-only until exact-head CI passes.
- Retry behavior: implemented with total deadline, live endpoint unverified.
- Cognition chat: uses the provider runtime, so it inherits the bounded total budget.
- Android/Termux: still unverified.
- Research/tools/OS operations: not implemented in this slice.
- Independent reviewer and blind fresh tester: not completed.

## Next bounded objective

Recheck exact-head CI. If green, add a user-facing provider failure classification in the C++ chat path so timeout, authentication, transient exhaustion, malformed response and route-policy failures are distinguishable without leaking provider details.
