from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import Mock, patch

from aurions_ml import training_worker
from aurions_ml.admission import AdmissionDenied, AdmissionResult


def _admission_fixture() -> AdmissionResult:
    return AdmissionResult(
        manifest_id="00000000-0000-4000-8000-000000000001",
        manifest_digest="a" * 64,
        owner_ref="owner:aurions",
        model_family_ref="model:aurions-v1",
        training_purpose="foundation_pretraining",
        policy_version_ref="policy:dataset-rights-v1",
        sources=(),
        splits=(),
        derived_artifact_refs=(),
    )


@dataclass
class FakeArtifactRef:
    uri: str
    sha256: str
    size_bytes: int


@dataclass
class FakeTrainingResult:
    candidate_status: str
    activation_eligible: bool
    initial_validation_loss: float
    final_validation_loss: float
    held_out_loss: float
    checkpoint: FakeArtifactRef


def test_training_worker_performs_admission_before_training_and_emits_json(capsys):
    admission = _admission_fixture()
    store = object()
    result = FakeTrainingResult(
        candidate_status="quarantined",
        activation_eligible=False,
        initial_validation_loss=5.0,
        final_validation_loss=4.0,
        held_out_loss=4.5,
        checkpoint=FakeArtifactRef("artifact://sha256/" + "a" * 64, "a" * 64, 128),
    )
    admit = Mock(side_effect=[admission, admission])
    record = Mock(return_value="admission:recorded")
    train = Mock(return_value=result)

    argv = [
        "training_worker",
        "--governance-db", "/data/governance.sqlite",
        "--memory-db", "/data/memory.sqlite",
        "--artifact-store", "/data/artifacts",
        "--manifest-id", "00000000-0000-4000-8000-000000000001",
        "--owner-ref", "owner:aurions",
        "--model-family-ref", "model:aurions-v1",
        "--training-purpose", "foundation_pretraining",
        "--project-ref", "project:aurions",
        "--dataset-scope-ref", "dataset:foundation-v1",
        "--policy-version-ref", "policy:dataset-rights-v1",
        "--rights-policy-snapshot-ref", "artifact://sha256/" + "b" * 64,
        "--rights-policy-snapshot-digest", "b" * 64,
        "--worker-job-ref", "worker-job:pilot-1",
        "--steps", "42",
        "--seed", "77",
    ]

    with (
        patch.object(sys, "argv", argv),
        patch.object(training_worker, "admit_dataset", admit),
        patch.object(training_worker, "record_admission_decision", record),
        patch.object(training_worker, "ArtifactStore", return_value=store) as store_factory,
        patch.object(training_worker, "train_admitted_dataset", train),
    ):
        training_worker.main()

    assert admit.call_count == 2
    record.assert_called_once_with(
        Path("/data/memory.sqlite"),
        admission,
        policy_version_ref="policy:dataset-rights-v1",
        worker_job_ref="worker-job:pilot-1",
    )
    store_factory.assert_called_once_with(Path("/data/artifacts"))
    train.assert_called_once()
    train_args, train_kwargs = train.call_args
    assert train_args == (admission, store)
    assert train_kwargs["admission_id"] == "admission:recorded"
    assert train_kwargs["steps"] == 42
    assert train_kwargs["seed"] == 77
    assert callable(train_kwargs["admission_revalidator"])

    output = json.loads(capsys.readouterr().out)
    assert output["schema_version"] == "aurions.training-worker-result.v1"
    assert output["worker_job_ref"] == "worker-job:pilot-1"
    assert output["status"] == "completed"
    assert output["admission_id"] == "admission:recorded"
    assert output["training_result"]["candidate_status"] == "quarantined"
    assert output["training_result"]["activation_eligible"] is False
    assert output["training_result"]["initial_validation_loss"] == 5.0
    assert output["training_result"]["checkpoint"]["sha256"] == "a" * 64


def test_training_worker_stops_if_just_in_time_revalidation_fails():
    admission = object()
    argv = [
        "training_worker",
        "--governance-db", "/data/governance.sqlite",
        "--memory-db", "/data/memory.sqlite",
        "--artifact-store", "/data/artifacts",
        "--manifest-id", "00000000-0000-4000-8000-000000000001",
        "--owner-ref", "owner:aurions",
        "--model-family-ref", "model:aurions-v1",
        "--training-purpose", "foundation_pretraining",
        "--project-ref", "project:aurions",
        "--dataset-scope-ref", "dataset:foundation-v1",
        "--policy-version-ref", "policy:dataset-rights-v1",
        "--rights-policy-snapshot-ref", "artifact://sha256/" + "b" * 64,
        "--rights-policy-snapshot-digest", "b" * 64,
        "--worker-job-ref", "worker-job:pilot-1",
    ]
    record = Mock(return_value="admission:recorded")
    train = Mock()

    with (
        patch.object(sys, "argv", argv),
        patch.object(
            training_worker, "admit_dataset",
            side_effect=[admission, RuntimeError("authorization revoked before training")],
        ) as admit,
        patch.object(training_worker, "record_admission_decision", record),
        patch.object(training_worker, "train_admitted_dataset", train),
    ):
        try:
            training_worker.main()
        except RuntimeError as error:
            assert str(error) == "authorization revoked before training"
        else:
            raise AssertionError("training worker continued after failed revalidation")

    assert admit.call_count == 2
    record.assert_not_called()
    train.assert_not_called()


def test_training_worker_rejects_changed_admission_snapshot():
    initial = _admission_fixture()
    changed = AdmissionResult(
        manifest_id=initial.manifest_id,
        manifest_digest="c" * 64,
        owner_ref=initial.owner_ref,
        model_family_ref=initial.model_family_ref,
        training_purpose=initial.training_purpose,
        policy_version_ref=initial.policy_version_ref,
        sources=initial.sources,
        splits=initial.splits,
        derived_artifact_refs=initial.derived_artifact_refs,
    )
    argv = [
        "training_worker",
        "--governance-db", "/data/governance.sqlite",
        "--memory-db", "/data/memory.sqlite",
        "--artifact-store", "/data/artifacts",
        "--manifest-id", initial.manifest_id,
        "--owner-ref", initial.owner_ref,
        "--model-family-ref", initial.model_family_ref,
        "--training-purpose", "foundation_pretraining",
        "--project-ref", "project:aurions",
        "--dataset-scope-ref", "dataset:foundation-v1",
        "--policy-version-ref", initial.policy_version_ref,
        "--rights-policy-snapshot-ref", "artifact://sha256/" + "b" * 64,
        "--rights-policy-snapshot-digest", "b" * 64,
        "--worker-job-ref", "worker-job:pilot-1",
    ]
    record = Mock()
    train = Mock()
    with (
        patch.object(sys, "argv", argv),
        patch.object(training_worker, "admit_dataset", side_effect=[initial, changed]),
        patch.object(training_worker, "record_admission_decision", record),
        patch.object(training_worker, "train_admitted_dataset", train),
    ):
        try:
            training_worker.main()
        except AdmissionDenied as error:
            assert "admission scope changed" in str(error)
        else:
            raise AssertionError("training worker accepted a changed admission snapshot")
    record.assert_not_called()
    train.assert_not_called()


def test_training_worker_stops_before_recording_or_training_when_admission_fails():
    argv = [
        "training_worker",
        "--governance-db", "/data/governance.sqlite",
        "--memory-db", "/data/memory.sqlite",
        "--artifact-store", "/data/artifacts",
        "--manifest-id", "00000000-0000-4000-8000-000000000001",
        "--owner-ref", "owner:aurions",
        "--model-family-ref", "model:aurions-v1",
        "--training-purpose", "foundation_pretraining",
        "--project-ref", "project:aurions",
        "--dataset-scope-ref", "dataset:foundation-v1",
        "--policy-version-ref", "policy:dataset-rights-v1",
        "--rights-policy-snapshot-ref", "artifact://sha256/" + "b" * 64,
        "--rights-policy-snapshot-digest", "b" * 64,
        "--worker-job-ref", "worker-job:pilot-1",
    ]
    record = Mock()
    train = Mock()

    with (
        patch.object(sys, "argv", argv),
        patch.object(training_worker, "admit_dataset", side_effect=RuntimeError("admission denied")),
        patch.object(training_worker, "record_admission_decision", record),
        patch.object(training_worker, "train_admitted_dataset", train),
    ):
        try:
            training_worker.main()
        except RuntimeError as error:
            assert str(error) == "admission denied"
        else:
            raise AssertionError("training worker continued after admission failure")

    record.assert_not_called()
    train.assert_not_called()

    
def test_worker_start_gate_accepts_only_the_valid_release_byte():
    import os

    read_fd, write_fd = os.pipe()
    try:
        assert os.write(write_fd, b"\x01") == 1
    finally:
        os.close(write_fd)
    with patch.dict(os.environ, {"AURIONS_WORKER_START_GATE_FD": str(read_fd)}):
        training_worker._await_supervisor_start_gate()


def test_worker_start_gate_rejects_an_invalid_release_byte():
    import os

    read_fd, write_fd = os.pipe()
    try:
        assert os.write(write_fd, b"\x02") == 1
    finally:
        os.close(write_fd)
    with patch.dict(os.environ, {"AURIONS_WORKER_START_GATE_FD": str(read_fd)}):
        try:
            training_worker._await_supervisor_start_gate()
        except SystemExit as error:
            assert str(error) == "training worker start gate closed before durable process registration"
        else:
            raise AssertionError("training worker accepted an invalid start-gate token")


def test_worker_start_gate_treats_pipe_eof_as_closed():
    import os

    read_fd, write_fd = os.pipe()
    os.close(write_fd)
    with patch.dict(os.environ, {"AURIONS_WORKER_START_GATE_FD": str(read_fd)}):
        try:
            training_worker._await_supervisor_start_gate()
        except SystemExit as error:
            assert str(error) == "training worker start gate closed before durable process registration"
        else:
            raise AssertionError("training worker continued after start-gate EOF")


def test_training_worker_main_has_no_admission_side_effect_before_gate():
    import os

    read_fd, write_fd = os.pipe()
    os.close(write_fd)
    admit = Mock()
    record = Mock()
    train = Mock()
    with (
        patch.dict(os.environ, {"AURIONS_WORKER_START_GATE_FD": str(read_fd)}),
        patch.object(training_worker, "admit_dataset", admit),
        patch.object(training_worker, "record_admission_decision", record),
        patch.object(training_worker, "train_admitted_dataset", train),
    ):
        try:
            training_worker.main()
        except SystemExit as error:
            assert str(error) == "training worker start gate closed before durable process registration"
        else:
            raise AssertionError("training worker parsed arguments before rejecting a closed gate")
    admit.assert_not_called()
    record.assert_not_called()
    train.assert_not_called()
