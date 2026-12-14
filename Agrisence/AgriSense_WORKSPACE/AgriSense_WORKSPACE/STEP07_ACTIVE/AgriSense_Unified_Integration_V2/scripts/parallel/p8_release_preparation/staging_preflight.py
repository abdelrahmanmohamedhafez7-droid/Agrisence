#!/usr/bin/env python3
"""Read-only P8 CP02 host preflight and fail-closed staging gate helpers.

This module does not install packages, contact services, read secret stores, or
create files. Measurements and gate evaluation are intentionally separable for
focused synthetic tests.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

GIB = 1024**3
MIB = 1024**2
C02_DISK_BYTES = 15 * GIB
C02_RAM_KIB = 2_500_000
C02_CPU_SLOTS = 2
C02_INODES = 100_000
C08_START_DISK_BYTES = 11 * GIB
C08_WHEEL_DISK_BYTES = 768 * MIB

# Pinned P1 executable identity. The P1 documentation HEAD is deliberately not
# accepted as an executable source/runtime identity.
P1_EXECUTABLE_COMMIT = "f2b79f4580686f2c9b71614b335bb06bd35d9e1f"
P1_EXECUTABLE_TREE = "00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7"
P1_C13_FINGERPRINT = "7bf42743bab50d3e659bf7bd063dee952b4765ad58171f583291763e54453cfb"

# Source-linked register: this tool intentionally validates only observed source
# contracts, not deployment requirements invented by the preflight.
_CONFIG_SOURCE_NOTES = {
    "A3_SERVER_BIND": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py", "rule": "A3 bind must stay loopback for local preparation."},
    "A3_REQUIRE_APP_ATTEST": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py", "rule": "Guarded app attestation is mandatory; false/empty values are rejected."},
    "A3_DB_ASSIGNMENT_ROOT": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py", "rule": "A3 database assignment must use the guarded assignment root."},
    "A3_LANE_PROCESS_DIR": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py", "rule": "A3 database assignment is bound to the allocated lane directory."},
    "A3_POST_STATE_PATH": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py", "rule": "Post-state attestation path is explicit."},
    "A3_TRIPWIRE_PATH": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py", "rule": "Tripwire path is explicit."},
    "A3_SERVER_ATTESTATION_PATH": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py", "rule": "Server attestation output is explicit."},
    "AGRISENCE_WEATHER_PROVIDER": {"source": "services/weather_config.py", "rule": "Preparation is offline and uses provider none."},
    "AGRISENSE_CORS_ORIGINS": {"source": "api/app.py", "rule": "Non-empty CORS origin configuration is not approved by this preparation profile."},
    "AGRISENSE_DB_PATH": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py", "rule": "Explicit database path must be absolute and outside checkout."},
    "AGRISENCE_DB_PATH": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py", "rule": "Forbidden misspelled environment key; must be absent/empty at guarded startup."},
    "AGRISENCE_DB_PATH": {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py", "rule": "Forbidden misspelled environment key; must be absent/empty at guarded startup."},
    "YOLO_AUTOINSTALL": {"source": "agrisense/adapters.py", "rule": "Automatic dependency installation is disabled."},
    "AGRISENCE_TRUSTED_ADAPTER_TOKEN": {"source": "agrisense/adapters.py", "rule": "Secret is opaque; never emitted or claimed verified."},
}
ALLOWED_CONFIG_KEYS = {
    "AGRISENCE_RUNTIME_ROOT", "LD_LIBRARY_PATH", "YOLO_AUTOINSTALL",
    "CUDA_VISIBLE_DEVICES", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
    "TF_NUM_INTRAOP_THREADS", "TF_NUM_INTEROP_THREADS", "TF_CPP_MIN_LOG_LEVEL",
    "AGRISENSE_TORCH_THREADS", "AGRISENSE_DB_PATH", "AGRISENSE_IRRIGATION_TZ",
    "AGRISENCE_TRUSTED_ADAPTER_TOKEN", "AGRISENSE_CORS_ORIGINS",
    "AGRISENCE_WEATHER_PROVIDER", "AGRISENCE_WEATHER_REGION",
    "AGRISENCE_WEATHER_LATITUDE", "AGRISENCE_WEATHER_LONGITUDE",
    "AGRISENCE_WEATHER_TIMEOUT_S", "AGRISENCE_WEATHER_FIXTURES",
    "AGRISENCE_FARM_LOCATIONS", "A3_ROOT", "A3_SERVER_BIND",
    "A3_DB_ASSIGNMENT_ROOT", "A3_LANE_PROCESS_DIR", "A3_RUN_ID",
    "A3_POST_STATE_PATH", "A3_TRIPWIRE_PATH", "A3_SERVER_ATTESTATION_PATH",
    "A3_REQUIRE_APP_ATTEST", "A3_CONTROLLED_RESTART", "A3_TRUSTED_ADAPTER_TOKEN",
    "AGRISENCE_DB_PATH", "F04_MOSQUITTO", "F04_PLUGIN_DIR", "OPENSSL_CONF",
}
SECRET_KEYS = {"AGRISENCE_TRUSTED_ADAPTER_TOKEN", "A3_TRUSTED_ADAPTER_TOKEN"}
# Every accepted spelling has an explicit source link; grouped entries point to
# source paths where the environment contract is implemented/documented.
def _source_for_config(key: str) -> dict[str, str]:
    if key in SECRET_KEYS:
        return {"source": "api/app.py; agrisense/adapters.py; P1 guarded A3 source where applicable", "rule": "Secret-bearing name is opaque; value is never emitted or credential-verified."}
    if key == "A3_REQUIRE_APP_ATTEST":
        return {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py; a3_run.py (pinned P1 executable)", "rule": "Pinned P1 runner defaults attestation to required; explicit false disables the guard and is rejected."}
    if key.startswith("A3_"):
        path = "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py"
        if key in {"A3_SERVER_BIND", "A3_POST_STATE_PATH"}: path = "scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py"
        if key == "A3_TRIPWIRE_PATH": path = "scripts/f02_b3_2_runtime/parallel_a3/a3_bootstrap.py"
        if key in {"A3_SERVER_ATTESTATION_PATH", "A3_CONTROLLED_RESTART"}: path = "scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py"
        return {"source": f"{path} (pinned P1 executable)", "rule": _CONFIG_SOURCE_NOTES.get(key, {"rule": "Pinned source observes this name; profile acceptance is not deployment authorization."})["rule"]}
    if key.startswith("AGRISENCE_WEATHER_"):
        return {"source": "services/weather_config.py", "rule": _CONFIG_SOURCE_NOTES.get(key, {"rule": "Backend weather configuration name; no owner value inferred."})["rule"]}
    if key == "AGRISENCE_FARM_LOCATIONS": return {"source": "services/preplanting_service.py; services/weather_config.py", "rule": "Backend farm-location configuration name; no location value inferred."}
    if key == "AGRISENSE_DB_PATH": return {"source": "services/persistence.py; api/app.py", "rule": "Database path name is source-listed; must be absolute/outside checkout for this preparation check."}
    if key == "AGRISENCE_DB_PATH": return _CONFIG_SOURCE_NOTES[key]
    if key == "AGRISENSE_CORS_ORIGINS": return _CONFIG_SOURCE_NOTES[key]
    if key == "AGRISENSE_IRRIGATION_TZ": return {"source": "api/app.py; services/persistence.py", "rule": "Backend irrigation timezone setting; no owner timezone decision inferred."}
    if key == "AGRISENSE_TORCH_THREADS": return {"source": "agrisense/adapters.py", "rule": "Backend adapter thread setting; bounded integer only."}
    if key in {"F04_MOSQUITTO", "F04_PLUGIN_DIR"}: return {"source": "tests/conftest.py; tests/f04_broker_support.py", "rule": "F04 test-harness configuration names only; no broker activation is implied."}
    if key == "OPENSSL_CONF": return {"source": "tests/test_f04_d36_canonical_environment.py; P1 transport-controls evidence", "rule": "Test/transport configuration reference only; not a P8 deployment setting."}
    if key in {"AGRISENCE_RUNTIME_ROOT", "LD_LIBRARY_PATH"}: return {"source": "docs/M3/parallel/P1-runtime/DEPLOYMENT_PREPARATION.md at P1 documentation subject ad830a796473485dc0ca9c15db4dd8ba842e5fb4", "rule": "Runtime path convention is documented in pinned P1 handoff; values remain owner-controlled."}
    if key in {"CUDA_VISIBLE_DEVICES", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS", "TF_NUM_INTEROP_THREADS", "TF_CPP_MIN_LOG_LEVEL"}:
        return {"source": "docs/M3/M3_E_CP06_2_FULL_REGRESSION.md; pinned P1 launcher environment", "rule": "Source-documented runtime environment knob; not a universal OS or deployment requirement."}
    if key == "YOLO_AUTOINSTALL": return {"source": "agrisense/adapters.py; scripts/f02_b3_2_runtime/parallel_a3/a3_run.py (pinned P1 executable)", "rule": "Disable automatic package installation in guarded preparation."}
    if key == "A3_ROOT": return {"source": "scripts/f02_b3_2_runtime/parallel_a3/a3_run.py (pinned P1 executable)", "rule": "A3 runtime root is source-observed; value remains owner-controlled."}
    return {"source": "Source inventory / environment references listed for CP02; see pinned P1/backend interface register", "rule": "Accepted spelling only; no source-derived default or owner value inferred."}

CONFIG_SOURCE_REGISTER = {key: _source_for_config(key) for key in sorted(ALLOWED_CONFIG_KEYS)}
PLACEHOLDER_MARKERS = ("<", ">", "change_me", "changeme", "replace_me", "todo", "placeholder", "your_", "example_")
CONFIG_PROFILES = {
    "local-preparation": {
        "required": {"A3_SERVER_BIND", "A3_REQUIRE_APP_ATTEST", "AGRISENCE_WEATHER_PROVIDER", "YOLO_AUTOINSTALL"},
        "allowed": ALLOWED_CONFIG_KEYS,
        "fixed": {"A3_SERVER_BIND": "127.0.0.1", "A3_REQUIRE_APP_ATTEST": "1", "AGRISENCE_WEATHER_PROVIDER": "none", "YOLO_AUTOINSTALL": "False"},
    },
    "future-staging": {
        "required": {"A3_SERVER_BIND", "A3_REQUIRE_APP_ATTEST", "AGRISENCE_WEATHER_PROVIDER", "YOLO_AUTOINSTALL", "A3_DB_ASSIGNMENT_ROOT", "A3_LANE_PROCESS_DIR", "A3_RUN_ID", "A3_POST_STATE_PATH", "A3_TRIPWIRE_PATH", "A3_SERVER_ATTESTATION_PATH", "AGRISENSE_DB_PATH"},
        "allowed": ALLOWED_CONFIG_KEYS,
        "fixed": {"A3_SERVER_BIND": "127.0.0.1", "A3_REQUIRE_APP_ATTEST": "1", "AGRISENCE_WEATHER_PROVIDER": "none", "YOLO_AUTOINSTALL": "False"},
    },
}


def _state(ok: bool | None) -> str:
    return "PASS" if ok is True else "FAIL" if ok is False else "UNAVAILABLE"


def aggregate_result_state(*, resource_state: str, platform_state: str,
                           configuration_state: str | None = None,
                           source_identity_state: str | None = None) -> str:
    """Deterministic result precedence: hard failures, config, unavailable, pass."""
    if resource_state == "FAIL" or platform_state == "FAIL" or source_identity_state == "FAIL":
        return "FAIL"
    if configuration_state == "FAIL":
        return "CONFIGURATION_FAIL"
    if any(state == "UNAVAILABLE" for state in (resource_state, platform_state, source_identity_state)):
        return "UNAVAILABLE"
    if resource_state == "PASS" and platform_state == "PASS" and configuration_state in (None, "PASS") and source_identity_state in (None, "PASS"):
        return "PASS"
    return "FAIL"


def evaluate_resources(measurements: Mapping[str, Any]) -> dict[str, Any]:
    """Apply P1 C02/C08 floors; None is unavailable, never coerced to zero."""
    checks: dict[str, dict[str, Any]] = {}
    specs = (
        ("c02_free_bytes", C02_DISK_BYTES, "bytes", "C02 initial free disk >= 15 GiB"),
        ("cpu_slots", C02_CPU_SLOTS, "slots", "C02 CPU affinity slots >= 2"),
        ("available_ram_kib", C02_RAM_KIB, "KiB", "C02 MemAvailable >= 2,500,000 KiB"),
        ("free_inodes", C02_INODES, "inodes", "C02 free inodes >= 100,000"),
        ("c08_start_free_bytes", C08_START_DISK_BYTES, "bytes", "C08 start free disk >= 11 GiB"),
    )
    for key, threshold, unit, label in specs:
        value = measurements.get(key)
        valid = isinstance(value, int) and not isinstance(value, bool) and value >= threshold
        checks[key] = {"measurement": value if isinstance(value, int) and not isinstance(value, bool) else None,
                       "unit": unit, "minimum": threshold, "state": _state(valid if value is not None else None),
                       "requirement": label}
    wheel_free = measurements.get("c08_wheel_free_bytes")
    valid_wheel = (isinstance(wheel_free, int) and not isinstance(wheel_free, bool)
                   and wheel_free >= C08_WHEEL_DISK_BYTES)
    checks["c08_wheel_free_bytes"] = {
        "measurement": wheel_free if isinstance(wheel_free, int) and not isinstance(wheel_free, bool) else None,
        "unit": "bytes", "minimum": C08_WHEEL_DISK_BYTES,
        "state": _state(valid_wheel if wheel_free is not None else None),
        "requirement": "Before each sequential scientific wheel install >= 768 MiB free",
        "note": "Must be remeasured immediately before every wheel; a host snapshot is not qualification.",
    }
    states = [v["state"] for v in checks.values()]
    overall = "FAIL" if "FAIL" in states else "UNAVAILABLE" if "UNAVAILABLE" in states else "PASS"
    return {"state": overall, "checks": checks,
            "qualification_note": "Read-only host preflight only; does not qualify P1 runtime or a clean install."}


def evaluate_platform(system: str, machine: str, libc: str | None, libc_version: str | None) -> dict[str, Any]:
    """Check the documented P1 Linux x86_64 / glibc >= 2.36 host profile."""
    version_ok = False
    if libc == "glibc" and libc_version:
        try:
            version_ok = tuple(int(part) for part in libc_version.split(".")[:2]) >= (2, 36)
        except ValueError:
            version_ok = False
    checks = {
        "linux": system == "Linux",
        "x86_64": machine in {"x86_64", "AMD64"},
        "glibc_2_36_or_newer": version_ok,
    }
    missing = [name for name, passed in checks.items() if not passed]
    return {"state": "PASS" if not missing else "FAIL", "checks": checks,
            "unsupported_or_unavailable": missing,
            "note": "P1's documented host profile only; not clean-host or runtime qualification."}


def verify_source_identity(observed: Mapping[str, Any], expected: Mapping[str, Any]) -> dict[str, Any]:
    """Bind a future release source to an independently reviewed commit/tree pair."""
    expected_commit, expected_tree = expected.get("commit"), expected.get("tree")
    observed_commit, observed_tree = observed.get("commit"), observed.get("tree")
    well_formed = all(isinstance(x, str) and len(x) == 40 and all(c in "0123456789abcdef" for c in x)
                      for x in (expected_commit, expected_tree, observed_commit, observed_tree))
    commit_match = well_formed and observed_commit == expected_commit
    tree_match = well_formed and observed_tree == expected_tree
    return {"state": "PASS" if commit_match and tree_match else "FAIL",
            "commit_match": bool(commit_match), "tree_match": bool(tree_match),
            "expected_commit": expected_commit if isinstance(expected_commit, str) else None,
            "expected_tree": expected_tree if isinstance(expected_tree, str) else None,
            "observed_commit": observed_commit if isinstance(observed_commit, str) else None,
            "observed_tree": observed_tree if isinstance(observed_tree, str) else None,
            "note": "Expected identity must come from an independently reviewed release record."}


def inspect_git_artifact_identity(checkout: str | Path, manifest: str | Path, expected_commit: str, expected_tree: str, expected_manifest_sha256: str) -> dict[str, Any]:
    """Read actual Git identity and manifest bytes; never trust caller-claimed observations."""
    root = Path(checkout)
    try:
        commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        tree = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD^{tree}"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        status = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"], check=True, capture_output=True, text=True, timeout=10).stdout
        root_real = root.resolve(strict=True)
        artifact_path = Path(manifest)
        if not artifact_path.is_absolute(): artifact_path = root_real / artifact_path
        artifact_info = artifact_path.lstat()
        artifact_real = artifact_path.resolve(strict=True)
        relative_artifact = artifact_real.relative_to(root_real)
        tracked_result = subprocess.run(["git", "-C", str(root_real), "ls-files", "--error-unmatch", "--", relative_artifact.as_posix()], check=True, capture_output=True, text=True, timeout=10)
        artifact = artifact_real.read_bytes()
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"state": "FAIL", "git_identity_verified": False, "git_worktree_clean": False,
                "artifact_identity_verified": False, "artifact_tracked": False,
                "error": "unable to read clean Git/artifact identity"}
    import hashlib
    digest = hashlib.sha256(artifact).hexdigest()
    git_clean = not status.strip()
    git_ok = (commit == expected_commit and tree == expected_tree and git_clean and bool(re.fullmatch(r"[0-9a-f]{40}", commit)) and bool(re.fullmatch(r"[0-9a-f]{40}", tree)))
    artifact_tracked = bool(tracked_result.stdout.strip()) and stat.S_ISREG(artifact_info.st_mode) and not stat.S_ISLNK(artifact_info.st_mode)
    expected_digest_valid = isinstance(expected_manifest_sha256, str) and bool(re.fullmatch(r"[0-9a-f]{64}", expected_manifest_sha256))
    artifact_ok = artifact_tracked and expected_digest_valid and digest == expected_manifest_sha256
    return {"state": "PASS" if git_ok and artifact_ok else "FAIL", "git_identity_verified": git_ok, "git_worktree_clean": git_clean,
            "artifact_identity_verified": artifact_ok, "artifact_tracked": artifact_tracked, "observed_commit": commit, "observed_tree": tree,
            "observed_manifest_sha256": digest, "expected_commit": expected_commit,
            "expected_tree": expected_tree, "expected_manifest_sha256": expected_manifest_sha256,
            "note": "Checks local Git object identity and exact artifact bytes; does not authenticate a remote ref."}


def verify_p1_runtime_identity(identity: Mapping[str, Any]) -> dict[str, Any]:
    """Require the exact qualified executable commit/tree, not a docs-only head."""
    commit = identity.get("executable_commit")
    tree = identity.get("executable_tree")
    ok = commit == P1_EXECUTABLE_COMMIT and tree == P1_EXECUTABLE_TREE
    return {"state": "PASS" if ok else "FAIL", "executable_commit_match": commit == P1_EXECUTABLE_COMMIT,
            "executable_tree_match": tree == P1_EXECUTABLE_TREE,
            "expected_commit": P1_EXECUTABLE_COMMIT, "expected_tree": P1_EXECUTABLE_TREE,
            "observed_commit": commit if isinstance(commit, str) else None,
            "observed_tree": tree if isinstance(tree, str) else None,
            "note": "Identity match is not evidence that a runtime exists or is qualified on this host."}


def _is_placeholder(value: str) -> bool:
    low = value.strip().lower()
    return not low or any(marker in low for marker in PLACEHOLDER_MARKERS)


def _canonical_absolute_path(value: str) -> bool:
    path = Path(value)
    components = value.split("/")[1:] if value.startswith("/") else []
    return path.is_absolute() and str(path) == value and not any(part in {".", "..", ""} for part in components)


def validate_configuration(values: Mapping[str, Any], *, profile: str, checkout: str | Path | None = None) -> dict[str, Any]:
    """Fail-closed, profile-specific validation; values and secret contents stay private."""
    errors: list[str] = []
    if profile not in CONFIG_PROFILES:
        return {"state": "FAIL", "errors": ["unknown or missing configuration profile"], "warnings": [],
                "validated_keys": [], "profile": None, "secret_values_emitted": False}
    spec = CONFIG_PROFILES[profile]
    unknown = [key for key in values if not isinstance(key, str) or key not in spec["allowed"]]
    if unknown:
        safe_names = sorted((key for key in unknown if isinstance(key, str)), key=str)
        errors.append("unknown configuration key(s): " + ", ".join(safe_names))
        if any(not isinstance(key, str) for key in unknown): errors.append("configuration keys must be text")
    for key in sorted(spec["required"] - set(values)):
        errors.append(f"{key}: required by profile {profile}")
    for key, value in values.items():
        if not isinstance(value, str):
            errors.append(f"{key}: value must be text")
            continue
        if (not value and key != "AGRISENSE_CORS_ORIGINS") or value != value.strip():
            errors.append(f"{key}: empty or surrounding whitespace is not allowed")
        if re.search(r"\$\{|\$[A-Za-z_(]|`|[;&|]|\x00|\r|\n", value):
            errors.append(f"{key}: shell expansion or control syntax is forbidden")
        if key in SECRET_KEYS:
            if _is_placeholder(value):
                errors.append(f"{key}: placeholder or empty secret is not a credential")
        elif not (key == "AGRISENSE_CORS_ORIGINS" and value == "") and _is_placeholder(value):
            errors.append(f"{key}: unresolved template placeholder")
    for key, expected in spec["fixed"].items():
        if values.get(key) != expected:
            errors.append(f"{key}: profile requires the source-backed safe value")
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS", "TF_NUM_INTEROP_THREADS"):
        if key in values and isinstance(values[key], str) and (not values[key].isdecimal() or int(values[key]) < 1):
            errors.append(f"{key}: must be a positive integer")
    if "AGRISENSE_TORCH_THREADS" in values and isinstance(values["AGRISENSE_TORCH_THREADS"], str) and (not values["AGRISENSE_TORCH_THREADS"].isdecimal() or not 1 <= int(values["AGRISENSE_TORCH_THREADS"]) <= 64):
        errors.append("AGRISENSE_TORCH_THREADS: source requires an integer from 1 through 64")
    if "AGRISENCE_WEATHER_TIMEOUT_S" in values:
        try:
            timeout = float(values["AGRISENCE_WEATHER_TIMEOUT_S"])
            if not 0.1 <= timeout <= 120.0: raise ValueError
        except (ValueError, TypeError): errors.append("AGRISENCE_WEATHER_TIMEOUT_S: source requires a number from 0.1 through 120 seconds")
    if "AGRISENCE_WEATHER_LATITUDE" in values and "AGRISENCE_WEATHER_LONGITUDE" in values:
        pass
    elif "AGRISENCE_WEATHER_LATITUDE" in values or "AGRISENCE_WEATHER_LONGITUDE" in values:
        errors.append("weather latitude and longitude must be supplied together")
    if "AGRISENCE_WEATHER_LATITUDE" in values:
        try:
            if not -90 <= float(values["AGRISENCE_WEATHER_LATITUDE"]) <= 90: raise ValueError
        except (ValueError, TypeError): errors.append("AGRISENCE_WEATHER_LATITUDE: invalid latitude")
    if "AGRISENCE_WEATHER_LONGITUDE" in values:
        try:
            if not -180 <= float(values["AGRISENCE_WEATHER_LONGITUDE"]) <= 180: raise ValueError
        except (ValueError, TypeError): errors.append("AGRISENCE_WEATHER_LONGITUDE: invalid longitude")
    for key in ("AGRISENCE_RUNTIME_ROOT", "A3_ROOT", "A3_DB_ASSIGNMENT_ROOT", "A3_LANE_PROCESS_DIR", "A3_POST_STATE_PATH", "A3_TRIPWIRE_PATH", "A3_SERVER_ATTESTATION_PATH"):
        if key in values and isinstance(values[key], str) and not _canonical_absolute_path(values[key]): errors.append(f"{key} must be a canonical absolute path")
    if "LD_LIBRARY_PATH" in values and isinstance(values["LD_LIBRARY_PATH"], str) and any(not _canonical_absolute_path(part) for part in values["LD_LIBRARY_PATH"].split(":")):
        errors.append("LD_LIBRARY_PATH entries must be canonical absolute paths")
    if values.get("AGRISENSE_CORS_ORIGINS", ""):
        errors.append("CORS origins require separate owner/security approval")
    if values.get("AGRISENCE_DB_PATH", ""):
        errors.append("AGRISENCE_DB_PATH is forbidden by guarded A3 startup source")
    root_raw, assigned_raw = values.get("A3_DB_ASSIGNMENT_ROOT"), values.get("A3_LANE_PROCESS_DIR")
    if root_raw is not None and not isinstance(root_raw, str): root_raw = None
    if assigned_raw is not None and not isinstance(assigned_raw, str): assigned_raw = None
    if (values.get("A3_DB_ASSIGNMENT_ROOT") is None) != (values.get("A3_LANE_PROCESS_DIR") is None):
        errors.append("A3 assignment root and lane directory must be supplied together")
    if root_raw is not None and assigned_raw is not None:
        root_path, assigned_path = Path(root_raw), Path(assigned_raw)
        if not root_path.is_absolute() or not assigned_path.is_absolute():
            errors.append("A3 assignment paths must be absolute")
        elif assigned_path.parent != root_path:
            errors.append("A3 lane directory must be a direct child of the assignment root")
    if values.get("AGRISENSE_DB_PATH", "") and isinstance(values.get("AGRISENSE_DB_PATH"), str):
        db = Path(values["AGRISENSE_DB_PATH"])
        if not _canonical_absolute_path(values["AGRISENSE_DB_PATH"]): errors.append("AGRISENSE_DB_PATH must be a canonical absolute path")
        if checkout is not None:
            try: db.resolve(strict=False).relative_to(Path(checkout).resolve())
            except ValueError: pass
            else: errors.append("AGRISENSE_DB_PATH must be outside the source checkout")
        if root_raw is not None and assigned_raw is not None and db.parent != Path(assigned_raw):
            errors.append("AGRISENSE_DB_PATH must be directly inside its A3 lane directory")
    if "A3_CONTROLLED_RESTART" in values:
        errors.append("A3_CONTROLLED_RESTART is wrapper-owned and must not be supplied through a config file")
    return {"state": "FAIL" if errors else "PASS", "errors": errors, "warnings": [],
            "profile": profile, "validated_keys": sorted(set(values) & ALLOWED_CONFIG_KEYS),
            "source_register": {k: CONFIG_SOURCE_REGISTER[k] for k in sorted(set(values) & set(CONFIG_SOURCE_REGISTER))},
            "secret_values_emitted": False,
            "note": "Validation covers supplied values only; secret presence is not credential verification or deployment approval."}


def parse_env_template(path: str | Path, *, require_private_mode: bool = False) -> dict[str, str]:
    """Parse simple KEY=VALUE lines; never interpolate or print values.

    When explicitly pointed at a private owner file, require a regular,
    non-symlink file owned by this UID and no group/other permission bits.
    CP02 does not invoke this against owner files.
    """
    file_path = Path(path)
    info = file_path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ValueError("configuration must be a regular non-symlink file")
    if require_private_mode and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ValueError("private configuration must be owned by current UID with mode 0600 or stricter")
    result: dict[str, str] = {}
    for number, raw in enumerate(file_path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise ValueError(f"line {number}: expected KEY=VALUE")
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key or key in result or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_" for c in key):
            raise ValueError(f"line {number}: invalid or duplicate configuration key")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\\\"'":
            value = value[1:-1]
        result[key] = value
    return result


def evaluate_qualification_gates(evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Fail-closed design gate for future staging; CP02 cannot satisfy it."""
    checks = {
        "independent_cp02_acceptance": evidence.get("independent_cp02_acceptance") is True,
        "source_identity_verified": evidence.get("source_identity_verified") is True,
        "runtime_qualification_accepted": evidence.get("runtime_qualification_accepted") is True,
        "configuration_validated": evidence.get("configuration_validated") is True,
        "security_review_accepted": evidence.get("security_review_accepted") is True,
        "local_only_profile": evidence.get("local_only_profile") is True,
        "staging_authorized": evidence.get("staging_authorized") is True,
        "owner_decisions_closed": evidence.get("owner_decisions_closed") is True,
        "full_approved_test_population": evidence.get("full_approved_test_population") is True,
    }
    missing = [key for key, passed in checks.items() if not passed]
    return {"state": "PASS" if not missing else "BLOCKED", "checks": checks,
            "missing_or_unapproved": missing,
            "staging_started": False,
            "note": "A passing design gate does not itself authorize an installation or service start."}


def evaluate_rollback_prerequisites(evidence: Mapping[str, Any]) -> dict[str, Any]:
    requirements = {
        "known_good_release_identity": evidence.get("known_good_release_identity") is True,
        "verified_quiescent_backup_or_disposable_target": evidence.get("verified_quiescent_backup_or_disposable_target") is True,
        "restore_tested_in_isolation": evidence.get("restore_tested_in_isolation") is True,
        "rollback_operator_and_authority": evidence.get("rollback_operator_and_authority") is True,
        "health_and_stop_checks_defined": evidence.get("health_and_stop_checks_defined") is True,
        "no_active_wal_file_copy": evidence.get("no_active_wal_file_copy") is True,
    }
    missing = [key for key, passed in requirements.items() if not passed]
    return {"state": "PASS" if not missing else "BLOCKED", "checks": requirements,
            "missing_or_unverified": missing, "rollback_executed": False}


def _read_os_release() -> dict[str, str] | None:
    """Parse scalar os-release fields as data; never source/evaluate the file."""
    try:
        parsed: dict[str, str] = {}
        for raw in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if "=" not in raw or raw.startswith("#"): continue
            key, value = raw.split("=", 1)
            if key not in {"ID", "VERSION_ID", "PRETTY_NAME"}: continue
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'": value = value[1:-1]
            parsed[key.lower()] = value
        return parsed or None
    except OSError:
        return None


def _available_ram_kib() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1])
    except (OSError, ValueError):
        return None
    return None


def _cgroup_limits() -> dict[str, Any]:
    """Read cgroup v2/v1 allocation limits without attempting to change them."""
    result: dict[str, Any] = {"memory_limit_bytes": None, "memory_current_bytes": None,
                              "cpu_quota_us": None, "cpu_period_us": None, "source": "unavailable"}
    try:
        entries = Path("/proc/self/cgroup").read_text(encoding="ascii").splitlines()
        unified = next((line.split(":", 2)[2].lstrip("/") for line in entries if line.startswith("0::")), None)
        if unified is not None:
            base = Path("/sys/fs/cgroup") / unified
            if not base.exists(): base = Path("/sys/fs/cgroup")
            def read_value(name: str) -> str | None:
                try: return (base / name).read_text(encoding="ascii").strip()
                except OSError: return None
            mem = read_value("memory.max"); current = read_value("memory.current")
            cpu = read_value("cpu.max")
            if mem and mem != "max": result["memory_limit_bytes"] = int(mem)
            if current and current.isdecimal(): result["memory_current_bytes"] = int(current)
            if cpu:
                quota, period = cpu.split()
                if quota != "max": result["cpu_quota_us"] = int(quota)
                result["cpu_period_us"] = int(period)
            if any(result[k] is not None for k in ("memory_limit_bytes", "cpu_quota_us")):
                result["source"] = "cgroup-v2"
                return result
        # cgroup v1 membership paths and standard controller mountpoints.
        for line in entries:
            _, controllers, rel = line.split(":", 2)
            rel = rel.lstrip("/")
            if "memory" in controllers.split(","):
                base = Path("/sys/fs/cgroup/memory") / rel
                try:
                    limit = int((base / "memory.limit_in_bytes").read_text().strip())
                    current = int((base / "memory.usage_in_bytes").read_text().strip())
                    if limit < (1 << 60): result["memory_limit_bytes"] = limit
                    result["memory_current_bytes"] = current
                    result["source"] = "cgroup-v1"
                except (OSError, ValueError): pass
            if "cpu" in controllers.split(","):
                base = Path("/sys/fs/cgroup/cpu") / rel
                try:
                    result["cpu_quota_us"] = int((base / "cpu.cfs_quota_us").read_text().strip())
                    result["cpu_period_us"] = int((base / "cpu.cfs_period_us").read_text().strip())
                    if result["cpu_quota_us"] < 0: result["cpu_quota_us"] = None
                    result["source"] = "cgroup-v1"
                except (OSError, ValueError): pass
    except (OSError, ValueError, StopIteration):
        pass
    return result


def _allocation_observations(*, affinity_count: int | None, host_ram_kib: int | None,
                             cgroup: Mapping[str, Any]) -> tuple[int | None, int | None]:
    cpu = affinity_count
    quota, period = cgroup.get("cpu_quota_us"), cgroup.get("cpu_period_us")
    if isinstance(quota, int) and quota >= 0 and isinstance(period, int) and period > 0:
        quota_slots = quota // period
        cpu = quota_slots if cpu is None else min(cpu, quota_slots)
    ram = host_ram_kib
    limit, current = cgroup.get("memory_limit_bytes"), cgroup.get("memory_current_bytes")
    if isinstance(limit, int) and isinstance(current, int):
        remaining = max(0, limit - current) // 1024
        ram = remaining if ram is None else min(ram, remaining)
    return cpu, ram


def collect_measurements(path: Path) -> dict[str, Any]:
    """Collect read-only host measurements at an existing directory."""
    if not path.exists() or not path.is_dir():
        raise ValueError("measurement path must be an existing directory")
    usage = shutil.disk_usage(path)
    try:
        statvfs = os.statvfs(path)
        inodes: int | None = statvfs.f_favail
    except (AttributeError, OSError):
        inodes = None
    affinity = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None
    host_ram = _available_ram_kib()
    cgroup = _cgroup_limits()
    cpu_slots, ram_kib = _allocation_observations(affinity_count=len(affinity) if affinity is not None else None,
                                                   host_ram_kib=host_ram, cgroup=cgroup)
    libc, libc_version = platform.libc_ver()
    return {
        "measured_path": str(path.resolve()),
        "python": {"version": platform.python_version(), "executable": sys.executable},
        "host": {"system": platform.system(), "machine": platform.machine(), "kernel_release": platform.release(),
                 "os_release": _read_os_release(), "libc": libc or None, "libc_version": libc_version or None,
                 "note": "OS metadata is observational only; no distribution-specific qualification is inferred."},
        "disk_free_bytes": usage.free,
        "free_inodes": inodes,
        "host_mem_available_kib": host_ram,
        "available_ram_kib": ram_kib,
        "cpu_affinity_slots": len(affinity) if affinity is not None else None,
        "effective_cpu_slots": cpu_slots,
        "cpu_affinity_ids": affinity,
        "cgroup_allocation": cgroup,
        "platform_gate": evaluate_platform(platform.system(), platform.machine(), libc or None, libc_version or None),
        "resource_gates": evaluate_resources({
            "c02_free_bytes": usage.free,
            "cpu_slots": cpu_slots,
            "available_ram_kib": ram_kib,
            "free_inodes": inodes,
            "c08_start_free_bytes": usage.free,
            # Per-wheel C08 free space is not measurable until future staging.
            "c08_wheel_free_bytes": None,
        }),
        "side_effects": {"package_install": False, "file_creation": False, "service_start": False,
                         "network_access": False},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=Path(__file__).resolve().parents[3],
                        help="existing directory whose free disk/inodes are measured")
    parser.add_argument("--config", type=Path,
                        help="explicit dotenv file to validate; values are never emitted")
    parser.add_argument("--profile", choices=sorted(CONFIG_PROFILES),
                        help="required explicit validation profile when --config is supplied")
    parser.add_argument("--verify-source-root", type=Path, help="checkout whose actual HEAD/tree/clean state will be inspected")
    parser.add_argument("--manifest", type=Path, help="artifact whose exact bytes are SHA-256 checked")
    parser.add_argument("--expected-source-commit")
    parser.add_argument("--expected-source-tree")
    parser.add_argument("--expected-manifest-sha256")
    parser.add_argument("--private-config", action="store_true",
                        help="also require current-UID ownership and mode 0600 or stricter")
    args = parser.parse_args(argv)
    if args.private_config and args.config is None:
        parser.error("--private-config requires --config")
    if args.config is not None and args.profile is None:
        parser.error("--config requires an explicit --profile")
    if args.profile is not None and args.config is None:
        parser.error("--profile requires --config")
    identity_args = [args.verify_source_root, args.manifest, args.expected_source_commit, args.expected_source_tree, args.expected_manifest_sha256]
    if any(value is not None for value in identity_args) and not all(value is not None for value in identity_args):
        parser.error("source verification requires --verify-source-root, --manifest, and all three expected identities")
    try:
        result = collect_measurements(args.path)
        config = None
        if args.config is not None:
            values = parse_env_template(args.config, require_private_mode=args.private_config)
            config = validate_configuration(values, profile=args.profile, checkout=Path(__file__).resolve().parents[3])
            result["configuration_validation"] = config
        source_identity = None
        if args.verify_source_root is not None:
            source_identity = inspect_git_artifact_identity(args.verify_source_root, args.manifest,
                args.expected_source_commit, args.expected_source_tree, args.expected_manifest_sha256)
            result["source_identity"] = source_identity
    except (OSError, ValueError) as exc:
        print(json.dumps({"state": "ERROR", "error": str(exc)}, indent=2))
        return 2
    result["state"] = aggregate_result_state(
        resource_state=result["resource_gates"]["state"],
        platform_state=result["platform_gate"]["state"],
        configuration_state=config["state"] if config is not None else None,
        source_identity_state=source_identity["state"] if source_identity is not None else None,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    # Host-floor failure is a report, not a request to alter the host.
    return 0 if result["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
