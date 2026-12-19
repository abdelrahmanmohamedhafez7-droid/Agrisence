"""GC-G02 S03 / CP06 -- the native A06 suite for the durable scheduler.

Two independent qualifications, both outside the pytest harness, on a fresh private
allocation:

1. **reconciliation** -- the scheduler-store campaign, exactly as A06 defines it: every
   authoritative open is a declared population member and the observed population reconciles
   with the declared one;
2. **classification** -- a source-level census of every operation id ``services/g02`` uses.
   A reconciliation campaign can only observe the opens it drives, so an id the product opens
   behind its back is invisible to it. That is how S02 left the vent-store read and the
   authority-binding read unclassified; the census makes the same gap a hard failure.

Exit code 0 only when both pass.

Usage:
  /home/user/p1s17-runtime/venv/bin/python -B scripts/g01/g02_s03_a06_native.py \\
      /tmp/g02-s03-a06 [report.json]
"""
from __future__ import annotations

import json
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def _allocation(argument: str | None) -> str:
    root = argument or tempfile.mkdtemp(prefix="g02-s03-a06-")
    os.makedirs(root, mode=0o700, exist_ok=True)
    info = os.lstat(root)
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
        raise SystemExit(f"allocation must be a private directory: {root}")
    return root


def main(argv: list[str]) -> int:
    allocation = _allocation(argv[1] if len(argv) > 1 else None)
    from services.g01 import a6_integration as A6

    campaign = A6.run_g02_campaign(allocation)
    census = A6.g02_operation_census()
    classes = {
        "scheduler_store_reconciled": sorted(A6.G02_PLAN),
        "owner_store_delegated": sorted(A6.G02_DELEGATED_PLAN),
    }
    summary = {
        "suite": "g02-s03-a06-native",
        "allocation": allocation,
        "verdict_ok": bool(campaign["verdict_ok"] and census["ok"]),
        "reconciliation": {
            "campaign_id": campaign["campaign_id"],
            "verdict_ok": campaign["verdict_ok"],
            "verdict_errors": campaign["verdict_errors"],
            "facts": campaign["verdict_facts"],
            "declared_plan_size": len(A6.G02_PLAN),
            "declared_root_opens": A6.G02_CAMPAIGN_OPENS,
            "stages": campaign["stages"],
            "job_state": campaign["job_state"],
            "job_effect_state": campaign["job_effect_state"],
        },
        "classification": {
            "ok": census["ok"],
            "classes": classes,
            "class_counts": {name: len(members) for name, members in classes.items()},
            "undeclared": census["undeclared"],
            "declared_but_unused": census["declared_but_unused"],
            "delegated_but_unused": census["delegated_but_unused"],
            "operations_not_in_plan": census["operations_not_in_plan"],
            "plan_not_in_operations": census["plan_not_in_operations"],
            "delegated_not_in_operations": census["delegated_not_in_operations"],
            "call_sites": census["used"],
        },
    }
    if len(argv) > 2:
        with open(argv[2], "w", encoding="utf-8") as stream:
            json.dump(summary, stream, indent=2, sort_keys=True)
    print(json.dumps({key: summary[key] for key in ("verdict_ok", "reconciliation",
                                                   "classification")},
                     indent=2, sort_keys=True))
    if not summary["verdict_ok"]:
        print("A06 native suite FAILED", file=sys.stderr)
        return 1
    print("A06 native suite PASSED: reconciled exactly, and every operation id is classified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
