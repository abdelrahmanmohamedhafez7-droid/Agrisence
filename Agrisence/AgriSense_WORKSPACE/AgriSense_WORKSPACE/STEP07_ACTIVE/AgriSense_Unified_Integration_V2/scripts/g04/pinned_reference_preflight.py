#!/usr/bin/env python3
"""Owner-local preflight for the pinned P7 reference that G04 executes.

Why this exists (CP01-B): when the pinned commit is missing from the clone, G04 used to
report ``FACT_VOCABULARY_MISMATCH`` -- telling the owner their producer facts were wrong.
The truth was that the clone could not read a pinned object. This script answers the one
question an owner needs answered *before* running G04, in the same vocabulary the service
now uses:

    P7_REUSE_UNAVAILABLE   the pinned commit is not in this clone; G04 cannot admit anything
    P7_REUSE_MISMATCH      the commit is present but a pinned blob's SHA-256 has moved
    OK                     the pinned adapter reads, and its digests match the record

It is deliberately read-only and offline:

* no network access, no ``git fetch``, no rebuild, no reinstall -- it only *prints* the
  remediation an owner may choose to run (the accepted constraint that the owner's runtime
  is never fetched, rebuilt or reinstalled automatically applies here too);
* no writes to any store, no schema migration, no state file touched;
* the pinned reference is read through ``services/g04/p7_adoption`` itself, so this cannot
  drift from what the service actually executes.

Usage:
    python -m scripts.g04.pinned_reference_preflight [--json]

Exit status: 0 = OK, 2 = unavailable or mismatched (the store is safe: nothing is admitted).
"""
from __future__ import annotations

import argparse
import json
import sys

from services.g04 import constants as C
from services.g04 import p7_adoption
from services.g04.errors import G04Refused


def preflight() -> dict:
    report: dict = {
        "check": "g04_pinned_reference_preflight",
        "p7_ref": p7_adoption.P7_REF,
        "lane_root": p7_adoption.P7_LANE_ROOT,
        "executed_adapter": "adapter.py",
        "network_access": "none",
        "writes": "none",
        "status": "OK",
        "problems": [],
        "remediation": [],
    }
    try:
        p7_adoption.load_adapter()
    except G04Refused as exc:
        report["status"] = exc.code
        report["problems"].append({"kind": exc.code, "detail": exc.detail,
                                   "why": ("the service cannot execute the pinned adapter, so no "
                                           "fact can be admitted; this is not a producer defect")})
    except Exception as exc:                            # noqa: BLE001 - reported, not raised
        report["status"] = C.FACT_ADAPTER_FAILED
        report["problems"].append({"kind": C.FACT_ADAPTER_FAILED,
                                   "detail": f"{type(exc).__name__}: {exc}",
                                   "why": "the pinned adapter raised while loading"})

    facts = p7_adoption.adoption_facts()
    report["blobs"] = {name: ({"sha256": entry.get("sha256"), "status": "verified"}
                              if entry.get("sha256") else {"status": "unreadable",
                                                           "error": entry.get("error")})
                       for name, entry in facts["files"].items()}
    if report["status"] == "OK":
        unreadable = [name for name, entry in report["blobs"].items()
                      if entry["status"] != "verified"]
        if unreadable:
            report["status"] = C.P7_REUSE_UNAVAILABLE
            report["problems"].append({
                "kind": C.P7_REUSE_UNAVAILABLE,
                "detail": f"pinned blob(s) unreadable: {', '.join(sorted(unreadable))}",
                "why": "the adapter loads but the recorded digests cannot be re-derived"})

    if report["status"] != "OK":
        ref = p7_adoption.P7_REF
        report["remediation"] = [
            {"step": 1, "owner_may_run": True,
             "command": f"git cat-file -t {ref}",
             "expect": "commit -- if this prints an error, the object is not in the clone"},
            {"step": 2, "owner_may_run": True,
             "command": f"git fetch origin parallel/p7-g04-alerts-notifications",
             "expect": "the pinned commit must exist locally before G04 can read it; "
                       "nothing is executed by this preflight"},
            {"step": 3, "owner_may_run": True,
             "command": f"python -m scripts.g04.pinned_reference_preflight",
             "expect": "status OK once the object is present; no rebuild is required"},
            {"step": 4, "owner_may_run": False,
             "command": "python -m services.g04",
             "expect": "run only after step 3 reports OK -- admission refuses, it never "
                       "falls back to a substitute adapter"},
        ]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    report = preflight()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"status            : {report['status']}")
        print(f"pinned p7 ref     : {report['p7_ref']}")
        print(f"lane root         : {report['lane_root']}")
        print(f"network / writes  : {report['network_access']} / {report['writes']}")
        for name, entry in sorted(report["blobs"].items()):
            sha = entry.get("sha256") or "-"
            print(f"  {name:22s} {entry['status']:10s} {sha}")
        for problem in report["problems"]:
            print(f"problem           : {problem['kind']}: {problem['detail']}")
            print(f"  why             : {problem['why']}")
        for step in report["remediation"]:
            print(f"remediation {step['step']}     : {step['command']}")
            print(f"  expect          : {step['expect']}")
    return 0 if report["status"] == "OK" else 2


if __name__ == "__main__":
    sys.exit(main())
