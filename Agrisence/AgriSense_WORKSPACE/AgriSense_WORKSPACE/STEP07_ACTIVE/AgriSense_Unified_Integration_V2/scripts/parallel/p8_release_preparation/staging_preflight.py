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
import shutil
import stat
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

# These keys and safe values are grounded in the pinned P1 deployment guide and
# the accepted backend source inventory. They are not a production profile.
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
PLACEHOLDER_MARKERS = ("<", ">", "change_me", "changeme", "replace_me", "todo", "placeholder")


def _state(ok: bool | None) -> str:
    return "PASS" if ok is True else "FAIL" if ok is False else "UNAVAILABLE"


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


def validate_configuration(values: Mapping[str, str], *, checkout: str | Path | None = None) -> dict[str, Any]:
    """Validate source-known keys and safe defaults without returning values."""
    errors: list[str] = []
    warnings: list[str] = []
    unknown = sorted(set(values) - ALLOWED_CONFIG_KEYS)
    if unknown:
        errors.append("unknown configuration key(s): " + ", ".join(unknown))
    for key, value in values.items():
        if not isinstance(value, str):
            errors.append(f"{key}: value must be text")
            continue
        if key in SECRET_KEYS and _is_placeholder(value):
            errors.append(f"{key}: placeholder or empty secret is not a credential")
        elif key not in SECRET_KEYS and ("<" in value or ">" in value or "change_me" in value.lower() or "placeholder" in value.lower()):
            errors.append(f"{key}: unresolved template placeholder")
    if values.get("A3_SERVER_BIND", "127.0.0.1") != "127.0.0.1":
        errors.append("A3_SERVER_BIND must remain 127.0.0.1")
    if values.get("AGRISENCE_WEATHER_PROVIDER", "none").lower() != "none":
        errors.append("weather provider must remain none for local-only preparation")
    if values.get("AGRISENSE_CORS_ORIGINS", "").strip():
        errors.append("CORS origins require separate owner/security approval; preparation profile must be empty")
    if values.get("AGRISENCE_DB_PATH", "").strip():
        errors.append("AGRISENCE_DB_PATH is forbidden by guarded A3 startup source")
    if values.get("AGRISENSE_DB_PATH", "").strip():
        db = Path(values["AGRISENSE_DB_PATH"]).expanduser()
        if not db.is_absolute():
            errors.append("AGRISENSE_DB_PATH must be absolute")
        if checkout is not None:
            try:
                db.resolve(strict=False).relative_to(Path(checkout).resolve())
            except ValueError:
                pass
            else:
                errors.append("AGRISENSE_DB_PATH must be outside the source checkout")
    # Secret values are deliberately neither echoed nor included in diagnostics.
    return {"state": "FAIL" if errors else "PASS", "errors": errors, "warnings": warnings,
            "validated_keys": sorted(set(values) & ALLOWED_CONFIG_KEYS),
            "secret_values_emitted": False,
            "note": "No owner configuration was loaded by this invocation; only supplied values are inspected."}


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


def _available_ram_kib() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1])
    except (OSError, ValueError):
        return None
    return None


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
    libc, libc_version = platform.libc_ver()
    return {
        "measured_path": str(path.resolve()),
        "python": {"version": platform.python_version(), "executable": sys.executable},
        "host": {"system": platform.system(), "machine": platform.machine(), "release": platform.release(),
                 "libc": libc or None, "libc_version": libc_version or None},
        "disk_free_bytes": usage.free,
        "free_inodes": inodes,
        "available_ram_kib": _available_ram_kib(),
        "cpu_affinity_slots": len(affinity) if affinity is not None else None,
        "cpu_affinity_ids": affinity,
        "platform_gate": evaluate_platform(platform.system(), platform.machine(), libc or None, libc_version or None),
        "resource_gates": evaluate_resources({
            "c02_free_bytes": usage.free,
            "cpu_slots": len(affinity) if affinity is not None else None,
            "available_ram_kib": _available_ram_kib(),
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
    parser.add_argument("--private-config", action="store_true",
                        help="also require current-UID ownership and mode 0600 or stricter")
    args = parser.parse_args(argv)
    if args.private_config and args.config is None:
        parser.error("--private-config requires --config")
    try:
        result = collect_measurements(args.path)
        config = None
        if args.config is not None:
            values = parse_env_template(args.config, require_private_mode=args.private_config)
            config = validate_configuration(values, checkout=Path(__file__).resolve().parents[3])
            result["configuration_validation"] = config
    except (OSError, ValueError) as exc:
        print(json.dumps({"state": "ERROR", "error": str(exc)}, indent=2))
        return 2
    result["state"] = result["resource_gates"]["state"]
    if result["platform_gate"]["state"] == "FAIL":
        result["state"] = "FAIL"
    elif result["platform_gate"]["state"] != "PASS" and result["state"] == "PASS":
        result["state"] = "UNAVAILABLE"
    if config is not None and config["state"] != "PASS" and result["state"] == "PASS":
        result["state"] = "CONFIGURATION_FAIL"
    print(json.dumps(result, indent=2, sort_keys=True))
    # Host-floor failure is a report, not a request to alter the host.
    return 0 if result["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
