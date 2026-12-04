#!/usr/bin/env python3
"""The three populations, each as an exact list of control ids.

They are different questions and are routinely confused:

  READINESS   which controls a bounded-readiness run selects and records. Established by a run.
  AUTHORITATIVE  which controls the 165-control authority requires. Established by the manifest.
  RUNNER_ENGINEERING  which controls the runner's own engineering suite holds. Established by the
              control records the runner's tests emit.

Each is emitted as exact ids, never as a module list, because a module list cannot be compared with
another population and therefore cannot show a gap.
"""
from __future__ import annotations

import json
import pathlib
import re

A7 = pathlib.Path(__file__).resolve().parent.parent
MANIFEST = (A7 / "development" / "r3_authoritative_runner_engineering"
            / "requirements_and_control_manifest" / "control_manifest.json")
#: The accepted host-only run used as the readiness witness for this checkpoint.
READINESS_RUN = (A7 / "development" / "r3_authoritative_runner_engineering"
                 / "bounded_readiness" / "a7cp01-run.g01final")
ENGINEERING_TESTS = A7 / "harness" / "tests" / "test_20_r3_runner_engineering.py"
OUT = A7 / "development" / "r3_finite_integration_closeout" / "g03_crosswalk"


def readiness() -> dict:
    controls = json.loads((READINESS_RUN / "controls.json").read_text())
    records = [c["control_id"] for c in controls["controls"]]
    summary = json.loads((READINESS_RUN / "run_summary.json").read_text())
    phase_a = json.loads((READINESS_RUN / "phase_a_outcome.json").read_text())
    executed = list(phase_a.get("executed_controls") or [])
    return {
        "population": "READINESS",
        "basis": "the controls a bounded-readiness run selected, recorded and the verifier adjudicated",
        "witness_run": str(READINESS_RUN.relative_to(A7)),
        "witness_mode": summary.get("mode"),
        "selected": sorted(set(records)),
        "selected_count": len(set(records)),
        "executed_and_verified": sorted(set(executed)),
        "executed_and_verified_count": len(set(executed)),
        "agrees_with_each_other": sorted(set(records)) == sorted(set(executed)),
        "selection_expression": summary.get("population"),
    }


def authoritative() -> dict:
    controls = json.loads(MANIFEST.read_bytes())["controls"]
    ids = [c["control_id"] for c in controls]
    return {
        "population": "AUTHORITATIVE",
        "basis": "every control the 165-control authority requires, regardless of what any run selected",
        "witness": str(MANIFEST.relative_to(A7)),
        "ids": sorted(ids),
        "count": len(ids),
        "with_declared_evidence_contract": sum(
            1 for c in controls if c.get("required_evidence_artifacts") or c.get("semantics")),
        "without_declared_evidence_contract": sum(
            1 for c in controls if not c.get("required_evidence_artifacts") and not c.get("semantics")),
    }


def runner_engineering() -> dict:
    source = ENGINEERING_TESTS.read_text()
    ids = sorted(set(re.findall(r'"(A7-R3-[A-Z0-9]+(?:-[A-Z0-9]+)*)"', source)))
    manifest_ids = {c["control_id"] for c in json.loads(MANIFEST.read_bytes())["controls"]}
    return {
        "population": "RUNNER_ENGINEERING",
        "basis": "control ids the runner's own engineering suite declares and can emit records for",
        "witness": str(ENGINEERING_TESTS.relative_to(A7)),
        "ids": ids,
        "count": len(ids),
        "declared_in_authority": sorted(i for i in ids if i in manifest_ids),
        "not_declared_in_authority": sorted(i for i in ids if i not in manifest_ids),
    }


def main() -> int:
    pops = [readiness(), authoritative(), runner_engineering()]
    readiness_ids = set(pops[0]["selected"])
    authority_ids = set(pops[1]["ids"])
    engineering_ids = set(pops[2]["ids"])
    relations = {
        "readiness_minus_authority": sorted(readiness_ids - authority_ids),
        "readiness_minus_engineering": sorted(readiness_ids - engineering_ids),
        "engineering_minus_readiness": sorted(engineering_ids - readiness_ids),
        "engineering_minus_authority": sorted(engineering_ids - authority_ids),
        "authority_not_selected_for_readiness": {
            "count": len(authority_ids - readiness_ids),
            "ids": sorted(authority_ids - readiness_ids),
        },
        "all_three_distinct": len({frozenset(readiness_ids), frozenset(authority_ids),
                                   frozenset(engineering_ids)}) == 3,
        "note": "these are three answers to three different questions; none is a reduction of another, "
                "and the 165-control authority is not reduced by a run that selects fewer",
    }
    payload = {"checkpoint": "A7_R3_FINITE_INTEGRATION_CLOSEOUT", "gate": "G03",
               "populations": pops, "relations": relations}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "populations.json").write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps({p["population"]: p.get("count") or p.get("selected_count") for p in pops}
                     | {"distinct": relations["all_three_distinct"],
                        "readiness_minus_engineering": len(relations["readiness_minus_engineering"]),
                        "engineering_minus_readiness": len(relations["engineering_minus_readiness"])},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
