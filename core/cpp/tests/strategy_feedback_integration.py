#!/usr/bin/env python3
"""Exercise durable strategy selection, evidence recording, and reuse guards."""

import json
import pathlib
import sqlite3
import uuid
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
        first = json.loads(run(
            executable, "strategy", "choose", db, "context:test", "strategy:alpha",
            "strategy:beta",
        ))
        assert first["strategy_ref"] == "strategy:alpha"
        assert first["selection_basis"] == "untried"
        assert first["trials"] == 0
        exp1 = json.loads(run(
            executable, "experience", "record", db, "strategy_evaluation",
            "prediction:" + first["prediction_id"], "0",
            "Alpha strategy succeeded in the controlled test.",
        ))["experience_id"]

        recorded = json.loads(run(
            executable, "strategy", "outcome", db, first["prediction_id"], exp1, "success",
        ))
        assert recorded["outcome"] == "success"
        assert recorded["evaluation_result"] == "correct"
        assert abs(recorded["brier_score"] - 0.25) < 1e-12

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
        exp2 = json.loads(run(
            executable, "experience", "record", db, "strategy_evaluation",
            "prediction:" + explore["prediction_id"], "0",
            "Beta strategy failed in the controlled test.",
        ))["experience_id"]

        failure = json.loads(run(
            executable, "strategy", "outcome", db, explore["prediction_id"], exp2, "failure",
        ))
        assert failure["outcome"] == "failure"
        assert failure["evaluation_result"] == "incorrect"
        assert abs(failure["brier_score"] - 0.25) < 1e-12

        reject(
            executable, "strategy", "outcome", db, first["prediction_id"], exp1, "success",
            expected="prediction is not open for outcome evaluation",
        )
        another = json.loads(run(
            executable, "strategy", "choose", db, "context:test", "strategy:alpha",
        ))
        unrelated_public = json.loads(run(
            executable, "experience", "record", db, "strategy_evaluation", "test:unattributed",
            "0", "This public experience was not observed for the new prediction.",
        ))["experience_id"]
        reject(
            executable, "strategy", "outcome", db, another["prediction_id"],
            unrelated_public, "success",
            expected="outcome experience provenance must reference the evaluated prediction",
        )
        wrong_type = json.loads(run(
            executable, "experience", "record", db, "evaluation",
            "prediction:" + another["prediction_id"], "0",
            "A matching provenance reference is not sufficient with a generic source type.",
        ))["experience_id"]
        reject(
            executable, "strategy", "outcome", db, another["prediction_id"],
            wrong_type, "success",
            expected="outcome experience must be a strategy evaluation or feedback record",
        )
        reject(
            executable, "strategy", "outcome", db, another["prediction_id"], exp1, "success",
            expected="outcome experience has already been used for strategy learning",
        )
        reject(
            executable, "strategy", "outcome", db, another["prediction_id"], exp2, "maybe",
            expected="outcome must be success or failure",
        )

        # Public aggregate strategy evidence transfers as a prior to a new
        # public route, while route-local counts remain separate.
        public_local = "cognition-chat-v1:public:local"
        public_cloud = "cognition-chat-v1:public:cloud"
        local_alpha = json.loads(run(
            executable, "strategy", "choose", db, public_local,
            "strategy:alpha", "strategy:beta",
        ))
        assert local_alpha["strategy_ref"] == "strategy:alpha"
        assert local_alpha["selection_basis"] == "untried"
        exp3 = json.loads(run(
            executable, "experience", "record", db, "strategy_evaluation",
            "prediction:" + local_alpha["prediction_id"], "0",
            "Public local route evidence: alpha succeeded.",
        ))["experience_id"]
        run(executable, "strategy", "outcome", db, local_alpha["prediction_id"], exp3, "success")

        local_beta = json.loads(run(
            executable, "strategy", "choose", db, public_local,
            "strategy:alpha", "strategy:beta",
        ))
        assert local_beta["strategy_ref"] == "strategy:beta"
        assert local_beta["selection_basis"] == "untried"
        exp4 = json.loads(run(
            executable, "experience", "record", db, "strategy_evaluation",
            "prediction:" + local_beta["prediction_id"], "0",
            "Public local route evidence: beta failed.",
        ))["experience_id"]
        run(executable, "strategy", "outcome", db, local_beta["prediction_id"], exp4, "failure")

        transferred = json.loads(run(
            executable, "strategy", "choose", db, public_cloud,
            "strategy:alpha", "strategy:beta",
        ))
        assert transferred["strategy_ref"] == "strategy:alpha"
        assert transferred["selection_basis"] == "public_transfer_ucb1"
        assert transferred["local_trials"] == 0
        assert transferred["local_successes"] == 0
        assert transferred["transferred_trials"] == 1
        assert transferred["transferred_successes"] == 1
        assert abs(transferred["posterior_success_probability"] - (2.0 / 3.0)) < 1e-12

        # Neither private outcome content nor private-context predictions may
        # contribute to the public transfer prior.
        private_exp = json.loads(run(
            executable, "experience", "record", db, "evaluation", "test:private",
            "1", "Private outcome must never become shared strategy evidence.",
        ))["experience_id"]
        private_choice = json.loads(run(
            executable, "strategy", "choose", db,
            "cognition-chat-v1:non-public:local", "strategy:alpha",
        ))
        reject(
            executable, "strategy", "outcome", db, private_choice["prediction_id"],
            private_exp, "success",
            expected="non-public outcome experience cannot be used for shared strategy learning",
        )
        public_exp = json.loads(run(
            executable, "experience", "record", db, "evaluation", "test:public-for-private-context",
            "0", "Public experience cannot evaluate a private-context prediction.",
        ))["experience_id"]
        reject(
            executable, "strategy", "outcome", db, private_choice["prediction_id"],
            public_exp, "success",
            expected="non-public cognition predictions cannot update shared strategy learning",
        )

        transferred_after_private_attempts = json.loads(run(
            executable, "strategy", "choose", db, public_cloud,
            "strategy:alpha", "strategy:beta",
        ))
        assert transferred_after_private_attempts["strategy_ref"] == "strategy:alpha"
        assert transferred_after_private_attempts["selection_basis"] == "public_transfer_ucb1"
        assert transferred_after_private_attempts["transferred_trials"] == 1
        assert transferred_after_private_attempts["local_trials"] == 0

        # Legacy/unattributed public outcomes from the pre-contract schema
        # must not influence either local selection or cross-route transfer.
        legacy_prediction = uuid.uuid4()
        legacy_evaluation = uuid.uuid4()
        with sqlite3.connect(db) as connection:
            connection.execute(
                """INSERT INTO predictions(
                       prediction_id,subject_ref,expected_outcome_json,
                       evaluation_criteria_json,horizon_end_ms,created_at_ms,status
                   ) VALUES(?,?,?,?,NULL,1,'evaluated')""",
                (
                    legacy_prediction.bytes,
                    "strategy-selection",
                    json.dumps({
                        "kind": "strategy_success",
                        "context_ref": "cognition-chat-v1:public:legacy-source",
                        "strategy_ref": "strategy:legacy",
                        "success_probability": 0.99,
                    }),
                    json.dumps({"metric": "binary_success"}),
                ),
            )
            connection.execute(
                """INSERT INTO prediction_evaluations(
                       evaluation_id,prediction_id,observed_outcome_ref,result,
                       evaluator,evaluated_at_ms,details_json
                   ) VALUES(?,?,?,'correct','legacy_caller',1,?)""",
                (
                    legacy_evaluation.bytes,
                    legacy_prediction.bytes,
                    "experience:" + str(uuid.uuid4()),
                    json.dumps({
                        "outcome": "success",
                        "source_type": "evaluation",
                        "provenance_ref": "evaluation:unlinked",
                        "sensitivity": 0,
                    }),
                ),
            )
        legacy_local = json.loads(run(
            executable, "strategy", "choose", db,
            "cognition-chat-v1:public:legacy-source", "strategy:legacy",
        ))
        assert legacy_local["selection_basis"] == "untried"
        assert legacy_local["trials"] == 0
        legacy_transfer = json.loads(run(
            executable, "strategy", "choose", db,
            "cognition-chat-v1:public:legacy-destination", "strategy:legacy",
        ))
        assert legacy_transfer["selection_basis"] == "untried"
        assert legacy_transfer["transferred_trials"] == 0

        # A fully evaluated prediction from another subsystem must not be
        # accepted as a strategy prediction or contaminate strategy history.
        foreign_prediction = uuid.uuid4()
        foreign_evaluation = uuid.uuid4()
        with sqlite3.connect(db) as connection:
            connection.execute(
                """INSERT INTO predictions(
                       prediction_id,subject_ref,expected_outcome_json,
                       evaluation_criteria_json,horizon_end_ms,created_at_ms,status
                   ) VALUES(?,?,?,?,NULL,2,'evaluated')""",
                (
                    foreign_prediction.bytes,
                    "belief-evaluation",
                    json.dumps({
                        "kind": "strategy_success",
                        "context_ref": "cognition-chat-v1:public:foreign-source",
                        "strategy_ref": "strategy:foreign",
                        "success_probability": 0.99,
                    }),
                    json.dumps({"metric": "binary_success"}),
                ),
            )
            connection.execute(
                """INSERT INTO prediction_evaluations(
                       evaluation_id,prediction_id,observed_outcome_ref,result,
                       evaluator,evaluated_at_ms,details_json
                   ) VALUES(?,?,?,'correct','caller_classified',2,?)""",
                (
                    foreign_evaluation.bytes,
                    foreign_prediction.bytes,
                    "experience:" + str(uuid.uuid4()),
                    json.dumps({
                        "outcome": "success",
                        "source_type": "strategy_evaluation",
                        "provenance_ref": "prediction:" + str(foreign_prediction),
                        "sensitivity": 0,
                    }),
                ),
            )
        foreign_evidence = json.loads(run(
            executable, "experience", "record", db, "strategy_evaluation",
            "prediction:" + str(foreign_prediction), "0",
            "Evidence attached to a non-strategy prediction.",
        ))["experience_id"]
        reject(
            executable, "strategy", "outcome", db, str(foreign_prediction),
            foreign_evidence, "success", expected="prediction not found",
        )
        reject(
            executable, "cognition", "feedback", db, str(foreign_prediction),
            "success", "0", "A non-strategy prediction must not accept cognition feedback.",
            expected="prediction not found",
        )
        foreign_local = json.loads(run(
            executable, "strategy", "choose", db,
            "cognition-chat-v1:public:foreign-source", "strategy:foreign",
        ))
        assert foreign_local["selection_basis"] == "untried"
        assert foreign_local["trials"] == 0
        foreign_transfer = json.loads(run(
            executable, "strategy", "choose", db,
            "cognition-chat-v1:public:foreign-destination", "strategy:foreign",
        ))
        assert foreign_transfer["selection_basis"] == "untried"
        assert foreign_transfer["transferred_trials"] == 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
