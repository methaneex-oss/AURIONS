# AURIONS Capability Sprint — Provider Error Surface

**Date:** 2026-12-02
**Branch:** `impl/experience-continuity`
**Implementation HEAD:** `8092080ed35b4fe78de2da09f7e2b4afd7d542b8`
**Scope:** Safe, user-actionable provider failure categories for the C++ `cognition chat` path.

## Objective

Replace the generic `provider inference process failed` message with bounded categories that help the user correct configuration or understand a transient/runtime failure without exposing provider response bodies, credentials, or implementation internals.

## Changes

- `ml/python/aurions_ml/provider_runtime.py`
  - Added `provider_error_code()`.
  - On failed provider validation/inference, emits a machine-readable `AURIONS_PROVIDER_ERROR:<code>` marker to stdout and retains a human-readable redacted diagnostic on stderr.
  - Categories: `credential`, `authentication`, `configuration`, `route`, `timeout`, `transient_exhausted`, `transport`, `response`, `input`, fallback `provider`.
- `core/cpp/src/main.cpp`
  - Parses the bounded error marker from the captured child output.
  - Maps categories to safe user-facing diagnostics.
  - Unknown/nonconforming failures remain a generic process-failure error.
- `core/cpp/tests/cognition_chat_integration.py`
  - Added fake-provider auth and timeout failure scenarios.
  - Verifies category-specific diagnostics and absence of secret material.
- `ml/python/tests/test_provider_runtime.py`
  - Added stable error-code classification tests.

## Research and decision

Python documents `HTTPError` as the HTTP-specific `URLError` subclass and distinguishes transport/protocol failures from application response handling. citeturn181267search1turn181267search4 CLI guidance recommends keeping machine-readable primary output separate from human diagnostics and using non-zero exit status for failure. citeturn181267search0turn181267search5

Decision: retain normal response data on stdout for successful provider calls; use a tightly bounded internal marker only for failed child-process handoff, which the C++ parent consumes and never forwards as public JSON. Human diagnostics stay on stderr and are redacted.

## Acceptance criteria

- Authentication/configuration/route/timeout/transient/transport/response/input failures are distinguishable.
- No provider error body or credential appears in the C++ diagnostic.
- Existing successful chat output remains unchanged.
- Generic unexpected child failure remains a safe generic error.
- Failed provider calls do not persist a conversation turn.

## Validation

- Targeted source/test edits completed.
- Exact local execution unavailable in this automation environment.
- CI must validate C++ compilation and the integration tests on the resulting branch head.
- Live provider and Android/Termux tests remain blocked.

## Five review passes

1. Functional/correctness: completed by source inspection and targeted test additions.
2. Architecture/product: completed; bounded improvement to the existing chat path, no new subsystem.
3. Security/privacy/reliability: completed; diagnostics are redacted and bounded, and the marker is not exposed as user output.
4. Test/CI/reproducibility: implementation complete; CI result pending.
5. Hostile fresh review: completed; unknown markers are rejected to a generic error, and secret-bearing provider text is not surfaced.

## Remaining risks

- The marker is an internal parent/child protocol implemented over captured stdout; future provider streaming must define a separate framing protocol.
- Exit-code granularity is not yet surfaced as stable process exit codes; only stderr wording is categorized.
- Live endpoint and target-device validation remain unverified.

## Next bounded objective

After CI settles, add a minimal provider-route diagnostics command or make the existing `--check` path reachable through the C++ interface, then test configuration failure before a network call.
