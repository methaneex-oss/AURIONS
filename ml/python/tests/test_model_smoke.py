import hashlib
import math
from pathlib import Path

import torch

from aurions_ml.model import ByteBPETokenizer, ByteTokenizer, DecoderConfig, DecoderOnlyTransformer
from aurions_ml.smoke_train import run_smoke_training
from aurions_ml.training import _evaluate




def test_split_evaluation_samples_across_full_range_deterministically():
    class TrackingModel(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.config = type("Config", (), {"vocab_size": 2})()
            self.visited = []

        def forward(self, token_ids):
            self.visited.append(int(token_ids[0, 0]))
            return torch.zeros((token_ids.shape[0], token_ids.shape[1], 2))

    model = TrackingModel()
    inputs = torch.arange(10, dtype=torch.long).reshape(10, 1)
    targets = torch.zeros_like(inputs)
    loss = _evaluate(model, inputs, targets)
    assert math.isfinite(loss)
    assert model.visited == [0, 1, 2, 3, 5, 6, 7, 9]


def test_byte_tokenizer_round_trips_multilingual_utf8():
    tokenizer = ByteTokenizer()
    text = "Hello, 你好, مرحبا, Ẹ káàbọ̀"
    assert tokenizer.decode(tokenizer.encode(text)) == text


def test_trainable_bpe_tokenizer_is_deterministic_versioned_and_multilingual():
    training_text = "\n".join(
        f"AURIONS learns from training example {index}." for index in range(80)
    )
    tokenizer = ByteBPETokenizer.train(training_text, vocab_size=320)
    multilingual = "Hello, 你好, مرحبا, Ẹ káàbọ̀, ગુજરાતી"
    assert tokenizer.vocab_size > ByteBPETokenizer.BASE_VOCAB_SIZE
    assert tokenizer.decode(tokenizer.encode(multilingual)) == multilingual
    assert tokenizer.training_corpus_sha256 == hashlib.sha256(
        training_text.encode("utf-8")
    ).hexdigest()

    restored = ByteBPETokenizer.from_dict(tokenizer.to_dict())
    assert restored.to_dict() == tokenizer.to_dict()
    assert restored.encode(multilingual) == tokenizer.encode(multilingual)


def test_bpe_merge_budget_preserves_minimum_training_context():
    training_text = "repeated phrase " * 400
    tokenizer = ByteBPETokenizer.train(
        training_text, vocab_size=512, min_tokens=2049
    )
    assert len(tokenizer.encode(training_text)) >= 2049
    assert tokenizer.training_corpus_sha256 == hashlib.sha256(
        training_text.encode("utf-8")
    ).hexdigest()



def test_bpe_rejects_oversized_training_and_encoding_input():
    tokenizer = ByteBPETokenizer.train("repeated phrase " * 4, vocab_size=300)
    oversized = "x" * (ByteBPETokenizer.MAX_INPUT_BYTES + 1)
    try:
        ByteBPETokenizer.train(oversized)
    except ValueError as error:
        assert "input byte limit" in str(error)
    else:
        raise AssertionError("oversized training input was accepted")

    try:
        tokenizer.encode(oversized)
    except ValueError as error:
        assert "input byte limit" in str(error)
    else:
        raise AssertionError("oversized encoding input was accepted")

def test_transformer_is_causal():
    torch.manual_seed(7)
    model = DecoderOnlyTransformer(
        DecoderConfig(context_length=8, width=16, heads=4, layers=1, feed_forward_width=32)
    ).eval()
    first = torch.tensor([[1, 2, 3, 4]])
    changed_future = torch.tensor([[1, 2, 99, 100]])
    with torch.no_grad():
        a = model(first)
        b = model(changed_future)
    assert torch.allclose(a[:, :2], b[:, :2], atol=1e-6, rtol=0.0)


def test_random_initialized_model_trains_and_checkpoint_reloads(tmp_path: Path):
    result = run_smoke_training(tmp_path / "baseline.pt", steps=60)
    assert result["parameters"] > 10_000
    assert result["final_heldout_loss"] < result["initial_heldout_loss"]
    assert result["max_reload_logit_delta"] == 0.0
    assert result["artifact_kind"] == "synthetic-training-smoke-only"
    assert result["candidate_status"] == "quarantined"
    assert result["activation_eligible"] is False


def test_training_checkpoint_resumes_to_same_weights(tmp_path: Path):
    continuous = run_smoke_training(tmp_path / "continuous.pt", steps=20)
    run_smoke_training(tmp_path / "partial.pt", steps=10)
    resumed = run_smoke_training(
        tmp_path / "resumed.pt", steps=20, resume_from=tmp_path / "partial.pt"
    )
    full_state = torch.load(tmp_path / "continuous.pt", map_location="cpu", weights_only=True)
    resumed_state = torch.load(tmp_path / "resumed.pt", map_location="cpu", weights_only=True)
    for name, tensor in full_state["state_dict"].items():
        assert torch.equal(tensor, resumed_state["state_dict"][name]), name
    assert resumed["final_heldout_loss"] == continuous["final_heldout_loss"]


def test_resume_rejects_different_seed(tmp_path: Path):
    run_smoke_training(tmp_path / "source.pt", steps=5, seed=7)
    try:
        run_smoke_training(
            tmp_path / "rejected.pt", steps=10, seed=8, resume_from=tmp_path / "source.pt"
        )
    except ValueError as error:
        assert "seed" in str(error)
    else:
        raise AssertionError("incompatible checkpoint was accepted")


def test_smoke_checkpoint_supports_bounded_local_inference(tmp_path: Path):
    from aurions_ml.inference import generate

    checkpoint = tmp_path / "inference.pt"
    run_smoke_training(checkpoint, steps=30)
    first = generate(checkpoint, "AURIONS", max_new_tokens=12)
    second = generate(checkpoint, "AURIONS", max_new_tokens=12)
    assert first == second
    assert first.startswith("AURIONS")


def test_bpe_metadata_rejects_merge_table_over_vocab_limit_before_expansion():
    metadata = {
        "name": ByteBPETokenizer.VERSION,
        "vocab_size": ByteBPETokenizer.BASE_VOCAB_SIZE + 1,
        "special_tokens": {"pad": 0, "bos": 1, "eos": 2},
        "merges": [[3, 3]] * (ByteBPETokenizer.MAX_VOCAB_SIZE - ByteBPETokenizer.BASE_VOCAB_SIZE + 1),
        "training_corpus_sha256": "0" * 64,
    }
    try:
        ByteBPETokenizer.from_dict(metadata)
    except ValueError as error:
        assert "vocabulary limit" in str(error)
    else:
        raise AssertionError("oversized merge table was accepted")


def test_bpe_metadata_rejects_boolean_token_ids():
    metadata = {
        "name": ByteBPETokenizer.VERSION,
        "vocab_size": ByteBPETokenizer.BASE_VOCAB_SIZE + 1,
        "special_tokens": {"pad": 0, "bos": 1, "eos": 2},
        "merges": [[True, 3]],
        "training_corpus_sha256": "0" * 64,
    }
    try:
        ByteBPETokenizer.from_dict(metadata)
    except ValueError as error:
        assert "integer token IDs" in str(error)
    else:
        raise AssertionError("boolean token ID was accepted")

def test_bpe_metadata_rejects_excessive_token_expansion():
    merges = [[3, 3]]
    for index in range(1, 21):
        prior_token = ByteBPETokenizer.BASE_VOCAB_SIZE + index - 1
        merges.append([prior_token, prior_token])
    metadata = {
        "name": ByteBPETokenizer.VERSION,
        "vocab_size": ByteBPETokenizer.BASE_VOCAB_SIZE + len(merges),
        "special_tokens": {"pad": 0, "bos": 1, "eos": 2},
        "merges": merges,
        "training_corpus_sha256": "0" * 64,
    }
    try:
        ByteBPETokenizer.from_dict(metadata)
    except ValueError as error:
        assert "per-token byte limit" in str(error)
    else:
        raise AssertionError("excessive BPE token expansion was accepted")


def test_decoder_config_rejects_resource_exhaustion_dimensions():
    invalid_configs = [
        DecoderConfig(vocab_size=4097),
        DecoderConfig(context_length=2049),
        DecoderConfig(width=257, heads=1),
        DecoderConfig(heads=0),
        DecoderConfig(heads=33),
        DecoderConfig(layers=9),
        DecoderConfig(feed_forward_width=1025),
    ]
    for config in invalid_configs:
        try:
            config.validate()
        except ValueError:
            pass
        else:
            raise AssertionError(f"unbounded model dimensions accepted: {config}")


def test_decoder_config_rejects_boolean_or_noninteger_dimensions():
    for config in (DecoderConfig(layers=True), DecoderConfig(heads=2.5)):
        try:
            config.validate()
        except ValueError as error:
            assert "integers" in str(error)
        else:
            raise AssertionError(f"noninteger model dimension accepted: {config}")


def test_decoder_config_rejects_boolean_dropout():
    try:
        DecoderConfig(dropout=True).validate()
    except ValueError as error:
        assert "dropout" in str(error)
    else:
        raise AssertionError("boolean dropout was accepted")
