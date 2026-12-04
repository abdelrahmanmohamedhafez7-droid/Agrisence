#!/usr/bin/env python3
"""Build the crosswalk for the 43 controls the manifest declares without evidence contract.

"Uncontracted" is a precise property of the control manifest: a control declaring neither
``required_evidence_artifacts`` nor ``semantics`` states no machine-checkable evidence contract.
It is not a synonym for unexecuted, unverified or waived - and this script deliberately keeps those
three apart, because collapsing them is how a gap becomes invisible.

Disposition is *derived*, never assigned:

  EXECUTED_AND_VERIFIED   a record exists in a run's controls.json with status PASS, and that run's
                          semantic verifier accepted it.
  EXECUTED_NOT_VERIFIED   a record exists with status PASS, but no verifier accepted the run.
  RECORDED_NOT_PASSING    a record exists and its status is anything other than PASS.
  NOT_EXECUTED_IN_SCOPE   the node exists in the suite, but no surviving evidence run contains it.
  NOT_IMPLEMENTED         the node the manifest names does not exist in the test suite at all.

Output: development/r3_finite_integration_closeout/g03_crosswalk/control_crosswalk.json
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

A7 = pathlib.Path(__file__).resolve().parent.parent
MANIFEST = (A7 / "development" / "r3_authoritative_runner_engineering"
            / "requirements_and_control_manifest" / "control_manifest.json")
OUT = A7 / "development" / "r3_finite_integration_closeout" / "g03_crosswalk"
TESTS = A7 / "harness" / "tests"

#: Evidence trees that hold run packages, most authoritative first. The last two are the accepted
#: authoritative and readiness runs; the working trees are searched only for records of controls the
#: accepted runs did not cover, and their provenance is recorded per record.
EVIDENCE_PARENTS = [
    "development/r3_r2_targeted_final_runner_closure/bounded_readiness",
    "development/r3_authoritative_runner_engineering/bounded_readiness",
    "development/r2_r2_final_narrow_closure",
    "development/r3_r1_connected_runner_correction",
]


def is_uncontracted(control: dict) -> bool:
    """No declared evidence contract. Stated as a property, not a judgement about the control."""
    return not control.get("required_evidence_artifacts") and not control.get("semantics")


def node_exists(node: str) -> bool:
    path, _, func = node.partition("::")
    source = TESTS / pathlib.Path(path).name
    if not source.is_file():
        return False
    func = func.split("[")[0]
    return re.search(rf"def {re.escape(func)}\b", source.read_text(errors="replace")) is not None


def collect_records() -> list[dict]:
    """Every control record with the run it came from and whether that run was verified."""
    found: list[dict] = []
    for parent in EVIDENCE_PARENTS:
        root = A7 / parent
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("controls.json")):
            try:
                doc = json.loads(path.read_text())
            except Exception:
                continue
            run_dir = path.parent
            verifier_ok = None
            summary_mode = None
            run_certified = None
            verifier_path = run_dir / "semantic_verifier.json"
            if verifier_path.is_file():
                try:
                    v = json.loads(verifier_path.read_text())
                    verifier_ok = bool((v.get("final") or {}).get("ok"))
                except Exception:
                    verifier_ok = None
            summary_path = run_dir / "run_summary.json"
            if summary_path.is_file():
                try:
                    summary = json.loads(summary_path.read_text())
                    summary_mode = summary.get("mode")
                    run_certified = summary.get("certified")
                except Exception:
                    summary_mode = None
                    run_certified = None
            # An attempt directory is named for its outcome. A record that exists only inside an
            # attempt recorded as failed is evidence that the control ran, not evidence that it
            # passed: the attempt carrying it did not. Treating the two as equivalent is exactly the
            # substitution the control manifest exists to prevent.
            attempt_failed = any(part.endswith("_failed") for part in path.relative_to(A7).parts)
            for rec in doc.get("controls", []):
                found.append({
                    "control_id": rec.get("control_id"),
                    "status": rec.get("status"),
                    "node": rec.get("node"),
                    "run_dir": str(run_dir.relative_to(A7)),
                    "run_mode": summary_mode,
                    "run_verified": verifier_ok,
                    "run_certified": run_certified,
                    "attempt_recorded_failed": attempt_failed,
                    "record_has_observations": bool(rec.get("observed")),
                    "record_evidence": sorted(rec.keys()),
                })
    return found


def main() -> int:
    controls = json.loads(MANIFEST.read_bytes())["controls"]
    by_id = {c["control_id"]: c for c in controls}
    records = collect_records()
    by_control: dict[str, list[dict]] = {}
    for rec in records:
        by_control.setdefault(rec["control_id"], []).append(rec)

    crosswalk = []
    for cid in sorted(by_id, key=lambda s: (len(s), s)):
        control = by_id[cid]
        if not is_uncontracted(control):
            continue
        recs = by_control.get(cid, [])
        passing = [r for r in recs if r["status"] == "PASS" and not r["attempt_recorded_failed"]]
        verified = [r for r in passing if r["run_verified"] is True]
        failed_only = [r for r in recs if r["status"] == "PASS" and r["attempt_recorded_failed"]]
        if verified:
            disposition, reason = "EXECUTED_AND_VERIFIED", "a verifier accepted a run carrying this record"
        elif passing:
            disposition, reason = ("EXECUTED_NOT_VERIFIED",
                                   "a PASS record exists outside a failed attempt, but no verifier "
                                   "accepted the run that holds it")
        elif failed_only:
            disposition, reason = (
                "EXECUTED_ONLY_IN_FAILED_ATTEMPT",
                "the control ran and reported PASS, but only inside an attempt the repository "
                "records as failed; that attempt's result is not a result for this control")
        elif recs:
            disposition = "RECORDED_NOT_PASSING"
            reason = f"records exist with status {sorted({r['status'] for r in recs})}"
        elif not node_exists(control["pytest_node_id"]):
            disposition, reason = "NOT_IMPLEMENTED", "the declared node does not exist in the suite"
        else:
            disposition, reason = ("NOT_EXECUTED_IN_SCOPE",
                                   "the node exists, but no surviving evidence run recorded it")
        crosswalk.append({
            "control_id": cid,
            "control_family": control["control_family"],
            "pytest_node_id": control["pytest_node_id"],
            "parameterized_case_identities": control["parameterized_case_identities"],
            "applicable_transport_profile": control["applicable_transport_profile"],
            "expected_measured_outcome": control["expected_measured_outcome"],
            "expected_causal_rejection_stage": control["expected_causal_rejection_stage"],
            "expected_causal_reason_where_required": control["expected_causal_reason_where_required"],
            "mandatory": control["mandatory"],
            "permitted_nonapplicability": control["permitted_nonapplicability"],
            "nonapplicability_source_authority": control["nonapplicability_source_authority"],
            "prerequisite_requirements": control["prerequisite_requirements"],
            "downstream_dependencies": control["downstream_dependencies"],
            "required_positive_observations": control["required_positive_observations"],
            "required_negative_observations": control["required_negative_observations"],
            "adverse_observation_only": control["adverse_observation_only"],
            "evidence_contract": {
                "required_evidence_artifacts": control["required_evidence_artifacts"],
                "required_evidence_checks": control["required_evidence_checks"],
                "semantics": control["semantics"],
                "contract_state": "NOT_DECLARED",
                "what_is_missing": "a control with neither artifacts nor semantics states no "
                                   "machine-checkable evidence, so no verifier can judge its PASS",
            },
            "disposition": disposition,
            "disposition_basis": reason,
            "records_found": len(recs),
            "passing_records": len(passing),
            "verified_records": len(verified),
            "provenance": sorted({r["run_dir"] for r in recs})[:6],
            "provenance_modes": sorted({str(r["run_mode"]) for r in recs}),
            "node_exists_in_suite": node_exists(control["pytest_node_id"]),
        })

    counts: dict[str, int] = {}
    for row in crosswalk:
        counts[row["disposition"]] = counts.get(row["disposition"], 0) + 1

    payload = {
        "checkpoint": "A7_R3_FINITE_INTEGRATION_CLOSEOUT",
        "gate": "G03",
        "manifest": str(MANIFEST.relative_to(A7)),
        "manifest_control_count": len(controls),
        "uncontracted_count": len(crosswalk),
        "uncontracted_definition": "declares neither required_evidence_artifacts nor semantics",
        "disposition_counts": counts,
        "crosswalk": crosswalk,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "control_crosswalk.json").write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps({"uncontracted": len(crosswalk), "counts": counts,
                      "out": str(OUT / "control_crosswalk.json")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
