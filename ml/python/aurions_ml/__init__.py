"""AURIONS-owned model components with lazy runtime imports.

Importing dataset, admission, and provenance utilities must not require
PyTorch. The model classes are loaded only when explicitly requested.
"""
from __future__ import annotations

__all__ = ["ByteTokenizer", "DecoderConfig", "DecoderOnlyTransformer"]


def __getattr__(name: str):
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from . import model
    value = getattr(model, name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
