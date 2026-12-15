"""Sequential D06-R3 final acceptance runner; evidence tooling only.

All actual pytest/model processes run from the retained, C01-C13-qualified P1
runtime in a clean env -i environment with Python -IB, cache/plugin isolation,
CPU masking and thread caps. The P1 real-model suite runs from the detached P1
execution tree. No source/test files are modified by this runner.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ACTIVE = Path(
    "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
)
P1 = Path(
    "/home/user/p1-d06-r2-exec/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
)
RUNTIME = Path("/home/user/p1-d06-r2-runtime")
BROKER = Path("/home/user/p1-d06-r2-broker")
CP05 = ACTIVE / "docs/M3/parallel/P6-camera-inference/evidence/CP05"
RAW = CP05 / "25_D06R3_FINAL_REGRESSION_RAW.txt"
JUNIT = CP05
OBSERVER = CP05 / "23_D06R3_LIFECYCLE_OBSERVER.py"
RUNTIME_FINGERPRINT = "e9af7eb5ff63563e7351167cfc90f89fab45948b67abe95fe8c6fb8e5f35745d"

CPU_ENV = {
    "CUDA_VISIBLE_DEVICES": "-1",
    "YOLO_AUTOINSTALL": "False",
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "TF_NUM_INTRAOP_THREADS": "1",
    "TF_NUM_INTEROP_THREADS": "1",
    "AGRISENSE_TORCH_THREADS": "1",
}
BASE_ENV = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/tmp",
    "TMPDIR": "/tmp",
    "LD_LIBRARY_PATH": f"{RUNTIME}/deps/lib:{RUNTIME}/deps/lib64",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    "YOLO_CONFIG_DIR": "/tmp/p6-d06-r3-ultralytics",
    **CPU_ENV,
}
PYTHON = str(RUNTIME / "venv/bin/python")
F04_SOURCE = str(BROKER / "mosquitto-2.0.23/src/mosquitto")
F04_PLUGIN_DIR = "/tmp/p6-d06-r3-final-f04-plugin-1528Z"


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def append(text: str) -> None:
    with RAW.open("a", encoding="utf-8") as stream:
        stream.write(text)
        if not text.endswith("\n"):
            stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def junit_summary(path: Path) -> str:
    if not path.is_file():
        return "JUNIT=ABSENT"
    root = ET.parse(path).getroot()
    suites = [root] if root.tag.endswith("testsuite") else [x for x in root.iter() if x.tag.endswith("testsuite")]
    totals = {k: 0 for k in ("tests", "failures", "errors", "skipped")}
    for suite in suites:
        for key in totals:
            totals[key] += int(suite.attrib.get(key, "0"))
    totals["passed"] = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    duration = sum(float(x.attrib.get("time", "0")) for x in suites)
    return (
        "JUNIT_SUMMARY=" + json.dumps(totals, sort_keys=True)
        + f" duration_seconds={duration:.3f} bytes={path.stat().st_size} sha256={sha(path)}"
    )


def run_suite(name: str, cwd: Path, test_args: list[str], junit_name: str,
              *, extra_env: dict[str, str] | None = None, observer: bool = False,
              source_files: list[str] | None = None) -> int:
    env = dict(BASE_ENV)
    env["PYTHONPATH"] = str(cwd)
    if extra_env:
        env.update(extra_env)
    junit = JUNIT / junit_name
    if observer:
        argv = [PYTHON, "-IB", str(OBSERVER), str(junit)]
    else:
        argv = [
            PYTHON, "-IB", "-m", "pytest", "-q", "-p", "no:cacheprovider",
            "--tb=short", f"--junitxml={junit}", *test_args,
        ]
    identities = {}
    for rel in source_files or []:
        path = cwd / rel
        identities[rel] = {
            "bytes": path.stat().st_size,
            "sha256": sha(path),
        }
    started = utc()
    print(f"RUN_START {name} {started}", flush=True)
    header = [
        "\n" + "=" * 88,
        f"SUITE={name}",
        f"STARTED_UTC={started}",
        f"CWD={cwd}",
        f"EXACT_ARGV={json.dumps(argv, ensure_ascii=False)}",
        f"EXACT_SHELL_DISPLAY={shlex.join(argv)}",
        "CHILD_ENV=" + json.dumps(env, sort_keys=True, ensure_ascii=False),
        "SOURCE_IDENTITIES=" + json.dumps(identities, sort_keys=True, ensure_ascii=False),
        f"PYTHON_EXECUTABLE={PYTHON}",
        f"RUNTIME_FINGERPRINT={RUNTIME_FINGERPRINT}",
        "ISOLATION=env -i equivalent; Python -IB; pytest plugin autoload disabled; pytest cache disabled; "
        "PYTHONPATH is set for record but intentionally ignored by -I; repository root comes from pytest root/conftest.",
        "CPU_POLICY=" + json.dumps(CPU_ENV, sort_keys=True),
        f"JUNIT_PATH={junit}",
    ]
    append("\n".join(header) + "\n")
    try:
        result = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, check=False)
        out = result.stdout.decode("utf-8", errors="replace")
        err = result.stderr.decode("utf-8", errors="replace")
        finished = utc()
        block = [
            f"FINISHED_UTC={finished}",
            f"EXIT_CODE={result.returncode}",
            junit_summary(junit),
            "--- STDOUT BEGIN ---",
            out.rstrip("\n"),
            "--- STDOUT END ---",
            "--- STDERR BEGIN ---",
            err.rstrip("\n"),
            "--- STDERR END ---",
        ]
        if name == "F04_CAMERA_NODE":
            plugin = Path(F04_PLUGIN_DIR) / "f04_identity_forward.so"
            if plugin.is_file():
                block.append(f"F04_PLUGIN_PATH={plugin} bytes={plugin.stat().st_size} sha256={sha(plugin)}")
            else:
                block.append(f"F04_PLUGIN_PATH={plugin} ABSENT")
            binary = Path(F04_SOURCE)
            block.append(f"MOSQUITTO_BINARY={binary} bytes={binary.stat().st_size} sha256={sha(binary)}")
        append("\n".join(block) + "\n")
        print(f"RUN_DONE {name} exit={result.returncode} {finished}", flush=True)
        return result.returncode
    except BaseException as exc:
        finished = utc()
        append(f"FINISHED_UTC={finished}\nRUNNER_EXCEPTION={type(exc).__name__}: {exc}\nEXIT_CODE=125\n")
        print(f"RUN_ERROR {name}: {type(exc).__name__}: {exc}", flush=True)
        return 125


def main() -> int:
    if RAW.exists():
        raise SystemExit(f"refusing to overwrite existing raw evidence: {RAW}")
    if Path(F04_PLUGIN_DIR).exists():
        raise SystemExit(f"refusing to reuse an existing F04 plugin output directory: {F04_PLUGIN_DIR}")
    if not (Path(F04_SOURCE).is_file() and (BROKER / "mosquitto-2.0.23/include/mosquitto_plugin.h").is_file()):
        raise SystemExit("qualified Mosquitto source/binary/header is not available")
    header = [
        "P6 D06-R3 — FINAL REGRESSION EXECUTION (SEQUENTIAL)",
        "=" * 61,
        f"ORCHESTRATOR_STARTED_UTC={utc()}",
        f"ORCHESTRATOR_PYTHON={sys.executable} {sys.version.replace(chr(10), ' ')}",
        f"ORCHESTRATOR_ARGV={json.dumps(sys.argv)}",
        f"RUNTIME_FINGERPRINT={RUNTIME_FINGERPRINT}",
        f"RUNTIME_PYTHON_SHA256={sha(Path(RUNTIME / 'python312/bin/python3.12'))}",
        f"P1_EXECUTION_ROOT={P1}",
        f"ACTIVE_P6_ROOT={ACTIVE}",
        f"F04_MOSQUITTO={F04_SOURCE}",
        f"F04_PLUGIN_DIR={F04_PLUGIN_DIR} (must be created by the F04 test fixture; isolated under /tmp)",
        "ORDER=complete P6; accepted five-suite F01; F04 camera-node; immutable P1 real-model; both P6 CP04 G1 lifecycle crops with output observer.",
        "NO_PARALLEL_TEST_JOBS=true; each child process is env -i equivalent, P1 qualified venv, -IB, CPU-masked, cache/plugin isolated.",
        "\nCPU_POLICY=" + json.dumps(CPU_ENV, sort_keys=True),
        "",
    ]
    RAW.write_text("\n".join(header), encoding="utf-8")
    print(f"REGRESSION_START {utc()} raw={RAW}", flush=True)
    outcomes = []
    outcomes.append(run_suite(
        "P6_COMPLETE", ACTIVE, ["tests/parallel/p6_camera_inference"],
        "25_D06R3_P6_FINAL_JUNIT.xml",
        source_files=["scripts/parallel/p6_camera_inference/p6_inference_worker.py",
                      "scripts/parallel/p6_camera_inference/p6_camera_lifecycle.py",
                      "tests/parallel/p6_camera_inference/test_p6_cp04_group_g_real_model_lifecycle.py"],
    ))
    f01 = [
        "tests/test_f01_d1_contracts.py",
        "tests/test_f01_d2_contracts.py",
        "tests/test_f01_e2a_contracts.py",
        "tests/test_f01_e2b_artifacts.py",
        "tests/test_f01_e2r1_contracts.py",
    ]
    outcomes.append(run_suite(
        "F01_ACCEPTED_FIVE_SUITES", ACTIVE, f01, "25_D06R3_F01_FINAL_JUNIT.xml",
        source_files=["iot/f01_contracts.py", *f01],
    ))
    outcomes.append(run_suite(
        "F04_CAMERA_NODE", ACTIVE, ["tests/test_f04_camera_node.py"],
        "25_D06R3_F04_CAMERA_JUNIT.xml",
        extra_env={"F04_MOSQUITTO": F04_SOURCE, "F04_PLUGIN_DIR": F04_PLUGIN_DIR},
        source_files=["tests/test_f04_camera_node.py", "tests/conftest.py",
                      "scripts/f04_broker/f04_identity_forward.c",
                      "scripts/f04_broker/build_f04_plugin.sh"],
    ))
    outcomes.append(run_suite(
        "P1_APPROVED_REAL_MODEL_SUITE", P1, ["tests/test_m3_b_real_models.py"],
        "25_D06R3_P1_REALMODEL_JUNIT.xml",
        source_files=["tests/test_m3_b_real_models.py"],
    ))
    outcomes.append(run_suite(
        "P6_CUCUMBER_TOMATO_APPROVED_LIFECYCLE", ACTIVE,
        [str(ACTIVE / "tests/parallel/p6_camera_inference/test_p6_cp04_group_g_real_model_lifecycle.py")
         + "::test_cp04_g1_real_model_lifecycle_approved_path (parametrized: cucumber, tomato)"],
        "25_D06R3_CUCUMBER_TOMATO_LIFECYCLE_JUNIT.xml",
        observer=True,
        source_files=["tests/parallel/p6_camera_inference/test_p6_cp04_group_g_real_model_lifecycle.py",
                      "tests/parallel/p6_camera_inference/p6_cp04_support.py"],
    ))
    finished = utc()
    summary = {
        "P6_COMPLETE": outcomes[0],
        "F01_ACCEPTED_FIVE_SUITES": outcomes[1],
        "F04_CAMERA_NODE": outcomes[2],
        "P1_APPROVED_REAL_MODEL_SUITE": outcomes[3],
        "P6_CUCUMBER_TOMATO_APPROVED_LIFECYCLE": outcomes[4],
    }
    overall = 0 if all(code == 0 for code in outcomes) else 1
    append(
        "\n" + "=" * 88 + "\n"
        + f"ORCHESTRATOR_FINISHED_UTC={finished}\n"
        + "SUITE_EXIT_CODES=" + json.dumps(summary, sort_keys=True) + "\n"
        + f"OVERALL_EXIT_CODE={overall}\n"
    )
    print(f"REGRESSION_FINISH {finished} suite_exit_codes={summary} overall={overall}", flush=True)
    return overall


if __name__ == "__main__":
    raise SystemExit(main())
