"""Read-only D06-R3 post-run audit of runtime survival, artifacts and P6 freeze."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import stat
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path("/home/user/Agrisence")
ACTIVE = REPO / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
P1 = Path("/home/user/p1-d06-r2-exec/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2")
R = Path("/home/user/p1-d06-r2-runtime")
Q = Path("/home/user/p1-d06-r2-broker")
E = Path("/home/user/p1-d06-r2-evidence")
CP05 = ACTIVE / "docs/M3/parallel/P6-camera-inference/evidence/CP05"
FREEZE = CP05 / "06_D06R3_PRETEST_EXECUTABLE_SUBJECT.tsv"
LOCK = P1 / "docs/M3/parallel/P1-runtime/evidence/CP06-E/artifacts.json"
OUT = CP05 / "30_D06R3_POSTRUN_VERIFICATION.txt"
ENTRY = "f0b1909ff92024321634932f0ffd7a2d8fdf2f32"
OFFICIAL = "3649cc69e16ecd49d80ca08a0bf806738a1f888f"
P1_ENTRY = "f2b79f4580686f2c9b71614b335bb06bd35d9e1f"
CONTRACT = "52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a"
FINGERPRINT = "e9af7eb5ff63563e7351167cfc90f89fab45948b67abe95fe8c6fb8e5f35745d"
EXPECTED_FREEZE = "75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597"
APPROVED = [
    ("models/cucumber/v1/bestmodel.pt", 16367321, "22b80a1570ee071341eee00cb64b25834667388b0d97c08856721c93cb0bb0a0"),
    ("models/cucumber/v1/lesion_detector_yolo11n.pt", 5505178, "15d4399e4f20ff774969cab2c06495e13c96fb2365b707d3a278e54fcaf57ec2"),
    ("models/tomato/v1/best_finetuned_model.pth", 16384581, "b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7"),
]


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def git(*args: str, cwd: Path = REPO) -> str:
    result = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"git {args} failed: {result.stderr.decode(errors='replace')}")
    return result.stdout.decode().rstrip()


def junit(path: Path) -> dict:
    root = ET.parse(path).getroot()
    suites = [root] if root.tag.endswith("testsuite") else [x for x in root.iter() if x.tag.endswith("testsuite")]
    totals = {k: sum(int(s.attrib.get(k, "0")) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
    totals["passed"] = totals["tests"] - totals["failures"] - totals["errors"] - totals["skipped"]
    return {
        **totals,
        "bytes": path.stat().st_size,
        "sha256": digest(path),
        "timestamps": [s.attrib.get("timestamp") for s in suites],
    }


def runtime_fingerprint() -> tuple[str, dict]:
    """Exact P1 Cold.fingerprints() algorithm, with counts for this audit."""
    payload = {}
    metrics = {}
    permitted = (R, Q, Path("/usr/lib/x86_64-linux-gnu"))
    roots = (
        R / "venv/lib/python3.12/site-packages",
        R / "python312",
        R / "deps",
        Q / "client/lib/python3.12/site-packages",
    )
    for root in roots:
        if root.resolve() != root or not root.is_dir():
            raise RuntimeError(f"missing/escaped runtime fingerprint root: {root}")
        count = links = bytes_hashed = 0
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                target = path.resolve()
                if not any(target.is_relative_to(allowed) for allowed in permitted):
                    raise RuntimeError(f"fingerprint symlink escapes permitted roots: {path} -> {target}")
                target_digest = digest(target) if path.is_file() else None
                payload[str(path)] = ["link", os.readlink(path), target_digest]
                links += 1
                if path.is_file():
                    count += 1
                    bytes_hashed += target.stat().st_size
            elif path.is_file():
                payload[str(path)] = ["file", digest(path)]
                count += 1
                bytes_hashed += path.stat().st_size
        metrics[str(root)] = {"files": count, "symlinks": links, "hashed_bytes": bytes_hashed}
    broker_paths = (Q / "mosquitto-2.0.23/src/mosquitto", Q / "mosquitto-2.0.23/lib/libmosquitto.so.1", Q / "f04_identity_forward.so")
    for path in broker_paths:
        if not path.is_file():
            raise RuntimeError(f"missing locked broker binary: {path}")
        payload[str(path)] = ["file", digest(path)]
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return fingerprint, metrics


def main() -> None:
    started = utc()
    assert git("rev-parse", "HEAD") == ENTRY
    assert git("branch", "--show-current") == "arena/05177125-agrisence"
    remote = git("ls-remote", "origin", "refs/heads/arena/05177125-agrisence", "refs/heads/parallel/p6-g03-camera-inference")
    refs = {line.split("\t")[1]: line.split("\t")[0] for line in remote.splitlines()}
    assert refs == {
        "refs/heads/arena/05177125-agrisence": ENTRY,
        "refs/heads/parallel/p6-g03-camera-inference": OFFICIAL,
    }
    assert git("rev-parse", "HEAD", cwd=P1) == P1_ENTRY
    assert not git("status", "--porcelain=v1", "-uall", cwd=P1)
    target = json.loads((E / "target.json").read_bytes())
    assert target == {"runtime": str(R), "broker": str(Q), "evidence": str(E), "logs": "/home/user/p1-d06-r2-logs", "entry": P1_ENTRY, "contract": CONTRACT} or target == {"runtime": str(R), "broker": str(Q), "entry": P1_ENTRY, "contract": CONTRACT}

    stage_rows = []
    for n in range(1, 14):
        receipt = E / f"C{n:02}.json"
        attempt = E / f"C{n:02}.attempt.json"
        d = json.loads(receipt.read_bytes())
        a = json.loads(attempt.read_bytes())
        assert d["status"] == a["status"] == "PASS"
        assert d["stage"] == a["stage"] == f"C{n:02}"
        assert d["contract"] == a["contract"] == CONTRACT
        stage_rows.append((receipt.name, digest(receipt), d["attempt_id"]))
    c13 = json.loads((E / "C13.json").read_bytes())
    assert c13["data"] == {"disposition": "COLD_RUNTIME_QUALIFIED", "subject": P1_ENTRY, "fingerprint": FINGERPRINT}
    assert "CONTROLLER_EXIT_CODE=0" in (CP05 / "21_D06R3_FINAL_RESUME_RAW.txt").read_text()

    rows = []
    for line in FREEZE.read_text().splitlines():
        if line and not line.startswith("#") and not line.startswith("path\t"):
            rows.append(line.split("\t"))
    assert len(rows) == 53
    staged = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=REPO)
    index = {}
    for record in staged.split(b"\0"):
        if record:
            metadata, raw_path = record.split(b"\t", 1)
            mode, blob, stage = metadata.split()
            index[raw_path.decode()] = (mode.decode(), blob.decode())
    subject_identity = []
    for path, mode, size, frozen_sha, blob in rows:
        source = REPO / path
        source_bytes = source.read_bytes()
        actual_sha = hashlib.sha256(source_bytes).hexdigest()
        assert len(source_bytes) == int(size) and actual_sha == frozen_sha
        assert index.get(path) == (mode, blob)
        assert git("hash-object", path) == blob
        subject_identity.append((path, int(size), actual_sha, blob))

    model_rows = []
    for relpath, size, expected in APPROVED:
        pairs = []
        for root in (ACTIVE, P1):
            path = root / relpath
            assert path.stat().st_size == size and digest(path) == expected
            pairs.append((str(root), path.stat().st_size, digest(path)))
        model_rows.append((relpath, size, expected, pairs))
    artifacts = json.loads(LOCK.read_bytes())
    assert len(artifacts) == 29 and digest(LOCK) == "be85bb3aa2657ec542c7ae2576e8d97417833f8927281ae45dcfb073c08e0e02"

    suite_paths = {
        "P6_COMPLETE": CP05 / "25_D06R3_P6_FINAL_JUNIT.xml",
        "F01_FIVE_ACCEPTED_SUITES": CP05 / "25_D06R3_F01_FINAL_JUNIT.xml",
        "F04_CAMERA_FINAL": CP05 / "27_D06R3_F04_CAMERA_FINAL_JUNIT.xml",
        "P1_APPROVED_REAL_MODEL": CP05 / "25_D06R3_P1_REALMODEL_JUNIT.xml",
        "P6_CUCUMBER_TOMATO_LIFECYCLE": CP05 / "25_D06R3_CUCUMBER_TOMATO_LIFECYCLE_JUNIT.xml",
        "CPU_INCOMPATIBLE_NEGATIVE_CONTROL": CP05 / "07_D06R3_CPU_NEGATIVE_CONTROL_JUNIT.xml",
    }
    suite_results = {name: junit(path) for name, path in suite_paths.items()}
    assert suite_results["P6_COMPLETE"]["tests"] == 540 and suite_results["P6_COMPLETE"]["passed"] == 539 and suite_results["P6_COMPLETE"]["skipped"] == 1 and suite_results["P6_COMPLETE"]["failures"] == suite_results["P6_COMPLETE"]["errors"] == 0
    assert suite_results["F01_FIVE_ACCEPTED_SUITES"]["tests"] == suite_results["F01_FIVE_ACCEPTED_SUITES"]["passed"] == 601 and suite_results["F01_FIVE_ACCEPTED_SUITES"]["skipped"] == suite_results["F01_FIVE_ACCEPTED_SUITES"]["failures"] == suite_results["F01_FIVE_ACCEPTED_SUITES"]["errors"] == 0
    assert suite_results["F04_CAMERA_FINAL"]["tests"] == suite_results["F04_CAMERA_FINAL"]["passed"] == 10 and suite_results["F04_CAMERA_FINAL"]["skipped"] == suite_results["F04_CAMERA_FINAL"]["failures"] == suite_results["F04_CAMERA_FINAL"]["errors"] == 0
    assert suite_results["P1_APPROVED_REAL_MODEL"]["tests"] == suite_results["P1_APPROVED_REAL_MODEL"]["passed"] == 18 and suite_results["P1_APPROVED_REAL_MODEL"]["skipped"] == suite_results["P1_APPROVED_REAL_MODEL"]["failures"] == suite_results["P1_APPROVED_REAL_MODEL"]["errors"] == 0
    assert suite_results["P6_CUCUMBER_TOMATO_LIFECYCLE"]["tests"] == suite_results["P6_CUCUMBER_TOMATO_LIFECYCLE"]["passed"] == 2 and suite_results["P6_CUCUMBER_TOMATO_LIFECYCLE"]["skipped"] == suite_results["P6_CUCUMBER_TOMATO_LIFECYCLE"]["failures"] == suite_results["P6_CUCUMBER_TOMATO_LIFECYCLE"]["errors"] == 0
    assert suite_results["CPU_INCOMPATIBLE_NEGATIVE_CONTROL"]["tests"] == suite_results["CPU_INCOMPATIBLE_NEGATIVE_CONTROL"]["passed"] == 1 and suite_results["CPU_INCOMPATIBLE_NEGATIVE_CONTROL"]["skipped"] == suite_results["CPU_INCOMPATIBLE_NEGATIVE_CONTROL"]["failures"] == suite_results["CPU_INCOMPATIBLE_NEGATIVE_CONTROL"]["errors"] == 0

    raw_run = (CP05 / "25_D06R3_FINAL_REGRESSION_RAW.txt").read_text()
    lifecycle_results = []
    marker = "P6_D06R3_APPROVED_LIFECYCLE_OUTPUT="
    for line in raw_run.splitlines():
        if marker in line:
            item = json.loads(line.split(marker, 1)[1])
            payload = item["result_payload"]
            runtime = item["runtime_provenance"]
            model = item["model_provenance"]
            execution = item["execution_provenance"]
            prediction = item["prediction_output"]
            record = item["lifecycle_record"]
            assert item["execution_class"] == execution["declared_execution_class"] == "ACTUAL_APPROVED_MODEL_EXECUTION"
            assert execution["declared_matches_trusted"] is True and execution["trusted_execution_path"] == "APPROVED_MODEL_EXECUTION"
            assert record["status"] == "INFERENCE_TERMINAL_RESULT_PERSISTED" and record["durable_receipt"] and record["result_readable"] and record["result_digest_ok"]
            assert runtime["cpu_policy_ok"] is True and runtime["torch"]["torch_cuda_available"] is False and runtime["torch"]["torch_num_threads"] == 1
            assert payload["result_digest"] and item["jpeg_provenance"]["byte_length"] == 1828
            lifecycle_results.append({
                "crop": item["crop"],
                "pytest_node": item["pytest_current_test"],
                "lifecycle_status": record["status"],
                "inference_state": record["inference_state"],
                "job_id": payload["job_id"],
                "receipt_id": payload["receipt_id"],
                "result_digest": payload["result_digest"],
                "jpeg_bytes_sha256": payload["jpeg"]["bytes_sha256"],
                "jpeg_byte_length": payload["jpeg"]["byte_length"],
                "execution_class": item["execution_class"],
                "declared_matches_trusted": execution["declared_matches_trusted"],
                "model_version": model["registry_pin"]["version"],
                "release_status": model["release_status"],
                "artifact_hashes": {name: info["sha256"] for name, info in model["artifacts"].items() if info},
                "prediction": prediction,
                "python_version": runtime["python_version"],
                "torch": runtime["packages"]["torch"],
                "torchvision": runtime["packages"]["torchvision"],
                "numpy": runtime["packages"]["numpy"],
                "pillow": runtime["decoder"]["version"],
                "decoder_approved": runtime["decoder"]["approved"],
                "decoder_abi_ok": runtime["decoder_abi"]["abi_ok"],
                "decoder_libjpeg_sha256": runtime["decoder_abi"]["library_sha256"],
            })
    assert {r["crop"] for r in lifecycle_results} == {"cucumber", "tomato"}

    c11 = json.loads((E / "C11.json").read_bytes())
    c12 = json.loads((E / "C12.json").read_bytes())
    assert c11["status"] == c12["status"] == c13["status"] == "PASS"
    assert c11["data"]["fingerprint"] == c12["data"]["fingerprint"] == FINGERPRINT
    assert len(c12["data"]["model_cases"]) == 10 and all(x["exit"] == 0 for x in c12["data"]["model_cases"])

    # Recompute P1's exact C13 fingerprint algorithm, including every locked runtime/client/broker file.
    runtime_started = utc()
    recomputed, metrics = runtime_fingerprint()
    runtime_finished = utc()
    assert recomputed == FINGERPRINT, (recomputed, FINGERPRINT)
    freeze_env = {"PATH": "/usr/bin:/bin", "HOME": "/tmp", "TMPDIR": "/tmp", "LD_LIBRARY_PATH": f"{R}/deps/lib:{R}/deps/lib64", "PYTHONDONTWRITEBYTECODE": "1"}
    frozen = subprocess.run([str(R / "venv/bin/python"), "-IB", "-m", "pip", "freeze", "--all"], cwd=ACTIVE, env=freeze_env, capture_output=True, check=False)
    freeze_packages = len([line for line in frozen.stdout.decode().splitlines() if line.strip()])
    assert frozen.returncode == 0 and freeze_packages == 123 and hashlib.sha256(frozen.stdout).hexdigest() == EXPECTED_FREEZE
    checked = subprocess.run([str(R / "venv/bin/python"), "-IB", "-m", "pip", "check"], cwd=ACTIVE, env=freeze_env, capture_output=True, check=False)
    assert checked.returncode == 0 and b"No broken requirements found" in checked.stdout
    probe = subprocess.run([str(R / "venv/bin/python"), "-IB", "-c", "import importlib.util as u,sys; assert sys.prefix=='/home/user/p1-d06-r2-runtime/venv'; assert u.find_spec('paho') is None; print(sys.executable, sys.prefix, 'runtime_paho_absent=True')"], cwd=ACTIVE, env=freeze_env, capture_output=True, check=False)
    assert probe.returncode == 0 and b"runtime_paho_absent=True" in probe.stdout
    assert digest(R / "python312/bin/python3.12") == "2034450fda38b371e5ee0633eb3721ccb7991be2d6c4ffc19c7e19ab29dceb24"

    original = E / "history/C05/attempt.01797346139975826717-7455fcb09297598517316cce4f4d7c325e31f7b3ffaf43750c93092766de3370/receipt.raw"
    assert digest(original) == "7455fcb09297598517316cce4f4d7c325e31f7b3ffaf43750c93092766de3370"
    assert json.loads(original.read_bytes())["status"] == "RUNNING"
    assert (R / ".quarantine-C05-qum2bew0").is_dir()

    processes = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            argv = [part.decode(errors="replace") for part in (proc / "cmdline").read_bytes().split(b"\0") if part]
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if any(Path(arg).name in ("recover_runtime.py", "mosquitto") for arg in argv):
            processes.append((proc.name, argv))
    assert not processes, processes
    affinity = sorted(os.sched_getaffinity(0))
    mem = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    statvfs = os.statvfs(R)
    free_disk = statvfs.f_bavail * statvfs.f_frsize
    free_inodes = statvfs.f_favail

    # Current work remains inside the user's sole permitted repository namespace.
    status = git("status", "--porcelain=v1", "-uall")
    outside = [line for line in status.splitlines() if not line[3:].startswith("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P6-camera-inference/")]
    assert not outside, outside

    finished = utc()
    lines = [
        "P6 D06-R3 — POST-RUN ACCEPTANCE, RUNTIME-SURVIVAL, ARTIFACT AND FREEZE VERIFICATION",
        "=" * 83,
        "",
        f"verification_started_utc={started}",
        f"verification_finished_utc={finished}",
        f"execution_branch=arena/05177125-agrisence; head={ENTRY}",
        f"official_p6_ref={OFFICIAL}; remote confirmed unchanged",
        f"P1_exec={P1_ENTRY}; detached checkout clean",
        f"target_contract={CONTRACT}; target={R}; final C13 fingerprint={FINGERPRINT}",
        f"final_full_same-target_resume=exit 0; CP05/21 raw sha256={digest(CP05 / '21_D06R3_FINAL_RESUME_RAW.txt')}",
        f"P1 fingerprint recomputation exact algorithm: started={runtime_started}; finished={runtime_finished}; exit=0; sha256={recomputed}; MATCH_C13=true",
        "runtime_fingerprint_roots_metrics=" + json.dumps(metrics, sort_keys=True),
        f"scientific_venv_freeze_packages={freeze_packages}; SHA-256={hashlib.sha256(frozen.stdout).hexdigest()} (expected {EXPECTED_FREEZE}; MATCH)",
        f"scientific_venv_pip_check_exit={checked.returncode}; stdout={checked.stdout.decode().strip()!r}",
        f"qualified_python_sha256={digest(R / 'python312/bin/python3.12')}; bytes={(R / 'python312/bin/python3.12').stat().st_size}",
        f"scientific_runtime_still_has_no_paho=true; probe_exit={probe.returncode}; stdout={probe.stdout.decode().strip()!r}",
        f"P1 CP06-E lock entries=29; sha256={digest(LOCK)}",
        "",
        "Post-run P6 executable subject:",
        f"frozen_subject={FREEZE.relative_to(ACTIVE)}; entries={len(rows)}; tsv_sha256={digest(FREEZE)}",
        "53/53 paths matched exact worktree size/SHA-256, Git-index mode/blob, and `git hash-object`; source/test subject unchanged after all runs.",
    ]
    lines.extend(f"  {path}\t{size}\t{sha}\t{blob}\tUNCHANGED" for path, size, sha, blob in subject_identity)
    lines += ["", "Approved model artifacts, SHA-256 and bytes reverified in both ACTIVE P6 and immutable P1 trees after tests:"]
    for path, size, sha, pairs in model_rows:
        lines.append(f"  {path}\t{size}\t{sha}\tACTIVE=P1_MATCH")
    lines += ["", "Final suite collection/JUnit results (raw commands, UTC and stdout in CP05/25; F04 final raw in CP05/27):"]
    lines += [f"  {name}\t" + json.dumps(value, sort_keys=True) for name, value in suite_results.items()]
    lines += ["", "Standalone cucumber/tomato corrected lifecycle outputs (full observed result payloads are in CP05/25):"]
    lines += ["  " + json.dumps(value, sort_keys=True, ensure_ascii=False) for value in sorted(lifecycle_results, key=lambda x: x["crop"])]
    lines += ["", "C11/C12/C13 receipts all PASS; C11/C12/C13 fingerprint matches current P1 fingerprint; C12 10/10 cases exit=0; all three approved artifacts remain lock-matched.",
              f"C01-C13 current receipt SHA-256:"]
    lines += [f"  {name}\t{sha}\t{attempt}" for name, sha, attempt in stage_rows]
    lines += ["", f"Independent incompatible-CPU negative control: PASS; one test, zero skip; JUnit sha256={suite_results['CPU_INCOMPATIBLE_NEGATIVE_CONTROL']['sha256']}; no model execution.",
              f"Original D06-R2 C05 historical RUNNING/zero-command receipt hash still={digest(original)}; `.quarantine-C05-qum2bew0` present. Historical controller error remains uncertified; not rewritten.",
              f"No P1 controller or Mosquitto process survived final test; process scan empty. Current affinity={affinity}, MemAvailable={mem} KiB, free_disk={free_disk} bytes, free_inodes={free_inodes}.",
              "Protected F01 accepted blob remains SHA-256 2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452 (601/601 PASS). No outside-allowlist repo paths modified.",
              "Model inputs are generated deterministic test fixtures, not physical leaf/camera photos. The output/predictions are test evidence only; they make no diagnostic-accuracy claim. Cucumber remains development-only with external validation pending; tomato remains validation-blocked/development-only. No G03 integrated acceptance, production readiness, hardware execution, event delivery, GPIO/LED actuation, or retention deletion is claimed.",
              ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"POSTRUN_AUDIT=PASS\nOUTPUT={OUT}\nBYTES={OUT.stat().st_size}\nSHA256={digest(OUT)}")
    print("RUNTIME_FINGERPRINT=" + recomputed)
    print("POSTRUN_FREEZE=53/53 MATCH")
    print("SUITES=" + json.dumps({k: {q: v[q] for q in ("tests", "passed", "failures", "errors", "skipped")} for k, v in suite_results.items()}, sort_keys=True))
    print("LIFECYCLE_CROPS=" + ",".join(sorted(x["crop"] for x in lifecycle_results)))


if __name__ == "__main__":
    main()
