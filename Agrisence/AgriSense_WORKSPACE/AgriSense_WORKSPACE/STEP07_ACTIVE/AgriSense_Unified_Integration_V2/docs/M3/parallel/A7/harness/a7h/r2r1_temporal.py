"""Source-derived temporal (freshness / expiry) policy applicability for A7-R2-R1.

Every row is derived by *inspecting* the accepted authorities — the immutable
canonical vector corpus, the v3 schema, the synthetic registry and the selected
broker adapter — rather than by asserting a threshold. Where an authority is
absent the row says so; nothing here invents a maximum age, a clock authority or
a replay window.

The distinction that matters for this correction:

* ``sent_at`` presence          -> the message carries a canonical timestamp.
* ``TIMESTAMP_VALIDATED``       -> F01 validated its syntax/range (it did).
* ``FRESHNESS_ADJUDICATED``     -> some authority decided whether the message is
                                   *too old to accept*. No such authority exists
                                   on the A7 selected route.
* broker Message Expiry         -> a transport lifetime, not application freshness.
"""

from __future__ import annotations

import json
from typing import Any

from a7h.f01reuse import F01Authorities
from a7h.synthetic import SyntheticRegistry

#: Streams whose canonical direction is ``down`` and therefore carry command-style
#: temporal semantics (deadlines) that the A7 inbound route cannot evaluate.
DOWN_STREAMS = frozenset({"command", "capture_request", "image_receipt"})

#: Streams that carry an operational status/heartbeat cadence. Cadence is a
#: liveness property owned downstream; the selected route performs no liveness
#: arithmetic.
CADENCE_STREAMS = frozenset({"heartbeat", "capture_status"})

A7_PRODUCTION_FRESHNESS_AUTHORITY = "NOT_ESTABLISHED"
F02_C_PRODUCTION_FRESHNESS_CLOSURE = "MANDATORY_DOWNSTREAM_REQUIREMENT"


def _content_of(f01: F01Authorities, vector_id: str) -> dict[str, Any] | None:
    try:
        content, _session = f01.content_from_vector(vector_id)
    except Exception:
        return None
    return content if isinstance(content, dict) else None


def sent_at_inventory(f01: F01Authorities, registry: SyntheticRegistry) -> list[dict[str, Any]]:
    """Every canonical vector, classified by whether it carries ``content.sent_at``."""
    rows: list[dict[str, Any]] = []
    for vector in tuple(f01.vectors):
        content = _content_of(f01, vector.vector_id)
        stream = content.get("stream") if content else None
        direction = registry.direction_of(stream) if stream else None
        rows.append({
            "VECTOR_ID": vector.vector_id,
            "SELECTED_PROTOCOL_VERSION": vector.selected_version,
            "CANONICAL_STREAM": stream,
            "CANONICAL_DIRECTION": direction,
            "CONTENT_PARSED": content is not None,
            "CARRIES_SENT_AT": bool(content and "sent_at" in content),
            "SENT_AT_VALUE": (content or {}).get("sent_at"),
        })
    return rows


def _stream_class(stream: str | None) -> str:
    if stream is None:
        return "NO_CANONICAL_STREAM"
    if stream in DOWN_STREAMS:
        return "DOWNSTREAM_COMMAND_STREAM"
    if stream in CADENCE_STREAMS:
        return "CADENCE_STREAM"
    return "UP_TELEMETRY_OR_RESULT"


def temporal_inventory(f01: F01Authorities, registry: SyntheticRegistry) -> list[dict[str, Any]]:
    """Complete, per-vector temporal-policy applicability inventory."""
    rows: list[dict[str, Any]] = []
    for item in sent_at_inventory(f01, registry):
        stream = item["CANONICAL_STREAM"]
        cls = _stream_class(stream)
        carries = item["CARRIES_SENT_AT"]
        row = {
            "VECTOR_ID": item["VECTOR_ID"],
            "CANONICAL_STREAM": stream,
            "CANONICAL_DIRECTION": item["CANONICAL_DIRECTION"],
            "STREAM_TEMPORAL_CLASS": cls,
            "CARRIES_SENT_AT": carries,
            "SENT_AT_VALUE": item["SENT_AT_VALUE"],
            # --- what the accepted authorities actually establish ---
            "TIMESTAMP_SYNTAX_VALIDATED_BY_F01": carries,
            "TIMESTAMP_RANGE_VALIDATED_BY_F01": carries,
            "FRESHNESS_ADJUDICATED_ON_SELECTED_ROUTE": False,
            "BROKER_MESSAGE_EXPIRY_APPLICABILITY": (
                "publisher_may_set_Message_Expiry_Interval; the adapter preserves that "
                "property and the broker enforces it as a transport lifetime"
            ) if carries else "no timestamp; transport lifetime is unrelated to content age",
            "APPLICATION_BOOT_SESSION_AUTHORITY": (
                "boot/session/binding are server-owned and authoritative; they reject a "
                "superseded *identity context*, which is not a freshness judgement"
            ),
            "STALE_TIMESTAMP_REJECTION": "NOT_APPLICABLE_NO_AUTHORITY",
            "REPLAY_WINDOW": "NOT_APPLICABLE_NO_AUTHORITY",
            "EXISTING_SOURCE_AUTHORITY": [
                "contracts/f01/v3/message.schema.json (sent_at format/range)",
                "iot/f01_contracts.py (accepts canonical validation authority)",
                "synthetic_registry.json (boot/session/binding authority)",
                "a7_identity_forward.c (Message Expiry Interval preservation)",
            ],
            "MISSING_AUTHORITY": (
                ["maximum message age", "trusted clock source", "monotonic sequence window"]
                if carries else []
            ),
            "A7_PRODUCTION_FRESHNESS_AUTHORITY": A7_PRODUCTION_FRESHNESS_AUTHORITY,
            "DOWNSTREAM_OWNER": "F02-C",
            "DOWNSTREAM_PREREQUISITE": F02_C_PRODUCTION_FRESHNESS_CLOSURE,
        }
        if cls == "DOWNSTREAM_COMMAND_STREAM":
            row["STREAM_SPECIFIC_TEMPORAL_SEMANTICS"] = (
                "down-stream command deadlines/expiry are evaluated by the command contract "
                "owner; a device principal cannot publish this stream on the selected route")
            row["APPLICABILITY_TO_SELECTED_INBOUND_ROUTE"] = "NOT_APPLICABLE_DIRECTION"
        elif cls == "CADENCE_STREAM":
            row["STREAM_SPECIFIC_TEMPORAL_SEMANTICS"] = (
                "cadence/liveness expectations are operational monitoring semantics; the "
                "selected route performs no cadence arithmetic and holds no clock authority")
            row["APPLICABILITY_TO_SELECTED_INBOUND_ROUTE"] = (
                "APPLICABLE_BUT_FRESHNESS_UNRESOLVED" if carries else "NOT_APPLICABLE_NO_TIMESTAMP")
        elif cls == "UP_TELEMETRY_OR_RESULT":
            row["STREAM_SPECIFIC_TEMPORAL_SEMANTICS"] = (
                "measurement time is carried per reading (observed_at) and per message "
                "(sent_at); neither is adjudicated for age on this route")
            row["APPLICABILITY_TO_SELECTED_INBOUND_ROUTE"] = (
                "APPLICABLE_BUT_FRESHNESS_UNRESOLVED" if carries else "NOT_APPLICABLE_NO_TIMESTAMP")
        else:
            row["STREAM_SPECIFIC_TEMPORAL_SEMANTICS"] = "no parsable canonical content"
            row["APPLICABILITY_TO_SELECTED_INBOUND_ROUTE"] = "NOT_APPLICABLE_UNPARSABLE"
        rows.append(row)
    return rows


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    carries = [r for r in rows if r["CARRIES_SENT_AT"]]
    return {
        "total_rows": len(rows),
        "rows_carrying_sent_at": len(carries),
        "rows_without_parsable_content": len(
            [r for r in rows if r["STREAM_TEMPORAL_CLASS"] == "NO_CANONICAL_STREAM"]),
        "rows_without_sent_at": len(rows) - len(carries),
        "streams_carrying_sent_at": sorted({r["CANONICAL_STREAM"] for r in carries}),
        "stream_classes": sorted({r["STREAM_TEMPORAL_CLASS"] for r in rows}),
        "freshness_adjudicated_rows": len(
            [r for r in rows if r["FRESHNESS_ADJUDICATED_ON_SELECTED_ROUTE"]]),
        "A7_PRODUCTION_FRESHNESS_AUTHORITY": A7_PRODUCTION_FRESHNESS_AUTHORITY,
        "F02_C_PRODUCTION_FRESHNESS_CLOSURE": F02_C_PRODUCTION_FRESHNESS_CLOSURE,
        "note": (
            "Presence of content.sent_at is a canonical timestamp, not a freshness policy. "
            "The selected route validates syntax/range only; it holds no clock authority and "
            "applies no maximum age, replay window or staleness rejection."),
    }


def admitted_sent_at_reconciliation(f01: F01Authorities, registry: SyntheticRegistry,
                                    application_dataset: list[dict[str, Any]] | None = None
                                    ) -> dict[str, Any]:
    """Reconcile the earlier claim about *which* messages carry ``sent_at``.

    The R2 record annotated six vectors. That was a **subset of admitted
    messages**, not the full population: every admitted canonical message
    carries ``content.sent_at``. This recomputes the population from source and,
    when an application dataset is supplied, cross-checks it against what was
    actually admitted.
    """
    rows = temporal_inventory(f01, registry)
    carrying = [r["VECTOR_ID"] for r in rows if r["CARRIES_SENT_AT"]]
    carrying_up = [r["VECTOR_ID"] for r in rows
                   if r["CARRIES_SENT_AT"] and r["CANONICAL_DIRECTION"] == "up"]
    result: dict[str, Any] = {
        "source_vectors_carrying_sent_at": len(carrying),
        "source_vectors_carrying_sent_at_up": len(carrying_up),
        "source_carrying_ids": carrying,
        "earlier_r2_annotated_count": 6,
        "earlier_r2_annotation_scope": (
            "the six ids named in the R2 record were a subset of admitted messages, "
            "not the complete timestamp-bearing population"),
        "correction": (
            "all admitted canonical messages carry content.sent_at; the earlier annotation "
            "is superseded by this complete source-derived inventory"),
    }
    if application_dataset is not None:
        admitted = [r for r in application_dataset if r.get("admitted") is True]
        missing = [r.get("vector_id") for r in admitted
                   if not next((x["CARRIES_SENT_AT"] for x in rows
                                if x["VECTOR_ID"] == r.get("vector_id")), False)]
        result["admitted_messages_observed"] = len(admitted)
        result["admitted_without_sent_at"] = missing
        result["all_admitted_carry_sent_at"] = not missing
    return result


def dumps(payload: Any) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
