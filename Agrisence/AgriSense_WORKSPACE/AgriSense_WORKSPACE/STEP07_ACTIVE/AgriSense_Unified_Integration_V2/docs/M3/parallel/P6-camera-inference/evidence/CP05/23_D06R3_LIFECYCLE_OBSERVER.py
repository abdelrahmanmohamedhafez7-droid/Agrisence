"""Evidence-only pytest observer for the two mandatory CP04 G1 lifecycle paths.

It patches only the in-memory test-support function used by the selected tests,
prints the actual returned durable receipt/result/provenance, and leaves P6 source,
tests, and assertions untouched. Run with the qualified P1 venv, -IB, env -i,
CPU policy environment, plugin autoload disabled, and an explicit active P6 path.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, is_dataclass
from pathlib import Path

ACTIVE_ROOT = Path(
    "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
)
TEST_ROOT = ACTIVE_ROOT / "tests/parallel/p6_camera_inference"
sys.path.insert(0, str(ACTIVE_ROOT))
sys.path.insert(0, str(TEST_ROOT))

import pytest  # noqa: E402


class LifecycleOutputObserver:
    """Print the actual P6 lifecycle result after the selected test executes it."""

    def pytest_runtest_setup(self, item):
        if "test_cp04_g1_real_model_lifecycle_approved_path" not in item.nodeid:
            return
        module = item.module
        support = module.CS
        if getattr(support, "_d06r3_observer_installed", False):
            return
        original = support.run_lifecycle

        def traced_run(env, *args, **kwargs):
            result = original(env, *args, **kwargs)
            record = result.record
            payload = result.result_payload or {}
            receipt = result.receipt
            inference = result.inference_run
            observation = {
                "evidence_class": "ACTUAL_APPROVED_MODEL_EXECUTION",
                "pytest_current_test": os.environ.get("PYTEST_CURRENT_TEST"),
                "crop": env["record"].scope.crop,
                "lifecycle_record": asdict(record) if is_dataclass(record) else repr(record),
                "receipt": asdict(receipt) if is_dataclass(receipt) else repr(receipt),
                "inference_run": asdict(inference) if is_dataclass(inference) else repr(inference),
                "result_payload": payload,
                "execution_provenance": payload.get("execution"),
                "execution_class": payload.get("execution_class"),
                "jpeg_provenance": payload.get("jpeg"),
                "model_provenance": payload.get("model"),
                "runtime_provenance": payload.get("runtime"),
                "prediction_output": payload.get("prediction"),
                "cpu_policy_environment": {
                    key: os.environ.get(key)
                    for key in (
                        "CUDA_VISIBLE_DEVICES",
                        "YOLO_AUTOINSTALL",
                        "OMP_NUM_THREADS",
                        "OPENBLAS_NUM_THREADS",
                        "TF_NUM_INTRAOP_THREADS",
                        "TF_NUM_INTEROP_THREADS",
                        "AGRISENSE_TORCH_THREADS",
                    )
                },
            }
            print(
                "P6_D06R3_APPROVED_LIFECYCLE_OUTPUT="
                + json.dumps(observation, sort_keys=True, ensure_ascii=False, default=str)
            )
            return result

        support.run_lifecycle = traced_run
        support._d06r3_observer_installed = True


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: 23_D06R3_LIFECYCLE_OBSERVER.py <junit-path>")
    junit = Path(sys.argv[1]).resolve()
    if not junit.parent.is_dir():
        raise SystemExit(f"JUnit output parent missing: {junit.parent}")
    cpu_expected = {
        "CUDA_VISIBLE_DEVICES": "-1",
        "YOLO_AUTOINSTALL": "False",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "AGRISENSE_TORCH_THREADS": "1",
    }
    bad = {key: os.environ.get(key) for key, value in cpu_expected.items() if os.environ.get(key) != value}
    if bad:
        raise SystemExit(f"CPU policy environment mismatch: {bad}")
    node = (
        str(TEST_ROOT / "test_p6_cp04_group_g_real_model_lifecycle.py")
        + "::test_cp04_g1_real_model_lifecycle_approved_path"
    )
    args = [
        "-q",
        "-s",
        "-p",
        "no:cacheprovider",
        "--tb=short",
        f"--junitxml={junit}",
        node,
    ]
    print("P6_D06R3_OBSERVER_PYTEST_ARGS=" + json.dumps(args, ensure_ascii=False), flush=True)
    return int(pytest.main(args, plugins=[LifecycleOutputObserver()]))


if __name__ == "__main__":
    raise SystemExit(main())
