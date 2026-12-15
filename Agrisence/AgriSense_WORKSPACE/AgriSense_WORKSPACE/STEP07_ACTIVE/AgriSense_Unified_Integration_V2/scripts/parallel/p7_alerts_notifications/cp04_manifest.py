"""Generate and verify the Directive 13 CP04 scoped handoff envelope.

This lane-local tool inventories only the three authorized P7 namespaces. It
never stages, commits, pushes, changes refs, or rewrites qualification records.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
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
EXPECTED_ENTRY_HEAD = "3d6739aa419eecf0a1e941ab22276886dc58a6b8"
EXPECTED_ENTRY_PARENT = "aebf94ddf6d4da34532708b4d9648c22bdb2446e"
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
GENERATED_COMPONENTS = {
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv",
    "venv", "node_modules", "build", "dist", "target", ".cache",
}
GENERATED_SUFFIXES = {".pyc", ".pyo", ".sqlite", ".sqlite3", ".db", ".db-wal", ".db-shm"}
SOURCE_PATH = Path("scripts/parallel/p7_alerts_notifications/cp04_indicators.py")
TEST_PATH = Path("tests/parallel/p7_alerts_notifications/test_cp04_indicators.py")
MUTATION_PATH = Path("scripts/parallel/p7_alerts_notifications/cp04_mutation_probe.py")
SOURCE_FREEZE_REL = CP04_EVIDENCE / "qualification/D13/final/source_freeze.json"
FOCUSED_JUNIT_REL = CP04_EVIDENCE / "qualification/D13/final/focused-cp04.junit.xml"
COMPLETE_JUNIT_REL = CP04_EVIDENCE / "qualification/D13/final/complete-regression.junit.xml"
MUTATION_REPORT_REL = CP04_EVIDENCE / "qualification/D13/final/mutations/mutation-report.json"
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
    freeze_path = ROOT / SOURCE_FREEZE_REL
    freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
    frozen = {item["path"]: item for item in freeze["frozen_sources"]}
    expected_paths = (SOURCE_PATH.as_posix(), TEST_PATH.as_posix(), MUTATION_PATH.as_posix())
    actual_sources = {}
    for relative in expected_paths:
        path = ROOT / relative
        data = path.read_bytes()
        actual = {"path": relative, "bytes": len(data), "sha256": _sha256(data)}
        actual_sources[relative] = actual
        expected = frozen.get(relative)
        if expected is None or (expected.get("bytes"), expected.get("sha256")) != (len(data), actual["sha256"]):
            raise RuntimeError(f"frozen source identity mismatch: {actual}")
    source_hash = actual_sources[SOURCE_PATH.as_posix()]["sha256"]
    focused = _junit_identity(FOCUSED_JUNIT_REL, 39)
    complete = _junit_identity(COMPLETE_JUNIT_REL, 153)
    report_path = ROOT / MUTATION_REPORT_REL
    report_data = report_path.read_bytes()
    report = json.loads(report_data)
    if (report.get("campaign_count") != 8 or report.get("campaigns_passed") != 8
            or report.get("overall_status") != "PASS"
            or report.get("source_sha256_after_all_restores") != source_hash):
        raise RuntimeError("CP04 mutation report does not qualify the frozen final source")
    for campaign in report.get("campaigns", []):
        baseline = campaign["baseline"]["junit"]
        mutant = campaign["mutant"]["junit"]
        restored = campaign["restored"]["junit"]
        if (baseline["tests"] != 1 or baseline["failures"] or baseline["errors"] or baseline["skipped"]
                or mutant["tests"] != 1 or mutant["failures"] != 1 or mutant["errors"] or mutant["skipped"]
                or mutant.get("failure_types") != ["AssertionError"]
                or restored["tests"] != 1 or restored["failures"] or restored["errors"] or restored["skipped"]
                or campaign.get("original_source_sha256") != source_hash
                or campaign.get("restored_source_sha256") != source_hash):
            raise RuntimeError(f"mutation phase identity failed: {campaign.get('name')}")
    historical = []
    for relative, expected_sha in HISTORICAL_IDENTITIES.items():
        data = (ROOT / relative).read_bytes()
        if _sha256(data) != expected_sha:
            raise RuntimeError(f"historical CP04 evidence identity changed: {relative}")
        historical.append({"path": relative.as_posix(), "bytes": len(data), "sha256": expected_sha})
    expected_nodes = set(re.findall(
        r"^    def (test_[A-Za-z0-9_]+)\(",
        (ROOT / TEST_PATH).read_text(encoding="utf-8"), re.MULTILINE,
    ))
    focused_names = {case.attrib.get("name", "") for case in ET.parse(ROOT / FOCUSED_JUNIT_REL).getroot().findall("testcase")}
    if expected_nodes != focused_names:
        raise RuntimeError("focused JUnit test-node inventory differs from CP04 test source")
    manifest_crosswalk = (ROOT / CP04_EVIDENCE / "CP04_C01_C30_CROSSWALK.md").read_text(encoding="utf-8")
    p7_crosswalk = (ROOT / CP04_EVIDENCE / "CP04_P7_T01_T13_CROSSWALK.md").read_text(encoding="utf-8")
    cp04_ids = re.findall(r"^\| `CP04-(C\d{2})` \|", manifest_crosswalk, re.MULTILINE)
    p7_ids = re.findall(r"^\| `P7-(T\d{2})` \|", p7_crosswalk, re.MULTILINE)
    if cp04_ids != [f"C{n:02d}" for n in range(1, 31)]:
        raise RuntimeError(f"CP04 crosswalk table rows are missing, duplicated, or out of order: {cp04_ids}")
    if p7_ids != [f"T{n:02d}" for n in range(1, 14)]:
        raise RuntimeError(f"P7 crosswalk table rows are missing, duplicated, or out of order: {p7_ids}")
    crosswalk_text = manifest_crosswalk + p7_crosswalk
    method_refs = set(re.findall(
        r"test_cp04_indicators\.CP04IndicatorAndCrossLaneTests\.(test_[A-Za-z0-9_]+)",
        crosswalk_text,
    ))
    unknown_refs = sorted(method_refs - expected_nodes)
    bare_refs = re.findall(r"(?<![.A-Za-z0-9_])test_\d{2}_[A-Za-z0-9_]+", crosswalk_text)
    if unknown_refs or bare_refs:
        raise RuntimeError(f"crosswalk test references are not fully qualified/known: unknown={unknown_refs}, bare={bare_refs[:12]}")
    matrix_path = ROOT / "docs/M3/parallel/P7-alerts-notifications/REQUIREMENT_MATRIX.csv"
    with matrix_path.open(newline="", encoding="utf-8") as handle:
        matrix_rows = list(csv.DictReader(handle))
    matrix_ids = [row.get("requirement_id", "") for row in matrix_rows]
    if any(matrix_ids.count(f"CP04-C{n:02d}") != 1 for n in range(1, 31)):
        raise RuntimeError("requirement matrix must contain exactly one row for each CP04-C01 through C30")
    if any(matrix_ids.count(f"P7-T{n:02d}") != 1 for n in range(1, 14)):
        raise RuntimeError("requirement matrix must contain exactly one row for each P7-T01 through T13")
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
    return {
        "frozen_sources": [actual_sources[item] for item in expected_paths],
        "focused_cp04": focused,
        "complete_dynamic_regression": complete,
        "mutation_report": {
            "path": MUTATION_REPORT_REL.as_posix(),
            "bytes": len(report_data),
            "sha256": _sha256(report_data),
            "campaigns": report["campaign_count"],
            "campaigns_passed": report["campaigns_passed"],
            "all_mutants_single_assertion_failure": True,
            "all_restores_byte_identical": True,
        },
        "focused_test_nodes": len(expected_nodes),
        "cp04_crosswalk_control_count": 30,
        "p7_crosswalk_control_count": 13,
        "historical_evidence_preserved": historical,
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
    scope = _changed_path_scope(require_staged=require_staged)
    qualification = _verify_frozen_subject()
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
        "checkpoint": "P7_CP04_FINAL_FINITE_CLOSURE",
        "arena_session_date_utc": "2026-12-14",
        "generated_at_sandbox_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "repository": "abdelrahmanmohamedhafez7-droid/Agrisence",
        "branch": BRANCH,
        "authorized_execution_ref": EXECUTION_REF,
        "entry": {"head": head, "tree": tree, "parent": parents[0]},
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
        "publication_state_at_generation": "READY_FOR_SCOPED_NON_FORCE_EXECUTION_REF_PUBLICATION",
    }
    _write_json(ROOT / MANIFEST_REL, manifest)
    manifest_bytes = (ROOT / MANIFEST_REL).read_bytes()
    manifest_sha = _sha256(manifest_bytes)
    (ROOT / SIDECAR_REL).write_text(f"{manifest_sha}  {MANIFEST_REL.name}\n", encoding="ascii")
    pointer = {
        "schema": "p7-current-handoff-manifest-pointer/1",
        "checkpoint": "P7_CP04_FINAL_FINITE_CLOSURE",
        "status": "CURRENT",
        "authorized_execution_ref": EXECUTION_REF,
        "official_p7_hold": ACCEPTED_CP03_HEAD,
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
