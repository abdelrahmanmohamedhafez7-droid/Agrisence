"""A2-CP02 real-inference capture worker (lane-local, authorized path).

Runs REAL tomato + cucumber inference (no mocks) on the disclosed synthetic
fixture and prints JSON evidence lines. No accuracy claim: synthetic input,
contract-shaped outputs only.
"""
from __future__ import annotations

import hashlib
import io
import json

import torch  # noqa: F401  (must precede any tensorflow import)
from PIL import Image

import agrisense.registry as registry
from agrisense.adapters import get_adapter, predict
from agrisense.images import read_upload


def synth() -> bytes:
    img = Image.new("RGB", (1400, 900), (70, 135, 70))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def main() -> None:
    raw = synth()
    print("SYNTHETIC_SHA256", hashlib.sha256(raw).hexdigest(), "BYTES", len(raw))
    image, info = read_upload(raw)
    print(
        "IMAGE_INFO",
        json.dumps(
            {
                k: info[k]
                for k in (
                    "format",
                    "original_width",
                    "original_height",
                    "oriented_width",
                    "oriented_height",
                    "valid",
                )
            }
        ),
    )

    for crop in ("tomato", "cucumber"):
        out = predict(crop, image)
        print(
            "REAL_DIRECT",
            crop,
            json.dumps(
                {
                    "status": out["status"],
                    "predicted_class": out["predicted_class"],
                    "rule_label": out.get("rule_label"),
                    "confidence": out["confidence"],
                    "raw_status": out.get("raw_status"),
                    "model_version": out["model_version"],
                    "model_registry_key": out["model_registry_key"],
                    "model_release_status": out["model_release_status"],
                },
                sort_keys=True,
            ),
        )

    entry = registry.read_registry()["models"]["cucumber"]["v1"]
    adapter = get_adapter("cucumber", "v1", entry["weights_sha256"])
    outputs, debug = adapter.pipeline.predict_batch_with_debug([image])
    print(
        "REAL_HYBRID_DEBUG",
        json.dumps({"output": outputs[0], "debug": debug[0]}, sort_keys=True),
    )
    print(
        "PIPELINE_CONSTANTS",
        json.dumps(
            {
                "conf": adapter.pipeline.conf,
                "iou": adapter.pipeline.iou,
                "imgsz": adapter.pipeline.imgsz,
                "margin": adapter.pipeline.margin,
                "min_side": adapter.pipeline.min_side,
                "temperature": adapter.pipeline.temperature,
                "detector_names": sorted(adapter.pipeline.detector_names.values()),
                "classes": adapter.pipeline.classes,
            },
            sort_keys=True,
        ),
    )

    from fastapi.testclient import TestClient

    from agrisense.api import app as dapp

    client = TestClient(dapp)
    for crop in ("tomato", "cucumber"):
        r = client.post(
            "/api/v1/disease/predict",
            data={"crop_type": crop, "setting": "greenhouse", "stage": "vegetative"},
            files={"file": ("leaf.jpg", raw, "image/jpeg")},
        )
        b = r.json()
        d = b["rule_5"]["details"]
        print(
            "REAL_ROUTE",
            crop,
            r.status_code,
            json.dumps(
                {
                    "predicted_class": b["prediction"]["predicted_class"],
                    "confidence": b["prediction"]["confidence"],
                    "model_version": b["prediction"]["model_version"],
                    "guidance_status": d["guidance_status"],
                    "result_type": d.get("result_type"),
                    "automatic_treatment": d["automatic_treatment"],
                    "guidance_only_no_actuation": d["guidance_only_no_actuation"],
                    "physical_model_eligible": d["input_compatibility"][
                        "physical_model_eligible"
                    ],
                    "actuator_authorized": d["input_compatibility"]["actuator_authorized"],
                    "diagnosis_confirmed": d["diagnosis_confirmed"],
                    "agronomist_approved": d["agronomist_approved"],
                    "image_format": b["image_validation"]["format"],
                },
                sort_keys=True,
            ),
        )
    print("CAPTURE_DONE")


if __name__ == "__main__":
    main()
