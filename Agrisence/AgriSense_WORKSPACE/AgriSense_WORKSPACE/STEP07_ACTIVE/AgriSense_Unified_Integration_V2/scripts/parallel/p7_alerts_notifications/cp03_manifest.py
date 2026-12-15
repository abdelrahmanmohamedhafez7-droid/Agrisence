"""Build and verify the CP03-R1 scoped handoff envelope without running tests.

This lane-local packaging tool reads preserved qualification artifacts, verifies
source/evidence identities, and inventories only the three authorized P7
namespaces. It never stages, commits, pushes, or rewrites qualification evidence.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import xml.etree.ElementTree as ET

ACTIVE_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT = Path(subprocess.check_output(
    ["git", "rev-parse", "--show-toplevel"], cwd=ACTIVE_ROOT, text=True
).strip()).resolve()
ACTIVE_PREFIX = ACTIVE_ROOT.resolve().relative_to(REPO_ROOT)
REPOSITORY = "abdelrahmanmohamedhafez7-droid/Agrisence"
BRANCH = "arena/f1a30657-agrisence"
EXECUTION_REF = "refs/heads/arena/f1a30657-agrisence"
OFFICIAL_REF = "refs/heads/parallel/p7-g04-alerts-notifications"
MAIN_REF = "refs/heads/main"
ARENA_SESSION_DATE_UTC = "2026-12-14"
ENTRY_HEAD = "9f73e248a72a3a0bb839b9f2a9ec2f62133d9d1f"
ENTRY_TREE = "0086123917985ec164203509098498151d20c15b"
ENTRY_PARENT = "09c9a5cc4441e54886e920a12a42e2679e54b733"
EXPECTED_MAIN_HEAD = "d80f903eb4d980c8e21d64447c31fc904f860a86"
BASE_NAMESPACE_TREES = {
    "docs/M3/parallel/P7-alerts-notifications": "6860e6c1ddf13819a99dbb24a3aa3f517087b8fc",
    "scripts/parallel/p7_alerts_notifications": "531358c13ad7490f0e24e25deba3a79f18ab16f8",
    "tests/parallel/p7_alerts_notifications": "b91d613965e8520f3c2663b4dfa76431cc860fd3",
}
ALLOWLIST = tuple(Path(x) for x in BASE_NAMESPACE_TREES)
DOCS = ALLOWLIST[0]
MANIFEST_REL = DOCS / "evidence/CP03/CP03_R1_HANDOFF_MANIFEST.json"
SIDECAR_REL = DOCS / "evidence/CP03/CP03_R1_HANDOFF_MANIFEST_SHA256.txt"
VERIFY_REL = DOCS / "evidence/CP03/CP03_R1_MANIFEST_VERIFICATION.txt"
POINTER_REL = DOCS / "evidence/CP03/CURRENT_HANDOFF_MANIFEST.json"
PUBLICATION_READBACK_REL = DOCS / "evidence/CP03/CP03_R1_PUBLICATION_READBACK.txt"
QUALIFICATION_REL = DOCS / "evidence/CP03/R1/execution/qualification.json"
SOURCE_FREEZE_REL = DOCS / "evidence/CP03/R1/execution/source_freeze.json"
R1_JUNIT_REL = DOCS / "evidence/CP03/R1/execution/cp03-r1-controls.junit.xml"
COMPLETE_JUNIT_REL = DOCS / "evidence/CP03/R1/execution/cp03-r1-combined-complete-discovery.junit.xml"
MUTATION_REPORT_REL = DOCS / "evidence/CP03/R1/mutations/mutation-report.json"
STATIC_CHECKS_REL = DOCS / "evidence/CP03/R1/execution/static_checks.json"
PREFLIGHT_REL = DOCS / "evidence/CP03/R1/recovery/preflight.json"
CURRENT_HASHES_REL = DOCS / "evidence/CP03/R1/recovery/current_hashes.json"
CP02_MANIFEST_REL = DOCS / "evidence/CP02/CP02_R1_HANDOFF_MANIFEST.json"
CP02_POINTER_REL = DOCS / "evidence/CP02/CURRENT_HANDOFF_MANIFEST.json"
CP02_MANIFEST_SHA256 = "709e033c8e0c4d2c8ed768c36a6d69c3782c5075b19408d624ebe9d0ee69b1f0"
EXPECTED_QUALIFICATION_SHA256 = "c21ff6b3d10ea93d6d08a5a9c20f83b8a1e5982ba2f11ac550f817080cb459a4"
EXPECTED_SOURCE_FREEZE_SHA256 = "d7a020c89ddbc257985394c0f2462f6077b076e3b7d2d5874ee305ca7664ca03"
EXPECTED_MUTATION_REPORT_SHA256 = "6d2e412cd645b8270545f7e5082e9439a045ee88af6aaf8089b939244ca11eb8"
EXPECTED_SOURCES = {
    "scripts/parallel/p7_alerts_notifications/cp03_outbox.py": (144302, "c808190891ce564f3e73e3275e1daa19d1cf1e05422cfe1fdf41742de32118a1"),
    "scripts/parallel/p7_alerts_notifications/cp03_mutation_probe.py": (14312, "1ca93e23b0197d33b3c4a811a2d76fd376357335a826c15b31f0244c27a9ede7"),
    "scripts/parallel/p7_alerts_notifications/cp03_qualification.py": (14396, "9bf0e46ea89f1a40aee8d09a55adec4034d1aadc46d9fc675e2f04c7c40caa7f"),
    "scripts/parallel/p7_alerts_notifications/run_tests.py": (8920, "d5d1ed41d27b706ab171cd5fe76b095d7dc2a12df52ccaaa2ee544fbb3f835a1"),
    "tests/parallel/p7_alerts_notifications/test_cp03_outbox.py": (37815, "0a6938e15611672193db973e4fd0ac93dacee1a80884533ee14cb103eb28da16"),
    "tests/parallel/p7_alerts_notifications/test_cp03_r1.py": (41255, "402e819078d6697784fdd59d2d93be01b8367ffe6605554e800f696a52571353"),
    "scripts/parallel/p7_alerts_notifications/cp02_lifecycle.py": (97539, "8a215cdbb954a890e4dbd20a5866260157ec7bd37c6cca9f79b727d87c36e589"),
    "scripts/parallel/p7_alerts_notifications/r1_seams.py": (25872, "d4b6b3db581c94e5a3168fd4b19dbb6b23b9615501f5aa9c7210479d71fba9cc"),
}
R1_TESTS = {
    "R1-01": [
        "test_R1_01_confirmation_is_a_separate_versioned_synthetic_transition",
        "test_R1_01_missing_forged_foreign_early_and_conflicting_confirmation_is_refused",
    ],
    "R1-02": [
        "test_R1_02_cp02_scoped_source_handoff_covers_lifecycle_repeats_interactions_and_recovery",
        "test_R1_02_forged_audit_capability_is_rejected_before_handoff",
    ],
    "R1-03": [
        "test_R1_03_result_time_is_bounded_by_claim_dispatch_and_lease_fences",
        "test_R1_03_retry_backoff_starts_at_result_time_and_has_no_early_claim",
    ],
    "R1-04": [
        "test_R1_04_pre_dispatch_revocation_closes_fences_and_preserves_attempt_history",
        "test_R1_04_preferences_and_mute_after_dispatch_mark_uncertain_and_fence_completion",
        "test_R1_04_retry_attempt_can_be_cancelled_before_dispatch_without_losing_history",
    ],
    "R1-05": [
        "test_R1_05_recipient_reads_require_active_grant_scope_and_exact_recipient_binding",
    ],
}
R1_MUTATIONS = {
    "R1-01": "r1_confirmation_evidence_identity_bypass",
    "R1-02": "r1_source_derived_admission_bypass",
    "R1-03": "r1_provider_result_lower_time_bound_bypass",
    "R1-04": "r1_suppression_lease_generation_fence_bypass",
    "R1-05": "r1_recipient_read_grant_bypass",
}
R1_MUTATION_TARGETS = {
    "R1-01": "test_R1_01_missing_forged_foreign_early_and_conflicting_confirmation_is_refused",
    "R1-02": "test_R1_02_forged_audit_capability_is_rejected_before_handoff",
    "R1-03": "test_R1_03_result_time_is_bounded_by_claim_dispatch_and_lease_fences",
    "R1-04": "test_R1_04_pre_dispatch_revocation_closes_fences_and_preserves_attempt_history",
    "R1-05": "test_R1_05_recipient_reads_require_active_grant_scope_and_exact_recipient_binding",
}
RECOVERY_SIDECARS = {
    "docs/M3/parallel/P7-alerts-notifications/evidence/R1/R1_RECOVERY_EXPORT.patch":
        (537018, "c3a72514efc55ed55335dacfe360d4a26f36489cb9e11bb7557d1a8ce56d701b"),
    "docs/M3/parallel/P7-alerts-notifications/evidence/R1/R1_FINAL_QUALIFICATION_RECOVERY_EXPORT.patch":
        (623192, "801d1e840f4a8578cde34614d4ada0f5b1adf78fc077d4fe1c70fe5d6b825a44"),
}
ATTACHED_RECOVERY_ARTIFACT = {
    "path": "/tmp/arena-coding-uploads/P7_CP03_R1_RECOVERY_DELTA.txt",
    "bytes": 1113397,
    "sha256": "646738102076de144c67e35551a5159299995c80558996b8ef00d6948ba9b33e",
    "copied_into_repository": False,
    "applied": False,
}
EXPLICIT_ENVELOPE_EXCLUSIONS = {
    str(MANIFEST_REL), str(SIDECAR_REL), str(VERIFY_REL), str(POINTER_REL),
    str(PUBLICATION_READBACK_REL), *RECOVERY_SIDECARS.keys(),
}
EXCLUDED_DIRECTORY_COMPONENTS = frozenset({
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache",
    ".tox", ".nox", ".venv", "venv", "virtualenv", "build", "dist",
    "coverage", ".coverage", ".next", ".turbo", "node_modules", "target",
    "out", "tmp", "temp", ".ssh", ".aws", ".gnupg", "credentials",
    "secrets", "private", "private_keys", "token_cache",
})
EXCLUDED_FILE_SUFFIXES = frozenset({
    ".pyc", ".pyo", ".class", ".o", ".a", ".so", ".dll", ".exe",
    ".sqlite", ".sqlite3", ".db", ".db3", ".tmp", ".temp", ".swp", ".swo",
    ".bak", ".pem", ".key", ".p12", ".pfx", ".jks", ".keystore",
})
EXCLUDED_EXACT_FILENAMES = frozenset({
    ".env", ".coverage", ".DS_Store", "Thumbs.db", "id_rsa", "id_ed25519",
    "credentials", "secrets",
})
EXCLUDED_FILENAME_PREFIXES = (".env.",)
EXCLUDED_FILENAME_MARKERS = (
    "credential", "secret", "private-key", "private_key", "service-account",
    "token-cache", "token_cache",
)
PACKAGING_POLICY = {
    "scope": "lane-local CP03-R1 handoff inventory only; repository ignore configuration is unchanged",
    "excluded_directory_components": sorted(EXCLUDED_DIRECTORY_COMPONENTS),
    "excluded_file_suffixes": sorted(EXCLUDED_FILE_SUFFIXES),
    "excluded_exact_filenames": sorted(EXCLUDED_EXACT_FILENAMES),
    "excluded_filename_prefixes": list(EXCLUDED_FILENAME_PREFIXES),
    "excluded_filename_markers": list(EXCLUDED_FILENAME_MARKERS),
    "excluded_database_sidecars": ["-wal", "-shm", "-journal"],
    "explicit_manifest_envelope_and_recovery_paths": sorted(EXPLICIT_ENVELOPE_EXCLUSIONS),
    "historical_cp01_cp02_evidence_preserved_and_inventoried": True,
    "raw_captured_logs_are_not_normalized": True,
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO_ROOT, text=True).rstrip("\r\n")


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def active_path(relative: str | Path) -> Path:
    return ACTIVE_ROOT / relative


def _porcelain_paths() -> list[str]:
    raw = subprocess.check_output(
        ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=REPO_ROOT
    )
    records = raw.decode("utf-8", "surrogateescape").split("\0")
    paths: list[str] = []
    i = 0
    while i < len(records):
        record = records[i]
        i += 1
        if not record:
            continue
        status = record[:2]
        if "R" in status or "C" in status:
            raise RuntimeError("rename/copy status requires manual path reconciliation")
        path_text = record[3:]
        try:
            relative = Path(path_text).relative_to(ACTIVE_PREFIX).as_posix()
        except ValueError as exc:
            raise RuntimeError(f"changed path outside active root: {path_text}") from exc
        paths.append(relative)
    return sorted(set(paths))


def within_allowlist(relative: str) -> bool:
    path = Path(relative)
    return any(path == allowed or allowed in path.parents for allowed in ALLOWLIST)


def exclusion_reason(relative: str) -> str | None:
    if relative in EXPLICIT_ENVELOPE_EXCLUSIONS:
        return "CP03 manifest envelope or preserved recovery patch sidecar"
    path = Path(relative)
    parts = tuple(part.casefold() for part in path.parts)
    if any(part in EXCLUDED_DIRECTORY_COMPONENTS for part in parts[:-1]):
        return "cache, runtime, virtual-environment, or sensitive directory"
    if not parts:
        return None
    filename = parts[-1]
    if (filename in EXCLUDED_EXACT_FILENAMES
            or any(filename.startswith(prefix) for prefix in EXCLUDED_FILENAME_PREFIXES)
            or any(marker in filename for marker in EXCLUDED_FILENAME_MARKERS)):
        return "credential or sensitive-material filename"
    if filename.endswith(("-wal", "-shm", "-journal")):
        return "temporary SQLite sidecar"
    if any(filename.endswith(suffix) for suffix in EXCLUDED_FILE_SUFFIXES):
        return "bytecode, generated, temporary-database, or sensitive suffix"
    return None


def _read_json(relative: str | Path) -> tuple[dict, bytes]:
    path = active_path(relative)
    data = path.read_bytes()
    value = json.loads(data)
    if not isinstance(value, dict):
        raise RuntimeError(f"expected a JSON object: {relative}")
    return value, data


def _parse_junit(relative: str | Path) -> tuple[ET.Element, list[str]]:
    root = ET.parse(active_path(relative)).getroot()
    names = [case.attrib.get("name", "") for case in root.findall(".//testcase")]
    return root, names


def _junit_counts(root: ET.Element) -> tuple[int, int, int, int]:
    return tuple(int(root.attrib.get(key, "0")) for key in ("tests", "failures", "errors", "skipped"))


def _r1_coverage(q: dict, mutation: dict) -> dict:
    """Cross-check the R1-01..05 source, JUnit discovery, and causal assertions."""
    r1_junit, r1_names = _parse_junit(R1_JUNIT_REL)
    complete_junit, complete_names = _parse_junit(COMPLETE_JUNIT_REL)
    if _junit_counts(r1_junit) != (10, 0, 0, 0) or len(r1_names) != 10:
        raise RuntimeError("preserved dedicated CP03-R1 JUnit is not an exact 10/10 pass")
    if _junit_counts(complete_junit) != (114, 0, 0, 0) or len(complete_names) != 114:
        raise RuntimeError("preserved complete-discovery JUnit is not an exact 114/114 pass")
    source = active_path("tests/parallel/p7_alerts_notifications/test_cp03_r1.py").read_text(encoding="utf-8")
    all_r1_names = [name for values in R1_TESTS.values() for name in values]
    if len(all_r1_names) != 10 or len(set(all_r1_names)) != 10:
        raise RuntimeError("internal R1 test map is not a ten-control inventory")
    for control, names in R1_TESTS.items():
        for name in names:
            if f"def {name}(" not in source:
                raise RuntimeError(f"R1 implementation test missing from frozen source: {control}/{name}")
            if name not in r1_names or name not in complete_names:
                raise RuntimeError(f"R1 test missing from dedicated or complete discovery: {control}/{name}")
    suites = {x.get("group"): x for x in q.get("suite_results", [])}
    if len(suites) != 4:
        raise RuntimeError("qualification report does not contain the four preserved suites")
    expected_suite_counts = {
        "cp03_controls": 32,
        "cp01_cp02_preserved": 72,
        "cp03_r1_controls": 10,
        "complete": 114,
    }
    for group, count in expected_suite_counts.items():
        suite = suites.get(group)
        if (suite is None or suite.get("expected_tests") != count
                or suite.get("exit_code") != 0 or suite.get("passed") is not True
                or _junit_counts(ET.parse(active_path(suite["junit_path"])).getroot()) != (count, 0, 0, 0)):
            raise RuntimeError(f"qualification suite record/JUnit mismatch: {group}")

    campaign_map = {x.get("name"): x for x in mutation.get("campaigns", [])}
    if len(campaign_map) != 11:
        raise RuntimeError("mutation report does not contain eleven unique campaigns")
    validated_phases = {}
    all_phase_junit_records = 0
    for mutation_name, campaign in campaign_map.items():
        if campaign.get("status") != "PASS_CAUSAL_ASSERTION_ONLY_AND_EXACT_RESTORE":
            raise RuntimeError(f"mutation campaign is not a causal exact-restore pass: {mutation_name}")
        if campaign.get("original_source_sha256") != campaign.get("restored_source_sha256"):
            raise RuntimeError(f"mutation source was not restored byte-identically: {mutation_name}")
        target_name = campaign.get("target_node", "").rsplit(".", 1)[-1]
        phases = {}
        for phase in ("baseline", "mutant", "restored"):
            phase_record = campaign.get(phase, {})
            junit_rel = DOCS / f"evidence/CP03/R1/mutations/{mutation_name}-{phase}.junit.xml"
            junit_path = active_path(junit_rel)
            root, names = _parse_junit(junit_rel)
            want = (1, 1, 0, 0) if phase == "mutant" else (1, 0, 0, 0)
            expected_exit = 1 if phase == "mutant" else 0
            junit_identity = phase_record.get("junit", {})
            junit_bytes = junit_path.read_bytes()
            if (_junit_counts(root) != want or len(names) != 1 or names[0] != target_name
                    or phase_record.get("process_exit_code") != expected_exit
                    or junit_identity.get("bytes") != len(junit_bytes)
                    or junit_identity.get("sha256") != sha256(junit_bytes)
                    or junit_identity.get("tests") != want[0]
                    or junit_identity.get("failures") != want[1]
                    or junit_identity.get("errors") != want[2]
                    or junit_identity.get("skipped") != want[3]):
                raise RuntimeError(f"mutation phase JUnit identity/semantics mismatch: {mutation_name}/{phase}")
            if phase == "mutant":
                failure = root.find("testcase/failure")
                if failure is None or failure.attrib.get("type") != "AssertionError" or root.find("testcase/error") is not None:
                    raise RuntimeError(f"mutant failure is not exactly one assertion: {mutation_name}")
            capture_identities = {}
            for capture_kind in ("stdout", "stderr"):
                capture = phase_record.get(capture_kind, {})
                capture_path = active_path(capture.get("path", ""))
                if not capture_path.is_file():
                    raise RuntimeError(f"mutation raw capture missing: {mutation_name}/{phase}/{capture_kind}")
                capture_bytes = capture_path.read_bytes()
                if (capture.get("bytes") != len(capture_bytes)
                        or capture.get("sha256") != sha256(capture_bytes)):
                    raise RuntimeError(f"mutation raw capture identity mismatch: {mutation_name}/{phase}/{capture_kind}")
                capture_identities[capture_kind] = {
                    "path": capture["path"],
                    "bytes": len(capture_bytes),
                    "sha256": sha256(capture_bytes),
                }
            phases[phase] = {
                "junit_path": junit_rel.as_posix(),
                "junit_sha256": sha256(junit_bytes),
                "junit_tests": 1,
                "junit_failures": want[1],
                "junit_errors": 0,
                "junit_skipped": 0,
                "process_exit_code": expected_exit,
                "assertion_only_mutant": phase == "mutant",
                "raw_captures": capture_identities,
            }
            all_phase_junit_records += 1
        validated_phases[mutation_name] = phases
    if all_phase_junit_records != 33:
        raise RuntimeError(f"expected 33 mutation phase JUnit records, got {all_phase_junit_records}")
    controls = {}
    for control, mutation_name in R1_MUTATIONS.items():
        campaign = campaign_map.get(mutation_name)
        if campaign is None:
            raise RuntimeError(f"required causal R1 mutation is missing: {control}")
        expected_target = R1_MUTATION_TARGETS[control]
        if not campaign.get("target_node", "").endswith(expected_target):
            raise RuntimeError(f"R1 mutation target mismatch: {control}")
        if any(name not in R1_TESTS[control] for name in [campaign[phase]["junit"]["case_ids"][0] for phase in ("baseline", "mutant", "restored")]):
            raise RuntimeError(f"R1 mutation phase targets the wrong control: {control}")
        controls[control] = {
            "control_tests": R1_TESTS[control],
            "complete_discovery_contains_all": True,
            "causal_mutation": mutation_name,
            "target_node": campaign["target_node"],
            "source_restored_byte_identically": True,
            "phases": validated_phases[mutation_name],
        }
    return {
        "dedicated_r1_junit": R1_JUNIT_REL.as_posix(),
        "dedicated_r1_tests": 10,
        "dedicated_r1_failures_errors_skipped": [0, 0, 0],
        "complete_discovery_junit": COMPLETE_JUNIT_REL.as_posix(),
        "complete_discovery_tests": 114,
        "complete_discovery_failures_errors_skipped": [0, 0, 0],
        "all_r1_01_through_r1_05_tests_present_in_both_junits": True,
        "all_r1_01_through_r1_05_source_definitions_present": True,
        "all_campaign_phase_junit_and_raw_capture_identities_checked": all_phase_junit_records,
        "controls": controls,
        "qualification_rerun_during_manifest_build": False,
    }


def verify_qualification() -> tuple[dict, dict, dict, dict, dict]:
    q, q_bytes = _read_json(QUALIFICATION_REL)
    freeze, freeze_bytes = _read_json(SOURCE_FREEZE_REL)
    mutation, mutation_bytes = _read_json(MUTATION_REPORT_REL)
    if (sha256(q_bytes) != EXPECTED_QUALIFICATION_SHA256
            or sha256(freeze_bytes) != EXPECTED_SOURCE_FREEZE_SHA256
            or sha256(mutation_bytes) != EXPECTED_MUTATION_REPORT_SHA256):
        raise RuntimeError("historical qualification/source-freeze/mutation-report SHA-256 mismatch")
    if (q.get("status") != "CP03_R1_BOUNDED_SYNTHETIC_QUALIFICATION_PASS_PENDING_PUBLICATION_AND_INDEPENDENT_REVIEW"
            or q.get("source_identity_match") is not True
            or q.get("source_hashes_before") != q.get("source_hashes_after_mutation_restore")
            or q.get("source_hashes_before") != q.get("source_hashes_after_final_combined_run")
            or freeze.get("identical") is not True
            or freeze.get("captured_before_qualification") != freeze.get("after_mutation_restore")
            or freeze.get("captured_before_qualification") != freeze.get("after_final_combined_run")):
        raise RuntimeError("historical qualification does not bind one unchanged source subject")
    expected_source_records = []
    actual_source_map = {}
    for relative, (expected_size, expected_sha) in EXPECTED_SOURCES.items():
        data = active_path(relative).read_bytes()
        if len(data) != expected_size or sha256(data) != expected_sha:
            raise RuntimeError(f"frozen D09 source identity mismatch: {relative}")
        record = {"path": relative, "bytes": len(data), "sha256": expected_sha}
        expected_source_records.append(record)
        actual_source_map[relative] = {"bytes": len(data), "sha256": expected_sha}
    q_source_map = {x["path"]: {"bytes": x["bytes"], "sha256": x["sha256"]} for x in q["source_hashes_before"]}
    freeze_source_map = {x["path"]: {"bytes": x["bytes"], "sha256": x["sha256"]} for x in freeze["captured_before_qualification"]}
    if actual_source_map != q_source_map or actual_source_map != freeze_source_map or len(actual_source_map) != 8:
        raise RuntimeError("the eight current frozen source identities differ from qualification or source freeze")
    if (mutation.get("campaign_count") != 11 or mutation.get("campaigns_passed") != 11
            or mutation.get("overall_status") != "PASS" or len(mutation.get("campaigns", [])) != 11):
        raise RuntimeError("eleven-campaign historical causal mutation gate mismatch")
    if q.get("mutation_result", {}).get("overall_status") != "PASS" or q["mutation_result"].get("exit_code") != 0:
        raise RuntimeError("qualification report does not bind the passing 11-campaign run")
    r1 = _r1_coverage(q, mutation)
    return q, freeze, mutation, r1, {"source_identities": expected_source_records}


def _preflight_record() -> dict:
    preflight, data = _read_json(PREFLIGHT_REL)
    if (preflight.get("schema") != "p7-cp03-r1-recovery-preflight/1"
            or preflight.get("classification") != "SOURCE_AND_RUNTIME_SURVIVED"
            or preflight.get("recovery_required") is not False
            or preflight.get("runtime_recovery_required") is not False
            or preflight.get("patch_transfer", {}).get("patch_was_not_applied") is not True
            or preflight.get("entry_head") != ENTRY_HEAD
            or preflight.get("entry_tree") != ENTRY_TREE
            or preflight.get("execution_branch") != BRANCH):
        raise RuntimeError("preserved recovery preflight does not bind the expected surviving workspace")
    return {
        "path": PREFLIGHT_REL.as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
        "classification": preflight["classification"],
        "historical_snapshot_preserved": True,
        "recovery_delta_applied": False,
    }


def _current_hash_register() -> dict:
    register, data = _read_json(CURRENT_HASHES_REL)
    if (register.get("schema") != "p7-cp03-r1-current-hash-register/1"
            or register.get("hash_register_excludes_itself") is not True
            or register.get("identity_count") != len(register.get("identities", []))):
        raise RuntimeError("current identity register schema/count/self-exclusion mismatch")
    identities = register["identities"]
    paths = [x.get("path") for x in identities]
    if len(paths) != len(set(paths)):
        raise RuntimeError("current hash register contains duplicate paths")
    missing_required = {
        "docs/M3/parallel/P7-alerts-notifications/STATUS.md",
        "docs/M3/parallel/P7-alerts-notifications/STATUS.json",
        "docs/M3/parallel/P7-alerts-notifications/evidence/CP03/R1/execution/static_checks.json",
        "scripts/parallel/p7_alerts_notifications/cp03_manifest.py",
    } - set(paths)
    if missing_required:
        raise RuntimeError(f"current hash register omits required identities: {sorted(missing_required)}")
    for record in identities:
        path = active_path(record["path"])
        if (not path.is_file() or len(path.read_bytes()) != record.get("bytes")
                or sha256(path.read_bytes()) != record.get("sha256")):
            raise RuntimeError(f"current hash register is stale: {record.get('path')}")
    return {"path": CURRENT_HASHES_REL.as_posix(), "bytes": len(data), "sha256": sha256(data), "identity_count": len(identities)}


def _remote_refs() -> dict[str, str]:
    result = {}
    for ref in (EXECUTION_REF, OFFICIAL_REF, MAIN_REF):
        lines = [line for line in git("ls-remote", "--heads", "origin", ref).splitlines() if line.strip()]
        if len(lines) != 1:
            raise RuntimeError(f"expected exactly one authenticated remote observation for {ref}: {lines}")
        oid, observed_ref = lines[0].split("\t", 1)
        if observed_ref != ref:
            raise RuntimeError(f"remote ref-name mismatch: expected {ref}, got {observed_ref}")
        result[ref] = oid
    return result


def _verify_entry_base() -> tuple[str, str, list[str]]:
    branch = git("branch", "--show-current")
    head = git("rev-parse", "HEAD")
    tree = git("rev-parse", f"{head}^{{tree}}")
    raw = git("cat-file", "-p", head)
    parents = [line.split(" ", 1)[1] for line in raw.splitlines() if line.startswith("parent ")]
    if branch != BRANCH:
        raise RuntimeError(f"wrong active branch: {branch}")
    if head != ENTRY_HEAD or tree != ENTRY_TREE or parents != [ENTRY_PARENT]:
        raise RuntimeError(f"entry commit identity mismatch: {head} {tree} {parents}")
    if subprocess.call(["git", "diff", "--cached", "--quiet"], cwd=REPO_ROOT) != 0:
        raise RuntimeError("prepublication index is not clean; scoped manifest generation requires an empty index")
    return head, tree, parents


def _namespace_records(records: list[dict]) -> dict[str, dict]:
    result = {}
    for namespace in ALLOWLIST:
        entries = [x for x in records if Path(x["path"]) == namespace or namespace in Path(x["path"]).parents]
        digest_input = "".join(f"{x['path']}\0{x['size']}\0{x['sha256']}\0{x['git_blob_sha1']}\0{x['git_mode']}\n" for x in entries).encode()
        result[namespace.as_posix()] = {
            "manifest_file_count": len(entries),
            "inventory_sha256": sha256(digest_input),
            "git_tree_identity_at_entry": BASE_NAMESPACE_TREES[namespace.as_posix()],
        }
    if set(result) != set(BASE_NAMESPACE_TREES) or any(x["manifest_file_count"] == 0 for x in result.values()):
        raise RuntimeError("manifest inventory does not cover all three authorized namespaces")
    return result


def _file_records() -> list[dict]:
    records = []
    seen = set()
    for subtree in ALLOWLIST:
        folder = ACTIVE_ROOT / subtree
        if not folder.is_dir():
            raise RuntimeError(f"authorized namespace missing: {subtree}")
        for path in sorted(folder.rglob("*")):
            if path.is_symlink():
                raise RuntimeError(f"symlink in authorized namespace; manual review required: {path}")
            if not path.is_file():
                continue
            relative = path.relative_to(ACTIVE_ROOT).as_posix()
            if exclusion_reason(relative) is not None:
                continue
            if relative in seen:
                raise RuntimeError(f"duplicate path in manifest inventory: {relative}")
            seen.add(relative)
            data = path.read_bytes()
            mode = stat.S_IMODE(path.stat().st_mode)
            records.append({
                "path": relative,
                "size": len(data),
                "sha256": sha256(data),
                "git_blob_sha1": git_blob_sha1(data),
                "git_mode": "100755" if mode & 0o111 else "100644",
            })
    return records


def _changed_scope() -> dict:
    changed = _porcelain_paths()
    outside = [path for path in changed if not within_allowlist(path)]
    if outside:
        raise RuntimeError(f"changed paths outside the three authorized namespaces: {outside}")
    excluded = [path for path in changed if exclusion_reason(path) is not None]
    unexpected_exclusions = [path for path in excluded if path not in EXPLICIT_ENVELOPE_EXCLUSIONS]
    if unexpected_exclusions:
        raise RuntimeError(f"unexpected excluded changed paths need review: {unexpected_exclusions}")
    return {
        "changed_paths_at_generation": len(changed),
        "changed_paths_outside_allowlist": 0,
        "changed_recovery_patch_sidecars_excluded": excluded,
        "allowed_active_root_subtrees": [p.as_posix() + "/**" for p in ALLOWLIST],
    }


def _recovery_sidecar_records() -> list[dict]:
    result = []
    for relative, (expected_size, expected_sha) in sorted(RECOVERY_SIDECARS.items()):
        path = active_path(relative)
        if not path.is_file():
            raise RuntimeError(f"expected preserved recovery sidecar missing: {relative}")
        data = path.read_bytes()
        if len(data) != expected_size or sha256(data) != expected_sha:
            raise RuntimeError(f"preserved recovery sidecar identity mismatch: {relative}")
        result.append({
            "path": relative,
            "size": len(data),
            "sha256": sha256(data),
            "manifest_included": False,
            "staged_or_published": False,
        })
    return result


def _cp02_history() -> dict:
    manifest_data = active_path(CP02_MANIFEST_REL).read_bytes()
    if sha256(manifest_data) != CP02_MANIFEST_SHA256:
        raise RuntimeError("accepted historical CP02-R1 manifest SHA-256 changed")
    pointer, _ = _read_json(CP02_POINTER_REL)
    if (pointer.get("manifest_path") != CP02_MANIFEST_REL.as_posix()
            or pointer.get("manifest_sha256") != CP02_MANIFEST_SHA256
            or pointer.get("self_hash_included") is not False):
        raise RuntimeError("historical CP02 current pointer no longer identifies accepted CP02-R1 manifest")
    return {
        "accepted_scope": "ACCEPTED_BOUNDED; isolated synthetic-development candidate only",
        "manifest_path": CP02_MANIFEST_REL.as_posix(),
        "manifest_size": len(manifest_data),
        "manifest_sha256": CP02_MANIFEST_SHA256,
        "current_pointer_preserved": CP02_POINTER_REL.as_posix(),
    }


def refresh_current_hashes() -> dict:
    """Refresh the existing register, adding the formerly omitted static/tool identities."""
    path = active_path(CURRENT_HASHES_REL)
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("hash_register_excludes_itself") is not True:
        raise RuntimeError("current hash register self-exclusion declaration is absent")
    identities = value.get("identities")
    if not isinstance(identities, list):
        raise RuntimeError("current hash register identity list is malformed")
    identity_paths = {x.get("path") for x in identities if isinstance(x, dict)}
    identity_paths.update({
        STATIC_CHECKS_REL.as_posix(),
        "scripts/parallel/p7_alerts_notifications/cp03_manifest.py",
    })
    refreshed = []
    for relative in sorted(identity_paths):
        if relative == CURRENT_HASHES_REL.as_posix():
            continue
        file_path = active_path(relative)
        if not file_path.is_file() or file_path.is_symlink():
            raise RuntimeError(f"cannot refresh identity for missing/non-regular file: {relative}")
        data = file_path.read_bytes()
        refreshed.append({"bytes": len(data), "path": relative, "sha256": sha256(data)})
    if len({x["path"] for x in refreshed}) != len(refreshed):
        raise RuntimeError("duplicate path while refreshing current hash register")
    value["identities"] = refreshed
    value["identity_count"] = len(refreshed)
    value["arena_session_date_utc"] = ARENA_SESSION_DATE_UTC
    value["purpose"] = (
        "Refreshed prepublication identity register for current CP03-R1 docs, frozen source/test files, "
        "manifest tooling, static checks, and R1 evidence. The hash register excludes itself; the current "
        "CP03 handoff envelope is separately self-excluded from its own inventory."
    )
    value["runtime_clock_alignment"] = (
        "Arena session date is 2026-12-14 UTC. The sandbox clock and preserved qualification record show "
        "2026-12-15 UTC; this discrepancy is recorded, not used to rewrite historical timestamps."
    )
    value["directive10_refresh"] = {
        "refreshed_at_utc": now_utc(),
        "snapshot": "prepublication at accepted CP02 entry HEAD",
        "stale_status_md_identity_refreshed": True,
        "static_checks_identity_added": True,
        "manifest_tool_identity_added": True,
        "hash_register_self_identity_included": False,
        "qualification_tests_rerun": False,
    }
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"CURRENT_HASH_REGISTER_PATH={CURRENT_HASHES_REL.as_posix()}")
    print(f"CURRENT_HASH_REGISTER_IDENTITY_COUNT={len(refreshed)}")
    print(f"CURRENT_HASH_REGISTER_SHA256={sha256(path.read_bytes())}")
    print("CURRENT_HASH_REGISTER_REFRESH=PASS")
    return value


def generate() -> dict:
    head, tree, parents = _verify_entry_base()
    if any(active_path(path).exists() for path in (MANIFEST_REL, SIDECAR_REL, VERIFY_REL, POINTER_REL)):
        raise RuntimeError("a CP03-R1 envelope artifact already exists; refusing to overwrite it")
    remote_observed_at = now_utc()
    remote = _remote_refs()
    if remote[EXECUTION_REF] != ENTRY_HEAD:
        raise RuntimeError(f"execution ref moved from accepted entry before scoped publication: {remote[EXECUTION_REF]}")
    if remote[OFFICIAL_REF] != ENTRY_HEAD:
        raise RuntimeError(f"official P7 ref moved from accepted CP02: {remote[OFFICIAL_REF]}")
    if remote[MAIN_REF] != EXPECTED_MAIN_HEAD:
        raise RuntimeError(f"main ref differs from the authenticated preflight identity: {remote[MAIN_REF]}")
    changed_scope = _changed_scope()
    preflight = _preflight_record()
    q, freeze, mutation, r1_coverage, source_bundle = verify_qualification()
    current_hashes = _current_hash_register()
    cp02 = _cp02_history()
    recovery_sidecars = _recovery_sidecar_records()
    records = _file_records()
    paths = {x["path"] for x in records}
    required_paths = {
        "docs/M3/parallel/P7-alerts-notifications/STATUS.md",
        "docs/M3/parallel/P7-alerts-notifications/STATUS.json",
        "docs/M3/parallel/P7-alerts-notifications/CHANGELOG.md",
        "docs/M3/parallel/P7-alerts-notifications/INTERFACE_REGISTER.md",
        "docs/M3/parallel/P7-alerts-notifications/SOURCE_INVENTORY.md",
        "docs/M3/parallel/P7-alerts-notifications/REQUIREMENT_MATRIX.csv",
        "docs/M3/parallel/P7-alerts-notifications/evidence/CP03/CP03_DESIGN.md",
        "docs/M3/parallel/P7-alerts-notifications/evidence/CP03/CP03_P7_T01_T13_CROSSWALK.md",
        CURRENT_HASHES_REL.as_posix(),
        STATIC_CHECKS_REL.as_posix(),
        "scripts/parallel/p7_alerts_notifications/cp03_manifest.py",
    }
    if missing := required_paths - paths:
        raise RuntimeError(f"required current docs/evidence missing from manifest inventory: {sorted(missing)}")
    if active_path(MANIFEST_REL).exists():
        raise RuntimeError("CP03-R1 manifest unexpectedly exists; refusing to overwrite an existing envelope")
    namespace_inventory = _namespace_records(records)
    runtime = q["runtime"]
    payload_index_tree = git("write-tree")
    manifest = {
        "schema": "p7-cp03-r1-handoff-manifest/1",
        "directive": "Directive 10 — P7_CP03_R1_FINAL_RECOVERY_AND_PUBLICATION",
        "checkpoint": "P7_CP03_R1_FINAL_RECOVERY_AND_PUBLICATION",
        "qualification_checkpoint": "P7_CP03_R1_FINITE_CORRECTION",
        "repository": REPOSITORY,
        "active_root": ACTIVE_PREFIX.as_posix(),
        "arena_session_date_utc": ARENA_SESSION_DATE_UTC,
        "sandbox_manifest_generation_time_utc": now_utc(),
        "clock_alignment": "The Arena session date is 2026-12-14 UTC; the sandbox clock is observed on 2026-12-15 UTC. Historical qualification timestamps are preserved verbatim.",
        "branch": BRANCH,
        "entry": {"head": ENTRY_HEAD, "tree": ENTRY_TREE, "parent": ENTRY_PARENT},
        "writer": {
            "branch": BRANCH,
            "base_head": head,
            "base_tree": tree,
            "base_parent": parents[0],
            "execution_ref": EXECUTION_REF,
            "execution_ref_head_at_generation": remote[EXECUTION_REF],
            "official_p7_ref": OFFICIAL_REF,
            "official_p7_ref_head_at_generation": remote[OFFICIAL_REF],
            "main_ref": MAIN_REF,
            "main_ref_head_at_generation": remote[MAIN_REF],
            "authenticated_remote_observed_at_utc": remote_observed_at,
            "commit_or_push_performed_by_generator": False,
        },
        "payload_index_tree_sha1_at_generation": payload_index_tree,
        "base_namespace_tree_identities": BASE_NAMESPACE_TREES,
        "namespace_inventory_identities": namespace_inventory,
        "post_publication_readback_policy": "Performed after push and reported at D10 turn closeout; intentionally outside this prepublication manifest envelope.",
        "publication": {
            "state_at_manifest_generation": "READY_FOR_SCOPED_PUBLICATION",
            "publication_ref_only": EXECUTION_REF,
            "non_force_push_only": True,
            "merge_or_pull_request": False,
            "official_ref_must_remain_at": ENTRY_HEAD,
            "independent_cp03_acceptance": "PENDING",
            "p7_t01_t13_full_control_acceptance": False,
            "candidate_commit_head_at_generation": None,
            "candidate_publication_readback_performed_at_generation": False,
        },
        "recovery": {
            "preflight_record": preflight,
            "classification": "SOURCE_AND_RUNTIME_SURVIVED",
            "all_eight_frozen_source_identities_verified": True,
            "source_recreated": False,
            "recovery_delta_applied": False,
            "attached_recovery_artifact_verified_but_not_used": ATTACHED_RECOVERY_ARTIFACT,
            "reason": "Source and approved runtime survived intact; the recovery delta was not applied and the qualification was not rerun.",
        },
        "runtime": {
            "classification": "BOUNDED_P7_PURE_PYTHON_DEVELOPMENT",
            "python_executable": runtime["python_executable"],
            "python_version": runtime["python"],
            "sqlite_version": runtime["sqlite"],
            "rfc8785_version": runtime["rfc8785"],
            "approved_rfc8785_wheel_sha256": runtime["approved_rfc8785_wheel_sha256"],
            "bytecode_writes_disabled_during_historical_qualification": runtime["bytecode_writes_disabled"],
            "qualification_rerun_during_directive10": False,
        },
        "qualification": {
            "record": QUALIFICATION_REL.as_posix(),
            "sha256": sha256(active_path(QUALIFICATION_REL).read_bytes()),
            "source_freeze": SOURCE_FREEZE_REL.as_posix(),
            "source_freeze_sha256": sha256(active_path(SOURCE_FREEZE_REL).read_bytes()),
            "mutation_report": MUTATION_REPORT_REL.as_posix(),
            "mutation_report_sha256": sha256(active_path(MUTATION_REPORT_REL).read_bytes()),
            "cp01_cp02_preserved_regression": "72/72 historical pass reused; not rerun by Directive 10",
            "cp03_controls": "32/32 historical pass reused",
            "cp03_r1_controls": "10/10 historical pass reused",
            "complete_dynamic_discovery": "114/114 historical pass reused",
            "causal_mutations": "11/11 historical pass reused; 33 phase JUnit records parsed; no tests rerun",
            "source_identities": source_bundle["source_identities"],
            "frozen_source_identity_count": 8,
            "source_freeze_arrays_identical": True,
            "r1_01_through_r1_05_test_discovery_and_mutation_coverage": r1_coverage,
            "static_checks_record": STATIC_CHECKS_REL.as_posix(),
            "current_hash_register": current_hashes,
            "qualification_timestamp_utc_preserved": q["recorded_at_utc"],
        },
        "historical_acceptance": {
            "cp01": "ACCEPTED_BOUNDED",
            "cp02": "ACCEPTED_BOUNDED",
            "cp02_r1_manifest": cp02,
            "cp02_scoped_current_pointer_preserved": CP02_POINTER_REL.as_posix(),
            "p7_t01_t13_full_control_acceptance": False,
        },
        "scope": {
            **changed_scope,
            "cp03_scope": "Isolated create-new-only synthetic SQLite outbox with finite R1 corrections.",
            "central_integration": False,
            "production_authority_or_policy": False,
            "production_storage_or_migration": False,
            "external_provider_or_network_call": False,
            "live_notification_or_device_receipt": False,
            "exactly_once_delivery": False,
            "cp04_or_cp05_started": False,
            "physical_actuation_or_qualification": False,
        },
        "packaging_exclusion_policy": PACKAGING_POLICY,
        "identity_excluded_paths": sorted(EXPLICIT_ENVELOPE_EXCLUSIONS),
        "preserved_untracked_recovery_sidecars": recovery_sidecars,
        "files": records,
        "entry_count": len(records),
        "total_bytes": sum(int(x["size"]) for x in records),
        "manifest_self_hash_included": False,
        "manifest_sha256_sidecar": SIDECAR_REL.as_posix(),
        "manifest_verification_record": VERIFY_REL.as_posix(),
        "current_manifest_pointer": POINTER_REL.as_posix(),
        "publication_readback_record": PUBLICATION_READBACK_REL.as_posix(),
    }
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    active_path(MANIFEST_REL).parent.mkdir(parents=True, exist_ok=True)
    active_path(MANIFEST_REL).write_bytes(data)
    digest = sha256(data)
    active_path(SIDECAR_REL).write_text(
        f"P7_CP03_R1_HANDOFF_MANIFEST_SHA256={digest}\n"
        "MANIFEST_SELF_HASH_INCLUDED=NO\n"
        f"MANIFEST_PATH={MANIFEST_REL.as_posix()}\n",
        encoding="utf-8",
    )
    pointer = {
        "schema": "p7-current-handoff-manifest-pointer/1",
        "checkpoint": "P7_CP03_R1_FINAL_RECOVERY_AND_PUBLICATION",
        "status": "CURRENT",
        "manifest_path": MANIFEST_REL.as_posix(),
        "manifest_sha256": digest,
        "entry_count": len(records),
        "self_hash_included": False,
        "historical_cp02_scoped_pointer_preserved": CP02_POINTER_REL.as_posix(),
        "authorized_execution_ref": EXECUTION_REF,
        "official_ref_hold": ENTRY_HEAD,
    }
    active_path(POINTER_REL).write_text(json.dumps(pointer, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def verify() -> dict:
    manifest_bytes = active_path(MANIFEST_REL).read_bytes()
    manifest = json.loads(manifest_bytes)
    digest = sha256(manifest_bytes)
    expected_sidecar = (
        f"P7_CP03_R1_HANDOFF_MANIFEST_SHA256={digest}\n"
        "MANIFEST_SELF_HASH_INCLUDED=NO\n"
        f"MANIFEST_PATH={MANIFEST_REL.as_posix()}\n"
    )
    if active_path(SIDECAR_REL).read_text(encoding="utf-8") != expected_sidecar:
        raise RuntimeError("CP03-R1 handoff manifest SHA-256 sidecar mismatch")
    pointer = json.loads(active_path(POINTER_REL).read_text(encoding="utf-8"))
    if (pointer.get("manifest_path") != MANIFEST_REL.as_posix()
            or pointer.get("manifest_sha256") != digest
            or pointer.get("self_hash_included") is not False
            or pointer.get("historical_cp02_scoped_pointer_preserved") != CP02_POINTER_REL.as_posix()):
        raise RuntimeError("CP03 current pointer does not identify the exact CP03-R1 manifest")
    if manifest.get("manifest_self_hash_included") is not False:
        raise RuntimeError("manifest self-hash exclusion declaration is not false")
    records = manifest.get("files", [])
    actual_records = _file_records()
    if records != actual_records:
        listed, actual = {x["path"] for x in records}, {x["path"] for x in actual_records}
        raise RuntimeError(
            "manifest entry identity/path-set mismatch: "
            f"unlisted={sorted(actual-listed)} stale={sorted(listed-actual)}"
        )
    if len(records) != manifest.get("entry_count") or sum(x["size"] for x in records) != manifest.get("total_bytes"):
        raise RuntimeError("manifest entry-count or total-byte reconciliation failed")
    if manifest.get("base_namespace_tree_identities") != BASE_NAMESPACE_TREES:
        raise RuntimeError("accepted base namespace tree identities mismatch")
    if manifest.get("packaging_exclusion_policy") != PACKAGING_POLICY:
        raise RuntimeError("lane-local packaging exclusion policy changed")
    if set(manifest.get("identity_excluded_paths", [])) != EXPLICIT_ENVELOPE_EXCLUSIONS:
        raise RuntimeError("manifest envelope/recovery exclusion list mismatch")
    if any(exclusion_reason(x["path"]) for x in records):
        raise RuntimeError("a lane-local excluded path appears in the manifest inventory")
    path_set = {x["path"] for x in records}
    if any(path in path_set for path in EXPLICIT_ENVELOPE_EXCLUSIONS):
        raise RuntimeError("recursive manifest envelope or recovery patch appears in payload inventory")
    if manifest.get("scope", {}).get("changed_paths_outside_allowlist") != 0:
        raise RuntimeError("manifest does not prove zero changed paths outside the allowlist")
    if len(manifest.get("namespace_inventory_identities", {})) != 3:
        raise RuntimeError("manifest does not bind all three authorized namespace inventories")
    q, freeze, mutation, r1, source_bundle = verify_qualification()
    hashes = _current_hash_register()
    if hashes != manifest.get("qualification", {}).get("current_hash_register"):
        raise RuntimeError("manifest current hash register identity mismatch")
    if r1 != manifest.get("qualification", {}).get("r1_01_through_r1_05_test_discovery_and_mutation_coverage"):
        raise RuntimeError("manifest R1-01 through R1-05 evidence map mismatch")
    preflight = _preflight_record()
    if preflight != manifest.get("recovery", {}).get("preflight_record"):
        raise RuntimeError("manifest recovery preflight identity mismatch")
    cp02 = _cp02_history()
    if cp02 != manifest.get("historical_acceptance", {}).get("cp02_r1_manifest"):
        raise RuntimeError("manifest accepted CP02 history binding mismatch")
    scope = _changed_scope()
    if (scope["changed_paths_outside_allowlist"] != 0
            or scope["allowed_active_root_subtrees"] != manifest["scope"]["allowed_active_root_subtrees"]):
        raise RuntimeError("current changed-path allowlist differs from manifest declaration")
    sidecars = _recovery_sidecar_records()
    if sidecars != manifest.get("preserved_untracked_recovery_sidecars"):
        raise RuntimeError("preserved recovery patch sidecar identity/status mismatch")
    namespaces = _namespace_records(records)
    if namespaces != manifest.get("namespace_inventory_identities"):
        raise RuntimeError("namespace inventory path count/digest mismatch")
    report = {
        "schema": "p7-cp03-r1-manifest-verification/1",
        "verification_status": "PASS",
        "manifest_path": MANIFEST_REL.as_posix(),
        "manifest_sha256": digest,
        "entry_count": len(records),
        "total_bytes": sum(x["size"] for x in records),
        "all_entries_verified": "size, SHA-256, Git blob SHA-1, and file mode",
        "namespace_inventory_count": 3,
        "namespace_inventory_identities": namespaces,
        "accepted_base_namespace_tree_identities": BASE_NAMESPACE_TREES,
        "changed_paths_outside_allowlist": 0,
        "recovery_patch_sidecars_preserved_but_excluded": len(sidecars),
        "cache_bytecode_database_venv_and_sensitive_exclusions_checked": True,
        "current_hash_register_stale_status_hash_refreshed": True,
        "current_hash_register_static_checks_and_manifest_tool_registered": True,
        "historical_frozen_sources_verified": len(source_bundle["source_identities"]),
        "historical_qualification_reused_without_rerun": True,
        "r1_control_names_verified_in_dedicated_and_complete_junit": 10,
        "all_mutation_phase_junit_and_raw_capture_identities_parsed": r1["all_campaign_phase_junit_and_raw_capture_identities_checked"],
        "r1_mutant_phase_junit_records_independently_parsed": 15,
        "all_mutants_assertion_only_and_source_restored": True,
        "manifest_self_hash_included": False,
        "cp02_pointer_preserved": CP02_POINTER_REL.as_posix(),
        "publication_state_at_generation": manifest["publication"]["state_at_manifest_generation"],
        "post_push_namespace_tree_readback": "Verified separately after push; exact remote ref and subtree OIDs are in the D10 turn-closeout result.",
        "verified_at_sandbox_utc": now_utc(),
        "clock_note": manifest["clock_alignment"],
    }
    active_path(VERIFY_REL).write_text(
        "P7_CP03_R1_HANDOFF_MANIFEST_VERIFICATION\n"
        + json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"CP03_R1_MANIFEST_PATH={MANIFEST_REL.as_posix()}")
    print(f"CP03_R1_MANIFEST_SHA256={digest}")
    print(f"CP03_R1_MANIFEST_ENTRY_COUNT={len(records)}")
    print(f"CP03_R1_MANIFEST_TOTAL_BYTES={report['total_bytes']}")
    print("CP03_R1_NAMESPACE_INVENTORIES=3/3")
    print("CP03_R1_R1_01_TO_05_DISCOVERY=10/10")
    print("CP03_R1_COMPLETE_DISCOVERY_HISTORICAL=114/114 (not rerun)")
    print("CP03_R1_MUTATIONS_HISTORICAL=11/11 (33 phase JUnit records parsed; not rerun)")
    print("CP03_R1_MANIFEST_VERIFICATION=PASS")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-current-hashes", action="store_true", help="refresh current_hashes.json before envelope generation")
    parser.add_argument("--generate", action="store_true", help="generate the prepublication CP03-R1 envelope")
    parser.add_argument("--verify-only", action="store_true", help="verify an existing envelope; never runs qualification")
    args = parser.parse_args(argv)
    try:
        modes = sum((args.refresh_current_hashes, args.generate, args.verify_only))
        if modes != 1:
            parser.error("choose exactly one of --refresh-current-hashes, --generate, or --verify-only")
        if args.refresh_current_hashes:
            refresh_current_hashes()
            return 0
        if args.generate:
            generate()
        result = verify()
        return 0 if result.get("verification_status") == "PASS" else 1
    except Exception as exc:
        print(f"CP03_R1_MANIFEST_FAILURE={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
