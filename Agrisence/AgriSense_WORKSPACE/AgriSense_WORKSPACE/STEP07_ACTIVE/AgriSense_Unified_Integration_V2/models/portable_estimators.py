"""Portable inference helpers for native, version-stable model artifacts."""
from __future__ import annotations

from pathlib import Path
import numpy as np


class PortableExtraTreesRegressor:
    """Predict with ExtraTrees tree arrays exported to a non-pickle NPZ file.

    This deliberately stores only the inference-time decision-tree structure,
    avoiding scikit-learn pickle compatibility requirements in production.
    """

    def __init__(self, artifact_path: str | Path):
        self.artifact_path = Path(artifact_path)
        if not self.artifact_path.is_file():
            raise FileNotFoundError(f"ExtraTrees artifact not found: {self.artifact_path}")
        with np.load(self.artifact_path, allow_pickle=False) as archive:
            self.tree_offsets = archive["tree_offsets"].astype(np.int64, copy=True)
            self.children_left = archive["children_left"].astype(np.int32, copy=True)
            self.children_right = archive["children_right"].astype(np.int32, copy=True)
            self.feature = archive["feature"].astype(np.int32, copy=True)
            self.threshold = archive["threshold"].astype(np.float64, copy=True)
            self.value = archive["value"].astype(np.float64, copy=True)
            self.n_features_in_ = int(archive["n_features"][0])
        self.n_estimators_ = len(self.tree_offsets) - 1
        self._validate()

    def _validate(self):
        if self.n_estimators_ <= 0 or self.tree_offsets[0] != 0:
            raise ValueError("ExtraTrees artifact has invalid tree offsets.")
        if np.any(np.diff(self.tree_offsets) <= 0):
            raise ValueError("ExtraTrees artifact contains an empty tree.")
        n_nodes = int(self.tree_offsets[-1])
        if any(len(x) != n_nodes for x in (
            self.children_left, self.children_right, self.feature,
            self.threshold, self.value,
        )):
            raise ValueError("ExtraTrees artifact arrays have inconsistent lengths.")
        if not np.isfinite(self.threshold).all() or not np.isfinite(self.value).all():
            raise ValueError("ExtraTrees artifact contains non-finite values.")

    def predict(self, features):
        matrix = np.asarray(features, dtype=np.float64)
        if matrix.ndim != 2 or matrix.shape[1] != self.n_features_in_:
            raise ValueError(
                f"Expected a 2D matrix with {self.n_features_in_} features; got {matrix.shape}."
            )
        if not np.isfinite(matrix).all():
            raise ValueError("ExtraTrees input contains NaN or Infinity.")
        n_samples = matrix.shape[0]
        predictions = np.empty((n_samples, self.n_estimators_), dtype=np.float64)
        sample_ids = np.arange(n_samples)

        for tree_index, (start, end) in enumerate(zip(self.tree_offsets[:-1], self.tree_offsets[1:])):
            left = self.children_left[start:end]
            right = self.children_right[start:end]
            feature = self.feature[start:end]
            threshold = self.threshold[start:end]
            node = np.zeros(n_samples, dtype=np.int32)
            while True:
                active = (left[node] != right[node]) & (feature[node] >= 0)
                if not np.any(active):
                    break
                active_ids = sample_ids[active]
                current_nodes = node[active]
                split_features = feature[current_nodes]
                go_left = matrix[active_ids, split_features] <= threshold[current_nodes]
                node[active_ids] = np.where(go_left, left[current_nodes], right[current_nodes])
            predictions[:, tree_index] = self.value[start + node]
        return predictions.mean(axis=1)
