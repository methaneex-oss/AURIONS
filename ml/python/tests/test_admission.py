import hashlib
import json
import sqlite3
import uuid
from pathlib import Path

import pytest

from aurions_ml.admission import AdmissionDenied, _connect_read_only, admit_dataset
from aurions_ml.artifact_store import ArtifactStore
from aurions_ml.training import train_admitted_dataset, _sample_training_window_indices

OWNER = "owner:aurions-test"
MODEL = "model:aurions-base"
PURPOSE = "foundation_pretraining"
MANIFEST = uuid.UUID("f6e8bb55-8a73-4ef1-87c6-0f9f7a8f2a10")
AUTHORIZATION = uuid.UUID("4b8d98c7-6e25-4e2d-91d5-6f0a3c3f1011")
APPROVAL = uuid.UUID("c9f5f0bd-4f17-4a5d-a2c7-16e63b2a9001")
DECISION = uuid.UUID("2f0c3c5a-0e83-4c4d-9d7f-22bb1cce0002")
DIGEST = "a" * 64
TERMS = "b" * 64
POLICY = "c" * 64
PROJECT = "project:aurions"
DATASET_SCOPE = "scope:foundation"
POLICY_REF = "policy:v1"


def build_databases(tmp_path: Path, *, status="active", expires_at=None, training="allow",
                    terms_digest=TERMS, lifecycle="sealed", seal=True, revoked=False,
                    private_classification="public", private_auth=None, include_auth=True,
                    artifact_store: ArtifactStore | None = None):
    governance_path = tmp_path / "governance.db"
    memory_path = tmp_path / "memory.db"
    source_bytes = ("Authorized synthetic source for AURIONS model tests. " * 80).encode("utf-8")
    source_digest = hashlib.sha256(source_bytes).hexdigest() if artifact_store else DIGEST
    source_artifact_ref = artifact_store.put_bytes(source_bytes).uri if artifact_store else "artifact:source-one"
    split_artifacts = {}
    split_texts = {
        "train": "\n".join(
            f"AURIONS learns from authorized training experience number {index}. "
            f"Evidence is evaluated with record {index}."
            for index in range(240)
        ),
        "validation": "\n".join(
            f"AURIONS evaluates predictions on validation sample number {index}. "
            f"Evidence remains separate for sample {index}."
            for index in range(240, 360)
        ),
        "held_out": "\n".join(
            f"AURIONS predicts on held out example number {index}. "
            f"Results are checked independently for example {index}."
            for index in range(360, 480)
        ),
    }
    for split_type, split_text in split_texts.items():
        split_bytes = split_text.encode("utf-8")
        split_artifacts[split_type] = (
            artifact_store.put_bytes(split_bytes).uri,
            hashlib.sha256(split_bytes).hexdigest(),
        ) if artifact_store else (f"split:{split_type}", DIGEST)
    g = sqlite3.connect(governance_path)
    g.executescript("""
        CREATE TABLE dataset_source_authorizations (
            authorization_id BLOB, authorization_revision INTEGER, owner_ref TEXT,
            source_ref TEXT, source_content_sha256 TEXT, source_origin_json TEXT,
            authorization_basis TEXT, license_or_terms_ref TEXT, license_or_terms_digest TEXT,
            permitted_purposes_json TEXT, training_permission TEXT,
            memory_retention_permission TEXT, private_data_classification TEXT,
            private_data_authorization_ref TEXT, project_ref TEXT, model_family_ref TEXT,
            dataset_scope_ref TEXT, policy_version_ref TEXT, valid_from_ms INTEGER,
            expires_at_ms INTEGER, status TEXT, revoked_at_ms INTEGER, record_digest TEXT,
            approval_request_id BLOB, decision_ref TEXT
        );
        CREATE TABLE approval_requests (
            request_id BLOB, owner_ref TEXT, operation_digest TEXT, requested_at_ms INTEGER,
            expires_at_ms INTEGER, state TEXT
        );
        CREATE TABLE approval_decisions (
            decision_id BLOB, request_id BLOB, authenticated_owner_ref TEXT, decision TEXT,
            approved_digest TEXT, decided_at_ms INTEGER, authentication_context_ref TEXT
        );
        CREATE TABLE dataset_source_authorization_revocations (
            authorization_id BLOB, authorization_record_digest TEXT
        );
    """)
    if include_auth:
        g.execute("""INSERT INTO dataset_source_authorizations VALUES
            (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            AUTHORIZATION.bytes, 1, OWNER, "source:one", source_digest, json.dumps({
                "acquisition_method": "https_fetch",
                "origin_ref": "https://example.org/source-one",
                "acquired_at": "2026-12-04T00:00:00Z",
            }), "license",
            "license:permissive", terms_digest, json.dumps([PURPOSE]), training, "deny",
            private_classification, private_auth, PROJECT, MODEL, DATASET_SCOPE, POLICY_REF,
            1, expires_at, status, None, DIGEST, APPROVAL.bytes, "decision:dataset-approval",
        ))
        g.execute("INSERT INTO approval_requests VALUES (?,?,?,?,?,?)", (
            APPROVAL.bytes, OWNER, DIGEST, 1, 1000, "approved",
        ))
        g.execute("INSERT INTO approval_decisions VALUES (?,?,?,?,?,?,?)", (
            DECISION.bytes, APPROVAL.bytes, OWNER, "approved", DIGEST, 2, "session:owner",
        ))
    if revoked:
        g.execute("INSERT INTO dataset_source_authorization_revocations VALUES (?,?)",
                  (AUTHORIZATION.bytes, DIGEST))
    g.commit()
    g.close()

    m = sqlite3.connect(memory_path)
    m.executescript("""
        CREATE TABLE dataset_manifests (
            manifest_id BLOB, owner_ref TEXT, model_family_ref TEXT, training_purpose TEXT,
            manifest_digest TEXT, rights_policy_snapshot_ref TEXT, rights_policy_snapshot_digest TEXT,
            lifecycle TEXT, manifest_artifact_ref TEXT, preprocessing_pipeline_ref TEXT,
            deduplication_report_ref TEXT, quality_report_ref TEXT,
            language_domain_classification_ref TEXT, curriculum_config_ref TEXT,
            derived_artifact_refs_json TEXT
        );
        CREATE TABLE dataset_manifest_seals (
            manifest_id BLOB, manifest_digest TEXT, authorization_check_digest TEXT
        );
        CREATE TABLE dataset_manifest_splits (manifest_id BLOB, split_type TEXT, split_ref TEXT, split_digest TEXT);
        CREATE TABLE dataset_manifest_lifecycle_events (manifest_id BLOB, lifecycle_state TEXT);
        CREATE TABLE dataset_manifest_sources (
            manifest_id BLOB, source_ref TEXT, source_content_sha256 TEXT, authorization_id BLOB,
            authorization_record_digest TEXT, license_or_terms_digest TEXT, source_artifact_ref TEXT,
            transformation_lineage_refs_json TEXT, owner_ref TEXT, model_family_ref TEXT
        );
    """)
    m.execute("""INSERT INTO dataset_manifests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
        MANIFEST.bytes, OWNER, MODEL, PURPOSE, DIGEST, "rights-snapshot:v1", POLICY,
        lifecycle, "manifest:one", "preprocess:v1", "dedup:v1", "quality:v1",
        "language-domain:v1", "curriculum:v1",
        json.dumps([item[0] for item in split_artifacts.values()] if artifact_store else []),
    ))
    if seal:
        m.execute("INSERT INTO dataset_manifest_seals VALUES (?,?,?)", (MANIFEST.bytes, DIGEST, TERMS))
    for split in ("train", "validation", "held_out"):
        m.execute("INSERT INTO dataset_manifest_splits VALUES (?,?,?,?)", (
            MANIFEST.bytes, split, split_artifacts[split][0], split_artifacts[split][1]
        ))
    if lifecycle != "sealed":
        m.execute("INSERT INTO dataset_manifest_lifecycle_events VALUES (?,?)", (MANIFEST.bytes, lifecycle))
    m.execute("""INSERT INTO dataset_manifest_sources VALUES (?,?,?,?,?,?,?,?,?,?)""", (
        MANIFEST.bytes, "source:one", source_digest, AUTHORIZATION.bytes, DIGEST, TERMS,
        source_artifact_ref,
        json.dumps([item[0] for item in split_artifacts.values()] if artifact_store else []),
        OWNER, MODEL,
    ))
    m.commit()
    m.close()
    return governance_path, memory_path


def admit(paths):
    return admit_dataset(
        *paths, str(MANIFEST), owner_ref=OWNER, model_family_ref=MODEL,
        training_purpose=PURPOSE, project_ref=PROJECT, dataset_scope_ref=DATASET_SCOPE,
        policy_version_ref=POLICY_REF, rights_policy_snapshot_ref="rights-snapshot:v1",
        rights_policy_snapshot_digest=POLICY, now_ms=100,
    )


def test_training_window_sampler_is_seeded_and_spans_the_corpus():
    first = _sample_training_window_indices(10000, 500, 1729)
    second = _sample_training_window_indices(10000, 500, 1729)
    assert first == second
    assert len(set(first)) == 500
    assert min(first) < 1000
    assert max(first) > 9000
    assert first != list(range(500))


def test_large_training_window_sampler_is_seeded_and_samples_without_replacement():
    first = _sample_training_window_indices(2_000_001, 500, 991)
    second = _sample_training_window_indices(2_000_001, 500, 991)
    assert first == second
    assert len(first) == 500
    assert len(set(first)) == 500
    assert min(first) < 100_000
    assert max(first) > 1_900_000


def test_training_window_sampler_cycles_without_adjacent_stride_bias():
    selected = _sample_training_window_indices(4, 10, 7)
    assert len(selected) == 10
    assert set(selected[:4]) == {0, 1, 2, 3}
    assert set(selected[4:8]) == {0, 1, 2, 3}


def test_admits_current_authorized_sealed_manifest_read_only(tmp_path: Path):
    paths = build_databases(tmp_path)
    result = admit(paths)
    assert result.manifest_id == str(MANIFEST)
    assert len(result.sources) == 1
    assert result.sources[0].source_ref == "source:one"
    assert result.sources[0].source_artifact_ref == "artifact:source-one"
    for path in paths:
        connection = _connect_read_only(path)
        assert connection.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            connection.execute("INSERT INTO dataset_source_authorization_revocations VALUES (?,?)",
                               (AUTHORIZATION.bytes, DIGEST)) if path == paths[0] else connection.execute(
                                   "INSERT INTO dataset_manifest_splits VALUES (?,?,?,?)",
                                   (MANIFEST.bytes, "x", "split:x", DIGEST),
                               )
        connection.close()


@pytest.mark.parametrize("overrides,reason", [
    ({"status": "revoked"}, "not active"),
    ({"expires_at": 100}, "expired"),
    ({"training": "deny"}, "permission"),
    ({"terms_digest": "d" * 64}, "terms digest"),
    ({"revoked": True}, "revocation"),
    ({"lifecycle": "quarantined"}, "lifecycle"),
    ({"seal": False}, "seal"),
    ({"include_auth": False}, "matching governance authorization"),
    ({"private_classification": "private"}, "explicit authorization"),
])
def test_denies_invalid_or_unproven_dataset(tmp_path: Path, overrides, reason):
    with pytest.raises(AdmissionDenied, match=reason):
        admit(build_databases(tmp_path, **overrides))


def test_denies_wrong_owner_scope(tmp_path: Path):
    paths = build_databases(tmp_path)
    with pytest.raises(AdmissionDenied, match="scope mismatch"):
        admit_dataset(
            *paths, str(MANIFEST), owner_ref="owner:other", model_family_ref=MODEL,
            training_purpose=PURPOSE, project_ref=PROJECT, dataset_scope_ref=DATASET_SCOPE,
            policy_version_ref=POLICY_REF, rights_policy_snapshot_ref="rights-snapshot:v1",
            rights_policy_snapshot_digest=POLICY, now_ms=100,
        )


def test_denies_project_dataset_and_policy_scope_mismatch(tmp_path: Path):
    paths = build_databases(tmp_path)
    with pytest.raises(AdmissionDenied, match="project scope mismatch"):
        admit_dataset(
            *paths, str(MANIFEST), owner_ref=OWNER, model_family_ref=MODEL,
            training_purpose=PURPOSE, project_ref="project:other",
            dataset_scope_ref=DATASET_SCOPE, policy_version_ref=POLICY_REF,
            rights_policy_snapshot_ref="rights-snapshot:v1",
            rights_policy_snapshot_digest=POLICY, now_ms=100,
        )


def test_denies_manifest_from_different_active_policy_snapshot(tmp_path: Path):
    paths = build_databases(tmp_path)
    with pytest.raises(AdmissionDenied, match="rights-policy snapshot"):
        admit_dataset(
            *paths, str(MANIFEST), owner_ref=OWNER, model_family_ref=MODEL,
            training_purpose=PURPOSE, project_ref=PROJECT,
            dataset_scope_ref=DATASET_SCOPE, policy_version_ref=POLICY_REF,
            rights_policy_snapshot_ref="rights-snapshot:v1",
            rights_policy_snapshot_digest="e" * 64, now_ms=100,
        )


def test_admitted_artifacts_train_and_emit_quarantined_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import aurions_ml.training as training_module

    evaluation_input_pointers = []
    original_evaluate = training_module._evaluate

    def record_evaluation(model, inputs, targets):
        evaluation_input_pointers.append(inputs.data_ptr())
        return original_evaluate(model, inputs, targets)

    monkeypatch.setattr(training_module, "_evaluate", record_evaluation)
    rng_before = training_module.torch.get_rng_state().clone()
    deterministic_before = training_module.torch.are_deterministic_algorithms_enabled()
    warn_only_before = training_module.torch.is_deterministic_algorithms_warn_only_enabled()
    thread_count_before = training_module.torch.get_num_threads()

    artifact_store = ArtifactStore(tmp_path / "artifacts")
    paths = build_databases(tmp_path, artifact_store=artifact_store)
    admission = admit(paths)
    result = train_admitted_dataset(
        admission, artifact_store, admission_id="admission:verified-test", steps=30, seed=29,
    )
    assert result.candidate_status == "quarantined"
    assert result.activation_eligible is False
    assert result.final_validation_loss < result.initial_validation_loss
    assert result.initial_held_out_loss is None
    assert result.held_out_loss > 0
    assert training_module.torch.equal(training_module.torch.get_rng_state(), rng_before)
    assert training_module.torch.are_deterministic_algorithms_enabled() == deterministic_before
    assert training_module.torch.is_deterministic_algorithms_warn_only_enabled() == warn_only_before
    assert training_module.torch.get_num_threads() == thread_count_before
    # Two validation evaluations bracket training; held-out is evaluated once,
    # only after the validation-based acceptance decision.
    assert len(evaluation_input_pointers) == 3
    assert evaluation_input_pointers[0] == evaluation_input_pointers[1]
    assert evaluation_input_pointers[2] != evaluation_input_pointers[1]
    stored = artifact_store.get_bytes(
        result.checkpoint.uri, expected_sha256=result.checkpoint.sha256
    )
    import io
    import torch
    checkpoint = torch.load(io.BytesIO(stored), map_location="cpu", weights_only=True)
    assert checkpoint["dataset_lineage"]["manifest_id"] == str(MANIFEST)
    assert checkpoint["dataset_lineage"]["admission_id"] == "admission:verified-test"
    assert checkpoint["dataset_lineage"]["policy_version_ref"] == POLICY_REF
    assert checkpoint["training"]["held_out_evaluation"] == "single_final_evaluation_only"
    assert "initial_held_out_loss" not in checkpoint["training"]
    assert len(checkpoint["dataset_lineage"]["sources"]) == 1
    assert {item["split_type"] for item in checkpoint["dataset_lineage"]["splits"]} == {
        "train", "validation", "held_out"
    }
    from aurions_ml.model import ByteBPETokenizer

    trained_tokenizer = ByteBPETokenizer.from_dict(checkpoint["tokenizer"])
    train_split = next(
        item for item in checkpoint["dataset_lineage"]["splits"]
        if item["split_type"] == "train"
    )
    assert trained_tokenizer.training_corpus_sha256 == train_split["content_sha256"]
    assert trained_tokenizer.vocab_size == checkpoint["architecture"]["vocab_size"]
    assert checkpoint["architecture"]["context_length"] == 2048

    # Missing policy lineage must prevent candidate loading.
    checkpoint["dataset_lineage"].pop("policy_version_ref")
    malformed_buffer = io.BytesIO()
    torch.save(checkpoint, malformed_buffer)
    from aurions_ml.inference import load_candidate_model_from_bytes
    with pytest.raises(ValueError, match="policy_version_ref"):
        load_candidate_model_from_bytes(malformed_buffer.getvalue())

    # Restore valid lineage before isolating the held-out evidence rejection.
    checkpoint["dataset_lineage"]["policy_version_ref"] = POLICY_REF

    # The admitted-data checkpoint is now consumable by the local model path,
    # but remains quarantined and cannot enter the active-model path.
    from aurions_ml.inference import generate, load_candidate_model

    candidate_path = tmp_path / "candidate.pt"
    candidate_path.write_bytes(stored)
    loaded_model, _ = load_candidate_model(candidate_path)
    assert loaded_model.training is False

    # The loader accepts the single-final held-out evidence contract without
    # requiring a baseline held-out score or claiming held-out improvement.
    checkpoint["training"].pop("held_out_evaluation")
    invalid_evidence_buffer = io.BytesIO()
    torch.save(checkpoint, invalid_evidence_buffer)
    with pytest.raises(ValueError, match="single final held-out evaluation"):
        load_candidate_model_from_bytes(invalid_evidence_buffer.getvalue())

    generated = generate(candidate_path, "AURIONS", max_new_tokens=8)
    assert generated.startswith("AURIONS")
    with pytest.raises(ValueError, match="prompt exceeds candidate context length"):
        generate(candidate_path, "Z" * 2300, max_new_tokens=1)


def test_training_revalidates_rights_before_each_optimizer_step_and_aborts_on_revocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import torch

    artifact_root = tmp_path / "artifacts"
    artifact_store = ArtifactStore(artifact_root)
    paths = build_databases(tmp_path, artifact_store=artifact_store)
    admission = admit(paths)
    optimizer_steps = 0
    original_step = torch.optim.AdamW.step

    def counted_step(optimizer, *args, **kwargs):
        nonlocal optimizer_steps
        optimizer_steps += 1
        return original_step(optimizer, *args, **kwargs)

    monkeypatch.setattr(torch.optim.AdamW, "step", counted_step)

    def revalidate_admission():
        if optimizer_steps >= 1:
            with sqlite3.connect(paths[0]) as connection:
                connection.execute(
                    "UPDATE dataset_source_authorizations SET status='revoked' WHERE authorization_id=?",
                    (AUTHORIZATION.bytes,),
                )
        return admit(paths)

    with pytest.raises(AdmissionDenied, match="not active"):
        train_admitted_dataset(
            admission, artifact_store, admission_id="admission:revocation-test",
            steps=30, seed=29, admission_revalidator=revalidate_admission,
        )

    assert optimizer_steps == 1
    stored_files = [item for item in (artifact_root / "sha256").rglob("*") if item.is_file()]
    # Only the source and three manifest split artifacts exist; no candidate
    # checkpoint may be published after authorization is revoked.
    assert len(stored_files) == 4


def test_training_stops_before_optimizer_update_when_admission_scope_changes(tmp_path: Path):
    from dataclasses import replace
    import torch

    artifact_root = tmp_path / "artifacts"
    artifact_store = ArtifactStore(artifact_root)
    admission = admit(build_databases(tmp_path, artifact_store=artifact_store))
    optimizer_steps = 0
    original_step = torch.optim.AdamW.step

    def counted_step(optimizer, *args, **kwargs):
        nonlocal optimizer_steps
        optimizer_steps += 1
        return original_step(optimizer, *args, **kwargs)

    def changed_scope():
        return replace(admission, policy_version_ref="policy:unexpected-revision")

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(torch.optim.AdamW, "step", counted_step)
        with pytest.raises(RuntimeError, match="admission scope changed during training"):
            train_admitted_dataset(
                admission, artifact_store, admission_id="admission:scope-change",
                steps=30, seed=31, admission_revalidator=changed_scope,
            )

    assert optimizer_steps == 0
    stored_files = [item for item in (artifact_root / "sha256").rglob("*") if item.is_file()]
    assert len(stored_files) == 4


def test_training_rejects_non_integer_controls(tmp_path: Path):
    artifact_store = ArtifactStore(tmp_path / "artifacts")
    admission = admit(build_databases(tmp_path, artifact_store=artifact_store))
    with pytest.raises(ValueError, match="steps must be an integer"):
        train_admitted_dataset(admission, artifact_store, admission_id="admission:test", steps=2.5)
    with pytest.raises(ValueError, match="seed must be an integer"):
        train_admitted_dataset(admission, artifact_store, admission_id="admission:test", steps=2, seed=1.5)


def test_training_rejects_unimplemented_objective(tmp_path: Path):
    from dataclasses import replace

    artifact_store = ArtifactStore(tmp_path / "artifacts")
    admission = admit(build_databases(tmp_path, artifact_store=artifact_store))
    with pytest.raises(ValueError, match="only the foundation_pretraining"):
        train_admitted_dataset(
            replace(admission, training_purpose="instruction_sft"), artifact_store,
            admission_id="admission:test", steps=5,
        )


def test_training_rejects_missing_source_to_split_lineage(tmp_path: Path):
    from dataclasses import replace

    artifact_store = ArtifactStore(tmp_path / "artifacts")
    admission = admit(build_databases(tmp_path, artifact_store=artifact_store))
    source = replace(admission.sources[0], transformation_lineage_refs=())
    with pytest.raises(ValueError, match="not bound to source and manifest lineage"):
        train_admitted_dataset(
            replace(admission, sources=(source,)), artifact_store,
            admission_id="admission:test", steps=5,
        )



def test_foundation_pretraining_rejects_private_sources_even_with_explicit_authorization(tmp_path: Path):
    paths = build_databases(
        tmp_path, private_classification="private",
        private_auth="owner:explicit-private-data-approval",
    )
    with pytest.raises(AdmissionDenied, match="Foundation Corpus v1 excludes private/personal sources"):
        admit(paths)

