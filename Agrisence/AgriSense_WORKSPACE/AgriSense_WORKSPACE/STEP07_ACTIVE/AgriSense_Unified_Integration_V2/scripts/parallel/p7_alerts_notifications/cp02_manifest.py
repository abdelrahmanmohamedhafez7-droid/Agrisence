"""Generate and verify the current bounded CP02-R1 handoff identity envelope.

The versioned R1 manifest preserves the pre-R1 CP02 manifest/evidence and lists
the active P7 docs/scripts/tests payload. A small CURRENT pointer disambiguates
the current manifest; generated/runtime and sensitive-material paths are excluded
by lane-local rules, and both recovery exports remain byte-checked, untracked,
and excluded from publication.
"""
from __future__ import annotations

import hashlib
import json
import os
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
MANIFEST_REL = Path("docs/M3/parallel/P7-alerts-notifications/evidence/CP02/CP02_R1_HANDOFF_MANIFEST.json")
SIDECAR_REL = Path("docs/M3/parallel/P7-alerts-notifications/evidence/CP02/CP02_R1_HANDOFF_MANIFEST_SHA256.txt")
VERIFY_REL = Path("docs/M3/parallel/P7-alerts-notifications/evidence/CP02/CP02_R1_MANIFEST_VERIFICATION.txt")
POSTPUB_REL = Path("docs/M3/parallel/P7-alerts-notifications/evidence/CP02/CP02_R1_PUBLICATION_READBACK.txt")
CURRENT_POINTER_REL = Path("docs/M3/parallel/P7-alerts-notifications/evidence/CP02/CURRENT_HANDOFF_MANIFEST.json")
HISTORICAL_MANIFEST_IDENTITIES = {
    "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/CP02_HANDOFF_MANIFEST.json":
        "cc4af2b5cdd87a8fb02e8cb324c14be5c3ecb9f64df1016cfe99f553ed6545e3",
    "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/CP02_HANDOFF_MANIFEST_SHA256.txt":
        "28d796f0e409b003bc47b7a5052199bbfab96e00847f9c202a063d420e07b6aa",
    "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/CP02_MANIFEST_VERIFICATION.txt":
        "15007038cee14981c0ef846fe792e6557b22e8f5307e68372cd8674ea8b908b0",
}
EXPECTED_BASE_HEAD = "09c9a5cc4441e54886e920a12a42e2679e54b733"
EXPECTED_BRANCH = "arena/f1a30657-agrisence"
PACKAGING_TOOL_REL = "scripts/parallel/p7_alerts_notifications/cp02_manifest.py"
HISTORICAL_PACKAGING_TOOL_BYTES = 33849
HISTORICAL_PACKAGING_TOOL_SHA256 = "4d715ba7994ebfa362bcdfc469adc7e09bce05968261f7a386be97f3b35d0171"
AUTHORITATIVE_UTC_DATE = "2026-12-14"
OFFICIAL_REF = "refs/heads/parallel/p7-g04-alerts-notifications"
EXECUTION_REF = "refs/heads/arena/f1a30657-agrisence"
EXPECTED_RECOVERY = {
    "docs/M3/parallel/P7-alerts-notifications/evidence/R1/R1_RECOVERY_EXPORT.patch":
        "c3a72514efc55ed55335dacfe360d4a26f36489cb9e11bb7557d1a8ce56d701b",
    "docs/M3/parallel/P7-alerts-notifications/evidence/R1/R1_FINAL_QUALIFICATION_RECOVERY_EXPORT.patch":
        "801d1e840f4a8578cde34614d4ada0f5b1adf78fc077d4fe1c70fe5d6b825a44",
}
ALLOWLIST = (
    Path("docs/M3/parallel/P7-alerts-notifications"),
    Path("scripts/parallel/p7_alerts_notifications"),
    Path("tests/parallel/p7_alerts_notifications"),
)
EXCLUDED_ACTIVE_PATHS = {
    str(MANIFEST_REL), str(SIDECAR_REL), str(VERIFY_REL), str(POSTPUB_REL),
    str(CURRENT_POINTER_REL),
    *EXPECTED_RECOVERY.keys(),
}
# Packaging-only exclusions. Keep these lane-local: repository ignore rules are
# deliberately untouched, and raw qualification logs remain eligible evidence.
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
PACKAGING_EXCLUSION_POLICY = {
    "scope": "lane-local CP02 handoff inventory only; repository ignore configuration unchanged",
    "excluded_directory_components": sorted(EXCLUDED_DIRECTORY_COMPONENTS),
    "excluded_file_suffixes": sorted(EXCLUDED_FILE_SUFFIXES),
    "excluded_exact_filenames": sorted(EXCLUDED_EXACT_FILENAMES),
    "excluded_filename_prefixes": list(EXCLUDED_FILENAME_PREFIXES),
    "excluded_filename_markers": list(EXCLUDED_FILENAME_MARKERS),
    "excluded_database_sidecars": ["-wal", "-shm", "-journal"],
    "explicit_manifest_and_recovery_paths": sorted(EXCLUDED_ACTIVE_PATHS),
    "raw_qualification_logs_preserved": True,
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO_ROOT, text=True).rstrip("\r\n")


def _git_mode(path: Path, active_relative: str) -> str:
    file_mode = stat.S_IMODE(path.stat().st_mode)
    return "100755" if file_mode & 0o111 else "100644"


def _current_remote_refs() -> dict[str, str]:
    refs = {}
    for ref in (OFFICIAL_REF, EXECUTION_REF):
        output = _git("ls-remote", "--heads", "origin", ref)
        matching = [line for line in output.splitlines() if line.strip()]
        if len(matching) != 1:
            raise RuntimeError(f"expected one authenticated remote readback for {ref}, got {matching}")
        oid, observed_ref = matching[0].split("\t", 1)
        if observed_ref != ref:
            raise RuntimeError(f"remote readback path mismatch: expected {ref}, got {observed_ref}")
        refs[ref] = oid
    return refs


def _changed_paths() -> list[str]:
    output = _git("status", "--porcelain=v1", "--untracked-files=all")
    normalized = []
    for line in output.splitlines():
        if not line:
            continue
        path_text = line[3:]
        if " -> " in path_text:
            path_text = path_text.split(" -> ", 1)[1]
        path = Path(path_text)
        try:
            relative = str(path.relative_to(ACTIVE_PREFIX))
        except ValueError:
            relative = str(path)
        normalized.append(relative)
    return sorted(normalized)


def _within_allowlist(active_relative: str) -> bool:
    path = Path(active_relative)
    return any(path == allowed or allowed in path.parents for allowed in ALLOWLIST)


def _excluded_path_reason(active_relative: str) -> str | None:
    """Return the lane-local packaging exclusion reason for one relative path."""
    if active_relative in EXCLUDED_ACTIVE_PATHS:
        return "manifest or recovery sidecar"
    path = Path(active_relative)
    parts = tuple(part.casefold() for part in path.parts)
    if any(part in EXCLUDED_DIRECTORY_COMPONENTS for part in parts[:-1]):
        return "generated/runtime, virtual-environment, or sensitive directory"
    if not parts:
        return None
    filename = parts[-1]
    if (filename in EXCLUDED_EXACT_FILENAMES
            or any(filename.startswith(prefix) for prefix in EXCLUDED_FILENAME_PREFIXES)
            or any(marker in filename for marker in EXCLUDED_FILENAME_MARKERS)):
        return "credential or sensitive-material filename"
    if filename.endswith(("-wal", "-shm", "-journal")):
        return "temporary SQLite database sidecar"
    if any(filename.endswith(suffix) for suffix in EXCLUDED_FILE_SUFFIXES):
        return "generated/runtime, temporary-database, or sensitive-material suffix"
    return None


def _file_records() -> list[dict[str, object]]:
    records = []
    for subtree in ALLOWLIST:
        directory = ACTIVE_ROOT / subtree
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*")):
            if path.is_symlink():
                continue
            if not path.is_file():
                continue
            relative = path.relative_to(ACTIVE_ROOT).as_posix()
            if _excluded_path_reason(relative) is not None:
                continue
            data = path.read_bytes()
            records.append({
                "path": relative,
                "bytes": len(data),
                "sha256": _sha256(data),
                "git_blob_sha1": _git_blob_sha1(data),
                "git_mode": _git_mode(path, relative),
            })
    return records


def _source_identities() -> list[dict[str, object]]:
    paths = (
        "scripts/parallel/p7_alerts_notifications/adapter.py",
        "scripts/parallel/p7_alerts_notifications/r1_seams.py",
        "scripts/parallel/p7_alerts_notifications/cp02_lifecycle.py",
        "scripts/parallel/p7_alerts_notifications/cp02_mutation_probe.py",
        "scripts/parallel/p7_alerts_notifications/cp02_qualification.py",
        "scripts/parallel/p7_alerts_notifications/cp02_manifest.py",
        "scripts/parallel/p7_alerts_notifications/run_tests.py",
        "tests/parallel/p7_alerts_notifications/test_adapter.py",
        "tests/parallel/p7_alerts_notifications/test_r1_seams.py",
        "tests/parallel/p7_alerts_notifications/test_cp02_lifecycle.py",
        "tests/parallel/p7_alerts_notifications/test_cp02_r1.py",
        "tests/parallel/p7_alerts_notifications/fixtures/cp02_source_inventory_v1.json",
        "tests/parallel/p7_alerts_notifications/fixtures/cp02_disease_inference_completed_v1.json",
    )
    records = []
    for relative in paths:
        data = (ACTIVE_ROOT / relative).read_bytes()
        records.append({"path": relative, "bytes": len(data), "sha256": _sha256(data),
                        "git_blob_sha1": _git_blob_sha1(data)})
    return records


def _qualification_identity_reconciliation(execution: dict[str, object]) -> dict[str, object]:
    """Preserve the historical 13-file freeze while isolating this later packaging edit."""
    freeze = execution.get("frozen_source_identities")
    if (not isinstance(freeze, dict) or freeze.get("matched") is not True
            or freeze.get("file_count") != 13):
        raise RuntimeError("13-file historical source identity gate is not matched")
    before = _load_frozen_identity_capture(
        freeze.get("before"), "P7_CP02_R1_SOURCE_FREEZE_BEFORE_HISTORICAL_AND_COMPLETE_SUITES",
    )
    after = _load_frozen_identity_capture(
        freeze.get("after"), "P7_CP02_R1_SOURCE_IDENTITY_READBACK_AFTER_FINAL_COMPLETE_SUITE",
    )
    current = _source_identities()
    if (before != after or before != freeze.get("identities")
            or len(before) != 13 or len(current) != 13):
        raise RuntimeError("historical before/after 13-file source identity captures disagree")
    before_by_path = {item.get("path"): item for item in before}
    current_by_path = {item.get("path"): item for item in current}
    if len(before_by_path) != 13 or set(before_by_path) != set(current_by_path):
        raise RuntimeError("historical and current source identity path inventories differ")
    historical_tool = before_by_path.get(PACKAGING_TOOL_REL)
    current_tool = current_by_path.get(PACKAGING_TOOL_REL)
    if (not isinstance(historical_tool, dict) or not isinstance(current_tool, dict)
            or historical_tool.get("bytes") != HISTORICAL_PACKAGING_TOOL_BYTES
            or historical_tool.get("sha256") != HISTORICAL_PACKAGING_TOOL_SHA256
            or historical_tool == current_tool):
        raise RuntimeError("post-qualification manifest-tool identity is not the recorded packaging-only revision")
    unchanged_paths = sorted(set(before_by_path) - {PACKAGING_TOOL_REL})
    changed = [path for path in unchanged_paths if before_by_path[path] != current_by_path[path]]
    if changed:
        raise RuntimeError(f"qualified source/test identities changed after historical run: {changed}")
    return {
        "historical_frozen_file_count": len(before),
        "historical_before_after_captures_match": True,
        "unchanged_current_qualification_source_test_count": len(unchanged_paths),
        "unchanged_current_qualification_source_test_identities_match": True,
        "fresh_candidate_test_execution_claimed": False,
        "post_qualification_packaging_tool_revision": {
            "path": PACKAGING_TOOL_REL,
            "scope": "lane-local handoff inventory exclusions only",
            "historical_frozen_identity": historical_tool,
            "current_identity": current_tool,
            "candidate_lifecycle_or_test_source_changed": False,
            "fresh_qualification_rerun_performed": False,
        },
    }


def _verify_captured_file(record: dict[str, object], label: str) -> Path:
    relative = record.get("path")
    if not isinstance(relative, str):
        raise RuntimeError(f"{label}: missing evidence path")
    path = (ACTIVE_ROOT / relative).resolve()
    try:
        path.relative_to(ACTIVE_ROOT.resolve())
    except ValueError as exc:
        raise RuntimeError(f"{label}: evidence path escapes the active root: {relative}") from exc
    if not path.is_file():
        raise RuntimeError(f"{label}: missing evidence file: {relative}")
    data = path.read_bytes()
    if record.get("bytes") != len(data) or record.get("sha256") != _sha256(data):
        raise RuntimeError(f"{label}: evidence byte count or SHA-256 mismatch: {relative}")
    return path


def _load_frozen_identity_capture(relative: str, expected_header: str) -> list[dict[str, object]]:
    path = _verify_captured_file({"path": relative,
                                  "bytes": (ACTIVE_ROOT / relative).stat().st_size,
                                  "sha256": _sha256((ACTIVE_ROOT / relative).read_bytes())},
                                 "frozen source identity capture")
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != expected_header:
        raise RuntimeError(f"frozen source identity capture header mismatch: {relative}")
    try:
        return json.loads("\n".join(lines[2:]))
    except (IndexError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"invalid frozen source identity capture: {relative}") from exc


def _verify_execution_bundle(execution: dict[str, object], execution_path: Path) -> dict[str, object]:
    if (execution.get("overall_status") != "PASS"
            or execution.get("checkpoint") != "P7_CP02_R1_FINITE_CORRECTION"
            or execution.get("runtime_classification") != "BOUNDED_P7_PURE_PYTHON_DEVELOPMENT"
            or execution.get("python_executable") != "/tmp/p7-r1-final-qualification/venv/bin/python"
            or execution.get("python_version") != "3.11.2"
            or execution.get("rfc8785_version") != "0.1.4"
            or execution.get("rfc8785_wheel_sha256") != "520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48"):
        raise RuntimeError("execution summary identity/runtime/status gate failed")
    if execution_path.resolve() != (ACTIVE_ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/R1/execution/execution-summary.json").resolve():
        raise RuntimeError("execution summary is not at the authorized CP02-R1 path")

    suites = (
        ("cp01_preserved_45_regression", 45),
        ("cp02_c01_c20_controls", 20),
        ("cp02_r1_finite_correction_controls", 7),
        ("preserved_historical_dedicated_suite", 65),
        ("final_complete_suite", 72),
    )
    counts = execution.get("qualification_counts", {})
    if not isinstance(counts, dict):
        raise RuntimeError("execution summary qualification_counts is malformed")
    count_keys = {
        "cp01_preserved_45_regression": "cp01_nodes",
        "cp02_c01_c20_controls": "cp02_nodes",
        "cp02_r1_finite_correction_controls": "r1_control_nodes",
        "preserved_historical_dedicated_suite": "historical_dedicated_nodes",
        "final_complete_suite": "final_complete_nodes",
    }
    if any(counts.get(key) != 0 for key in
           ("final_failures", "final_errors", "final_skipped", "final_process_exit_code")):
        raise RuntimeError("execution summary final complete-suite counts are not all passing")
    for key, expected_nodes in suites:
        result = execution.get(key)
        if not isinstance(result, dict):
            raise RuntimeError(f"execution summary is missing suite record: {key}")
        junit_record = result.get("junit")
        if not isinstance(junit_record, dict):
            raise RuntimeError(f"execution summary is missing JUnit record: {key}")
        junit_path = _verify_captured_file(junit_record, f"{key} JUnit")
        xml_root = ET.parse(junit_path).getroot()
        xml_counts = {
            "tests": int(xml_root.attrib.get("tests", "0")),
            "failures": int(xml_root.attrib.get("failures", "0")),
            "errors": int(xml_root.attrib.get("errors", "0")),
            "skipped": int(xml_root.attrib.get("skipped", "0")),
        }
        actual_case_count = len(xml_root.findall("testcase"))
        if (xml_counts != {"tests": expected_nodes, "failures": 0, "errors": 0, "skipped": 0}
                or actual_case_count != expected_nodes
                or len(junit_record.get("node_ids", [])) != expected_nodes
                or len(set(junit_record.get("node_ids", []))) != expected_nodes
                or any(junit_record.get(key) != value for key, value in xml_counts.items())
                or result.get("process_exit_code") != 0
                or counts.get(count_keys[key]) != expected_nodes):
            raise RuntimeError(f"independent JUnit/count readback failed for {key}: {xml_counts}")
        _verify_captured_file(result.get("stdout", {}), f"{key} stdout")
        _verify_captured_file(result.get("stderr", {}), f"{key} stderr")

    mutation_run = execution.get("causal_mutation_campaigns")
    if not isinstance(mutation_run, dict) or mutation_run.get("process_exit_code") != 0:
        raise RuntimeError("CP02-R1 mutation-driver process did not pass")
    _verify_captured_file(mutation_run.get("stdout", {}), "mutation-driver stdout")
    _verify_captured_file(mutation_run.get("stderr", {}), "mutation-driver stderr")
    report_summary = mutation_run.get("report")
    if not isinstance(report_summary, dict):
        raise RuntimeError("execution summary is missing structured mutation-report identity")
    report_path = _verify_captured_file(report_summary, "structured mutation report")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    campaigns = report.get("campaigns", [])
    if (report.get("overall_status") != "PASS" or report.get("campaign_count") != 8
            or report.get("campaigns_passed") != 8 or len(campaigns) != 8
            or report_summary.get("campaign_count") != 8
            or report_summary.get("campaigns_passed") != 8
            or report_summary.get("overall_status") != "PASS"
            or report.get("source_sha256_after_all_restores") != _sha256(
                (ACTIVE_ROOT / "scripts/parallel/p7_alerts_notifications/cp02_lifecycle.py").read_bytes()
            )):
        raise RuntimeError("structured mutation report summary/source identity is not PASS")
    campaign_names = set()
    for campaign in campaigns:
        name = campaign.get("name")
        if name in campaign_names or campaign.get("status") != "PASS":
            raise RuntimeError(f"duplicate or non-passing mutation campaign: {name}")
        campaign_names.add(name)
        if (campaign.get("source_sha256_original") != campaign.get("source_sha256_restored")
                or campaign.get("exact_byte_restoration") is not True):
            raise RuntimeError(f"mutation source restoration failed: {name}")
        target_suffix = campaign.get("target_node", "").split(".")[-1]
        for phase in ("baseline", "mutant", "restored"):
            result = campaign.get(phase)
            if not isinstance(result, dict):
                raise RuntimeError(f"missing {phase} evidence for mutation campaign {name}")
            junit = result.get("junit", {})
            if not isinstance(junit, dict):
                raise RuntimeError(f"missing {phase} JUnit for mutation campaign {name}")
            path = _verify_captured_file(junit, f"{name} {phase} JUnit")
            xml_root = ET.parse(path).getroot()
            counts_for_phase = tuple(int(xml_root.attrib.get(key, "0")) for key in
                                     ("tests", "failures", "errors", "skipped"))
            expected = (1, 0, 0, 0) if phase != "mutant" else (1, 1, 0, 0)
            if (counts_for_phase != expected or len(xml_root.findall("testcase")) != 1
                    or result.get("process_exit_code") != (1 if phase == "mutant" else 0)):
                raise RuntimeError(f"{name} {phase} JUnit/exit evidence mismatch: {counts_for_phase}")
            if phase == "mutant":
                if (junit.get("failure_types") != ["AssertionError"]
                        or junit.get("error_types") != []
                        or not any(target_suffix in item for item in junit.get("case_ids", []))):
                    raise RuntimeError(f"{name} mutant did not produce one intended assertion-only failure")
            _verify_captured_file(result.get("stdout", {}), f"{name} {phase} stdout")
            _verify_captured_file(result.get("stderr", {}), f"{name} {phase} stderr")
    expected_campaigns = {
        "deduplication_bypass", "recovery_false_clear_bypass", "trusted_scope_authorization_bypass",
        "source_clock_ordering_bypass", "fixture_time_consistency_bypass",
        "mapping_source_version_bypass", "consumer_incident_scope_filter_bypass",
        "consumer_aggregate_scope_filter_bypass",
    }
    if campaign_names != expected_campaigns:
        raise RuntimeError(f"mutation campaign inventory mismatch: {sorted(campaign_names)}")

    _qualification_identity_reconciliation(execution)
    return report


def _verify_recovery_sidecars() -> list[dict[str, object]]:
    records = []
    porcelain = _git("status", "--porcelain=v1", "--untracked-files=all").splitlines()
    for relative, expected_sha in EXPECTED_RECOVERY.items():
        path = ACTIVE_ROOT / relative
        data = path.read_bytes()
        actual_sha = _sha256(data)
        if actual_sha != expected_sha:
            raise RuntimeError(f"historical recovery sidecar identity changed: {relative}")
        repo_relative = str(ACTIVE_PREFIX / relative)
        matching_status = [line for line in porcelain if line[3:] == repo_relative]
        if len(matching_status) != 1 or not matching_status[0].startswith("?? "):
            raise RuntimeError(
                f"historical recovery sidecar is not exactly untracked/unstaged: {relative}: {matching_status}"
            )
        records.append({"path": relative, "bytes": len(data), "sha256": actual_sha,
                        "tracked_or_staged": False, "manifest_included": False,
                        "git_status": "??"})
    return records


def _verify_historical_manifest_artifacts() -> list[dict[str, object]]:
    records = []
    for relative, expected_sha in HISTORICAL_MANIFEST_IDENTITIES.items():
        path = ACTIVE_ROOT / relative
        data = path.read_bytes()
        actual_sha = _sha256(data)
        if actual_sha != expected_sha:
            raise RuntimeError(f"historical pre-R1 manifest evidence changed: {relative}")
        records.append({
            "path": relative,
            "bytes": len(data),
            "sha256": actual_sha,
            "preserved_byte_identically": True,
        })
    return records


def generate() -> dict:
    branch = _git("branch", "--show-current")
    head = _git("rev-parse", "HEAD")
    if branch != EXPECTED_BRANCH or head != EXPECTED_BASE_HEAD:
        raise RuntimeError(f"manifest base mismatch: branch={branch} head={head}")
    refs = _current_remote_refs()
    if refs.get(OFFICIAL_REF) != EXPECTED_BASE_HEAD or refs.get(EXECUTION_REF) != EXPECTED_BASE_HEAD:
        raise RuntimeError(f"protected remote refs moved before CP02 publication: {refs}")
    changed = _changed_paths()
    outside = [path for path in changed if not _within_allowlist(path)]
    if outside:
        raise RuntimeError(f"changed paths outside CP02 allowlist: {outside}")
    recovery = _verify_recovery_sidecars()
    historical_manifest = _verify_historical_manifest_artifacts()
    execution_path = ACTIVE_ROOT / "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/R1/execution/execution-summary.json"
    if not execution_path.is_file():
        raise RuntimeError("final CP02-R1 execution summary is missing")
    execution = json.loads(execution_path.read_text(encoding="utf-8"))
    _verify_execution_bundle(execution, execution_path)
    identity_reconciliation = _qualification_identity_reconciliation(execution)
    counts = execution.get("qualification_counts", {})
    mutations = execution.get("causal_mutation_campaigns", {}).get("report", {})
    if (execution.get("overall_status") != "PASS"
            or execution.get("checkpoint") != "P7_CP02_R1_FINITE_CORRECTION"
            or counts.get("cp01_nodes") != 45
            or counts.get("cp02_nodes") != 20
            or counts.get("r1_control_nodes") != 7
            or counts.get("historical_dedicated_nodes") != 65
            or counts.get("final_complete_nodes") != 72
            or counts.get("final_failures") != 0
            or counts.get("final_errors") != 0
            or counts.get("final_skipped") != 0
            or counts.get("final_process_exit_code") != 0
            or mutations.get("campaign_count") != 8
            or mutations.get("campaigns_passed") != 8
            or mutations.get("overall_status") != "PASS"
            or execution.get("frozen_source_identities", {}).get("matched") is not True):
        raise RuntimeError("one or more mandatory CP02-R1 qualification gates are not PASS")

    manifest = {
        "schema": "p7-cp02-r1-handoff-manifest/1",
        "checkpoint": "P7_CP02_R1_FINITE_CORRECTION",
        "directive": "Directive 07 — P7_CP02_R1_FINAL_RECOVERY_AND_PUBLICATION",
        "qualification_checkpoint": "P7_CP02_R1_FINITE_CORRECTION",
        "generated_on_utc_date": AUTHORITATIVE_UTC_DATE,
        "timestamp_note": "UTC date follows system context; exact wall-clock time intentionally omitted.",
        "status": "CP02_R1_QUALIFIED_PENDING_PUBLICATION_READBACK_AND_INDEPENDENT_CENTRAL_REVIEW",
        "repository": "abdelrahmanmohamedhafez7-droid/Agrisence",
        "writer": {
            "branch": branch,
            "base_head": head,
            "base_tree": _git("rev-parse", "HEAD^{tree}"),
            "execution_ref": EXECUTION_REF,
            "official_p7_ref": OFFICIAL_REF,
            "execution_ref_head_at_generation": refs.get(EXECUTION_REF),
            "official_p7_ref_head_at_generation": refs.get(OFFICIAL_REF),
            "commit_or_push_performed_by_generator": False,
        },
        "directive06_authorization": {
            "disposition": "P7_CP02_R1_CORRECTION_REQUIRED",
            "checkpoint": "P7_CP02_R1_FINITE_CORRECTION",
            "commit_and_publication_allowed_after_all_gates": True,
            "publication_ref_only": EXECUTION_REF,
            "official_p7_ref_must_remain_at_cp01": True,
            "cp03_cp04_cp05_authorized": False,
        },
        "directive07_recovery_and_publication": {
            "workspace_preflight": "B_SOURCE_SURVIVED_RUNTIME_LOST",
            "recovery_delta_applied": False,
            "historical_qualification_reused": True,
            "fresh_cp02_test_execution_claimed": False,
            "authorized_publication_ref_only": EXECUTION_REF,
            "force_push_authorized": False,
            "official_p7_ref_must_remain_at_cp01": True,
            "cp03_cp04_cp05_authorized": False,
        },
        "cp01_independent_acceptance": {
            "decision": "ACCEPTED_BOUNDED",
            "head": EXPECTED_BASE_HEAD,
            "record": "docs/M3/parallel/P7-alerts-notifications/evidence/CP01/INDEPENDENT_CENTRAL_ACCEPTANCE.json",
            "central_reran_cp01_tests": False,
        },
        "cp02_independent_acceptance": {
            "decision": "PENDING_CP02_R1_INDEPENDENT_REVIEW",
            "central_reran_cp02_r1_suite": False,
        },
        "preserved_pre_r1_manifest_artifacts": historical_manifest,
        "scope": {
            "active_root_relative_allowlist": [str(path) + "/**" for path in ALLOWLIST],
            "candidate": "isolated synthetic-only incident lifecycle using local SQLite fixture persistence",
            "production_policy_approved": False,
            "production_authority_implemented": False,
            "production_storage_qualified": False,
            "notification_delivery_or_cp03_outbox": False,
            "cp03_cp04_cp05_authorized": False,
            "p7_t01_t13_full_control_pass_claimed": False,
        },
        "runtime": {
            "classification": "BOUNDED_P7_PURE_PYTHON_DEVELOPMENT",
            "python_executable": execution["python_executable"],
            "python_version": execution["python_version"],
            "rfc8785_version": execution["rfc8785_version"],
            "rfc8785_wheel_sha256": execution["rfc8785_wheel_sha256"],
        },
        "qualification": {
            "execution_summary": "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/R1/execution/execution-summary.json",
            "cp01_preserved_45_nodes": counts["cp01_nodes"],
            "cp02_preserved_c01_c20_nodes": counts["cp02_nodes"],
            "cp02_r1_correction_controls": counts["r1_control_nodes"],
            "historical_dedicated_65_nodes": counts["historical_dedicated_nodes"],
            "final_complete_nodes": counts["final_complete_nodes"],
            "r1_causal_mutations_passed": mutations["campaigns_passed"],
            "final_failures": counts["final_failures"],
            "final_errors": counts["final_errors"],
            "final_skipped": counts["final_skipped"],
            "final_process_exit_code": counts["final_process_exit_code"],
            "frozen_source_matched": execution["frozen_source_identities"]["matched"],
        },

        "source_identities": _source_identities(),
        "qualification_identity_reconciliation": identity_reconciliation,
        "index_tree_sha1_at_generation": _git("write-tree"),
        "identity_excluded_paths": sorted(EXCLUDED_ACTIVE_PATHS),
        "packaging_exclusion_policy": PACKAGING_EXCLUSION_POLICY,
        "preserved_untracked_recovery_sidecars": recovery,
        "changed_paths_outside_allowlist": [],
        "files": _file_records(),
        "manifest_self_hash_included": False,
        "manifest_sha256_sidecar": str(SIDECAR_REL),
        "manifest_verification_record": str(VERIFY_REL),
        "current_manifest_pointer": str(CURRENT_POINTER_REL),
        "publication_readback_record": str(POSTPUB_REL),
    }
    out = ACTIVE_ROOT / MANIFEST_REL
    out.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    out.write_bytes(data)
    manifest_sha = _sha256(data)
    sidecar = ACTIVE_ROOT / SIDECAR_REL
    sidecar.write_text(
        f"P7_CP02_R1_HANDOFF_MANIFEST_SHA256={manifest_sha}\n"
        "MANIFEST_SELF_HASH_INCLUDED=NO\n"
        f"MANIFEST_PATH={MANIFEST_REL.as_posix()}\n",
        encoding="utf-8",
    )
    pointer = {
        "schema": "p7-current-handoff-manifest-pointer/1",
        "checkpoint": "P7_CP02_R1_FINITE_CORRECTION",
        "status": "CURRENT",
        "manifest_path": MANIFEST_REL.as_posix(),
        "manifest_sha256": manifest_sha,
        "self_hash_included": False,
    }
    (ACTIVE_ROOT / CURRENT_POINTER_REL).write_text(
        json.dumps(pointer, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    return manifest


def verify() -> dict[str, object]:
    manifest_path = ACTIVE_ROOT / MANIFEST_REL
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors = []
    if (manifest.get("schema") != "p7-cp02-r1-handoff-manifest/1"
            or manifest.get("checkpoint") != "P7_CP02_R1_FINITE_CORRECTION"
            or manifest.get("qualification_checkpoint") != "P7_CP02_R1_FINITE_CORRECTION"
            or manifest.get("directive") != "Directive 07 — P7_CP02_R1_FINAL_RECOVERY_AND_PUBLICATION"
            or manifest.get("generated_on_utc_date") != AUTHORITATIVE_UTC_DATE
            or manifest.get("timestamp_note") != "UTC date follows system context; exact wall-clock time intentionally omitted."
            or manifest.get("manifest_self_hash_included") is not False):
        errors.append("manifest schema/checkpoint/directive/self-hash declaration mismatch")
    directive07 = manifest.get("directive07_recovery_and_publication", {})
    if (directive07.get("workspace_preflight") != "B_SOURCE_SURVIVED_RUNTIME_LOST"
            or directive07.get("recovery_delta_applied") is not False
            or directive07.get("historical_qualification_reused") is not True
            or directive07.get("fresh_cp02_test_execution_claimed") is not False
            or directive07.get("authorized_publication_ref_only") != EXECUTION_REF
            or directive07.get("force_push_authorized") is not False
            or directive07.get("official_p7_ref_must_remain_at_cp01") is not True
            or directive07.get("cp03_cp04_cp05_authorized") is not False):
        errors.append("Directive 07 recovery/publication boundary mismatch")
    branch = _git("branch", "--show-current")
    head = _git("rev-parse", "HEAD")
    if branch != EXPECTED_BRANCH or head != EXPECTED_BASE_HEAD:
        errors.append(f"verification base mismatch: branch={branch} head={head}")
    refs = _current_remote_refs()
    if refs.get(OFFICIAL_REF) != EXPECTED_BASE_HEAD or refs.get(EXECUTION_REF) != EXPECTED_BASE_HEAD:
        errors.append(f"protected remote refs moved before authorized publication: {refs}")
    writer = manifest.get("writer", {})
    if (writer.get("branch") != EXPECTED_BRANCH or writer.get("base_head") != EXPECTED_BASE_HEAD
            or writer.get("execution_ref_head_at_generation") != EXPECTED_BASE_HEAD
            or writer.get("official_p7_ref_head_at_generation") != EXPECTED_BASE_HEAD):
        errors.append("manifest writer/base/protected-ref identity mismatch")
    execution_rel = manifest.get("qualification", {}).get("execution_summary")
    if execution_rel != "docs/M3/parallel/P7-alerts-notifications/evidence/CP02/R1/execution/execution-summary.json":
        errors.append("manifest qualification summary path is not the CP02-R1 path")
    else:
        execution_path = ACTIVE_ROOT / execution_rel
        execution = json.loads(execution_path.read_text(encoding="utf-8"))
        _verify_execution_bundle(execution, execution_path)
        identity_reconciliation = _qualification_identity_reconciliation(execution)
        if manifest.get("qualification_identity_reconciliation") != identity_reconciliation:
            errors.append("manifest historical/current qualification identity reconciliation mismatch")
        counts = execution["qualification_counts"]
        mutation_count = execution["causal_mutation_campaigns"]["report"]["campaigns_passed"]
        expected_qualification = {
            "cp01_preserved_45_nodes": counts["cp01_nodes"],
            "cp02_preserved_c01_c20_nodes": counts["cp02_nodes"],
            "cp02_r1_correction_controls": counts["r1_control_nodes"],
            "historical_dedicated_65_nodes": counts["historical_dedicated_nodes"],
            "final_complete_nodes": counts["final_complete_nodes"],
            "r1_causal_mutations_passed": mutation_count,
            "final_failures": counts["final_failures"],
            "final_errors": counts["final_errors"],
            "final_skipped": counts["final_skipped"],
            "final_process_exit_code": counts["final_process_exit_code"],
            "frozen_source_matched": execution["frozen_source_identities"]["matched"],
        }
        if any(manifest.get("qualification", {}).get(key) != value
               for key, value in expected_qualification.items()):
            errors.append("manifest qualification summary differs from independently parsed evidence")
    if manifest.get("source_identities") != _source_identities():
        errors.append("manifest source identity summary does not match current frozen files")
    if manifest.get("identity_excluded_paths") != sorted(EXCLUDED_ACTIVE_PATHS):
        errors.append("manifest identity-excluded path inventory mismatch")
    if manifest.get("packaging_exclusion_policy") != PACKAGING_EXCLUSION_POLICY:
        errors.append("manifest lane-local packaging exclusion policy mismatch")
    entries = manifest["files"]
    seen = set()
    for entry in entries:
        relative = entry["path"]
        if relative in seen:
            errors.append(f"duplicate manifest path: {relative}")
            continue
        seen.add(relative)
        if _excluded_path_reason(relative) is not None:
            errors.append(f"packaging-excluded path appears in manifest: {relative}")
        path = ACTIVE_ROOT / relative
        if not path.is_file():
            errors.append(f"missing file: {relative}")
            continue
        data = path.read_bytes()
        actual = {
            "bytes": len(data),
            "sha256": _sha256(data),
            "git_blob_sha1": _git_blob_sha1(data),
            "git_mode": _git_mode(path, relative),
        }
        for key, value in actual.items():
            if value != entry[key]:
                errors.append(f"{key} mismatch: {relative}")
    actual_records = _file_records()
    actual_paths = {record["path"] for record in actual_records}
    if actual_paths != seen:
        missing_entries = sorted(actual_paths - seen)
        stale_entries = sorted(seen - actual_paths)
        errors.append(f"manifest path-set mismatch: unlisted={missing_entries}; stale={stale_entries}")
    for relative in seen:
        if not _within_allowlist(relative):
            errors.append(f"manifest path outside allowlist: {relative}")
    manifest_bytes = manifest_path.read_bytes()
    manifest_sha = _sha256(manifest_bytes)
    sidecar_path = ACTIVE_ROOT / SIDECAR_REL
    sidecar_text = sidecar_path.read_text(encoding="utf-8")
    expected_sidecar = (
        f"P7_CP02_R1_HANDOFF_MANIFEST_SHA256={manifest_sha}\n"
        "MANIFEST_SELF_HASH_INCLUDED=NO\n"
        f"MANIFEST_PATH={MANIFEST_REL.as_posix()}\n"
    )
    if sidecar_text != expected_sidecar:
        errors.append("current CP02-R1 manifest SHA-256 sidecar mismatch")
    pointer_path = ACTIVE_ROOT / CURRENT_POINTER_REL
    pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
    if (pointer.get("schema") != "p7-current-handoff-manifest-pointer/1"
            or pointer.get("status") != "CURRENT"
            or pointer.get("manifest_path") != MANIFEST_REL.as_posix()
            or pointer.get("manifest_sha256") != manifest_sha
            or pointer.get("checkpoint") != "P7_CP02_R1_FINITE_CORRECTION"
            or pointer.get("self_hash_included") is not False):
        errors.append("CURRENT_HANDOFF_MANIFEST pointer does not identify the verified CP02-R1 manifest")
    recovery = _verify_recovery_sidecars()
    historical_manifest = _verify_historical_manifest_artifacts()
    changed = _changed_paths()
    outside = [path for path in changed if not _within_allowlist(path)]
    if outside:
        errors.append(f"changed paths outside allowlist: {outside}")
    expected_namespaces = [str(path) for path in ALLOWLIST]
    observed_namespaces = sorted({
        str(allowed)
        for record in actual_records
        for allowed in ALLOWLIST
        if Path(record["path"]) == allowed or allowed in Path(record["path"]).parents
    })
    namespace_count = len(observed_namespaces)
    if set(observed_namespaces) != set(expected_namespaces):
        errors.append(
            f"namespace inventory mismatch: observed={observed_namespaces}; expected={expected_namespaces}"
        )
    if errors:
        raise RuntimeError("manifest verification failed: " + "; ".join(errors))

    report = {
        "P7_CP02_R1_MANIFEST_VERIFICATION": "PASS",
        "checkpoint": "P7_CP02_R1_FINITE_CORRECTION",
        "manifest_path": str(MANIFEST_REL),
        "manifest_sha256": manifest_sha,
        "current_pointer_path": str(CURRENT_POINTER_REL),
        "manifest_entries_verified": len(entries),
        "manifest_entry_failures": 0,
        "namespace_readback_count": namespace_count,
        "namespace_readback_expected": 3,
        "namespaces": observed_namespaces,
        "changed_paths_outside_allowlist": 0,
        "packaging_exclusion_policy": PACKAGING_EXCLUSION_POLICY,
        "qualification_identity_reconciliation": identity_reconciliation,
        "fresh_cp02_test_execution_claimed": False,
        "preserved_pre_r1_manifest_artifacts": historical_manifest,
        "recovery_sidecars_preserved_untracked": recovery,
        "self_hash_included": False,
        "verified_on_utc_date": AUTHORITATIVE_UTC_DATE,
        "timestamp_note": "UTC date follows system context; exact wall-clock time intentionally omitted.",
    }
    verify_path = ACTIVE_ROOT / VERIFY_REL
    verify_path.write_text(
        "P7_CP02_R1_HANDOFF_MANIFEST_VERIFICATION\n"
        + json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("generate", "verify"))
    args = parser.parse_args()
    try:
        report = generate() if args.mode == "generate" else verify()
    except Exception as exc:
        print(f"CP02_MANIFEST_FAILURE={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
