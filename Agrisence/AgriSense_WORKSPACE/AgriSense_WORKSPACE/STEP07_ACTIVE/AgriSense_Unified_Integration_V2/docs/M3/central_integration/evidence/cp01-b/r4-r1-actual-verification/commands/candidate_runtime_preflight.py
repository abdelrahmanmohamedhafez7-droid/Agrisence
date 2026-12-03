#!/usr/bin/env python3
"""Candidate-specific private-runtime gate. Control-only; never imports project app code."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

EXPECTED = {
    "runtime/python312/bin/python3.12": "a3f18ede5c06a53eaee9386a5a921bd2e49efefeb5b55a79f3ba2f6396030a75",
    "runtime/deps/lib64/libssl.so.3": "d5ec6e5e8e8bf4f5c21145ed673af42e9c3873c288f2edbe50abd15ce99eef0e",
    "runtime/deps/lib64/libcrypto.so.3": "4731c326145bf6dec2a050e56c606f890c9648d0de4939db8aa16253c410bbc8",
    "runtime/deps/lib/libsqlite3.so.0": "6d6b691c138bd431f748fcfc76fc40a22ccd57c463aa24978d0dcb9833f56d86",
    "runtime/deps/lib/libz.so.1": "bc19eb69a6c27e3c1f8cdbbaf5d006e407f5953f5520c81c09bff548a0781eb4",
    "runtime/deps/lib/libGL.so.1": "14b3bcd0640a8a4f87f8380736244b968e5127430a58496ab71437bb49c36d54",
    "runtime/deps/lib/libGLX.so.0": "365ab24470015167a3d5e94cc67d44171f8e8078b1ecbf837ac37f265aee935f",
    "runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth": "2638ce9e2500e572a5e0de7faed6661eb569d1b696fcba07b0dd223da5f5d224",
}
FREEZE_SHA256 = "75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597"
BUILD_TOOLS_FREEZE_SHA256 = "60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2"
RECIPE_SHA256 = {
    "scripts/f02_b3_2_runtime/runtime.sh": "fa6aa4f7c9b0fe81641cf4300f765d3b71eedf307dab1a0a294bd52092ece2bd",
    "scripts/f02_b3_2_runtime/build-native.sh": "319ba07cea150feecd85129b1035649fd90eac4b16afd67f712f5ad12aa700b1",
    "scripts/f02_b3_2_runtime/build-python.sh": "5bbbff615e948bc33c2f0136c1c5000cc873cb49f60277faa1724aea9b5d0543",
    "scripts/f02_b3_2_runtime/build-gl.sh": "70e433da2cd1735835e385bb9afab96b2546c48494fb78101a62992a34aa799d",
}
ARCHIVES = {
    "runtime/cpython-3.12.12.tar.gz": "75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c",
    "runtime/src/zlib.tar.gz": "17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c",
    "runtime/src/openssl.tar.gz": "ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece",
    "runtime/src/sqlite.tar.gz": "33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4",
    "runtime/src/sqlite-header.tar.gz": "6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d",
    "runtime/src/bzip.tar.gz": "db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df",
    "runtime/src/xz.tar.gz": "65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1",
    "runtime/src/ffi.tar.gz": "828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867",
    "runtime/src/glvnd.tar.gz": "e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf",
    "runtime/src/xorgproto.tar.gz": "78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675",
    "runtime/src/chromium-net.tar.gz": "cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run(argv: list[str], *, env: dict[str, str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=cwd, env=env, text=True, capture_output=True, check=False)


def main() -> int:
    if len(sys.argv) != 4:
        raise SystemExit("usage: candidate_runtime_preflight.py <repo> <candidate-backend> <attempt-root>")
    repo, backend, attempt = map(Path, sys.argv[1:])
    repo, backend, attempt = repo.resolve(strict=True), backend.resolve(strict=True), attempt.resolve(strict=True)
    croot = attempt / "a3-runtime"
    control_root = Path(__file__).resolve().parents[1]
    control_script = Path(__file__).resolve(strict=True)
    publication_head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True,
                                      text=True, capture_output=True).stdout.strip()
    publication_branch = subprocess.run(["git", "-C", str(repo), "branch", "--show-current"], check=True,
                                        text=True, capture_output=True).stdout.strip()
    plan = json.loads((control_root / "reconstruction-plan.json").read_text())
    runtime = croot / "runtime"
    evidence = croot / "evidence"
    run_index = 1
    if (evidence / "candidate-runtime-preflight.json").exists():
        run_index = 2
        while (evidence / f"candidate-runtime-preflight-{run_index:03d}.json").exists():
            run_index += 1
    run_suffix = "" if run_index == 1 else f"-{run_index:03d}"
    failures: list[str] = []
    measurements: dict[str, object] = {}

    def require(condition: bool, label: str) -> None:
        if not condition:
            failures.append(label)

    def private_dir(path: Path, label: str, *, mode: int = 0o700) -> None:
        try:
            info = path.lstat()
            good = (stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                    and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == mode
                    and path.resolve(strict=True) == path)
        except OSError:
            good = False
        require(good, label)

    marker = attempt / "attempt-started.txt"
    marker_fields = dict(line.split("=", 1) for line in marker.read_text().splitlines() if "=" in line)
    candidate_head = marker_fields.get("SOURCE_HEAD", "")
    candidate_tree = marker_fields.get("SOURCE_TREE", "")
    candidate_gate_path = attempt / "evidence/candidate-preflight.json"
    candidate_gate = json.loads(candidate_gate_path.read_text())
    require(candidate_gate.get("R4_R1_CANDIDATE_SOURCE_PREFLIGHT") == "PASS", "candidate/source preflight missing or not PASS")
    require(candidate_gate.get("execution_head") == candidate_head and candidate_gate.get("execution_tree") == candidate_tree,
            "candidate source identity contradicts the private attempt marker")
    require(subprocess.run(["git", "-C", str(backend), "status", "--porcelain"], check=True,
                           text=True, capture_output=True).stdout == "", "candidate worktree is dirty")
    expected_from_plan = {
        "runtime/python312/bin/python3.12": plan["reviewed_build_inputs"]["expected_native_sha256"]["interpreter"],
        "runtime/deps/lib64/libssl.so.3": plan["reviewed_build_inputs"]["expected_native_sha256"]["libssl"],
        "runtime/deps/lib64/libcrypto.so.3": plan["reviewed_build_inputs"]["expected_native_sha256"]["libcrypto"],
        "runtime/deps/lib/libsqlite3.so.0": plan["reviewed_build_inputs"]["expected_native_sha256"]["libsqlite3"],
        "runtime/deps/lib/libz.so.1": plan["reviewed_build_inputs"]["expected_native_sha256"]["libz"],
        "runtime/deps/lib/libGL.so.1": plan["reviewed_build_inputs"]["expected_native_sha256"]["libGL"],
        "runtime/deps/lib/libGLX.so.0": plan["reviewed_build_inputs"]["expected_native_sha256"]["libGLX"],
    }
    require(expected_from_plan == {key: value for key, value in EXPECTED.items() if key != "runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth"},
            "mandatory native hash constants differ from the frozen reconstruction plan")
    require(plan["reviewed_build_inputs"]["runtime_pins"]["pip_freeze_sha256"] == FREEZE_SHA256,
            "runtime package freeze constant differs from frozen reconstruction plan")
    require(plan["reviewed_build_inputs"]["source_procedure_hashes"] ==
            {Path(key).name: value for key, value in RECIPE_SHA256.items()},
            "runtime recipe hash map differs from corrected reconstruction-plan identity")
    for relative, expected in RECIPE_SHA256.items():
        recipe = backend / relative
        require(recipe.is_file() and sha(recipe) == expected,
                f"candidate runtime recipe identity mismatch: {relative}")

    for path, label in ((attempt, "private attempt root unsafe"), (croot, "A3 runtime root unsafe"),
                        (runtime, "runtime root unsafe"), (runtime / "venv", "runtime venv unsafe"),
                        (croot / "build-tools", "build-tools root unsafe"), (croot / "home", "private HOME unsafe"),
                        (croot / "cache", "private XDG cache unsafe"), (croot / "tmp", "private TMPDIR unsafe"),
                        (croot / "db-assignments", "A3 assignment parent unsafe"), (evidence, "private evidence root unsafe")):
        private_dir(path, label)

    # Candidate-specific genuine cache roots; never create or impersonate A1's paths.
    cache_paths = {
        "HOME": croot / "home",
        "XDG_CACHE_HOME": croot / "cache",
        "TORCH_HOME": croot / "cache/torch",
        "KERAS_HOME": croot / "cache/keras",
        "MPLCONFIGDIR": croot / "cache/matplotlib",
        "TORCHINDUCTOR_CACHE_DIR": croot / "cache/torchinductor",
        "TRITON_CACHE_DIR": croot / "cache/triton",
        "TMPDIR": croot / "tmp",
    }
    for label, path in cache_paths.items():
        if not path.exists() and not path.is_symlink():
            path.mkdir(mode=0o700, parents=False)
        private_dir(path, f"{label} candidate-specific private cache unsafe")
    measurements["candidate_private_paths"] = {key: str(value) for key, value in cache_paths.items()}

    base_py = runtime / "python312/bin/python3.12"
    venv_py = runtime / "venv/bin/python"
    build_python = croot / "build-tools/bin/python"
    require(base_py.is_file() and not base_py.is_symlink(), "source-built CPython path missing or symlinked")
    require(venv_py.is_file() and venv_py.resolve(strict=True) == base_py.resolve(strict=True),
            "venv interpreter does not resolve to the private source-built CPython")
    require(sha(base_py) == sha(venv_py), "base and venv interpreter binary identities differ")
    require(build_python.is_file(), "pinned build-tool Python missing")
    freeze = runtime / "runtime-preflight-freeze.txt"
    freeze_expected = backend / "docs/M3/evidence/f02-b3-2-execution/pip-freeze-before-tests.txt"
    build_freeze = evidence / "build-tools-freeze.txt"
    freeze_lines = freeze.read_text().splitlines() if freeze.is_file() else []
    measurements["runtime_freeze"] = {"entries": len(freeze_lines), "sha256": sha(freeze) if freeze.is_file() else None}
    require(len(freeze_lines) == 123, "runtime package freeze entry count is not 123")
    require(freeze.is_file() and sha(freeze) == FREEZE_SHA256, "runtime package freeze SHA-256 differs from approved identity")
    require(freeze_expected.is_file() and freeze.read_bytes() == freeze_expected.read_bytes(),
            "runtime package freeze differs byte-for-byte from candidate approved freeze")
    require(build_freeze.is_file() and sha(build_freeze) == BUILD_TOOLS_FREEZE_SHA256,
            "build-tools freeze missing or differs from reviewed identity")
    build_exit_path = evidence / "runtime-build.exit"
    build_log = evidence / "runtime-build.log"
    require(build_exit_path.is_file() and build_exit_path.read_text().strip() == "0", "runtime build exit missing or nonzero")
    require(build_log.is_file(), "complete private runtime build log missing")
    measurements["build"] = {
        "exit": build_exit_path.read_text().strip() if build_exit_path.is_file() else None,
        "log_sha256": sha(build_log) if build_log.is_file() else None,
        "build_tools_freeze_sha256": sha(build_freeze) if build_freeze.is_file() else None,
    }

    archive_manifest = evidence / "source-archives.sha256"
    archive_lines = archive_manifest.read_text().splitlines() if archive_manifest.is_file() else []
    parsed_archives: dict[str, str] = {}
    for line in archive_lines:
        try:
            digest, path_text = line.split(None, 1)
            path = Path(path_text.strip())
            relative = path.relative_to(croot).as_posix()
            parsed_archives[relative] = digest
        except (ValueError, OSError):
            failures.append("source archive manifest has malformed or non-private path")
    archive_check = run(["sha256sum", "-c", str(archive_manifest)], env=os.environ.copy(), cwd=attempt)
    measurements["source_archives"] = {"entries": len(archive_lines), "exit": archive_check.returncode,
                                         "manifest_sha256": sha(archive_manifest) if archive_manifest.is_file() else None,
                                         "measured_pins": parsed_archives,
                                         "expected_pins_match": parsed_archives == ARCHIVES}
    require(len(archive_lines) == 11 and parsed_archives == ARCHIVES and archive_check.returncode == 0,
            "source archive manifest or one of its 11 reviewed local archive identities failed")

    # Re-run the reviewed static preflight once against the actual candidate-specific private root.
    env = os.environ.copy()
    for key in ("AGRISENSE_DB_PATH", "AGRISENCE_DB_PATH", "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"):
        env.pop(key, None)
    env.update({
        "AGRISENCE_RUNTIME_ROOT": str(runtime),
        "HOME": str(croot / "home"),
        "XDG_CACHE_HOME": str(croot / "cache"),
        "XDG_CONFIG_HOME": str(croot / "home/.config"),
        "XDG_DATA_HOME": str(croot / "home/.local/share"),
        "TMPDIR": str(croot / "tmp"),
        "PIP_CACHE_DIR": str(croot / "pip-cache"),
        "TORCH_HOME": str(croot / "cache/torch"),
        "KERAS_HOME": str(croot / "cache/keras"),
        "MPLCONFIGDIR": str(croot / "cache/matplotlib"),
        "TORCHINDUCTOR_CACHE_DIR": str(croot / "cache/torchinductor"),
        "TRITON_CACHE_DIR": str(croot / "cache/triton"),
        "YOLO_AUTOINSTALL": "False",
        "CUDA_VISIBLE_DEVICES": "-1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "TF_NUM_INTRAOP_THREADS": "1",
        "TF_NUM_INTEROP_THREADS": "1",
        "TF_CPP_MIN_LOG_LEVEL": "2",
        "LD_LIBRARY_PATH": f"{runtime}/deps/lib:{runtime}/deps/lib64",
    })
    for path in (croot / "home/.config", croot / "home/.local/share", croot / "pip-cache"):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        private_dir(path, f"private build/preflight directory unsafe: {path}")
    # Never start the reconstructed interpreter until every mandatory binary and .pth hash passes.
    pre_execution_hashes_pass = True
    for relative, expected in EXPECTED.items():
        try:
            pre_execution_hashes_pass &= sha(runtime / relative.removeprefix("runtime/")) == expected
        except OSError:
            pre_execution_hashes_pass = False
    try:
        pre_execution_hashes_pass &= sha(venv_py) == EXPECTED["runtime/python312/bin/python3.12"]
    except OSError:
        pre_execution_hashes_pass = False
    execute_runtime_tools = not failures and pre_execution_hashes_pass
    pip_check = pip_freeze = None
    if execute_runtime_tools:
        pip_check = run([str(venv_py), "-m", "pip", "check"], env=env, cwd=backend)
        pip_freeze = run([str(venv_py), "-m", "pip", "freeze", "--all"], env=env, cwd=backend)
    build_log_text = build_log.read_text(errors="replace") if build_log.is_file() else ""
    marker = "LOCAL_RUNTIME_PREFLIGHT=PASS; portable deployment and independent approval not established"
    marker_at = build_log_text.rfind(marker)
    measured_preflight = build_log_text[max(0, marker_at - 2500):marker_at + len(marker)] if marker_at >= 0 else ""
    preflight_path = evidence / f"candidate-runtime-preflight{run_suffix}.log"
    pip_check_text = ((pip_check.stdout + pip_check.stderr) if pip_check is not None else "SKIPPED: mandatory runtime identity or earlier gate failed\n")
    pip_freeze_text = ((pip_freeze.stdout + pip_freeze.stderr) if pip_freeze is not None else "SKIPPED: mandatory runtime identity or earlier gate failed\n")
    preflight_path.write_text("=== pip check ===\n" + pip_check_text +
                              "=== pip freeze ===\n" + pip_freeze_text +
                              "=== completed runtime.sh --build final preflight excerpt ===\n" + measured_preflight)
    os.chmod(preflight_path, 0o600)
    measurements["preflight_processes"] = {
        "runtime_invoked_after_identity_gate": execute_runtime_tools,
        "pip_check_exit": pip_check.returncode if pip_check is not None else None,
        "pip_freeze_exit": pip_freeze.returncode if pip_freeze is not None else None,
        "pip_freeze_exact_123_sha256": hashlib.sha256(pip_freeze.stdout.encode()).hexdigest() if pip_freeze is not None else None,
        "runtime_sh_final_preflight_exit": "0 as part of observed runtime build command exit 0",
        "runtime_sh_preflight_pass_marker_in_complete_build_log": marker in build_log_text,
        "no_second_heavy_import_preflight": True,
        "combined_private_log_sha256": sha(preflight_path),
    }
    if pip_check is not None and pip_freeze is not None:
        require(pip_check.returncode == 0, "actual candidate runtime pip check failed")
        require(pip_freeze.returncode == 0 and pip_freeze.stdout.encode() == freeze_expected.read_bytes(),
                "actual candidate runtime pip freeze is not byte-equal to approved 123-entry freeze")
    else:
        require(False, "runtime pip checks skipped because mandatory identities or an earlier gate failed")
    require(marker in build_log_text, "observed runtime.sh --build final preflight omitted PASS marker")

    paths = {relative: runtime / relative.removeprefix("runtime/") for relative in EXPECTED}
    paths["runtime/venv/bin/python"] = venv_py
    native = {}
    for relative, path in paths.items():
        try:
            resolved = path.resolve(strict=True)
            digest = sha(path)
            size = path.stat().st_size
            expected = EXPECTED[relative] if relative != "runtime/venv/bin/python" else EXPECTED["runtime/python312/bin/python3.12"]
            native[relative] = {"path": str(path), "resolved": str(resolved), "bytes": size,
                                "sha256": digest, "expected_sha256": expected,
                                "match": digest == expected,
                                "historical_binary_equivalence_claimed": False}
            require(digest == expected, f"mandatory native identity mismatch: {relative}")
        except OSError as exc:
            native[relative] = {"path": str(path), "error": type(exc).__name__}
            require(False, f"mandatory runtime identity missing: {relative}")
    measurements["native_identities"] = native
    measurements["pth_sha256"] = native.get("runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth", {}).get("sha256")

    link_env = dict(env)
    linkage_targets = {
        "_ssl": runtime / "python312/lib/python3.12/lib-dynload/_ssl.cpython-312-x86_64-linux-gnu.so",
        "_sqlite3": runtime / "python312/lib/python3.12/lib-dynload/_sqlite3.cpython-312-x86_64-linux-gnu.so",
        "zlib": runtime / "python312/lib/python3.12/lib-dynload/zlib.cpython-312-x86_64-linux-gnu.so",
        "libGL": runtime / "deps/lib/libGL.so.1",
        "libGLX": runtime / "deps/lib/libGLX.so.0",
    }
    linkage_rows = {}
    for key, path in linkage_targets.items():
        proc = run(["ldd", str(path)], env=link_env)
        text = proc.stdout + proc.stderr
        linkage_rows[key] = {"exit": proc.returncode, "output": text}
        require(proc.returncode == 0 and "not found" not in text, f"native linkage failed for {key}")
    runtime_string = str(runtime)
    for key, library in (("_ssl", "libssl.so.3"), ("_ssl", "libcrypto.so.3"),
                         ("_sqlite3", "libsqlite3.so.0"), ("zlib", "libz.so.1"),
                         ("libGL", "libGLX.so.0")):
        require(f"{library} => {runtime_string}/deps/" in linkage_rows[key]["output"],
                f"mandatory private linkage not proven: {key}:{library}")
    link_path = evidence / f"candidate-native-linkage{run_suffix}.txt"
    link_path.write_text("\n".join(f"=== {k} ===\n{v['output']}" for k, v in linkage_rows.items()))
    os.chmod(link_path, 0o600)
    measurements["linkage"] = {k: {"exit": v["exit"], "output_sha256": hashlib.sha256(v["output"].encode()).hexdigest()}
                               for k, v in linkage_rows.items()}

    # Keep historical binary identities as measurements, never as inferred equivalence.
    interpreter = native.get("runtime/python312/bin/python3.12", {}).get("sha256")
    venv_interpreter = native.get("runtime/venv/bin/python", {}).get("sha256")
    require(interpreter == venv_interpreter, "venv and base interpreter hash mismatch")
    measurements["python_and_dependency_identities"] = {
        "cpython_version": "3.12.12 (runtime.sh preflight asserted)",
        "sqlite_version_and_source_id": "3.50.4; exact source identity asserted by runtime.sh preflight",
        "openssl_version": "3.0.20; asserted by runtime.sh preflight",
        "zlib_version": "1.3.1; asserted by runtime.sh preflight",
        "glvnd_version": "1.6.0; reviewed build recipe source pin; version check pending independent tool report",
        "interpreter_sha256": interpreter,
        "libcrypto_sha256": native.get("runtime/deps/lib64/libcrypto.so.3", {}).get("sha256"),
        "historical_binary_equivalence_claimed": False,
        "cpu_only": "runtime.sh preflight asserted CUDA_VISIBLE_DEVICES=-1 and torch.cuda.is_available() is false",
        "application_imports": False,
    }

    record = {
        "schema": "central-cp01-b-r4-r1-candidate-runtime-preflight-v1",
        "preflight_run": run_index,
        "R4_R1_CANDIDATE_RUNTIME_PREFLIGHT": "PASS" if not failures else "FAIL",
        "application_modules_imported": False,
        "application_process_started": False,
        "fresh_application_authority_issued": False,
        "application_dispatch_permitted": False,
        "publication_branch": publication_branch,
        "publication_head_at_preflight": publication_head,
        "control_script_sha256": sha(control_script),
        "candidate_head": candidate_head,
        "candidate_tree": candidate_tree,
        "candidate_source_preflight": candidate_gate,
        "measurements": measurements,
        "failures": failures,
        "disposition": "Runtime may be used for application execution only if this report is PASS and Central authority is freshly issued; any mandatory hash/exit failure blocks all application execution and consumes no additional reconstruction allowance.",
    }
    out = evidence / f"candidate-runtime-preflight{run_suffix}.json"
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    os.chmod(out, 0o600)
    print(json.dumps({"R4_R1_CANDIDATE_RUNTIME_PREFLIGHT": record["R4_R1_CANDIDATE_RUNTIME_PREFLIGHT"],
                      "failures": failures, "applications_dispatched": False,
                      "manifest": str(out), "manifest_sha256": sha(out)}, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"RUNTIME_PREFLIGHT_FATAL_FAIL={type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2)
