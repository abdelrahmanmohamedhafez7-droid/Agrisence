"""R2 source-derived route applicability for the accepted canonical corpus.

This module does not re-implement F01 and does not invent policy. It *derives*
what the selected route (server-authenticated TLS + password principal, inbound
device publish -> broker adapter envelope -> trusted boundary) should do with
each immutable canonical vector, using only:

  * the accepted canonical validator / schema direction map (``f01reuse``),
  * the accepted vector corpus (original wire bytes, untouched), and
  * the synthetic server-owned registry state (``synthetic``).

Every prediction names the stage that should reject the message, so a live
control can compare an actual observation with the derived expectation and
report a genuine discrepancy instead of a manufactured pass.

Stage order mirrors ``trusted_context.TrustedContextEvaluator`` exactly. The
matrix distinguishes:

  F01_VALIDATION                  canonical structural/contract validation
  BROKER_AUTHENTICATION           password-authenticated MQTT principal
  BROKER_AUTHORIZATION            ACL write permission for the source topic
  TRUSTED_BOUNDARY_ADMISSION      server-owned bindings and capabilities
  APPLICATION_POLICY              synthetic admission outcome
  NONAPPLICABLE_TRANSPORT         route cannot carry this class at all

Nothing here is an authoritative registry, ledger or gateway.
"""

from __future__ import annotations

import base64
import json
from typing import Any

from .f01reuse import F01Authorities
from .synthetic import SyntheticRegistry

STAGE_F01 = "F01_VALIDATION"
STAGE_AUTHN = "BROKER_AUTHENTICATION"
STAGE_AUTHZ = "BROKER_AUTHORIZATION"
STAGE_BOUNDARY = "TRUSTED_BOUNDARY_ADMISSION"
STAGE_APPLICATION = "APPLICATION_POLICY"
STAGE_NONAPPLICABLE = "NONAPPLICABLE_TRANSPORT"

# Boundary stages reported by the accepted evaluator.
B_ENVELOPE = "trusted_context.envelope_structure"
B_PRINCIPAL = "trusted_context.principal_present"
B_MAPPING = "trusted_context.principal_mapping"
B_LIFECYCLE = "trusted_context.credential_lifecycle"
B_TOPIC = "trusted_context.source_topic_binding"
B_PARSE = "trusted_context.raw_json_parse"
B_F01 = "trusted_context.f01_validation"
B_IDENTITY = "trusted_context.identity_claim"
B_SESSION = "trusted_context.session_binding"
B_BOOT = "trusted_context.boot_binding"
B_REVISION = "trusted_context.binding_revision"
B_STREAM = "trusted_context.stream_capability"
B_CHANNEL = "trusted_context.channel_capability"
B_RESOURCE = "trusted_context.resource_capability"
B_TRANSPORT = "trusted_context.transport_policy"
B_ACCEPTED = "trusted_context.accepted"

# A retained upstream message has no accepted source authority: the accepted F01
# contracts and v3 schema define no retain semantics for up streams, and the
# synthetic registry defines no retained class. The selected route therefore
# treats a retained inbound device message as a transport policy violation and
# never as a freshness decision. R2-T01 records this as a synthetic decision
# point requiring Central confirmation, not as a production threshold.
B_TRANSPORT_RETAIN = "trusted_context.transport_policy_retain"

NO_FRESHNESS_AUTHORITY = (
    "UNRESOLVED_POLICY_REQUIREMENT: the accepted F01 contracts, v3 schema and "
    "synthetic registry define no message-freshness or maximum-age rule for "
    "sent_at, so no staleness threshold is applied and none is invented. "
    "Authority: F02-C (freshness and recovery). Affected stream: every up "
    "stream carrying sent_at. Requires a Central decision before any "
    "staleness rejection can be claimed."
)


def _content(vector) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """Return (content, wrapper_session_id, parse_error) for an original vector."""
    try:
        wrapper = json.loads(vector.wire_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, None, f"not UTF-8 JSON: {exc}"
    if not isinstance(wrapper, dict):
        return None, None, "wrapper is not a JSON object"
    content = wrapper.get("content")
    if not isinstance(content, dict):
        return None, None, "wrapper has no content object"
    return content, wrapper.get("session_id"), None


def _broker_authorized(node, stream: str, registry: SyntheticRegistry) -> bool:
    """ACL write permission as rendered by ``infra.build_acl_text``."""
    return stream in registry.up_streams(node) or stream in node.acl_extra_write_streams


def predict_vector(vector, f01: F01Authorities, registry: SyntheticRegistry) -> dict[str, Any]:
    """Derive the expected outcome of every stage for one canonical vector."""
    raw = vector.wire_bytes
    row: dict[str, Any] = {
        "VECTOR_ID": vector.vector_id,
        "IMMUTABLE_SOURCE_IDENTITY": f"{f01.vectors_path.name}:{vector.vector_id}@"
        f"{f01.PROTOCOL_VERSION_V3}",
        "ORIGINAL_WIRE_SHA256": __import__("hashlib").sha256(raw).hexdigest(),
        "ORIGINAL_WIRE_LENGTH": len(raw),
        "SELECTED_PROTOCOL_VERSION": vector.selected_version,
        "EXPECTED_F01_OUTCOME": vector.expected_outcome,
        "REQUIRED_EXECUTABLE_CONTROL": "A7-R2-B",
        "ACTUAL_EXECUTION_CONTROL_ID": None,
        "PRESERVED_BOUNDED_EVIDENCE_REFERENCE": "development/r2_end_to_end_residual_policy/",
        "ACTUAL_OBSERVED_OUTCOME": None,
        "RECONCILIATION_STATUS": "PREDICTED_ONLY",
    }
    content, session_id, parse_error = _content(vector)
    if parse_error is not None:
        row.update({"DERIVED_F01_OUTCOME": "reject", "DERIVED_F01_REASON": parse_error,
            "CANONICAL_DIRECTION": None, "CANONICAL_STREAM": None,
            "REQUIRED_TRANSPORT_ROUTE": "none",
            "SELECTED_MQTT_APPLICABILITY": "NOT_APPLICABLE",
            "NONAPPLICABILITY_REASON": f"structural: {parse_error}",
            "REQUIRED_TENANT_OR_FARM_CONTEXT": None,
            "REQUIRED_NODE_OR_DEVICE_CONTEXT": None,
            "REQUIRED_BOOT_CONTEXT": None, "REQUIRED_SESSION_CONTEXT": None,
            "REQUIRED_BINDING_CONTEXT": None, "EXPECTED_TOPIC": None,
            "EXPECTED_SYNTHETIC_PRINCIPAL": None,
            "EXPECTED_BROKER_AUTHENTICATION_OUTCOME": "not_reached",
            "EXPECTED_BROKER_AUTHORIZATION_OUTCOME": "not_reached",
            "EXPECTED_TRUSTED_BOUNDARY_OUTCOME": B_PARSE,
            "EXPECTED_APPLICATION_POLICY_OUTCOME": "reject",
        })
        return row

    kind = content.get("kind")
    direction = content.get("direction")
    stream = content.get("stream")
    node_id = content.get("node_id")
    node = registry.node(node_id) if isinstance(node_id, str) else None
    contract_direction = f01.directions.get(kind) if isinstance(kind, str) else None
    row.update({
        "CANONICAL_DIRECTION": direction,
        "CANONICAL_STREAM": stream,
        "REQUIRED_TRANSPORT_ROUTE": "inbound device publish -> a7/trusted envelope -> boundary",
        "REQUIRED_TENANT_OR_FARM_CONTEXT": None if node is None else node.tenant_id,
        "REQUIRED_NODE_OR_DEVICE_CONTEXT": node_id,
        "REQUIRED_BOOT_CONTEXT": content.get("boot_id"),
        "REQUIRED_SESSION_CONTEXT": session_id,
        "REQUIRED_BINDING_CONTEXT": content.get("binding_revision"),
        "EXPECTED_SYNTHETIC_PRINCIPAL": None if node is None else node.principal,
    })

    # --- canonical F01 outcome (source: accepted validator) ----------------
    try:
        deployment = f01.Deployment(content.get("mode"), content.get("environment"))
        f01.validate_message(raw, expected_deployment=deployment,
                             expected_protocol_version=f01.PROTOCOL_VERSION_V3)
        f01_outcome = "accept"
        f01_reason = None
    except Exception as exc:  # ContractRejected and any structural failure
        f01_outcome = "reject"
        f01_reason = str(exc)
    row["DERIVED_F01_OUTCOME"] = f01_outcome
    row["DERIVED_F01_REASON"] = f01_reason

    if node is None:
        row.update({
            "DERIVED_F01_OUTCOME": f01_outcome, "DERIVED_F01_REASON": f01_reason,
            "SELECTED_MQTT_APPLICABILITY": "NOT_APPLICABLE",
            "NONAPPLICABILITY_REASON": "payload names no node in the synthetic registry",
            "EXPECTED_TOPIC": None,
            "EXPECTED_BROKER_AUTHENTICATION_OUTCOME": "not_reached",
            "EXPECTED_BROKER_AUTHORIZATION_OUTCOME": "not_reached",
            "EXPECTED_TRUSTED_BOUNDARY_OUTCOME": B_MAPPING,
            "EXPECTED_APPLICATION_POLICY_OUTCOME": "reject",
        })
        return row

    topic = registry.topic_for(node, stream) if isinstance(stream, str) else None
    row["EXPECTED_TOPIC"] = topic
    row["EXPECTED_BROKER_AUTHENTICATION_OUTCOME"] = "authenticated"

    authorized = isinstance(stream, str) and _broker_authorized(node, stream, registry)
    row["EXPECTED_BROKER_AUTHORIZATION_OUTCOME"] = "authorized" if authorized else "denied_acl"

    if not authorized:
        row.update({
            "SELECTED_MQTT_APPLICABILITY": "NONAPPLICABLE_TRANSPORT",
            "NONAPPLICABILITY_REASON": (
                "server-owned ACL grants this principal write permission only for its own "
                f"up streams {list(registry.up_streams(node))}; stream {stream!r} is "
                f"{contract_direction!r} and is not writable by a device principal"),
            "EXPECTED_TRUSTED_BOUNDARY_OUTCOME": "not_reached_acl_denied",
            "EXPECTED_APPLICATION_POLICY_OUTCOME": "reject",
            "REQUIRED_EXECUTABLE_CONTROL": "A7-R2-E(acl) / A7-R2-D",
        })
        return row

    # --- trusted boundary stages (source: accepted evaluator order) --------
    if f01_outcome == "reject":
        row.update({
            "SELECTED_MQTT_APPLICABILITY": "APPLICABLE_SELECTED_ROUTE",
            "NONAPPLICABILITY_REASON": None,
            "EXPECTED_TRUSTED_BOUNDARY_OUTCOME": B_F01,
            "EXPECTED_BOUNDARY_REASON": f01_reason,
            "EXPECTED_APPLICATION_POLICY_OUTCOME": "reject",
        })
        return row

    stage, reason = B_ACCEPTED, None
    if content.get("node_id") != node.node_id:
        stage, reason = B_IDENTITY, "payload node claim differs from authenticated principal"
    elif session_id != node.session_id:
        stage, reason = B_SESSION, f"payload session {session_id!r} is not active {node.session_id!r}"
    elif content.get("boot_id") != node.boot_id:
        stage, reason = B_BOOT, f"payload boot {content.get('boot_id')!r} is not active {node.boot_id!r}"
    elif content.get("binding_revision") != node.binding_revision:
        stage, reason = B_REVISION, (
            f"payload binding_revision {content.get('binding_revision')} is not active "
            f"{node.binding_revision}")
    elif contract_direction != "up":
        stage, reason = B_STREAM, f"stream {stream!r} is direction {contract_direction!r}"
    elif not node.has_stream(stream):
        stage, reason = B_STREAM, f"node {node.node_id} is not bound to stream {stream!r}"
    else:
        body = content.get("body") or {}
        if stream == "telemetry":
            channels = [r.get("channel_id") for r in body.get("readings", [])
                        if isinstance(r, dict)]
            unauthorized = [c for c in channels if not node.has_channel(c)]
            if unauthorized:
                stage, reason = B_CHANNEL, f"channels {unauthorized} are not bound to this node"
        resource_type = body.get("resource_type")
        resource_key = body.get("resource_key")
        if stage == B_ACCEPTED and isinstance(resource_type, str) and isinstance(resource_key, str):
            if not node.has_resource(resource_type, resource_key):
                stage, reason = B_RESOURCE, (
                    f"no {resource_type} grant for {resource_key!r} on {node.node_id}")
        if stage == B_ACCEPTED and stream == "image_upload":
            stage, reason = B_TRANSPORT, (
                "image_upload is refused on MQTT; the accepted camera boundary is HTTPS")

    row.update({
        "SELECTED_MQTT_APPLICABILITY": "APPLICABLE_SELECTED_ROUTE",
        "NONAPPLICABILITY_REASON": None,
        "EXPECTED_TRUSTED_BOUNDARY_OUTCOME": stage,
        "EXPECTED_BOUNDARY_REASON": reason,
        "EXPECTED_APPLICATION_POLICY_OUTCOME": "admit" if stage == B_ACCEPTED else "reject",
    })
    if stage == B_ACCEPTED and stream in ("telemetry", "heartbeat"):
        row["FRESHNESS_AUTHORITY"] = NO_FRESHNESS_AUTHORITY
    return row


def applicability_matrix(f01: F01Authorities, registry: SyntheticRegistry) -> list[dict[str, Any]]:
    return [predict_vector(v, f01, registry) for v in f01.vectors]


def v3_matrix(f01: F01Authorities, registry: SyntheticRegistry) -> list[dict[str, Any]]:
    return [predict_vector(v, f01, registry) for v in f01.v3_vectors()]


def coverage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Independent coverage reconciliation over predicted rows."""
    v3 = [r for r in rows if r["SELECTED_PROTOCOL_VERSION"] == f"f01-msg/3.0"]
    applicable = [r for r in v3 if r["SELECTED_MQTT_APPLICABILITY"] == "APPLICABLE_SELECTED_ROUTE"]
    nonapplicable = [r for r in v3 if r["SELECTED_MQTT_APPLICABILITY"] != "APPLICABLE_SELECTED_ROUTE"]
    return {
        "total_canonical_vectors": len(rows),
        "v3_vectors": len(v3),
        "v3_accept_expected": sum(1 for r in v3 if r["EXPECTED_F01_OUTCOME"] == "accept"),
        "v3_reject_expected": sum(1 for r in v3 if r["EXPECTED_F01_OUTCOME"] == "reject"),
        "applicable_selected_route": len(applicable),
        "nonapplicable_route": len(nonapplicable),
        "nonapplicable_ids": [r["VECTOR_ID"] for r in nonapplicable],
        "applicable_admitted": sum(1 for r in applicable
                                   if r["EXPECTED_APPLICATION_POLICY_OUTCOME"] == "admit"),
        "applicable_rejected_by_later_policy": sum(
            1 for r in applicable if r["EXPECTED_APPLICATION_POLICY_OUTCOME"] == "reject"),
        "applicable_by_boundary_stage": {
            stage: sum(1 for r in applicable if r["EXPECTED_TRUSTED_BOUNDARY_OUTCOME"] == stage)
            for stage in sorted({r["EXPECTED_TRUSTED_BOUNDARY_OUTCOME"] for r in applicable})
        },
        "unresolved_freshness_vectors": [r["VECTOR_ID"] for r in applicable
                                         if r.get("FRESHNESS_AUTHORITY")],
        "derived_controls": "A7-R2-C/D/E/F (generated policy controls, not canonical vectors)",
    }
