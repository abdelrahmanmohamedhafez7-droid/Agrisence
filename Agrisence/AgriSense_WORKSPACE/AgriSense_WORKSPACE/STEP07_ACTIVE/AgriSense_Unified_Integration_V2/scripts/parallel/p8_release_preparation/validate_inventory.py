#!/usr/bin/env python3
"""Validate P8 release inventory structure, scope, and immutable Git identities.

This is a read-only verifier. It never changes source files, Git refs, or evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

STATUSES = {
    "SOURCE_VERIFIED",
    "HISTORICAL_EVIDENCE",
    "PROPOSED",
    "EXTERNAL_PENDING",
    "INTEGRATION_PENDING",
    "NOT_EXECUTED",
    "BLOCKED",
}
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
TEST_RECORD_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
TEST_NODE_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./:\[\]-]{0,511}$")
# Trusted production authority; independent of caller-controlled inventory metadata.
PRODUCTION_REPOSITORY_NAME = "abdelrahmanmohamedhafez7-droid/Agrisence"
PRODUCTION_REPOSITORY_ID = 1465939392
REQUIRED_M5_REQUIREMENT_IDS = {"M5-01", "M5-02", "M5-03", "M5-04", "M5-05"}
ALLOWED_PATH_PREFIXES = (
    "docs/M3/parallel/P8-release-preparation/",
    "scripts/parallel/p8_release_preparation/",
    "tests/parallel/p8_release_preparation/",
)
PROTECTED_PATH_PREFIXES = (
    "iot/", "services/", "api/", "docs/M3/central_integration/",
    "docs/M3/parallel/P1-", "docs/M3/parallel/P2-",
    "docs/M3/parallel/P3-", "docs/M3/parallel/P4-",
    "docs/M3/parallel/P5-", "docs/M3/parallel/P6-",
    "docs/M3/parallel/P7-", "migrations/", "schedulers/",
)
REQUIRED_TOP_LEVEL = {
    "schema_version", "repository", "inventory_scope", "allowed_paths",
    "protected_paths", "proposed_write_paths", "status_vocabulary", "reference_bindings", "source_records", "execution_subjects", "assertions",
    "requirement_records", "test_inventory", "test_exclusions",
}
REQUIRED_SOURCE_FIELDS = {
    "id", "source_ref", "commit", "tree", "path", "blob", "mode",
    "sha256", "status", "claim",
}
REQUIRED_SUBJECT_FIELDS = {"id", "source_ref", "commit", "tree", "parents", "status", "subject_type", "claim"}
REQUIRED_ASSERTION_FIELDS = {"id", "claim", "status", "source_refs"}
REQUIRED_REQUIREMENT_FIELDS = {
    "id", "name", "source_refs", "current_scope", "existing_evidence",
    "existing_evidence_status", "pending_evidence", "intended_checkpoint",
    "integration_prerequisite", "status",
}
REQUIRED_TEST_FIELDS = {"id", "node_id", "status", "scope"}


class InventoryError(ValueError):
    """Raised when a release inventory is incomplete, inconsistent, or unsafe."""


def _git(repo: Path, *args: str) -> bytes:
    try:
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], stderr=subprocess.PIPE
        )
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip()
        raise InventoryError(f"git {' '.join(args)} failed: {detail}") from exc


def check_relative_path(value: Any, *, allowlist: tuple[str, ...] = ALLOWED_PATH_PREFIXES) -> str:
    if not isinstance(value, str) or not value:
        raise InventoryError("path must be a non-empty string")
    if "\\" in value or "\x00" in value:
        raise InventoryError(f"path is not canonical POSIX: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in value.split("/")):
        raise InventoryError(f"path traversal or absolute path rejected: {value!r}")
    normalized = path.as_posix()
    if any(normalized.startswith(prefix) for prefix in PROTECTED_PATH_PREFIXES):
        raise InventoryError(f"protected path rejected: {normalized}")
    if not any(normalized.startswith(prefix) for prefix in allowlist):
        raise InventoryError(f"path outside exact P8 write allowlist: {normalized}")
    return normalized


def _required_fields(record: Any, required: set[str], label: str) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise InventoryError(f"{label} must be an object")
    missing = sorted(required - record.keys())
    if missing:
        raise InventoryError(f"{label} missing required fields: {', '.join(missing)}")
    return record


def _validate_identity(repo: Path, record: dict[str, Any]) -> None:
    for key in ("commit", "tree", "blob"):
        if not isinstance(record[key], str) or not HEX40.fullmatch(record[key]):
            raise InventoryError(f"{record['id']}: malformed immutable {key}")
    if not isinstance(record["sha256"], str) or not HEX64.fullmatch(record["sha256"]):
        raise InventoryError(f"{record['id']}: malformed SHA256")
    if record["mode"] not in {"100644", "100755", "120000"}:
        raise InventoryError(f"{record['id']}: unsupported or missing Git mode")
    if record["status"] not in STATUSES:
        raise InventoryError(f"{record['id']}: unknown status {record['status']!r}")
    if not record["source_ref"] or not record["claim"]:
        raise InventoryError(f"{record['id']}: source_ref and claim must be non-empty")

    commit = record["commit"]
    actual_tree = _git(repo, "rev-parse", f"{commit}^{{tree}}").decode().strip()
    if actual_tree != record["tree"]:
        raise InventoryError(
            f"{record['id']}: tree mismatch for {commit}: {actual_tree} != {record['tree']}"
        )
    path = record["path"]
    if not isinstance(path, str) or not path or path.startswith("/") or ".." in PurePosixPath(path).parts:
        raise InventoryError(f"{record['id']}: source path must be repository-relative")
    rows = _git(repo, "ls-tree", "-r", commit, "--", path).decode().splitlines()
    matches = [row for row in rows if row.split("\t", 1)[-1] == path]
    if len(matches) != 1:
        raise InventoryError(f"{record['id']}: source path is missing or ambiguous at pinned commit")
    metadata, _ = matches[0].split("\t", 1)
    mode, obj_type, blob = metadata.split()
    if obj_type != "blob" or mode != record["mode"] or blob != record["blob"]:
        raise InventoryError(f"{record['id']}: Git mode/blob identity mismatch at pinned source")
    raw = _git(repo, "cat-file", "blob", blob)
    actual_sha = hashlib.sha256(raw).hexdigest()
    if actual_sha != record["sha256"]:
        raise InventoryError(f"{record['id']}: source SHA256 mismatch")


def validate_inventory(
    inventory: Any,
    repo_root: str | Path,
    *,
    expected_repository_name: str | None = None,
    expected_repository_id: int | None = None,
    verify_git: bool = True,
) -> dict[str, int]:
    """Validate against an independently trusted repository identity.

    Synthetic callers must explicitly supply their fixture name and ID. The
    production CLI supplies the compiled-in authorized repository pair. Local
    Git-object consistency is not authenticated proof of remote ownership.
    """
    if not isinstance(expected_repository_name, str) or not expected_repository_name.strip():
        raise InventoryError("trusted expected repository name is required")
    if isinstance(expected_repository_id, bool) or not isinstance(expected_repository_id, int) or expected_repository_id <= 0:
        raise InventoryError("trusted expected repository ID is required")
    inv = _required_fields(inventory, REQUIRED_TOP_LEVEL, "inventory")
    if inv["schema_version"] != 1:
        raise InventoryError("schema_version must equal 1")
    repository = inv["repository"]
    if not isinstance(repository, dict):
        raise InventoryError("repository identity is required")
    if repository.get("name") != expected_repository_name:
        raise InventoryError("inventory repository name does not match trusted expected repository name")
    repository_id = repository.get("repository_id")
    if isinstance(repository_id, bool) or not isinstance(repository_id, int) or repository_id != expected_repository_id:
        raise InventoryError("inventory repository ID does not match trusted expected repository ID")
    if not isinstance(inv["inventory_scope"], str) or not inv["inventory_scope"].strip():
        raise InventoryError("inventory_scope is required")
    if inv["status_vocabulary"] != sorted(STATUSES):
        raise InventoryError("status_vocabulary must exactly declare the supported status values")
    if not isinstance(inv["allowed_paths"], list) or not inv["allowed_paths"]:
        raise InventoryError("allowed_paths must be a non-empty list")
    normalized_allowlist = tuple(inv["allowed_paths"])
    if normalized_allowlist != ALLOWED_PATH_PREFIXES:
        raise InventoryError("allowed_paths must equal the exact P8 namespace allowlist")
    if not isinstance(inv["protected_paths"], list) or not inv["protected_paths"]:
        raise InventoryError("protected_paths must declare protected scope")
    proposed = inv["proposed_write_paths"]
    if not isinstance(proposed, list) or not proposed:
        raise InventoryError("proposed_write_paths must enumerate the complete candidate write set")
    normalized_proposed = [check_relative_path(path, allowlist=normalized_allowlist) for path in proposed]
    if len(normalized_proposed) != len(set(normalized_proposed)):
        raise InventoryError("proposed_write_paths contains duplicates")

    raw_bindings = inv["reference_bindings"]
    if not isinstance(raw_bindings, list) or not raw_bindings:
        raise InventoryError("reference_bindings must pin source refs to immutable commits")
    ref_bindings: dict[str, str] = {}
    for index, raw in enumerate(raw_bindings):
        record = _required_fields(raw, {"ref", "commit", "status", "binding_basis"}, f"reference_bindings[{index}]")
        if not isinstance(record["ref"], str) or not record["ref"] or not HEX40.fullmatch(str(record["commit"])):
            raise InventoryError(f"reference_bindings[{index}]: malformed ref/commit")
        if record["status"] not in STATUSES or not record["binding_basis"]:
            raise InventoryError(f"reference_bindings[{index}]: invalid classification or missing binding basis")
        if record["ref"] in ref_bindings:
            raise InventoryError(f"reference_bindings[{index}]: duplicate ref binding")
        ref_bindings[record["ref"]] = record["commit"]

    source_records = inv["source_records"]
    if not isinstance(source_records, list) or not source_records:
        raise InventoryError("source_records must be a non-empty list")
    source_ids: set[str] = set()
    source_tuples: dict[tuple[str, str], tuple[str, str, str]] = {}
    repo = Path(repo_root).resolve()
    for index, raw in enumerate(source_records):
        record = _required_fields(raw, REQUIRED_SOURCE_FIELDS, f"source_records[{index}]")
        source_id = record["id"]
        if not isinstance(source_id, str) or not source_id.strip() or source_id in source_ids:
            raise InventoryError(f"source_records[{index}]: source id missing or duplicated")
        source_ids.add(source_id)
        if not isinstance(record["commit"], str) or not HEX40.fullmatch(record["commit"]):
            raise InventoryError(f"{source_id}: malformed immutable commit")
        if record["source_ref"] not in ref_bindings or ref_bindings[record["source_ref"]] != record["commit"]:
            raise InventoryError(f"{source_id}: source ref is missing or bound to a different commit")
        if not isinstance(record["path"], str):
            raise InventoryError(f"{source_id}: path must be a string")
        key = (record["commit"], record["path"])
        identity = (record["tree"], record["blob"], record["sha256"])
        prior = source_tuples.setdefault(key, identity)
        if prior != identity:
            raise InventoryError(f"{source_id}: contradictory identities for same commit/path")
        if verify_git:
            _validate_identity(repo, record)
        elif record["status"] not in STATUSES:
            raise InventoryError(f"{source_id}: unknown status")

    subjects = inv["execution_subjects"]
    if not isinstance(subjects, list) or not subjects:
        raise InventoryError("execution_subjects must enumerate immutable commit subjects")
    subject_ids: set[str] = set()
    for index, raw in enumerate(subjects):
        record = _required_fields(raw, REQUIRED_SUBJECT_FIELDS, f"execution_subjects[{index}]")
        subject_id = record["id"]
        if not isinstance(subject_id, str) or not subject_id.strip() or subject_id in subject_ids:
            raise InventoryError(f"execution_subjects[{index}]: id missing or duplicated")
        subject_ids.add(subject_id)
        if not HEX40.fullmatch(str(record["commit"])) or not HEX40.fullmatch(str(record["tree"])):
            raise InventoryError(f"{subject_id}: malformed immutable commit/tree")
        if record["status"] not in STATUSES:
            raise InventoryError(f"{subject_id}: invalid subject status")
        if not record["source_ref"] or not record["subject_type"] or not record["claim"]:
            raise InventoryError(f"{subject_id}: source_ref, subject_type, and claim are required")
        if record["source_ref"] not in ref_bindings or ref_bindings[record["source_ref"]] != record["commit"]:
            raise InventoryError(f"{subject_id}: source ref is missing or bound to a different commit")
        actual_tree = _git(repo, "rev-parse", f"{record['commit']}^{{tree}}").decode().strip()
        if actual_tree != record["tree"]:
            raise InventoryError(f"{subject_id}: execution subject tree mismatch")
        actual_parents = _git(repo, "rev-list", "--parents", "-n", "1", record["commit"]).decode().split()[1:]
        if not isinstance(record["parents"], list) or record["parents"] != actual_parents:
            raise InventoryError(f"{subject_id}: execution subject parent mismatch")

    assertions = inv["assertions"]
    if not isinstance(assertions, list) or not assertions:
        raise InventoryError("assertions must be a non-empty list")
    assertion_ids: set[str] = set()
    for index, raw in enumerate(assertions):
        record = _required_fields(raw, REQUIRED_ASSERTION_FIELDS, f"assertions[{index}]")
        if not isinstance(record["id"], str) or record["id"] in assertion_ids:
            raise InventoryError(f"assertions[{index}]: id missing or duplicated")
        assertion_ids.add(record["id"])
        if record["status"] not in STATUSES:
            raise InventoryError(f"{record['id']}: invalid assertion status")
        if not isinstance(record["claim"], str) or not record["claim"].strip():
            raise InventoryError(f"{record['id']}: assertion claim is required")
        refs = record["source_refs"]
        if not isinstance(refs, list) or not refs or any(ref not in source_ids for ref in refs):
            raise InventoryError(f"{record['id']}: missing or unknown source reference")
        # A claim cannot promote non-executable records to a runtime PASS.
        if record["status"] == "SOURCE_VERIFIED" and any(
            inv_source_status(source_records, ref) not in {"SOURCE_VERIFIED", "HISTORICAL_EVIDENCE"}
            for ref in refs
        ):
            raise InventoryError(f"{record['id']}: source claim references a non-source record")

    requirements = inv["requirement_records"]
    if not isinstance(requirements, list) or not requirements:
        raise InventoryError("requirement_records must be a non-empty list")
    requirement_ids: set[str] = set()
    for index, raw in enumerate(requirements):
        record = _required_fields(raw, REQUIRED_REQUIREMENT_FIELDS, f"requirement_records[{index}]")
        if not isinstance(record["id"], str) or record["id"] in requirement_ids:
            raise InventoryError(f"requirement_records[{index}]: id missing or duplicated")
        requirement_ids.add(record["id"])
        if record["status"] not in STATUSES or record["existing_evidence_status"] not in STATUSES:
            raise InventoryError(f"{record['id']}: invalid evidence classification")
        for field in ("current_scope", "existing_evidence", "pending_evidence", "intended_checkpoint", "integration_prerequisite"):
            if not isinstance(record[field], str) or not record[field].strip():
                raise InventoryError(f"{record['id']}: {field} must be explicit")
        refs = record["source_refs"]
        if not isinstance(refs, list) or not refs or any(ref not in source_ids for ref in refs):
            raise InventoryError(f"{record['id']}: missing or unknown source reference")
    if (expected_repository_name, expected_repository_id) == (PRODUCTION_REPOSITORY_NAME, PRODUCTION_REPOSITORY_ID):
        if requirement_ids != REQUIRED_M5_REQUIREMENT_IDS:
            raise InventoryError("production P8 inventory must declare exactly M5-01 through M5-05")

    tests = inv["test_inventory"]
    if not isinstance(tests, list) or not tests:
        raise InventoryError("test_inventory must explicitly enumerate tests")
    test_ids: set[str] = set()
    test_node_ids: set[str] = set()
    for index, raw in enumerate(tests):
        record = _required_fields(raw, REQUIRED_TEST_FIELDS, f"test_inventory[{index}]")
        test_id = record["id"]
        if not isinstance(test_id, str) or not TEST_RECORD_ID.fullmatch(test_id):
            raise InventoryError(f"test_inventory[{index}]: malformed test record id")
        if test_id in test_ids:
            raise InventoryError(f"test_inventory[{index}]: duplicate test record id")
        test_ids.add(test_id)
        node_id = record["node_id"]
        if not isinstance(node_id, str) or not TEST_NODE_ID.fullmatch(node_id):
            raise InventoryError(f"{test_id}: malformed or empty test node_id")
        if node_id in test_node_ids:
            raise InventoryError(f"{test_id}: duplicate test node_id")
        test_node_ids.add(node_id)
        if record["status"] not in {"COLLECTED", "EXECUTED", "EXCLUDED"}:
            raise InventoryError(f"{test_id}: invalid test inventory state")
        if not isinstance(record["scope"], str) or not record["scope"].strip():
            raise InventoryError(f"{test_id}: test scope is required")

    exclusions = inv["test_exclusions"]
    if not isinstance(exclusions, list) or not exclusions:
        raise InventoryError("test_exclusions must explicitly record unrun populations")
    for index, raw in enumerate(exclusions):
        record = _required_fields(raw, {"scope", "reason", "status"}, f"test_exclusions[{index}]")
        if record["status"] != "EXCLUDED" or not record["scope"] or not record["reason"]:
            raise InventoryError(f"test_exclusions[{index}]: explicit EXCLUDED scope and reason required")

    return {
        "reference_bindings": len(ref_bindings),
        "source_records": len(source_records),
        "execution_subjects": len(subjects),
        "assertions": len(assertions),
        "requirements": len(requirements),
        "test_inventory": len(tests),
        "test_exclusions": len(exclusions),
    }


def inv_source_status(records: list[dict[str, Any]], source_id: str) -> str:
    return next(record["status"] for record in records if record["id"] == source_id)


def load_inventory(path: str | Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise InventoryError(f"cannot parse inventory: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--repo-root", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        counts = validate_inventory(
            load_inventory(args.inventory),
            args.repo_root,
            expected_repository_name=PRODUCTION_REPOSITORY_NAME,
            expected_repository_id=PRODUCTION_REPOSITORY_ID,
        )
    except InventoryError as exc:
        print(f"INVENTORY_REJECTED: {exc}", file=sys.stderr)
        return 2
    print("INVENTORY_VALID: " + json.dumps(counts, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
