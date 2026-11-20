"""Small, pickle-free MinMaxScaler compatible with the saved model parameters."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np


class PortableMinMaxScaler:
    def __init__(self, artifact_path: str | Path):
        self.artifact_path = Path(artifact_path)
        try:
            payload = json.loads(self.artifact_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to load scaler artifact {self.artifact_path}: {exc}") from exc
        if payload.get("format") != "minmax_scaler_parameters":
            raise ValueError("Unsupported scaler artifact format.")
        self.feature_range = tuple(float(x) for x in payload["feature_range"])
        self.n_features_in_ = int(payload["n_features_in"])
        self.n_samples_seen_ = int(payload["n_samples_seen"])
        self.feature_names_in_ = np.asarray(payload.get("feature_names", []), dtype=object)
        self.scale_ = np.asarray(payload["scale"], dtype=np.float64)
        self.min_ = np.asarray(payload["min"], dtype=np.float64)
        self.data_min_ = np.asarray(payload["data_min"], dtype=np.float64)
        self.data_max_ = np.asarray(payload["data_max"], dtype=np.float64)
        self.data_range_ = np.asarray(payload["data_range"], dtype=np.float64)
        self._validate()

    def _validate(self):
        if len(self.feature_range) != 2 or not self.feature_range[0] < self.feature_range[1]:
            raise ValueError("Scaler feature_range must contain increasing bounds.")
        arrays = (self.scale_, self.min_, self.data_min_, self.data_max_, self.data_range_)
        if any(a.shape != (self.n_features_in_,) for a in arrays):
            raise ValueError("Scaler arrays do not match n_features_in.")
        if not all(np.isfinite(a).all() for a in arrays):
            raise ValueError("Scaler artifact contains non-finite parameters.")
        if np.any(self.scale_ == 0):
            raise ValueError("Scaler scale parameters cannot be zero.")
        if self.feature_names_in_.size not in (0, self.n_features_in_):
            raise ValueError("Scaler feature names do not match n_features_in.")

    def _matrix(self, values):
        columns = getattr(values, "columns", None)
        if columns is not None and self.feature_names_in_.size:
            if list(columns) != self.feature_names_in_.tolist():
                raise ValueError("Scaler input feature names/order mismatch.")
        matrix = np.asarray(values, dtype=np.float64)
        if matrix.ndim != 2 or matrix.shape[1] != self.n_features_in_:
            raise ValueError(
                f"Expected a 2D matrix with {self.n_features_in_} features; got {matrix.shape}."
            )
        if not np.isfinite(matrix).all():
            raise ValueError("Scaler input contains NaN or Infinity.")
        return matrix

    def transform(self, values):
        matrix = self._matrix(values)
        return matrix * self.scale_ + self.min_

    def inverse_transform(self, values):
        matrix = self._matrix(values)
        return (matrix - self.min_) / self.scale_
