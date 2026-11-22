"""Extensible ML backend adapters.

Register a loader for a new model family without changing ModelManager. A model
still has to satisfy the feature/shape and output contract declared in
config/model_config.json before it can be used by the prediction pipeline.
"""
from __future__ import annotations

from typing import Callable, Any

_LOADERS: dict[str, Callable[[str], Any]] = {}


def register_model_adapter(model_type: str, loader: Callable[[str], Any], *, replace: bool = False) -> None:
    key = str(model_type).strip().lower()
    if not key:
        raise ValueError("model_type must be a non-empty string")
    if not callable(loader):
        raise TypeError("loader must be callable")
    if key in _LOADERS and not replace:
        raise ValueError(f"Model adapter {key!r} is already registered")
    _LOADERS[key] = loader


def load_model(model_type: str, artifact_path: str):
    key = str(model_type).strip().lower()
    try:
        loader = _LOADERS[key]
    except KeyError as exc:
        raise ValueError(f"Unsupported model type {key!r}; registered types: {sorted(_LOADERS)}") from exc
    return loader(artifact_path)


def registered_model_types() -> list[str]:
    return sorted(_LOADERS)


def _load_catboost(path: str):
    from catboost import CatBoost
    model = CatBoost()
    model.load_model(path)
    return model


def _ensure_torch_first():
    """Import torch/torchvision BEFORE TensorFlow when they are available.

    Real, verified runtime hazard: TensorFlow registers its LLVM/XLA command-line
    options at import time. If tensorflow is imported first and torch (via triton)
    is imported later in the same process, the process aborts with
    "Option 'bitcode-mdindex-threshold' registered more than once!" / LLVM ERROR.
    Importing torch first is the only deterministic, supported order.

    torch is OPTIONAL: a climate-only deployment without torch still loads the GRU
    through TensorFlow. Only when torch is importable do we pre-import it so the
    disease path and the climate path can coexist in one backend process.
    """
    try:
        import torch  # noqa: F401
        import torchvision  # noqa: F401
    except ImportError:
        pass


def _load_keras(path: str):
    _ensure_torch_first()
    try:
        import tensorflow as tf
        return tf.keras.models.load_model(path)
    except ImportError as tensorflow_error:
        # Keras 3 supports alternative backends. This fallback is opt-in via
        # KERAS_BACKEND=torch|jax and is useful for offline validation; normal
        # deployment remains TensorFlow-backed as declared in requirements.
        import os
        backend = os.environ.get("KERAS_BACKEND", "").strip().lower()
        if backend not in {"torch", "jax"}:
            raise RuntimeError(
                "TensorFlow is required unless KERAS_BACKEND is explicitly set to 'torch' or 'jax'."
            ) from tensorflow_error
        try:
            import keras
        except ImportError as exc:
            raise RuntimeError("Keras 3 is required for the selected alternative backend.") from exc
        return keras.models.load_model(path, compile=False)


register_model_adapter("catboost", _load_catboost)
register_model_adapter("keras", _load_keras)
register_model_adapter("gru", _load_keras)
