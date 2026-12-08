"""A7-CP01-R2-R2 — corrected 51-vector matrix with explicit observation provenance.

This module is additive: it does not modify the PREDICTED matrix, the earlier RECONCILED
matrix, or the accepted R2 evidence package. It re-emits the matrix with three corrections
Central required:

1. ``CANONICAL_REQUIRED_TRANSPORT`` is derived from the canonical stream *before* any generic
   direction fallback, so the five camera ``image_upload`` vectors are ``CAMERA_HTTPS_UPLOAD``
   and the three structurally invalid vectors are ``NO_CANONICAL_STREAM_NO_CANONICAL_TRANSPORT``
   instead of inheriting a downstream command/capture route.
2. Every row separates ``EXPECTED_CANONICAL_PRINCIPAL``/``EXPECTED_CANONICAL_TOPIC`` from
   ``ACTUAL_EXPERIMENTAL_PRINCIPAL``/``ACTUAL_EXPERIMENTAL_TOPIC``. Actual context is taken from
   the observation records and is never copied from expectation.
3. Where a vector has more than one relevant experiment, each experiment is its own entry in
   ``OBSERVATION_RECORDS`` with its own source, candidate, principal scope and outcome, so the
   historical camera-principal PUBACK 135s, the main-principal active-observer denials and this
   assignment's camera-principal active-observer denials stay separately attributable.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from a7h import r2_policy
from a7h import r2r1_reconcile as rc
from a7h.r2r1_reconcile import (
    CAMERA_HTTPS_UPLOAD,
    DOWNSTREAM_ONLY,
    MQTT_INBOUND_ROUTE,
    NEGATIVE_MQTT_PROBE,
    NO_CANONICAL_STREAM,
    POSITIVE_MQTT_PROBE,
    STRUCTURAL_PROBE,
    STRUCTURAL_VECTOR_IDS,
    _stream_of,
)

CAMERA_VECTOR_IDS = (
    "image_upload",
    "image_upload_0",
    "image_upload_1",
    "image_upload_15728640",
    "image_upload_15728641",
)

CAMERA_DENIED_VECTOR_IDS = (
    "capture_request",
    "image_receipt",
    "image_receipt_0",
    "image_receipt_1",
    "image_receipt_15728640",
    "image_receipt_15728641",
)

#: An MQTT observation of a camera upload is an adverse capability probe by definition: the canonical
#: transport for that stream is HTTPS. The name carries that, so no reader has to remember it.
MQTT_IMAGE_UPLOAD_ADVERSE_PROBE = "ADVERSE_CAPABILITY_PROBE"


def primary_principal(record: dict[str, Any] | None) -> str | None:
    return (record or {}).get("principal")


def primary_source_topic(record: dict[str, Any] | None) -> str | None:
    """The topic the subject published to, when the observation recorded it.

    Observation records carry ``topic`` for the trusted boundary's view. Where an experiment also
    recorded the originating topic it was under one of a few names; where it did not, the answer is
    ``None``. Returning ``None`` is the point: inventing the originating topic from the observed one
    would manufacture exactly the rewrite evidence this field exists to check.
    """
    if not record:
        return None
    for key in ("source_topic", "originating_topic", "published_topic"):
        if record.get(key):
            return record[key]
    return None


CAMERA_PRINCIPAL = "synth-principal-vec-cam"
CAMERA_NODE = "sim-camera-1"

MAIN_PRINCIPAL = "synth-principal-vec-main"
MAIN_NODE = "sim-main-1"


# ---------------------------------------------------------------------------
# observation records
# ---------------------------------------------------------------------------
def _record(source: str, candidate: str, **fields: Any) -> dict[str, Any]:
    rec = {"observation_source": source, "candidate": candidate}
    rec.update(fields)
    return rec


def historical_camera_records(previous_controls_path: Path | None) -> dict[str, list[dict]]:
    """Historical original camera-principal PUBACK 135 observations (accepted R2, a5e26bba)."""
    out: dict[str, list[dict]] = {}
    if previous_controls_path is None or not previous_controls_path.exists():
        return out
    payload = json.loads(previous_controls_path.read_text(encoding="utf-8"))
    controls = {c["control_id"]: c for c in payload.get("controls", [])}
    live = (controls.get("A7-R2-B:live") or {}).get("observed") or {}
    for case in live.get("cases") or []:
        obs = case.get("observed") or {}
        vid = case["vector_id"]
        stream = (obs.get("observed_topic") or "").rsplit("/", 1)[-1]
        principal = CAMERA_PRINCIPAL if CAMERA_NODE in (obs.get("observed_topic") or "") else MAIN_PRINCIPAL
        out.setdefault(vid, []).append(_record(
            "A7-R2-B:live",
            "a5e26bbab77b85239baec0049af5759d0f5b05fa",
            principal=principal,
            principal_scope="camera principal" if principal == CAMERA_PRINCIPAL else "main node principal",
            topic=obs.get("observed_topic"),
            wire_sha256=obs.get("raw_sha256"),
            wire_len=obs.get("raw_len"),
            stage=obs.get("decision_stage"),
            admitted=obs.get("admitted"),
            reason=obs.get("reason"),
            transport="MQTT selected route observation of an accepted canonical vector",
            limitation="reused accepted observation; not re-executed by this candidate",
        ))
    return out


def _transport_for(stream: str | None, directions: dict[str, str]) -> str:
    """Canonical transport, decided from the accepted schema's own kind/direction map."""
    if stream == "image_upload":
        return CAMERA_HTTPS_UPLOAD
    if stream is None:
        return NO_CANONICAL_STREAM
    return MQTT_INBOUND_ROUTE if directions.get(stream) == "up" else DOWNSTREAM_ONLY


def _principal_for_topic(topic: str | None) -> tuple[str | None, str]:
    """Derive the publisher principal actually used, from the published topic's node segment."""
    if not topic:
        return (None, "unknown")
    if CAMERA_NODE in topic:
        return (CAMERA_PRINCIPAL, "camera principal")
    if MAIN_NODE in topic:
        return (MAIN_PRINCIPAL, "main node principal")
    return (None, "unknown")


PREVIOUS_EXECUTED_CANDIDATE = "96c705efe98dcbc111cdc2c3e58fa1834c48361e"


def preserved_records(evidence_dir: Path | None) -> dict[str, list[dict]]:
    """Records reused from the previous checkpoint's *published* live evidence.

    Central accepted the structural ingress and main-principal observer denials and explicitly
    forbids repeating them. Their published evidence is therefore read and attributed to the
    candidate that actually produced it, rather than re-executed or silently dropped.
    """
    out: dict[str, list[dict]] = {}
    if evidence_dir is None or not evidence_dir.exists():
        return out
    g01_path = evidence_dir / "g01_structural_ingress.json"
    if g01_path.exists():
        doc = json.loads(g01_path.read_text(encoding="utf-8"))
        for vid, case in ((doc.get("observed") or {}).get("cases") or {}).items():
            if not isinstance(case, dict) or "canonical_sha256" not in case:
                continue
            principal, scope = _principal_for_topic(case.get("observed_topic"))
            out.setdefault(vid, []).append(_record(
                "A7-R2R1-G01", PREVIOUS_EXECUTED_CANDIDATE,
                principal=principal, principal_scope=scope,
                topic=case.get("observed_topic"),
                wire_sha256=case.get("canonical_sha256"), wire_len=case.get("canonical_len"),
                stage=case.get("boundary_stage"), admitted=case.get("admitted"),
                reason=case.get("boundary_reason"), delivered=case.get("delivered"),
                puback_reason_code=(case.get("puback") or {}).get("reason_code"),
                transport="structural ingress probe on the device's own telemetry topic",
                limitation="reused accepted observation; the experiment is not repeated here",
            ))
    g01b_path = evidence_dir / "g01b_active_observer.json"
    if g01b_path.exists():
        doc = json.loads(g01b_path.read_text(encoding="utf-8"))
        for vid, case in ((doc.get("observed") or {}).get("cases") or {}).items():
            if not isinstance(case, dict):
                continue
            principal, scope = _principal_for_topic(case.get("topic"))
            out.setdefault(vid, []).append(_record(
                "A7-R2R1-G01b", PREVIOUS_EXECUTED_CANDIDATE,
                principal=principal, principal_scope=scope,
                topic=case.get("topic"),
                wire_sha256=case.get("wire_sha256"), wire_len=None,
                stage="BROKER_AUTHORIZATION", admitted=False,
                reason="server-owned ACL grants no write on this down-stream topic",
                delivered=case.get("delivered"),
                puback_reason_code=case.get("puback_reason_code"),
                transport="main-principal negative probe against an active observer",
                limitation="reused accepted observation; the experiment is not repeated here",
            ))
    return out


def corrective_records(controls: dict[str, dict], candidate: str) -> dict[str, list[dict]]:
    """This candidate's own live observations (structural ingress, camera denials, ...)."""
    out: dict[str, list[dict]] = {}
    g01 = (controls.get("A7-R2R1-G01") or {}).get("observed") or {}
    for vid, case in (g01.get("cases") or {}).items():
        if not isinstance(case, dict) or "canonical_sha256" not in case:
            continue
        principal, scope = _principal_for_topic(case.get("observed_topic"))
        out.setdefault(vid, []).append(_record(
            "A7-R2R1-G01", candidate,
            principal=case.get("publisher_principal") or principal,
            principal_scope=scope,
            topic=case.get("observed_topic"),
            wire_sha256=case.get("canonical_sha256"),
            wire_len=case.get("canonical_len"),
            stage=case.get("boundary_stage"),
            admitted=case.get("admitted"),
            reason=case.get("boundary_reason"),
            delivered=case.get("delivered"),
            puback_reason_code=(case.get("puback") or {}).get("reason_code"),
            transport="structural ingress probe on the device's own telemetry topic",
        ))
    return out


def camera_records(controls: dict[str, dict], candidate: str) -> dict[str, list[dict]]:
    """This candidate's camera-principal active-observer ACL denials (A7-R2R2-G06)."""
    out: dict[str, list[dict]] = {}
    g06 = (controls.get("A7-R2R2-G06") or {}).get("observed") or {}
    for vid, case in (g06.get("cases") or {}).items():
        if not isinstance(case, dict):
            continue
        out.setdefault(vid, []).append(_record(
            "A7-R2R2-G06", candidate,
            principal=case.get("actual_publisher_principal"),
            principal_scope="camera principal",
            topic=case.get("actual_published_topic"),
            canonical_topic=case.get("canonical_topic"),
            wire_sha256=case.get("wire_sha256"),
            wire_len=case.get("wire_len"),
            stage="BROKER_AUTHORIZATION",
            admitted=False,
            reason=case.get("authorization_reason"),
            delivered=case.get("delivered"),
            puback_reason_code=case.get("puback_reason_code"),
            transport="camera-principal negative probe against the selected observer",
            limitation="broker authorization denial; the boundary is never reached",
        ))
    return out


# ---------------------------------------------------------------------------
# matrix
# ---------------------------------------------------------------------------
def build_rows(f01, registry, *, candidate: str,
               previous_controls_path: Path | None = None,
               controls: dict[str, dict] | None = None,
               previous_evidence_dir: Path | None = None) -> list[dict[str, Any]]:
    controls = controls or {}
    base = rc.reconciled_matrix(
        f01, registry, corrective_candidate=candidate,
        corrective_control_map={}, reused_observation_map={},
    )
    predicted = {r["VECTOR_ID"]: r for r in r2_policy.applicability_matrix(f01, registry)}
    hist = historical_camera_records(previous_controls_path)
    corr = corrective_records(controls, candidate)
    cam = camera_records(controls, candidate)
    preserved = preserved_records(previous_evidence_dir)

    for row in base:
        vid = row["VECTOR_ID"]
        stream = _stream_of(f01, vid)
        row["CANONICAL_REQUIRED_TRANSPORT"] = _transport_for(stream, f01.directions)
        row["CANONICAL_DIRECTION"] = f01.directions.get(stream) if stream else None
        row["EXPECTED_CANONICAL_PRINCIPAL"] = predicted[vid].get("EXPECTED_SYNTHETIC_PRINCIPAL")
        row["EXPECTED_CANONICAL_TOPIC"] = predicted[vid].get("EXPECTED_TOPIC")

        records = (list(preserved.get(vid, [])) + list(hist.get(vid, []))
                   + list(cam.get(vid, [])) + list(corr.get(vid, [])))
        row["OBSERVATION_RECORDS"] = records

        # Both transport names are stated on every row. An absent field would leave a reader to infer
        # which name applied, and the inference is exactly what went wrong before.
        row.setdefault("CANONICAL_IMAGE_UPLOAD_TRANSPORT", CAMERA_HTTPS_UPLOAD)
        row.setdefault("MQTT_IMAGE_UPLOAD", "NOT_A_CAMERA_UPLOAD_STREAM")
        if vid in STRUCTURAL_VECTOR_IDS:
            row["CANONICAL_STREAM"] = None
            row["CANONICAL_DIRECTION"] = None
            row["CANONICAL_REQUIRED_TRANSPORT"] = NO_CANONICAL_STREAM
            row["EXPECTED_CANONICAL_PRINCIPAL"] = None
            row["EXPECTED_CANONICAL_TOPIC"] = None
            row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"] = STRUCTURAL_PROBE
        elif stream == "image_upload":
            # The canonical transport for a camera upload is HTTPS. Every MQTT observation of an
            # image_upload vector is therefore an *adverse capability probe*, not an observation of
            # the canonical route. Stating that as its own field keeps the two names from being read
            # as interchangeable, which is how an adverse probe could be mistaken for a transport
            # result about the canonical route.
            row["CANONICAL_IMAGE_UPLOAD_TRANSPORT"] = CAMERA_HTTPS_UPLOAD
            row["MQTT_IMAGE_UPLOAD"] = MQTT_IMAGE_UPLOAD_ADVERSE_PROBE
            row["CANONICAL_REQUIRED_TRANSPORT"] = CAMERA_HTTPS_UPLOAD
            row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"] = NEGATIVE_MQTT_PROBE
            row["POSITIVE_SELECTED_ROUTE_APPLICABILITY"] = False
            row["NEGATIVE_SELECTED_ROUTE_PROBE_APPLICABILITY"] = True
        elif row.get("BROKER_AUTHORIZATION_CLASSIFICATION") == rc.BROKER_AUTHORIZATION_DENIED:
            row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"] = NEGATIVE_MQTT_PROBE
        else:
            row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"] = (
                POSITIVE_MQTT_PROBE if row["POSITIVE_SELECTED_ROUTE_APPLICABILITY"]
                else row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"])

        primary = records[-1] if records else None
        # Two distinct facts, never one field read twice. ``topic`` in an observation record is the
        # topic the trusted boundary saw, i.e. the *rewritten receiver* topic; the originating topic
        # is the one the subject published to. Using one field for both made a rewrite
        # indistinguishable from no rewrite, and let one value satisfy both columns.
        row["ACTUAL_ORIGINATING_PRINCIPAL"] = primary_principal(primary)
        row["ACTUAL_ORIGINATING_SOURCE_TOPIC"] = primary_source_topic(primary)
        row["ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC"] = (primary or {}).get("topic")
        row["ACTUAL_TOPIC_REWRITE_WITNESSED"] = bool(
            row["ACTUAL_ORIGINATING_SOURCE_TOPIC"]
            and row["ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC"]
            and row["ACTUAL_ORIGINATING_SOURCE_TOPIC"]
            != row["ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC"])
        row["ACTUAL_EXPERIMENTAL_PRINCIPAL"] = row["ACTUAL_ORIGINATING_PRINCIPAL"]
        # Retained as an alias of the receiver topic only, which is what it always held in practice.
        row["ACTUAL_EXPERIMENTAL_TOPIC"] = row["ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC"]
        row["ACTUAL_EXECUTION_CANDIDATE"] = (primary or {}).get("candidate")
        row["ACTUAL_EXECUTION_CONTROL_ID"] = (primary or {}).get("observation_source")
        row["ACTUAL_EVIDENCE_REFERENCE"] = _evidence_ref(primary, candidate=candidate)
        row["ACTUAL_OBSERVED_OUTCOME"] = _outcome_text(primary)
        row["ACTUAL_BROKER_OUTCOME"] = _broker_text(primary)
        row["ACTUAL_BOUNDARY_OUTCOME"] = (primary or {}).get("stage")
        row["ACTUAL_APPLICATION_ADMISSION"] = (primary or {}).get("admitted")
        row["ACTUAL_REJECTION_STAGE"] = (primary or {}).get("stage")
        row["ACTUAL_REJECTION_REASON"] = (primary or {}).get("reason")
        row["RECONCILIATION_STATUS"] = (
            "NOT_RUN" if primary is None else
            "CORRECTIVE_CANDIDATE_OBSERVATION" if primary.get("candidate") == candidate else
            "REUSED_PRIOR_OBSERVATION")
        row["OBSERVATION_RECORD_COUNT"] = len(records)
        row["OBSERVATION_SOURCES"] = sorted({r["observation_source"] for r in records})
    return base


def _evidence_ref(rec: dict | None, *, candidate: str) -> str | None:
    if not rec:
        return None
    if rec.get("candidate") == candidate:
        return "controls.json#" + rec["observation_source"]
    table = {
        "A7-R2-B:live": ("development/r2_end_to_end_residual_policy/"
                         "candidate_a5e26bba_execution/controls.json"),
        "A7-R2R1-G01": ("development/r2_r1_bounded_residual_correction/"
                        "corrective_execution/evidence/g01_structural_ingress.json"),
        "A7-R2R1-G01b": ("development/r2_r1_bounded_residual_correction/"
                         "corrective_execution/evidence/g01b_active_observer.json"),
        "A7-R2R2-G06": ("development/r2_r2_final_narrow_closure/focused_execution/"
                        "evidence/g06_camera_acl.json"),
        "A7-R2R1-G01": ("development/r2_r1_bounded_residual_correction/corrective_execution/"
                        "g01_structural_ingress.json"),
        "A7-R2R1-G01b": ("development/r2_r1_bounded_residual_correction/corrective_execution/"
                         "g01b_active_observer.json"),
    }
    return table.get(rec["observation_source"])


def _outcome_text(rec: dict | None) -> str | None:
    if not rec:
        return None
    bits = []
    if rec.get("stage"):
        bits.append(f"stage={rec['stage']}")
    if rec.get("admitted") is not None:
        bits.append(f"admitted={rec['admitted']}")
    if rec.get("delivered") is not None:
        bits.append(f"delivered={rec['delivered']}")
    if rec.get("puback_reason_code") is not None:
        bits.append(f"PUBACK {rec['puback_reason_code']}")
    return ", ".join(bits) or None


def _broker_text(rec: dict | None) -> str | None:
    if not rec:
        return None
    code = rec.get("puback_reason_code")
    if code is None:
        return "not recorded"
    label = {0: "SUCCESS", 16: "NO_MATCHING_SUBSCRIBERS", 135: "NOT_AUTHORIZED"}.get(code, "OTHER")
    return f"PUBACK {code} ({label})"


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def count(key, value):
        return sum(1 for r in rows if r.get(key) == value)

    return {
        "rows": len(rows),
        "classification": {
            rc.POSITIVE_APPLICABLE: count("POSITIVE_SELECTED_ROUTE_APPLICABILITY", True),
            rc.NEGATIVE_CAPABILITY_PROBE: sum(
                1 for r in rows if r.get("CANONICAL_STREAM") == "image_upload"),
            rc.STRUCTURAL_INGRESS: sum(
                1 for r in rows
                if r.get("ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT") == STRUCTURAL_PROBE),
            rc.BROKER_AUTHORIZATION_DENIED: count("BROKER_AUTHORIZATION_CLASSIFICATION",
                                                  rc.BROKER_AUTHORIZATION_DENIED),
            rc.GENUINELY_NONAPPLICABLE: count("GENUINE_TRANSPORT_NONAPPLICABILITY", True),
        },
        "reconciliation_status": {
            "CORRECTIVE_CANDIDATE_OBSERVATION": count("RECONCILIATION_STATUS",
                                                      "CORRECTIVE_CANDIDATE_OBSERVATION"),
            "REUSED_PRIOR_OBSERVATION": count("RECONCILIATION_STATUS", "REUSED_PRIOR_OBSERVATION"),
            "NOT_RUN": count("RECONCILIATION_STATUS", "NOT_RUN"),
        },
        "observation_sources": sorted({s for r in rows for s in r.get("OBSERVATION_SOURCES", [])}),
        "camera_https_caveat": (
            "image_upload canonical transport is camera HTTPS. Every MQTT observation of an "
            "image_upload vector in this matrix is an adverse transport/capability probe and does "
            "not establish valid MQTT camera upload."),
    }


def emit(out: Path, f01, registry, *, candidate: str,
         previous_controls_path: Path | None = None,
         controls: dict[str, dict] | None = None,
         previous_evidence_dir: Path | None = None) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    rows = build_rows(f01, registry, candidate=candidate,
                      previous_controls_path=previous_controls_path, controls=controls,
                      previous_evidence_dir=previous_evidence_dir)
    completeness = rc.check_complete(rows, f01)
    summ = summary(rows)
    payload = {
        "matrix_kind": "RECONCILED_CORRECTED",
        "supersedes": "g02_reconciled_matrix.json (preserved unchanged, previous checkpoint)",
        "corpus": rc.corpus_identity(f01),
        "population": rc.population(f01),
        "completeness": completeness,
        "summary": summ,
        "rows": rows,
    }
    (out / "g02_corrected_matrix.json").write_text(rc.dumps(payload), encoding="utf-8")
    fields = sorted({k for r in rows for k in r})
    with (out / "g02_corrected_matrix.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: json.dumps(r.get(k)) if isinstance(r.get(k), (list, dict)) else r.get(k)
                        for k in fields})
    (out / "g02_corrected_summary.json").write_text(
        rc.dumps({"summary": summ, "completeness": completeness,
                  "population": rc.population(f01)}), encoding="utf-8")
    return {"rows": rows, "completeness": completeness, "summary": summ,
            "files": ["g02_corrected_matrix.json", "g02_corrected_matrix.csv",
                      "g02_corrected_summary.json"]}
