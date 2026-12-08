from __future__ import annotations

from types import SimpleNamespace

import torch

from aurions_ml.training import EVALUATION_WINDOW_SAMPLE_COUNT, _evaluate


class RecordingModel:
    config = SimpleNamespace(vocab_size=2)

    def __init__(self):
        self.visited: list[int] = []

    def eval(self):
        return self

    def __call__(self, inputs: torch.Tensor) -> torch.Tensor:
        self.visited.append(int(inputs[0, 0].item()))
        return torch.zeros((inputs.shape[0], inputs.shape[1], 2), dtype=torch.float32)


def test_evaluation_samples_across_entire_split_with_bounded_even_spacing():
    model = RecordingModel()
    inputs = torch.arange(100, dtype=torch.long).reshape(100, 1)
    targets = torch.zeros_like(inputs)

    loss = _evaluate(model, inputs, targets)

    expected = [
        index * (len(inputs) - 1) // (EVALUATION_WINDOW_SAMPLE_COUNT - 1)
        for index in range(EVALUATION_WINDOW_SAMPLE_COUNT)
    ]
    assert model.visited == expected
    assert len(model.visited) == EVALUATION_WINDOW_SAMPLE_COUNT
    assert model.visited[0] == 0
    assert model.visited[-1] == 99
    assert torch.isfinite(torch.tensor(loss))


def test_evaluation_uses_every_window_when_split_is_smaller_than_budget():
    model = RecordingModel()
    inputs = torch.arange(7, dtype=torch.long).reshape(7, 1)
    targets = torch.zeros_like(inputs)

    _evaluate(model, inputs, targets)

    assert model.visited == list(range(7))


def test_evaluation_rejects_empty_or_misaligned_splits():
    model = RecordingModel()
    empty = torch.empty((0, 1), dtype=torch.long)
    one = torch.ones((1, 1), dtype=torch.long)

    try:
        _evaluate(model, empty, empty)
    except ValueError as error:
        assert "non-empty and aligned" in str(error)
    else:
        raise AssertionError("empty evaluation split was accepted")

    try:
        _evaluate(model, one, empty)
    except ValueError as error:
        assert "non-empty and aligned" in str(error)
    else:
        raise AssertionError("misaligned evaluation split was accepted")
