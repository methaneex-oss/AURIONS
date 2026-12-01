"""Regression contract: held-out data cannot influence candidate training or gating."""

import ast
from pathlib import Path

TRAINING_SOURCE = Path(__file__).resolve().parents[1] / "aurions_ml" / "training.py"


def _training_function():
    tree = ast.parse(TRAINING_SOURCE.read_text(encoding="utf-8"))
    return next(
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "train_admitted_dataset"
    )


def test_held_out_split_is_not_read_until_checkpoint_is_frozen():
    function = _training_function()
    statements = function.body
    frozen_index = next(
        index for index, node in enumerate(statements)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "loaded"
                for target in node.targets)
    )
    held_out_indices = [
        index for index, node in enumerate(statements)
        if any(isinstance(child, ast.Subscript)
               and isinstance(child.value, ast.Name)
               and child.value.id in {"split_text", "split_map"}
               and isinstance(child.slice, ast.Constant)
               and child.slice.value == "held_out"
               for child in ast.walk(node))
    ]
    assert held_out_indices, "held-out split must be evaluated"
    assert min(held_out_indices) > frozen_index, (
        "held-out data must not be accessed until the checkpoint has been "
        "written, read back, and verified"
    )


def test_held_out_metric_is_not_part_of_training_checkpoint_payload():
    function = _training_function()
    payload = next(
        node.value for node in ast.walk(function)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "payload"
                for target in node.targets)
    )
    payload_keys = {
        key.value for key in payload.keys
        if isinstance(key, ast.Constant) and isinstance(key.value, str)
    }
    assert "held_out_loss" not in payload_keys
    assert "initial_held_out_loss" not in payload_keys


def test_training_result_does_not_claim_a_pretraining_held_out_baseline():
    function = _training_function()
    result_call = next(
        node for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "TrainingResult"
    )
    kwargs = {item.arg: item.value for item in result_call.keywords}
    assert isinstance(kwargs["initial_held_out_loss"], ast.Constant)
    assert kwargs["initial_held_out_loss"].value is None
