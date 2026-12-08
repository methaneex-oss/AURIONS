"""Standalone training worker: admit, record, verify artifacts, train, quarantine."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from pathlib import Path

from .admission import AdmissionDenied, AdmissionResult, admit_dataset, record_admission_decision
from .artifact_store import ArtifactStore
from .training import train_admitted_dataset


def _admission_snapshot(admission: AdmissionResult) -> str:
    """Canonicalize an admission result so row ordering cannot hide scope changes."""
    payload = asdict(admission)
    payload["sources"] = sorted(payload["sources"], key=lambda item: item["source_ref"])
    payload["splits"] = sorted(payload["splits"], key=lambda item: item["split_type"])
    payload["derived_artifact_refs"] = sorted(payload["derived_artifact_refs"])
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _await_supervisor_start_gate() -> None:
    """Do not perform admission/training until the supervisor persists our identity."""
    descriptor = os.environ.get("AURIONS_WORKER_START_GATE_FD")
    if descriptor is None:
        return  # Direct test/developer invocation outside the C++ supervisor.
    try:
        fd = int(descriptor)
    except ValueError as error:
        raise RuntimeError("invalid worker start-gate descriptor") from error
    try:
        token = os.read(fd, 1)
    finally:
        os.close(fd)
    if token != b"\\x01":
        raise SystemExit("training worker start gate closed before durable process registration")


def main() -> None:
    _await_supervisor_start_gate()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--governance-db", type=Path, required=True)
    parser.add_argument("--memory-db", type=Path, required=True)
    parser.add_argument("--artifact-store", type=Path, required=True)
    parser.add_argument("--manifest-id", required=True)
    parser.add_argument("--owner-ref", required=True)
    parser.add_argument("--model-family-ref", required=True)
    parser.add_argument("--training-purpose", choices=["foundation_pretraining"], required=True)
    parser.add_argument("--project-ref", required=True)
    parser.add_argument("--dataset-scope-ref", required=True)
    parser.add_argument("--policy-version-ref", required=True)
    parser.add_argument("--rights-policy-snapshot-ref", required=True)
    parser.add_argument("--rights-policy-snapshot-digest", required=True)
    parser.add_argument("--worker-job-ref", required=True)
    parser.add_argument("--steps", type=int, default=60)
    parser.add_argument("--seed", type=int, default=1729)
    args = parser.parse_args()

    admission = admit_dataset(
        args.governance_db, args.memory_db, args.manifest_id,
        owner_ref=args.owner_ref,
        model_family_ref=args.model_family_ref,
        training_purpose=args.training_purpose,
        project_ref=args.project_ref,
        dataset_scope_ref=args.dataset_scope_ref,
        policy_version_ref=args.policy_version_ref,
        rights_policy_snapshot_ref=args.rights_policy_snapshot_ref,
        rights_policy_snapshot_digest=args.rights_policy_snapshot_digest,
    )
    # Re-read governance and manifest state immediately before recording
    # acceptance or invoking the trainer. A revocation, expiry or scope change
    # after the first check must not proceed on stale admission state.
    revalidated_admission = admit_dataset(
        args.governance_db, args.memory_db, args.manifest_id,
        owner_ref=args.owner_ref,
        model_family_ref=args.model_family_ref,
        training_purpose=args.training_purpose,
        project_ref=args.project_ref,
        dataset_scope_ref=args.dataset_scope_ref,
        policy_version_ref=args.policy_version_ref,
        rights_policy_snapshot_ref=args.rights_policy_snapshot_ref,
        rights_policy_snapshot_digest=args.rights_policy_snapshot_digest,
    )
    if _admission_snapshot(revalidated_admission) != _admission_snapshot(admission):
        raise AdmissionDenied("admission scope changed before training; refusing stale admission")
    admission = revalidated_admission
    admission_id = record_admission_decision(
        args.memory_db, admission,
        policy_version_ref=args.policy_version_ref,
        worker_job_ref=args.worker_job_ref,
    )
    result = train_admitted_dataset(
        admission, ArtifactStore(args.artifact_store),
        admission_id=admission_id, steps=args.steps, seed=args.seed,
    )
    print(json.dumps({
        "schema_version": "aurions.training-worker-result.v1",
        "worker_job_ref": args.worker_job_ref,
        "status": "completed",
        "admission_id": admission_id,
        "training_result": {
            **asdict(result),
            "checkpoint": asdict(result.checkpoint),
        },
    }, sort_keys=True))


if __name__ == "__main__":
    main()
