"""GC-G02 S02 / CP08 -- independent A06 qualification for the durable scheduler.

A06 is the mandatory runtime-identity control: every authoritative store open must be a
declared population member, and the observed population must reconcile with the declared
one. This entry point runs that campaign **natively**, outside the pytest harness, on a
fresh private allocation, so the qualification does not depend on a test fixture and can
be re-run by a reviewer with one command.

Usage:
  /home/user/p1s17-runtime/venv/bin/python -B scripts/g01/g02_s02_a06_qualification.py \
      /tmp/g02-s02-a06 [report.json]

Exit code 0 only when the campaign reconciles exactly; otherwise the verdict errors are
printed and the exit code is 1.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def _allocation(argument: str | None) -> str:
    root = argument or tempfile.mkdtemp(prefix="g02-s02-a06-")
    os.makedirs(root, mode=0o700, exist_ok=True)
    info = os.lstat(root)
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
        raise SystemExit(f"allocation must be a private directory: {root}")
    return root


def main(argv: list[str]) -> int:
    allocation = _allocation(argv[1] if len(argv) > 1 else None)
    from services.g01 import a6_integration as A6

    report = A6.run_g02_campaign(allocation)
    facts = report["verdict_facts"]
    summary = {
        "campaign_id": report["campaign_id"],
        "allocation": allocation,
        "verdict_ok": report["verdict_ok"],
        "verdict_errors": report["verdict_errors"],
        "facts": facts,
        "declared_plan_size": len(A6.G02_PLAN),
        "declared_root_opens": A6.G02_CAMPAIGN_OPENS,
        "observed": [observation for observation in report["observed"]],
        "stages": report["stages"],
        "job_state": report["job_state"],
        "job_effect_state": report["job_effect_state"],
        "status": report["status"],
    }
    if len(argv) > 2:
        with open(argv[2], "w", encoding="utf-8") as stream:
            json.dump(summary, stream, indent=2, sort_keys=True)
    print(json.dumps({key: summary[key] for key in
                      ("campaign_id", "verdict_ok", "facts", "declared_plan_size",
                       "declared_root_opens", "stages", "job_state", "job_effect_state")},
                     indent=2, sort_keys=True))
    if not report["verdict_ok"]:
        print("A06 qualification FAILED", file=sys.stderr)
        for error in report["verdict_errors"]:
            print(json.dumps(error, sort_keys=True), file=sys.stderr)
        return 1
    print("A06 qualification PASSED: declared and observed populations reconcile exactly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
