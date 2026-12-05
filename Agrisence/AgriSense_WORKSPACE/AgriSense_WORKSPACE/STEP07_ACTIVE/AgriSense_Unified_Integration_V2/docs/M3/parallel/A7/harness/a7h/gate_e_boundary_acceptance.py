"""Gate E acceptance: committed-object verification at the declared immutable boundary.

The inventory names a boundary commit and tree, and the expectations were taken there. Verification
must judge freshly fetched objects against that boundary. It previously resolved through ``HEAD``,
which is not the boundary: the branch moves, so the expectations were silently compared against
content they were never taken from.

Coverage is likewise derived independently of the supplied inventory. Taking required coverage *from*
the inventory would let an inventory that omits an artifact declare that artifact unnecessary.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
from pathlib import Path

from a7h import r4_manifest

#: The object that genuinely differs between the declared boundary and the current HEAD, used to
#: prove that the boundary -- not HEAD -- is what is read.
DIVERGENT = ("development/r3_deliverable_gated_source_closure/g01_connected_acceptance_gate/"
             "FINALIZED_ARTIFACT_INVENTORY.json")

#: Required coverage entries this gate insists on, restated here so a weakened r4_manifest would not
#: weaken the acceptance of it.
REQUIRED = (
    "development/r3_authoritative_runner_engineering/bounded_readiness/"
    "a7cp01-run.m06.committed_verification.json",
    "harness/a7h/r4_manifest.py",
)


def _sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def run(a7_root: Path, inventory_path: Path) -> dict:
    root = Path(a7_root)
    inventory = json.loads(Path(inventory_path).read_text())
    boundary = inventory["boundary"]["head"]
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                          capture_output=True, text=True, check=True).stdout.strip()

    cases: dict[str, dict] = {}

    def record(name: str, passed: bool, expectation: str, detail) -> None:
        cases[name] = {"passed": bool(passed), "expectation": expectation, "detail": detail}

    # -- the accepted positive ---------------------------------------------------------------
    result = r4_manifest.verify_against_inventory(root, inventory)
    record("VALID_IMMUTABLE_BOUNDARY", result["ok"], "PASS", result["failures"][:3] or "OK")
    record("REQUIRED_COVERAGE_INDEPENDENT_OF_INVENTORY",
           all(any(r in k for k in inventory["artifacts"]) for r in REQUIRED),
           "PASS",
           [r for r in REQUIRED if not any(r in k for k in inventory["artifacts"])] or "OK")

    # -- the boundary itself must be the declared one -----------------------------------------
    bad_tree = copy.deepcopy(inventory)
    bad_tree["boundary"]["tree"] = "0" * 40
    try:
        r4_manifest.verify_against_inventory(root, bad_tree)
        record("WRONG_BOUNDARY_TREE", False, "REFUSED", "a mismatched boundary tree was accepted")
    except r4_manifest.BoundaryMismatch as exc:
        record("WRONG_BOUNDARY_TREE", "not the tree of commit" in str(exc), "REFUSED", str(exc))

    # -- independence from the supplied inventory ---------------------------------------------
    omitted = copy.deepcopy(inventory)
    for rel in list(omitted["artifacts"]):
        if any(r in rel for r in REQUIRED):
            del omitted["artifacts"][rel]
    refused = r4_manifest.verify_against_inventory(root, omitted)
    named = [f for f in refused["failures"] if "MISSING_REQUIRED_INVENTORY_ENTRY" in f]
    record("MISSING_REQUIRED_INVENTORY_ENTRY", bool(named) and not refused["ok"], "REFUSED", named[:2])

    # -- absent versus altered are distinct refusals -------------------------------------------
    absent = copy.deepcopy(inventory)
    absent["artifacts"]["development/isolation_dev55/definitely_absent.json"] = {
        "format": "json", "bytes": 10, "sha256": "1" * 64}
    gone = r4_manifest.verify_against_inventory(root, absent)
    record("MISSING_REQUIRED_COMMITTED_ARTIFACT",
           any("MISSING_REQUIRED_COMMITTED_ARTIFACT" in f for f in gone["failures"]), "REFUSED",
           gone["failures"][:2])

    altered = copy.deepcopy(inventory)
    target = "harness/a7h/r4_manifest.py"
    altered["artifacts"][target] = {"format": "python", "bytes": 1, "sha256": "0" * 64}
    changed = r4_manifest.verify_against_inventory(root, altered)
    record("ALTERED_COMMITTED_ARTIFACT",
           any("ALTERED_COMMITTED_ARTIFACT" in f for f in changed["failures"]), "REFUSED",
           changed["failures"][:2])

    # -- HEAD differs from the boundary, and the boundary is what gets read ---------------------
    # The expectations below are taken from the boundary object. If verification read HEAD it would
    # see different bytes and refuse; accepting proves the declared boundary was used.
    at_boundary = r4_manifest.committed_bytes(root, DIVERGENT, boundary)
    at_head = r4_manifest.committed_bytes(root, DIVERGENT, None)
    probe = copy.deepcopy(inventory)
    probe["artifacts"][DIVERGENT] = {"format": "json", "bytes": len(at_boundary),
                                     "sha256": _sha(at_boundary)}
    used = r4_manifest.verify_against_inventory(root, probe)
    entry = used["artifacts"][DIVERGENT]
    discriminated = at_boundary != at_head
    correct = (used["ok"] and discriminated
               and entry["actual_sha256"] == _sha(at_boundary)
               and _sha(at_head) != entry["actual_sha256"])
    record("HEAD_DIFFERENT_FROM_DECLARED_BOUNDARY", correct, "CORRECT_BOUNDARY_USED",
           {"head_equals_boundary": head == boundary,
            "bytes_at_boundary": len(at_boundary), "bytes_at_head": len(at_head),
            "actual_sha256_is_boundary_digest": entry["actual_sha256"] == _sha(at_boundary)})

    return {
        "inventory_path": str(inventory_path),
        "boundary": inventory["boundary"],
        "head": head,
        "head_differs_from_boundary": head != boundary,
        "count_domains": inventory.get("count_domains"),
        "cases": cases,
        "all_passed": all(c["passed"] for c in cases.values()),
        "failed": [k for k, c in cases.items() if not c["passed"]],
    }


if __name__ == "__main__":
    import sys

    out = run(Path(sys.argv[1]), Path(sys.argv[2]))
    for key, c in out["cases"].items():
        print(f"{'PASS' if c['passed'] else 'FAIL'} {key:44s} {c['expectation']:9s} {str(c['detail'])[:70]}")
    print("\nall passed:", out["all_passed"])
    if out["failed"]:
        print("failed:", out["failed"])
