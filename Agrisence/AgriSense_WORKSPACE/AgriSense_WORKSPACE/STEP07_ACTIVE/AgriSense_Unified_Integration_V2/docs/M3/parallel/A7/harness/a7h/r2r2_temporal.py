"""A7-CP01-R2-R2 — corrected temporal applicability with attributable validation outcomes.

Replaces the previous representation, which set

    TIMESTAMP_SYNTAX_VALIDATED_BY_F01 = carries
    TIMESTAMP_RANGE_VALIDATED_BY_F01  = carries

i.e. it inferred *successful timestamp validation* from *timestamp presence*. That is wrong in both
directions:

* ``utc_overflow`` carries a canonical-looking ``sent_at`` but is **rejected**, and the rejection is
  produced by the timestamp range check itself (the value is aware but UTC-unrepresentable).
* A rejected message may carry a perfectly valid timestamp and fail an unrelated field, so an
  overall rejection proves nothing about the timestamp.

This module therefore separates:

    TIMESTAMP_PRESENT                  a ``sent_at`` key exists in canonical content
    TIMESTAMP_VALIDATION_APPLICABLE    F01 has a timestamp rule for this vector at all
    ACTUAL_VALIDATION_INVOKED          the accepted validator was actually run on the wire bytes
    ACTUAL_F01_OUTCOME                 accept / reject, as the accepted validator returns
    TIMESTAMP_SYNTAX_VALIDITY          VALID / INVALID / NOT_ESTABLISHED / NOT_APPLICABLE
    TIMESTAMP_RANGE_VALIDITY           VALID / INVALID / NOT_ESTABLISHED / NOT_APPLICABLE
    APPLICATION_FRESHNESS_ADJUDICATED  always False on the A7 selected route (no clock authority)

Syntax and range validity are established by invoking the **existing** accepted validator on the
immutable wire bytes and reading its own rejection reason. The canonical verifier is not recreated,
and canonical semantics are not altered.

Nothing here invents a maximum age, a replay window or a clock-trust authority.
"""

from __future__ import annotations

from typing import Any

from a7h.f01reuse import F01Authorities
from a7h.synthetic import SyntheticRegistry

A7_PRODUCTION_FRESHNESS_AUTHORITY = "NOT_ESTABLISHED"
F02_C_PRODUCTION_FRESHNESS_CLOSURE = "MANDATORY_DOWNSTREAM_REQUIREMENT"

#: Rejection reasons emitted by the accepted validator's ``_timestamp`` helper. These are the
#: *only* strings that justify attributing a rejection to the timestamp rule.
TIMESTAMP_SYNTAX_REASONS = (
    "timestamp with explicit offset required",
)
TIMESTAMP_RANGE_REASONS = (
    "unknown timezone offset",
    "invalid or UTC-unrepresentable timestamp",
)

VALID = "VALID"
INVALID = "INVALID"
NOT_ESTABLISHED = "NOT_ESTABLISHED"
NOT_APPLICABLE = "NOT_APPLICABLE"
NOT_REACHED = "NOT_REACHED"

#: Per-stream temporal authority, derived from the accepted schema's kind/direction map plus the
#: accepted registry binding model. Each entry names who actually owns temporal judgement.
_STREAM_TEMPORAL_AUTHORITY: dict[str, dict[str, str]] = {
    "telemetry": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": "body.readings[].observed_at, per-reading measurement time",
        "OPERATIONAL_SEMANTICS": "sampling cadence; monitoring, not authority",
        "APPLICATION_FRESHNESS_OWNER": "F02-C (production freshness closure, downstream)",
        "COMMAND_DEADLINE": NOT_APPLICABLE,
    },
    "heartbeat": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": NOT_APPLICABLE,
        "OPERATIONAL_SEMANTICS": "liveness cadence; the selected route performs no cadence arithmetic",
        "APPLICATION_FRESHNESS_OWNER": "F02-C (production freshness closure, downstream)",
        "COMMAND_DEADLINE": NOT_APPLICABLE,
    },
    "capture_status": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": NOT_APPLICABLE,
        "OPERATIONAL_SEMANTICS": "asynchronous capture progress cadence",
        "APPLICATION_FRESHNESS_OWNER": "camera capture authority (downstream)",
        "COMMAND_DEADLINE": NOT_APPLICABLE,
    },
    "ack": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": NOT_APPLICABLE,
        "OPERATIONAL_SEMANTICS": "acknowledgement correlation, not age",
        "APPLICATION_FRESHNESS_OWNER": "command owner (downstream)",
        "COMMAND_DEADLINE": NOT_APPLICABLE,
    },
    "result": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": NOT_APPLICABLE,
        "OPERATIONAL_SEMANTICS": "command outcome correlation",
        "APPLICATION_FRESHNESS_OWNER": "command owner (downstream)",
        "COMMAND_DEADLINE": NOT_APPLICABLE,
    },
    "operation_evidence": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": "evidence timestamp carried per record",
        "OPERATIONAL_SEMANTICS": "evidence integrity, not age",
        "APPLICATION_FRESHNESS_OWNER": "F02-C (production freshness closure, downstream)",
        "COMMAND_DEADLINE": NOT_APPLICABLE,
    },
    "command": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": NOT_APPLICABLE,
        "OPERATIONAL_SEMANTICS": "downstream command execution window",
        "APPLICATION_FRESHNESS_OWNER": "command contract owner (downstream)",
        "COMMAND_DEADLINE": "owned by the downstream command authority, not by the A7 inbound route",
    },
    "capture_request": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": NOT_APPLICABLE,
        "OPERATIONAL_SEMANTICS": "downstream capture request window",
        "APPLICATION_FRESHNESS_OWNER": "camera capture authority (downstream)",
        "COMMAND_DEADLINE": "owned by the downstream capture authority, not by the A7 inbound route",
    },
    "image_receipt": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": NOT_APPLICABLE,
        "OPERATIONAL_SEMANTICS": "downstream receipt correlation",
        "APPLICATION_FRESHNESS_OWNER": "camera upload authority (downstream)",
        # A receipt is the outcome of an upload, not a command with a lifetime. An earlier revision
        # said "owned by the downstream upload authority", which asserted that this record carries
        # command-deadline semantics at all. A receipt has no deadline to delegate: the deadline
        # belongs to the command or capture request that started the work, and a receipt arriving
        # late is a correlation fact, not an expired instruction.
        "COMMAND_DEADLINE": NOT_APPLICABLE,
    },
    "image_upload": {
        "CANONICAL_TIMESTAMP": "content.sent_at (syntax and range validated by F01)",
        "MEASUREMENT_TIME": NOT_APPLICABLE,
        "OPERATIONAL_SEMANTICS": (
            "canonical camera upload transport is HTTPS; MQTT observation is an adverse probe"),
        "APPLICATION_FRESHNESS_OWNER": "camera upload authority over HTTPS (downstream)",
        "COMMAND_DEADLINE": NOT_APPLICABLE,
    },
}


#: Which transport each canonical stream actually uses. Derived from the accepted schema's stream
#: set and the F02 gap statement, not assigned here: camera upload is HTTPS by contract, and the MQTT
#: observation of an ``image_upload`` message is an adverse probe of what must *not* become a route.
CANONICAL_TRANSPORT: dict[str, str] = {
    "telemetry": "MQTT_V3_OVER_TLS",
    "heartbeat": "MQTT_V3_OVER_TLS",
    "capture_status": "MQTT_V3_OVER_TLS",
    "ack": "MQTT_V3_OVER_TLS",
    "result": "MQTT_V3_OVER_TLS",
    "operation_evidence": "MQTT_V3_OVER_TLS",
    "command": "MQTT_V3_OVER_TLS",
    "capture_request": "MQTT_V3_OVER_TLS",
    "image_receipt": "MQTT_V3_OVER_TLS",
    # Canonical camera upload transport. Not a defect in the route: the route is HTTPS.
    "image_upload": "HTTPS",
}


_VALIDATOR = None


def _content_of(f01: F01Authorities, vector_id: str) -> dict[str, Any] | None:
    try:
        content, _session = f01.content_from_vector(vector_id)
    except Exception:
        return None
    return content if isinstance(content, dict) else None


def _validation(vector) -> tuple[str, str | None]:
    """Run the *accepted* validator on the immutable wire bytes; return (outcome, reason)."""
    if _VALIDATOR is None:
        return (NOT_ESTABLISHED, None)
    try:
        _VALIDATOR(vector)
        return ("accept", None)
    except Exception as exc:
        return ("reject", str(exc))


def attach_validator(f01: F01Authorities) -> None:
    """Bind the accepted validator closure (called by the inventory builder)."""

    global _VALIDATOR

    def _run(vector) -> None:
        content = _content_of(f01, vector.vector_id) or {}
        deployment = f01.Deployment(content.get("mode"), content.get("environment"))
        f01.validate_message(vector.wire_bytes, expected_deployment=deployment,
                             expected_protocol_version=f01.PROTOCOL_VERSION_V3)

    _VALIDATOR = _run


def _timestamp_verdict(reason: str | None, outcome: str, present: bool) -> tuple[str, str]:
    """Attribute ``sent_at`` validity from the validator's own rejection reason.

    Attribution is field-scoped: the validator prefixes its reasons with the offending field, so a
    rejection is only attributed to ``sent_at`` when the reason begins with ``sent_at:``. A message
    that fails on an unrelated field (for example ``evidence_timestamp``, or ``byte_length``) says
    nothing about whether *its* ``sent_at`` is valid.
    """
    if not present:
        return (NOT_APPLICABLE, "vector carries no canonical sent_at")
    if outcome == "accept":
        return (VALID, "accepted validator returned accept, which requires a valid sent_at")
    reason = reason or ""
    if not reason.startswith("sent_at:"):
        return (NOT_ESTABLISHED,
                "message rejected on a different field, so this neither proves nor disproves "
                f"sent_at validity (validator said: {reason})")
    if any(s in reason for s in TIMESTAMP_SYNTAX_REASONS):
        return (INVALID, f"rejection attributed to the sent_at syntax rule: {reason}")
    if any(s in reason for s in TIMESTAMP_RANGE_REASONS):
        # A range rejection says the value lies outside the representable UTC range. It says nothing
        # about whether the text was well-formed, so reporting INVALID here would silently convert
        # one finding into another. The range verdict is produced separately from the same reason.
        return (NOT_ESTABLISHED,
                f"rejected by the sent_at range rule, which does not establish a syntax finding "
                f"({TIMESTAMP_SYNTAX_INVALIDITY}); validator said: {reason}")
    return (NOT_ESTABLISHED, f"sent_at rejected for an unattributed reason: {reason}")


#: The two qualifications this checkpoint must never lose. ``UTC_REPRESENTABLE_RANGE`` is INVALID
#: because aware timestamps exist that no UTC instant can represent; that is a statement about the
#: *range rule*, not about whether the text was well-formed. Reading a range rejection as proof of a
#: syntax error is exactly the inference being refused.
UTC_REPRESENTABLE_RANGE = "INVALID"
TIMESTAMP_SYNTAX_INVALIDITY = "NOT_ESTABLISHED_BY_RANGE_REJECTION_ALONE"


def _timestamp_range_verdict(reason: str | None, outcome: str,
                             present: bool) -> tuple[str, str]:
    """Range validity, kept separate from syntax validity.

    A rejection attributed to the range rule establishes that the value is outside the
    UTC-representable range. It does **not** establish that the syntax was invalid, so the syntax
    qualification is stated alongside it rather than being left to the reader.
    """
    reason = reason or ""
    if not present:
        return (NOT_APPLICABLE, "vector carries no canonical sent_at")
    if outcome == "accept":
        return (VALID, "accepted validator returned accept, which requires a valid sent_at")
    if any(s in reason for s in TIMESTAMP_SYNTAX_REASONS):
        # A syntax rejection does not establish a range finding either. The two rules are checked in
        # the order the reason names, so neither verdict ever inherits the other's evidence.
        return (NOT_ESTABLISHED,
                f"rejected by the sent_at syntax rule, which does not establish a range finding "
                f"({TIMESTAMP_SYNTAX_INVALIDITY}); validator said: {reason}")
    if any(s in reason for s in TIMESTAMP_RANGE_REASONS):
        return (UTC_REPRESENTABLE_RANGE,
                f"rejection attributed to the sent_at range rule: {reason}; a range rejection alone "
                f"does not establish a syntax error ({TIMESTAMP_SYNTAX_INVALIDITY})")
    return (NOT_ESTABLISHED, f"sent_at rejected for an unattributed reason: {reason}")


def _other_timestamp_fields(content: dict[str, Any] | None, reason: str | None) -> dict[str, str]:
    """Which field the accepted validator actually named in its rejection.

    This keeps an ``evidence_timestamp`` failure from being silently read as a ``sent_at`` failure
    (and vice versa), which is exactly the inference this checkpoint must not make.
    """
    out: dict[str, str] = {}
    field = (reason or "").split(":", 1)[0].strip() if reason else ""
    if field:
        out["REJECTED_FIELD"] = field
        out["REJECTED_FIELD_IS_SENT_AT"] = field == "sent_at"
    elif reason is None:
        out["REJECTED_FIELD"] = "NONE (accepted)"
    return out


def timestamp_inventory(f01: F01Authorities, registry: SyntheticRegistry) -> list[dict[str, Any]]:
    """All 54 canonical vectors, with attributable timestamp-validation outcomes."""
    attach_validator(f01)
    rows: list[dict[str, Any]] = []
    for vector in tuple(f01.vectors):
        content = _content_of(f01, vector.vector_id)
        stream = content.get("stream") if content else None
        present = bool(content and "sent_at" in content)
        outcome, reason = (NOT_REACHED, None) if content is None else _validation(vector)
        syntax, syntax_reason = _timestamp_verdict(reason, outcome, present)
        range_v, range_reason = _timestamp_range_verdict(reason, outcome, present)
        authority = _STREAM_TEMPORAL_AUTHORITY.get(stream, {})
        rows.append({
            "VECTOR_ID": vector.vector_id,
            "SELECTED_PROTOCOL_VERSION": vector.selected_version,
            "CANONICAL_STREAM": stream,
            "CANONICAL_DIRECTION": f01.directions.get(stream) if stream else None,
            "EXPECTED_F01_OUTCOME": vector.expected_outcome,

            "TIMESTAMP_PRESENT": present,
            "SENT_AT_VALUE": (content or {}).get("sent_at"),
            "TIMESTAMP_VALIDATION_APPLICABLE": present,
            "ACTUAL_VALIDATION_INVOKED": content is not None,
            "ACTUAL_F01_OUTCOME": outcome,
            "ACTUAL_F01_REASON": reason,
            "TIMESTAMP_SYNTAX_VALIDITY": syntax,
            "TIMESTAMP_SYNTAX_BASIS": syntax_reason,
            "TIMESTAMP_RANGE_VALIDITY": range_v,
            "TIMESTAMP_RANGE_BASIS": range_reason,
            # Stated on every row, not only on the rows where it happens to matter, so a summary
            # cannot be assembled from rows that quietly lack the qualification.
            "UTC_REPRESENTABLE_RANGE": UTC_REPRESENTABLE_RANGE,
            "TIMESTAMP_SYNTAX_INVALIDITY": TIMESTAMP_SYNTAX_INVALIDITY,
            "RANGE_REJECTION_IS_A_SYNTAX_FINDING": False,
            "APPLICATION_FRESHNESS_ADJUDICATED": False,
            "OTHER_TIMESTAMP_FIELDS": _other_timestamp_fields(content, reason),

            "BROKER_MESSAGE_EXPIRY_APPLICABILITY": (
                "publisher may set Message Expiry Interval; the adapter preserves it and the broker "
                "enforces it as a transport lifetime unrelated to content age"
                if present else "no timestamp; transport lifetime is unrelated to content age"),
            "CANONICAL_TIMESTAMP_AUTHORITY": authority.get("CANONICAL_TIMESTAMP", NOT_APPLICABLE),
            "MEASUREMENT_TIME_AUTHORITY": authority.get("MEASUREMENT_TIME", NOT_APPLICABLE),
            "OPERATIONAL_SEMANTICS": authority.get("OPERATIONAL_SEMANTICS", NOT_APPLICABLE),
            "APPLICATION_FRESHNESS_OWNER": authority.get(
                "APPLICATION_FRESHNESS_OWNER", "F02-C (production freshness closure, downstream)"),
            "COMMAND_DEADLINE_AUTHORITY": authority.get("COMMAND_DEADLINE", NOT_APPLICABLE),
            "STALE_TIMESTAMP_REJECTION": "NOT_APPLICABLE_NO_AUTHORITY",
            "REPLAY_WINDOW": "NOT_APPLICABLE_NO_AUTHORITY",
            "A7_PRODUCTION_FRESHNESS_AUTHORITY": A7_PRODUCTION_FRESHNESS_AUTHORITY,
            "DOWNSTREAM_OWNER": "F02-C",
            "DOWNSTREAM_PREREQUISITE": F02_C_PRODUCTION_FRESHNESS_CLOSURE,
            # The question is only meaningful for a vector that is on the selected MQTT route. An
            # HTTPS camera-upload vector is not routed over MQTT at all, so asking whether it is a
            # valid *MQTT* route and answering "false" flagged five vectors - three of them accepted -
            # as invalid traffic. The two facts are now stated separately: which transport the stream
            # canonically uses, and whether an MQTT observation of it is a probe rather than a route.
            "CANONICAL_TRANSPORT": CANONICAL_TRANSPORT.get(stream or "", NOT_APPLICABLE),
            "IS_ON_SELECTED_MQTT_ROUTE": (CANONICAL_TRANSPORT.get(stream or "") == "MQTT_V3_OVER_TLS"
                                          if stream else NOT_APPLICABLE),
            "MQTT_OBSERVATION_IS_ADVERSE_PROBE": (
                CANONICAL_TRANSPORT.get(stream or "") == "HTTPS" if stream else NOT_APPLICABLE),
            # A vector with no canonical stream is not *on* a route at all; it failed before any
            # route question arises, and saying NOT_APPLICABLE here would let an unparseable vector
            # read as a route fact. The transport verdict is stated only where there is a transport.
            "CANONICAL_TRANSPORT_DECLARED": (
                stream in CANONICAL_TRANSPORT if stream else None),
            # Four different questions, answered separately and in this order:
            #   1. what transport does the stream canonically use?          CANONICAL_TRANSPORT
            #   2. which direction does the canonical contract give it?      CANONICAL_DIRECTION
            #   3. is this vector's observation on the route A7 selected?    SELECTED_INBOUND_ROUTE
            #   4. or is it an adverse probe of a route A7 did not select?   ADVERSE_PROBE
            # Collapsing (3) and (4) into one boolean is how an adverse probe of the HTTPS camera
            # upload came to be reported as invalid MQTT traffic: the probe was correctly not on the
            # MQTT route, and that was read as a defect in the traffic rather than as the test it is.
            "SELECTED_INBOUND_ROUTE": (
                ("MQTT_V3_OVER_TLS" if CANONICAL_TRANSPORT.get(stream or "") == "MQTT_V3_OVER_TLS"
                 else None) if stream else NOT_APPLICABLE),
            "ADVERSE_PROBE": (
                ("HTTPS_CAMERA_UPLOAD" if CANONICAL_TRANSPORT.get(stream or "") == "HTTPS"
                 else None) if stream else NOT_APPLICABLE),
            "ROUTE_CLASS": (
                "SELECTED_INBOUND_ROUTE"
                if CANONICAL_TRANSPORT.get(stream or "") == "MQTT_V3_OVER_TLS"
                else "ADVERSE_PROBE"
                if CANONICAL_TRANSPORT.get(stream or "") == "HTTPS"
                else NOT_APPLICABLE if stream else None),
        })
    return rows


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def count(key, value):
        return sum(1 for r in rows if r.get(key) == value)

    return {
        "total_rows": len(rows),
        "timestamp_present": count("TIMESTAMP_PRESENT", True),
        "timestamp_absent": count("TIMESTAMP_PRESENT", False),
        "timestamp_up_direction": sum(
            1 for r in rows if r["TIMESTAMP_PRESENT"] and r["CANONICAL_DIRECTION"] == "up"),
        "timestamp_down_direction": sum(
            1 for r in rows if r["TIMESTAMP_PRESENT"] and r["CANONICAL_DIRECTION"] == "down"),
        "unparseable_rows": count("ACTUAL_F01_OUTCOME", NOT_REACHED),
        "actual_validation_invoked": count("ACTUAL_VALIDATION_INVOKED", True),
        "actual_f01_accept": count("ACTUAL_F01_OUTCOME", "accept"),
        "actual_f01_reject": count("ACTUAL_F01_OUTCOME", "reject"),
        "timestamp_syntax_valid": count("TIMESTAMP_SYNTAX_VALIDITY", VALID),
        "timestamp_syntax_invalid": count("TIMESTAMP_SYNTAX_VALIDITY", INVALID),
        "timestamp_syntax_not_established": count("TIMESTAMP_SYNTAX_VALIDITY", NOT_ESTABLISHED),
        "timestamp_range_valid": count("TIMESTAMP_RANGE_VALIDITY", VALID),
        # The range verdict value is the qualified one, so the count is named for what it counts.
        "timestamp_range_utc_unrepresentable": count("TIMESTAMP_RANGE_VALIDITY",
                                                     UTC_REPRESENTABLE_RANGE),
        "timestamp_range_invalid": count("TIMESTAMP_RANGE_VALIDITY", UTC_REPRESENTABLE_RANGE),
        "timestamp_range_not_established": count("TIMESTAMP_RANGE_VALIDITY", NOT_ESTABLISHED),
        "UTC_REPRESENTABLE_RANGE": UTC_REPRESENTABLE_RANGE,
        "TIMESTAMP_SYNTAX_INVALIDITY": TIMESTAMP_SYNTAX_INVALIDITY,
        # A summary must not be readable as "N syntax errors". The range rule and the syntax rule are
        # different rules, and only the syntax count may be read as a syntax finding.
        "range_rejections_are_not_syntax_findings": True,
        "freshness_adjudicated_rows": count("APPLICATION_FRESHNESS_ADJUDICATED", True),
        "camera_https_rows": sum(1 for r in rows if r["CANONICAL_STREAM"] == "image_upload"),
        # Separated so neither count can be read as the other. ``camera_https_rows`` counts vectors
        # whose canonical stream is HTTPS-only; ``mqtt_route_rows`` counts vectors actually on the
        # selected MQTT route. They used to be one question with a boolean answer, and the answer
        # marked every HTTPS vector as an invalid route.
        "mqtt_route_rows": count("IS_ON_SELECTED_MQTT_ROUTE", True),
        "https_canonical_rows": count("CANONICAL_TRANSPORT", "HTTPS"),
        # The old predicate's key is no longer emitted, so this count is 0 by construction rather
        # than by measurement. It is kept to say what the previous revision produced, which was 5.
        "https_rows_misreported_as_invalid_mqtt_routes": sum(
            1 for r in rows
            if r["CANONICAL_TRANSPORT"] == "HTTPS"
            and r.get("CANONICAL_STREAM_IS_VALID_SELECTED_MQTT_ROUTE") is False),
        "https_rows_misreported_by_the_previous_revision": 5,
        "route_validity_is_judged_per_transport": True,
        "A7_PRODUCTION_FRESHNESS_AUTHORITY": A7_PRODUCTION_FRESHNESS_AUTHORITY,
        "F02_C_PRODUCTION_FRESHNESS_CLOSURE": F02_C_PRODUCTION_FRESHNESS_CLOSURE,
        "note": ("Timestamp presence is not timestamp validity, and timestamp validity is not "
                 "freshness. The selected route validates sent_at syntax and range and holds no "
                 "clock, age or replay authority."),
    }


def admitted_reconciliation(f01: F01Authorities, rows: list[dict[str, Any]],
                            previous_controls_path=None) -> dict[str, Any]:
    """Reconcile the 20 actually admitted observations against their recorded vector identities."""
    import json
    from pathlib import Path

    admitted: list[dict[str, Any]] = []
    if previous_controls_path is not None:
        path = Path(previous_controls_path)
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            controls = {c["control_id"]: c for c in payload.get("controls", [])}
            live = (controls.get("A7-R2-B:live") or {}).get("observed") or {}
            for case in live.get("cases") or []:
                obs = case.get("observed") or {}
                if obs.get("admitted") is True:
                    admitted.append({
                        "vector_id": case["vector_id"],
                        "candidate": "a5e26bbab77b85239baec0049af5759d0f5b05fa",
                        "raw_sha256": obs.get("raw_sha256"),
                        "raw_len": obs.get("raw_len"),
                        "decision_stage": obs.get("decision_stage"),
                    })
    by_id = {r["VECTOR_ID"]: r for r in rows}
    for entry in admitted:
        row = by_id.get(entry["vector_id"]) or {}
        entry["timestamp_present"] = row.get("TIMESTAMP_PRESENT")
        entry["timestamp_syntax_validity"] = row.get("TIMESTAMP_SYNTAX_VALIDITY")
        entry["timestamp_range_validity"] = row.get("TIMESTAMP_RANGE_VALIDITY")
        entry["source_derived_from_admission"] = "NOT_INFERRED_FROM_TIMESTAMP_PRESENCE"
    return {
        "previously_admitted_timestamp_bearing_observations": len(admitted),
        "admitted_vector_ids": [e["vector_id"] for e in admitted],
        "admitted_detail": admitted,
        "all_admitted_carry_sent_at": all(e.get("timestamp_present") for e in admitted) if admitted else None,
        "earlier_r2_annotated_count": 6,
        "earlier_r2_annotation_scope": (
            "the six ids named in the R2 record were a subset of admitted messages, not the "
            "complete timestamp-bearing population"),
        "attribution_note": ("admission is a recorded observation from the accepted R2 candidate; it "
                            "is never inferred from source timestamp presence"),
    }
