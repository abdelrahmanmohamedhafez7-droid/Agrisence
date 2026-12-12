#!/usr/bin/env python3
"""P3-01-R1 structural validator.

Run from the repository root:

    python3 <delivery_root>/evidence/P3-01-R1/validate_p3_01_r1.py

The validator checks document structure and internal consistency only. It does
not execute the backend, does not exercise the GUI, and does not convert a
source-analysis check into a runtime verification result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

REPO_ROOT = subprocess.run(
    ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True
).stdout.strip()
BACKEND_REL = ("Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
               "STEP07_ACTIVE/AgriSense_Unified_Integration_V2")
DELIVERY_REL = os.path.join(BACKEND_REL, "docs/M3/parallel/P3-engineering-gui")
EVIDENCE_REL = os.path.join(DELIVERY_REL, "evidence/P3-01-R1")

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
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(rel: str):
    with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="2be24d273bd4b9d7448af9357d1fd4e32e80ca46")
    args = ap.parse_args()
    checks = []

    def check(name: str, ok: bool, detail: str = ""):
        checks.append((name, bool(ok), detail))

    json_docs = {}
    for rel in [
        "STATUS.json",
        "HANDOFF_MANIFEST.json",
        "SOURCE_PROVENANCE.json",
        "FEATURE_CONTRACT_MATRIX.json",
        "READ_ONLY_ADAPTER_ALLOWLIST.json",
    ]:
        try:
            json_docs[rel] = load_json(os.path.join(DELIVERY_REL, rel))
            check(f"json_syntax::{rel}", True, "parsed")
        except Exception as exc:  # noqa: BLE001
            check(f"json_syntax::{rel}", False, f"{type(exc).__name__}: {exc}")

    status = json_docs.get("STATUS.json", {})
    matrix = json_docs.get("FEATURE_CONTRACT_MATRIX.json", {})
    allow = json_docs.get("READ_ONLY_ADAPTER_ALLOWLIST.json", {})
    manifest = json_docs.get("HANDOFF_MANIFEST.json", {})
    records = matrix.get("records", [])

    missing = [f for f in REQUIRED_COORD_FIELDS if f not in status]
    check("coordination_fields", not missing, f"missing={missing}" if missing else "all present")
    check("coordination_lane_p3", status.get("lane") == "P3", f"lane={status.get('lane')!r}")
    check("coordination_flags_false",
          status.get("lane_accepted") is False and status.get("project_accepted") is False,
          f"lane_accepted={status.get('lane_accepted')!r} project_accepted={status.get('project_accepted')!r}")
    check("coordination_subject_is_prior_commit",
          status.get("subject_sha") != status.get("publication", {}).get("content_commit"),
          "subject_sha must name a prior source commit, not the containing commit")
    check("coordination_base_sha",
          status.get("base_sha") == "ad0ee98dfd76346f7e0e341b0558d8a023cf08d3",
          str(status.get("base_sha")))

    ids = [r.get("feature_id") for r in records]
    check("feature_ids_unique", len(ids) == len(set(ids)), f"{len(ids)} records, {len(set(ids))} unique")
    bad_status = sorted({r.get("capability_status") for r in records} - ALLOWED_STATUSES)
    check("status_vocabulary", not bad_status, f"invalid={bad_status}")

    violations_method = [r.get("feature_id") for r in records
                         if r.get("http_method") not in (None, "GET")
                         and r.get("read_only_backend_eligible") is not False]
    check("non_get_not_eligible", not violations_method, f"violations={violations_method}")
    violations_route = [r.get("feature_id") for r in records
                        if r.get("backend_route") in (None, "")
                        and r.get("read_only_backend_eligible") is not False]
    check("missing_route_not_eligible", not violations_route, f"violations={violations_route}")
    violations_both = [r.get("feature_id") for r in records
                       if r.get("read_only_backend_eligible") is True
                       and (r.get("backend_route") in (None, "") or r.get("http_method") != "GET")]
    check("eligible_requires_get_and_route", not violations_both, f"violations={violations_both}")

    allow_routes = allow.get("read_only_allowlist", {}).get("routes", [])
    allow_paths = [r.get("path") for r in allow_routes]
    allow_methods = {r.get("method") for r in allow_routes}
    eligible_paths = {r.get("backend_route") for r in records if r.get("read_only_backend_eligible") is True}
    check("allowlist_all_get", allow_methods == {"GET"}, f"methods={allow_methods}")
    check("allowlist_covers_eligible",
          eligible_paths <= set(allow_paths),
          f"eligible_not_allowlisted={sorted(eligible_paths - set(allow_paths))}")
    check("allowlist_paths_unique", len(allow_paths) == len(set(allow_paths)), "duplicate allowlist paths")
    declared = allow.get("read_only_allowlist", {}).get("count")
    check("allowlist_count_matches", declared == len(allow_routes), f"declared={declared} actual={len(allow_routes)}")
    check("allowlist_no_arbitrary_host",
          not any("host" in json.dumps(r).lower() or "url" in json.dumps(r).lower() for r in allow_routes),
          "allowlist entries must not accept arbitrary hosts or URLs")
    check("allowlist_paths_absolute",
          all(str(r.get("path", "")).startswith("/api/") for r in allow_routes),
          "allowlist paths must be absolute API paths")

    scenario_path = os.path.join(DELIVERY_REL, "SCENARIO_TEST_MATRIX.md")
    scenario_text = open(os.path.join(REPO_ROOT, scenario_path), encoding="utf-8").read()
    referenced = set(re.findall(r"P3-[A-I]-\d{2}", scenario_text))
    unknown = sorted(referenced - set(ids))
    check("scenario_feature_references", not unknown, f"unknown={unknown}")
    scenarios = sorted(set(re.findall(r"^### (S\d{2})", scenario_text, re.M)))
    check("scenario_ids_stable", scenarios == [f"S{i:02d}" for i in range(1, 40)],
          f"count={len(scenarios)} first={scenarios[:1]} last={scenarios[-1:]}")

    areas = {r.get("area") for r in records}
    check("nine_functional_areas", len(areas) == 9, f"found {len(areas)}")
    journeys = {j for r in records for j in (r.get("journeys") or [])}
    check("six_journeys", {"J1", "J2", "J3", "J4", "J5", "J6"} <= journeys, f"found {sorted(journeys)}")
    channel_ids = {r.get("feature_id") for r in records if r.get("feature_id") in CHANNEL_IDS}
    check("fifteen_channels", channel_ids == CHANNEL_IDS, f"found {sorted(channel_ids)}")
    channel_status = {r.get("capability_status") for r in records if r.get("feature_id") in CHANNEL_IDS}
    check("channels_simulation_only", channel_status == {"SIMULATION_ONLY"}, f"{sorted(channel_status)}")

    prov = json_docs.get("SOURCE_PROVENANCE.json", {})
    rows = prov.get("sources", [])
    bad_prov = [r.get("path") for r in rows
                if str(r.get("sha256", "")) not in ("not_recomputed_in_this_checkpoint",)
                and not re.fullmatch(r"[0-9a-f]{64}", str(r.get("sha256", "")))
                or not isinstance(r.get("bytes"), int)]
    check("provenance_records", not bad_prov and len(rows) >= 30, f"rows={len(rows)} bad={bad_prov}")

    manifest_errors = []
    verified = 0
    for entry in manifest.get("files", []):
        abs_path = os.path.join(REPO_ROOT, DELIVERY_REL, entry["path"])
        if not os.path.isfile(abs_path):
            manifest_errors.append(f"missing:{entry['path']}")
            continue
        verified += 1
        if os.path.getsize(abs_path) != entry.get("bytes"):
            manifest_errors.append(f"size:{entry['path']}")
        if sha256_file(abs_path) != entry.get("sha256"):
            manifest_errors.append(f"sha:{entry['path']}")
    check("manifest_entries_verified", not manifest_errors, f"entries={verified} errors={manifest_errors}")
    check("manifest_excludes_self",
          "HANDOFF_MANIFEST.json" not in {e.get("path") for e in manifest.get("files", [])},
          "manifest must not claim its own hash")

    status_lines = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=REPO_ROOT, capture_output=True, text=True).stdout.splitlines()
    offenders = []
    for line in status_lines:
        path = line[3:].strip()
        if path.startswith('"') and path.endswith('"'):
            path = path[1:-1]
        if not (path.startswith(DELIVERY_REL + "/") or path.startswith("engineering_gui/")):
            offenders.append(path)
    check("changed_path_scope", not offenders, f"offenders={offenders}")

    width = max(len(c[0]) for c in checks)
    failures = 0
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name:<{width}}  {detail}")
        if not ok:
            failures += 1
    print(f"\n{len(checks) - failures}/{len(checks)} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
