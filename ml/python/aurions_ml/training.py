"""Train a quarantined AURIONS model candidate from an admitted dataset manifest."""

from __future__ import annotations

import io
import math
import json
from dataclasses import asdict, dataclass
from typing import Callable
from functools import wraps

import torch
import torch.nn.functional as F

from .admission import AdmissionResult
from .artifact_store import ArtifactIntegrityError, ArtifactRef, ArtifactStore
from .model import ByteBPETokenizer, DecoderConfig, DecoderOnlyTransformer


EVALUATION_WINDOW_SAMPLE_COUNT = 32


def _preserve_torch_runtime(function):
    """Keep training's deterministic CPU setup and RNG seed local to this call."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        deterministic = torch.are_deterministic_algorithms_enabled()
        warn_only = torch.is_deterministic_algorithms_warn_only_enabled()
        thread_count = torch.get_num_threads()
        rng_state = torch.get_rng_state()
        try:
            return function(*args, **kwargs)
        finally:
            torch.set_rng_state(rng_state)
            torch.use_deterministic_algorithms(deterministic, warn_only=warn_only)
            torch.set_num_threads(thread_count)
    return wrapped


@dataclass(frozen=True)
class TrainingResult:
    checkpoint: ArtifactRef
    candidate_status: str
    activation_eligible: bool
    parameter_count: int
    steps: int
    initial_validation_loss: float
    final_validation_loss: float
    initial_held_out_loss: float | None
    held_out_loss: float
    admission_manifest_id: str
    admission_id: str


def _make_windows(text: str, tokenizer: ByteBPETokenizer, context: int) -> tuple[torch.Tensor, torch.Tensor]:
    tokens = torch.tensor(tokenizer.encode(text), dtype=torch.long)
    if tokens.numel() < context + 1:
        raise ValueError("dataset split is too short for the configured context")
    # unfold creates overlapping views rather than materializing an O(N*context)
    # copy of the entire corpus. This keeps larger admitted datasets tractable.
    windows = tokens.unfold(0, context + 1, 1)
    return windows[:, :context], windows[:, 1:]


def _sample_training_window_indices(sample_count: int, steps: int, seed: int) -> list[int]:
    """Choose deterministic, corpus-wide training windows without adjacent-window bias."""
    if type(sample_count) is not int or sample_count < 1:
        raise ValueError("sample_count must be a positive integer")
    if type(steps) is not int or steps < 1:
        raise ValueError("steps must be a positive integer")
    generator = torch.Generator(device="cpu")
    generator.manual_seed(seed)
    selected: list[int] = []
    # A bounded permutation avoids repeatedly training on almost identical
    # overlapping windows when the admitted corpus is smaller than one million
    # windows. For larger corpora, draw a bounded random sample without
    # allocating a corpus-sized permutation tensor.
    while len(selected) < steps:
        remaining = steps - len(selected)
        if sample_count <= 1_000_000:
            order = torch.randperm(sample_count, generator=generator)
            selected.extend(order[:min(remaining, sample_count)].tolist())
        else:
            # Floyd's algorithm samples without replacement in O(remaining)
            # memory, avoiding a corpus-sized permutation for large datasets.
            take = min(remaining, sample_count)
            chosen: set[int] = set()
            cycle: list[int] = []
            for upper in range(sample_count - take, sample_count):
                candidate = int(torch.randint(upper + 1, (1,), generator=generator).item())
                value = upper if candidate in chosen else candidate
                chosen.add(value)
                cycle.append(value)
            selected.extend(cycle)
    return selected


def _evaluate(
    model: DecoderOnlyTransformer,
    inputs: torch.Tensor,
    targets: torch.Tensor,
) -> float:
    model.eval()
    if len(inputs) == 0 or len(inputs) != len(targets):
        raise ValueError("evaluation windows must be non-empty and aligned")
    # Evaluate a deterministic, evenly spaced sample across the split rather
    # than only its first window. Keep batch size one because long-context
    # attention makes larger evaluation batches disproportionately expensive.
    sample_count = min(EVALUATION_WINDOW_SAMPLE_COUNT, len(inputs))
    if sample_count == 1:
        indices = [0]
    else:
        indices = [index * (len(inputs) - 1) // (sample_count - 1)
                   for index in range(sample_count)]
    total_loss = 0.0
    total_tokens = 0
    with torch.no_grad():
        for index in indices:
            logits = model(inputs[index:index + 1])
            target = targets[index:index + 1]
            total_loss += float(F.cross_entropy(
                logits.reshape(-1, model.config.vocab_size),
                target.reshape(-1), reduction="sum"
            ))
            total_tokens += target.numel()
    return total_loss / total_tokens


@_preserve_torch_runtime
def train_admitted_dataset(
    admission: AdmissionResult,
    artifact_store: ArtifactStore,
    *,
    admission_id: str,
    steps: int = 60,
    seed: int = 1729,
    admission_revalidator: Callable[[], AdmissionResult] | None = None,
) -> TrainingResult:
    """Verify admitted artifact bytes, train next-token prediction, and store a candidate.

    All three manifest splits are mandatory. Source artifacts are independently
    re-hashed before training. The result remains quarantined and non-activatable.
    """
    if admission.training_purpose != "foundation_pretraining":
        raise ValueError("only the foundation_pretraining objective is implemented")
    if type(steps) is not int or steps < 2 or steps > 500:
        raise ValueError("steps must be an integer between 2 and 500")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if not admission_id:
        raise ValueError("admission_id is required")
    split_map = {split.split_type: split for split in admission.splits}
    if set(split_map) != {"train", "validation", "held_out"} or len(split_map) != 3:
        raise ValueError("admitted manifest must contain exactly train, validation and held_out splits")
    split_refs = {split.artifact_ref for split in admission.splits}
    split_digests = {split.content_sha256 for split in admission.splits}
    if len(split_refs) != 3 or len(split_digests) != 3:
        raise ValueError("train, validation and held_out splits must have distinct artifacts and content digests")
    declared_derived = set(admission.derived_artifact_refs)
    source_lineage_refs = {
        ref for source in admission.sources for ref in source.transformation_lineage_refs
    }
    if not split_refs.issubset(declared_derived) or not split_refs.issubset(source_lineage_refs):
        raise ValueError("dataset split artifacts are not bound to source and manifest lineage")

    source_lineage = []
    for source in admission.sources:
        artifact_store.get_bytes(
            source.source_artifact_ref, expected_sha256=source.source_content_sha256
        )
        source_lineage.append({
            "source_ref": source.source_ref,
            "source_content_sha256": source.source_content_sha256,
            "source_origin_json": source.source_origin_json,
            "license_or_terms_ref": source.license_or_terms_ref,
            "license_or_terms_digest": source.license_or_terms_digest,
            "source_artifact_ref": source.source_artifact_ref,
            "authorization_id": source.authorization_id,
            "authorization_record_digest": source.authorization_record_digest,
            "approval_decision_ref": source.approval_decision_ref,
            "transformation_lineage_refs": list(source.transformation_lineage_refs),
        })

    split_text: dict[str, str] = {}
    split_lineage = []
    for split_type in ("train", "validation", "held_out"):
        split = split_map[split_type]
        content = artifact_store.get_bytes(split.artifact_ref, expected_sha256=split.content_sha256)
        try:
            decoded = content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ArtifactIntegrityError(f"{split_type} split is not valid UTF-8 text") from error
        if not decoded.strip():
            raise ValueError(f"{split_type} split is empty")
        split_text[split_type] = decoded
        split_lineage.append({
            "split_type": split_type,
            "artifact_ref": split.artifact_ref,
            "content_sha256": split.content_sha256,
        })

    # Seed only the CPU generator used by this CPU training path.
    torch.random.default_generator.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    # Learn merges from the training split only. Validation and held-out text
    # never influence the tokenizer vocabulary or merge ranking.
    # Repetitive training corpora can be compressed into fewer than one context
    # window by aggressive BPE merges. Bound merge count using training data
    # alone; validation and held-out text never influence tokenizer fitting.
    context_length = 2048
    tokenizer = ByteBPETokenizer.train(
        split_text["train"], vocab_size=512, min_tokens=context_length + 1
    )
    if len(tokenizer.encode(split_text["train"])) < context_length + 1:
        raise ValueError("training split is too short to produce one model context after tokenization")
    if tokenizer.training_corpus_sha256 != split_map["train"].content_sha256:
        raise RuntimeError("tokenizer training corpus digest does not match the admitted train split")
    config = DecoderConfig(
        vocab_size=tokenizer.vocab_size,
        context_length=context_length, width=48, heads=4, layers=2, feed_forward_width=128
    )
    train_x, train_y = _make_windows(split_text["train"], tokenizer, config.context_length)
    validation_x, validation_y = _make_windows(
        split_text["validation"], tokenizer, config.context_length
    )
    held_out_x, held_out_y = _make_windows(
        split_text["held_out"], tokenizer, config.context_length
    )

    model = DecoderOnlyTransformer(config)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=0.01)
    initial_validation_loss = _evaluate(model, validation_x, validation_y)

    model.train()
    sample_count = len(train_x)
    training_window_indices = _sample_training_window_indices(sample_count, steps, seed + 1)
    # Revalidate the complete admission scope immediately before every optimizer
    # update. This bounds authorization revocation exposure to at most one update.
    def admission_snapshot(value: AdmissionResult) -> str:
        payload = asdict(value)
        payload["sources"] = sorted(payload["sources"], key=lambda item: item["source_ref"])
        payload["splits"] = sorted(payload["splits"], key=lambda item: item["split_type"])
        payload["derived_artifact_refs"] = sorted(payload["derived_artifact_refs"])
        return json.dumps(payload, sort_keys=True, separators=(",", ":"))

    expected_admission = admission_snapshot(admission)
    for index in training_window_indices:
        if admission_revalidator is not None:
            refreshed = admission_revalidator()
            if not isinstance(refreshed, AdmissionResult):
                raise TypeError("admission revalidator must return AdmissionResult")
            if admission_snapshot(refreshed) != expected_admission:
                raise RuntimeError("admission scope changed during training; refusing further optimizer updates")
        batch_x = train_x[index : index + 1]
        batch_y = train_y[index : index + 1]
        optimizer.zero_grad(set_to_none=True)
        logits = model(batch_x)
        loss = F.cross_entropy(logits.reshape(-1, config.vocab_size), batch_y.reshape(-1))
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

    final_validation_loss = _evaluate(model, validation_x, validation_y)
    if not final_validation_loss < initial_validation_loss:
        raise RuntimeError(
            "training failed to improve validation loss: "
            f"{initial_validation_loss:.6f} -> {final_validation_loss:.6f}"
        )
    # Held-out is evaluated once, after all validation-based training decisions.
    held_out_loss = _evaluate(model, held_out_x, held_out_y)
    if not all(math.isfinite(value) for value in (
        initial_validation_loss, final_validation_loss, held_out_loss
    )):
        raise RuntimeError("training produced non-finite validation or held-out loss")

    payload = {
        "format": "aurions-model-checkpoint-v1",
        "artifact_kind": "dataset-trained-candidate",
        "candidate_status": "quarantined",
        "activation_eligible": False,
        "activation_block_reason": "candidate evaluation and owner activation are not implemented",
        "initialization": "random",
        "objective": "autoregressive-next-token-prediction",
        "tokenizer": tokenizer.to_dict(),
        "architecture": model.architecture_manifest(),
        "dataset_lineage": {
            "manifest_id": admission.manifest_id,
            "manifest_digest": admission.manifest_digest,
            "admission_id": admission_id,
            "owner_ref": admission.owner_ref,
            "model_family_ref": admission.model_family_ref,
            "training_purpose": admission.training_purpose,
            "policy_version_ref": admission.policy_version_ref,
            "sources": source_lineage,
            "splits": split_lineage,
            "derived_artifact_refs": list(admission.derived_artifact_refs),
        },
        "training": {
            "seed": seed,
            "steps": steps,
            "initial_validation_loss": initial_validation_loss,
            "final_validation_loss": final_validation_loss,
            "held_out_loss": held_out_loss,
            "held_out_evaluation": "single_final_evaluation_only",
            "evaluation_protocol": {
                "method": "deterministic_evenly_spaced_windows",
                "maximum_windows_per_split": EVALUATION_WINDOW_SAMPLE_COUNT,
                "actual_validation_windows": min(EVALUATION_WINDOW_SAMPLE_COUNT, len(validation_x)),
                "actual_held_out_windows": min(EVALUATION_WINDOW_SAMPLE_COUNT, len(held_out_x)),
                "held_out_access": "single_final_evaluation_only",
            },
            "corpus_kind": "admitted-manifest-artifacts",
            "data_scope": "manifest-authorized-splits-only",
        },
        "state_dict": model.state_dict(),
        "optimizer_state_dict": optimizer.state_dict(),
        "torch_rng_state": torch.get_rng_state(),
    }
    buffer = io.BytesIO()
    torch.save(payload, buffer)
    checkpoint = artifact_store.put_bytes(buffer.getvalue())
    stored = artifact_store.get_bytes(checkpoint.uri, expected_sha256=checkpoint.sha256)
    loaded = torch.load(io.BytesIO(stored), map_location="cpu", weights_only=True)
    if (loaded.get("dataset_lineage", {}).get("manifest_digest") != admission.manifest_digest or
            loaded.get("activation_eligible") is not False):
        raise RuntimeError("stored checkpoint failed lineage/quarantine verification")

    return TrainingResult(
        checkpoint=checkpoint,
        candidate_status="quarantined",
        activation_eligible=False,
        parameter_count=sum(parameter.numel() for parameter in model.parameters()),
        steps=steps,
        initial_validation_loss=initial_validation_loss,
        final_validation_loss=final_validation_loss,
        initial_held_out_loss=None,
        held_out_loss=held_out_loss,
        admission_manifest_id=admission.manifest_id,
        admission_id=admission_id,
    )
