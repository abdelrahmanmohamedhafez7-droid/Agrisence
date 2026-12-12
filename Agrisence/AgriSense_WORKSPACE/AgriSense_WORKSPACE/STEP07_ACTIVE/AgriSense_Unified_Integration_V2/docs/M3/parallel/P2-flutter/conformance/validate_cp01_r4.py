#!/usr/bin/env python3
"""Durable conformance validator for AgriSense P2-flutter CP01-R4."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECTED_BASE_COMMIT = "ad0ee98dfd76346f7e0e341b0558d8a023cf08d3"
EXPECTED_BASE_TREE = "2857740bc8733b6db5336f855138c854a476c451"
EXPECTED_R4_ENTRY_COMMIT = "28b9fabcc47a5a9cc627799a7107b39a89ba6f87"
EXPECTED_CP01_ENTRY_COMMIT = "89832b6a0c685fc0198ac3f81f751c877b470bd2"
EXPECTED_OPENAPI_SHA256 = "8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8"
OWNED_PREFIX = (
    "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
    "AgriSense_Unified_Integration_V2/docs/M3/parallel/P2-flutter/"
)

ALLOWED_CLASSIFICATIONS = {
    "IMPLEMENTED_VERIFIED",
    "IMPLEMENTED_NOT_VERIFIED",
    "SIMULATION_ONLY",
    "PROPOSED_MOCK_ONLY",
    "BLOCKED",
    "NOT_APPLICABLE",
}
ALLOWED_RESPONSE_STATUSES = {
    "OBSERVED_RUNTIME_RESPONSE",
    "SOURCE_DERIVED_RESPONSE",
    "PROPOSED_MOCK_RESPONSE",
    "UNRESOLVED_RESPONSE_CONTRACT",
}
ALLOWED_FIXTURE_PROVENANCE = {
    "OBSERVED_RUNTIME_RESPONSE",
    "OBSERVED_RUNTIME_NEGATIVE_VALIDATION",
    "SOURCE_DERIVED_RESPONSE",
}
VERIFIED_GET_PAIRS = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/iot/status"),
    ("GET", "/api/v1/iot/contracts"),
    ("GET", "/api/v1/providers"),
    ("GET", "/api/v1/profiles/crops"),
    ("GET", "/api/v1/models/registry"),
    ("GET", "/api/v1/workflow/plan"),
    ("GET", "/api/v1/integration/status"),
}
VERIFIED_NEG_PAIR = ("POST", "/api/v1/workflow/evaluate")

CREDENTIAL_PATTERNS = [
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"Authorization:\s*Bearer\s+[A-Za-z0-9._-]{16,}", re.IGNORECASE),
]

FORBIDDEN_PROPOSED_PATHS = ("/auth", "/login", "/token", "/jwt", "/ws", "/websocket", "/fcm", "/notifications")


class ValidationFailure(AssertionError):
    """Raised when a conformance validation check fails."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canon_sha(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(raw)


def _git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("utf-8") + data).hexdigest()


def _git(repo_root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=str(repo_root))


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValidationFailure(f"Invalid JSON in {path}: {exc}") from exc


def validate_original_evidence_preservation(p2_root: Path, repo_root: Path) -> dict:
    openapi_path = p2_root / "contracts" / "openapi-current.json"
    openapi_bytes = openapi_path.read_bytes()
    if _sha256_bytes(openapi_bytes) != EXPECTED_OPENAPI_SHA256:
        raise ValidationFailure("contracts/openapi-current.json SHA-256 modified")

    preserved_paths = [
        "contracts/openapi-current.json",
        "evidence/CP01-evidence.json",
        "evidence/CP01-runtime-verification.md",
        "SOURCE_PROVENANCE.json",
        "manifests/source-manifest.json",
    ]
    for sub in ("evidence/cp01", "evidence/cp01-r4", "schemas/current", "fixtures/current"):
        for f in sorted((p2_root / sub).rglob("*")):
            if f.is_file():
                preserved_paths.append(f.relative_to(p2_root).as_posix())

    for rel in preserved_paths:
        expected = _git(repo_root, "show", f"{EXPECTED_R4_ENTRY_COMMIT}:{OWNED_PREFIX}{rel}")
        actual = (p2_root / rel).read_bytes()
        if actual != expected:
            raise ValidationFailure(f"Preserved CP01/R4 artifact mutated: {rel}")

    return {"preserved_files_checked": len(preserved_paths), "openapi_sha256": EXPECTED_OPENAPI_SHA256}


def validate_source_identities(p2_root: Path, repo_root: Path) -> dict:
    base_tree = _git(repo_root, "rev-parse", f"{EXPECTED_BASE_COMMIT}^{{tree}}").decode().strip()
    if base_tree != EXPECTED_BASE_TREE:
        raise ValidationFailure(f"Base tree mismatch: {base_tree} != {EXPECTED_BASE_TREE}")

    src_prov_bytes = (p2_root / "SOURCE_PROVENANCE.json").read_bytes()
    src_man_bytes = (p2_root / "manifests" / "source-manifest.json").read_bytes()
    if src_prov_bytes != src_man_bytes:
        raise ValidationFailure("SOURCE_PROVENANCE.json differs from manifests/source-manifest.json")

    src_manifest = _load_json(p2_root / "manifests" / "source-manifest.json")
    blobs = src_manifest.get("pinned_source_blobs", [])
    if len(blobs) != 15:
        raise ValidationFailure(f"Expected 15 pinned_source_blobs, got {len(blobs)}")
    for entry in blobs:
        fpath = repo_root / entry["path"]
        if not fpath.is_file():
            raise ValidationFailure(f"Missing pinned source file: {entry['path']}")
        actual_blob = _git_blob_sha(fpath.read_bytes())
        if actual_blob != entry["blob"]:
            raise ValidationFailure(f"Blob mismatch for {entry['path']}: {actual_blob} != {entry['blob']}")
    return {"pinned_source_blobs": len(blobs), "base_tree": base_tree}


def validate_endpoint_inventory(p2_root: Path, repo_root: Path | None = None) -> dict:
    inv = _load_json(p2_root / "contracts" / "endpoint-inventory.json")
    openapi = _load_json(p2_root / "contracts" / "openapi-current.json")
    r4_ext = _load_json(p2_root / "evidence" / "cp01-r4" / "runtime-extraction.json")
    schemas = openapi.get("components", {}).get("schemas", {})

    visible = inv.get("operations", [])
    hidden = inv.get("source_only_routes", [])
    all_eps = visible + hidden

    if len(visible) != 56 or len(hidden) != 1 or len(all_eps) != 57:
        raise ValidationFailure(
            f"Expected 56 visible + 1 hidden = 57 routes, got {len(visible)} + {len(hidden)}"
        )

    seen_ids = set()
    seen_pairs = set()
    required_keys = {
        "endpoint_id",
        "method",
        "path",
        "source_location",
        "parameters",
        "response_contract",
        "status_codes_and_errors",
        "authorization",
        "consumer_classification",
        "ui_exposure_eligibility",
        "side_effects",
        "mutation_restrictions",
        "idempotency_and_retry",
        "journey_and_screen_applicability",
        "classification",
        "verification",
        "dependencies_and_limitations",
    }

    for ep in all_eps:
        missing = required_keys - set(ep.keys())
        if missing:
            raise ValidationFailure(f"Endpoint {ep.get('path')} missing keys: {sorted(missing)}")

        eid = ep["endpoint_id"]
        if not isinstance(eid, str) or not eid.strip():
            raise ValidationFailure("Empty endpoint_id")
        if eid in seen_ids:
            raise ValidationFailure(f"Duplicate endpoint_id: {eid}")
        seen_ids.add(eid)

        pair = (ep["method"], ep["path"])
        if pair in seen_pairs:
            raise ValidationFailure(f"Duplicate method/path pair: {pair}")
        seen_pairs.add(pair)

        cls = ep["classification"]
        if cls not in ALLOWED_CLASSIFICATIONS:
            raise ValidationFailure(f"Invalid classification {cls!r} on {pair}")
        if cls == "PROPOSED_MOCK_ONLY":
            raise ValidationFailure(f"Proposed mock capability present in live endpoint inventory: {pair}")

        for forbidden in FORBIDDEN_PROPOSED_PATHS:
            if forbidden in ep["path"].lower():
                raise ValidationFailure(f"Unclassified/forbidden proposed path in live inventory: {pair}")

        rc = ep["response_contract"]
        if rc["status"] not in ALLOWED_RESPONSE_STATUSES:
            raise ValidationFailure(f"Invalid response_contract.status {rc['status']!r} on {pair}")
        if rc["status"] == "PROPOSED_MOCK_RESPONSE":
            raise ValidationFailure(f"PROPOSED_MOCK_RESPONSE disallowed in current inventory: {pair}")

        if pair in VERIFIED_GET_PAIRS:
            if cls != "IMPLEMENTED_VERIFIED" or rc["status"] != "OBSERVED_RUNTIME_RESPONSE":
                raise ValidationFailure(f"Verified GET {pair} must be IMPLEMENTED_VERIFIED / OBSERVED_RUNTIME_RESPONSE")
            if not ep["verification"]["positive_runtime_verified"]:
                raise ValidationFailure(f"Verified GET {pair} must have positive_runtime_verified=true")
        elif pair == VERIFIED_NEG_PAIR:
            if cls != "IMPLEMENTED_VERIFIED" or rc["status"] != "SOURCE_DERIVED_RESPONSE":
                raise ValidationFailure(f"Verified negative POST {pair} classification/response mismatch")
            if ep["verification"]["positive_runtime_verified"] or not ep["verification"]["negative_validation_verified"]:
                raise ValidationFailure(f"Negative POST {pair} flags mismatch")
        else:
            if cls == "IMPLEMENTED_VERIFIED":
                raise ValidationFailure(f"Unverified route marked IMPLEMENTED_VERIFIED: {pair}")
            if rc["status"] == "OBSERVED_RUNTIME_RESPONSE":
                raise ValidationFailure(f"Unverified route marked OBSERVED_RUNTIME_RESPONSE: {pair}")

        if ep["verification"].get("ui_exposure_eligible_for_production") is not False:
            raise ValidationFailure(
                f"Production exposure must be false in development-only P2 package: {pair}"
            )
        if not ep["verification"].get("development_exposure_classification") or not ep["verification"].get("approval_dependency"):
            raise ValidationFailure(f"Missing development_exposure_classification/approval_dependency on {pair}")

        if ep["endpoint_id"] == "ep_v1_workflow_evaluate_post":
            if ep["verification"].get("positive_execution_classification") != "IMPLEMENTED_NOT_VERIFIED":
                raise ValidationFailure("ep_v1_workflow_evaluate_post must set positive_execution_classification='IMPLEMENTED_NOT_VERIFIED'")

        if ep["consumer_classification"] in {
            "ENGINEERING_ADMIN_CONFIG_MUTATION",
            "TRUSTED_INTERNAL_ADAPTER_ONLY",
            "SIMULATION_LIFECYCLE_ONLY",
            "SIMULATION_READ_ONLY",
            "LEGACY_COMPATIBILITY_HIDDEN",
        } and ep["verification"]["ui_exposure_eligible_for_production"]:
            raise ValidationFailure(f"Unsafe consumer class marked UI-eligible: {pair}")

        ref = ep.get("request_schema_ref")
        if ref is not None:
            if not ref.startswith("#/components/schemas/") or ref.split("/")[-1] not in schemas:
                raise ValidationFailure(f"Unresolved request_schema_ref {ref!r} on {pair}")

        if repo_root is not None:
            backend_root = repo_root / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2"
            src_file = backend_root / ep["source_location"]["file"]
            if not src_file.is_file():
                raise ValidationFailure(f"Missing source file {src_file}")
            if _git_blob_sha(src_file.read_bytes()) != ep["source_location"]["git_blob_sha1"]:
                raise ValidationFailure(f"Source blob mismatch on {pair}")

    openapi_pairs = {
        (m.upper(), p)
        for p, item in openapi.get("paths", {}).items()
        for m in item.keys()
        if m.lower() in {"get", "post", "put", "delete", "patch"}
    }
    visible_pairs = {(ep["method"], ep["path"]) for ep in visible}
    if visible_pairs != openapi_pairs:
        raise ValidationFailure(f"Visible inventory != OpenAPI pairs: {visible_pairs ^ openapi_pairs}")

    runtime_pairs = {(r["method"], r["path"]) for r in r4_ext.get("registered_routes", [])}
    if seen_pairs != runtime_pairs:
        raise ValidationFailure(f"Inventory != R4 runtime routes: {seen_pairs ^ runtime_pairs}")

    return {"endpoint_count": len(all_eps), "visible_count": len(visible), "hidden_count": len(hidden)}


def validate_schemas(p2_root: Path) -> dict:
    openapi = _load_json(p2_root / "contracts" / "openapi-current.json")
    schemas = openapi.get("components", {}).get("schemas", {})
    schema_manifest = _load_json(p2_root / "schemas" / "current" / "schema-manifest.json")
    if len(schemas) != 22 or len(schema_manifest.get("schemas", [])) != 22:
        raise ValidationFailure("Expected 22 OpenAPI component schemas")
    for entry in schema_manifest["schemas"]:
        name = entry["name"]
        obj = _load_json(p2_root / "schemas" / "current" / entry["path"])
        if name not in schemas or obj != schemas[name]:
            raise ValidationFailure(f"Schema mismatch for {name}")
    return {"schema_count": len(schemas)}


def validate_fixtures(p2_root: Path) -> dict:
    fdir = p2_root / "fixtures" / "current"
    manifest = _load_json(fdir / "fixture-manifest.json")
    cp01 = _load_json(p2_root / "evidence" / "cp01" / "runtime-extraction.json")
    r4 = _load_json(p2_root / "evidence" / "cp01-r4" / "runtime-extraction.json")
    inv = _load_json(p2_root / "contracts" / "endpoint-inventory.json")

    ep_by_id = {op["endpoint_id"]: op for op in inv["operations"]}
    cp01_by_pair = {(r["method"], r["path"]): r for r in cp01["requests"]}
    r4_by_pair = {(r["method"], r["path"]): r for r in r4["requests"]}

    entries = manifest.get("fixtures", [])
    actual_json_files = {p.name for p in fdir.glob("*.json") if p.name != "fixture-manifest.json"}
    listed_files = {e["path"] for e in entries}
    if actual_json_files != listed_files:
        raise ValidationFailure(f"Fixture manifest/file mismatch: {actual_json_files ^ listed_files}")
    if len(entries) != 9:
        raise ValidationFailure(f"Expected 9 verified current fixtures, got {len(entries)}")

    for entry in entries:
        prov = entry.get("provenance_classification")
        if prov not in ALLOWED_FIXTURE_PROVENANCE or prov == "SOURCE_DERIVED_RESPONSE":
            # In current runtime-verified directory, only runtime-observed fixtures are allowed
            raise ValidationFailure(f"Invalid or disallowed current fixture provenance {prov!r} in {entry.get('path')}")
        fpath = fdir / entry["path"]
        raw = fpath.read_bytes()
        if len(raw) != entry["bytes"] or _sha256_bytes(raw) != entry["sha256"]:
            raise ValidationFailure(f"Fixture file hash/size mismatch for {entry['path']}")
        fix = _load_json(fpath)
        if fix.get("provenance_classification") != prov:
            raise ValidationFailure(f"Fixture provenance_classification mismatch in {entry['path']}")
        if fix.get("fixture_scope") != "CURRENT_VERIFIED_RUNTIME_OBSERVATION":
            raise ValidationFailure(f"Unexpected fixture_scope in {entry['path']}")
        if not fix.get("runtime_subject") or not fix.get("verification_environment"):
            raise ValidationFailure(f"Missing runtime_subject or verification_environment in {entry['path']}")
        eid = fix.get("endpoint_id")
        if eid not in ep_by_id:
            raise ValidationFailure(f"Unknown endpoint_id {eid!r} in {entry['path']}")
        ep = ep_by_id[eid]
        if (fix.get("method"), fix.get("path")) != (ep["method"], ep["path"]):
            raise ValidationFailure(f"Method/path mismatch vs endpoint_id in {entry['path']}")

        canon = _canon_sha({"request": fix["request"], "status": fix["http_status"], "response": fix["response"]})
        if fix.get("payload_sha256") != canon or entry.get("payload_sha256") != canon:
            raise ValidationFailure(f"Payload hash mismatch in {entry['path']}")

        pair = (fix["method"], fix["path"])
        if pair not in r4_by_pair or pair not in cp01_by_pair:
            raise ValidationFailure(f"Fixture {pair} missing from CP01/R4 runtime evidence")
        if r4_by_pair[pair]["response"] != fix["response"] or cp01_by_pair[pair]["response"] != fix["response"]:
            raise ValidationFailure(f"Fixture response differs from runtime extraction for {pair}")

    return {"fixture_count": len(entries)}


def validate_all_json_files(p2_root: Path) -> dict:
    json_files = sorted(p2_root.rglob("*.json"))
    for jf in json_files:
        _load_json(jf)
    return {"json_files_parsed": len(json_files)}


def validate_artifact_manifest(p2_root: Path) -> dict:
    manifest_path = p2_root / "manifests" / "artifact-manifest.json"
    man = _load_json(manifest_path)
    if man.get("manifest_self_hash") != "NOT_RECORDED_SELF_REFERENTIAL":
        raise ValidationFailure("artifact-manifest.json must declare manifest_self_hash='NOT_RECORDED_SELF_REFERENTIAL'")
    if man.get("lane_accepted") is not False or man.get("project_accepted") is not False:
        raise ValidationFailure("lane_accepted and project_accepted must remain false")

    entries = man.get("artifacts", [])
    listed = {e["path"]: e for e in entries}
    if len(listed) != len(entries):
        raise ValidationFailure("Duplicate paths in artifact-manifest.json")

    actual_files = {
        p.relative_to(p2_root).as_posix()
        for p in p2_root.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and not p.name.endswith(".pyc")
        and p.relative_to(p2_root).as_posix() != "manifests/artifact-manifest.json"
    }
    if set(listed.keys()) != actual_files:
        missing = sorted(actual_files - set(listed.keys()))
        extra = sorted(set(listed.keys()) - actual_files)
        raise ValidationFailure(f"Manifest path mismatch: missing={missing}, extra={extra}")

    for rel, item in listed.items():
        data = (p2_root / rel).read_bytes()
        if len(data) != item["bytes"] or _sha256_bytes(data) != item["sha256"]:
            raise ValidationFailure(f"Manifest byte/SHA mismatch for {rel}")

    return {"manifest_entries": len(entries), "total_files_including_manifest": len(entries) + 1}


def validate_credentials_and_scope(p2_root: Path, repo_root: Path) -> dict:
    scanned = 0
    for f in sorted(p2_root.rglob("*")):
        if not f.is_file() or "__pycache__" in f.parts or f.name.endswith(".pyc"):
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        scanned += 1
        for pat in CREDENTIAL_PATTERNS:
            if pat.search(text):
                raise ValidationFailure(f"Potential credential pattern matched in {f.relative_to(p2_root)}")

    porcelain = _git(repo_root, "status", "--porcelain", "-uall").decode("utf-8").splitlines()
    for line in porcelain:
        path_part = line[3:]
        if " -> " in path_part:
            path_part = path_part.split(" -> ", 1)[1]
        if not path_part.startswith(OWNED_PREFIX):
            raise ValidationFailure(f"Changed/untracked path outside P2 owned root: {line}")

    return {"files_scanned_for_credentials": scanned, "changed_paths_under_p2": len(porcelain)}


def validate_historical_r4_transfer_inventory(p2_root: Path, repo_root: Path) -> dict:
    """Validate preserved historical R4 transfer inventory against 89832b6a -> 28b9fabcc."""
    inv_path = p2_root / "evidence" / "cp01-r4" / "transfer-inventory.json"
    inv = _load_json(inv_path)
    if inv.get("applies_to_entry_commit") != EXPECTED_CP01_ENTRY_COMMIT:
        raise ValidationFailure("Historical R4 transfer-inventory applies_to_entry_commit mismatch")
    r4_diff = _git(
        repo_root, "diff", "--name-status", EXPECTED_CP01_ENTRY_COMMIT, EXPECTED_R4_ENTRY_COMMIT
    ).decode("utf-8").splitlines()
    r4_ops = {
        p[len(OWNED_PREFIX):]: op
        for line in r4_diff
        for op, p in [line.split("\t", 1)]
        if p.startswith(OWNED_PREFIX)
        and p[len(OWNED_PREFIX):] not in {"manifests/artifact-manifest.json", "evidence/cp01-r4/transfer-inventory.json"}
    }
    listed = {e["relative_path"]: e for e in inv.get("files", [])}
    if set(listed.keys()) != set(r4_ops.keys()):
        raise ValidationFailure("Historical R4 transfer-inventory mismatch vs 89832b6a..28b9fabcc")
    for rel, entry in listed.items():
        data = _git(repo_root, "show", f"{EXPECTED_R4_ENTRY_COMMIT}:{OWNED_PREFIX}{rel}")
        if entry["bytes"] != len(data) or entry["sha256"] != _sha256_bytes(data) or entry["git_blob"] != _git_blob_sha(data):
            raise ValidationFailure(f"Historical R4 transfer blob/hash mismatch on {rel}")
    return {"historical_r4_transfer_files": len(listed)}


def validate_transfer_inventory(p2_root: Path, repo_root: Path) -> dict:
    inv_rel = "evidence/cp02a/transfer-inventory.json"
    inv_path = p2_root / inv_rel
    inv = _load_json(inv_path)
    if inv.get("applies_to_entry_commit") != EXPECTED_R4_ENTRY_COMMIT:
        raise ValidationFailure("transfer-inventory applies_to_entry_commit mismatch")

    tree_lines = _git(
        repo_root, "ls-tree", "-r", EXPECTED_R4_ENTRY_COMMIT, "--", OWNED_PREFIX
    ).decode("utf-8").splitlines()
    r4_blobs = {}
    for line in tree_lines:
        meta, full_path = line.split("\t", 1)
        _mode, _kind, blob_sha = meta.split()
        r4_blobs[full_path[len(OWNED_PREFIX):]] = blob_sha

    disk_files = {
        p.relative_to(p2_root).as_posix()
        for p in p2_root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
    }

    excluded = {"manifests/artifact-manifest.json", inv_rel}
    actual_non_excluded = {}
    for rel in sorted((set(r4_blobs.keys()) | disk_files) - excluded):
        in_r4 = rel in r4_blobs
        on_disk = rel in disk_files
        if in_r4 and not on_disk:
            actual_non_excluded[rel] = "D"
        elif not in_r4 and on_disk:
            actual_non_excluded[rel] = "A"
        elif in_r4 and on_disk:
            if _git_blob_sha((p2_root / rel).read_bytes()) != r4_blobs[rel]:
                actual_non_excluded[rel] = "M"

    expected_listed = {e["relative_path"]: e for e in inv.get("files", [])}

    if set(expected_listed.keys()) != set(actual_non_excluded.keys()):
        raise ValidationFailure(
            f"Transfer inventory mismatch: extra={set(expected_listed) - set(actual_non_excluded)}, "
            f"missing={set(actual_non_excluded) - set(expected_listed)}"
        )

    for rel, entry in expected_listed.items():
        data = (p2_root / rel).read_bytes()
        if entry["op"] != actual_non_excluded[rel]:
            raise ValidationFailure(f"Transfer op mismatch on {rel}: {entry['op']} != {actual_non_excluded[rel]}")
        if entry["bytes"] != len(data) or entry["sha256"] != _sha256_bytes(data) or entry["git_blob"] != _git_blob_sha(data):
            raise ValidationFailure(f"Transfer hash/blob mismatch on {rel}")

    return {"transfer_inventory_files": len(expected_listed)}


def run_negative_controls(p2_root: Path) -> dict:
    results = {}
    with tempfile.TemporaryDirectory(prefix="p2-cp01-r4-neg-") as tmp:
        tmp_p2 = Path(tmp) / "P2-flutter"
        shutil.copytree(p2_root, tmp_p2, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

        # 1. Duplicate endpoint_id
        inv_path = tmp_p2 / "contracts" / "endpoint-inventory.json"
        orig_inv = inv_path.read_text(encoding="utf-8")
        inv = json.loads(orig_inv)
        inv["operations"][1]["endpoint_id"] = inv["operations"][0]["endpoint_id"]
        inv_path.write_text(json.dumps(inv), encoding="utf-8")
        try:
            validate_endpoint_inventory(tmp_p2)
        except ValidationFailure as exc:
            results["duplicate_endpoint_id"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control failed: duplicate_endpoint_id was not caught")
        inv_path.write_text(orig_inv, encoding="utf-8")

        # 2. Incorrect fixture provenance
        fman_path = tmp_p2 / "fixtures" / "current" / "fixture-manifest.json"
        orig_fman = fman_path.read_text(encoding="utf-8")
        fman = json.loads(orig_fman)
        fman["fixtures"][0]["provenance_classification"] = "PROPOSED_MOCK_RESPONSE"
        fman_path.write_text(json.dumps(fman), encoding="utf-8")
        try:
            validate_fixtures(tmp_p2)
        except ValidationFailure as exc:
            results["incorrect_fixture_provenance"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control failed: incorrect_fixture_provenance was not caught")
        fman_path.write_text(orig_fman, encoding="utf-8")

        # 3. Incorrect manifest hash
        aman_path = tmp_p2 / "manifests" / "artifact-manifest.json"
        orig_aman = aman_path.read_text(encoding="utf-8")
        aman = json.loads(orig_aman)
        aman["artifacts"][0]["sha256"] = "0" * 64
        aman_path.write_text(json.dumps(aman), encoding="utf-8")
        try:
            validate_artifact_manifest(tmp_p2)
        except ValidationFailure as exc:
            results["incorrect_manifest_hash"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control failed: incorrect_manifest_hash was not caught")
        aman_path.write_text(orig_aman, encoding="utf-8")

        # 4. Unclassified proposed live capability
        inv = json.loads(orig_inv)
        inv["operations"][0]["classification"] = "PROPOSED_MOCK_ONLY"
        inv_path.write_text(json.dumps(inv), encoding="utf-8")
        try:
            validate_endpoint_inventory(tmp_p2)
        except ValidationFailure as exc:
            results["unclassified_proposed_live_capability"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control failed: unclassified_proposed_live_capability was not caught")
        inv_path.write_text(orig_inv, encoding="utf-8")

        # 5. Unapproved production exposure on an otherwise valid candidate route
        inv = json.loads(orig_inv)
        target_op = next(op for op in inv["operations"] if op["endpoint_id"] == "ep_v1_health_get")
        target_op["verification"]["ui_exposure_eligible_for_production"] = True
        inv_path.write_text(json.dumps(inv), encoding="utf-8")
        try:
            validate_endpoint_inventory(tmp_p2)
        except ValidationFailure as exc:
            results["unapproved_production_exposure_candidate_route"] = {"caught": True, "error": str(exc)}
        else:
            raise ValidationFailure("Negative control failed: unapproved_production_exposure_candidate_route was not caught")
        inv_path.write_text(orig_inv, encoding="utf-8")

    return results


def run_all(p2_root: Path, *, check_transfer: bool = True) -> dict:
    repo_root = Path(_git(p2_root, "rev-parse", "--show-toplevel").decode().strip())
    positive = {
        "original_evidence_preservation": validate_original_evidence_preservation(p2_root, repo_root),
        "historical_r4_transfer_inventory": validate_historical_r4_transfer_inventory(p2_root, repo_root),
        "source_identities": validate_source_identities(p2_root, repo_root),
        "endpoint_inventory": validate_endpoint_inventory(p2_root, repo_root),
        "schemas": validate_schemas(p2_root),
        "fixtures": validate_fixtures(p2_root),
        "json_syntax": validate_all_json_files(p2_root),
        "artifact_manifest": validate_artifact_manifest(p2_root),
        "credentials_and_scope": validate_credentials_and_scope(p2_root, repo_root),
    }
    if check_transfer:
        positive["transfer_inventory"] = validate_transfer_inventory(p2_root, repo_root)
    negative = run_negative_controls(p2_root)
    return {"status": "PASS", "positive": positive, "negative": negative}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate P2 CP01-R4 qualification package.")
    parser.add_argument(
        "--p2-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Path to P2-flutter root.",
    )
    parser.add_argument("--skip-transfer", action="store_true", help="Skip transfer-inventory validation.")
    parser.add_argument("--output-json", type=Path, default=None, help="Optional JSON report output.")
    args = parser.parse_args()

    res = run_all(args.p2_root.resolve(), check_transfer=not args.skip_transfer)
    if args.output_json:
        args.output_json.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
