#!/usr/bin/env python3
"""P3-01-R1 structural validator (revision 2).

Run from the repository root:

    python3 docs/M3/parallel/P3-engineering-gui/evidence/P3-01-R1/validate_p3_01_r1.py

The validator checks document structure, internal consistency, committed-path
scope and manifest coverage. It does **not** execute the backend, does not
render the GUI, and does not convert a source-analysis check into a runtime
verification result.

Revision 2 adds, per the independent P3 review:

* committed-delta scope checks against the immutable base and against the
  current checkpoint entry commit, using NUL-delimited Git output;
* a staged-delta scope check intended to run before publication;
* subprocess return-code checking (a failed Git command is never treated as an
  empty, therefore passing, result);
* manifest completeness (every owned file must have an entry, not merely every
  entry must hash correctly);
* targeted negative controls executed against isolated temporary copies, never
  against the authoritative tree.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

IMMUTABLE_BASE = "ad0ee98dfd76346f7e0e341b0558d8a023cf08d3"
DEFAULT_ENTRY = "0b8f9c17e5c90bed00f4ff51e4ec4d19bae105ce"

BACKEND_REL = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
               "STEP07_ACTIVE/AgriSense_Unified_Integration_V2")
DELIVERY_REL = os.path.join(BACKEND_REL, "docs/M3/parallel/P3-engineering-gui")
ENGINEERING_REL = os.path.join(BACKEND_REL, "engineering_gui")
OWNED_ROOTS = [DELIVERY_REL, ENGINEERING_REL]

ALLOWED_STATUSES = {
    "IMPLEMENTED_VERIFIED",
    "IMPLEMENTED_NOT_VERIFIED",
    "SIMULATION_ONLY",
    "PROPOSED_MOCK_ONLY",
    "BLOCKED",
    "NOT_APPLICABLE",
}
REQUIRED_COORD_FIELDS = [
    "lane", "checkpoint", "base_sha", "subject_sha", "status",
    "lane_accepted", "project_accepted", "completed", "remaining",
    "dependency_pins", "test_results", "blockers", "next_action",
    "general_central_review_required", "owner_action_required",
]
CHANNEL_IDS = {f"P3-B-{i:02d}" for i in range(1, 16)}


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(repo: str, *args: str):
    """Run git and return (returncode, stdout, stderr). Never raises on failure."""
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    return result.returncode, result.stdout, result.stderr


def git_ok(repo: str, *args: str) -> str:
    rc, out, err = git(repo, *args)
    if rc != 0:
        raise RuntimeError(f"git {' '.join(args)} failed ({rc}): {err.strip()}")
    return out


def repo_root() -> str:
    rc, out, err = git(os.getcwd(), "rev-parse", "--show-toplevel")
    if rc != 0 or not out.strip():
        raise RuntimeError(f"cannot determine repository root: {err.strip()}")
    return out.strip()


def load_json_at(root: str, relative: str):
    with open(os.path.join(root, relative), encoding="utf-8") as handle:
        return json.load(handle)


def list_files(root: str, relative_root: str):
    base = os.path.join(root, relative_root)
    found = []
    for current, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in {"node_modules", ".git", "__pycache__", ".venv", "playwright-report", "test-results"})
        for name in sorted(files):
            full = os.path.join(current, name)
            found.append(os.path.relpath(full, root))
    return sorted(found)


def committed_delta(repo: str, base: str, head: str) -> list[str]:
    rc, out, err = git(repo, "diff", "--name-only", "-z", base, head)
    if rc != 0:
        raise RuntimeError(f"committed-delta diff failed: {err.strip()}")
    return [entry for entry in out.split("\0") if entry]


def staged_delta(repo: str) -> list[str]:
    rc, out, err = git(repo, "diff", "--cached", "--name-only", "-z")
    if rc != 0:
        raise RuntimeError(f"staged-delta diff failed: {err.strip()}")
    return [entry for entry in out.split("\0") if entry]


def outside_roots(paths: list[str], roots: list[str]) -> list[str]:
    offenders = []
    for path in paths:
        if not any(path == root or path.startswith(root + "/") for root in roots):
            offenders.append(path)
    return offenders


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=IMMUTABLE_BASE,
                        help="immutable base commit for the committed-delta scope check")
    parser.add_argument("--entry", default=DEFAULT_ENTRY,
                        help="current checkpoint entry commit")
    parser.add_argument("--skip-committed", action="store_true",
                        help="skip committed-delta checks (not recommended)")
    parser.add_argument("--emit-results", default=None,
                        help="write a machine-readable check log to this path")
    args = parser.parse_args()

    repo = repo_root()
    checks = []

    def check(name: str, ok: bool, detail: str = ""):
        checks.append((name, bool(ok), detail))

    json_specs = [
        ("STATUS.json", os.path.join(DELIVERY_REL, "STATUS.json")),
        ("HANDOFF_MANIFEST.json", os.path.join(DELIVERY_REL, "HANDOFF_MANIFEST.json")),
        ("SOURCE_PROVENANCE.json", os.path.join(DELIVERY_REL, "SOURCE_PROVENANCE.json")),
        ("FEATURE_CONTRACT_MATRIX.json", os.path.join(DELIVERY_REL, "FEATURE_CONTRACT_MATRIX.json")),
        ("READ_ONLY_ADAPTER_ALLOWLIST.json", os.path.join(DELIVERY_REL, "READ_ONLY_ADAPTER_ALLOWLIST.json")),
    ]
    documents = {}
    for name, relative in json_specs:
        try:
            documents[name] = load_json_at(repo, relative)
            check(f"json_syntax::{name}", True, "parsed")
        except Exception as exc:  # noqa: BLE001
            check(f"json_syntax::{name}", False, f"{type(exc).__name__}: {exc}")

    status = documents.get("STATUS.json", {})
    matrix = documents.get("FEATURE_CONTRACT_MATRIX.json", {})
    allow = documents.get("READ_ONLY_ADAPTER_ALLOWLIST.json", {})
    manifest = documents.get("HANDOFF_MANIFEST.json", {})
    records = matrix.get("records", [])

    missing = [field for field in REQUIRED_COORD_FIELDS if field not in status]
    check("coordination_fields", not missing, f"missing={missing}" if missing else "all present")
    check("coordination_lane_p3", status.get("lane") == "P3", f"lane={status.get('lane')!r}")
    check("coordination_flags_false",
          status.get("lane_accepted") is False and status.get("project_accepted") is False,
          f"lane_accepted={status.get('lane_accepted')!r} project_accepted={status.get('project_accepted')!r}")
    check("coordination_subject_is_prior_commit",
          status.get("subject_sha") != status.get("publication", {}).get("content_commit"),
          "subject_sha must name a prior source commit, not the containing commit")
    check("coordination_general_central_flag",
          status.get("general_central_review_required") is False,
          f"general_central_review_required={status.get('general_central_review_required')!r}")
    check("coordination_base_sha", status.get("base_sha") == IMMUTABLE_BASE, str(status.get("base_sha")))

    ids = [record.get("feature_id") for record in records]
    check("feature_ids_unique", len(ids) == len(set(ids)), f"{len(ids)} records, {len(set(ids))} unique")
    bad_status = sorted({record.get("capability_status") for record in records} - ALLOWED_STATUSES)
    check("status_vocabulary", not bad_status, f"invalid={bad_status}")

    violations_method = [record.get("feature_id") for record in records
                         if record.get("http_method") not in (None, "GET")
                         and record.get("read_only_backend_eligible") is not False]
    check("non_get_not_eligible", not violations_method, f"violations={violations_method}")
    violations_route = [record.get("feature_id") for record in records
                        if record.get("backend_route") in (None, "")
                        and record.get("read_only_backend_eligible") is not False]
    check("missing_route_not_eligible", not violations_route, f"violations={violations_route}")
    violations_both = [record.get("feature_id") for record in records
                       if record.get("read_only_backend_eligible") is True
                       and (record.get("backend_route") in (None, "") or record.get("http_method") != "GET")]
    check("eligible_requires_get_and_route", not violations_both, f"violations={violations_both}")

    routes = allow.get("read_only_allowlist", {}).get("routes", [])
    allow_paths = [route.get("path") for route in routes]
    allow_methods = {route.get("method") for route in routes}
    eligible_paths = {record.get("backend_route") for record in records if record.get("read_only_backend_eligible") is True}
    check("allowlist_all_get", allow_methods == {"GET"}, f"methods={allow_methods}")
    check("allowlist_covers_eligible",
          eligible_paths <= set(allow_paths),
          f"eligible_not_allowlisted={sorted(eligible_paths - set(allow_paths))}")
    check("allowlist_paths_unique", len(allow_paths) == len(set(allow_paths)), "duplicate allowlist paths")
    declared = allow.get("read_only_allowlist", {}).get("count")
    check("allowlist_count_matches", declared == len(routes), f"declared={declared} actual={len(routes)}")
    check("allowlist_no_arbitrary_host",
          not any("host" in json.dumps(route).lower() or "url" in json.dumps(route).lower() for route in routes),
          "allowlist entries must not accept arbitrary hosts or URLs")
    check("allowlist_paths_absolute",
          all(str(route.get("path", "")).startswith("/api/") for route in routes),
          "allowlist paths must be absolute API paths")

    scenario_path = os.path.join(DELIVERY_REL, "SCENARIO_TEST_MATRIX.md")
    scenario_text = open(os.path.join(repo, scenario_path), encoding="utf-8").read()
    referenced = set(re.findall(r"P3-[A-I]-\d{2}", scenario_text))
    all_feature_ids = set(ids) | {record.get("feature_id") for record in matrix.get("p3_02_records", [])} \
        | {record.get("feature_id") for record in matrix.get("p3_03a_records", [])} \
        | {record.get("feature_id") for record in matrix.get("p3_03b_records", [])} \
        | {record.get("feature_id") for record in matrix.get("p3_03ab_r1_records", [])} \
        | {record.get("feature_id") for record in matrix.get("p3_03c_records", [])}
    unknown = sorted(referenced - all_feature_ids)
    check("scenario_feature_references", not unknown, f"unknown={unknown}")
    scenarios = sorted(set(re.findall(r"^### (S\d{2})", scenario_text, re.M)))
    check("scenario_ids_contiguous", scenarios == [f"S{i:02d}" for i in range(1, len(scenarios) + 1)],
          f"count={len(scenarios)}")

    areas = {record.get("area") for record in records}
    check("nine_functional_areas", len(areas) == 9, f"found {len(areas)}")
    journeys = {journey for record in records for journey in (record.get("journeys") or [])}
    check("six_journeys", {"J1", "J2", "J3", "J4", "J5", "J6"} <= journeys, f"found {sorted(journeys)}")
    channel_ids = {record.get("feature_id") for record in records if record.get("feature_id") in CHANNEL_IDS}
    check("fifteen_channels", channel_ids == CHANNEL_IDS, f"found {sorted(channel_ids)}")
    channel_status = {record.get("capability_status") for record in records if record.get("feature_id") in CHANNEL_IDS}
    check("channels_simulation_only", channel_status == {"SIMULATION_ONLY"}, f"{sorted(channel_status)}")

    prov = documents.get("SOURCE_PROVENANCE.json", {})
    rows = prov.get("sources", [])
    bad_prov = [row.get("path") for row in rows
                if str(row.get("sha256", "")) not in ("not_recomputed_in_this_checkpoint",)
                and not re.fullmatch(r"[0-9a-f]{64}", str(row.get("sha256", "")))
                or not isinstance(row.get("bytes"), int)]
    check("provenance_records", not bad_prov and len(rows) >= 30, f"rows={len(rows)} bad={bad_prov}")

    manifest_errors = []
    verified = 0
    for entry in manifest.get("files", []):
        path = os.path.join(repo, DELIVERY_REL, entry["path"])
        if not os.path.isfile(path):
            manifest_errors.append(f"missing:{entry['path']}")
            continue
        verified += 1
        if os.path.getsize(path) != entry.get("bytes"):
            manifest_errors.append(f"size:{entry['path']}")
        if sha256_file(path) != entry.get("sha256"):
            manifest_errors.append(f"sha:{entry['path']}")
    check("manifest_entries_verified", not manifest_errors, f"entries={verified} errors={manifest_errors}")
    check("manifest_excludes_self",
          "HANDOFF_MANIFEST.json" not in {entry.get("path") for entry in manifest.get("files", [])},
          "manifest must not claim its own hash")

    # --- completeness: every owned file must be covered -------------------------
    manifest_self = os.path.join(DELIVERY_REL, "HANDOFF_MANIFEST.json")
    delivery_files = sorted(p for p in list_files(repo, DELIVERY_REL) if p != manifest_self)
    ui_files = list_files(repo, ENGINEERING_REL)
    covered = {os.path.join(DELIVERY_REL, entry["path"]) for entry in manifest.get("files", [])}
    missing_delivery = [path for path in delivery_files if path not in covered]
    ui_index = {os.path.join(ENGINEERING_REL, entry.get("path")): entry for entry in manifest.get("ui_files", [])}
    missing_ui = [path for path in ui_files if path not in ui_index]
    extra_delivery = sorted(covered - set(delivery_files))
    extra_ui = sorted(set(ui_index) - set(ui_files))
    ui_hash_errors = [f"extra:{path}" for path in extra_ui]
    for path in ui_files:
        entry = ui_index.get(path)
        if not entry:
            continue
        if os.path.getsize(os.path.join(repo, path)) != entry.get("bytes"):
            ui_hash_errors.append(f"size:{path}")
        if sha256_file(os.path.join(repo, path)) != entry.get("sha256"):
            ui_hash_errors.append(f"sha:{path}")
    check("manifest_complete_coverage", not missing_delivery and not missing_ui and not extra_delivery and not extra_ui,
          f"delivery_files={len(delivery_files)} ui_files={len(ui_files)} "
          f"missing_delivery={missing_delivery[:5]} missing_ui={missing_ui[:5]}")
    check("ui_manifest_entries_verified", not ui_hash_errors,
          f"ui_entries={len(ui_index)} errors={ui_hash_errors[:5]}")

    # --- committed and staged scope --------------------------------------------
    if not args.skip_committed:
        rc, out, err = git(repo, "cat-file", "-e", f"{args.base}^{{commit}}")
        if rc != 0:
            check("committed_scope", False, f"immutable base not present: {err.strip()}")
        else:
            delta = committed_delta(repo, args.base, "HEAD")
            offenders = outside_roots(delta, OWNED_ROOTS)
            check("committed_scope_vs_immutable_base", not offenders,
                  f"commits={len(delta)} outside={offenders[:5]}")
        rc, out, err = git(repo, "cat-file", "-e", f"{args.entry}^{{commit}}")
        if rc != 0:
            check("committed_scope_vs_entry", False, f"entry commit not present: {err.strip()}")
        else:
            delta = committed_delta(repo, args.entry, "HEAD")
            offenders = outside_roots(delta, OWNED_ROOTS)
            check("committed_scope_vs_entry", not offenders,
                  f"delta_paths={len(delta)} outside={offenders[:5]}")
    staged = staged_delta(repo)
    check("staged_scope", not outside_roots(staged, OWNED_ROOTS),
          f"staged_paths={len(staged)} outside={outside_roots(staged, OWNED_ROOTS)[:5]}")

    # --- negative controls ------------------------------------------------------
    controls = run_negative_controls()
    for control in controls:
        check(f"negative_control::{control['name']}", control["passed"], control["detail"])

    width = max(len(name) for name, _, _ in checks)
    failures = 0
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name:<{width}}  {detail}")
        if not ok:
            failures += 1
    print(f"\n{len(checks) - failures}/{len(checks)} checks passed")
    if args.emit_results:
        payload = {
            "schema": "p3-engineering-gui/r1-validation/v2",
            "checkpoint": "P3-02_UX_AND_ARCHITECTURE",
            "validator": "evidence/P3-01-R1/validate_p3_01_r1.py",
            "command": "python3 docs/M3/parallel/P3-engineering-gui/evidence/P3-01-R1/validate_p3_01_r1.py",
            "exit_code": 1 if failures else 0,
            "summary": {"total": len(checks), "passed": len(checks) - failures, "failed": failures},
            "scope_note": ("Structural and internal-consistency checks only. No backend was imported or "
                            "executed; no GUI was rendered; no device was addressed. The committed-delta "
                            "and staged-delta scope checks inspect Git metadata, not runtime behaviour."),
            "checks": [{"check": n, "result": "PASS" if ok else "FAIL", "detail": d} for n, ok, d in checks],
            "manifest": {
                "entries": len(manifest.get("files", [])),
                "ui_files": len(manifest.get("ui_files", [])),
                "excludes_self": True,
                "verified_at_run": not any(e[0] == "manifest_entries_verified" and not e[1] for e in checks),
            },
            "negative_controls": [
                {"control": n, "detected": ok, "detail": d}
                for n, ok, d in checks if n.startswith("negative_control::")
            ],
        }
        with open(args.emit_results, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        print(f"check log written to {args.emit_results}")
    return 1 if failures else 0


def eligibility_violations(records) -> dict:
    non_get = [record.get("feature_id") for record in records
               if record.get("http_method") not in (None, "GET")
               and record.get("read_only_backend_eligible") is not False]
    missing_route = [record.get("feature_id") for record in records
                     if record.get("backend_route") in (None, "")
                     and record.get("read_only_backend_eligible") is not False]
    return {"non_get": non_get, "missing_route": missing_route}


def run_negative_controls() -> list:
    """Execute the five required negative controls against isolated copies."""
    controls = []
    base_matrix = None
    try:
        base_matrix = load_json_at(repo_root(), os.path.join(DELIVERY_REL, "FEATURE_CONTRACT_MATRIX.json"))
    except Exception:  # noqa: BLE001
        base_matrix = {"records": []}

    # 1. non-GET operation marked eligible
    mutated = json.loads(json.dumps(base_matrix))
    if mutated["records"]:
        mutated["records"][0]["http_method"] = "POST"
        mutated["records"][0]["read_only_backend_eligible"] = True
        observed = eligibility_violations(mutated["records"])["non_get"]
        controls.append({
            "name": "non_get_operation_marked_eligible",
            "passed": len(observed) == 1,
            "detail": f"mutated {mutated['records'][0]['feature_id']} to POST+eligible; detected={observed}",
            "command": "eligibility_violations(mutated_matrix)",
        })
    else:
        controls.append({"name": "non_get_operation_marked_eligible", "passed": False,
                         "detail": "fixture matrix has no records to mutate", "command": "n/a"})

    # 2. missing-route operation marked eligible
    mutated = json.loads(json.dumps(base_matrix))
    if mutated["records"]:
        target = next((record for record in mutated["records"] if record.get("backend_route") not in (None, "")), None)
        if target is None:
            target = mutated["records"][0]
        target["backend_route"] = None
        target["read_only_backend_eligible"] = True
        observed = eligibility_violations(mutated["records"])["missing_route"]
        controls.append({
            "name": "missing_route_marked_eligible",
            "passed": target.get("feature_id") in observed,
            "detail": f"cleared backend_route on {target.get('feature_id')}; detected={observed}",
            "command": "eligibility_violations(mutated_matrix)",
        })
    else:
        controls.append({"name": "missing_route_marked_eligible", "passed": False,
                         "detail": "fixture matrix has no records to mutate", "command": "n/a"})

    # 3. changed path outside the owned roots (committed delta)
    with tempfile.TemporaryDirectory() as scratch:
        rc, _, err = git(scratch, "init", "-q")
        if rc != 0:
            controls.append({"name": "out_of_scope_committed_path", "passed": False,
                             "detail": f"git init failed: {err.strip()}", "command": "git init"})
        else:
            git(scratch, "config", "user.email", "p3@local.invalid")
            git(scratch, "config", "user.name", "P3")
            os.makedirs(os.path.join(scratch, "docs", "M3", "parallel", "P3-engineering-gui"), exist_ok=True)
            with open(os.path.join(scratch, "docs", "M3", "parallel", "P3-engineering-gui", "in.txt"), "w") as handle:
                handle.write("base\n")
            git(scratch, "add", "-A")
            git(scratch, "commit", "-q", "-m", "base")
            base_sha = git_ok(scratch, "rev-parse", "HEAD").strip()
            os.makedirs(os.path.join(scratch, "elsewhere"), exist_ok=True)
            with open(os.path.join(scratch, "elsewhere", "out.txt"), "w") as handle:
                handle.write("outside\n")
            git(scratch, "add", "-A")
            git(scratch, "commit", "-q", "-m", "outside")
            delta = committed_delta(scratch, base_sha, "HEAD")
            offenders = outside_roots(delta, OWNED_ROOTS)
            controls.append({
                "name": "out_of_scope_committed_path",
                "passed": offenders == ["elsewhere/out.txt"],
                "detail": f"delta={delta} detected_outside={offenders}",
                "command": "git diff --name-only -z <base> <head>",
            })

    # 4. missing manifest entry (a file present in the owned tree but absent
    #    from the manifest)
    with tempfile.TemporaryDirectory() as scratch:
        delivery = os.path.join(scratch, os.path.basename(DELIVERY_REL))
        shutil.copytree(os.path.join(repo_root(), DELIVERY_REL), delivery)
        manifest = json.load(open(os.path.join(delivery, "HANDOFF_MANIFEST.json"), encoding="utf-8"))
        extra = os.path.join(delivery, "evidence", "P3-01-R1", "unlisted.txt")
        os.makedirs(os.path.dirname(extra), exist_ok=True)
        with open(extra, "w", encoding="utf-8") as handle:
            handle.write("not listed\n")
        covered = {entry["path"] for entry in manifest["files"]}
        unlisted = sorted(
            os.path.relpath(os.path.join(current, name), delivery)
            for current, _, files in os.walk(delivery)
            for name in files
            if os.path.join(os.path.relpath(current, delivery), name) not in covered
        )
        controls.append({
            "name": "missing_manifest_entry",
            "passed": "evidence/P3-01-R1/unlisted.txt" in unlisted,
            "detail": f"added an unlisted file; uncovered={unlisted[:3]}",
            "command": "walk owned root and compare with manifest file set",
        })

    # 5. tampered manifest-covered file
    with tempfile.TemporaryDirectory() as scratch:
        delivery = os.path.join(scratch, os.path.basename(DELIVERY_REL))
        shutil.copytree(os.path.join(repo_root(), DELIVERY_REL), delivery)
        manifest = json.load(open(os.path.join(delivery, "HANDOFF_MANIFEST.json"), encoding="utf-8"))
        target = next(entry for entry in manifest["files"] if entry["path"].endswith(".md"))
        path = os.path.join(delivery, target["path"])
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n<!-- tampered -->\n")
        mismatch = []
        for entry in manifest["files"]:
            candidate = os.path.join(delivery, entry["path"])
            if not os.path.isfile(candidate):
                continue
            if sha256_file(candidate) != entry["sha256"]:
                mismatch.append(entry["path"])
        controls.append({
            "name": "tampered_manifest_covered_file",
            "passed": target["path"] in mismatch,
            "detail": f"tampered {target['path']}; detected={mismatch[:3]}",
            "command": "sha256 recompute over manifest entries",
        })

    return controls


if __name__ == "__main__":
    sys.exit(main())
