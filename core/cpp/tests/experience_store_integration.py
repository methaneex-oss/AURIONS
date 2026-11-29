#!/usr/bin/env python3
"""Exercise persistence across separate CLI process lifetimes."""

import json
import pathlib
import subprocess
import sys
import tempfile
import sqlite3
import time


def run(*args: str) -> str:
    completed = subprocess.run(args, capture_output=True, text=True)
    if completed.returncode != 0:
        raise AssertionError(
            f"command failed ({completed.returncode}): {args!r}\\n"
            f"stdout: {completed.stdout}\\nstderr: {completed.stderr}"
        )
    return completed.stdout.strip()

def parse_json(output: str):
    """Reject duplicate object keys instead of silently accepting ambiguous JSON."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise AssertionError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(output, object_pairs_hook=unique_object)


def main() -> int:
    executable = str(pathlib.Path(sys.argv[1]).resolve())
    payload = 'Observed event: line one\nline two with "quoted" text.'
    provenance = "integration-test:source-001"

    with tempfile.TemporaryDirectory(prefix="aurions-experience-") as directory:
        database = str(pathlib.Path(directory) / "memory.db")

        created = parse_json(run(
            executable, "experience", "record", database,
            "integration_test", provenance, "2", payload,
        ))
        experience_id = created["experience_id"]

        # A second writer must wait for a transient SQLite lock rather than
        # fail immediately. The store connection has a bounded busy timeout.
        lock_connection = sqlite3.connect(database, timeout=1)
        lock_connection.execute("BEGIN IMMEDIATE")
        blocked_writer = subprocess.Popen(
            [executable, "experience", "record", database,
             "integration_test", "lock-contention", "0", "lock retry evidence"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            time.sleep(0.25)
            assert blocked_writer.poll() is None, (
                "writer failed immediately instead of waiting for SQLite lock"
            )
        finally:
            lock_connection.commit()
            lock_connection.close()
        writer_stdout, writer_stderr = blocked_writer.communicate(timeout=6)
        assert blocked_writer.returncode == 0, (
            f"writer did not recover after lock release: "
            f"{writer_stdout} {writer_stderr}"
        )
        contention_record = parse_json(writer_stdout)
        stored_content = parse_json(run(
            executable, "experience", "show", database, contention_record["experience_id"],
        ))
        assert stored_content["content"] == "lock retry evidence"

        # A second OS process opens the same database and retrieves the record.
        retrieved = json.loads(run(
            executable, "experience", "show", database, experience_id,
        ))

        assert retrieved["experience_id"] == experience_id
        assert retrieved["source_type"] == "integration_test"
        assert retrieved["content"] == payload
        assert retrieved["provenance_ref"] == provenance
        assert retrieved["sensitivity"] == 2
        assert retrieved["observed_at_ms"] > 0
        assert retrieved["recorded_at_ms"] > 0

        # Record competing memories and prove that query context, not merely
        # insertion order, determines retrieval ranking.
        run(executable, "experience", "record", database,
            "conversation", "local-preference-001", "1",
            "I prefer local offline operation for the primary device.")
        run(executable, "experience", "record", database,
            "research", "architecture-note-002", "0",
            "AURIONS local inference and memory retrieval design.")
        strongest = "AURIONS local brain should learn from experience and adapt."
        run(executable, "experience", "record", database,
            "owner_correction", "owner-guidance-003", "1", strongest)

        ranked = json.loads(run(
            executable, "experience", "search", database, "AURIONS local brain", "10",
        ))
        assert len(ranked) >= 2, f"expected multiple lexical matches; got {ranked!r}"
        assert ranked[0]["content"] == strongest
        assert ranked[0]["relevance"] > ranked[1]["relevance"]
        assert ranked[0]["source_type"] == "owner_correction"
        assert ranked[0]["provenance_ref"] == "owner-guidance-003"

        # Optional limits must not be mistaken for the query argument.
        ranked_default = json.loads(run(
            executable, "experience", "search", database, "AURIONS local brain",
        ))
        assert ranked_default[0]["content"] == strongest

        # Reject excessive distinct terms before generating dynamic SQL.
        too_many_terms = subprocess.run(
            [executable, "experience", "search", database,
             " ".join(f"term{i:03d}" for i in range(65))],
            capture_output=True, text=True,
        )
        assert too_many_terms.returncode != 0
        assert "64 unique terms" in too_many_terms.stderr

        # UTF-8 lexical search should retain Chinese and Cyrillic query terms.
        chinese_content = "机器人正在学习新的环境。"
        chinese = parse_json(run(
            executable, "experience", "record", database,
            "multilingual_test", "chinese-001", "0", chinese_content,
        ))
        chinese_search = parse_json(run(
            executable, "experience", "search", database, "机器人 环境", "10",
        ))
        assert chinese["experience_id"] in {
            item["experience_id"] for item in chinese_search
        }

        cyrillic_content = "Робот изучает новую среду."
        cyrillic = parse_json(run(
            executable, "experience", "record", database,
            "multilingual_test", "cyrillic-001", "0", cyrillic_content,
        ))
        cyrillic_search = parse_json(run(
            executable, "experience", "search", database, "робот среду", "10",
        ))
        assert cyrillic["experience_id"] in {
            item["experience_id"] for item in cyrillic_search
        }

        # Queries without lexical tokens are rejected before SQL execution.
        empty = subprocess.run(
            [executable, "experience", "search", database, "%%"],
            capture_output=True, text=True,
        )
        assert empty.returncode != 0

        no_match = json.loads(run(
            executable, "experience", "search", database, "quantum-banana-xyz",
        ))
        assert no_match == []

        # The cognitive consumer receives a bounded evidence packet rather
        # than raw storage access or an unstructured transcript dump.
        context = json.loads(run(
            executable, "experience", "context", database, "AURIONS local brain", "1",
        ))
        assert context["query"] == "AURIONS local brain"
        assert len(context["evidence"]) == 1
        assert context["evidence"][0]["content"] == strongest
        assert context["evidence"][0]["provenance_ref"] == "owner-guidance-003"
        assert context["payload_bytes"] <= 16 * 1024
        assert context["omitted_count"] >= 1
        assert context["evidence"][0]["recorded_at_ms"] > 0

        # The default context limit must preserve the query rather than reading
        # a missing optional argument.
        context_default = json.loads(run(
            executable, "experience", "context", database, "AURIONS local brain",
        ))
        assert context_default["query"] == "AURIONS local brain"
        assert len(context_default["evidence"]) >= 1

        # JSON escaping must be included in the context budget and survive
        # round-tripping for quotes and embedded newlines.
        escaped_context = json.loads(run(
            executable, "experience", "context", database, "Observed event", "1",
        ))
        assert escaped_context["evidence"][0]["content"] == payload
        assert escaped_context["payload_bytes"] <= 16 * 1024

        # Evidence-backed belief revision must change durable state, retain
        # provenance, and incorporate contradictory evidence in a later process.
        support = parse_json(run(
            executable, "experience", "record", database,
            "observation", "belief-support-001", "0",
            "AURIONS completed the local task successfully.",
        ))
        contradiction = parse_json(run(
            executable, "experience", "record", database,
            "observation", "belief-contradiction-001", "0",
            "AURIONS failed the local task under the same conditions.",
        ))
        context_evidence = parse_json(run(
            executable, "experience", "record", database,
            "observation", "belief-context-001", "0",
            "The local task was performed on a test device.",
        ))

        initial_belief = parse_json(run(
            executable, "belief", "create", database, "task-outcomes", "0.5",
            "AURIONS completes the local task successfully.",
        ))
        belief_id = initial_belief["belief_id"]
        assert len(initial_belief["revisions"]) == 1
        assert initial_belief["revisions"][0]["confidence"] == 0.5

        supported = parse_json(run(
            executable, "belief", "evidence", database, belief_id,
            support["experience_id"], "supports", "0.8",
        ))
        assert len(supported["revisions"]) == 2
        assert abs(supported["revisions"][-1]["confidence"] - 0.8) < 1e-9
        assert supported["revisions"][-1]["evidence_source_ref"] == "belief-support-001"
        assert supported["revisions"][-1]["evidence_stance"] == "supports"

        duplicate_evidence = subprocess.run(
            [executable, "belief", "evidence", database, belief_id,
             support["experience_id"], "supports", "0.8"],
            capture_output=True, text=True,
        )
        assert duplicate_evidence.returncode != 0

        contradicted = parse_json(run(
            executable, "belief", "evidence", database, belief_id,
            contradiction["experience_id"], "contradicts", "0.8",
        ))
        assert len(contradicted["revisions"]) == 3
        assert abs(contradicted["revisions"][-1]["confidence"] - 0.5) < 1e-9
        assert contradicted["revisions"][-1]["evidence_source_ref"] == "belief-contradiction-001"

        contextualized = parse_json(run(
            executable, "belief", "evidence", database, belief_id,
            context_evidence["experience_id"], "contextualizes", "0.9",
        ))
        assert len(contextualized["revisions"]) == 4
        assert abs(contextualized["revisions"][-1]["confidence"] - 0.5) < 1e-9

        # A fresh CLI process must recover the complete immutable revision chain.
        recovered_belief = parse_json(run(
            executable, "belief", "show", database, belief_id,
        ))
        assert [r["revision"] for r in recovered_belief["revisions"]] == [1, 2, 3, 4]
        assert recovered_belief["revisions"][1]["evidence_source_ref"] == "belief-support-001"
        assert recovered_belief["revisions"][2]["evidence_stance"] == "contradicts"
        assert recovered_belief["revisions"][3]["evidence_stance"] == "contextualizes"

        # The cognitive context combines recalled experiences with the
        # current evidence-backed belief, rather than exposing either alone.
        cognitive_context = parse_json(run(
            executable, "cognition", "context", database,
            "AURIONS completes local task successfully",
        ))
        assert cognitive_context["query"] == "AURIONS completes local task successfully"
        assert len(cognitive_context["memory_evidence"]) >= 1
        assert len(cognitive_context["beliefs"]) == 1
        assert cognitive_context["beliefs"][0]["belief_id"] == belief_id
        assert abs(cognitive_context["beliefs"][0]["confidence"] - 0.5) < 1e-9
        assert cognitive_context["beliefs"][0]["evidence_stance"] == "contextualizes"

        invalid_context = subprocess.run(
            [executable, "experience", "context", database, "AURIONS local brain", "51"],
            capture_output=True, text=True,
        )
        assert invalid_context.returncode != 0

        # Strategy adaptation is exercised through separate CLI processes.
        # The selected strategy must change when its recorded outcomes change.
        for attempt in range(10):
            route_a = parse_json(run(
                executable, "strategy", "choose", database, "task:local-copy", "route-a",
            ))
            route_a_failure = parse_json(run(
                executable, "experience", "record", database,
                "strategy_outcome", f"route-a-failure-{attempt}", "0",
                "route-a failed on local-copy",
            ))
            recorded_a = parse_json(run(
                executable, "strategy", "outcome", database,
                route_a["prediction_id"], route_a_failure["experience_id"], "failure",
            ))
            assert recorded_a["evaluation_result"] == "incorrect"

        route_b = parse_json(run(
            executable, "strategy", "choose", database, "task:local-copy", "route-b",
        ))
        route_b_success = parse_json(run(
            executable, "experience", "record", database,
            "strategy_outcome", "route-b-success-0", "0",
            "route-b completed local-copy successfully",
        ))
        recorded_b = parse_json(run(
            executable, "strategy", "outcome", database,
            route_b["prediction_id"], route_b_success["experience_id"], "success",
        ))
        assert recorded_b["evaluation_result"] == "correct"

        # A fresh process must prefer the route with better observed outcomes.
        learned_choice = parse_json(run(
            executable, "strategy", "choose", database,
            "task:local-copy", "route-a", "route-b",
        ))
        assert learned_choice["strategy_ref"] == "route-b"
        assert learned_choice["posterior_success_probability"] > 0.5
        assert learned_choice["trials"] == 1
        assert learned_choice["selection_basis"] == "ucb1"

        # The same experience must not be counted again under a different
        # prediction, even when the second prediction is still open.
        reused_experience = subprocess.run(
            [executable, "strategy", "outcome", database,
             learned_choice["prediction_id"], route_b_success["experience_id"], "success"],
            capture_output=True, text=True,
        )
        assert reused_experience.returncode != 0

        duplicate_outcome = subprocess.run(
            [executable, "strategy", "outcome", database,
             route_b["prediction_id"], route_b_success["experience_id"], "success"],
            capture_output=True, text=True,
        )
        assert duplicate_outcome.returncode != 0

        # Later failures revise the posterior and can change the next decision.
        for attempt in range(20):
            route_b_choice = parse_json(run(
                executable, "strategy", "choose", database, "task:local-copy", "route-b",
            ))
            route_b_failure = parse_json(run(
                executable, "experience", "record", database,
                "strategy_outcome", f"route-b-failure-{attempt}", "0",
                "route-b failed on local-copy",
            ))
            run(
                executable, "strategy", "outcome", database,
                route_b_choice["prediction_id"], route_b_failure["experience_id"], "failure",
            )

        revised_choice = parse_json(run(
            executable, "strategy", "choose", database,
            "task:local-copy", "route-a", "route-b",
        ))
        assert revised_choice["strategy_ref"] == "route-a"
        assert abs(revised_choice["posterior_success_probability"] - (1.0 / 12.0)) < 1e-9

    print("Experience, belief revision, and outcome-driven strategy adaptation survive process restarts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
