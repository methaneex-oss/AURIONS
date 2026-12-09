#!/usr/bin/env python3
"""Verify experience, representation, belief revision and memory context survive fresh CLI processes."""

import json
import pathlib
import subprocess
import sys
import tempfile


def run(executable: str, *args: str) -> str:
    completed = subprocess.run(
        [executable, *args], capture_output=True, text=True, timeout=15, check=False
    )
    if completed.returncode != 0:
        raise AssertionError(
            f"command failed ({completed.returncode}): {args!r}\n"
            f"stdout: {completed.stdout}\nstderr: {completed.stderr}"
        )
    return completed.stdout.strip()


def main() -> int:
    executable = str(pathlib.Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix="aurions-cognitive-persistence-") as directory:
        db = str(pathlib.Path(directory) / "cognitive.sqlite")

        # Process 1: persist a real observation.
        first = json.loads(run(
            executable, "experience", "record", db, "sensor_observation",
            "sensor:unit-1", "0",
            "Sensor unit-1 reports the door is open at 10:00.",
        ))
        experience_id = first["experience_id"]

        # Process 2: attach a structured representation to that experience.
        representation = json.loads(run(
            executable, "representation", "record", db, experience_id,
            "state_estimate",
            '{"entities":["sensor-unit-1","door"],"door_state":"open"}',
            "deterministic_fixture_parser",
            '{"confidence":0.82,"uncertainty":"sensor_only"}',
        ))
        representation_id = representation["representation_id"]
        assert representation["experience_id"] == experience_id

        # Process 3: create a belief and revise it from attributable evidence.
        belief = json.loads(run(
            executable, "belief", "create", db, "device_reliability", "0.5",
            "Sensor unit-1 accurately reports the door state.",
        ))
        belief_id = belief["belief_id"]
        supported = json.loads(run(
            executable, "belief", "evidence", db, belief_id, experience_id,
            "supports", "0.92", "1.0",
        ))
        assert supported["revisions"][-1]["epistemic_status"] == "supported"
        assert supported["revisions"][-1]["confidence"] > 0.91

        # A contradictory inspection is a new experience, not an overwrite.
        counter = json.loads(run(
            executable, "experience", "record", db, "manual_inspection",
            "inspection:unit-1", "0",
            "Manual inspection found sensor unit-1 stuck; the door remained closed.",
        ))
        counter_id = counter["experience_id"]
        revised = json.loads(run(
            executable, "belief", "evidence", db, belief_id, counter_id,
            "contradicts", "0.8", "1.0",
        ))
        assert len(revised["revisions"]) == 3
        assert revised["revisions"][-1]["epistemic_status"] == "provisional"
        assert revised["revisions"][-1]["confidence"] < revised["revisions"][-2]["confidence"]

        # Fresh process: representations, belief revisions and experiences must
        # all be available through their public CLI read paths.
        representations = json.loads(run(
            executable, "representation", "list", db, experience_id,
        ))
        assert [item["representation_id"] for item in representations] == [representation_id]

        persisted_belief = json.loads(run(
            executable, "belief", "show", db, belief_id,
        ))
        assert len(persisted_belief["revisions"]) == 3
        assert persisted_belief["revisions"][-1]["epistemic_status"] == "provisional"

        context = json.loads(run(
            executable, "cognition", "context", db, "sensor unit-1 door state", "10",
        ))
        memory_ids = {item["experience_id"] for item in context["memory_evidence"]}
        belief_ids = {item["belief_id"] for item in context["beliefs"]}
        assert experience_id in memory_ids
        assert counter_id in memory_ids
        assert belief_id in belief_ids
        context_experience = next(
            item for item in context["memory_evidence"]
            if item["experience_id"] == experience_id
        )
        context_representation_ids = {
            item["representation_id"] for item in context_experience["representations"]
        }
        assert representation_id in context_representation_ids
        context_belief = next(item for item in context["beliefs"] if item["belief_id"] == belief_id)
        assert context_belief["revision"] == 3
        assert context_belief["epistemic_status"] == "provisional"

        # Representation-first retrieval: the query terms exist only in the
        # structured interpretation, not in the source experience's prose.
        represented_source = json.loads(run(
            executable, "experience", "record", db, "sensor_snapshot",
            "sensor:unit-2", "0", "A sensor snapshot was stored for unit two.",
        ))
        represented_source_id = represented_source["experience_id"]
        spatial_representation = json.loads(run(
            executable, "representation", "record", db, represented_source_id,
            "spatial_state", '{"location":"north gate","door_state":"ajar"}',
            "fixture_spatial_parser", '{"confidence":0.91,"uncertainty":"single_sensor"}',
        ))
        representation_context = json.loads(run(
            executable, "cognition", "context", db, "ajar north gate", "10",
        ))
        represented_match = next(
            item for item in representation_context["memory_evidence"]
            if item["experience_id"] == represented_source_id
        )
        assert represented_match["content"] == "A sensor snapshot was stored for unit two."
        assert any(
            item["representation_id"] == spatial_representation["representation_id"]
            for item in represented_match["representations"]
        )

        # The same durable cognitive store must also learn which strategy works
        # for this context from attributable outcome experiences across processes.
        first_choice = json.loads(run(
            executable, "strategy", "choose", db, "context:sensor-door",
            "strategy:inspect", "strategy:trust-sensor",
        ))
        assert first_choice["strategy_ref"] == "strategy:inspect"
        assert first_choice["selection_basis"] == "untried"
        strategy_success_experience = json.loads(run(
            executable, "experience", "record", db, "strategy_evaluation",
            "prediction:" + first_choice["prediction_id"], "0",
            "The inspect strategy correctly identified the sensor fault.",
        ))["experience_id"]
        private_outcome = json.loads(run(
            executable, "experience", "record", db, "private_strategy_evaluation",
            "evaluation:private-outcome", "2",
            "Private observation must not influence shared strategy selection.",
        ))["experience_id"]
        private_feedback = subprocess.run(
            [executable, "strategy", "outcome", db, first_choice["prediction_id"],
             private_outcome, "success"],
            capture_output=True, text=True, timeout=15, check=False,
        )
        assert private_feedback.returncode != 0
        assert "non-public outcome experience" in private_feedback.stderr
        # Rejected private feedback must leave the prediction open for valid,
        # explicitly public evidence and must not create an evaluation.
        json.loads(run(
            executable, "strategy", "outcome", db, first_choice["prediction_id"],
            strategy_success_experience, "success",
        ))

        second_choice = json.loads(run(
            executable, "strategy", "choose", db, "context:sensor-door",
            "strategy:inspect", "strategy:trust-sensor",
        ))
        assert second_choice["strategy_ref"] == "strategy:trust-sensor"
        assert second_choice["selection_basis"] == "untried"
        strategy_failure_experience = json.loads(run(
            executable, "experience", "record", db, "strategy_evaluation",
            "prediction:" + second_choice["prediction_id"], "0",
            "The trust-sensor strategy failed after contradictory inspection.",
        ))["experience_id"]
        json.loads(run(
            executable, "strategy", "outcome", db, second_choice["prediction_id"],
            strategy_failure_experience, "failure",
        ))

        learned_choice = json.loads(run(
            executable, "strategy", "choose", db, "context:sensor-door",
            "strategy:inspect", "strategy:trust-sensor",
        ))
        assert learned_choice["strategy_ref"] == "strategy:inspect"
        assert learned_choice["selection_basis"] == "ucb1"
        assert learned_choice["trials"] == 1
        assert learned_choice["successes"] == 1
        assert abs(learned_choice["posterior_success_probability"] - (2.0 / 3.0)) < 1e-12

        print(json.dumps({
            "schema_version": "aurions.cognitive-persistence-e2e.v1",
            "experience_id": experience_id,
            "counter_evidence_id": counter_id,
            "representation_id": representation_id,
            "belief_id": belief_id,
            "belief_revision_count": len(persisted_belief["revisions"]),
            "final_epistemic_status": context_belief["epistemic_status"],
            "memory_experience_count": len(memory_ids),
            "strategy_selected_after_feedback": learned_choice["strategy_ref"],
            "strategy_posterior_after_feedback": learned_choice["posterior_success_probability"],
        }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
