#!/usr/bin/env python3
"""Exercise durable strategy selection, evidence recording, and reuse guards."""

import json
import pathlib
import subprocess
import sys
import tempfile


def run(*args: str) -> str:
    completed = subprocess.run(args, capture_output=True, text=True)
    if completed.returncode != 0:
        raise AssertionError(
            f"command failed ({completed.returncode}): {args!r}\n"
            f"stdout: {completed.stdout}\nstderr: {completed.stderr}"
        )
    return completed.stdout.strip()


def reject(*args: str, expected: str) -> None:
    completed = subprocess.run(args, capture_output=True, text=True)
    assert completed.returncode != 0, f"expected command rejection: {args!r}"
    assert expected in completed.stderr, (
        f"rejection mismatch: expected {expected!r}, got {completed.stderr!r}"
    )


def main() -> int:
    executable = str(pathlib.Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix="aurions-strategy-") as directory:
        db = str(pathlib.Path(directory) / "brain.sqlite")
        exp1 = json.loads(run(
            executable, "experience", "record", db, "evaluation", "test:alpha",
            "0", "Alpha strategy succeeded in the controlled test.",
        ))["experience_id"]
        exp2 = json.loads(run(
            executable, "experience", "record", db, "evaluation", "test:beta",
            "0", "Beta strategy failed in the controlled test.",
        ))["experience_id"]

        first = json.loads(run(
            executable, "strategy", "choose", db, "context:test", "strategy:alpha",
            "strategy:beta",
        ))
        assert first["strategy_ref"] == "strategy:alpha"
        assert first["selection_basis"] == "untried"
        assert first["trials"] == 0

        recorded = json.loads(run(
            executable, "strategy", "outcome", db, first["prediction_id"], exp1, "success",
        ))
        assert recorded["outcome"] == "success"
        assert recorded["evaluation_result"] == "correct"

        learned = json.loads(run(
            executable, "strategy", "choose", db, "context:test", "strategy:alpha",
        ))
        assert learned["strategy_ref"] == "strategy:alpha"
        assert learned["trials"] == 1
        assert learned["successes"] == 1
        assert abs(learned["posterior_success_probability"] - (2.0 / 3.0)) < 1e-12
        assert learned["selection_basis"] == "ucb1"

        explore = json.loads(run(
            executable, "strategy", "choose", db, "context:test", "strategy:alpha",
            "strategy:beta",
        ))
        assert explore["strategy_ref"] == "strategy:beta"
        assert explore["selection_basis"] == "untried"

        failure = json.loads(run(
            executable, "strategy", "outcome", db, explore["prediction_id"], exp2, "failure",
        ))
        assert failure["outcome"] == "failure"
        assert failure["evaluation_result"] == "incorrect"

        # A later decision over the same alternatives must use both recorded
        # outcomes, not merely report that the records were persisted. Each CLI
        # invocation is a fresh process, so this also exercises restart reuse.
        adapted = json.loads(run(
            executable, "strategy", "choose", db, "context:test",
            "strategy:alpha", "strategy:beta",
        ))
        assert adapted["strategy_ref"] == "strategy:alpha"
        assert adapted["selection_basis"] == "ucb1"
        assert adapted["trials"] == 1
        assert adapted["successes"] == 1
        assert abs(adapted["posterior_success_probability"] - (2.0 / 3.0)) < 1e-12

        # Repeat the experiment in a fresh context with the opposite outcomes.
        # This rules out a fixed preference for alpha and verifies context
        # isolation. Candidate order is reversed for the final selection.
        exp3 = json.loads(run(
            executable, "experience", "record", db, "evaluation",
            "test:alpha-reverse", "0", "Alpha strategy failed in the reverse test.",
        ))["experience_id"]
        exp4 = json.loads(run(
            executable, "experience", "record", db, "evaluation",
            "test:beta-reverse", "0", "Beta strategy succeeded in the reverse test.",
        ))["experience_id"]

        reverse_first = json.loads(run(
            executable, "strategy", "choose", db, "context:reverse",
            "strategy:alpha", "strategy:beta",
        ))
        assert reverse_first["strategy_ref"] == "strategy:alpha"
        assert reverse_first["selection_basis"] == "untried"
        reverse_failure = json.loads(run(
            executable, "strategy", "outcome", db,
            reverse_first["prediction_id"], exp3, "failure",
        ))
        assert reverse_failure["outcome"] == "failure"

        reverse_second = json.loads(run(
            executable, "strategy", "choose", db, "context:reverse",
            "strategy:alpha", "strategy:beta",
        ))
        assert reverse_second["strategy_ref"] == "strategy:beta"
        assert reverse_second["selection_basis"] == "untried"
        reverse_success = json.loads(run(
            executable, "strategy", "outcome", db,
            reverse_second["prediction_id"], exp4, "success",
        ))
        assert reverse_success["outcome"] == "success"

        reverse_adapted = json.loads(run(
            executable, "strategy", "choose", db, "context:reverse",
            "strategy:beta", "strategy:alpha",
        ))
        assert reverse_adapted["strategy_ref"] == "strategy:beta"
        assert reverse_adapted["selection_basis"] == "ucb1"
        assert reverse_adapted["trials"] == 1
        assert reverse_adapted["successes"] == 1
        assert abs(reverse_adapted["posterior_success_probability"] - (2.0 / 3.0)) < 1e-12

        isolated = json.loads(run(
            executable, "strategy", "choose", db, "context:isolated",
            "strategy:alpha", "strategy:beta",
        ))
        assert isolated["strategy_ref"] == "strategy:alpha"
        assert isolated["selection_basis"] == "untried"
        assert isolated["trials"] == 0

        reject(
            executable, "strategy", "outcome", db, first["prediction_id"], exp1, "success",
            expected="prediction is not open for outcome evaluation",
        )
        another = json.loads(run(
            executable, "strategy", "choose", db, "context:test", "strategy:alpha",
        ))
        reject(
            executable, "strategy", "outcome", db, another["prediction_id"], exp1, "success",
            expected="outcome experience has already been used for strategy learning",
        )
        reject(
            executable, "strategy", "outcome", db, another["prediction_id"], exp2, "maybe",
            expected="outcome must be success or failure",
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
