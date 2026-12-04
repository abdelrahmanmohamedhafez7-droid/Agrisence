"""Emit the G02/G04 evidence artifacts from the live authorities.

Run by ``test_17_r2r1_evidence_emission.py`` after the corrective controls have
executed, so the reconciled matrix is populated from actual observations rather
than from assertions about them.

Inputs (all read-only):
  ``<run_root>/controls.json``      observations written by the control recorder
  the accepted F01 authorities and the synthetic registry

Outputs (``<run_root>/evidence/``):
  ``g02_reconciled_matrix.json``    complete 51-row machine-readable reconciliation
  ``g02_reconciled_matrix.csv``     the same rows, one line per vector
  ``g02_summary.json``              coverage / classification / status counts
  ``g04_temporal_inventory.json``   per-vector temporal-policy applicability
  ``g04_temporal_summary.json``     temporal reconciliation summary
  ``g01_structural_ingress.json``   structural ingress observations, verbatim
  ``g03_publisher_reconnect.json``  publisher reconnect observations
  ``g03_retention_lifecycle.json``  retention lifecycle observations
  ``g03_expiry.json``               expiry disposition
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from a7h import r2r1_reconcile as rc
from a7h import r2r1_temporal as tp

CORRECTIVE_CANDIDATE_PLACEHOLDER = "candidate_recorded_in_execution_identity"


def _controls(run_root: Path) -> dict[str, dict[str, Any]]:
    path = run_root / "controls.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {c["control_id"]: c for c in payload.get("controls", [])}


def corrective_control_map(f01, controls: dict[str, dict[str, Any]],
                           candidate: str) -> dict[str, dict[str, Any]]:
    """Map vector observations from THIS candidate's controls onto matrix columns."""
    out: dict[str, dict[str, Any]] = {}

    g01 = (controls.get("A7-R2R1-G01") or {}).get("observed") or {}
    for vid, case in (g01.get("cases") or {}).items():
        if not isinstance(case, dict) or "canonical_sha256" not in case:
            continue
        out[vid] = {
            "control_id": "A7-R2R1-G01",
            "actual_originating_principal": case.get("publisher_principal"),
            # The boundary observed the *rewritten* topic; the originating topic is the one the
            # subject published to. They are recorded separately so the rewrite is checkable.
            "actual_originating_source_topic": case.get("published_topic")
            or case.get("source_topic"),
            "actual_rewritten_receiver_topic": case.get("observed_topic"),
            "actual_observed_outcome": (
                f"delivered={case.get('delivered')} stage={case.get('boundary_stage')} "
                f"admitted={case.get('admitted')}"),
            "observation_records": [{"observation_source": "A7-R2R1-G01",
                                     "candidate": candidate,
                                     "delivered": case.get("delivered"),
                                     "raw_sha256": case.get("canonical_sha256"),
                                     "stage": case.get("boundary_stage"),
                                     "admitted": case.get("admitted")}],
            "actual_broker_outcome": f"acknowledged (PUBACK {case['puback']['reason_code']})",
            "actual_boundary_outcome": case["boundary_stage"],
            "actual_application_admission": case["admitted"],
            "actual_rejection_stage": case["boundary_stage"],
            "actual_rejection_reason": case["boundary_reason"],
            "evidence_reference": "development/r2_r1_bounded_residual_correction/corrective_execution/g01_structural_ingress.json",
            "limitation": (
                "rejected by the accepted strict parser after transport; the selected adapter "
                "always wraps a well-formed envelope, so the rejection is not at the outer "
                "envelope parse"),
        }

    g01b = (controls.get("A7-R2R1-G01b") or {}).get("observed") or {}
    for vid, case in (g01b.get("cases") or {}).items():
        out[vid] = {
            "control_id": "A7-R2R1-G01b",
            "actual_originating_principal": case.get("publisher_principal"),
            "actual_originating_source_topic": case.get("topic"),
            # Denied at the broker by ACL: nothing reached the trusted boundary, so there is no
            # rewritten receiver topic. Recording None states that; inventing one would fabricate
            # the very absence that is the finding.
            "actual_rewritten_receiver_topic": None,
            "actual_observed_outcome": (f"PUBACK {case['puback_reason_code']}, delivered=False, "
                                        f"bounded_absence={case.get('delivered') is False}"),
            "observation_records": [{"observation_source": "A7-R2R1-G01b",
                                     "candidate": candidate,
                                     "principal_scope": "main node principal (NODE_VEC_MAIN) — NOT a camera principal",
                                     "wire_sha256": case.get("wire_sha256"),
                                     "topic": case.get("topic"),
                                     "puback_reason_code": case.get("puback_reason_code"),
                                     "delivered": case.get("delivered")}],
            "actual_broker_outcome": f"denied (PUBACK {case['puback_reason_code']})",
            "actual_boundary_outcome": "not_reached_acl_denied",
            "actual_application_admission": False,
            "actual_rejection_stage": "BROKER_AUTHORIZATION",
            "actual_rejection_reason": "server-owned ACL grants no write on this down-stream topic",
            "evidence_reference": "development/r2_r1_bounded_residual_correction/corrective_execution/g01b_active_observer.json",
            "limitation": "absence observed against an active validated receiver over a bounded window",
        }
    return out


def reused_observation_map(previous_controls_path: Path) -> dict[str, dict[str, Any]]:
    """Load the accepted R2 observations *with their original candidate attribution*."""
    out: dict[str, dict[str, Any]] = {}
    if not previous_controls_path.exists():
        return out
    payload = json.loads(previous_controls_path.read_text(encoding="utf-8"))
    controls = {c["control_id"]: c for c in payload.get("controls", [])}
    live = (controls.get("A7-R2-B:live") or {}).get("observed") or {}
    for case in live.get("cases") or []:
        obs = case.get("observed") or {}
        out[case["vector_id"]] = {
            "control_id": "A7-R2-B:live",
            "candidate": "a5e26bbab77b85239baec0049af5759d0f5b05fa",
            "actual_originating_principal": case.get("principal"),
            "actual_originating_source_topic": obs.get("source_topic")
            or obs.get("originating_topic"),
            "actual_rewritten_receiver_topic": case.get("topic"),
            "actual_observed_outcome": (
                f"stage={obs.get('decision_stage')} admitted={obs.get('admitted')}"),
            "observation_records": [{"observation_source": "A7-R2-B:live",
                                     "candidate": "a5e26bbab77b85239baec0049af5759d0f5b05fa",
                                     "principal": case.get("principal"),
                                     "topic": case.get("topic"),
                                     "stage": obs.get("decision_stage"),
                                     "admitted": obs.get("admitted")}],
            "actual_broker_outcome": "acknowledged",
            "actual_boundary_outcome": obs.get("decision_stage"),
            "actual_application_admission": obs.get("admitted"),
            "actual_rejection_stage": obs.get("decision_stage"),
            "actual_rejection_reason": obs.get("reason"),
            "evidence_reference": ("development/r2_end_to_end_residual_policy/"
                                   "candidate_a5e26bba_execution/controls.json"),
            "limitation": ("reused accepted observation; not re-executed by the corrective "
                           "candidate and not attributable to it"),
        }
    return out


def emit(run_root: Path, f01, registry, *, candidate: str,
         previous_controls_path: Path | None = None) -> dict[str, Any]:
    out = run_root / "evidence"
    out.mkdir(parents=True, exist_ok=True)
    controls = _controls(run_root)

    rows = rc.reconciled_matrix(
        f01, registry,
        corrective_candidate=candidate,
        corrective_control_map=corrective_control_map(f01, controls, candidate),
        reused_observation_map=(reused_observation_map(previous_controls_path)
                                if previous_controls_path else {}),
    )
    completeness = rc.check_complete(rows, f01)
    summary = rc.summary(rows)

    (out / "g02_reconciled_matrix.json").write_text(rc.dumps({
        "matrix_kind": "RECONCILED",
        "note": ("separate from the unchanged PREDICTED R2 matrix; actual outcome columns carry "
                 "either this candidate's corrective observations or explicitly reused accepted "
                 "observations with their original candidate attribution"),
        "corpus": rc.corpus_identity(f01),
        "population": rc.population(f01),
        "completeness": completeness,
        "control_records_present": sorted(controls),
        "rows": rows,
    }), encoding="utf-8")

    if rows:
        fields = sorted({k for r in rows for k in r})
        with (out / "g02_reconciled_matrix.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            for r in rows:
                writer.writerow({k: r.get(k) for k in fields})

    (out / "g02_summary.json").write_text(rc.dumps({"summary": summary,
                                                    "completeness": completeness,
                                                    "population": rc.population(f01)}),
                                          encoding="utf-8")

    trows = tp.temporal_inventory(f01, registry)
    (out / "g04_temporal_inventory.json").write_text(tp.dumps({"rows": trows}), encoding="utf-8")
    (out / "g04_temporal_summary.json").write_text(tp.dumps({
        "summary": tp.summary(trows),
        "reconciliation": tp.admitted_sent_at_reconciliation(f01, registry),
    }), encoding="utf-8")

    mapping = {
        "A7-R2R1-G01": "g01_structural_ingress.json",
        "A7-R2R1-G01b": "g01b_active_observer.json",
        "A7-R2R1-G03A": "g03_publisher_reconnect.json",
        "A7-R2R1-G03B": "g03_retention_lifecycle.json",
        "A7-R2R1-G03C": "g03_expiry.json",
        "A7-R2R1-G04": "g04_policy_disposition.json",
    }
    written = []
    for control_id, filename in mapping.items():
        ctl = controls.get(control_id)
        if ctl is None:
            continue
        (out / filename).write_text(json.dumps({
            "control_id": control_id,
            "status": ctl.get("status"),
            "title": ctl.get("title"),
            "expected": ctl.get("expected"),
            "causal_stage": ctl.get("causal_stage"),
            "duration_s": ctl.get("duration_s"),
            "observed": ctl.get("observed"),
            "notes": ctl.get("notes"),
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(filename)

    return {"cases": len(rows), "rows": rows, "completeness": completeness,
            "summary": summary, "files": written}
