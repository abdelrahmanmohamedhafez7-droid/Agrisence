"""Run the accepted F04 camera-node suite with P1's isolated Paho client venv.

The C10-qualified runtime deliberately has no paho-mqtt in its scientific venv;
Paho 2.1.0 is locked in /home/user/p1-d06-r2-broker/client. This bootstrap adds
only that verified client site-packages directory to this process's sys.path,
without installing/copying packages or changing the qualified runtime. The
process still uses the immutable P1 scientific venv, Python -IB, env -i, the
CPU/thread policy, and the existing loopback-only Mosquitto test harness.
"""
from __future__ import annotations

import importlib.metadata
import json
import os
import sys
from pathlib import Path

ACTIVE_ROOT = Path(
    "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
)
CLIENT_SITE = Path(
    "/home/user/p1-d06-r2-broker/client/lib/python3.12/site-packages"
)
EXPECTED_JUNIT = Path(
    "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/"
    "P6-camera-inference/evidence/CP05/27_D06R3_F04_CAMERA_FINAL_JUNIT.xml"
)

if len(sys.argv) != 1:
    raise SystemExit("unexpected arguments; JUnit path is intentionally fixed")
if not (ACTIVE_ROOT / "tests/test_f04_camera_node.py").is_file():
    raise SystemExit("active F04 camera-node suite is absent")
if not (CLIENT_SITE / "paho/mqtt/client.py").is_file():
    raise SystemExit(f"locked P1 client package is absent: {CLIENT_SITE}")

sys.path.insert(0, str(ACTIVE_ROOT))
sys.path.insert(0, str(CLIENT_SITE))

import paho.mqtt.client as mqtt  # noqa: E402
import pytest  # noqa: E402

module_path = Path(mqtt.__file__).resolve()
try:
    module_path.relative_to(CLIENT_SITE.resolve())
except ValueError as exc:
    raise SystemExit(f"Paho did not resolve from the isolated P1 client venv: {module_path}") from exc
paho_version = importlib.metadata.version("paho-mqtt")
if paho_version != "2.1.0":
    raise SystemExit(f"unexpected Paho version: {paho_version}")

cpu_env = {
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
}
expected_cpu = {
    "CUDA_VISIBLE_DEVICES": "-1",
    "YOLO_AUTOINSTALL": "False",
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "TF_NUM_INTRAOP_THREADS": "1",
    "TF_NUM_INTEROP_THREADS": "1",
    "AGRISENSE_TORCH_THREADS": "1",
}
if cpu_env != expected_cpu:
    raise SystemExit(f"CPU environment mismatch: {cpu_env}")
if os.environ.get("OPENSSL_CONF") != "/etc/ssl/openssl.cnf":
    raise SystemExit("expected OPENSSL_CONF=/etc/ssl/openssl.cnf for F04 private test-PKI generation")

node = str(ACTIVE_ROOT / "tests/test_f04_camera_node.py")
args = [
    "-q",
    "-p",
    "no:cacheprovider",
    "--tb=short",
    f"--junitxml={EXPECTED_JUNIT}",
    node,
]
print(
    "P6_D06R3_F04_CLIENT_BOOTSTRAP="
    + json.dumps(
        {
            "python_executable": sys.executable,
            "python_version": sys.version.replace("\n", " "),
            "python_prefix": sys.prefix,
            "p1_client_site_packages": str(CLIENT_SITE),
            "paho_version": paho_version,
            "paho_module": str(module_path),
            "paho_wheel_sha256": "6db9ba9b34ed5bc6b6e3812718c7e06e2fd7444540df2455d2c51bd58808feee",
            "openssl_conf": os.environ["OPENSSL_CONF"],
            "cpu_policy": cpu_env,
            "pytest_args": args,
            "junit": str(EXPECTED_JUNIT),
        },
        sort_keys=True,
    ),
    flush=True,
)
raise SystemExit(int(pytest.main(args)))
