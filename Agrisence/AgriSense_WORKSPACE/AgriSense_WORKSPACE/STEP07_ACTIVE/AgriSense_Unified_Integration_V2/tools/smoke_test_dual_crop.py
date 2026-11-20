"""End-to-end smoke test for real tomato and cucumber pipelines through FastAPI.

Run inside the project's Python 3.12 environment:
    python tools/smoke_test_dual_crop.py

No hardware or actuator commands are executed.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import math
import sys

# Ensure the project root is importable when launched as `python tools\smoke_test_dual_crop.py`.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient

import api.app as api_module


SAMPLE_ROWS = [
    [25.0, 65.0, 500, 0, 0, 20.0, 60.0, 2.0, 0, 100],
    [25.1, 65.1, 501, 0, 0, 20.0, 60.0, 2.0, 0, 110],
    [25.2, 65.2, 502, 0, 0, 20.1, 60.1, 2.1, 0, 120],
    [25.1, 65.3, 503, 0, 0, 20.1, 60.1, 2.1, 0, 130],
    [25.0, 65.2, 504, 0, 0, 20.2, 60.2, 2.2, 0, 120],
    [25.0, 65.0, 505, 0, 0, 20.2, 60.2, 2.2, 0, 100],
]
FEATURES = ["Tair", "Rhair", "CO2air", "VentLee", "Ventwind", "Tout", "Rhout", "Windsp", "Rain", "Iglob"]


def run_crop(client: TestClient, crop_id: str) -> None:
    api_module.buffer.clear()
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for index, values in enumerate(SAMPLE_ROWS):
        row = dict(zip(FEATURES, values))
        payload = {
            **row,
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "external": {
                "Tout": row["Tout"], "Rhout": row["Rhout"],
                "Windsp": row["Windsp"], "Rain": row["Rain"], "Iglob": row["Iglob"],
            },
        }
        response = client.post("/api/v1/readings", json=payload)
        if response.status_code != 200:
            raise RuntimeError(f"{crop_id}: reading {index} rejected: {response.text}")

    response = client.post("/api/v1/cycle", json={"crop": crop_id, "stage": "vegetative"})
    if response.status_code != 200:
        raise RuntimeError(f"{crop_id}: cycle failed: {response.text}")
    body = response.json()
    prediction = body.get("prediction", {})
    values = [prediction.get("Predicted_Tair"), prediction.get("Predicted_Rhair")]
    if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in values):
        raise RuntimeError(f"{crop_id}: invalid predictions: {prediction}")
    safety = body.get("safety", {})
    if safety.get("actuator_execution_performed") is not False or safety.get("pump_command_sent") is not False:
        raise RuntimeError(f"{crop_id}: actuator safety contract failed: {safety}")
    print(
        f"[PASS] {crop_id}: Tair={values[0]:.3f} C, RHair={values[1]:.3f}% "
        "| actuator execution disabled"
    )


def main() -> int:
    client = TestClient(api_module.app)
    for crop in ("tomato", "cucumber"):
        run_crop(client, crop)
    api_module.buffer.clear()
    print("DUAL-CROP API SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
