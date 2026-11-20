"""Send synthetic API readings and execute one prediction/rules cycle.

Run with the API already running. All values here are synthetic test data.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sys
import requests

BASE_URL = "http://127.0.0.1:8000"


def main():
    client = requests.Session()
    health = client.get(f"{BASE_URL}/api/v1/health", timeout=10)
    health.raise_for_status()
    print("API health:", health.json())

    client.delete(f"{BASE_URL}/api/v1/readings", timeout=10).raise_for_status()
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    start = now - timedelta(minutes=25)

    payloads = []
    for index in range(6):
        payloads.append({
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "features": {
                "Tair": 25.0 + index * 0.1,
                "Rhair": 60.0,
                "CO2air": 500.0,
                "VentLee": 20.0,
                "Ventwind": 30.0,
                "Tout": 22.0,
                "Rhout": 55.0,
                "Windsp": 2.0,
                "Rain": 0.0,
                "Iglob": 300.0,
            },
        })

    response = client.post(f"{BASE_URL}/api/v1/readings/batch", json=payloads, timeout=30)
    if not response.ok:
        print("Reading ingestion failed:", response.status_code, response.text)
        return 1
    print("Reading batch:", response.json())

    cycle = client.post(
        f"{BASE_URL}/api/v1/cycle",
        json={
            "crop": "tomato",
            "stage": "vegetative",
            "environment": "greenhouse",
            "local_datetime": now.isoformat(),
        },
        timeout=180,
    )
    if not cycle.ok:
        print("Prediction cycle failed:", cycle.status_code, cycle.text)
        print("Check TensorFlow/Keras installation and model artifacts.")
        return 1

    result = cycle.json()
    print("\nPrediction:")
    print(result.get("prediction"))
    print("\nInput diagnostics:")
    print(result.get("prediction", {}).get("input_diagnostics"))
    print("\nRule statuses:")
    print({
        key: value.get("status") if isinstance(value, dict) else value
        for key, value in result.get("decisions", {}).get("results", {}).items()
    })
    print("\nSafety:")
    print(result.get("safety"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
