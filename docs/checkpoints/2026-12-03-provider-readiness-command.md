# AURIONS Capability Sprint — Provider Readiness Command

**Date:** 2026-12-03
**Branch:** `impl/experience-continuity`
**Implementation HEAD:** `c0b0275e5c75f3180fb8152abb860599da43ac6d`
**Base inspected:** `cea24ae6eff6684dd5b4ecf238f8ff31060b0b5c`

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

## Validation

A source review caught and corrected a credential handoff defect in the first implementation: the child process cleared its environment before reading the selected credential. The corrected version snapshots the selected value before `clearenv()` and passes only that value into the child.

- Exact diff inspected against base: 4 commits, 4 changed files.
- No local compiler/test environment available in this automation run.
- CI must verify C++ compilation and the new integration test.
- Live provider, Android and Termux validation remain blocked.

## Five review passes

1. Functional/correctness: completed by source inspection and targeted integration-test design.
2. Architecture/product: completed; this is a direct usability improvement at the existing product entry point.
3. Security/privacy/reliability: completed; selected credential only, no prompt, bounded output/runtime, no raw error-body forwarding.
4. Test/CI/reproducibility: implementation complete; CI result pending.
5. Hostile fresh review: completed; malformed/unknown failures remain bounded, and cloud checks cannot be run without explicit opt-in.

## Next bounded objective

After CI settles, expose provider-check result details in a concise onboarding/startup path and add a real local loopback smoke test when a local model endpoint is available; otherwise keep the live-test blocker explicit.
