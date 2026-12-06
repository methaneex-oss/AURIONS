from __future__ import annotations

import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ml" / "python"))
sys.path.insert(0, str(ROOT / "ml" / "python" / "tests"))

from aurions_ml.artifact_store import ArtifactStore
from test_admission_persistence import (
    DATASET_SCOPE,
    MANIFEST_ID,
    MODEL,
    OWNER,
    POLICY_DIGEST,
    POLICY_REF,
    PROJECT,
    build_canonical_stores,
)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: cpp_training_worker_e2e.py <aurions-executable>")
    executable = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix="aurions-cpp-training-e2e-") as directory:
        root = Path(directory)
        artifact_root = root / "artifacts"
        artifact_store = ArtifactStore(artifact_root)
        governance_db, memory_db = build_canonical_stores(
            root, artifact_store=artifact_store
        )
        task_db = root / "task-runs.sqlite"

        command = [
            executable, "model", "train",
            str(task_db), sys.executable, str(ROOT / "ml" / "python"),
            str(governance_db), str(memory_db), str(artifact_root),
            str(MANIFEST_ID), OWNER, MODEL, PROJECT, DATASET_SCOPE, POLICY_REF,
            "rights-snapshot:one", POLICY_DIGEST, "30", "29", "120",
        ]
        completed = subprocess.run(
            command,
            text=True,
            capture_output=True,
            timeout=150,
            env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "ml" / "python")},
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        supervisor_result = json.loads(completed.stdout)
        assert supervisor_result["state"] == "completed"
        task_run_id = supervisor_result["task_run_id"]
        worker_result = supervisor_result["worker_result"]
        assert worker_result["schema_version"] == "aurions.training-worker-result.v1"
        assert worker_result["worker_job_ref"] == task_run_id
        assert worker_result["status"] == "completed"

        training_result = worker_result["training_result"]
        assert training_result["candidate_status"] == "quarantined"
        assert training_result["activation_eligible"] is False
        assert training_result["final_validation_loss"] < training_result["initial_validation_loss"]
        assert training_result["initial_held_out_loss"] is None
        checkpoint = training_result["checkpoint"]
        assert checkpoint["uri"] == "artifact://sha256/" + checkpoint["sha256"]
        stored = artifact_store.get_bytes(
            checkpoint["uri"], expected_sha256=checkpoint["sha256"]
        )
        payload = torch.load(io.BytesIO(stored), map_location="cpu", weights_only=True)
        assert payload["candidate_status"] == "quarantined"
        assert payload["activation_eligible"] is False
        assert payload["training"]["held_out_evaluation"] == "single_final_evaluation_only"
        assert "initial_held_out_loss" not in payload["training"]
        assert payload["dataset_lineage"]["manifest_id"] == str(MANIFEST_ID)
        assert payload["dataset_lineage"]["admission_id"] == worker_result["admission_id"]

        with sqlite3.connect(task_db) as connection:
            state, checkpoint_refs = connection.execute(
                "SELECT state, checkpoint_refs_json FROM task_runs WHERE task_run_id=?",
                (uuid.UUID(task_run_id).bytes,),
            ).fetchone()
        assert state == "completed"
        assert checkpoint["uri"] in checkpoint_refs

        with sqlite3.connect(memory_db) as connection:
            outcome, worker_job_ref = connection.execute(
                "SELECT outcome, worker_job_ref FROM dataset_admission_decisions WHERE admission_id=?",
                (uuid.UUID(worker_result["admission_id"]).bytes,),
            ).fetchone()
        assert outcome == "admitted"
        assert worker_job_ref == task_run_id

        preview = subprocess.run(
            [
                executable, "model", "preview", sys.executable, str(artifact_root),
                checkpoint["uri"], "AURIONS", "8",
            ],
            text=True,
            capture_output=True,
            timeout=30,
            env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "ml" / "python")},
            check=False,
        )
        assert preview.returncode == 0, preview.stderr
        preview_result = json.loads(preview.stdout)
        assert preview_result["candidate_status"] == "quarantined"
        assert preview_result["candidate_artifact_sha256"] == checkpoint["sha256"]
        print(json.dumps({
            "schema_version": "aurions-cpp-training-e2e-v1",
            "task_run_id": task_run_id,
            "admission_id": worker_result["admission_id"],
            "candidate_status": payload["candidate_status"],
            "activation_eligible": payload["activation_eligible"],
            "checkpoint_sha256": checkpoint["sha256"],
            "initial_validation_loss": training_result["initial_validation_loss"],
            "final_validation_loss": training_result["final_validation_loss"],
            "held_out_loss": training_result["held_out_loss"],
            "preview_candidate_status": preview_result["candidate_status"],
        }, sort_keys=True))


if __name__ == "__main__":
    main()
