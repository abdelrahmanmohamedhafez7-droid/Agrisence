"""G02 — complete machine-readable canonical-vector reconciliation.

Two matrices are kept strictly apart:

``PREDICTED``        the accepted R2 matrix (`r2_policy.applicability_matrix`), unchanged and
                     still attributable to candidate ``a5e26bba``. It is never rewritten here.

``RECONCILED``       this module's output. Every one of the 51 selected-version vectors is
                     described by canonical source facts *and* by what the corrective
                     experiment actually observed, with explicit NOT_RUN / NOT_APPLICABLE /
                     UNRESOLVED where the experiment did not establish something.

The corrective candidate deliberately does **not** re-run the 36 accepted live observations.
Those keep their original attribution; this matrix records them as reused observations and
never as evidence for the corrective candidate.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from a7h import r2_policy
from a7h.f01reuse import F01Authorities
from a7h.synthetic import SyntheticRegistry

EXPECTED_CORPUS_SHA256 = "2574c4c2128c9a9427952db2538d91d8b5d438e3acfd7f95547439284e215848"

SELECTED_VERSION = "f01-msg/3.0"

#: Classification vocabulary for the reconciled matrix.
POSITIVE_APPLICABLE = "POSITIVE_SELECTED_ROUTE_APPLICABLE"
NEGATIVE_CAPABILITY_PROBE = "NEGATIVE_MQTT_CAPABILITY_PROBE"
STRUCTURAL_INGRESS = "STRUCTURAL_INGRESS_EXPERIMENT"
BROKER_AUTHORIZATION_DENIED = "BROKER_AUTHORIZATION_DENIAL"
GENUINELY_NONAPPLICABLE = "GENUINELY_NONAPPLICABLE_ROUTE"

STRUCTURAL_VECTOR_IDS = ("duplicate_keys", "underflow", "malformed")

EXEC_NOT_RUN = "NOT_RUN"
EXEC_REUSED = "REUSED_PRIOR_OBSERVATION"
EXEC_CORRECTIVE = "CORRECTIVE_CANDIDATE_OBSERVATION"


def corpus_identity(f01: F01Authorities) -> dict[str, Any]:
    digest = hashlib.sha256(f01.vectors_path.read_bytes()).hexdigest()
    return {
        "immutable_source_path": str(f01.vectors_path).split("/AgriSense_Unified_Integration_V2/")[-1],
        "immutable_source_sha256": digest,
        "expected_corpus_sha256": EXPECTED_CORPUS_SHA256,
        "matches_expected": digest == EXPECTED_CORPUS_SHA256,
    }


def population(f01: F01Authorities) -> dict[str, Any]:
    v3 = f01.v3_vectors()
    return {
        "total_canonical_vectors": len(f01.vectors),
        "selected_v3_vectors": len(v3),
        "source_accept_expected": sum(1 for v in v3 if v.expected_outcome == "accept"),
        "source_reject_expected": sum(1 for v in v3 if v.expected_outcome == "reject"),
    }


def _stream_of(f01: F01Authorities, vector_id: str) -> str | None:
    try:
        content, _ = f01.content_from_vector(vector_id)
    except Exception:
        return None
    stream = content.get("stream") if isinstance(content, dict) else None
    return stream if isinstance(stream, str) else None


def _previous_matrix(f01: F01Authorities, registry: SyntheticRegistry) -> dict[str, dict]:
    return {r["VECTOR_ID"]: r for r in r2_policy.applicability_matrix(f01, registry)}


#: Canonical transport per canonical stream. ``image_upload`` is camera HTTPS: its appearance in
#: this MQTT harness is an adverse capability probe, never a valid selected inbound MQTT route.
CAMERA_HTTPS_UPLOAD = "CAMERA_HTTPS_UPLOAD"
MQTT_INBOUND_ROUTE = "MQTT_INBOUND_SELECTED_ROUTE"
DOWNSTREAM_ONLY = "DOWNSTREAM_ONLY_NOT_A_DEVICE_PUBLISH_ROUTE"
NO_CANONICAL_STREAM = "NO_CANONICAL_STREAM_NO_CANONICAL_TRANSPORT"

NEGATIVE_MQTT_PROBE = "NEGATIVE_MQTT_CAPABILITY_PROBE"
POSITIVE_MQTT_PROBE = "POSITIVE_SELECTED_ROUTE_PUBLISH"
STRUCTURAL_PROBE = "NEGATIVE_STRUCTURAL_INGRESS_PROBE"


def _first_not_none(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def _canonical_required_transport(stream: str | None, direction: str | None) -> str:
    if stream == "image_upload":
        return CAMERA_HTTPS_UPLOAD
    if stream is None or direction is None:
        return NO_CANONICAL_STREAM
    return MQTT_INBOUND_ROUTE if direction == "up" else DOWNSTREAM_ONLY


def reconciled_matrix(
    f01: F01Authorities,
    registry: SyntheticRegistry,
    *,
    corrective_candidate: str,
    corrective_control_map: dict[str, dict[str, Any]] | None = None,
    reused_observation_map: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Build the complete 51-row reconciled matrix.

    ``corrective_control_map``  vector_id -> observed corrective result (this candidate)
    ``reused_observation_map``  vector_id -> accepted R2 observation, original attribution kept
    """
    corrective_control_map = corrective_control_map or {}
    reused_observation_map = reused_observation_map or {}
    predicted = _previous_matrix(f01, registry)
    rows: list[dict[str, Any]] = []

    for vector in f01.v3_vectors():
        vid = vector.vector_id
        pred = predicted[vid]
        raw = vector.wire_bytes
        stream = _stream_of(f01, vid)
        # A structural vector has no parsable content, hence no canonical stream, hence no
        # canonical direction. Do not default it to a downstream command/capture route.
        direction = registry.direction_of(stream) if stream else None
        canonical_required_transport = _canonical_required_transport(stream, direction)

        row: dict[str, Any] = {
            "VECTOR_ID": vid,
            "IMMUTABLE_SOURCE_PATH": corpus_identity(f01)["immutable_source_path"],
            "IMMUTABLE_SOURCE_SHA256": corpus_identity(f01)["immutable_source_sha256"],
            "ORIGINAL_WIRE_SHA256": hashlib.sha256(raw).hexdigest(),
            "ORIGINAL_WIRE_LENGTH": len(raw),
            "SELECTED_PROTOCOL_VERSION": vector.selected_version,
            "CANONICAL_DIRECTION": direction,
            "CANONICAL_STREAM": stream,
            "CANONICAL_REQUIRED_TRANSPORT": canonical_required_transport,
            "SOURCE_EXPECTED_F01_OUTCOME": vector.expected_outcome,
            "SOURCE_DERIVED_F01_OUTCOME": pred.get("DERIVED_F01_OUTCOME"),
            "SOURCE_PREDICTED_BOUNDARY_OUTCOME": pred.get("EXPECTED_TRUSTED_BOUNDARY_OUTCOME"),
            "EXPECTED_CANONICAL_TOPIC": pred.get("EXPECTED_TOPIC"),
            "EXPECTED_CANONICAL_PRINCIPAL": pred.get("EXPECTED_SYNTHETIC_PRINCIPAL"),
            "REQUIRED_TENANT_CONTEXT": pred.get("REQUIRED_TENANT_OR_FARM_CONTEXT"),
            "REQUIRED_NODE_CONTEXT": pred.get("REQUIRED_NODE_OR_DEVICE_CONTEXT"),
            "REQUIRED_BOOT_CONTEXT": pred.get("REQUIRED_BOOT_CONTEXT"),
            "REQUIRED_SESSION_CONTEXT": pred.get("REQUIRED_SESSION_CONTEXT"),
            "REQUIRED_BINDING_CONTEXT": pred.get("REQUIRED_BINDING_CONTEXT"),
        }

        # --- classification: keep the five categories genuinely distinct -------------
        applicability = pred["SELECTED_MQTT_APPLICABILITY"]
        predicted_stage = pred.get("EXPECTED_TRUSTED_BOUNDARY_OUTCOME")
        if vid in STRUCTURAL_VECTOR_IDS:
            classification = STRUCTURAL_INGRESS
            experimental = STRUCTURAL_PROBE
        elif stream == "image_upload":
            # camera upload is canonical HTTPS; any MQTT observation of it is adverse
            classification = NEGATIVE_CAPABILITY_PROBE
            experimental = NEGATIVE_MQTT_PROBE
        elif applicability == "APPLICABLE_SELECTED_ROUTE":
            classification = POSITIVE_APPLICABLE
            experimental = POSITIVE_MQTT_PROBE
        elif applicability == "NOT_APPLICABLE":
            classification = GENUINELY_NONAPPLICABLE
            experimental = "NO_MQTT_PUBLISH_POSSIBLE"
        else:
            classification = BROKER_AUTHORIZATION_DENIED
            experimental = NEGATIVE_MQTT_PROBE

        # image_upload is canonical camera HTTPS: its MQTT presence is an adverse probe only,
        # never a positive selected-route applicability, even when the vector is MQTT-shaped.
        row["POSITIVE_SELECTED_ROUTE_APPLICABILITY"] = (
            applicability == "APPLICABLE_SELECTED_ROUTE" and stream != "image_upload")
        row["NEGATIVE_SELECTED_ROUTE_PROBE_APPLICABILITY"] = classification in (
            STRUCTURAL_INGRESS, BROKER_AUTHORIZATION_DENIED, NEGATIVE_CAPABILITY_PROBE)
        row["STRUCTURAL_INGRESS_CLASSIFICATION"] = (
            STRUCTURAL_INGRESS if classification == STRUCTURAL_INGRESS else "NOT_A_STRUCTURAL_PROBE")
        row["BROKER_AUTHORIZATION_CLASSIFICATION"] = (
            BROKER_AUTHORIZATION_DENIED if classification == BROKER_AUTHORIZATION_DENIED
            else "AUTHORIZED_OR_NOT_REACHED")
        row["GENUINE_TRANSPORT_NONAPPLICABILITY"] = classification == GENUINELY_NONAPPLICABLE
        row["ACTUAL_EXPERIMENTAL_PROBE_TRANSPORT"] = experimental
        row["NONAPPLICABILITY_REASON"] = (
            pred.get("NONAPPLICABILITY_REASON") if classification != POSITIVE_APPLICABLE
            else None)

        # --- temporal policy ---------------------------------------------------------
        carries = False
        try:
            carries = "sent_at" in (f01.content_from_vector(vid)[0] or {})
        except Exception:
            carries = False
        row["TEMPORAL_POLICY_APPLICABILITY"] = (
            "TIMESTAMP_CARRIED_NO_FRESHNESS_AUTHORITY" if carries
            else "NO_CANONICAL_TIMESTAMP")
        row["TEMPORAL_POLICY_AUTHORITY"] = (
            "F02-C (not established on A7)" if carries else "NOT_APPLICABLE")

        # --- expected vs actual experimental context (never copied from each other) ----
        corr = corrective_control_map.get(vid)
        reused = reused_observation_map.get(vid)
        row["ACTUAL_EXPERIMENTAL_PRINCIPAL"] = _first_not_none(
            (corr or {}).get("actual_experimental_principal"),
            (reused or {}).get("actual_experimental_principal"))
        # Originating vs rewritten receiver: two facts, two fields. A single ``topic`` field was used
        # for both, so a rewrite was indistinguishable from no rewrite and one value silently
        # satisfied both columns.
        row["ACTUAL_ORIGINATING_PRINCIPAL"] = _first_not_none(
            (corr or {}).get("actual_originating_principal"),
            (reused or {}).get("actual_originating_principal"),
            (corr or {}).get("actual_experimental_principal"),
            (reused or {}).get("actual_experimental_principal"))
        row["ACTUAL_ORIGINATING_SOURCE_TOPIC"] = _first_not_none(
            (corr or {}).get("actual_originating_source_topic"),
            (reused or {}).get("actual_originating_source_topic"))
        row["ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC"] = _first_not_none(
            (corr or {}).get("actual_rewritten_receiver_topic"),
            (reused or {}).get("actual_rewritten_receiver_topic"))
        row["ACTUAL_TOPIC_REWRITE_WITNESSED"] = bool(
            row["ACTUAL_ORIGINATING_SOURCE_TOPIC"]
            and row["ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC"]
            and row["ACTUAL_ORIGINATING_SOURCE_TOPIC"]
            != row["ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC"])
        row["ACTUAL_EXPERIMENTAL_TOPIC"] = row["ACTUAL_REWRITTEN_TRUSTED_RECEIVER_TOPIC"]
        row["ACTUAL_OBSERVED_OUTCOME"] = _first_not_none(
            (corr or {}).get("actual_observed_outcome"),
            (reused or {}).get("actual_observed_outcome"))
        row["OBSERVATION_RECORDS"] = list((corr or {}).get("observation_records") or
                                          (reused or {}).get("observation_records") or [])

        # --- actual observation -------------------------------------------------------
        if corr is not None:
            row.update({
                "ACTUAL_BROKER_OUTCOME": corr.get("actual_broker_outcome"),
                "ACTUAL_BOUNDARY_OUTCOME": corr.get("actual_boundary_outcome"),
                "ACTUAL_APPLICATION_ADMISSION": corr.get("actual_application_admission"),
                "ACTUAL_REJECTION_STAGE": corr.get("actual_rejection_stage"),
                "ACTUAL_REJECTION_REASON": corr.get("actual_rejection_reason"),
                "ACTUAL_EXECUTION_CONTROL_ID": corr.get("control_id"),
                "ACTUAL_EXECUTION_CANDIDATE": corrective_candidate,
                "ACTUAL_EVIDENCE_REFERENCE": corr.get("evidence_reference"),
                "RECONCILIATION_STATUS": EXEC_CORRECTIVE,
                "REMAINING_LIMITATION": corr.get("limitation"),
            })
        elif reused is not None:
            row.update({
                "ACTUAL_BROKER_OUTCOME": reused.get("actual_broker_outcome"),
                "ACTUAL_BOUNDARY_OUTCOME": reused.get("actual_boundary_outcome"),
                "ACTUAL_APPLICATION_ADMISSION": reused.get("actual_application_admission"),
                "ACTUAL_REJECTION_STAGE": reused.get("actual_rejection_stage"),
                "ACTUAL_REJECTION_REASON": reused.get("actual_rejection_reason"),
                "ACTUAL_EXECUTION_CONTROL_ID": reused.get("control_id"),
                "ACTUAL_EXECUTION_CANDIDATE": reused.get("candidate"),
                "ACTUAL_EVIDENCE_REFERENCE": reused.get("evidence_reference"),
                "RECONCILIATION_STATUS": EXEC_REUSED,
                "REMAINING_LIMITATION": reused.get("limitation"),
            })
        else:
            row.update({
                "ACTUAL_BROKER_OUTCOME": None,
                "ACTUAL_BOUNDARY_OUTCOME": None,
                "ACTUAL_APPLICATION_ADMISSION": None,
                "ACTUAL_REJECTION_STAGE": None,
                "ACTUAL_REJECTION_REASON": None,
                "ACTUAL_EXECUTION_CONTROL_ID": None,
                "ACTUAL_EXECUTION_CANDIDATE": None,
                "ACTUAL_EVIDENCE_REFERENCE": None,
                "RECONCILIATION_STATUS": EXEC_NOT_RUN,
                "REMAINING_LIMITATION": "no execution attributed to this candidate",
            })
        rows.append(row)
    return rows


def check_complete(rows: list[dict[str, Any]], f01: F01Authorities) -> dict[str, Any]:
    expected = {v.vector_id for v in f01.v3_vectors()}
    actual = [r["VECTOR_ID"] for r in rows]
    duplicated = sorted({v for v in actual if actual.count(v) > 1})
    missing = sorted(expected - set(actual))
    unexpected = sorted(set(actual) - expected)
    return {
        "expected_rows": len(expected),
        "actual_rows": len(rows),
        "duplicate_ids": duplicated,
        "missing_ids": missing,
        "unexpected_ids": unexpected,
        "complete_distinct_inventory": not (duplicated or missing or unexpected),
    }


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def count(key, value):
        return sum(1 for r in rows if r[key] == value)

    return {
        "rows": len(rows),
        "classification": {
            POSITIVE_APPLICABLE: count("POSITIVE_SELECTED_ROUTE_APPLICABILITY", True),
            NEGATIVE_CAPABILITY_PROBE: sum(
                1 for r in rows if r["CANONICAL_STREAM"] == "image_upload"),
            STRUCTURAL_INGRESS: count("STRUCTURAL_INGRESS_CLASSIFICATION", STRUCTURAL_INGRESS),
            BROKER_AUTHORIZATION_DENIED: count("BROKER_AUTHORIZATION_CLASSIFICATION",
                                               BROKER_AUTHORIZATION_DENIED),
            GENUINELY_NONAPPLICABLE: count("GENUINE_TRANSPORT_NONAPPLICABILITY", True),
        },
        "reconciliation_status": {
            EXEC_CORRECTIVE: count("RECONCILIATION_STATUS", EXEC_CORRECTIVE),
            EXEC_REUSED: count("RECONCILIATION_STATUS", EXEC_REUSED),
            EXEC_NOT_RUN: count("RECONCILIATION_STATUS", EXEC_NOT_RUN),
        },
        "unverified_applicable_cases": [r["VECTOR_ID"] for r in rows
                                        if r["RECONCILIATION_STATUS"] == EXEC_NOT_RUN
                                        and r["POSITIVE_SELECTED_ROUTE_APPLICABILITY"]],
        "temporal": {
            "carries_timestamp": count("TEMPORAL_POLICY_APPLICABILITY",
                                       "TIMESTAMP_CARRIED_NO_FRESHNESS_AUTHORITY"),
        },
        "camera_https_caveat": (
            "image_upload canonical transport is camera HTTPS. Its presence in this matrix is an "
            "adverse MQTT capability probe and does not establish valid MQTT camera upload."),
    }


def dumps(payload: Any) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
