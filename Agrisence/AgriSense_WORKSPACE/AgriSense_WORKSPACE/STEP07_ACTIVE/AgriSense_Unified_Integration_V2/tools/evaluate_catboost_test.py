"""Evaluate the released CatBoost Tair artifact on the chronological Test split."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import numpy as np
from catboost import CatBoost

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from config.settings import MODEL_DIR, TEMPERATURE_MODEL, FEATURE_SCALER, TARGET_SCALER
from preprocessing.portable_scaler import PortableMinMaxScaler
from tools.model_dataset import build_clean_segments, make_sequences, prepare_catboost_features, inverse_target, regression_metrics


def evaluate(data_path: Path):
    df, original_rows = build_clean_segments(data_path)
    splits, train_end, val_end = make_sequences(df)
    x_test, y_test, target_times = splits["test"]
    expected = {"train": 33332, "validation": 7161, "test": 7160}
    actual_counts = {name: len(values[0]) for name, values in splits.items()}
    if actual_counts != expected:
        raise RuntimeError(f"Rebuilt sequence counts differ from the frozen notebook: {actual_counts}")

    feature_scaler = PortableMinMaxScaler(MODEL_DIR / FEATURE_SCALER)
    target_scaler = PortableMinMaxScaler(MODEL_DIR / TARGET_SCALER)
    model = CatBoost()
    model.load_model(str(MODEL_DIR / TEMPERATURE_MODEL))
    features = prepare_catboost_features(x_test, feature_scaler)
    pred_scaled = np.asarray(model.predict(features, thread_count=4), dtype=np.float64).reshape(-1)
    predicted = inverse_target(pred_scaled, 0, target_scaler)
    actual = y_test[:, 0]

    scaled_last_tair = feature_scaler.transform(
        __import__("pandas").DataFrame(x_test[:, -1, :], columns=[
            "Tair", "Rhair", "CO2air", "VentLee", "Ventwind", "Tout", "Rhout", "Windsp", "Rain", "Iglob"
        ])
    )[:, 0]
    baseline = inverse_target(scaled_last_tair, 0, target_scaler)

    return {
        "original_rows": original_rows,
        "clean_rows": len(df),
        "sequence_counts": actual_counts,
        "train_end": str(train_end),
        "validation_end": str(val_end),
        "test_start": str(np.datetime64(int(target_times.min()), "ns")),
        "test_end": str(np.datetime64(int(target_times.max()), "ns")),
        "catboost": regression_metrics(actual, predicted),
        "persistence": regression_metrics(actual, baseline),
        "catboost_beats_persistence_mae": regression_metrics(actual, predicted)["mae"] < regression_metrics(actual, baseline)["mae"],
        "catboost_beats_persistence_rmse": regression_metrics(actual, predicted)["rmse"] < regression_metrics(actual, baseline)["rmse"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "AGRIDATA.xlsx")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "CATBOOST_TEST_EVALUATION.json")
    args = parser.parse_args()
    report = evaluate(args.data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    import json
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Saved: {args.output}")


if __name__ == "__main__":
    main()
