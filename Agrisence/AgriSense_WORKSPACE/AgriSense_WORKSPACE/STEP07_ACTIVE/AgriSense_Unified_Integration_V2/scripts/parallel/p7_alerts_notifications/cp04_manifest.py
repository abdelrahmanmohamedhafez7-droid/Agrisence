"""Generate and verify the Directive 14 CP04 follow-up handoff envelope.

This lane-local tool inventories only the three authorized P7 namespaces. It
never stages, commits, pushes, changes refs, or rewrites qualification records.
The published Directive 13 candidate and its historical evidence are verified
from their immutable Git commit before a follow-up manifest can be generated.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import sqlite3
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REPO = Path(subprocess.run(
    ["git", "rev-parse", "--show-toplevel"], cwd=ROOT,
    check=True, stdout=subprocess.PIPE, text=True,
).stdout.strip()).resolve()
ACTIVE_REL = ROOT.resolve().relative_to(REPO).as_posix()
BRANCH = "arena/f1a30657-agrisence"
EXECUTION_REF = "refs/heads/arena/f1a30657-agrisence"
OFFICIAL_P7_REF = "refs/heads/parallel/p7-g04-alerts-notifications"
EXPECTED_ENTRY_HEAD = "14a44313251e5cfb2ac00e548bca114ee672b403"
EXPECTED_ENTRY_PARENT = "3d6739aa419eecf0a1e941ab22276886dc58a6b8"
PUBLISHED_D13_HEAD = "14a44313251e5cfb2ac00e548bca114ee672b403"
PUBLISHED_D13_TREE = "76ec27d509cf23e24e6074370527ad69964084c9"
PUBLISHED_D13_MANIFEST_SHA256 = "97422f69f57e542dc38fef3d64ed4a3f0d8de17ceef41e2319663611a562f898"
PUBLISHED_D13_MANIFEST_ENTRIES = 695
ACCEPTED_CP03_HEAD = "aebf94ddf6d4da34532708b4d9648c22bdb2446e"
ACCEPTED_CP03_TREE = "31ab7318f50d58f42d1148df88b0121328fc33bf"
ACCEPTED_CP03_MANIFEST_SHA256 = "59b2034e67335a0ff390d3813f67893f82a9c3694d04449692f16b5aacba2c24"
CP03_MANIFEST_ENTRY_HEAD = "9f73e248a72a3a0bb839b9f2a9ec2f62133d9d1f"
CP03_MANIFEST_ENTRY_TREE = "0086123917985ec164203509098498151d20c15b"
EXPECTED_MAIN_HEAD = "d80f903eb4d980c8e21d64447c31fc904f860a86"
ALLOWLIST = (
    Path("docs/M3/parallel/P7-alerts-notifications"),
    Path("scripts/parallel/p7_alerts_notifications"),
    Path("tests/parallel/p7_alerts_notifications"),
)
CP04_EVIDENCE = Path("docs/M3/parallel/P7-alerts-notifications/evidence/CP04")
CP03_EVIDENCE = Path("docs/M3/parallel/P7-alerts-notifications/evidence/CP03")
CP03_MANIFEST_REL = CP03_EVIDENCE / "CP03_R1_HANDOFF_MANIFEST.json"
CP03_MANIFEST_SIDECAR_REL = CP03_EVIDENCE / "CP03_R1_HANDOFF_MANIFEST_SHA256.txt"
CP03_CURRENT_POINTER_REL = CP03_EVIDENCE / "CURRENT_HANDOFF_MANIFEST.json"
MANIFEST_REL = CP04_EVIDENCE / "CP04_FINAL_HANDOFF_MANIFEST.json"
SIDECAR_REL = CP04_EVIDENCE / "CP04_FINAL_HANDOFF_MANIFEST_SHA256.txt"
VERIFY_REL = CP04_EVIDENCE / "CP04_MANIFEST_VERIFICATION.json"
POINTER_REL = CP04_EVIDENCE / "CURRENT_HANDOFF_MANIFEST.json"
ENVELOPE_EXCLUSIONS = {MANIFEST_REL, SIDECAR_REL, VERIFY_REL, POINTER_REL}
RECOVERY_SIDECARS = (
    Path("docs/M3/parallel/P7-alerts-notifications/evidence/R1/R1_FINAL_QUALIFICATION_RECOVERY_EXPORT.patch"),
    Path("docs/M3/parallel/P7-alerts-notifications/evidence/R1/R1_RECOVERY_EXPORT.patch"),
)
RECOVERY_SIDECAR_SHA256 = {
    RECOVERY_SIDECARS[0]: "801d1e840f4a8578cde34614d4ada0f5b1adf78fc077d4fe1c70fe5d6b825a44",
    RECOVERY_SIDECARS[1]: "c3a72514efc55ed55335dacfe360d4a26f36489cb9e11bb7557d1a8ce56d701b",
}
GENERATED_COMPONENTS = {
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv",
    "venv", "node_modules", "build", "dist", "target", ".cache",
}
GENERATED_SUFFIXES = {".pyc", ".pyo", ".sqlite", ".sqlite3", ".db", ".db-wal", ".db-shm"}
SOURCE_PATH = Path("scripts/parallel/p7_alerts_notifications/cp04_indicators.py")
TEST_PATH = Path("tests/parallel/p7_alerts_notifications/test_cp04_indicators.py")
MUTATION_PATH = Path("scripts/parallel/p7_alerts_notifications/cp04_mutation_probe.py")
RUNNER_PATH = Path("scripts/parallel/p7_alerts_notifications/run_tests.py")
SOURCE_FREEZE_REL = CP04_EVIDENCE / "qualification/D14/final/source_freeze.json"
FOCUSED_JUNIT_REL = CP04_EVIDENCE / "qualification/D14/final/focused-cp04.junit.xml"
COMPLETE_JUNIT_REL = CP04_EVIDENCE / "qualification/D14/final/complete-regression.junit.xml"
MUTATION_REPORT_REL = CP04_EVIDENCE / "qualification/D14/final/mutations/mutation-report.json"
D13_SOURCE_FREEZE_REL = CP04_EVIDENCE / "qualification/D13/final/source_freeze.json"
D13_FOCUSED_JUNIT_REL = CP04_EVIDENCE / "qualification/D13/final/focused-cp04.junit.xml"
D13_COMPLETE_JUNIT_REL = CP04_EVIDENCE / "qualification/D13/final/complete-regression.junit.xml"
D13_MUTATION_REPORT_REL = CP04_EVIDENCE / "qualification/D13/final/mutations/mutation-report.json"
D13_MANIFEST_REL = CP04_EVIDENCE / "CP04_FINAL_HANDOFF_MANIFEST.json"
D14_PRE_STATUS_JSON_MANIFEST_REL = CP04_EVIDENCE / "qualification/D14/final/historical/CP04_FINAL_HANDOFF_MANIFEST_PRE_STATUS_JSON.json"
D14_PRE_STATUS_JSON_MANIFEST_SHA256 = "5341a4588029e7ad8f23c561fd8ff33c436c513c625cf1c72b52a7c428585d78"
D14_PRE_STATUS_JSON_MANIFEST_BYTES = 309437
D14_PRE_STATUS_JSON_MANIFEST_ENTRIES = 727
D13_HISTORICAL_DOCUMENTS = {
    CP04_EVIDENCE / "CP04_C01_C30_CROSSWALK.md": "4d8b1de90bb50fd2f8857d4af87b86d5bf437b39d5911a49f0d980e971dbbdab",
    CP04_EVIDENCE / "CP04_P7_T01_T13_CROSSWALK.md": "6bff08bc8872771d6831924dfd33e0bdcc89821bb7f8ca08023eca53d064f5c9",
    Path("docs/M3/parallel/P7-alerts-notifications/REQUIREMENT_MATRIX.csv"): "d8c09424a15dc5fc31eb03f366a1ec1894c9cf6fc1c6b78c97f312d2cfe84806",
}
D14_CAMPAIGN_TARGETS = {
    "trusted_scope_node_authorization_bypass": (
        "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_40_audible_mute_refuses_untrusted_scope_and_foreign_node",
        "MuteRefused not raised",
    ),
    "audible_mute_red_resolution_separation_bypass": (
        "test_cp04_indicators.CP04IndicatorAndCrossLaneTests.test_04_audible_mute_is_separately_authorized_expiring_and_buzzer_only",
        "'GREEN_HEALTHY' != 'RED_CRITICAL'",
    ),
}
HISTORICAL_IDENTITIES = {
    CP04_EVIDENCE / "qualification/final/focused-cp04.log": "60e76661d4e1f322d1f8d71ba269fb58e2879b7466d09b8c9b8340da68b63d52",
    CP04_EVIDENCE / "qualification/final/complete-regression.log": "88adda6c9058d4117c4bc025d7c3db3ec1dbe1f58e6252f7b085642f1fcbf8c0",
    CP04_EVIDENCE / "qualification/final/complete-regression.junit.xml": "372807beb00d460a855c8ecf4ed34e714d383a736f47748d7837207b2f90f7e5",
    CP04_EVIDENCE / "qualification/final/mutations/mutation-report.json": "35f48c1a0bc2703c0f2f7bf14f8e92077f6bce38bf7acf6e77cc42323196ed4a",
}
HEX40 = re.compile(r"^[0-9a-f]{40}$", re.ASCII)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def _git(*argv: str) -> str:
    completed = subprocess.run(
        ["git", *argv], cwd=REPO, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    return completed.stdout.strip()


def _git_bytes(*argv: str) -> bytes:
    completed = subprocess.run(
        ["git", *argv], cwd=REPO, check=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return completed.stdout


def _repo_path(active_relative: Path) -> str:
    return (Path(ACTIVE_REL) / active_relative).as_posix()


def _remote_ref_readback() -> dict:
    refs = {
        "execution_ref": EXECUTION_REF,
        "official_p7_ref": OFFICIAL_P7_REF,
        "main_ref": "refs/heads/main",
    }
    completed = subprocess.run(
        ["git", "ls-remote", "--heads", "origin", *refs.values()],
        cwd=REPO, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    observed = {}
    for line in completed.stdout.splitlines():
        try:
            head, ref = line.split("\t", 1)
        except ValueError as exc:
            raise RuntimeError(f"malformed git ls-remote record: {line!r}") from exc
        if ref in refs.values():
            if ref in observed:
                raise RuntimeError(f"duplicate remote ref in ls-remote output: {ref}")
            observed[ref] = head
    if set(observed) != set(refs.values()):
        raise RuntimeError(f"remote ref readback is incomplete: {observed}")
    return {
        "method": "git ls-remote --heads origin <execution, official P7, main refs>",
        "readback_at_sandbox_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "execution_ref": EXECUTION_REF,
        "execution_ref_head": observed[EXECUTION_REF],
        "official_p7_ref": OFFICIAL_P7_REF,
        "official_p7_head": observed[OFFICIAL_P7_REF],
        "main_ref": "refs/heads/main",
        "main_head": observed["refs/heads/main"],
    }


def _mode(path: Path) -> str:
    info = path.lstat()
    if not path.is_file() or path.is_symlink():
        raise RuntimeError(f"non-regular or symlink path in authorized namespace: {path}")
    return "100755" if info.st_mode & 0o111 else "100644"


def _is_generated(relative: Path) -> bool:
    return any(part in GENERATED_COMPONENTS for part in relative.parts) or relative.suffix.lower() in GENERATED_SUFFIXES


def _inventory() -> tuple[list[dict], dict[str, dict], list[dict], list[dict]]:
    records: list[dict] = []
    excluded_generated: list[dict] = []
    for namespace in ALLOWLIST:
        directory = ROOT / namespace
        if not directory.is_dir():
            raise RuntimeError(f"authorized namespace is missing: {namespace}")
        for path in sorted(directory.rglob("*")):
            if path.is_dir():
                continue
            relative = path.relative_to(ROOT)
            if _is_generated(relative):
                excluded_generated.append({"path": relative.as_posix(), "reason": "generated/cache/database artifact"})
                continue
            if relative in ENVELOPE_EXCLUSIONS or relative in RECOVERY_SIDECARS:
                continue
            data = path.read_bytes()
            records.append({
                "path": relative.as_posix(),
                "size": len(data),
                "sha256": _sha256(data),
                "git_blob_sha1": _git_blob_sha1(data),
                "git_mode": _mode(path),
            })
    records.sort(key=lambda item: item["path"])
    namespace_inventory = {}
    for namespace in ALLOWLIST:
        entries = [item for item in records
                   if Path(item["path"]) == namespace or namespace in Path(item["path"]).parents]
        digest_input = "".join(
            f"{item['path']}\0{item['size']}\0{item['sha256']}\0"
            f"{item['git_blob_sha1']}\0{item['git_mode']}\n"
            for item in entries
        ).encode("utf-8")
        if not entries:
            raise RuntimeError(f"namespace has no inventory entries: {namespace}")
        namespace_inventory[namespace.as_posix()] = {
            "file_count": len(entries),
            "inventory_sha256": _sha256(digest_input),
        }
    excluded_generated.sort(key=lambda item: item["path"])
    excluded_sidecars = []
    for relative in RECOVERY_SIDECARS:
        path = ROOT / relative
        if not path.is_file():
            raise RuntimeError(f"required preserved R1 recovery sidecar is missing: {relative}")
        data = path.read_bytes()
        if _sha256(data) != RECOVERY_SIDECAR_SHA256[relative]:
            raise RuntimeError(f"preserved R1 recovery sidecar identity changed: {relative}")
        excluded_sidecars.append({
            "path": relative.as_posix(),
            "bytes": len(data),
            "sha256": _sha256(data),
            "manifest_included": False,
            "publication_authorized": False,
        })
    return records, namespace_inventory, excluded_sidecars, excluded_generated


def _changed_path_scope(*, require_staged: bool = False) -> dict:
    staged = _git("diff", "--cached", "--name-only").splitlines()
    tracked = _git("diff", "--name-only", "HEAD").splitlines()
    untracked = _git("ls-files", "--others", "--exclude-standard").splitlines()
    sidecar_repo_paths = {_repo_path(path) for path in RECOVERY_SIDECARS}
    allowed_prefixes = [f"{ACTIVE_REL}/{path.as_posix()}/" for path in ALLOWLIST]
    allowed_exact = {_repo_path(path) for path in ENVELOPE_EXCLUSIONS}

    def in_scope(repo_path: str) -> bool:
        return (repo_path in allowed_exact
                or any(repo_path == prefix[:-1] or repo_path.startswith(prefix)
                       for prefix in allowed_prefixes))

    unexpected = sorted({path for path in staged + tracked + untracked
                         if path not in sidecar_repo_paths and not in_scope(path)})
    if unexpected:
        raise RuntimeError(f"changed paths outside the three authorized namespaces: {unexpected}")
    staged_sidecars = sorted(set(staged).intersection(sidecar_repo_paths))
    if staged_sidecars:
        raise RuntimeError(f"R1 recovery sidecars must remain unstaged: {staged_sidecars}")
    if require_staged:
        if not staged:
            raise RuntimeError("no staged candidate paths found for staged manifest verification")
        unstaged = subprocess.run(["git", "diff", "--quiet"], cwd=REPO, check=False)
        if unstaged.returncode != 0:
            raise RuntimeError("unstaged tracked changes remain; final candidate would not match the index")
        ordinary_untracked = sorted(set(untracked).difference(sidecar_repo_paths))
        if ordinary_untracked:
            raise RuntimeError(f"untracked candidate files were not staged: {ordinary_untracked}")
        for path in staged:
            if not in_scope(path):
                raise RuntimeError(f"staged path is outside authorized namespace: {path}")
            staged_entry = _git("ls-files", "-s", "--", path)
            match = re.fullmatch(r"([0-7]{6}) ([0-9a-f]{40}) 0\t.+", staged_entry)
            current_path = REPO / path
            current = current_path.read_bytes()
            expected_mode = "100755" if current_path.stat().st_mode & 0o111 else "100644"
            if (match is None or match.group(1) != expected_mode
                    or match.group(2) != _git_blob_sha1(current)):
                raise RuntimeError(f"staged mode/blob differs from verified worktree bytes: {path}")
    return {
        "changed_paths_outside_allowlist": 0,
        "staged_path_count": len(staged),
        "tracked_changed_path_count": len(tracked),
        "untracked_path_count_including_preserved_sidecars": len(untracked),
        "recovery_sidecars_staged": False,
        "require_staged_verification": require_staged,
    }


def _junit_identity(relative: Path, expected: int) -> dict:
    path = ROOT / relative
    data = path.read_bytes()
    root = ET.fromstring(data)
    identity = {
        "path": relative.as_posix(),
        "bytes": len(data),
        "sha256": _sha256(data),
        "tests": int(root.attrib.get("tests", "0")),
        "failures": int(root.attrib.get("failures", "0")),
        "errors": int(root.attrib.get("errors", "0")),
        "skipped": int(root.attrib.get("skipped", "0")),
    }
    if (identity["tests"] != expected or identity["failures"]
            or identity["errors"] or identity["skipped"]):
        raise RuntimeError(f"JUnit identity is not a clean {expected}-case pass: {identity}")
    return identity


def _verify_frozen_subject() -> dict:
    # Verify the published D13 object and manifest by immutable Git identity,
    # even though the D14 follow-up refreshes the current manifest pointer.
    published_tree = _git("rev-parse", f"{PUBLISHED_D13_HEAD}^{{tree}}")
    published_parents = _git("show", "-s", "--format=%P", PUBLISHED_D13_HEAD).split()
    if published_tree != PUBLISHED_D13_TREE or published_parents != [EXPECTED_ENTRY_PARENT]:
        raise RuntimeError("published D13 candidate ancestry/tree changed")
    d13_manifest_data = _git_bytes(
        "show", f"{PUBLISHED_D13_HEAD}:{_repo_path(D13_MANIFEST_REL)}",
    )
    d13_manifest_sha = _sha256(d13_manifest_data)
    if d13_manifest_sha != PUBLISHED_D13_MANIFEST_SHA256:
        raise RuntimeError("published D13 manifest identity changed")
    d13_manifest = json.loads(d13_manifest_data)
    d13_qualification = d13_manifest.get("qualification_and_evidence", {})
    if (d13_manifest.get("entry_count") != PUBLISHED_D13_MANIFEST_ENTRIES
            or len(d13_manifest.get("files", [])) != PUBLISHED_D13_MANIFEST_ENTRIES
            or d13_qualification.get("focused_cp04", {}).get("tests") != 39
            or d13_qualification.get("complete_dynamic_regression", {}).get("tests") != 153
            or d13_qualification.get("mutation_report", {}).get("campaigns") != 8
            or d13_qualification.get("mutation_report", {}).get("campaigns_passed") != 8):
        raise RuntimeError("published D13 manifest no longer records its 39/153/8 historical evidence")
    d13_files = d13_manifest["files"]
    d13_final_prefix = "docs/M3/parallel/P7-alerts-notifications/evidence/CP04/qualification/D13/final/"
    d13_final_evidence = []
    for record in d13_files:
        if not record["path"].startswith(d13_final_prefix):
            continue
        path = ROOT / record["path"]
        data = path.read_bytes()
        if (len(data) != record["size"] or _sha256(data) != record["sha256"]
                or _git_blob_sha1(data) != record["git_blob_sha1"]
                or _mode(path) != record["git_mode"]):
            raise RuntimeError(f"published D13 final evidence changed: {record['path']}")
        d13_final_evidence.append({"path": record["path"], "bytes": len(data), "sha256": _sha256(data)})
    if not d13_final_evidence:
        raise RuntimeError("published D13 manifest has no preserved final evidence inventory")
    for relative, expected_sha in D13_HISTORICAL_DOCUMENTS.items():
        historical_bytes = _git_bytes(
            "show", f"{PUBLISHED_D13_HEAD}:{_repo_path(relative)}",
        )
        if _sha256(historical_bytes) != expected_sha:
            raise RuntimeError(f"published D13 traceability document identity changed: {relative}")

    d13_freeze_data = _git_bytes(
        "show", f"{PUBLISHED_D13_HEAD}:{_repo_path(D13_SOURCE_FREEZE_REL)}",
    )
    d13_freeze = json.loads(d13_freeze_data)
    if (d13_freeze.get("focused_cp04", {}).get("tests") != 39
            or d13_freeze.get("complete_dynamic_regression", {}).get("tests") != 153
            or d13_freeze.get("causal_mutation_report", {}).get("campaigns") != 8):
        raise RuntimeError("D13 source freeze does not preserve its historical qualification counts")
    for item in d13_freeze.get("frozen_sources", []):
        blob = _git_bytes("show", f"{PUBLISHED_D13_HEAD}:{_repo_path(Path(item['path']))}")
        if (len(blob) != item.get("bytes") or _sha256(blob) != item.get("sha256")):
            raise RuntimeError(f"published D13 frozen source changed: {item.get('path')}")
    if (d13_qualification.get("focused_cp04", {}).get("sha256")
            != d13_freeze.get("focused_cp04", {}).get("sha256")
            or d13_qualification.get("complete_dynamic_regression", {}).get("sha256")
            != d13_freeze.get("complete_dynamic_regression", {}).get("sha256")
            or d13_qualification.get("mutation_report", {}).get("sha256")
            != d13_freeze.get("causal_mutation_report", {}).get("sha256")):
        raise RuntimeError("D13 manifest and frozen evidence identity disagree")

    historical = []
    for relative, expected_sha in HISTORICAL_IDENTITIES.items():
        data = (ROOT / relative).read_bytes()
        if _sha256(data) != expected_sha:
            raise RuntimeError(f"historical CP04 evidence identity changed: {relative}")
        historical.append({"path": relative.as_posix(), "bytes": len(data), "sha256": expected_sha})

    freeze_path = ROOT / SOURCE_FREEZE_REL
    freeze_data = freeze_path.read_bytes()
    freeze = json.loads(freeze_data)
    frozen = {item["path"]: item for item in freeze.get("frozen_sources", [])}
    expected_paths = (SOURCE_PATH.as_posix(), TEST_PATH.as_posix(), MUTATION_PATH.as_posix())
    actual_sources = {}
    for relative in expected_paths:
        path = ROOT / relative
        data = path.read_bytes()
        actual = {"path": relative, "bytes": len(data), "sha256": _sha256(data)}
        actual_sources[relative] = actual
        expected = frozen.get(relative)
        if expected is None or (expected.get("bytes"), expected.get("sha256")) != (len(data), actual["sha256"]):
            raise RuntimeError(f"D14 frozen source identity mismatch: {actual}")
    source_hash = actual_sources[SOURCE_PATH.as_posix()]["sha256"]
    test_hash = actual_sources[TEST_PATH.as_posix()]["sha256"]

    runner_path = ROOT / RUNNER_PATH
    runner_data = runner_path.read_bytes()
    runner = {"path": RUNNER_PATH.as_posix(), "bytes": len(runner_data), "sha256": _sha256(runner_data)}
    expected_runner = freeze.get("qualification_harness", {}).get("runner", {})
    if (expected_runner.get("path"), expected_runner.get("bytes"), expected_runner.get("sha256")) != (
            runner["path"], runner["bytes"], runner["sha256"]):
        raise RuntimeError("D14 qualification runner identity differs from the source freeze")
    runtime = freeze.get("qualification_harness", {}).get("runtime", {})
    module_spec = importlib.util.find_spec("rfc8785")
    try:
        rfc_version = importlib.metadata.version("rfc8785")
    except importlib.metadata.PackageNotFoundError as exc:
        raise RuntimeError("approved bounded rfc8785 runtime is not installed in this interpreter") from exc
    if (runtime.get("implementation") != "cpython"
            or runtime.get("python") != sys.version.split()[0]
            or runtime.get("python_executable") != sys.executable
            or runtime.get("python_dontwritebytecode") is not True
            or runtime.get("private_environment_outside_repository") is not True
            or Path(sys.executable).resolve().is_relative_to(REPO)
            or rfc_version != "0.1.4"
            or runtime.get("rfc8785") != "0.1.4"
            or module_spec is None or runtime.get("rfc8785_module") != module_spec.origin
            or runtime.get("rfc8785_wheel_sha256") != "520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48"
            or runtime.get("sqlite") != sqlite3.sqlite_version
            or sys.dont_write_bytecode is not True):
        raise RuntimeError("D14 runtime is not the recorded private Python 3.11/rfc8785 bounded environment")

    focused = _junit_identity(FOCUSED_JUNIT_REL, 44)
    complete = _junit_identity(COMPLETE_JUNIT_REL, 158)
    freeze_focused = freeze.get("focused_cp04", {})
    freeze_complete = freeze.get("complete_dynamic_regression", {})
    for label, expected, actual in (
        ("focused", freeze_focused, focused),
        ("complete", freeze_complete, complete),
    ):
        if any(expected.get(key) != actual.get(key) for key in ("path", "bytes", "sha256", "tests", "failures", "errors", "skipped")):
            raise RuntimeError(f"D14 {label} JUnit differs from source-freeze identity")

    report_path = ROOT / MUTATION_REPORT_REL
    report_data = report_path.read_bytes()
    report = json.loads(report_data)
    expected_names = list(D14_CAMPAIGN_TARGETS)
    if (report.get("campaign_count") != 2 or report.get("campaigns_passed") != 2
            or report.get("campaign_selection") != expected_names
            or report.get("campaigns_available") != 10
            or report.get("runtime_python_executable") != sys.executable
            or report.get("runtime_python_version") != sys.version.split()[0]
            or report.get("overall_status") != "PASS"
            or report.get("source_sha256_after_all_restores") != source_hash
            or report.get("test_source_sha256") != test_hash
            or report.get("source_path") != SOURCE_PATH.as_posix()
            or report.get("test_source_path") != TEST_PATH.as_posix()):
        raise RuntimeError("D14 causal mutation report does not qualify the frozen production/test source")
    observed_names = [item.get("name") for item in report.get("campaigns", [])]
    if observed_names != expected_names:
        raise RuntimeError(f"D14 mutation campaign inventory mismatch: {observed_names}")
    for campaign in report["campaigns"]:
        target_node, failure_signature = D14_CAMPAIGN_TARGETS[campaign["name"]]
        target_name = target_node.split(".")[-1]
        if (campaign.get("target_node") != target_node
                or campaign.get("mutant_failure_signature") != failure_signature
                or campaign.get("test_source_sha256") != test_hash
                or campaign.get("original_source_sha256") != source_hash
                or campaign.get("restored_source_sha256") != source_hash
                or campaign.get("mutant_source_sha256") == source_hash
                or campaign.get("status") != "PASS_CAUSAL_ASSERTION_ONLY_AND_EXACT_RESTORE"):
            raise RuntimeError(f"D14 mutation source/target identity failed: {campaign.get('name')}")
        for phase_name in ("baseline", "mutant", "restored"):
            phase = campaign[phase_name]
            summary = phase["junit"]
            expected_exit = 1 if phase_name == "mutant" else 0
            expected_failures = 1 if phase_name == "mutant" else 0
            if (phase.get("process_exit_code") != expected_exit
                    or summary.get("tests") != 1
                    or summary.get("failures") != expected_failures
                    or summary.get("errors") != 0
                    or summary.get("skipped") != 0
                    or summary.get("case_names") != [target_name]
                    or (phase_name == "mutant" and (
                        summary.get("failure_types") != ["AssertionError"]
                        or len(summary.get("failure_messages", [])) != 1
                        or failure_signature not in summary["failure_messages"][0]
                        or summary.get("error_types")
                    ))
                    or (phase_name != "mutant" and (summary.get("failure_types") or summary.get("error_types")))):
                raise RuntimeError(f"D14 mutation phase did not satisfy its exact pass/assertion-failure contract: {campaign['name']}/{phase_name}")
            phase_junit = report_path.parent / f"{campaign['name']}-{phase_name}.junit.xml"
            phase_junit_data = phase_junit.read_bytes()
            if (len(phase_junit_data) != summary.get("bytes")
                    or _sha256(phase_junit_data) != summary.get("sha256")):
                raise RuntimeError(f"D14 mutation JUnit identity changed: {phase_junit}")
            for stream_name in ("stdout", "stderr"):
                stream = phase[stream_name]
                stream_path = ROOT / stream["path"]
                stream_data = stream_path.read_bytes()
                if (len(stream_data) != stream.get("bytes")
                        or _sha256(stream_data) != stream.get("sha256")):
                    raise RuntimeError(f"D14 mutation {stream_name} identity changed: {stream_path}")
    freeze_mutation = freeze.get("causal_mutation_report", {})
    if (freeze_mutation.get("path") != MUTATION_REPORT_REL.as_posix()
            or freeze_mutation.get("bytes") != len(report_data)
            or freeze_mutation.get("sha256") != _sha256(report_data)
            or freeze_mutation.get("campaigns") != 2
            or freeze_mutation.get("overall_status") != "PASS"):
        raise RuntimeError("D14 source freeze and causal mutation report identity disagree")

    expected_nodes = set(re.findall(
        r"^    def (test_[A-Za-z0-9_]+)\(",
        (ROOT / TEST_PATH).read_text(encoding="utf-8"), re.MULTILINE,
    ))
    focused_root = ET.parse(ROOT / FOCUSED_JUNIT_REL).getroot()
    focused_cases = focused_root.findall("testcase")
    focused_names = {case.attrib.get("name", "") for case in focused_cases}
    if len(expected_nodes) != 44 or expected_nodes != focused_names:
        raise RuntimeError("D14 focused JUnit test-node inventory differs from the frozen CP04 test source")
    complete_root = ET.parse(ROOT / COMPLETE_JUNIT_REL).getroot()
    complete_case_nodes = {
        f"{case.attrib.get('classname', '')}.{case.attrib.get('name', '')}"
        for case in complete_root.findall("testcase")
    }
    if len(complete_case_nodes) != 158:
        raise RuntimeError("D14 complete JUnit case inventory is not 158 unique nodes")

    manifest_crosswalk = (ROOT / CP04_EVIDENCE / "CP04_C01_C30_CROSSWALK.md").read_text(encoding="utf-8")
    p7_crosswalk = (ROOT / CP04_EVIDENCE / "CP04_P7_T01_T13_CROSSWALK.md").read_text(encoding="utf-8")
    cp04_ids = re.findall(r"^\| `CP04-(C\d{2})` \|", manifest_crosswalk, re.MULTILINE)
    p7_ids = re.findall(r"^\| `P7-(T\d{2})` \|", p7_crosswalk, re.MULTILINE)
    if cp04_ids != [f"C{n:02d}" for n in range(1, 31)]:
        raise RuntimeError(f"CP04 crosswalk table rows are missing, duplicated, or out of order: {cp04_ids}")
    if p7_ids != [f"T{n:02d}" for n in range(1, 14)]:
        raise RuntimeError(f"P7 crosswalk table rows are missing, duplicated, or out of order: {p7_ids}")

    matrix_path = ROOT / "docs/M3/parallel/P7-alerts-notifications/REQUIREMENT_MATRIX.csv"
    with matrix_path.open(newline="", encoding="utf-8") as handle:
        matrix_rows = list(csv.DictReader(handle))
    matrix_ids = [row.get("requirement_id", "") for row in matrix_rows]
    if any(matrix_ids.count(f"CP04-C{n:02d}") != 1 for n in range(1, 31)):
        raise RuntimeError("requirement matrix must contain exactly one row for each CP04-C01 through C30")
    if any(matrix_ids.count(f"P7-T{n:02d}") != 1 for n in range(1, 14)):
        raise RuntimeError("requirement matrix must contain exactly one row for each P7-T01 through T13")
    matrix_by_id = {row["requirement_id"]: row for row in matrix_rows}
    for number in range(1, 31):
        key = f"CP04-C{number:02d}"
        row = matrix_by_id[key]
        if (not row.get("requirement_or_invariant", "").startswith(f"Directive 13 {key}:")
                or "qualification/D14/final/" not in row.get("verification_or_evidence", "")
                or "Independent Central review" not in row.get("limitation_and_next_gate", "")
                or "evidence/CP04/CP04_C01_C30_CROSSWALK.md" not in row.get("p7_t_pending_cp04_interface_indicator_work", "")):
            raise RuntimeError(f"requirement matrix semantic/evidence traceability incomplete for {key}")
    for number in range(1, 14):
        key = f"P7-T{number:02d}"
        row = matrix_by_id[key]
        value = row.get("p7_t_pending_cp04_interface_indicator_work", "")
        if ("Directive 14 CP04 semantic traceability correction" not in value
                or "evidence/CP04/CP04_P7_T01_T13_CROSSWALK.md" not in value
                or "P7-T full-control acceptance remains pending" not in value):
            raise RuntimeError(f"requirement matrix CP04-to-P7 mapping is incomplete for {key}")

    crosswalk_text = manifest_crosswalk + p7_crosswalk
    matrix_text = "\n".join(value for row in matrix_rows for value in row.values())
    mapping_text = crosswalk_text + "\n" + matrix_text
    cp04_refs = set(re.findall(
        r"test_cp04_indicators\.CP04IndicatorAndCrossLaneTests\.(test_[A-Za-z0-9_]+)",
        mapping_text,
    ))
    unknown_cp04_refs = sorted(cp04_refs - expected_nodes)
    missing_cp04_evidence = sorted(
        ref for ref in cp04_refs if ref.split(".")[-1] not in focused_names
    )
    cp03_refs = set(re.findall(
        r"test_cp03_outbox\.CP03OutboxControlTests\.(test_C\d{2}_[A-Za-z0-9_]+)",
        mapping_text,
    ))
    cp03_test_path = ROOT / "tests/parallel/p7_alerts_notifications/test_cp03_outbox.py"
    cp03_test_nodes = set(re.findall(
        r"^    def (test_C\d{2}_[A-Za-z0-9_]+)\(",
        cp03_test_path.read_text(encoding="utf-8"), re.MULTILINE,
    ))
    unknown_cp03_refs = sorted(ref for ref in cp03_refs if ref not in cp03_test_nodes)
    missing_cp03_evidence = sorted(
        f"test_cp03_outbox.CP03OutboxControlTests.{ref}"
        for ref in cp03_refs
        if f"test_cp03_outbox.CP03OutboxControlTests.{ref}" not in complete_case_nodes
    )
    bare_refs = re.findall(r"(?<![.A-Za-z0-9_])test_\d{2}_[A-Za-z0-9_]+", mapping_text)
    if (unknown_cp04_refs or missing_cp04_evidence or unknown_cp03_refs
            or missing_cp03_evidence or bare_refs):
        raise RuntimeError(
            "crosswalk references are not fully qualified/known/present in D14 JUnit: "
            f"unknown_cp04={unknown_cp04_refs}, missing_cp04={missing_cp04_evidence}, "
            f"unknown_cp03={unknown_cp03_refs}, missing_cp03={missing_cp03_evidence}, bare={bare_refs[:12]}"
        )

    acceptance_path = CP03_EVIDENCE / "INDEPENDENT_CENTRAL_ACCEPTANCE.json"
    acceptance_data = (ROOT / acceptance_path).read_bytes()
    cp03_acceptance = json.loads(acceptance_data)
    cp03_manifest_data = (ROOT / CP03_MANIFEST_REL).read_bytes()
    cp03_manifest_sha = _sha256(cp03_manifest_data)
    cp03_manifest = json.loads(cp03_manifest_data)
    cp03_sidecar = (ROOT / CP03_MANIFEST_SIDECAR_REL).read_text(encoding="ascii")
    cp03_pointer = json.loads((ROOT / CP03_CURRENT_POINTER_REL).read_text(encoding="utf-8"))
    if (cp03_acceptance.get("disposition") != "ACCEPTED_BOUNDED"
            or cp03_acceptance.get("accepted_candidate", {}).get("head") != ACCEPTED_CP03_HEAD
            or cp03_acceptance.get("accepted_candidate", {}).get("tree") != ACCEPTED_CP03_TREE
            or cp03_acceptance.get("accepted_candidate", {}).get("manifest_sha256") != ACCEPTED_CP03_MANIFEST_SHA256
            or cp03_manifest_sha != ACCEPTED_CP03_MANIFEST_SHA256
            or cp03_manifest.get("entry_count") != 453
            or cp03_manifest.get("entry_count") != len(cp03_manifest.get("files", []))
            or cp03_manifest.get("entry", {}).get("head") != CP03_MANIFEST_ENTRY_HEAD
            or cp03_manifest.get("entry", {}).get("tree") != CP03_MANIFEST_ENTRY_TREE
            or f"P7_CP03_R1_HANDOFF_MANIFEST_SHA256={cp03_manifest_sha}" not in cp03_sidecar
            or f"MANIFEST_PATH={CP03_MANIFEST_REL.as_posix()}" not in cp03_sidecar
            or cp03_pointer.get("status") != "CURRENT"
            or cp03_pointer.get("manifest_path") != CP03_MANIFEST_REL.as_posix()
            or cp03_pointer.get("manifest_sha256") != cp03_manifest_sha
            or cp03_pointer.get("entry_count") != 453):
        raise RuntimeError("CP03 bounded acceptance transcription/manifest/current-pointer identity failed verification")

    archived_d14_manifest_data = (ROOT / D14_PRE_STATUS_JSON_MANIFEST_REL).read_bytes()
    archived_d14_manifest = json.loads(archived_d14_manifest_data)
    if (len(archived_d14_manifest_data) != D14_PRE_STATUS_JSON_MANIFEST_BYTES
            or _sha256(archived_d14_manifest_data) != D14_PRE_STATUS_JSON_MANIFEST_SHA256
            or archived_d14_manifest.get("entry_count") != D14_PRE_STATUS_JSON_MANIFEST_ENTRIES
            or archived_d14_manifest.get("checkpoint") != "P7_CP04_DIRECTIVE14_TRACEABILITY_CLOSURE"):
        raise RuntimeError("pre-STATUS.json D14 manifest historical identity changed")

    return {
        "directive14_source_freeze": {
            "path": SOURCE_FREEZE_REL.as_posix(),
            "bytes": len(freeze_data),
            "sha256": _sha256(freeze_data),
        },
        "pre_status_json_d14_manifest": {
            "path": D14_PRE_STATUS_JSON_MANIFEST_REL.as_posix(),
            "bytes": len(archived_d14_manifest_data),
            "sha256": _sha256(archived_d14_manifest_data),
            "entry_count": archived_d14_manifest["entry_count"],
            "checkpoint": archived_d14_manifest["checkpoint"],
            "disposition": "BYTE_PRESERVED_HISTORICAL_MANIFEST_BEFORE_STATUS_JSON_RECONCILIATION",
        },
        "frozen_sources": [actual_sources[item] for item in expected_paths],
        "qualification_runner": runner,
        "runtime": {
            "implementation": "cpython",
            "python": sys.version.split()[0],
            "python_executable": sys.executable,
            "python_dontwritebytecode": sys.dont_write_bytecode is True,
            "rfc8785": rfc_version,
            "rfc8785_module": module_spec.origin,
            "rfc8785_wheel_sha256": runtime["rfc8785_wheel_sha256"],
            "sqlite": sqlite3.sqlite_version,
            "private_environment_outside_repository": not Path(sys.executable).resolve().is_relative_to(REPO),
        },
        "focused_cp04": focused,
        "complete_dynamic_regression": complete,
        "mutation_report": {
            "path": MUTATION_REPORT_REL.as_posix(),
            "bytes": len(report_data),
            "sha256": _sha256(report_data),
            "campaigns": report["campaign_count"],
            "campaigns_passed": report["campaigns_passed"],
            "campaign_names": observed_names,
            "all_mutants_single_intended_assertion_failure": True,
            "all_mutants_zero_errors": True,
            "all_restores_byte_identical": True,
            "test_source_sha256": test_hash,
        },
        "focused_test_nodes": len(expected_nodes),
        "complete_dynamic_test_nodes": len(complete_case_nodes),
        "cp04_crosswalk_control_count": 30,
        "p7_crosswalk_control_count": 13,
        "cp04_junit_references_verified": len(cp04_refs),
        "cp03_junit_references_verified": len(cp03_refs),
        "historical_evidence_preserved": historical,
        "published_d13_candidate": {
            "head": PUBLISHED_D13_HEAD,
            "tree": PUBLISHED_D13_TREE,
            "manifest_path": D13_MANIFEST_REL.as_posix(),
            "manifest_sha256": d13_manifest_sha,
            "manifest_entry_count": d13_manifest["entry_count"],
            "manifest_prepublication_entry": d13_manifest["entry"],
            "historical_final_evidence_files_verified": len(d13_final_evidence),
            "historical_final_evidence_inventory": d13_final_evidence,
            "old_crosswalk_and_matrix_hashes_verified": {
                relative.as_posix(): expected for relative, expected in D13_HISTORICAL_DOCUMENTS.items()
            },
            "disposition": "PUBLISHED_HISTORICAL_CANDIDATE_PRESERVED_AS_ANCESTOR",
        },
        "remaining_external_gates": {
            "cp04_c23_inference_and_disease": "NEGATIVE_INFERENCE_DISEASE_SEPARATION_EXERCISED; ACTUAL_INFERENCE_INTEROPERABILITY_UNQUALIFIED",
            "cp04_c29_worker_client_independence": "DIRECT_BOUNDED_EVALUATION_EXERCISED; DEPLOYED_WORKER_CLIENT_INDEPENDENCE_UNQUALIFIED",
            "p2_p4_g04_contracts": "PROPOSED",
            "p6_authoritative_receipt_contract": "UNAVAILABLE",
            "production_authorization": "UNAVAILABLE",
            "existing_database_migration": "NOT_QUALIFIED",
            "canonical_runtime": "NOT_QUALIFIED",
            "physical_qualification": "NOT_PERFORMED",
            "cp04_independent_acceptance": "PENDING_INDEPENDENT_CENTRAL_REVIEW",
            "p7_t01_t13_full_control_acceptance": "NOT_CLAIMED",
            "cp05_central_live_operation": "NOT_STARTED_OR_AUTHORIZED",
        },
        "cp03_acceptance_record": {
            "path": acceptance_path.as_posix(),
            "bytes": len(acceptance_data),
            "sha256": _sha256(acceptance_data),
            "disposition": cp03_acceptance["disposition"],
            "recording_boundary": "Local transcription of supplied bounded CP03 acceptance facts; this file is not itself an independent decision and does not extend acceptance to CP04/P7/G04.",
            "head": cp03_acceptance["accepted_candidate"]["head"],
            "tree": cp03_acceptance["accepted_candidate"]["tree"],
            "manifest_sha256": cp03_acceptance["accepted_candidate"]["manifest_sha256"],
            "entries": cp03_acceptance["accepted_candidate"]["manifest_entry_count"],
        },
        "cp03_manifest_verification": {
            "path": CP03_MANIFEST_REL.as_posix(),
            "sha256": cp03_manifest_sha,
            "entries": cp03_manifest["entry_count"],
            "manifest_entry_head": cp03_manifest["entry"]["head"],
            "manifest_entry_tree": cp03_manifest["entry"]["tree"],
            "accepted_cp03_head_is_separately_recorded": ACCEPTED_CP03_HEAD,
            "accepted_cp03_tree_is_separately_recorded": ACCEPTED_CP03_TREE,
            "manifest_entry_and_later_acceptance_are_not_conflated": True,
            "sidecar_path": CP03_MANIFEST_SIDECAR_REL.as_posix(),
            "pointer_path": CP03_CURRENT_POINTER_REL.as_posix(),
            "pointer_status": cp03_pointer["status"],
        },
    }


def _readback_identity(execution_head: str, official_head: str, main_head: str) -> dict:
    values = {
        "execution_ref_head": execution_head,
        "official_p7_head": official_head,
        "main_head": main_head,
    }
    for key, value in values.items():
        if not isinstance(value, str) or not HEX40.fullmatch(value):
            raise RuntimeError(f"invalid authenticated ref identity for {key}: {value!r}")
    if execution_head != EXPECTED_ENTRY_HEAD:
        raise RuntimeError("execution ref no longer points at the published partial checkpoint")
    if official_head != ACCEPTED_CP03_HEAD:
        raise RuntimeError("official P7 ref moved from accepted CP03; publication must stop")
    if main_head != EXPECTED_MAIN_HEAD:
        raise RuntimeError("main ref differs from preflight readback; publication must stop for review")
    return values


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def _verify_envelope(*, require_staged: bool = False) -> dict:
    manifest_path = ROOT / MANIFEST_REL
    pointer_path = ROOT / POINTER_REL
    sidecar_path = ROOT / SIDECAR_REL
    manifest_bytes = manifest_path.read_bytes()
    manifest_sha = _sha256(manifest_bytes)
    manifest = json.loads(manifest_bytes)
    pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
    sidecar_text = sidecar_path.read_text(encoding="ascii")
    if not sidecar_text.startswith(manifest_sha + "  "):
        raise RuntimeError("manifest SHA-256 sidecar mismatch")
    if (pointer.get("manifest_path") != MANIFEST_REL.as_posix()
            or pointer.get("manifest_sha256") != manifest_sha
            or pointer.get("entry_count") != manifest.get("entry_count")
            or pointer.get("status") != "CURRENT"):
        raise RuntimeError("CP04 current pointer does not identify the authoritative manifest")
    if manifest.get("schema") != "p7-cp04-final-handoff-manifest/1":
        raise RuntimeError("unknown CP04 manifest schema")
    entry = manifest.get("entry", {})
    if (manifest.get("checkpoint") != "P7_CP04_DIRECTIVE14_TRACEABILITY_CLOSURE"
            or manifest.get("directive") != 14
            or entry.get("head") != PUBLISHED_D13_HEAD
            or entry.get("tree") != PUBLISHED_D13_TREE
            or entry.get("parent") != EXPECTED_ENTRY_PARENT
            or manifest.get("follow_up_commit_parent") != PUBLISHED_D13_HEAD
            or pointer.get("checkpoint") != manifest.get("checkpoint")
            or pointer.get("directive") != 14
            or pointer.get("previous_published_cp04_manifest_sha256") != PUBLISHED_D13_MANIFEST_SHA256):
        raise RuntimeError("D14 manifest/pointer does not preserve the D13 ancestor identity")
    scope = _changed_path_scope(require_staged=require_staged)
    qualification = _verify_frozen_subject()
    if manifest.get("previous_published_cp04_candidate") != qualification.get("published_d13_candidate"):
        raise RuntimeError("D14 manifest does not embed the byte-verified D13 candidate identity")
    records, namespace_inventory, sidecars, generated_exclusions = _inventory()
    if records != manifest.get("files"):
        raise RuntimeError("authorized namespace inventory differs from the CP04 manifest")
    if namespace_inventory != manifest.get("namespace_inventory"):
        raise RuntimeError("namespace inventory identity differs from the CP04 manifest")
    if sidecars != manifest.get("preserved_sidecar_exclusions"):
        raise RuntimeError("preserved R1 recovery sidecar identity changed")
    if generated_exclusions != manifest.get("generated_artifact_exclusions"):
        raise RuntimeError("generated/cache artifact exclusion inventory changed")
    if qualification != manifest.get("qualification_and_evidence"):
        raise RuntimeError("final subject/evidence identity differs from the manifest")
    return {
        "schema": "p7-cp04-manifest-verification/1",
        "verification_status": "PASS",
        "manifest_path": MANIFEST_REL.as_posix(),
        "manifest_sha256": manifest_sha,
        "entry_count": len(records),
        "namespace_inventory_count": len(namespace_inventory),
        "staged_path_count_verified": scope["staged_path_count"],
        "changed_paths_outside_allowlist": scope["changed_paths_outside_allowlist"],
        "recovery_sidecars_staged": scope["recovery_sidecars_staged"],
        "require_staged_verification": require_staged,
        "qualification_source_identity_and_historical_evidence_verified": True,
        "verification_receipt_path": VERIFY_REL.as_posix(),
        "verification_receipt_excluded_from_manifest_inventory": True,
        "official_p7_hold": ACCEPTED_CP03_HEAD,
        "verified_at_sandbox_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }


def generate(args: argparse.Namespace) -> dict:
    if _git("rev-parse", "--show-object-format") != "sha1":
        raise RuntimeError("manifest Git-blob identities require the SHA-1 object format used by this checkout")
    branch = _git("branch", "--show-current")
    head = _git("rev-parse", "HEAD")
    tree = _git("rev-parse", "HEAD^{tree}")
    parents = _git("show", "-s", "--format=%P", "HEAD").split()
    if branch != BRANCH or head != EXPECTED_ENTRY_HEAD or parents != [EXPECTED_ENTRY_PARENT]:
        raise RuntimeError(f"entry ancestry changed; branch={branch}, head={head}, parents={parents}")
    if _git("diff", "--cached", "--name-only"):
        raise RuntimeError("index must be empty before CP04 manifest generation")
    supplied_refs = _readback_identity(args.execution_head, args.official_p7_head, args.main_head)
    refs = _remote_ref_readback()
    if (supplied_refs["execution_ref_head"] != refs["execution_ref_head"]
            or supplied_refs["official_p7_head"] != refs["official_p7_head"]
            or supplied_refs["main_head"] != refs["main_head"]):
        raise RuntimeError("fresh authenticated remote ref readback differs from the supplied prepublication identities")
    _readback_identity(refs["execution_ref_head"], refs["official_p7_head"], refs["main_head"])
    scope = _changed_path_scope()
    qualification = _verify_frozen_subject()
    records, namespace_inventory, sidecars, generated_exclusions = _inventory()
    manifest = {
        "schema": "p7-cp04-final-handoff-manifest/1",
        "checkpoint": "P7_CP04_DIRECTIVE14_TRACEABILITY_CLOSURE",
        "directive": 14,
        "arena_session_date_utc": "2026-12-14",
        "generated_at_sandbox_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "repository": "abdelrahmanmohamedhafez7-droid/Agrisence",
        "branch": BRANCH,
        "authorized_execution_ref": EXECUTION_REF,
        "entry": {"head": head, "tree": tree, "parent": parents[0], "role": "published D13 ancestor and D14 manifest prepublication base"},
        "follow_up_commit_parent": PUBLISHED_D13_HEAD,
        "previous_published_cp04_candidate": qualification["published_d13_candidate"],
        "authenticated_prepublication_refs": refs,
        "accepted_cp03_baseline": {
            "head": ACCEPTED_CP03_HEAD,
            "tree": ACCEPTED_CP03_TREE,
            "manifest_path": "docs/M3/parallel/P7-alerts-notifications/evidence/CP03/CP03_R1_HANDOFF_MANIFEST.json",
            "manifest_sha256": ACCEPTED_CP03_MANIFEST_SHA256,
            "manifest_entry_count": 453,
            "disposition": "ACCEPTED_BOUNDED",
            "official_p7_ref_held_at_this_head": True,
        },
        "scope": {
            "authorized_namespaces": [path.as_posix() for path in ALLOWLIST],
            "changed_paths_outside_allowlist": 0,
            "cp04_independent_acceptance": "PENDING",
            "p7_t01_t13_full_control_acceptance": False,
            "p2_p4_g04_materials_remain_proposals": True,
            "schema_v1_refusal_without_migration": True,
            "cp05_started": False,
            "central_integration": False,
            "production_or_provider_operation": False,
            "gpio_or_physical_actuation": False,
        },
        "qualification_and_evidence": qualification,
        "namespace_inventory": namespace_inventory,
        "entry_count": len(records),
        "total_bytes": sum(item["size"] for item in records),
        "files": records,
        "manifest_envelope_exclusions": [
            {"path": path.as_posix(), "reason": "recursive envelope/self-reference exclusion"}
            for path in sorted(ENVELOPE_EXCLUSIONS, key=lambda item: item.as_posix())
        ],
        "preserved_sidecar_exclusions": sidecars,
        "generated_artifact_exclusions": generated_exclusions,
        "index_state_at_generation": "EMPTY",
        "staged_path_count_at_generation": scope["staged_path_count"],
        "repository_ignore_rules_modified": False,
        "raw_historical_logs_rewritten": False,
        "recovery_delta_applied": False,
        "publication_state_at_generation": "READY_FOR_SCOPED_NON_FORCE_FOLLOW_UP_COMMIT_AND_EXECUTION_REF_PUBLICATION",
    }
    _write_json(ROOT / MANIFEST_REL, manifest)
    manifest_bytes = (ROOT / MANIFEST_REL).read_bytes()
    manifest_sha = _sha256(manifest_bytes)
    (ROOT / SIDECAR_REL).write_text(f"{manifest_sha}  {MANIFEST_REL.name}\n", encoding="ascii")
    pointer = {
        "schema": "p7-current-handoff-manifest-pointer/1",
        "checkpoint": "P7_CP04_DIRECTIVE14_TRACEABILITY_CLOSURE",
        "directive": 14,
        "status": "CURRENT",
        "authorized_execution_ref": EXECUTION_REF,
        "official_p7_hold": ACCEPTED_CP03_HEAD,
        "previous_published_cp04_manifest_sha256": PUBLISHED_D13_MANIFEST_SHA256,
        "previous_published_cp04_candidate_head": PUBLISHED_D13_HEAD,
        "manifest_path": MANIFEST_REL.as_posix(),
        "manifest_sha256": manifest_sha,
        "entry_count": len(records),
        "self_hash_included": False,
        "historical_cp03_scoped_pointer_preserved": "docs/M3/parallel/P7-alerts-notifications/evidence/CP03/CURRENT_HANDOFF_MANIFEST.json",
        "recovery_sidecars_included": False,
    }
    _write_json(ROOT / POINTER_REL, pointer)
    verification = _verify_envelope()
    _write_json(ROOT / VERIFY_REL, verification)
    print(f"CP04_MANIFEST={MANIFEST_REL.as_posix()}")
    print(f"CP04_MANIFEST_SHA256={manifest_sha}")
    print(f"CP04_MANIFEST_ENTRIES={len(records)}")
    print("CP04_MANIFEST_STATUS=PASS_READY_FOR_SCOPED_PUBLICATION")
    return verification


def verify(args: argparse.Namespace) -> dict:
    result = _verify_envelope(require_staged=args.require_staged)
    if args.require_staged:
        _write_json(ROOT / VERIFY_REL, result)
        print(f"CP04_STAGED_VERIFICATION_RECEIPT={VERIFY_REL.as_posix()}")
    print(f"CP04_MANIFEST_SHA256={result['manifest_sha256']}")
    print(f"CP04_MANIFEST_ENTRIES={result['entry_count']}")
    print(f"CP04_MANIFEST_STATUS={result['verification_status']}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--execution-head", required=True)
    gen.add_argument("--official-p7-head", required=True)
    gen.add_argument("--main-head", required=True)
    sub.add_parser("verify").add_argument("--require-staged", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = generate(args) if args.command == "generate" else verify(args)
    except Exception as exc:
        print(f"CP04_MANIFEST_FAILURE={type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0 if result.get("verification_status") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
