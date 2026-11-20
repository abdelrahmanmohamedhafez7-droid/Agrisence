"""Rebuild the frozen six-reading/ten-feature chronological dataset."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

FEATURES = [
    "Tair", "Rhair", "CO2air", "VentLee", "Ventwind",
    "Tout", "Rhout", "Windsp", "Rain", "Iglob",
]
TARGETS = ["Tair", "Rhair"]


def build_clean_segments(path: str | Path):
    df = pd.read_excel(path, sheet_name="Sheet1")
    original_rows = len(df)
    measurement_cols = [
        "Tair", "Rhair", "CO2air", "VentLee", "Ventwind",
        "PipeGrow", "PipeLow", "HumDef", "Tout", "Rhout",
        "Windsp", "Rain", "Iglob",
    ]
    for column in measurement_cols:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df["Timestamp"] = pd.to_datetime(
        df["%time"], unit="D", origin="1899-12-30", errors="coerce"
    )
    empty_rows = df[measurement_cols].isna().all(axis=1)
    df.loc[df["Rhair"] < 0, "Rhair"] = np.nan
    df.loc[df["CO2air"] < 0, "CO2air"] = np.nan
    df["Rain"] = np.where(
        df["Rain"].between(-1e-6, 1e-6), 0,
        np.where((df["Rain"] - 1).abs() <= 1e-6, 1, df["Rain"]),
    )
    df = df.loc[~empty_rows].copy()
    for index in (13203, 13204, 13205):
        if index in df.index:
            df.loc[index, "Tair"] = np.nan
    if 13388 in df.index:
        df.loc[13388, "Rhair"] = np.nan

    index_diff = df.index.to_series().diff()
    time_diff = df["Timestamp"].diff().dt.total_seconds() / 60.0
    new_segment = (index_diff != 1) | (~time_diff.between(4.9, 5.1))
    if len(new_segment):
        new_segment.iloc[0] = True
    df["Segment_ID"] = new_segment.cumsum() - 1
    return df.sort_values("Timestamp").copy(), original_rows


def make_sequences(df):
    sorted_times = df["Timestamp"].sort_values().reset_index(drop=True)
    train_end = sorted_times.iloc[int(len(sorted_times) * 0.70)]
    val_end = sorted_times.iloc[int(len(sorted_times) * 0.85)]
    parts = {name: [[], [], []] for name in ("train", "validation", "test")}

    for _, segment in df.groupby("Segment_ID", sort=True):
        segment = segment.sort_values("Timestamp")
        if len(segment) < 8:
            continue
        indices = segment.index.to_numpy()
        times = segment["Timestamp"].to_numpy(dtype="datetime64[ns]")
        features = segment[FEATURES].to_numpy(dtype=np.float64)
        targets = segment[TARGETS].to_numpy(dtype=np.float64)
        index_windows = np.lib.stride_tricks.sliding_window_view(indices, 8)
        time_windows = np.lib.stride_tricks.sliding_window_view(times, 8)
        feature_windows = np.lib.stride_tricks.sliding_window_view(features, 8, axis=0).transpose(0, 2, 1)
        target_windows = np.lib.stride_tricks.sliding_window_view(targets, 8, axis=0).transpose(0, 2, 1)

        valid = np.all(np.diff(index_windows, axis=1) == 1, axis=1)
        intervals = np.diff(time_windows, axis=1).astype("timedelta64[ns]").astype(np.int64) / 60_000_000_000
        valid &= np.all((intervals >= 4.9) & (intervals <= 5.1), axis=1)
        x = feature_windows[:, :6, :]
        y = target_windows[:, 7, :]
        valid &= np.isfinite(x).all(axis=(1, 2)) & np.isfinite(y).all(axis=1)

        # Compare nanosecond integers to avoid precision loss from converting
        # pandas timestamps to lower-resolution numpy datetime values.
        target_ns = time_windows[:, 7].astype("datetime64[ns]").astype(np.int64)
        split = np.where(
            target_ns <= train_end.value,
            "train",
            np.where(target_ns <= val_end.value, "validation", "test"),
        )
        for name in parts:
            mask = valid & (split == name)
            if np.any(mask):
                parts[name][0].append(x[mask])
                parts[name][1].append(y[mask])
                parts[name][2].append(target_ns[mask])

    result = {}
    for name, (xs, ys, ts) in parts.items():
        result[name] = (
            np.concatenate(xs) if xs else np.empty((0, 6, 10), dtype=np.float64),
            np.concatenate(ys) if ys else np.empty((0, 2), dtype=np.float64),
            np.concatenate(ts) if ts else np.empty((0,), dtype=np.int64),
        )
    return result, train_end, val_end


def engineered_for_batch(scaled_x):
    scaled_x = np.asarray(scaled_x, dtype=np.float64)
    if scaled_x.ndim != 3 or scaled_x.shape[1:] != (6, 10):
        raise ValueError(f"Expected scaled input shape (N, 6, 10), got {scaled_x.shape}.")
    engineered = np.empty((scaled_x.shape[0], 60), dtype=np.float64)
    column = 0
    for feature_index in range(10):
        values = scaled_x[:, :, feature_index]
        statistics = (
            np.mean(values, axis=1), np.std(values, axis=1),
            np.min(values, axis=1), np.max(values, axis=1),
            values[:, -1] - values[:, 0],
            (values[:, -1] - values[:, 0]) / 25.0,
        )
        for statistic in statistics:
            engineered[:, column] = statistic
            column += 1
    return engineered


def prepare_catboost_features(x_raw, feature_scaler):
    x_raw = np.asarray(x_raw, dtype=np.float64)
    n = len(x_raw)
    scaled_x = feature_scaler.transform(
        pd.DataFrame(x_raw.reshape(-1, 10), columns=FEATURES)
    ).reshape(n, 6, 10)
    combined = np.concatenate(
        [scaled_x.reshape(n, -1), engineered_for_batch(scaled_x)], axis=1
    )
    if combined.shape != (n, 120):
        raise ValueError(f"Expected CatBoost input shape (N, 120), got {combined.shape}.")
    return combined


def inverse_target(values_scaled, target_index, target_scaler):
    values = np.asarray(values_scaled, dtype=np.float64).reshape(-1)
    pair = np.zeros((len(values), 2), dtype=np.float64)
    pair[:, target_index] = values
    return target_scaler.inverse_transform(
        pd.DataFrame(pair, columns=TARGETS)
    )[:, target_index]


def regression_metrics(actual, predicted):
    actual = np.asarray(actual, dtype=np.float64).reshape(-1)
    predicted = np.asarray(predicted, dtype=np.float64).reshape(-1)
    if actual.shape != predicted.shape or actual.size == 0:
        raise ValueError("Actual and predicted arrays must have the same non-empty shape.")
    errors = predicted - actual
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(np.square(errors))))
    denominator = float(np.sum(np.square(actual - np.mean(actual))))
    r2 = float(1.0 - np.sum(np.square(errors)) / denominator) if denominator else float("nan")
    return {"mae": mae, "rmse": rmse, "r2": r2}
