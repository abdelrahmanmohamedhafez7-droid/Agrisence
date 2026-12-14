#!/usr/bin/env python3
"""Read-only P8 CP02 host preflight and fail-closed staging gate helpers.

This module does not install packages, contact services, read secret stores, or
create files. Measurements and gate evaluation are intentionally separable for
focused synthetic tests.
"""
from __future__ import annotations

import argparse
import hashlib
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

# Evidence-linked register. Values marked UNKNOWN are deliberately not inferred.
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
P1_SOURCE_PREFIX = "P1 executable f2b79f4580686f2c9b71614b335bb06bd35d9e1f:"
_CONFIG_SOURCE = {
    "A3_ROOT": P1_SOURCE_PREFIX + "scripts/parallel/p1-runtime/cold_recovery.py",
    "A3_SERVER_BIND": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py",
    "A3_REQUIRE_APP_ATTEST": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py",
    "A3_DB_ASSIGNMENT_ROOT": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py",
    "A3_LANE_PROCESS_DIR": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py",
    "A3_RUN_ID": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py",
    "A3_POST_STATE_PATH": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_serve.py",
    "A3_TRIPWIRE_PATH": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_bootstrap.py",
    "A3_SERVER_ATTESTATION_PATH": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py",
    "A3_CONTROLLED_RESTART": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py",
    "AGRISENSE_DB_PATH": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py",
    "AGRISENCE_DB_PATH": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py",
    "AGRISENCE_WEATHER_PROVIDER": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:services/weather_config.py",
    "AGRISENCE_WEATHER_REGION": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:services/weather_config.py",
    "AGRISENCE_WEATHER_LATITUDE": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:services/weather_config.py",
    "AGRISENCE_WEATHER_LONGITUDE": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:services/weather_config.py",
    "AGRISENCE_WEATHER_TIMEOUT_S": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:services/weather_config.py",
    "AGRISENCE_WEATHER_FIXTURES": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:services/weather_config.py",
    "AGRISENCE_FARM_LOCATIONS": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:services/preplanting_service.py",
    "AGRISENSE_CORS_ORIGINS": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:api/app.py",
    "AGRISENSE_IRRIGATION_TZ": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:api/app.py",
    "AGRISENSE_TORCH_THREADS": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:agrisense/adapters.py",
    "AGRISENCE_TRUSTED_ADAPTER_TOKEN": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:api/app.py; agrisense/adapters.py",
    "A3_TRUSTED_ADAPTER_TOKEN": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py",
    "AGRISENCE_RUNTIME_ROOT": "P1 deployment record ad830a796473485dc0ca9c15db4dd8ba842e5fb4: runtime-root contract",
    "LD_LIBRARY_PATH": "P1 deployment record ad830a796473485dc0ca9c15db4dd8ba842e5fb4: runtime library search path",
    "YOLO_AUTOINSTALL": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_run.py",
    "CUDA_VISIBLE_DEVICES": "P1 cold_recovery.py environment and backend CP06 runtime records",
    "OMP_NUM_THREADS": "P1 cold_recovery.py environment and backend CP06 runtime records",
    "OPENBLAS_NUM_THREADS": "P1 cold_recovery.py environment and backend CP06 runtime records",
    "TF_NUM_INTRAOP_THREADS": "P1 cold_recovery.py environment and backend CP06 runtime records",
    "TF_NUM_INTEROP_THREADS": "P1 cold_recovery.py environment and backend CP06 runtime records",
    "TF_CPP_MIN_LOG_LEVEL": "P1 cold_recovery.py environment and backend CP06 runtime records",
    "F04_MOSQUITTO": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:tests/f04_broker_support.py",
    "F04_PLUGIN_DIR": "backend source 3649cc69e16ecd49d80ca08a0bf806738a1f888f:tests/conftest.py",
    "OPENSSL_CONF": P1_SOURCE_PREFIX + "scripts/f02_b3_2_runtime/parallel_a3/a3_run.py",
}
_DEFAULTS = {
    "A3_SERVER_BIND": "127.0.0.1", "A3_REQUIRE_APP_ATTEST": "1",
    "AGRISENCE_WEATHER_PROVIDER": "none", "AGRISENCE_WEATHER_TIMEOUT_S": "10",
    "AGRISENSE_TORCH_THREADS": "2", "AGRISENSE_DB_PATH": "backend default under api/app.py; unsafe for guarded A3",
    "AGRISENSE_IRRIGATION_TZ": "unset/empty means system default", "AGRISENCE_FARM_LOCATIONS": "config/farm_locations.json",
    "A3_CONTROLLED_RESTART": "wrapper-generated only", "AGRISENCE_DB_PATH": "must be absent",
}
# Inputs for which the allowed spelling exists but P8 cannot establish trust from
# syntax alone. Complete profiles reject these when supplied.
_UNVERIFIED_COMPLETE_KEYS = {
    "AGRISENCE_RUNTIME_ROOT", "LD_LIBRARY_PATH", "AGRISENCE_TRUSTED_ADAPTER_TOKEN",
    "A3_TRUSTED_ADAPTER_TOKEN", "F04_MOSQUITTO", "F04_PLUGIN_DIR", "OPENSSL_CONF",
}
_SECRET_REDACTED_MARKERS = ("<", ">", "change_me", "changeme", "replace_me", "todo", "placeholder", "your_", "example_")
_LOCAL_REQUIRED = {"A3_SERVER_BIND", "A3_REQUIRE_APP_ATTEST", "AGRISENCE_WEATHER_PROVIDER", "YOLO_AUTOINSTALL"}
_FUTURE_REQUIRED = _LOCAL_REQUIRED | {"A3_DB_ASSIGNMENT_ROOT", "A3_LANE_PROCESS_DIR", "A3_RUN_ID", "A3_POST_STATE_PATH", "A3_TRIPWIRE_PATH", "A3_SERVER_ATTESTATION_PATH", "AGRISENSE_DB_PATH"}
CONFIG_PROFILES = {
    "documentation-template": {"kind": "template", "required": set(), "fixed": {}},
    "partial-syntax": {"kind": "partial", "required": set(), "fixed": {}},
    "local-preparation": {"kind": "complete", "required": _LOCAL_REQUIRED,
                          "fixed": {"A3_SERVER_BIND": "127.0.0.1", "A3_REQUIRE_APP_ATTEST": "1", "AGRISENCE_WEATHER_PROVIDER": "none", "YOLO_AUTOINSTALL": "False"}},
    "future-staging": {"kind": "complete", "required": _FUTURE_REQUIRED,
                        "fixed": {"A3_SERVER_BIND": "127.0.0.1", "A3_REQUIRE_APP_ATTEST": "1", "AGRISENCE_WEATHER_PROVIDER": "none", "YOLO_AUTOINSTALL": "False"}},
}

def _register_row(key: str) -> dict[str, Any]:
    if key in SECRET_KEYS:
        rule = "Secret is never read from a store or emitted; this preflight cannot verify issuance, strength, custody, rotation, or authorization."
        failure = "complete profiles reject this unverified security-critical value"
    elif key == "AGRISENSE_IRRIGATION_TZ":
        rule = "Optional IANA timezone; validated with zoneinfo and unavailable timezone database fails closed."
        failure = "invalid zone fails; missing zone database is UNAVAILABLE"
    elif key == "LD_LIBRARY_PATH":
        rule = "Runtime-specific trusted roots are not derivable from syntax; arbitrary paths are not accepted in complete profiles."
        failure = "complete profiles reject when supplied; template/partial report non-complete"
    elif key in {"F04_MOSQUITTO", "F04_PLUGIN_DIR", "OPENSSL_CONF", "AGRISENCE_RUNTIME_ROOT"}:
        rule = "External runtime/transport path trust is not established by this preparation tool."
        failure = "complete profiles reject when supplied; template/partial report non-complete"
    elif key == "A3_RUN_ID":
        rule = "ASCII identifier 1-64 chars [A-Za-z0-9][A-Za-z0-9_-]*; no separators/traversal."
        failure = "invalid identifier fails"
    elif key == "TF_CPP_MIN_LOG_LEVEL":
        rule = "Decimal level 0, 1, 2, or 3."
        failure = "out-of-domain value fails"
    elif key in {"AGRISENCE_WEATHER_LATITUDE", "AGRISENCE_WEATHER_LONGITUDE", "AGRISENCE_WEATHER_TIMEOUT_S", "AGRISENSE_TORCH_THREADS"}:
        rule = "Source-backed type/range validation (weather coordinate pair/ranges, timeout 0.1-120; Torch threads 1-64)."
        failure = "malformed/out-of-range value fails"
    else:
        rule = "Exact source reference recorded; only explicit source-backed constraints are enforced; otherwise UNKNOWN and rejected if security-critical."
        failure = "profile-required missing value or invalid syntax fails; unknown semantics are not promoted to verified"
    return {"source": _CONFIG_SOURCE.get(key, "UNKNOWN_SOURCE_REFERENCE"),
            "actual_default_or_unknown": _DEFAULTS.get(key, "UNKNOWN_NOT_ESTABLISHED"),
            "profiles": {name: ("required" if key in profile["required"] else "optional-if-source-validated") for name, profile in CONFIG_PROFILES.items()},
            "validation_rule": rule, "failure_behavior": failure}

CONFIGURATION_REGISTER = {key: _register_row(key) for key in sorted(ALLOWED_CONFIG_KEYS)}
CONFIG_SOURCE_REGISTER = CONFIGURATION_REGISTER


def _state(ok: bool | None) -> str:
    return "PASS" if ok is True else "FAIL" if ok is False else "UNAVAILABLE"


def aggregate_result_state(*, resource_state: str, platform_state: str,
                           configuration_state: str | None = None,
                           source_identity_state: str | None = None,
                           allocation_state: str | None = None,
                           runtime_state: str | None = None,
                           distribution_state: str | None = None,
                           manifest_state: str | None = None) -> str:
    """Hard failure > incomplete configuration > unavailable > pass; omission is never PASS."""
    hard = {"FAIL"}
    if any(state in hard for state in (resource_state, platform_state, source_identity_state, allocation_state, runtime_state, distribution_state, manifest_state)):
        return "FAIL"
    if configuration_state == "FAIL":
        return "CONFIGURATION_FAIL"
    if configuration_state not in (None, "PASS"):
        return "CONFIGURATION_INCOMPLETE"
    if any(state == "UNAVAILABLE" for state in (resource_state, platform_state, source_identity_state, allocation_state, runtime_state, distribution_state, manifest_state)):
        return "UNAVAILABLE"
    if resource_state == "PASS" and platform_state == "PASS" and configuration_state == "PASS" and source_identity_state == "PASS" and allocation_state == "PASS" and runtime_state == "PASS" and distribution_state == "PASS" and manifest_state == "PASS":
        return "PASS"
    return "UNAVAILABLE"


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


def inspect_git_artifact_identity(checkout: str | Path, artifact: str | Path,
                                  expected_commit: str, expected_tree: str,
                                  expected_sha256: str, expected_bytes: int) -> dict[str, Any]:
    """Verify a clean checkout and exact tracked regular artifact under its root."""
    safe_fail = {"state": "FAIL", "git_identity_verified": False, "git_worktree_clean": False,
                 "artifact_identity_verified": False, "artifact_tracked": False,
                 "artifact_contained": False, "artifact_regular": False,
                 "artifact_size_match": False, "artifact_sha256_match": False,
                 "error_codes": ["source_or_artifact_identity_rejected"]}
    if (not isinstance(expected_commit, str) or not re.fullmatch(r"[0-9a-f]{40}", expected_commit)
            or not isinstance(expected_tree, str) or not re.fullmatch(r"[0-9a-f]{40}", expected_tree)
            or not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256)
            or type(expected_bytes) is not int or expected_bytes <= 0):
        return safe_fail
    root = Path(checkout)
    try:
        if root.is_symlink(): return safe_fail
        root_real = root.resolve(strict=True)
        top = subprocess.run(["git", "-C", str(root_real), "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        if Path(top).resolve(strict=True) != root_real: return safe_fail
        commit = subprocess.run(["git", "-C", str(root_real), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        tree = subprocess.run(["git", "-C", str(root_real), "rev-parse", "HEAD^{tree}"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
        status = subprocess.run(["git", "-C", str(root_real), "status", "--porcelain", "--untracked-files=all"], check=True, capture_output=True, text=True, timeout=10).stdout
        raw_artifact = Path(artifact)
        if "\\" in str(artifact) or "\x00" in str(artifact): return safe_fail
        if raw_artifact.is_absolute():
            lexical = raw_artifact
            rel = lexical.relative_to(root_real)
        else:
            if any(part in {".", ".."} for part in str(artifact).split("/")):
                return safe_fail
            rel = raw_artifact
            lexical = root_real / rel
        current = root_real
        for part in rel.parts:
            if part in {"", ".", ".."}: return safe_fail
            current = current / part
            info = current.lstat()
            if stat.S_ISLNK(info.st_mode): return safe_fail
        artifact_real = lexical.resolve(strict=True)
        artifact_real.relative_to(root_real)
        info = artifact_real.lstat()
        if not stat.S_ISREG(info.st_mode): return safe_fail
        relative = artifact_real.relative_to(root_real).as_posix()
        index_row = subprocess.run(["git", "-C", str(root_real), "ls-files", "--stage", "-z", "--", relative], check=True, capture_output=True).stdout
        tracked_rows = [row for row in index_row.split(b"\0") if row]
        if len(tracked_rows) != 1: return safe_fail
        index_meta = tracked_rows[0].split(b"\t", 1)[0].decode("ascii").split()
        if len(index_meta) != 3 or index_meta[0] not in {"100644", "100755"}:
            return safe_fail
        blob_record = subprocess.run(["git", "-C", str(root_real), "ls-tree", "-z", "HEAD", "--", relative], check=True, capture_output=True).stdout
        blob_rows = [row for row in blob_record.split(b"\0") if row]
        if len(blob_rows) != 1: return safe_fail
        git_meta, git_path = blob_rows[0].split(b"\t", 1)
        mode, object_type, blob_id = git_meta.decode("ascii").split()
        if object_type != "blob" or mode != index_meta[0] or git_path.decode("utf-8") != relative:
            return safe_fail
        payload = artifact_real.read_bytes()
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError, IndexError):
        return safe_fail
    import hashlib
    digest = hashlib.sha256(payload).hexdigest()
    clean = not status.strip()
    commit_match = commit == expected_commit
    tree_match = tree == expected_tree
    size_match = len(payload) == expected_bytes
    hash_match = digest == expected_sha256
    tracked = True
    contained = True
    regular = True
    artifact_ok = tracked and contained and regular and size_match and hash_match
    git_ok = clean and commit_match and tree_match
    ok = artifact_ok and git_ok
    errors = []
    if not clean: errors.append("dirty_worktree")
    if not commit_match: errors.append("commit_mismatch")
    if not tree_match: errors.append("tree_mismatch")
    if not size_match: errors.append("artifact_length_mismatch")
    if not hash_match: errors.append("artifact_sha256_mismatch")
    return {"state": "PASS" if ok else "FAIL", "git_identity_verified": git_ok,
            "git_worktree_clean": clean, "commit_match": commit_match, "tree_match": tree_match,
            "artifact_identity_verified": artifact_ok, "artifact_tracked": tracked,
            "artifact_contained": contained, "artifact_regular": regular,
            "artifact_size_match": size_match, "artifact_sha256_match": hash_match,
            "observed_commit": commit, "observed_tree": tree,
            "observed_artifact_bytes": len(payload), "observed_artifact_sha256": digest,
            "expected_commit": expected_commit, "expected_tree": expected_tree,
            "expected_artifact_bytes": expected_bytes, "expected_artifact_sha256": expected_sha256,
            "error_codes": errors,
            "note": "Exact tracked file, checkout containment, length/hash and clean Git object identity verified; not a remote-ref authentication."}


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


_SUPPORTED_COMPLETE_KEYS = _LOCAL_REQUIRED | _FUTURE_REQUIRED | {
    "A3_DB_ASSIGNMENT_ROOT", "A3_LANE_PROCESS_DIR", "AGRISENSE_DB_PATH",
    "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS", "TF_NUM_INTEROP_THREADS",
    "TF_CPP_MIN_LOG_LEVEL", "AGRISENSE_TORCH_THREADS", "AGRISENSE_IRRIGATION_TZ",
    "AGRISENCE_WEATHER_TIMEOUT_S", "AGRISENCE_WEATHER_LATITUDE", "AGRISENCE_WEATHER_LONGITUDE",
    "AGRISENSE_CORS_ORIGINS", "AGRISENCE_DB_PATH", "CUDA_VISIBLE_DEVICES", "A3_ROOT",
}

def _is_placeholder(value: str) -> bool:
    low = value.strip().lower()
    return bool(low) and any(marker in low for marker in _SECRET_REDACTED_MARKERS)


def _canonical_absolute_path(value: str) -> bool:
    path = Path(value)
    components = value.split("/")[1:] if value.startswith("/") else []
    return path.is_absolute() and str(path) == value and not any(part in {".", "..", ""} for part in components)


def _timezone_validation(value: str) -> str:
    """Return PASS/FAIL/UNAVAILABLE; UTC probe distinguishes invalid key from missing tzdata."""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, OSError):
        return "UNAVAILABLE"
    try:
        ZoneInfo(value)
        return "PASS"
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return "FAIL"


def _safe_path_stat(value: str, *, expected: str) -> bool:
    """Non-following metadata check; never opens or creates the referenced file."""
    try:
        info = Path(value).lstat()
    except OSError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return False
    if expected == "directory":
        return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not (info.st_mode & 0o077)
    if expected == "executable":
        return stat.S_ISREG(info.st_mode) and bool(info.st_mode & 0o111)
    if expected == "regular":
        return stat.S_ISREG(info.st_mode)
    return False


def validate_configuration(values: Mapping[str, Any] | Any, *, profile: str, checkout: str | Path | None = None) -> dict[str, Any]:
    """Validate one explicitly named mode without echoing caller keys or values.

    Template and partial modes are intentionally non-complete. Complete profiles
    reject all security-critical values whose trust cannot be established here.
    """
    safe_profile = profile if isinstance(profile, str) and profile in CONFIG_PROFILES else None
    if not isinstance(values, Mapping):
        return {"state": "FAIL", "profile": safe_profile, "error_codes": ["configuration_mapping_required"],
                "invalid_entry_count": 1, "complete": False, "secret_values_emitted": False,
                "note": "Input must be a mapping; no key or value was emitted."}
    try:
        data = dict(values)
    except Exception:
        return {"state": "FAIL", "profile": safe_profile, "error_codes": ["configuration_mapping_unreadable"],
                "invalid_entry_count": 1, "complete": False, "secret_values_emitted": False}
    if safe_profile is None:
        return {"state": "FAIL", "profile": None, "error_codes": ["unknown_configuration_profile"],
                "invalid_entry_count": 1, "complete": False, "secret_values_emitted": False}

    spec = CONFIG_PROFILES[safe_profile]
    error_codes: set[str] = set()
    invalid_count = 0
    known_keys = set(data) & ALLOWED_CONFIG_KEYS
    unknown_count = sum(1 for key in data if not isinstance(key, str) or key not in ALLOWED_CONFIG_KEYS)
    if unknown_count:
        error_codes.add("unknown_or_nontext_configuration_key")
        invalid_count += unknown_count
    if safe_profile in {"local-preparation", "future-staging"}:
        missing_count = len(spec["required"] - set(data))
        if missing_count:
            error_codes.add("required_configuration_missing")
            invalid_count += missing_count

    for key, value in data.items():
        if not isinstance(key, str) or key not in ALLOWED_CONFIG_KEYS:
            continue
        if not isinstance(value, str):
            error_codes.add("configuration_value_not_text")
            invalid_count += 1
            continue
        if (not value and key not in {"AGRISENSE_CORS_ORIGINS", "AGRISENSE_IRRIGATION_TZ"}) or value != value.strip():
            error_codes.add("empty_or_whitespace_value")
            invalid_count += 1
        if re.search(r"\$\{|\$[A-Za-z_(]|`|[;&|]|\x00|\r|\n", value):
            error_codes.add("shell_or_control_syntax_rejected")
            invalid_count += 1
        if spec["kind"] == "complete" and _is_placeholder(value):
            error_codes.add("unresolved_placeholder")
            invalid_count += 1
        if key in SECRET_KEYS and spec["kind"] == "complete":
            error_codes.add("secret_not_credential_verified")
            invalid_count += 1
        if key in _UNVERIFIED_COMPLETE_KEYS and spec["kind"] == "complete":
            error_codes.add("security_critical_value_unverified")
            invalid_count += 1

    if spec["kind"] == "complete":
        for key, expected in spec["fixed"].items():
            if data.get(key) != expected:
                error_codes.add("source_backed_fixed_value_mismatch")
                invalid_count += 1
        unsupported = known_keys - (_SUPPORTED_COMPLETE_KEYS | _UNVERIFIED_COMPLETE_KEYS)
        if unsupported:
            error_codes.add("key_semantics_not_established_for_complete_profile")
            invalid_count += len(unsupported)

        for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TF_NUM_INTRAOP_THREADS", "TF_NUM_INTEROP_THREADS"):
            if key in data and isinstance(data[key], str):
                numeric = data[key]
                if not numeric.isdecimal() or len(numeric) > 18 or int(numeric) < 1:
                    error_codes.add("positive_thread_count_required")
                    invalid_count += 1
        if "TF_CPP_MIN_LOG_LEVEL" in data and (not isinstance(data["TF_CPP_MIN_LOG_LEVEL"], str) or data["TF_CPP_MIN_LOG_LEVEL"] not in {"0", "1", "2", "3"}):
            error_codes.add("tensorflow_log_level_invalid")
            invalid_count += 1
        if "AGRISENSE_TORCH_THREADS" in data and isinstance(data["AGRISENSE_TORCH_THREADS"], str):
            v = data["AGRISENSE_TORCH_THREADS"]
            if not v.isdecimal() or len(v) > 2 or not 1 <= int(v) <= 64:
                error_codes.add("torch_thread_count_out_of_range")
                invalid_count += 1
        if "AGRISENCE_WEATHER_TIMEOUT_S" in data:
            try:
                timeout = float(data["AGRISENCE_WEATHER_TIMEOUT_S"])
                if not 0.1 <= timeout <= 120.0: raise ValueError
            except (ValueError, TypeError):
                error_codes.add("weather_timeout_out_of_range")
                invalid_count += 1
        coords = {"AGRISENCE_WEATHER_LATITUDE", "AGRISENCE_WEATHER_LONGITUDE"}
        if len(coords & set(data)) == 1:
            error_codes.add("weather_coordinates_must_be_paired")
            invalid_count += 1
        for key, low, high, code in (("AGRISENCE_WEATHER_LATITUDE", -90, 90, "latitude_invalid"), ("AGRISENCE_WEATHER_LONGITUDE", -180, 180, "longitude_invalid")):
            if key in data:
                try:
                    if not low <= float(data[key]) <= high: raise ValueError
                except (ValueError, TypeError):
                    error_codes.add(code)
                    invalid_count += 1
        if "AGRISENSE_IRRIGATION_TZ" in data and isinstance(data["AGRISENSE_IRRIGATION_TZ"], str) and data["AGRISENSE_IRRIGATION_TZ"]:
            tz_state = _timezone_validation(data["AGRISENSE_IRRIGATION_TZ"])
            if tz_state != "PASS":
                error_codes.add("timezone_invalid" if tz_state == "FAIL" else "timezone_database_unavailable")
                invalid_count += 1
        if data.get("AGRISENSE_CORS_ORIGINS"):
            error_codes.add("cors_requires_separate_approval")
            invalid_count += 1
        if data.get("AGRISENCE_DB_PATH"):
            error_codes.add("forbidden_database_alias_present")
            invalid_count += 1
        if "A3_RUN_ID" in data and (not isinstance(data["A3_RUN_ID"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", data["A3_RUN_ID"])):
            error_codes.add("run_identifier_invalid")
            invalid_count += 1
        path_keys = ("A3_ROOT", "A3_DB_ASSIGNMENT_ROOT", "A3_LANE_PROCESS_DIR", "A3_POST_STATE_PATH", "A3_TRIPWIRE_PATH", "A3_SERVER_ATTESTATION_PATH", "F04_MOSQUITTO", "F04_PLUGIN_DIR", "OPENSSL_CONF")
        for key in path_keys:
            if key in data and isinstance(data[key], str) and not _canonical_absolute_path(data[key]):
                error_codes.add("authoritative_path_not_canonical_absolute")
                invalid_count += 1
        if safe_profile == "future-staging" and "A3_ROOT" in data and isinstance(data["A3_ROOT"], str) and not _safe_path_stat(data["A3_ROOT"], expected="directory"):
            error_codes.add("a3_runtime_root_untrusted_or_missing")
            invalid_count += 1
        root_raw, lane_raw = data.get("A3_DB_ASSIGNMENT_ROOT"), data.get("A3_LANE_PROCESS_DIR")
        if root_raw is not None and lane_raw is not None:
            if not isinstance(root_raw, str) or not isinstance(lane_raw, str) or Path(lane_raw).parent != Path(root_raw):
                error_codes.add("a3_assignment_not_direct_child")
                invalid_count += 1
            elif safe_profile == "future-staging":
                if not _safe_path_stat(root_raw, expected="directory") or not _safe_path_stat(lane_raw, expected="directory"):
                    error_codes.add("a3_assignment_directory_untrusted_or_missing")
                    invalid_count += 1
                if checkout is not None:
                    for candidate in (Path(root_raw), Path(lane_raw)):
                        try:
                            candidate.resolve(strict=False).relative_to(Path(checkout).resolve())
                        except ValueError:
                            continue
                        else:
                            error_codes.add("a3_assignment_inside_checkout")
                            invalid_count += 1
        if "AGRISENSE_DB_PATH" in data:
            db = data["AGRISENSE_DB_PATH"]
            if not isinstance(db, str) or not _canonical_absolute_path(db):
                error_codes.add("database_path_not_canonical_absolute")
                invalid_count += 1
            elif safe_profile == "future-staging" and (root_raw is None or lane_raw is None or Path(db).parent != Path(lane_raw)):
                error_codes.add("database_path_not_bound_to_assignment")
                invalid_count += 1
            elif root_raw is not None and lane_raw is not None and Path(db).parent != Path(lane_raw):
                error_codes.add("database_path_not_bound_to_assignment")
                invalid_count += 1
            else:
                resolved = Path(db)
                if checkout is not None:
                    try:
                        resolved.resolve(strict=False).relative_to(Path(checkout).resolve())
                    except ValueError:
                        pass
                    else:
                        error_codes.add("database_path_inside_checkout")
                        invalid_count += 1
                database_targets = [resolved, *(Path(str(resolved) + suffix) for suffix in ("-wal", "-shm", "-journal"))]
                if any(target.exists() or target.is_symlink() for target in database_targets):
                    error_codes.add("database_or_sidecar_already_exists")
                    invalid_count += 1
        if "A3_CONTROLLED_RESTART" in data:
            error_codes.add("wrapper_owned_restart_flag_rejected")
            invalid_count += 1

    if error_codes:
        state = "FAIL"
    elif spec["kind"] == "template":
        state = "TEMPLATE_ONLY"
    elif spec["kind"] == "partial":
        state = "PARTIAL_ONLY"
    else:
        state = "PASS"
    result = {"state": state, "profile": safe_profile, "complete": spec["kind"] == "complete" and state == "PASS",
              "required_key_count": len(spec["required"]), "supplied_known_key_count": len(known_keys),
              "invalid_entry_count": invalid_count, "error_codes": sorted(error_codes),
              "secret_values_emitted": False, "deployment_authorized": False,
              "register_version": "configuration-register-2026-12-r2",
              "note": "Template/partial inspection is non-complete. Input names and values are never echoed. A passing complete profile is not staging authorization."}
    if state != "PASS": result["complete"] = False
    return result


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


def _parse_cgroup_mountinfo() -> tuple[Path, Path] | None:
    try:
        for line in Path("/proc/self/mountinfo").read_text(encoding="ascii").splitlines():
            left, sep, right = line.partition(" - ")
            if not sep:
                continue
            fields = left.split()
            fs = right.split()
            if fs and fs[0] == "cgroup2" and len(fields) > 4:
                unescape = lambda value: re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), value)
                return Path(unescape(fields[3])), Path(unescape(fields[4]))
    except OSError:
        return None
    return None


def _cgroup_limits() -> dict[str, Any]:
    """Read finite/unlimited/unknown cgroup constraints across visible ancestors."""
    base = {"source": "unavailable", "hierarchy_complete": False,
            "cpu_state": "unknown", "memory_state": "unknown",
            "cpu_quota_us": None, "cpu_period_us": None,
            "memory_limit_bytes": None, "memory_current_bytes": None,
            "effective_memory_available_bytes": None, "ancestors": [], "error_codes": []}
    try:
        membership = Path("/proc/self/cgroup").read_text(encoding="ascii").splitlines()
        unified = next((line.split(":", 2)[2] for line in membership if line.startswith("0::")), None)
        if unified is None:
            base["source"] = "cgroup-v1-or-unavailable"
            base["error_codes"] = ["hierarchical_cgroup_v2_not_available"]
            return base
        mount = _parse_cgroup_mountinfo()
        if mount is None:
            base["error_codes"] = ["cgroup2_mount_not_resolved"]
            return base
        mount_root, mount_point = mount
        member = Path(unified)
        try:
            relative = member.relative_to(mount_root)
        except ValueError:
            base["source"] = "cgroup-v2"
            base["error_codes"] = ["membership_outside_visible_mount_root"]
            return base
        leaf = mount_point / relative
        if not leaf.is_dir():
            base["source"] = "cgroup-v2"
            base["error_codes"] = ["membership_directory_unreadable"]
            return base
        chain = [leaf]
        cursor = leaf
        while cursor != mount_point:
            if mount_point not in cursor.parents:
                base["source"] = "cgroup-v2"
                base["error_codes"] = ["hierarchy_escaped_mount"]
                return base
            cursor = cursor.parent
            chain.append(cursor)
        cpu_fractions: list[tuple[int, int]] = []
        memory_remaining: list[int] = []
        cpu_malformed = False
        memory_malformed = False
        cpu_unknown = False
        memory_unknown = False
        for directory in chain:
            row = {"path_depth": len(directory.relative_to(mount_point).parts)}
            try:
                raw_cpu = (directory / "cpu.max").read_text(encoding="ascii").strip()
                parts = raw_cpu.split()
                if len(parts) != 2:
                    raise ValueError
                quota_text, period_text = parts
                period = int(period_text)
                if period <= 0:
                    raise ValueError
                if quota_text == "max":
                    row["cpu_limit"] = "unlimited"
                else:
                    quota = int(quota_text)
                    if quota <= 0:
                        raise ValueError
                    cpu_fractions.append((quota, period))
                    row["cpu_limit"] = {"quota_us": quota, "period_us": period}
            except FileNotFoundError:
                cpu_unknown = True
                row["cpu_limit"] = "unknown"
            except (OSError, UnicodeError, ValueError):
                cpu_malformed = True
                row["cpu_limit"] = "malformed"
            try:
                raw_memory = (directory / "memory.max").read_text(encoding="ascii").strip()
                if raw_memory == "max":
                    row["memory_limit"] = "unlimited"
                else:
                    limit = int(raw_memory)
                    if limit <= 0:
                        raise ValueError
                    raw_current = (directory / "memory.current").read_text(encoding="ascii").strip()
                    current = int(raw_current)
                    if current < 0 or current > limit:
                        raise ValueError
                    memory_remaining.append(limit - current)
                    row["memory_limit"] = {"limit_bytes": limit, "current_bytes": current}
            except FileNotFoundError:
                memory_unknown = True
                row["memory_limit"] = "unknown"
            except (OSError, UnicodeError, ValueError):
                memory_malformed = True
                row["memory_limit"] = "malformed"
            base["ancestors"].append(row)
        base["source"] = "cgroup-v2"
        base["hierarchy_complete"] = not (cpu_unknown or memory_unknown or cpu_malformed or memory_malformed)
        if cpu_malformed:
            base["cpu_state"] = "malformed"
            base["error_codes"].append("cpu_limit_malformed")
        elif cpu_unknown:
            base["cpu_state"] = "unknown"
            base["error_codes"].append("cpu_limit_incomplete")
        elif cpu_fractions:
            quota, period = min(cpu_fractions, key=lambda pair: pair[0] / pair[1])
            base.update(cpu_state="limited", cpu_quota_us=quota, cpu_period_us=period)
        else:
            base["cpu_state"] = "unlimited"
        if memory_malformed:
            base["memory_state"] = "malformed"
            base["error_codes"].append("memory_limit_or_usage_malformed")
        elif memory_unknown:
            base["memory_state"] = "unknown"
            base["error_codes"].append("memory_limit_incomplete")
        elif memory_remaining:
            remaining = min(memory_remaining)
            base["memory_state"] = "limited"
            base["effective_memory_available_bytes"] = remaining
        else:
            base["memory_state"] = "unlimited"
        return base
    except (OSError, UnicodeError, ValueError, StopIteration):
        base["error_codes"] = ["cgroup_measurement_failed"]
        return base


def _legacy_constraint_state(cgroup: Mapping[str, Any], kind: str) -> str:
    explicit = cgroup.get(f"{kind}_state")
    if explicit in {"limited", "unlimited", "unknown", "malformed"}:
        return explicit
    if cgroup.get("source") in {None, "unavailable", "cgroup-v1-or-unavailable"}:
        if kind == "cpu" and isinstance(cgroup.get("cpu_quota_us"), int) and isinstance(cgroup.get("cpu_period_us"), int): return "limited"
        if kind == "memory" and isinstance(cgroup.get("memory_limit_bytes"), int) and isinstance(cgroup.get("memory_current_bytes"), int): return "limited"
        return "unknown"
    if kind == "cpu" and cgroup.get("cpu_quota_us") is None:
        return "unknown"
    if kind == "memory" and cgroup.get("memory_limit_bytes") is None:
        return "unknown"
    if kind == "memory" and cgroup.get("memory_current_bytes") is None:
        return "unknown"
    return "limited"


def _allocation_observations(*, affinity_count: int | None, host_ram_kib: int | None,
                             cgroup: Mapping[str, Any]) -> tuple[int | None, int | None]:
    """Bound host observations; unknown constraints never inherit host readiness."""
    cpu_state = _legacy_constraint_state(cgroup, "cpu")
    memory_state = _legacy_constraint_state(cgroup, "memory")
    cpu: int | None = None
    if cpu_state == "unlimited":
        cpu = affinity_count if isinstance(affinity_count, int) and not isinstance(affinity_count, bool) and affinity_count >= 0 else None
    elif cpu_state == "limited":
        quota, period = cgroup.get("cpu_quota_us"), cgroup.get("cpu_period_us")
        if (isinstance(quota, int) and not isinstance(quota, bool) and quota > 0
                and isinstance(period, int) and not isinstance(period, bool) and period > 0):
            quota_slots = quota // period
            cpu = min(affinity_count, quota_slots) if isinstance(affinity_count, int) and affinity_count >= 0 else quota_slots
    ram: int | None = None
    if memory_state == "unlimited":
        ram = host_ram_kib if isinstance(host_ram_kib, int) and not isinstance(host_ram_kib, bool) and host_ram_kib >= 0 else None
    elif memory_state == "limited":
        limit = cgroup.get("memory_limit_bytes")
        current = cgroup.get("memory_current_bytes")
        if cgroup.get("effective_memory_available_bytes") is not None:
            remaining = cgroup.get("effective_memory_available_bytes")
        elif isinstance(limit, int) and isinstance(current, int):
            remaining = limit - current
        else:
            remaining = None
        if isinstance(remaining, int) and not isinstance(remaining, bool) and remaining >= 0:
            remaining_kib = remaining // 1024
            ram = min(host_ram_kib, remaining_kib) if isinstance(host_ram_kib, int) and host_ram_kib >= 0 else remaining_kib
    return cpu, ram


def _allocation_state(cgroup: Mapping[str, Any]) -> str:
    states = [_legacy_constraint_state(cgroup, "cpu"), _legacy_constraint_state(cgroup, "memory")]
    if "malformed" in states:
        return "FAIL"
    quota, period = cgroup.get("cpu_quota_us"), cgroup.get("cpu_period_us")
    if quota is not None and (type(quota) is not int or quota <= 0): return "FAIL"
    if period is not None and (type(period) is not int or period <= 0): return "FAIL"
    limit, current = cgroup.get("memory_limit_bytes"), cgroup.get("memory_current_bytes")
    if limit is not None and (type(limit) is not int or limit <= 0): return "FAIL"
    if current is not None and (type(current) is not int or current < 0): return "FAIL"
    if limit is not None and current is not None and current > limit: return "FAIL"
    if "unknown" in states: return "UNAVAILABLE"
    return "PASS"


P1_REQUIRED_EXECUTABLES = ("gcc", "cc", "make", "git", "tar", "curl", "perl", "readelf", "ldd", "bash", "dpkg-query", "python3.11")
P1_REQUIRED_ABI_PACKAGES = {"libffi8": "3.4.4-", "liblzma5": "5.4.1-"}
P1_REQUIRED_SHARED_LIBRARIES = ("libffi.so.8", "liblzma.so.5", "libX11.so.6", "libXext.so.6")
P1_SQLITE_SOURCE_ID = "2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3"


def collect_runtime_observations() -> dict[str, Any]:
    """Observe stdlib runtime identities and P1 C02 executable availability only."""
    interpreter_path = Path(sys.executable)
    interpreter = {"path": sys.executable, "version": platform.python_version(),
                   "available": interpreter_path.is_file() and os.access(interpreter_path, os.X_OK)}
    sqlite = {"available": False, "version": None, "source_id": None}
    openssl = {"available": False, "version": None, "version_info": None}
    zlib_runtime = {"available": False, "compile_version": None, "runtime_version": None}
    try:
        import sqlite3
        conn = sqlite3.connect(":memory:")
        version, source_id = conn.execute("SELECT sqlite_version(), sqlite_source_id()").fetchone()
        conn.close()
        sqlite = {"available": True, "version": version, "source_id": source_id}
    except Exception:
        sqlite["error_code"] = "sqlite_runtime_unavailable"
    try:
        import ssl
        openssl = {"available": True, "version": ssl.OPENSSL_VERSION,
                   "version_info": list(ssl.OPENSSL_VERSION_INFO)}
    except Exception:
        openssl["error_code"] = "openssl_runtime_unavailable"
    try:
        import zlib
        zlib_runtime = {"available": True, "compile_version": zlib.ZLIB_VERSION,
                        "runtime_version": zlib.ZLIB_RUNTIME_VERSION}
    except Exception:
        zlib_runtime["error_code"] = "zlib_runtime_unavailable"
    executables: dict[str, Any] = {}
    for name in P1_REQUIRED_EXECUTABLES:
        found = shutil.which(name)
        resolved = str(Path(found).resolve()) if found else None
        valid = bool(found and Path(resolved).is_file() and os.access(resolved, os.X_OK))
        executables[name] = {"available": valid, "path": resolved if valid else None}
    missing = sorted(name for name, row in executables.items() if not row["available"])
    identity_available = interpreter["available"] and sqlite["available"] and openssl["available"] and zlib_runtime["available"]
    state = "FAIL" if missing else "PASS" if identity_available else "UNAVAILABLE"
    p1_runtime_match = (interpreter["version"] == "3.12.12" and sqlite["version"] == "3.50.4"
                        and sqlite.get("source_id") == P1_SQLITE_SOURCE_ID
                        and str(openssl.get("version", "")).split()[1:2] == ["3.0.20"]
                        and zlib_runtime.get("compile_version") == "1.3.1"
                        and zlib_runtime.get("runtime_version") == "1.3.1")
    return {"state": state, "interpreter": interpreter, "sqlite_runtime": sqlite,
            "openssl_runtime": openssl, "zlib_runtime": zlib_runtime,
            "required_executables": executables,
            "missing_required_executables": missing,
            "p1_pinned_runtime_tuple_match": p1_runtime_match,
            "runtime_qualification": "NOT_QUALIFIED",
            "note": "Identity observations are read-only; no backend/model imports, package checks, installation, startup, or qualification were performed."}


def evaluate_distribution_compatibility(os_release: Mapping[str, str] | None, executable_observations: Mapping[str, Any]) -> dict[str, Any]:
    """Check only P1's pinned Debian package/library prerequisites; no OS is inferred qualified."""
    os_id = os_release.get("id") if isinstance(os_release, Mapping) else None
    if os_id != "debian":
        return {"state": "UNAVAILABLE", "distribution_id": os_id,
                "note": "P1's dpkg ABI checks are not generalized to this distribution."}
    if not executable_observations.get("dpkg-query", {}).get("available"):
        return {"state": "UNAVAILABLE", "distribution_id": os_id,
                "note": "Required P1 dpkg-query executable is unavailable; ABI package versions were not queried."}
    package_rows: dict[str, Any] = {}
    package_fail = False
    for package, prefix in P1_REQUIRED_ABI_PACKAGES.items():
        try:
            proc = subprocess.run(["dpkg-query", "-W", "-f=${Version}", package],
                                  capture_output=True, text=True, timeout=5, check=False)
            observed = proc.stdout.strip() if proc.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            observed = None
        match = isinstance(observed, str) and observed.startswith(prefix)
        package_rows[package] = {"version_observed": observed, "required_prefix": prefix,
                                 "state": "PASS" if match else "FAIL" if observed is not None else "UNAVAILABLE"}
        package_fail |= observed is not None and not match
    library_rows = {name: Path("/usr/lib/x86_64-linux-gnu", name).is_file() for name in P1_REQUIRED_SHARED_LIBRARIES}
    if package_fail or not all(library_rows.values()):
        state = "FAIL"
    elif all(row["state"] == "PASS" for row in package_rows.values()):
        state = "PASS"
    else:
        state = "UNAVAILABLE"
    return {"state": state, "distribution_id": os_id, "packages": package_rows,
            "required_shared_libraries": library_rows,
            "note": "P1 C02 ABI compatibility observation only; not runtime qualification or Debian-version qualification."}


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
    os_release = _read_os_release()
    runtime = collect_runtime_observations()
    distribution = evaluate_distribution_compatibility(os_release, runtime["required_executables"])
    return {
        "measured_path": str(path.resolve()),
        "python": {"version": platform.python_version(), "executable": sys.executable},
        "host": {"system": platform.system(), "machine": platform.machine(), "kernel_release": platform.release(),
                 "os_release": os_release, "libc": libc or None, "libc_version": libc_version or None,
                 "note": "OS metadata is observational only; no distribution-specific qualification is inferred."},
        "disk_free_bytes": usage.free,
        "free_inodes": inodes,
        "host_mem_available_kib": host_ram,
        "available_ram_kib": ram_kib,
        "cpu_affinity_slots": len(affinity) if affinity is not None else None,
        "effective_cpu_slots": cpu_slots,
        "cpu_affinity_ids": affinity,
        "cgroup_allocation": cgroup,
        "allocation_gate": {"state": _allocation_state(cgroup), "hierarchy_complete": cgroup.get("hierarchy_complete", False),
                            "cpu_state": cgroup.get("cpu_state", "unknown"), "memory_state": cgroup.get("memory_state", "unknown"),
                            "error_codes": cgroup.get("error_codes", [])},
        "platform_gate": evaluate_platform(platform.system(), platform.machine(), libc or None, libc_version or None),
        "distribution_compatibility": distribution,
        "runtime_observations": runtime,
        "runtime_qualification": "NOT_QUALIFIED",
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


ACTIVE_PROJECT_GIT_PREFIX = "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/"
ACTIVE_P8_PREFIXES = (
    "docs/M3/parallel/P8-release-preparation/",
    "scripts/parallel/p8_release_preparation/",
    "tests/parallel/p8_release_preparation/",
)
ACTIVE_P8_GIT_PREFIXES = tuple(ACTIVE_PROJECT_GIT_PREFIX + item for item in ACTIVE_P8_PREFIXES)
ACTIVE_MANIFEST_RELATIVE = ACTIVE_P8_PREFIXES[0] + "HANDOFF_MANIFEST.json"
ACTIVE_MANIFEST_IDENTITY_RELATIVE = ACTIVE_P8_PREFIXES[0] + "evidence/P8-CP02-R2/ACTIVE_MANIFEST_IDENTITY.json"


def audit_active_manifest(checkout: str | Path, manifest_path: str | Path | None = None) -> dict[str, Any]:
    """Audit exact Git-index candidate membership, modes, bytes and SHA-256."""
    fail = {"state": "FAIL", "error_codes": ["active_manifest_audit_failed"]}
    try:
        root = Path(checkout).resolve(strict=True)
        repo_root = Path(subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()).resolve(strict=True)
        if root != repo_root:
            return fail
        mp = Path(manifest_path) if manifest_path is not None else root / ACTIVE_PROJECT_GIT_PREFIX / ACTIVE_MANIFEST_RELATIVE
        if not mp.is_absolute(): mp = root / mp
        manifest_git_path = root / ACTIVE_PROJECT_GIT_PREFIX / ACTIVE_MANIFEST_RELATIVE
        if mp.is_symlink() or mp.resolve(strict=True) != manifest_git_path:
            return fail
        for excluded in (ACTIVE_MANIFEST_RELATIVE, ACTIVE_MANIFEST_IDENTITY_RELATIVE):
            excluded_path = root / ACTIVE_PROJECT_GIT_PREFIX / excluded
            if excluded_path.is_symlink() or not stat.S_ISREG(excluded_path.lstat().st_mode): return fail
        worktree_diff = subprocess.run(["git", "-C", str(root), "diff", "--quiet"], check=False, timeout=10)
        index_diff = subprocess.run(["git", "-C", str(root), "diff", "--cached", "--quiet"], check=False, timeout=10)
        if worktree_diff.returncode != 0 or index_diff.returncode != 0: return fail
        manifest = json.loads(mp.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or manifest.get("schema_version") != 2:
            return fail
        excludes = manifest.get("excluded_paths")
        if not isinstance(excludes, dict) or set(excludes) != {ACTIVE_MANIFEST_RELATIVE, ACTIVE_MANIFEST_IDENTITY_RELATIVE}:
            return fail
        if any(not isinstance(value, str) or not value.strip() for value in excludes.values()):
            return fail
        candidate_bytes = subprocess.run(["git", "-C", str(root), "ls-files", "-z", *ACTIVE_P8_GIT_PREFIXES], check=True, capture_output=True, timeout=10).stdout
        candidate = {x.decode("utf-8")[len(ACTIVE_PROJECT_GIT_PREFIX):] for x in candidate_bytes.split(b"\0") if x}
        untracked = subprocess.run(["git", "-C", str(root), "ls-files", "--others", "--exclude-standard", "-z", *ACTIVE_P8_GIT_PREFIXES], check=True, capture_output=True, timeout=10).stdout
        if any(untracked.split(b"\0")):
            return fail
        listed = manifest.get("files")
        if not isinstance(listed, list): return fail
        declared: dict[str, dict[str, Any]] = {}
        for row in listed:
            if not isinstance(row, dict) or set(row) != {"path", "mode", "bytes", "sha256"}: return fail
            name = row["path"]
            if not isinstance(name, str) or name in declared or not name.startswith(ACTIVE_P8_PREFIXES): return fail
            if "\\" in name or "\x00" in name or any(part in {"", ".", ".."} for part in name.split("/")): return fail
            if type(row["bytes"]) is not int or row["bytes"] < 0 or not isinstance(row["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]): return fail
            if row["mode"] not in {"0644", "0755"}: return fail
            declared[name] = row
        expected_listed = candidate - set(excludes)
        if set(declared) != expected_listed: return fail
        if manifest.get("candidate_file_count") != len(candidate) or manifest.get("listed_file_count") != len(declared): return fail
        for name, row in declared.items():
            index_entry = subprocess.run(["git", "-C", str(root), "ls-files", "--stage", "-z", "--", ACTIVE_PROJECT_GIT_PREFIX + name], check=True, capture_output=True, timeout=10).stdout
            index_rows = [item for item in index_entry.split(b"\\0") if item]
            if len(index_rows) != 1: return fail
            index_meta = index_rows[0].split(b"\\t", 1)[0].decode("ascii").split()
            if len(index_meta) != 3 or index_meta[2] != "0" or index_meta[0] not in {"100644", "100755"}:
                return fail
            if index_meta[0][2:] != row["mode"]: return fail
            path = root / ACTIVE_PROJECT_GIT_PREFIX / name
            # Every component below repo root must be a real non-symlink path.
            cursor = root / ACTIVE_PROJECT_GIT_PREFIX
            for part in Path(name).parts:
                cursor = cursor / part
                st = cursor.lstat()
                if stat.S_ISLNK(st.st_mode): return fail
            st = path.lstat()
            if not stat.S_ISREG(st.st_mode): return fail
            mode = f"{stat.S_IMODE(st.st_mode):04o}"
            raw = path.read_bytes()
            if mode != row["mode"] or len(raw) != row["bytes"] or hashlib.sha256(raw).hexdigest() != row["sha256"]: return fail
        receipt_path = root / ACTIVE_PROJECT_GIT_PREFIX / ACTIVE_MANIFEST_IDENTITY_RELATIVE
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        manifest_digest = hashlib.sha256(mp.read_bytes()).hexdigest()
        manifest_length = mp.stat().st_size
        if (not isinstance(receipt, dict) or receipt.get("manifest_path") != ACTIVE_MANIFEST_RELATIVE
                or receipt.get("manifest_sha256") != manifest_digest
                or receipt.get("manifest_bytes") != manifest_length): return fail
        return {"state": "PASS", "candidate_file_count": len(candidate),
                "listed_file_count": len(declared), "exclusion_count": len(excludes),
                "exclusions": excludes, "manifest_sha256": hashlib.sha256(mp.read_bytes()).hexdigest(),
                "manifest_bytes": mp.stat().st_size,
                "note": "Exact Git-index P8 namespace membership verified; self and post-generation identity receipt are the only exclusions."}
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError, TypeError, KeyError):
        return fail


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
    parser.add_argument("--expected-manifest-bytes", type=int)
    parser.add_argument("--private-config", action="store_true",
                        help="also require current-UID ownership and mode 0600 or stricter")
    args = parser.parse_args(argv)
    if args.private_config and args.config is None:
        parser.error("--private-config requires --config")
    if args.config is not None and args.profile is None:
        parser.error("--config requires an explicit --profile")
    if args.profile is not None and args.config is None:
        parser.error("--profile requires --config")
    identity_args = [args.verify_source_root, args.manifest, args.expected_source_commit, args.expected_source_tree, args.expected_manifest_sha256, args.expected_manifest_bytes]
    if any(value is not None for value in identity_args) and not all(value is not None for value in identity_args):
        parser.error("source verification requires checkout, artifact, exact commit/tree, SHA-256 and byte length")
    try:
        result = collect_measurements(args.path)
        try:
            repo_root = subprocess.run(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "--show-toplevel"],
                                      check=True, capture_output=True, text=True, timeout=10).stdout.strip()
            manifest_audit = audit_active_manifest(repo_root)
        except (OSError, subprocess.SubprocessError):
            manifest_audit = {"state": "FAIL", "error_codes": ["active_manifest_audit_unavailable"]}
        result["active_manifest_audit"] = manifest_audit
        config = None
        if args.config is not None:
            values = parse_env_template(args.config, require_private_mode=args.private_config)
            config = validate_configuration(values, profile=args.profile, checkout=Path(__file__).resolve().parents[3])
            result["configuration_validation"] = config
        source_identity = None
        if args.verify_source_root is not None:
            source_identity = inspect_git_artifact_identity(args.verify_source_root, args.manifest,
                args.expected_source_commit, args.expected_source_tree, args.expected_manifest_sha256,
                args.expected_manifest_bytes)
            result["source_identity"] = source_identity
    except (OSError, ValueError) as exc:
        print(json.dumps({"state": "ERROR", "error": str(exc)}, indent=2))
        return 2
    result["state"] = aggregate_result_state(
        resource_state=result["resource_gates"]["state"],
        platform_state=result["platform_gate"]["state"],
        configuration_state=config["state"] if config is not None else None,
        source_identity_state=source_identity["state"] if source_identity is not None else None,
        allocation_state=result["allocation_gate"]["state"],
        runtime_state=result["runtime_observations"]["state"],
        distribution_state=result["distribution_compatibility"]["state"],
        manifest_state=result["active_manifest_audit"]["state"],
    )
    result["control_states"] = {
        "configuration": config["state"] if config is not None else "NOT_CHECKED",
        "source_identity": source_identity["state"] if source_identity is not None else "NOT_CHECKED",
        "platform_compatibility": result["platform_gate"]["state"],
        "resource": result["resource_gates"]["state"],
        "allocation": result["allocation_gate"]["state"],
        "runtime_observations": result["runtime_observations"]["state"],
        "runtime_qualification": "NOT_QUALIFIED",
        "active_manifest": manifest_audit["state"],
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    # Host-floor failure is a report, not a request to alter the host.
    return 0 if result["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
