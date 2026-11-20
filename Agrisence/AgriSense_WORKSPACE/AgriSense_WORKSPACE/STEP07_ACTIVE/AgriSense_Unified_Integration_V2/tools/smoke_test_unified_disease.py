#!/usr/bin/env python3
"""Local Windows/read-only (except ordinary framework caches) disease integration smoke.

Usage:
 python tools/smoke_test_unified_disease.py --crop tomato --environment greenhouse --image C:\\path\\leaf.jpg
 python tools/smoke_test_unified_disease.py --crop cucumber --environment open_field --image C:\\path\\leaf.png

Invokes the single unified app in-process, without opening a network port.
Real predictions require installed dependencies/checkpoints; synthetic image tests
are never scientific validation of classification quality.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
from pathlib import Path

# Allow direct script invocation from within repository root on Windows/Linux.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa:E402
from api.app import app  # noqa:E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Unified disease-to-Rule5 local API smoke (no hardware)")
    parser.add_argument("--crop", choices=("cucumber", "tomato"), required=True)
    parser.add_argument("--environment", choices=("open_field", "greenhouse"), required=True)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--stage", default="vegetative")
    parser.add_argument("--model-version", default=None)
    args = parser.parse_args()
    if not args.image.is_file():
        parser.error(f"Image file not found: {args.image}")
    content_type = mimetypes.guess_type(args.image.name)[0]
    if content_type not in ("image/png", "image/jpeg"):
        parser.error("Only JPEG and PNG images supported")
    request = {"environment": args.environment,
               "scenario": "monitor_existing_crop", "crop": args.crop,
               "stage": args.stage}
    if args.model_version:
        request["disease_model_version"] = args.model_version
    raw = args.image.read_bytes()
    response = TestClient(app).post(
        "/api/v1/workflow/monitor",
        data={"request_json": json.dumps(request)},
        files={"file": (args.image.name, raw, content_type)},
    )
    if response.status_code != 200:
        print(json.dumps({"http_status": response.status_code,
                          "error": response.json()}, indent=2, ensure_ascii=False))
        return 2
    body = response.json()
    disease = body["disease_monitoring"]
    pred = disease["prediction"]
    rule5 = disease["rule_5"]
    safe = (body["safety"]["automatic_treatment"] is False
            and body["safety"]["actuator_execution_performed"] is False
            and rule5["details"]["automatic_treatment"] is False
            and rule5["details"]["agronomist_approved"] is False)
    print(json.dumps({
        "http_status": response.status_code,
        "crop": pred["crop_type"],
        "environment": body["environment"],
        "predicted_class": pred.get("predicted_class"),
        "confidence": pred.get("confidence"),
        "model_version": pred.get("model_version"),
        "model_release_status": pred.get("model_release_status"),
        "rule5_status": rule5["status"],
        "guidance_registry_key": rule5["details"].get("guidance_registry_key"),
        "safe_non_actuating": safe,
        "note": "Engineering smoke only: not a validated diagnosis or approved treatment",
    }, indent=2, ensure_ascii=False))
    return 0 if safe else 3


if __name__ == "__main__":
    raise SystemExit(main())
