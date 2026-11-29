"""M3-E — Persistent software-only vent simulation lifecycle (CP-03B).

This module implements the durable simulated vent state and lifecycle service.
It is the persistent counterpart of the read-only vent decision controller
(services/vent_controller.py), built on the software-only simulation contract
foundation (services/vent_contracts.py).

Boundaries (CP-03A — do not widen in this milestone):
- Simulation is software-only. ``simulation`` and ``simulation_confirmed``
  are literal booleans and both must be True for every lifecycle mutation;
  they are explicit double opt-in, never coerced strings/ints.
- Identity is (farm, plot) ONLY — never crop/stage/environment/device labels.
  Crop/stage/environment context is persisted for evidence and eligibility
  validation only, never for identity.
- No physical window, actuator, GPIO/PWM/ESP32/MQTT/serial/Modbus control is
  performed under any circumstance. control_enabled/automatic control flags
  remain False everywhere.
- No public HTTP routes, no workflow integration, no manual override API,
  no complete hazard-dependent fault policy, no hardware communication.
- Lifecycle is serialized server-side through SQLite (BEGIN IMMEDIATE +
  WAL + busy_timeout + unique event identities + version checks) — never
  in-process locks alone.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from datetime import datetime, timedelta, timezone

from services.vent_controller import evaluate_vent_decision, READING_PROVENANCE_ALLOWED
from services.vent_contracts import (
    VentContractError,
    scope_of,
    vent_resource_key,
    validate_desired_state,
    validate_override_duration,
    validate_override_text,
    validate_reported_quality,
    validate_reported_state,
    validate_window,
    normalize_override_scope,
    VENT_OVERRIDE_OPERATOR_MAX_LEN,
    VENT_OVERRIDE_REASON_MAX_LEN,
)


def _trusted_farm_timezone(farm):
    """Resolve the trusted per-farm timezone from the trusted farm-location
    config (the same trusted configuration the weather resolver uses).

    Returns None when the farm has no trusted timezone configured; the caller
    then falls back to the server-local UTC convention (documented) rather
    than silently guessing.
    """
    if farm is None or not isinstance(farm, str) or not farm.strip():
        return None
    try:
        from services.weather_provider import load_farm_locations
        from services.persistence import GreenhouseStore
        loc_path = os.environ.get("AGRISENCE_FARM_LOCATIONS") or None
        entry = load_farm_locations(loc_path).get(farm.strip().lower())
    except Exception:
        return None
    if not isinstance(entry, dict):
        return None
    tz = entry.get("timezone")
    if not isinstance(tz, str) or not tz.strip():
        return None
    try:
        return GreenhouseStore._resolve_timezone(tz.strip(), "farm timezone")
    except ValueError:
        return None


def _local_daypart_dt(at, farm):
    """Server-authoritative, farm-timezone-aware local datetime for Rule 3
    day/night targets derived from a single consistent server time."""
    tz = _trusted_farm_timezone(farm)
    return at.astimezone(tz) if tz is not None else at


class VentSimulationError(ValueError):
    """Hard validation error for the vent simulation lifecycle."""
    pass


VENT_SIMULATION_SCHEMA_VERSION = 1

# Canonical lifecycle vocabulary for the software-only vent simulation.
# Forward-only progression; confirmation is terminal and may not be reopened.
VENT_COMMAND_STATUSES = (
    "awaiting_ack",
    "acknowledged",
    "moving",
    "result_pending",
    "confirmed",
    "expired",
    "failed",
    "cancelled",
)
NON_TERMINAL_STATES = ("awaiting_ack", "acknowledged", "moving", "result_pending")
TERMINAL_STATES = ("confirmed", "expired", "failed", "cancelled")

VENT_EVENT_TYPES = (
    "initialize",
    "create",
    "acknowledge",
    "movement_start",
    "result_pending",
    "confirm",
    "fail",
    "cancel",
    "expire",
)

# (status_before, event_type) -> status_after
TRANSITION_RULES = {
    ("awaiting_ack", "acknowledge"): "acknowledged",
    ("acknowledged", "movement_start"): "moving",
    ("moving", "result_pending"): "result_pending",
    ("result_pending", "confirm"): "confirmed",
    ("awaiting_ack", "fail"): "failed",
    ("acknowledged", "fail"): "failed",
    ("moving", "fail"): "failed",
    ("result_pending", "fail"): "failed",
    ("awaiting_ack", "cancel"): "cancelled",
    ("acknowledged", "cancel"): "cancelled",
}

# Provisional, synthetic software-only timing boundaries (not agronomic
# thresholds). Each deadline starts at a precisely defined recorded event:
#   acknowledgment  deadline: from creation (awaiting_ack), 30s
#   movement start  deadline: from acknowledgment (acknowledged), 30s, bounded
#   movement        deadline: from movement start (moving), 120s (policy)
#   result          deadline: from result pending (result_pending), 300s (policy)
ACK_DEADLINE_S = 30.0
MOVEMENT_START_DEADLINE_S = 30.0
MOVEMENT_DEADLINE_S = 120.0
RESULT_DEADLINE_S = 300.0


def _compute_authorization_snapshot_fingerprint(snapshot):
    """Canonical fingerprint of the immutable authorization snapshot.

    The snapshot is the immutable record of what was authorized for an
    operation. Any tampering with the stored snapshot (deadline widening,
    intended-state changes, policy changes) must be detectable — the op
    record stores this fingerprint at creation time and every load re-verifies it.
    """
    return _fingerprint({"authorization_snapshot": snapshot})


def _utc_iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _parse_time(value, field):
    if isinstance(value, datetime):
        ts = value
    elif isinstance(value, str):
        try:
            ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise VentSimulationError(f"{field} must be ISO-8601") from exc
    else:
        raise VentSimulationError(f"{field} must be an ISO-8601 timestamp or datetime")
    if ts.tzinfo is None or ts.utcoffset() is None:
        raise VentSimulationError(f"{field} must include timezone information")
    return ts


def _norm_scope(farm, plot):
    """Canonical (lowercased, trimmed) scope parts with strict validation.

    Malformed parts (non-string or empty after trim) are REJECTED up front
    instead of silently coercing into the legacy unscoped identity. The
    genuinely-unscoped request (both parts omitted/None) stays valid.
    Duplicate identity from alternate textual encodings is prevented by
    canonicalization (strip + lower) and by the contract-level canonical
    check in vent_resource_key.
    """
    farm_n = None
    if farm is not None:
        if not isinstance(farm, str):
            raise VentSimulationError("farm must be a string when provided")
        if not farm.strip():
            raise VentSimulationError("farm must be a non-empty string when provided")
        farm_n = farm.strip().lower()
    plot_n = None
    if plot is not None:
        if not isinstance(plot, str):
            raise VentSimulationError("plot must be a string when provided")
        if not plot.strip():
            raise VentSimulationError("plot must be a non-empty string when provided")
        plot_n = plot.strip().lower()
    return farm_n, plot_n


# Reserved server-internal timeout-event namespace ("timeout:{op_id}:{version}").
# Client event identities may never claim this namespace — an internal
# reconciliation event could otherwise be shadowed/overwritten by a client.
RESERVED_EVENT_NAMESPACE = "timeout:"


def _require_client_event_id(event_id):
    if not isinstance(event_id, str) or not event_id.strip():
        raise VentSimulationError("event_id is required")
    event_id = event_id.strip()
    if event_id.startswith(RESERVED_EVENT_NAMESPACE):
        raise VentSimulationError(
            "event_id in the reserved internal timeout-event namespace is not permitted"
        )
    return event_id


def _strict_version(value, field="expected_version"):
    """Strict positive integer identity — bools rejected, strings rejected."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise VentSimulationError(f"{field} is required and must be a positive integer")
    return value


def _fingerprint(payload):
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str, allow_nan=False)


def _override_activation_intent(request):
    """Canonical CLIENT intent for activation fingerprinting (CP04A-R2).

    Server-generated audit timestamps (activated_at/expires_at) are
    excluded so an identical request retried later — after restart,
    release or expiry — replays idempotently against the ORIGINAL
    activation record (its timestamps are never recomputed), while any
    changed client intent still fails the fingerprint and is refused.
    """
    if not isinstance(request, dict):
        return None
    return {key: value for key, value in request.items()
            if key not in ("activated_at", "expires_at")}


def _override_release_intent(request):
    """Canonical CLIENT intent for release fingerprinting (CP04A-R2/R3).

    The server-generated released_at audit timestamp is excluded, and so
    are farm/plot/scope: those are enforced as an exact-match gate
    against the stored row inside the authoritative transaction BEFORE
    any replay decision (CP04A-R3), so pre-R3 historical payloads —
    which never recorded them — keep replaying idempotently.
    """
    if not isinstance(request, dict):
        return None
    return {key: value for key, value in request.items()
            if key not in ("released_at", "farm", "plot", "scope")}


def _override_event_matches(stored, fingerprint, intent_fn):
    """Does a stored override event payload encode this canonical intent?

    Matches the stored fingerprint directly, or — for historical payloads
    recorded before CP04A-R2 (fingerprinted over the full request,
    including server timestamps) — re-derives the canonical intent
    read-only, so existing records keep replaying idempotently and are
    never rewritten.
    """
    if not isinstance(stored, dict):
        return False
    if stored.get("fingerprint") == fingerprint:
        return True
    legacy_intent = intent_fn(stored.get("request"))
    return (legacy_intent is not None
            and _fingerprint(legacy_intent) == fingerprint)


def _canonical_evidence(raw):
    """Canonicalize a measurement/evidence payload for replay identity.

    Only server-computed, non-semantic derived metadata is excluded
    (``freshness_seconds``, a server-computed value recomputed at read time).
    Measurement facts are NEVER dropped: values, units, types, modes, quality,
    provenance and timestamps are safety-relevant observations. A replay that
    carries a different measurement time/quality/value/provenance is a new
    safety-relevant observation and must not compare equal to the recorded
    event (it needs a fresh event identity).
    """
    if isinstance(raw, dict):
        return {k: _canonical_evidence(v) for k, v in raw.items() if k != "freshness_seconds"}
    if isinstance(raw, list):
        return [_canonical_evidence(v) for v in raw]
    return raw


def _reading_to_dict(reading):
    """Project a Reading-like object into a canonical plain dict."""
    if reading is None:
        return None
    if isinstance(reading, dict):
        return {k: v for k, v in reading.items() if v is not None}
    out = {
        "value": getattr(reading, "value", None),
        "unit": getattr(reading, "unit", None),
        "timestamp": _utc_iso(reading.timestamp) if isinstance(getattr(reading, "timestamp", None), datetime) else getattr(reading, "timestamp", None),
        "quality": getattr(reading, "quality", None),
        "source": getattr(reading, "source", None),
    }
    return {k: v for k, v in out.items() if v is not None}


def _confirm_evidence_invalid(op, evidence_ts, now):
    """Fail-closed validation of evidence for a result-pending confirmation.

    Required lifecycle timestamps (movement_started_at and result_pending_at)
    must be present and parseable; missing or malformed values — and evidence
    that precedes them — are already part of the fail-closed outcome. Never
    silently reinterpreted.
    """
    invalid = []
    started_raw = op.get("movement_started_at")
    started_at = None
    if isinstance(started_raw, str) and started_raw.strip():
        try:
            started_at = _parse_time(started_raw, "movement_started_at")
        except VentSimulationError:
            started_at = None
            invalid.append("movement start timestamp is unreadable")
    else:
        invalid.append("movement_started_at is missing or malformed")
    pending_raw = op.get("result_pending_at")
    pending_at = None
    if isinstance(pending_raw, str) and pending_raw.strip():
        try:
            pending_at = _parse_time(pending_raw, "result_pending_at")
        except VentSimulationError:
            pending_at = None
            invalid.append("result pending timestamp is unreadable")
    else:
        invalid.append("result_pending_at is missing or malformed")
    if started_at is not None and pending_at is not None and pending_at < started_at:
        invalid.append("result_pending_at precedes movement_started_at")
    if started_at is not None and evidence_ts < started_at:
        invalid.append("evidence timestamp precedes the recorded movement start")
    if pending_at is not None and evidence_ts < pending_at:
        invalid.append("evidence timestamp precedes the recorded result-pending event")
    return invalid


def _require_opt_in(simulation, simulation_confirmed, *, field="operation"):
    """Strict literal double opt-in — never a truthy coercion."""
    if simulation is not True or simulation_confirmed is not True:
        raise VentSimulationError(
            "both simulation=true and simulation_confirmed=true are required "
            "(literal booleans) for every software-only vent simulation lifecycle action"
        )


class VentSimulation:
    """Persistent software-only vent simulation lifecycle.

    ``store`` is a services.persistence.GreenhouseStore (ledger schema).
    No physical window/actuator is involved. All mutations require strict
    double opt-in (simulation=True and simulation_confirmed=True).
    """

    def __init__(self, store):
        self.store = store

    # ---- helpers --------------------------------------------------------
    def _now(self, now=None):
        if now is None:
            return datetime.now(timezone.utc)
        return _parse_time(now, "now")

    @staticmethod
    def _norm_window(window):
        """Canonical window identity or VentSimulationError (never coerced)."""
        try:
            return validate_window(window)
        except VentContractError as exc:
            raise VentSimulationError(str(exc)) from exc

    def _key(self, farm, plot, window=None):
        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        try:
            return vent_resource_key(farm_n, plot_n, window_n), farm_n, plot_n, window_n
        except VentContractError as exc:
            raise VentSimulationError(str(exc)) from exc

    def _state_row(self, conn, resource_key):
        row = conn.execute(
            "SELECT * FROM vent_simulation_states WHERE resource_key=?",
            (resource_key,),
        ).fetchone()
        if row is None:
            return None
        try:
            payload = json.loads(row["payload"])
        except Exception as exc:
            raise VentSimulationError(
                f"stored vent state payload for {resource_key!r} is unreadable ({exc}); "
                "refusing to silently reinterpret it"
            ) from exc
        if not isinstance(payload, dict):
            raise VentSimulationError(
                f"stored vent state payload for {resource_key!r} must be an object; "
                "refusing to silently reinterpret it"
            )
        # Re-derive the projection-critical columns from the authoritative row.
        payload["reported_state"] = row["reported_state"]
        payload["reported_quality"] = row["reported_quality"]
        payload["desired_state"] = row["desired_state"]
        payload["state_version"] = int(row["state_version"])
        payload["policy_identity"] = row["policy_identity"]
        payload["updated_at"] = row["updated_at"]
        payload["initialization_timestamp"] = row["initialization_timestamp"]
        payload["last_confirmed_transition_at"] = row["last_confirmed_transition_at"]
        try:
            payload["active_command_identity"] = json.loads(row["active_command_identity"]) if row["active_command_identity"] else None
        except Exception as exc:
            raise VentSimulationError(
                f"stored active command identity for {resource_key!r} is unreadable ({exc})"
            ) from exc
        try:
            payload["active_ventilation_reasons"] = json.loads(row["active_ventilation_reasons"]) if row["active_ventilation_reasons"] else []
        except Exception as exc:
            raise VentSimulationError(
                f"stored active ventilation reasons for {resource_key!r} are unreadable ({exc})"
            ) from exc
        return payload

    def _row(self, conn, operation_id):
        row = conn.execute(
            "SELECT payload FROM vent_simulation_operations WHERE operation_id=?",
            (operation_id,),
        ).fetchone()
        if row is None:
            return None
        try:
            record = json.loads(row["payload"])
        except Exception as exc:
            raise VentSimulationError(
                f"stored vent operation payload for {operation_id!r} is unreadable ({exc}); "
                "refusing to silently reinterpret it"
            ) from exc
        if not isinstance(record, dict):
            raise VentSimulationError(
                f"stored vent operation payload for {operation_id!r} must be an object"
            )
        self._verify_authorization_snapshot(record)
        return record

    def _verify_authorization_snapshot(self, record):
        """Fail-closed immutability check on the stored authorization snapshot."""
        op_id = record.get("operation_id")
        snap = record.get("authorization_snapshot")
        if not isinstance(snap, dict):
            raise VentSimulationError(
                f"operation {op_id!r} is missing its immutable authorization snapshot"
            )
        expected_fp = record.get("authorization_snapshot_fingerprint")
        if not isinstance(expected_fp, str) or not expected_fp:
            raise VentSimulationError(
                f"operation {op_id!r} is missing its immutable authorization snapshot fingerprint"
            )
        if expected_fp != _compute_authorization_snapshot_fingerprint(snap):
            raise VentSimulationError(
                f"operation {op_id!r} authorization snapshot fingerprint mismatch; "
                "the stored snapshot has been tampered with or corrupted — refusing to use it"
            )

    def _row_for_resource(self, conn, resource_key):
        rows = conn.execute(
            "SELECT payload FROM vent_simulation_operations WHERE resource_key=? ORDER BY created_at ASC",
            (resource_key,),
        ).fetchall()
        records = []
        for row in rows:
            try:
                record = json.loads(row["payload"])
            except Exception as exc:
                raise VentSimulationError(
                    f"stored vent operation payload for resource {resource_key!r} is unreadable ({exc}); "
                    "refusing to silently reinterpret it"
                ) from exc
            if not isinstance(record, dict):
                raise VentSimulationError(
                    f"stored vent operation payload for resource {resource_key!r} must be an object"
                )
            self._verify_authorization_snapshot(record)
            records.append(record)
        return records

    def _active_operations(self, conn, resource_key):
        return [r for r in self._row_for_resource(conn, resource_key) if r["status"] in NON_TERMINAL_STATES]

    def _deadline_contract(self, op):
        """The immutable deadline contract pinned in the authorization snapshot.

        Fail-closed: a missing or malformed contract is a stored-state defect,
        never a reason to silently fall back to provisional constants.
        """
        snap = op.get("authorization_snapshot")
        if not isinstance(snap, dict):
            raise VentSimulationError("operation is missing its authorization snapshot")
        contract = snap.get("expiry_constraints")
        if not isinstance(contract, dict):
            raise VentSimulationError(
                "operation authorization snapshot is missing its immutable deadline contract"
            )
        out = {}
        for field in ("acknowledgment_deadline_s", "movement_start_deadline_s",
                      "movement_deadline_s", "result_deadline_s"):
            value = contract.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise VentSimulationError(
                    f"operation deadline contract entry {field!r} is not a finite number"
                )
            if not math.isfinite(float(value)) or float(value) <= 0:
                raise VentSimulationError(
                    f"operation deadline contract entry {field!r} must be a positive finite number"
                )
            out[field] = float(value)
        return out

    def _policy_deadlines(self, op):
        contract = self._deadline_contract(op)
        return {
            "movement_deadline_s": contract["movement_deadline_s"],
            "result_deadline_s": contract["result_deadline_s"],
        }

    def _op_deadline_exceeded(self, op, now):
        """True only for evidenced, due timeouts. Fail-closed for junk.

        A malformed immutable deadline contract raises (never silently
        reinterpreted); an unparseable/missing lifecycle timestamp is treated
        as unevidenced (not due).
        """
        status = op.get("status")
        contract = self._deadline_contract(op)
        try:
            if status == "awaiting_ack":
                created_at = _parse_time(op["created_at"], "created_at")
                return (now - created_at).total_seconds() > contract["acknowledgment_deadline_s"]
            if status == "acknowledged":
                ack_at = _parse_time(op["ack_at"], "ack_at")
                return (now - ack_at).total_seconds() > contract["movement_start_deadline_s"]
            if status == "moving":
                started_at = _parse_time(op["movement_started_at"], "movement_started_at")
                return (now - started_at).total_seconds() > contract["movement_deadline_s"]
            if status == "result_pending":
                pending_at = _parse_time(op["result_pending_at"], "result_pending_at")
                return (now - pending_at).total_seconds() > contract["result_deadline_s"]
        except VentSimulationError:
            return False
        return False

    def _require_owned_operation(self, operation_id, key):
        """Read-only ownership gate run BEFORE any reconciliation (CP03C-A).

        An unknown or foreign-scope operation id must not trigger the lazy
        reconcile mutation: the caller's request is rejected first with the
        same controlled error the in-transaction check raises, so a rejected
        cross-scope/unknown transition leaves storage byte-identical and never
        exposes whether another resource's operation exists.
        """
        with self.store._lock, self.store._connect() as conn:
            op = self._row(conn, operation_id)
        if op is None:
            raise VentSimulationError(f"unknown vent simulation operation {operation_id!r}")
        if op.get("resource_key") != key:
            raise VentSimulationError(
                f"operation {operation_id!r} does not belong to this resource scope"
            )
        return op

    def _reconcile_resource(self, conn, resource_key, now):
        for record in self._row_for_resource(conn, resource_key):
            if record["status"] in TERMINAL_STATES:
                continue
            self._reconcile_operation(conn, record, now)

    def _reconcile_persisted(self, resource_key, now):
        """Lazy reconciliation in its OWN transaction.

        Per §12 of the CP-03A spec, a due timeout is persisted even when the
        subsequent requested mutation is rejected. Reconciliation is therefore
        committed BEFORE the mutation transaction runs (and before any
        validation that may raise). Expired operations are then excluded from
        the active-operation checks by the caller's fresh reads.
        """
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._reconcile_resource(conn, resource_key, now)

    @staticmethod
    def _is_legacy_blocked(conn, operation_id):
        """True when a pre-migration operation awaits explicit reconciliation."""
        row = conn.execute(
            "SELECT 1 FROM vent_legacy_reconciliation WHERE operation_id=?",
            (operation_id,),
        ).fetchone()
        return row is not None

    def _reconcile_operation(self, conn, op, now):
        # CP03C-B: an operation blocked pending legacy reconciliation is
        # FROZEN — lazy deadline expiry must not silently advance or
        # rewrite ambiguous pre-migration history. Reads still present the
        # computed due_timeout honestly (read-only); only an explicit
        # fail/cancel (allowed by the block rule) may terminalize it.
        if self._is_legacy_blocked(conn, op["operation_id"]):
            return op
        """Expire an operation whose evidenced deadline has passed.

        Idempotent: the timeout event is keyed by (operation_id, version).
        Expiry persists even when any later mutation is rejected.
        """
        if op["status"] in TERMINAL_STATES:
            return op
        if not self._op_deadline_exceeded(op, now):
            return op
        version = int(op["version"])
        status_before = op["status"]
        timeout_event_id = f"timeout:{op['operation_id']}:{version}"
        ts = _utc_iso(now)
        op["previous_status"] = status_before
        op["status"] = "expired"
        op["expired_at"] = ts
        op["version"] = version + 1
        event = {
            "event_id": timeout_event_id,
            "event_type": "expire",
            "operation_id": op["operation_id"],
            "resource_key": op["resource_key"],
            "expected_version": version,
            "timestamp_utc": ts,
            "outcome": "deadline_exceeded",
            "payload": {
                "operation_id": op["operation_id"],
                "resource_key": op["resource_key"],
                "expired_status": status_before,
                "timeout_at": ts,
            },
        }
        op.setdefault("events", []).append(event)
        self._persist_op(conn, op)
        self._persist_event(conn, event)
        # Position semantics after expiry:
        #   pre-movement expiry (awaiting_ack/acknowledged) preserves position.
        #   post-movement expiry marks position unknown/uncertain.
        if status_before in ("moving", "result_pending"):
            state = self._state_row(conn, op["resource_key"])
            if state is not None:
                state_payload = dict(state)
                state_payload["reported_state"] = "unknown"
                state_payload["reported_quality"] = "uncertain"
                state_payload["active_command_identity"] = None
                state_payload["desired_state"] = None
                state_payload["state_version"] = int(state.get("state_version") or 1) + 1
                state_payload["updated_at"] = ts
                self._persist_state(conn, op["resource_key"], state_payload)
        else:
            # Pre-movement expiry: clear the active command identity only.
            state = self._state_row(conn, op["resource_key"])
            if state is not None:
                state_payload = dict(state)
                state_payload["active_command_identity"] = None
                state_payload["desired_state"] = None
                state_payload["state_version"] = int(state.get("state_version") or 1) + 1
                state_payload["updated_at"] = ts
                self._persist_state(conn, op["resource_key"], state_payload)
        return op

    # ---- persistence ------------------------------------------------------
    def _persist_state(self, conn, resource_key, payload):
        active_cmd = payload.get("active_command_identity")
        active_reasons = payload.get("active_ventilation_reasons")
        reasons_json = json.dumps(list(active_reasons), ensure_ascii=False, separators=(",", ":")) if active_reasons else None
        conn.execute(
            """INSERT INTO vent_simulation_states (
                resource_key, farm, plot, reported_state, reported_quality,
                initialization_timestamp, last_confirmed_transition_at, desired_state,
                active_command_identity, active_ventilation_reasons, state_version,
                policy_identity, updated_at, payload)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(resource_key) DO UPDATE SET
                reported_state=excluded.reported_state,
                reported_quality=excluded.reported_quality,
                initialization_timestamp=excluded.initialization_timestamp,
                last_confirmed_transition_at=excluded.last_confirmed_transition_at,
                desired_state=excluded.desired_state,
                active_command_identity=excluded.active_command_identity,
                active_ventilation_reasons=excluded.active_ventilation_reasons,
                state_version=excluded.state_version,
                policy_identity=excluded.policy_identity,
                updated_at=excluded.updated_at,
                payload=excluded.payload""",
            (
                resource_key,
                payload.get("farm"),
                payload.get("plot"),
                payload.get("reported_state"),
                payload.get("reported_quality"),
                payload.get("initialization_timestamp"),
                payload.get("last_confirmed_transition_at"),
                payload.get("desired_state"),
                json.dumps(active_cmd, ensure_ascii=False, allow_nan=False) if isinstance(active_cmd, dict) else None,
                reasons_json,
                int(payload.get("state_version") or 1),
                payload.get("policy_identity"),
                payload.get("updated_at") or _utc_iso(datetime.now(timezone.utc)),
                json.dumps(payload, ensure_ascii=False, allow_nan=False),
            ),
        )

    def _persist_op(self, conn, op):
        conn.execute(
            """INSERT INTO vent_simulation_operations (
                operation_id, resource_key, farm, plot, status, version, desired_state,
                previous_reported_state, created_by_event_id, created_at, ack_at,
                movement_started_at, result_pending_at, confirmed_at, expired_at,
                failed_at, cancelled_at, payload)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(operation_id) DO UPDATE SET
                status=excluded.status, version=excluded.version,
                ack_at=excluded.ack_at, movement_started_at=excluded.movement_started_at,
                result_pending_at=excluded.result_pending_at, confirmed_at=excluded.confirmed_at,
                expired_at=excluded.expired_at, failed_at=excluded.failed_at,
                cancelled_at=excluded.cancelled_at, payload=excluded.payload""",
            (
                op["operation_id"],
                op["resource_key"],
                op.get("farm"),
                op.get("plot"),
                op["status"],
                int(op["version"]),
                op["desired_state"],
                op["previous_reported_state"],
                op["created_by_event_id"],
                op["created_at"],
                op.get("ack_at"),
                op.get("movement_started_at"),
                op.get("result_pending_at"),
                op.get("confirmed_at"),
                op.get("expired_at"),
                op.get("failed_at"),
                op.get("cancelled_at"),
                json.dumps(op, ensure_ascii=False, allow_nan=False),
            ),
        )

    def _persist_event(self, conn, event):
        conn.execute(
            """INSERT INTO vent_simulation_events (
                event_id, operation_id, resource_key, event_type, expected_version,
                timestamp_utc, outcome, payload)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                event["event_id"],
                event.get("operation_id"),
                event["resource_key"],
                event["event_type"],
                int(event.get("expected_version", 0)),
                event["timestamp_utc"],
                event.get("outcome", "committed"),
                json.dumps(event.get("payload", {}), ensure_ascii=False, allow_nan=False),
            ),
        )

    # ---- initialization -----------------------------------------------
    def initialize_state(
        self,
        farm=None,
        plot=None,
        *,
        state,
        quality="ok",
        initialization_evidence,
        event_id,
        simulation=None,
        simulation_confirmed=None,
        window=None,
        now=None,
    ):
        """Narrow internal initialization of the persisted vent state.

        Explicit synthetic initial-state evidence, strict double opt-in, stable
        (farm, plot[, window]) resource identity, server-owned initialization
        timestamp and an audited event. Idempotent: an identical replay returns
        the recorded result with duplicate=True. Re-initialization/reset of an
        already initialized state is rejected. Never clears unresolved
        failure evidence or overwrites an active operation.

        Dual-window (CP03C-B): ``window=None``/``'legacy'`` initializes the
        legacy lane (the original window-less identity — never a physical
        window); ``window='a'``/``'b'`` initializes exactly that physical
        window. Windows are independent: initializing A says nothing about B.

        Initialization is NOT a previous confirmed movement; it provides a
        conservative timing basis (the controller treats it as the only
        timing evidence until a confirmed transition occurs).
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle',
                                farm=farm,
                                plot=plot,
                                state=state,
                                quality=quality,
                                initialization_evidence=initialization_evidence,
                                event_id=event_id,
                                simulation=simulation,
                                simulation_confirmed=simulation_confirmed,
                                window=window,
                                now=now,
                                )
        _require_opt_in(simulation, simulation_confirmed, field="initialize_state")
        if not isinstance(state, str):
            raise VentSimulationError("state is required and must be 'open' or 'closed'")
        state = validate_reported_state(state, field="initialization state")
        if state == "unknown":
            raise VentSimulationError("initialization state must be 'open' or 'closed'")
        try:
            quality = validate_reported_quality(quality)
        except VentContractError as exc:
            raise VentSimulationError(str(exc)) from exc
        if quality == "unknown":
            raise VentSimulationError("initialization quality must be 'ok' or 'uncertain'")
        event_id = _require_client_event_id(event_id)
        if not isinstance(initialization_evidence, dict):
            raise VentSimulationError("explicit synthetic initial-state evidence is required (object)")
        evidence = _canonical_evidence(initialization_evidence)
        provenance = evidence.get("provenance")
        synthetic = evidence.get("synthetic") is True or evidence.get("synthetic_fixture") is True
        if not (isinstance(provenance, str) and provenance.strip() and synthetic):
            raise VentSimulationError(
                "explicit synthetic initial-state evidence is required "
                "(object with non-empty provenance and synthetic=true)"
            )

        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        key = vent_resource_key(farm_n, plot_n, window_n)
        at = self._now(now)
        ts = _utc_iso(at)

        self._reconcile_persisted(key, at)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")

            canonical_intent = _fingerprint({
                "event_type": "initialize",
                "resource_key": key,
                "farm": farm_n, "plot": plot_n,
                "state": state, "quality": quality,
                "evidence": evidence,
                "simulation": True, "simulation_confirmed": True,
            })
            existing = conn.execute(
                "SELECT event_id, operation_id, resource_key, payload FROM vent_simulation_events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing is not None:
                if existing["operation_id"] is not None:
                    raise VentSimulationError(
                        f"event_id {event_id!r} is already recorded for an operation; refusing to reuse it"
                    )
                stored_payload = json.loads(existing["payload"] or "{}")
                stored_intent = _fingerprint({
                    "event_type": "initialize",
                    # STORED identity, never the requested one: replaying an
                    # event id against a different window/scope must never
                    # match (CP03C-B cross-window replay safety).
                    "resource_key": existing["resource_key"],
                    "farm": stored_payload.get("farm"), "plot": stored_payload.get("plot"),
                    "state": stored_payload.get("state"),
                    "quality": stored_payload.get("quality"),
                    "evidence": _canonical_evidence(stored_payload.get("evidence")),
                    "simulation": True, "simulation_confirmed": True,
                })
                if stored_intent != canonical_intent:
                    raise VentSimulationError(
                        f"event_id {event_id!r} is already recorded with a different initialization intent; "
                        "refusing to overwrite inconsistent initialization data"
                    )
                state = self._state_row(conn, key)
                return {
                    "resource_key": key,
                    "farm": farm_n,
                    "plot": plot_n,
                    "reported_state": state["reported_state"],
                    "reported_quality": state["reported_quality"],
                    "initialization_timestamp": state.get("initialization_timestamp"),
                    "state_version": int(state["state_version"]),
                    "policy_identity": state.get("policy_identity"),
                    "duplicate": True,
                    "event_recorded": {"duplicate": True, "note": "identical initialization replay"},
                }

            active = self._active_operations(conn, key)
            if active:
                raise VentSimulationError(
                    f"cannot initialize vent state while operation {active[0]['operation_id']!r} "
                    f"(status={active[0]['status']!r}) is active; fail or cancel the operation first"
                )
            existing_state = self._state_row(conn, key)
            if existing_state is not None:
                raise VentSimulationError(
                    f"vent state for {key!r} is already initialized; re-initialization/reset is not supported"
                )

            payload = {
                "resource_key": key,
                "farm": farm_n,
                "plot": plot_n,
                "reported_state": state,
                "reported_quality": quality,
                "last_confirmed_reported_state": state,
                "initialization_timestamp": ts,
                "last_confirmed_transition_at": None,
                "desired_state": None,
                "active_command_identity": None,
                "active_ventilation_reasons": [],
                "state_version": 1,
                "policy_identity": None,
                "updated_at": ts,
                "initialization_evidence": evidence,
                "schema_version": VENT_SIMULATION_SCHEMA_VERSION,
            }
            self._persist_state(conn, key, payload)
            event = {
                "event_id": event_id,
                "event_type": "initialize",
                "resource_key": key,
                "operation_id": None,
                "expected_version": 1,
                "timestamp_utc": ts,
                "outcome": "initialized",
                "payload": {
                    "farm": farm_n, "plot": plot_n,
                    "state": state,
                    "quality": quality,
                    "evidence": evidence,
                },
            }
            self._persist_event(conn, event)
            return {
                "resource_key": key,
                "farm": farm_n,
                "plot": plot_n,
                "reported_state": state,
                "reported_quality": quality,
                "initialization_timestamp": ts,
                "state_version": 1,
                "policy_identity": None,
                "duplicate": False,
                "event_recorded": {"duplicate": False, "note": "initialization recorded"},
            }

    # ---- read-only projections -----------------------------------------
    def project_state(self, farm=None, plot=None, *, window=None, now=None,
                      exclude_operation_id=None):
        """Authoritative simulated-state projection for one resource scope.

        Read-only (no lazy reconciliation, no mutation, no fabricated timing).
        Fail-closed: malformed stored state raises VentSimulationError.
        Reflects the actual persisted state — never caller claims.

        Dual-window (CP03C-B) read semantics for ``window``:
          - ``None``: GROUP projection when any physical window (A/B) state
            exists for the scope, otherwise the legacy lane (byte-identical
            pre-dual-window behaviour for legacy-only databases);
          - ``'legacy'``: the legacy lane explicitly;
          - ``'a'``/``'b'``: exactly that physical window.
        The group projection never fabricates a missing window and never
        hides an unknown/failed one (see ``_project_group_conn``).

        Distinguishes, honestly and explicitly:
          - the last confirmed historical state (``last_confirmed_reported_state``)
            plus its marker (``last_confirmed_transition_at``),
          - the current simulated confidence (``reported_quality``),
          - the active operation (``active_command`` / ``active_operations``),
          - a computed-timeout awaiting reconciliation (``awaiting_reconciliation``)
            for an operation past its computed deadline (lazy reconciliation is
            event-driven on mutation; reads never mutate),
          - the most recent persisted terminal operation (``last_terminal_operation``).

        ``exclude_operation_id`` removes one operation's own timestamps from
        the attempted-command history (used for the start revalidation, where
        an operation must not be gated by its own attempt).
        """
        now = self._now(now)
        key, farm_n, plot_n, window_n = self._key(farm, plot, window)
        with self.store._lock, self.store._connect() as conn:
            # One explicit read transaction pins a SINGLE consistent
            # snapshot across every read this projection performs (state
            # row + operation rows + both windows of a group), so
            # concurrent transitions can never be observed halfway through
            # (CP03C-A review, finding 1).
            conn.execute("BEGIN")
            if window_n is None:
                # Group-when-windowed detection happens INSIDE the same
                # snapshot so existence and content cannot disagree.
                key_a = vent_resource_key(farm_n, plot_n, "a")
                key_b = vent_resource_key(farm_n, plot_n, "b")
                if (self._state_row(conn, key_a) is None
                        and self._state_row(conn, key_b) is None):
                    return self._project_state_conn(
                        conn, key, farm_n, plot_n,
                        now=now, window=None,
                        exclude_operation_id=exclude_operation_id,
                    )
                return self._project_group_conn(
                    conn, farm_n, plot_n,
                    now=now, exclude_operation_id=exclude_operation_id,
                )
            return self._project_state_conn(
                conn, key, farm_n, plot_n,
                now=now, window=window_n,
                exclude_operation_id=exclude_operation_id,
            )

    def _legacy_reconciliation_state(self, conn, farm_n, plot_n, *,
                                     exclude_operation_id=None):
        """Scope-restricted visibility of blocked legacy reconciliation.

        Returns ``(pending, operation_ids)`` for pre-migration operations
        still awaiting explicit reconciliation (non-terminal ledger rows)
        THAT BELONG TO THE EXACT NORMALIZED (farm, plot) SCOPE — a
        different farm or plot never receives another scope's operation
        ids (CP03C-B closure finding 1). ``exclude_operation_id`` lets a
        start revalidation ignore the operation being started itself (an
        operation must be able to begin its own reconciliation cycle),
        while any OTHER unresolved legacy operation in the same scope
        still blocks new movement (CP04A entry gate). The ledger row
        itself is kept forever as historical record; PENDING clears as
        soon as the operation is honestly terminalized. Surfaced on every
        state projection (legacy, windowed and group) so blocked legacy
        history can never be mistaken for resolved dual-window state.

        Absence of the ledger table (store never ran the migration) is
        detected explicitly; ANY other SQLite error propagates — a real
        failure is never swallowed and presented as successful
        reconciliation (no pending).
        """
        table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='vent_legacy_reconciliation'"
        ).fetchone()
        if table is None:
            return False, []
        rows = conn.execute(
            """SELECT r.operation_id, o.resource_key
               FROM vent_legacy_reconciliation r
               JOIN vent_simulation_operations o
                 ON o.operation_id = r.operation_id
               WHERE o.status NOT IN (?,?,?,?)
                 AND o.operation_id != ?
               ORDER BY r.operation_id""",
            tuple(TERMINAL_STATES) + (exclude_operation_id or "",),
        ).fetchall()
        ids = []
        for row in rows:
            try:
                op_scope = scope_of(row["resource_key"])
            except VentContractError:
                # A malformed identity can never claim this scope.
                continue
            if op_scope.get("farm") == farm_n and op_scope.get("plot") == plot_n:
                ids.append(row[0])
        return bool(ids), ids

    def _project_group_conn(self, conn, farm_n, plot_n, *, now,
                            exclude_operation_id=None):
        """Consistent GROUP projection over windows A and B (one snapshot).

        Shared greenhouse demand, independent window truth: each window is
        projected with the exact single-window logic (no duplicated state
        calculation), then combined conservatively — the aggregate NEVER
        reports a trusted position unless BOTH windows are initialized,
        trusted and in the same position. Partial success, partial failure
        and uncertainty are explicit (``group_status``/``partial_*``/
        ``uncertainty``), and every per-window detail is exposed under
        ``windows`` so an unknown or failed window can never be hidden.
        """
        key_a = vent_resource_key(farm_n, plot_n, "a")
        key_b = vent_resource_key(farm_n, plot_n, "b")
        proj_a = self._project_state_conn(
            conn, key_a, farm_n, plot_n, now=now, window="a",
            exclude_operation_id=exclude_operation_id,
        )
        proj_b = self._project_state_conn(
            conn, key_b, farm_n, plot_n, now=now, window="b",
            exclude_operation_id=exclude_operation_id,
        )
        a_init = proj_a["state"] == "initialized"
        b_init = proj_b["state"] == "initialized"
        a_trusted = bool(a_init and proj_a["position_trusted"])
        b_trusted = bool(b_init and proj_b["position_trusted"])
        known_a = a_init and proj_a["reported_state"] in ("open", "closed")
        known_b = b_init and proj_b["reported_state"] in ("open", "closed")
        same_known = (
            known_a and known_b
            and proj_a["reported_state"] == proj_b["reported_state"]
        )
        aggregate_trusted = a_trusted and b_trusted and same_known

        if not (a_init or b_init):
            group_status = "uninitialized"
        elif aggregate_trusted:
            group_status = "consistent"
        elif a_trusted and b_trusted:
            # Both windows individually trusted but in different positions:
            # a legitimate mixed state, never a single trusted aggregate.
            group_status = "conflict"
        elif a_trusted != b_trusted:
            # Exactly one window holds a trusted position (the other is
            # missing, unknown, uncertain or failed).
            group_status = "partial"
        elif not (a_init and b_init):
            group_status = "partial"
        else:
            # Both initialized, neither trusted.
            group_status = "uncertain"

        # CP03C-B review B-R2: untrusted is NOT failed. Normal in-flight
        # movement (moving/result_pending, awaiting ack, uninitialized,
        # divergence) is uncertainty; only an initialized window whose
        # position is actually unknown (post-failure) counts as failure.
        a_failed = a_init and proj_a["reported_state"] == "unknown"
        b_failed = b_init and proj_b["reported_state"] == "unknown"

        if same_known:
            reported_state = proj_a["reported_state"]
        else:
            reported_state = "unknown"
        if same_known and proj_a["reported_quality"] == "ok" and proj_b["reported_quality"] == "ok":
            reported_quality = "ok"
        elif known_a or known_b:
            reported_quality = "uncertain"
        else:
            reported_quality = "unknown"

        active = [dict(entry, window="a") for entry in proj_a["active_operations"]]
        active += [dict(entry, window="b") for entry in proj_b["active_operations"]]

        def _pick(field):
            va, vb = proj_a.get(field), proj_b.get(field)
            if va == vb:
                return va
            return None

        # active_command: unambiguous only when exactly one window has one.
        cmd_a = proj_a.get("active_command") if a_init else None
        cmd_b = proj_b.get("active_command") if b_init else None
        if cmd_a and not cmd_b:
            active_command = dict(cmd_a, window="a")
        elif cmd_b and not cmd_a:
            active_command = dict(cmd_b, window="b")
        else:
            active_command = None

        # Attempt history: the later of the two windows.
        attempts = [t for t in (proj_a.get("last_command_attempt_at"),
                                proj_b.get("last_command_attempt_at")) if t]
        last_command_attempt_at = max(attempts, key=lambda s: _parse_time(s, "ts")) if attempts else None
        inits = [t for t in (proj_a.get("initialization_timestamp"),
                             proj_b.get("initialization_timestamp")) if t]
        initialization_timestamp = min(inits, key=lambda s: _parse_time(s, "ts")) if inits else None
        confirms = [t for t in (proj_a.get("last_confirmed_transition_at"),
                                proj_b.get("last_confirmed_transition_at")) if t]
        last_confirmed_transition_at = max(confirms, key=lambda s: _parse_time(s, "ts")) if confirms else None

        # Latest terminal operation across windows (with its window tagged).
        terminals = []
        for tag, proj in (("a", proj_a), ("b", proj_b)):
            term = proj.get("last_terminal_operation")
            if term:
                terminals.append((tag, term))
        if terminals:
            def _term_ts(item):
                ts = (item[1] or {}).get("timestamp")
                try:
                    return _parse_time(ts, "ts") if ts else datetime.fromtimestamp(0, timezone.utc)
                except VentSimulationError:
                    return datetime.fromtimestamp(0, timezone.utc)
            wtag, latest = max(terminals, key=_term_ts)
            last_terminal_operation = dict(latest, window=wtag)
        else:
            last_terminal_operation = None

        # Shared-demand fields (identical climate/Rule 3 for both windows):
        # keep the single value when they agree, otherwise expose NO single
        # value (the per-window truth stays under `windows`).
        reasons_a = list(proj_a.get("active_ventilation_reasons") or [])
        reasons_b = list(proj_b.get("active_ventilation_reasons") or [])
        if reasons_a == reasons_b:
            active_ventilation_reasons = reasons_a
        else:
            merged = list(reasons_a)
            for r in reasons_b:
                if r not in merged:
                    merged.append(r)
            active_ventilation_reasons = merged

        windows_out = {"a": proj_a, "b": proj_b}
        legacy_pending, legacy_ids = self._legacy_reconciliation_state(
            conn, farm_n, plot_n)
        ovr_a = self._active_override_conn(conn, farm_n, plot_n,
                                           window_n="a", at=now)
        ovr_b = self._active_override_conn(conn, farm_n, plot_n,
                                           window_n="b", at=now)
        return {
            "resource_key": vent_resource_key(farm_n, plot_n),
            "farm": farm_n,
            "plot": plot_n,
            "window": None,
            "state": "initialized" if (a_init or b_init) else "uninitialized",
            "group": True,
            "windows": windows_out,
            "group_status": group_status,
            "partial_success": bool(a_trusted != b_trusted),
            "partial_failure": bool(a_failed or b_failed),
            "uncertainty": bool(not aggregate_trusted),
            "reported_state": reported_state,
            "reported_quality": reported_quality,
            "last_confirmed_reported_state": _pick("last_confirmed_reported_state")
            if same_known else None,
            "initialization_confirmed": bool(a_init or b_init),
            "initialization_timestamp": initialization_timestamp,
            "last_confirmed_transition_at": last_confirmed_transition_at,
            "last_command_attempt_at": last_command_attempt_at,
            "desired_state": _pick("desired_state") if (a_init and b_init) else None,
            "active_command": active_command,
            "active_command_stale": bool(proj_a["active_command_stale"] or proj_b["active_command_stale"]),
            "awaiting_reconciliation": bool(proj_a["awaiting_reconciliation"] or proj_b["awaiting_reconciliation"]),
            "position_trusted": aggregate_trusted,
            "position_unknown_pending_reconciliation": bool(
                proj_a["position_unknown_pending_reconciliation"]
                or proj_b["position_unknown_pending_reconciliation"]
            ),
            "active_ventilation_reasons": active_ventilation_reasons,
            "state_version": max(int(proj_a.get("state_version") or 0),
                                 int(proj_b.get("state_version") or 0)),
            "policy_identity": _pick("policy_identity") if (a_init and b_init) else None,
            "active_operations": active,
            "last_terminal_operation": last_terminal_operation,
            "initialization_evidence": None,
            # Blocked legacy reconciliation is DATABASE-level truth: it is
            # exposed here (and on every lane projection) so a consistent
            # A/B group is never mistaken for a fully resolved database
            # while a pre-migration operation still awaits reconciliation.
            "legacy_reconciliation_pending": legacy_pending,
            "legacy_blocked_operations": legacy_ids,
            # CP04A additive: effective manual override per window (None
            # when that window has no covering active override).
            "manual_override": {
                "a": (self._override_view(ovr_a, now) if ovr_a else None),
                "b": (self._override_view(ovr_b, now) if ovr_b else None),
            },
        }

    def _project_state_conn(self, conn, key, farm_n, plot_n, *, now,
                            window=None, exclude_operation_id=None):
        """Authoritative state projection over an ALREADY-OPEN snapshot.

        Shared by project_state (its own read transaction) and
        project_operation (one read transaction shared with the
        operation row) so no state calculation is ever duplicated.
        Read-only: never mutates storage, never reconciles.
        """
        state = self._state_row(conn, key)
        legacy_pending, legacy_ids = self._legacy_reconciliation_state(
            conn, farm_n, plot_n)
        ovr_row = self._active_override_conn(conn, farm_n, plot_n,
                                             window_n=window, at=now)
        if state is None:
            return {
                "resource_key": key,
                "farm": farm_n,
                "plot": plot_n,
                "window": window,
                "state": "uninitialized",
                "reported_state": "unknown",
                "reported_quality": "unknown",
                "last_confirmed_reported_state": None,
                "initialization_confirmed": False,
                "initialization_timestamp": None,
                "last_confirmed_transition_at": None,
                "last_command_attempt_at": None,
                "desired_state": None,
                "active_command": None,
                "active_command_stale": False,
                "awaiting_reconciliation": False,
                "position_trusted": False,
                "position_unknown_pending_reconciliation": False,
                "active_ventilation_reasons": None,
                "state_version": 0,
                "policy_identity": None,
                "active_operations": [],
                "last_terminal_operation": None,
                "initialization_evidence": None,
                "legacy_reconciliation_pending": legacy_pending,
                "legacy_blocked_operations": legacy_ids,
                # CP04A additive: effective covering manual override for
                # this lane (legacy lane: always None — outside coverage).
                "manual_override": (
                    self._override_view(ovr_row, now) if ovr_row else None),
            }
        ops = self._row_for_resource(conn, key)
        active = [r for r in ops if r["status"] in NON_TERMINAL_STATES]
        all_ts = []
        for op in ops:
            if exclude_operation_id is not None and op["operation_id"] == exclude_operation_id:
                continue
            all_ts.append(op.get("created_at"))
            for ev in (op.get("events") or []):
                all_ts.append(ev.get("timestamp_utc"))
        candidates = [t for t in all_ts if isinstance(t, str)]
        last_command_attempt_at = max(candidates, key=lambda s: _parse_time(s, "ts")) if candidates else None
        active_command = None
        computed_active = []
        for op in active:
            due = self._op_deadline_exceeded(op, now)
            computed_active.append({
                "operation_id": op["operation_id"],
                "persisted_status": op["status"],
                "status": "expired" if due else op["status"],
                "version": int(op["version"]),
                "desired_state": op["desired_state"],
                "created_at": op["created_at"],
                "due_timeout": due,
            })
        any_due = bool(computed_active and any(a["due_timeout"] for a in computed_active))
        # Position trust (computed, read-only): a persisted reported position
        # may be presented as the trusted CURRENT position only when it is
        # a known state with confirmed quality AND no movement is
        # unresolved. Therefore:
        #   - unknown/uncertain reported position or invalid quality is
        #     never trusted (initialization, lost result, post-movement
        #     failure),
        #   - an in-flight movement (moving/result_pending) is an
        #     unresolved movement and is never trusted until confirmed,
        #   - any overdue operation (computed timeout) is never trusted —
        #     reconciliation is pending.
        # The historical confirmed evidence (last_confirmed_*) is carried
        # separately and is never rewritten by this computation.
        overdue_ops = [a for a in computed_active if a["due_timeout"]]
        post_movement_overdue = [a for a in overdue_ops if a["persisted_status"] in ("moving", "result_pending")]
        position_known = (
            state["reported_state"] in ("open", "closed")
            and state["reported_quality"] == "ok"
        )
        unresolved_movement = any(
            a["persisted_status"] in ("moving", "result_pending")
            for a in computed_active
        )
        position_trusted = (
            position_known and not overdue_ops and not unresolved_movement
        )
        position_unknown_pending_reconciliation = bool(post_movement_overdue)
        if active and not any_due:
            op = active[-1]
            active_command = {
                "command_id": op["operation_id"],
                "event_id": op.get("created_by_event_id"),
                "version": int(op["version"]),
                "version_valid": True,
                "status": op["status"],
                "desired_state": op["desired_state"],
                "created_at": op.get("created_at"),
                "position_before": op.get("previous_reported_state"),
            }
        terminal = [r for r in ops if r["status"] in TERMINAL_STATES]
        last_terminal = None
        if terminal:
            def _terminal_ts(r):
                for key in ("confirmed_at", "expired_at", "failed_at", "cancelled_at"):
                    if r.get(key):
                        try:
                            return _parse_time(r[key], key)
                        except VentSimulationError:
                            pass
                return _parse_time(r.get("created_at"), "created_at") if r.get("created_at") else None
            latest = max(terminal, key=lambda r: (_terminal_ts(r) or datetime.fromtimestamp(0, timezone.utc)))
            last_terminal = {
                "operation_id": latest["operation_id"],
                "status": latest["status"],
                "timestamp": _utc_iso(_terminal_ts(latest)) if _terminal_ts(latest) else None,
            }
        return {
            "resource_key": key,
            "farm": farm_n,
            "plot": plot_n,
            "window": window,
            "state": "initialized",
            "reported_state": state["reported_state"],
            "reported_quality": state["reported_quality"],
            "last_confirmed_reported_state": state.get("last_confirmed_reported_state"),
            "initialization_confirmed": True,
            "initialization_timestamp": state.get("initialization_timestamp"),
            "last_confirmed_transition_at": state.get("last_confirmed_transition_at"),
            "last_command_attempt_at": last_command_attempt_at,
            "desired_state": state.get("desired_state"),
            "active_command": active_command,
            "active_command_stale": any_due,
            "awaiting_reconciliation": any_due,
            "position_trusted": position_trusted,
            "position_unknown_pending_reconciliation": position_unknown_pending_reconciliation,
            "active_ventilation_reasons": state.get("active_ventilation_reasons") or [],
            "state_version": int(state.get("state_version") or 1),
            "policy_identity": state.get("policy_identity"),
            "active_operations": computed_active,
            "last_terminal_operation": last_terminal,
            "initialization_evidence": state.get("initialization_evidence"),
            "legacy_reconciliation_pending": legacy_pending,
            "legacy_blocked_operations": legacy_ids,
            # CP04A additive: effective covering manual override for this
            # lane (legacy lane: always None — outside coverage).
            "manual_override": (
                self._override_view(ovr_row, now) if ovr_row else None),
        }

    @staticmethod
    def _align_fault_position(report, fault):
        """Do not expose a position the same-snapshot fault assessment rejects."""
        report = dict(report)
        if report.get("group") is True:
            report["windows"] = {
                name: VentSimulation._align_fault_position(lane, fault["windows"][name])
                for name, lane in report["windows"].items()
            }
            trusted = [lane["position_trusted"] for lane in report["windows"].values()]
            if fault["confirmed_simulated_position"] is None:
                report["position_trusted"] = False
                report["uncertainty"] = True
                if report["group_status"] in ("consistent", "conflict") and not all(trusted):
                    report["group_status"] = "partial" if sum(trusted) == 1 else "uncertain"
                report["partial_success"] = sum(trusted) == 1
        elif fault["confirmed_simulated_position"] is None:
            report["position_trusted"] = False
        return report

    def safety_snapshot(self, farm=None, plot=None, *, window=None, now=None):
        """Return state and faults from one read transaction and server instant."""
        from services.vent_fault_assessment import _assess_projection
        at = self._now(now)
        key, farm_n, plot_n, window_n = self._key(farm, plot, window)
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN")
            if window_n is None and any(
                self._state_row(conn, vent_resource_key(farm_n, plot_n, name)) is not None
                for name in ("a", "b")
            ):
                report = self._project_group_conn(conn, farm_n, plot_n, now=at)
            else:
                report = self._project_state_conn(conn, key, farm_n, plot_n,
                                                  now=at, window=window_n)
            fault = _assess_projection(self, conn, report, at)
            report = self._align_fault_position(report, fault)
            fault = {**fault, "farm": farm_n, "plot": plot_n, "assessed_at": at.isoformat(),
                     "simulation_only": True, "control_enabled": False,
                     "hardware_actuated": False, "automatic_retry_allowed": False}
            return report, fault

    def controller_input_projection(self, farm=None, plot=None, *, window=None,
                                   now=None, exclude_operation_id=None):
        """Read-only authoritative projection consumed by evaluate_vent_decision.

        Reflects the actual persisted state including active command, timing
        history and attempted-command history — never caller claims, never
        fabricated state. Explicitly propagates the computed-timeout
        awaiting-reconciliation condition (read-only; never mutates).

        Window semantics follow project_state (CP03C-B): ``None`` is the
        group-when-windowed read default; ``'legacy'``/``'a'``/``'b'`` are
        explicit lanes. Lifecycle mutations always project their OWN lane
        over their own transaction (see _controller_projection_from_report).
        """
        report = self.project_state(farm, plot, window=window, now=now,
                                    exclude_operation_id=exclude_operation_id)
        return self._controller_projection_from_report(report)

    def _controller_projection_from_report(self, report):
        """Build the controller input dict from ANY state report.

        Shared by the read-only projection entry point, create_operation and
        start_operation (each over its own snapshot) so no projection logic
        is ever duplicated. Accepts single-window, legacy-lane and group
        aggregate reports alike.
        """
        if report["state"] != "initialized":
            return {
                "reported_state": "unknown",
                "reported_quality": "unknown",
                "last_transition_at": None,
                "initialization_confirmed": False,
                "active_command": None,
                "active_operations": [],
                "awaiting_reconciliation": False,
                "active_command_stale": False,
                "last_command_attempt_at": None,
                "active_ventilation_reasons": None,
                # Position context (CP03C-A review): an uninitialized resource
                # never has a trusted current position.
                "position_trusted": False,
                "last_confirmed_reported_state": None,
                # No state exists: no legacy reconciliation is pending in
                # this scope (CP04A entry gate reads this flag).
                "legacy_reconciliation_pending": False,
            }
        projection = {
            "reported_state": report["reported_state"],
            "reported_quality": report["reported_quality"],
            "initialization_confirmed": True,
            "active_ventilation_reasons": report["active_ventilation_reasons"] or None,
            "active_command": None,
            "awaiting_reconciliation": bool(report.get("awaiting_reconciliation")),
            "active_command_stale": bool(report.get("active_command_stale")),
            "last_command_attempt_at": report.get("last_command_attempt_at"),
            # Position context (CP03C-A review): the server-computed trust
            # flag plus the last confirmed reported position, so evaluation
            # results can distinguish trusted current position from
            # historical reported position.
            "position_trusted": bool(report.get("position_trusted")),
            "last_confirmed_reported_state": report.get("last_confirmed_reported_state"),
            # CP04A entry: same-scope unresolved legacy reconciliation,
            # already scope-filtered by the state report itself — the
            # controller refuses new movement while this is true.
            "legacy_reconciliation_pending": bool(
                report.get("legacy_reconciliation_pending")),
            # Unresolved operations (CP03C-B review B-R2): the full active
            # list travels to the controller so simultaneous operations on
            # BOTH windows can never collapse the interlock (the singular
            # active_command is None when both windows carry one).
            "active_operations": list(report.get("active_operations") or []),
        }
        # Timing history: confirmed movement if any; otherwise the
        # conservative initialization basis (initialization is NOT a confirmed
        # movement — it is only fuel for dwell/anti-chatter).
        timing_basis = report["last_confirmed_transition_at"] or report["initialization_timestamp"]
        projection["last_transition_at"] = timing_basis
        if report["active_command"] is not None and not report["active_command_stale"]:
            projection["active_command"] = {
                "command_id": report["active_command"]["command_id"],
                "event_id": report["active_command"].get("event_id"),
                "version": report["active_command"].get("version"),
                "version_valid": True,
                # The ACTUAL persisted status travels with the projection so
                # pre-movement acknowledgments (awaiting_ack/acknowledged)
                # are never mistaken for unresolved movement downstream
                # (CP03C-B closure finding 2).
                "status": report["active_command"].get("status"),
            }
        return projection

    def project_operation(self, operation_id, *, farm=None, plot=None,
                          window=None, now=None):
        """Read-only single-operation projection for the owning scope (CP03C-A).

        Returns ``None`` when the operation is unknown, belongs to a
        different resource scope, or (CP03C-B review B-R1) is a windowed
        (A/B) operation read without its own explicit window — the HTTP
        boundary turns all of these into ONE controlled 404 detail so a
        caller can never learn whether another resource's (or window's)
        operation exists. Legacy operations remain readable windowlessly.

        Consistency with :meth:`project_state` without any mutation:
          - the stored record is returned verbatim with ``persisted_status``
            (the stored value) alongside a lazily-computed ``status`` (which
            honestly shows ``expired`` once the evidenced deadline has passed)
            and ``due_timeout`` — nothing is silently rewritten by a read,
            no reconciliation event is fabricated,
          - ``position_trusted`` is aligned with the owning lane's fault
            assessment in the same snapshot; ``position_unknown_pending_reconciliation``
            remains the owning scope's computed state-projection value,
          - reading never persists anything and never authorizes movement.

        Single-snapshot rule (CP03C-A review, finding 1): the operation row and
        the owning scope's state projection are read inside ONE ``BEGIN`` read
        transaction on ONE connection while the store lock is held, so a
        concurrent transition can never be observed between the two reads.
        """
        key, farm_n, plot_n, window_n = self._key(farm, plot, window)
        now = self._now(now)
        with self.store._lock, self.store._connect() as conn:
            # One read transaction: operation row + resource-state projection
            # come from the SAME consistent snapshot, and the store lock is
            # held across both reads so no in-process transition can commit
            # in between (deterministic regression test pins this).
            conn.execute("BEGIN")
            op = self._row(conn, operation_id)
            if op is None:
                return None
            try:
                op_scope = scope_of(op["resource_key"])
            except VentContractError:
                return None
            op_window = op_scope.get("window")
            if op_scope.get("farm") != farm_n or op_scope.get("plot") != plot_n:
                # Foreign scope: identical controlled 404 (no existence leak).
                return None
            # CP03C-B review B-R1: reads of windowed (A/B) operations
            # REQUIRE the explicit window — a missing or wrong window is
            # rejected exactly like an unknown/foreign operation (one
            # controlled 404 detail; the documented explicit-window
            # requirement). Legacy operations keep their windowless read
            # path ('legacy' and None both address the window-less lane).
            want = None if window_n in (None, "legacy") else window_n
            if op_window != want:
                return None
            persisted_status = op["status"]
            due = False
            if persisted_status not in TERMINAL_STATES:
                due = self._op_deadline_exceeded(op, now)
            view = dict(op)
            view["persisted_status"] = persisted_status
            view["status"] = "expired" if due else persisted_status
            view["due_timeout"] = due
            # Shared helper — the same state calculation project_state uses,
            # over the already-open snapshot (no second connection, no second
            # snapshot, no duplicated state logic). The projection is keyed
            # by the operation's OWN stored resource identity (never the
            # caller's possibly-windowless key) so the position/trust facts
            # always come from the owning lane.
            state = self._project_state_conn(
                conn, op["resource_key"], farm_n, plot_n, now=now,
                window=op_window,
            )
            # Reuse the same lane assessment and alignment as state/evaluate,
            # on this connection and snapshot, after ownership is verified.
            from services.vent_fault_assessment import _assess_lane
            fault = _assess_lane(self, conn, state, now)
            state = self._align_fault_position(state, fault)
            # Echo the operation's OWN lane (now guaranteed to match the
            # enforced explicit window; legacy operations echo None).
            view["window"] = op_window
            view["position_trusted"] = bool(state.get("position_trusted"))
            view["position_unknown_pending_reconciliation"] = bool(
                state.get("position_unknown_pending_reconciliation")
            )
            return view

    # ---- server-authoritative creation ---------------------------------
    # ------------------------------------------------------------------
    # CP04A — persistent manual override lifecycle (increment 2)
    # ------------------------------------------------------------------

    @staticmethod
    def _override_view(row, now):
        """Read-only override projection with clock-derived effective status.

        Stored status is 'active' or 'released' (audit-preserved); the
        effective 'expired' state is derived from the durable expires_at
        against the caller's clock, so restart recovery needs no sweeper
        and no row is ever rewritten to learn that time passed.
        """
        status = row["status"]
        if status == "active" and now >= _parse_time(row["expires_at"],
                                                     "expires_at"):
            status = "expired"
        return {
            "override_id": row["override_id"],
            "farm": row["farm"],
            "plot": row["plot"],
            "scope": row["scope"],
            "requested_position": row["requested_position"],
            "operator": row["operator"],
            "reason": row["reason"],
            "status": status,
            "version": row["version"],
            "duration_s": row["duration_s"],
            "activated_at": row["activated_at"],
            "expires_at": row["expires_at"],
            "released_at": row["released_at"],
            "created_by_event_id": row["created_by_event_id"],
            # Provisional simulation policy: declared context only — an
            # override NEVER enables hardware actuation.
            "control_enabled": False,
            "hardware_actuated": False,
        }

    @staticmethod
    def _override_opt_in(simulation, simulation_confirmed, action):
        if simulation is not True or simulation_confirmed is not True:
            raise VentSimulationError(
                f"override {action} requires explicit simulation=True and "
                "simulation_confirmed=True double opt-in")

    @staticmethod
    def _override_event_id(event_id):
        if not isinstance(event_id, str) or not event_id.strip():
            raise VentSimulationError("event_id must be a non-empty string")
        return event_id.strip()

    @staticmethod
    def _override_covers_window(scope, window_n):
        """Does an override scope cover a windowed target lane?

        'group' covers both A and B; a window override covers exactly its
        window. The legacy lane is deliberately outside override coverage
        (documented CP04A scope rule).
        """
        if window_n not in ("a", "b"):
            return False
        return scope == "group" or scope == window_n

    def _active_override_conn(self, conn, farm_n, plot_n, *, window_n, at):
        """Effective (stored-active AND not expired) override covering the
        window target, or None. Overlapping activations are rejected, so
        any covering row is authoritative.

        CP04A-R2: expiry is decided with CHRONOLOGICAL parsed-datetime
        comparisons (never lexicographic string compares), so
        fractional-second boundaries are exact — at == expires_at counts
        as expired, one microsecond earlier counts as active.
        """
        rows = conn.execute(
            """SELECT * FROM vent_overrides
               WHERE farm=? AND plot=? AND status='active'""",
            (farm_n, plot_n)).fetchall()
        for row in rows:
            if at >= _parse_time(row["expires_at"], "expires_at"):
                continue
            if self._override_covers_window(row["scope"], window_n):
                return row
        return None

    def _require_authorizing_override(self, conn, *, override_id, farm_n,
                                      plot_n, window_n, at):
        """Resolve and validate the override binding for a manual movement."""
        if not isinstance(override_id, str) or not override_id.strip():
            raise VentSimulationError(
                "manual_override_id must be a non-empty string")
        row = conn.execute(
            "SELECT * FROM vent_overrides WHERE override_id=?",
            (override_id.strip(),)).fetchone()
        if row is None:
            raise VentSimulationError(
                f"unknown override {override_id.strip()!r}")
        if row["farm"] != farm_n or row["plot"] != plot_n:
            # CP04A-R3: unknown AND foreign-scope override ids are
            # indistinguishable — ONE controlled detail, never foreign
            # farm/plot data (manual operation creation included).
            raise VentSimulationError(
                f"unknown override {override_id.strip()!r}")
        if not self._override_covers_window(row["scope"], window_n):
            raise VentSimulationError(
                f"unknown override {override_id.strip()!r}")
        if (row["status"] != "active"
                or at >= _parse_time(row["expires_at"], "expires_at")):
            effective = self._override_view(row, at)["status"]
            raise VentSimulationError(
                f"override {row['override_id']!r} is {effective} — expired or "
                "released authority permits no new movement")
        return row

    def _override_scope_state_keys(self, farm_n, plot_n, covered):
        """State keys of the overlapped windowed lanes (scope-exact)."""
        keys = []
        with self.store._connect() as conn:
            rows = conn.execute(
                "SELECT resource_key FROM vent_simulation_states").fetchall()
        for row in rows:
            try:
                sc = scope_of(row["resource_key"])
            except VentContractError:
                continue
            if (sc.get("farm") == farm_n and sc.get("plot") == plot_n
                    and sc.get("window") in covered):
                keys.append(row["resource_key"])
        return keys

    def _override_replay_or_none(self, conn, *, event_id, fingerprint,
                                 intent_fn, override_id, at, kind):
        """Idempotency decision from the durable event record (CP04A-R2).

        Returns the duplicate replay view — original activation, expiry
        and release timestamps preserved — when the stored event encodes
        the same canonical client intent; raises when the same event_id
        carries changed intent; returns None when no prior event exists.
        """
        prior = conn.execute(
            "SELECT payload, version FROM vent_override_events WHERE event_id=?",
            (event_id,)).fetchone()
        if prior is None:
            return None
        try:
            stored = json.loads(prior["payload"])
        except Exception as exc:
            raise VentSimulationError(
                f"stored override event payload for {event_id!r} "
                "is unreadable") from exc
        matches = _override_event_matches(stored, fingerprint, intent_fn)
        # Before R3 a release could omit expected_version. A retry now must
        # provide the version consumed by that historical event. Compare
        # against that version without changing the stored payload.
        request = stored.get("request") if isinstance(stored, dict) else None
        if (not matches and kind == "release" and isinstance(request, dict)
                and not any(k in request for k in ("farm", "plot", "scope"))
                and request.get("expected_version") is None):
            legacy_intent = intent_fn(request)
            legacy_intent["expected_version"] = prior["version"] - 1
            matches = _fingerprint(legacy_intent) == fingerprint
        if matches:
            row = conn.execute(
                "SELECT * FROM vent_overrides WHERE override_id=?",
                (override_id,)).fetchone()
            if row is None:
                raise VentSimulationError(
                    f"stored override {kind} event references "
                    "a missing override")
            return {**self._override_view(row, at), "duplicate": True}
        raise VentSimulationError(
            f"event_id {event_id!r} is already recorded with a "
            f"different override {kind} payload; refusing to overwrite "
            f"inconsistent {kind} data")

    def activate_override(self, *, farm, plot, window, requested_position,
                          operator, reason, duration_s, event_id,
                          now=None, simulation=False,
                          simulation_confirmed=False):
        """Activate a persistent manual override (CP04A).

        Explicit double opt-in, EXPLICIT scope ('a'/'b'/'group' — a
        windowless request is rejected, never silently expanded to both
        windows), bounded duration (provisional simulation policy),
        declared operator identity (simulation context, NOT authenticated
        authorization), idempotent replay by event_id, at most one active
        override per normalized scope, and one transactional insert of
        state + audit event. Never issues any physical command.
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle',
                                farm=farm,
                                plot=plot,
                                window=window,
                                requested_position=requested_position,
                                operator=operator,
                                reason=reason,
                                duration_s=duration_s,
                                event_id=event_id,
                                now=now,
                                simulation=simulation,
                                simulation_confirmed=simulation_confirmed,
                                )
        self._override_opt_in(simulation, simulation_confirmed, "activation")
        try:
            scope_n = normalize_override_scope(window)
            position = validate_desired_state(requested_position,
                                              field="requested_position")
            operator_n = validate_override_text(
                operator, field="operator",
                max_len=VENT_OVERRIDE_OPERATOR_MAX_LEN)
            reason_n = validate_override_text(
                reason, field="reason", max_len=VENT_OVERRIDE_REASON_MAX_LEN)
            duration = validate_override_duration(duration_s)
        except VentContractError as exc:
            raise VentSimulationError(str(exc)) from exc
        event_id = self._override_event_id(event_id)
        farm_n, plot_n = _norm_scope(farm, plot)
        at = self._now(now)
        ts = _utc_iso(at)
        expires_ts = _utc_iso(at + timedelta(seconds=duration))
        override_id = f"vent-ovr-{event_id}"
        request = {
            "event_id": event_id,
            "farm": farm_n,
            "plot": plot_n,
            "scope": scope_n,
            "requested_position": position,
            "operator": operator_n,
            "reason": reason_n,
            "duration_s": duration,
            "activated_at": ts,
            "expires_at": expires_ts,
            "simulation": True,
            "simulation_confirmed": True,
        }
        # Canonical client intent only (CP04A-R2): server audit timestamps
        # are stored for the record but never part of the fingerprint, so
        # identical requests retried later stay idempotent.
        fingerprint = _fingerprint(_override_activation_intent(request))
        # CP04A-R2: decide idempotency from the durable event record
        # FIRST — a delayed identical replay (or a changed-intent
        # refusal) must never trigger unrelated reconciliation side
        # effects in the overlapped lanes.
        with self.store._lock, self.store._connect() as conn:
            if conn.in_transaction:
                conn.commit()
            replay = self._override_replay_or_none(
                conn, event_id=event_id, fingerprint=fingerprint,
                intent_fn=_override_activation_intent,
                override_id=override_id, at=at, kind="activation")
        if replay is not None:
            return replay
        # Reconcile deadlines in the overlapped lanes first (cancel's
        # pattern): overdue pre-movement operations terminalize honestly
        # BEFORE the activation transaction classifies them.
        covered = ("a", "b") if scope_n == "group" else (scope_n,)
        for state_key in self._override_scope_state_keys(farm_n, plot_n,
                                                         covered):
            self._reconcile_persisted(state_key, at)
        with self.store._lock, self.store._connect() as conn:
            if conn.in_transaction:
                conn.commit()
            conn.execute("BEGIN IMMEDIATE")
            try:
                # Re-check inside the transaction (race safety) with the
                # same canonical-intent comparison (CP04A-R2).
                replay = self._override_replay_or_none(
                    conn, event_id=event_id, fingerprint=fingerprint,
                    intent_fn=_override_activation_intent,
                    override_id=override_id, at=at, kind="activation")
                if replay is not None:
                    conn.commit()
                    return replay
                # Deterministic overlap rule (CP04A): 'group' overlaps
                # everything on the plot; 'a' and 'b' are disjoint windows.
                # Effective (not-expired) selection uses CHRONOLOGICAL
                # parsed-datetime comparisons — never lexicographic
                # string compares — so fractional-second expiry
                # boundaries evaluate exactly (CP04A-R2).
                overlapping = conn.execute(
                    """SELECT override_id, scope, expires_at
                       FROM vent_overrides
                       WHERE farm=? AND plot=? AND status='active'
                         AND (scope=? OR scope='group' OR ?='group')""",
                    (farm_n, plot_n, scope_n, scope_n)).fetchall()
                overlapping = [
                    other for other in overlapping
                    if at < _parse_time(other["expires_at"], "expires_at")]
                if overlapping:
                    other = overlapping[0]
                    raise VentSimulationError(
                        f"overlapping manual override {other['override_id']!r} "
                        f"(scope={other['scope']!r}) is active for "
                        f"(farm={farm_n!r}, plot={plot_n!r}); incompatible "
                        "scopes cannot coexist (group overlaps every window; "
                        "windows a and b are disjoint)")

                # Classify pre-existing operations in the overlapped lanes.
                covered = ("a", "b") if scope_n == "group" else (scope_n,)
                candidates = conn.execute(
                    """SELECT operation_id, resource_key, status
                       FROM vent_simulation_operations
                       WHERE status IN (?,?,?,?)""",
                    NON_TERMINAL_STATES).fetchall()
                in_flight, pre_movement = [], []
                for row in candidates:
                    try:
                        op_scope = scope_of(row["resource_key"])
                    except VentContractError:
                        continue
                    if (op_scope.get("farm") != farm_n
                            or op_scope.get("plot") != plot_n
                            or op_scope.get("window") not in covered):
                        continue
                    if row["status"] in ("moving", "result_pending"):
                        in_flight.append(row["operation_id"])
                    else:
                        pre_movement.append(row["operation_id"])
                if in_flight:
                    # Never pretend to stop a moving operation: activation
                    # is honestly DEFERRED until it terminalizes.
                    raise VentSimulationError(
                        "override activation deferred: operation(s) "
                        + ", ".join(repr(op_id)
                                    for op_id in sorted(in_flight))
                        + " are in-flight (moving/result_pending) in the "
                        "overlapped scope; their movement must terminalize "
                        "honestly first — no movement is ever pretended "
                        "stopped")
                # Atomically invalidate conflicting PRE-movement automatic
                # ops (awaiting_ack/acknowledged) inside this transaction.
                for op_id in sorted(pre_movement):
                    op_rec = self._row(conn, op_id)
                    op_key = op_rec["resource_key"]
                    op_sc = scope_of(op_key)
                    op_version = int(op_rec["version"])
                    sup_event = f"{event_id}:supersede:{op_id}"
                    intent_payload = {
                        "reason": "superseded by manual override activation",
                        "override_id": override_id,
                    }
                    op_rec, sup_dup = self._transition_common(
                        conn, farm_n=op_sc["farm"], plot_n=op_sc["plot"],
                        key=op_key, at=at, event_id=sup_event,
                        operation_id=op_id, event_type="cancel",
                        intent_payload=intent_payload,
                        expected_version_int=op_version)
                    if sup_dup:
                        raise VentSimulationError(
                            f"supersede event for {op_id!r} already recorded "
                            "with different semantics")
                    self._commit_transition(
                        conn, op=op_rec, status_before=op_rec["status"],
                        to_status="cancelled", expected_version=op_version,
                        event_id=sup_event, event_type="cancel", at=at,
                        updates={"cancelled_at": ts,
                                 "cancellation_reason": intent_payload["reason"]},
                        state_updates={
                            "active_command_identity": None,
                            "desired_state": None,
                            "state_version": state_version_for(conn, op_key) + 1,
                        },
                        intent_payload=intent_payload, outcome="cancelled")
                payload = {"fingerprint": fingerprint, "request": request}
                payload_json = json.dumps(payload, sort_keys=True,
                                          ensure_ascii=False, allow_nan=False)
                conn.execute(
                    """INSERT INTO vent_overrides
                       (override_id, farm, plot, scope, requested_position,
                        operator, reason, status, version, duration_s,
                        activated_at, expires_at, released_at,
                        created_by_event_id, payload)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (override_id, farm_n, plot_n, scope_n, position,
                     operator_n, reason_n, "active", 1, duration,
                     ts, expires_ts, None, event_id, payload_json))
                conn.execute(
                    """INSERT INTO vent_override_events
                       (event_id, override_id, event_type, version, at,
                        payload)
                       VALUES (?,?,?,?,?,?)""",
                    (event_id, override_id, "activate", 1, ts, payload_json))
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            row = conn.execute(
                "SELECT * FROM vent_overrides WHERE override_id=?",
                (override_id,)).fetchone()
            return {**self._override_view(row, at), "duplicate": False}

    def release_override(self, *, override_id, event_id, farm, plot, window,
                         expected_version, now=None, operator=None,
                         simulation=False, simulation_confirmed=False):
        """Release an active override (CP04A) — versioned, idempotent,
        scope-isolated (CP04A-R3).

        Only an EFFECTIVELY ACTIVE override (stored active AND not past
        expires_at) may be released; expired authority permits no new
        movement and is not pretend-released here. The declared farm,
        plot and scope must EXACTLY match the stored row — checked
        inside the authoritative transaction, with unknown and
        foreign-scope ids indistinguishable. The transition bumps the
        version optimistically, records the audit event, and keeps the
        original activation payload forever.
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle',
                                override_id=override_id,
                                event_id=event_id,
                                farm=farm,
                                plot=plot,
                                window=window,
                                expected_version=expected_version,
                                now=now,
                                operator=operator,
                                simulation=simulation,
                                simulation_confirmed=simulation_confirmed,
                                )
        self._override_opt_in(simulation, simulation_confirmed, "release")
        override_id = override_id.strip() if isinstance(override_id, str) else ""
        if not override_id:
            raise VentSimulationError("override_id must be a non-empty string")
        event_id = self._override_event_id(event_id)
        try:
            farm_n, plot_n = _norm_scope(farm, plot)
            scope_n = normalize_override_scope(window)
        except VentContractError as exc:
            raise VentSimulationError(str(exc)) from exc
        if operator is not None:
            try:
                operator = validate_override_text(
                    operator, field="operator",
                    max_len=VENT_OVERRIDE_OPERATOR_MAX_LEN)
            except VentContractError as exc:
                raise VentSimulationError(str(exc)) from exc
        expected_version = _strict_version(expected_version)
        at = self._now(now)
        ts = _utc_iso(at)
        request = {
            "event_id": event_id,
            "override_id": override_id,
            "farm": farm_n,
            "plot": plot_n,
            "scope": scope_n,
            "operator": operator,
            "expected_version": expected_version,
            "released_at": ts,
            "simulation": True,
            "simulation_confirmed": True,
        }
        # Canonical client intent only (CP04A-R2/R3): server audit
        # timestamps and the scope gate fields are stored but never
        # fingerprinted, so an identical release retried later — after
        # restart or while the override is already released — replays
        # idempotently with the ORIGINAL released_at preserved (and
        # pre-R3 historical payloads keep matching).
        fingerprint = _fingerprint(_override_release_intent(request))
        with self.store._lock, self.store._connect() as conn:
            if conn.in_transaction:
                conn.commit()
            conn.execute("BEGIN IMMEDIATE")
            try:
                # CP04A-R3: exact normalized farm/plot/scope matching is
                # decided FIRST, inside this authoritative transaction —
                # unknown and foreign-scope ids raise the SAME
                # controlled detail, before any replay/status logic.
                row = conn.execute(
                    "SELECT * FROM vent_overrides WHERE override_id=?",
                    (override_id,)).fetchone()
                if row is None:
                    raise VentSimulationError(
                        f"unknown override {override_id!r}")
                if (row["farm"] != farm_n or row["plot"] != plot_n
                        or row["scope"] != scope_n):
                    raise VentSimulationError(
                        f"unknown override {override_id!r}")
                # Idempotency from the durable event record with the
                # canonical-intent comparison (CP04A-R2).
                replay = self._override_replay_or_none(
                    conn, event_id=event_id, fingerprint=fingerprint,
                    intent_fn=_override_release_intent,
                    override_id=override_id, at=at, kind="release")
                if replay is not None:
                    conn.commit()
                    return replay
                if row["status"] == "released":
                    raise VentSimulationError(
                        f"override {override_id!r} is already released "
                        "(released_at={row['released_at']!r})")
                if at >= _parse_time(row["expires_at"], "expires_at"):
                    raise VentSimulationError(
                        f"override {override_id!r} expired at "
                        f"{row['expires_at']!r}; expired authority cannot "
                        "be released or used for new movement")
                if (expected_version is not None
                        and int(row["version"]) != expected_version):
                    raise VentSimulationError(
                        f"override {override_id!r} version "
                        f"{row['version']} does not match expected_version "
                        f"{expected_version}")
                expected_version = int(row["version"])
                new_version = expected_version + 1
                updated = conn.execute(
                    """UPDATE vent_overrides
                       SET status='released', version=?, released_at=?
                       WHERE override_id=? AND version=? AND status='active'""",
                    (new_version, ts, override_id, expected_version))
                if updated.rowcount != 1:
                    raise VentSimulationError(
                        f"override {override_id!r} was modified concurrently "
                        "(version mismatch); retry with the current version")
                payload = {"fingerprint": fingerprint, "request": request}
                payload_json = json.dumps(payload, sort_keys=True,
                                          ensure_ascii=False, allow_nan=False)
                conn.execute(
                    """INSERT INTO vent_override_events
                       (event_id, override_id, event_type, version, at,
                        payload)
                       VALUES (?,?,?,?,?,?)""",
                    (event_id, override_id, "release", new_version, ts,
                     payload_json))
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            row = conn.execute(
                "SELECT * FROM vent_overrides WHERE override_id=?",
                (override_id,)).fetchone()
            return {**self._override_view(row, at), "duplicate": False}

    def get_override(self, override_id, *, now=None):
        """Read-only single override projection (restart-safe derivation)."""
        if not isinstance(override_id, str) or not override_id.strip():
            raise VentSimulationError("override_id must be a non-empty string")
        at = self._now(now)
        with self.store._connect() as conn:
            row = conn.execute(
                "SELECT * FROM vent_overrides WHERE override_id=?",
                (override_id.strip(),)).fetchone()
            if row is None:
                raise VentSimulationError(
                    f"unknown override {override_id.strip()!r}")
            return self._override_view(row, at)

    def list_overrides(self, *, farm=None, plot=None, scope=None, now=None):
        """Read-only override listing filtered by normalized scope."""
        at = self._now(now)
        clauses = []
        params = []
        if farm is not None or plot is not None:
            farm_n, plot_n = _norm_scope(farm, plot)
            clauses.append("farm=? AND plot=?")
            params.extend([farm_n, plot_n])
        if scope is not None:
            try:
                scope_n = normalize_override_scope(scope)
            except VentContractError as exc:
                raise VentSimulationError(str(exc)) from exc
            clauses.append("scope=?")
            params.append(scope_n)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self.store._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM vent_overrides" + where
                + " ORDER BY activated_at, override_id",
                tuple(params)).fetchall()
            return [self._override_view(row, at) for row in rows]

    def create_operation(
        self,
        *,
        event_id,
        farm,
        plot,
        crop,
        stage,
        environment,
        air_t,
        air_rh,
        outside_t=None,
        outside_rh=None,
        weather_safety,
        desired_state=None,
        window=None,
        manual_override_id=None,
        now=None,
        simulation=None,
        simulation_confirmed=None,
    ):
        """Create a persistent simulated vent operation.

        Dual-window (CP03C-B): ``window`` targets ONE lane — None/'legacy'
        is the legacy lane (authorizes NO physical window), 'a'/'b'
        authorizes exactly that window. A legacy request can never authorize
        movement of both windows; shared greenhouse demand comes from the
        same Rule 3 evaluation, while position/dwell gates use the TARGET
        lane's own state.

        Server-authoritative recomputation through the actual Rule 3 controller
        and persisted authoritative state. No caller-supplied Rule 3 result,
        authoritative state, profile files, or safety-approval flags may grant
        eligibility. Callers may express a requested desired state; it must
        match the server-derived recommendation. Immutable authorization
        snapshot is bound to the resource, crop/stage context, intended
        desired state, previous reported state/version, relevant climate
        evidence, effective policy, weather safety context, decision identity,
        creation time and expiry constraints. Never a public endpoint.
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle', event_id=event_id, farm=farm, plot=plot,
                                crop=crop, stage=stage, environment=environment, air_t=air_t,
                                air_rh=air_rh, outside_t=outside_t, outside_rh=outside_rh,
                                weather_safety=weather_safety, desired_state=desired_state,
                                window=window, manual_override_id=manual_override_id, now=now,
                                simulation=simulation, simulation_confirmed=simulation_confirmed)
        _require_opt_in(simulation, simulation_confirmed, field="create_operation")
        event_id = _require_client_event_id(event_id)
        if not isinstance(crop, str) or not crop.strip():
            raise VentSimulationError("crop is required")
        crop = crop.strip()
        if not isinstance(stage, str) or not stage.strip():
            raise VentSimulationError("stage is required")
        stage = stage.strip()
        if not isinstance(environment, str) or environment not in ("open_field", "greenhouse"):
            raise VentSimulationError("environment must be 'open_field' or 'greenhouse'")
        if desired_state is not None:
            try:
                desired_state = validate_desired_state(desired_state, field="desired_state")
            except VentContractError as exc:
                raise VentSimulationError(str(exc)) from exc
        if not isinstance(weather_safety, dict) or not weather_safety:
            raise VentSimulationError("explicit weather_safety evidence is required")

        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        key = vent_resource_key(farm_n, plot_n, window_n)
        at = self._now(now)
        ts = _utc_iso(at)

        self._reconcile_persisted(key, at)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")

            intent = {
                "event_type": "create",
                "resource_key": key,
                "farm": farm_n, "plot": plot_n,
                "crop": crop.lower(), "stage": stage.lower(), "environment": environment,
                "desired_state": desired_state,
                "manual_override_id": manual_override_id,
                "simulation": True, "simulation_confirmed": True,
                "evidence": {
                    "air_t": _canonical_evidence(_reading_to_dict(air_t)),
                    "air_rh": _canonical_evidence(_reading_to_dict(air_rh)),
                    "outside_t": _canonical_evidence(_reading_to_dict(outside_t)),
                    "outside_rh": _canonical_evidence(_reading_to_dict(outside_rh)),
                },
                "weather_safety": _canonical_evidence(weather_safety),
            }
            create_fingerprint = _fingerprint(intent)

            existing = conn.execute(
                "SELECT event_id, operation_id, resource_key, payload FROM vent_simulation_events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing is not None:
                stored = json.loads(existing["payload"] or "{}")
                stored_intent = {
                    "event_type": "create",
                    # STORED identity (CP03C-B): a create event id recorded
                    # for window A can never replay-match window B.
                    "resource_key": existing["resource_key"],
                    "farm": stored.get("farm"), "plot": stored.get("plot"),
                    "crop": stored.get("crop"), "stage": stored.get("stage"),
                    "environment": stored.get("environment"),
                    "desired_state": stored.get("requested_desired_state"),
                    "manual_override_id": stored.get("manual_override_id"),
                    "simulation": True, "simulation_confirmed": True,
                    "evidence": stored.get("evidence"),
                    "weather_safety": stored.get("weather_safety"),
                }
                if _fingerprint(stored_intent) == create_fingerprint:
                    op = self._row(conn, existing["operation_id"]) if existing["operation_id"] else None
                    if op is not None:
                        return {**op, "duplicate": True,
                                "event_recorded": {"duplicate": True, "note": "identical create replay"}}
                    raise VentSimulationError("stored create event references a missing operation")
                raise VentSimulationError(
                    f"event_id {event_id!r} is already recorded with a different create payload; "
                    "refusing to overwrite inconsistent create data"
                )

            active = self._active_operations(conn, key)
            if active:
                raise VentSimulationError(
                    f"an incompatible active vent simulation operation {active[0]['operation_id']!r} "
                    f"already exists for this resource (status={active[0]['status']!r}); "
                    "fail or cancel it first"
                )

            state = self._state_row(conn, key)
            if state is None:
                raise VentSimulationError(
                    f"vent state for {key!r} is not initialized; no lifecycle operation may be created"
                )
            reported_state = state["reported_state"]
            if reported_state not in ("open", "closed"):
                raise VentSimulationError(
                    f"vent state for {key!r} is not initialized to a known position "
                    f"(reported_state={reported_state!r}); no lifecycle operation may be created"
                )

            # CP04A entry gate: an unresolved pre-migration legacy operation
            # in the SAME (farm, plot) scope must be explicitly reconciled
            # before ANY new movement is authorized there. Scope-exact by
            # construction (the helper filters on normalized scope), so
            # unrelated farms/plots are never blocked.
            pending_legacy, legacy_ids = self._legacy_reconciliation_state(
                conn, farm_n, plot_n)
            if pending_legacy:
                raise VentSimulationError(
                    "same-scope legacy vent operation(s) "
                    + ", ".join(repr(op_id) for op_id in legacy_ids)
                    + " remain pending explicit reconciliation; refusing to "
                    "authorize new movement in this scope until they are "
                    "terminalized (fail or cancel)"
                )

            # CP04A authority: automatic movement is refused while an
            # effective manual override covers this target lane; a manual
            # operation instead REQUIRES its binding override (id + version,
            # effective status, exact scope coverage).
            override_row = None
            if manual_override_id is None:
                covering = self._active_override_conn(
                    conn, farm_n, plot_n, window_n=window_n, at=at)
                if covering is not None:
                    raise VentSimulationError(
                        f"scope (farm={farm_n!r}, plot={plot_n!r}, "
                        f"window={window_n!r}) is under manual override "
                        f"{covering['override_id']!r} until "
                        f"{covering['expires_at']}; automatic movement is not "
                        "authorized in this scope (the automatic advisory "
                        "remains available)")
            else:
                override_row = self._require_authorizing_override(
                    conn, override_id=manual_override_id, farm_n=farm_n,
                    plot_n=plot_n, window_n=window_n, at=at)

            # Server-authoritative recomputation — no caller claims.
            # Rule 3 day/night targets use the trusted farm timezone (UTC as
            # documented fallback), derived from the same server time as the
            # reference_now passed to the controller — one consistent clock.
            # The state projection is read over THIS transaction's snapshot
            # (same connection — single consistent read, CP03C-A finding 1
            # carried into the dual-window lane), and the decision is
            # evaluated for the TARGET lane's position/dwell gates while the
            # climate/Rule 3 demand stays shared greenhouse demand.
            report = self._project_state_conn(conn, key, farm_n, plot_n,
                                              now=at, window=window_n)
            projection = self._controller_projection_from_report(report)
            local_dt = _local_daypart_dt(at, farm_n)
            try:
                decision = evaluate_vent_decision(
                    crop=crop, stage=stage, local_dt=local_dt, environment=environment,
                    air_t=air_t, air_rh=air_rh,
                    outside_t=outside_t, outside_rh=outside_rh,
                    reported_state=projection,
                    weather_safety=weather_safety,
                    farm=farm_n, plot=plot_n, window=window_n,
                    reference_now=at,
                )
            except VentContractError as exc:
                raise VentSimulationError(str(exc)) from exc
            except Exception as exc:
                raise VentSimulationError(f"vent decision evaluation failed: {exc}") from exc

            status = decision.get("status")
            if override_row is None:
                if status not in ("recommend_open", "recommend_close"):
                    raise VentSimulationError(
                        f"vent decision is not an eligible movement recommendation "
                        f"(status={status!r}); cannot authorize a lifecycle operation"
                    )
                proposed = decision.get("proposed_movement") or {}
                server_desired = proposed.get("to")
                if server_desired not in ("open", "closed"):
                    raise VentSimulationError("vent decision has no valid movement recommendation")
                if desired_state is not None and desired_state != server_desired:
                    raise VentSimulationError(
                        f"requested desired_state {desired_state!r} does not match the server-derived "
                        f"recommendation {server_desired!r}"
                    )
                if server_desired == reported_state:
                    raise VentSimulationError(
                        f"server-derived recommendation {server_desired!r} is already the confirmed reported "
                        "position; no movement is authorized"
                    )
            else:
                # Manual (CP04A): the override supersedes the automatic
                # recommendation/demand, but NEVER hard safety.
                if decision.get("safety_blocked") is not False:
                    raise VentSimulationError(
                        "manual movement refused — hard safety not satisfied: "
                        + ("; ".join(decision.get("safety_reasons") or [])
                           or "safety verdict unavailable"))
                server_desired = override_row["requested_position"]
                if desired_state is not None and desired_state != server_desired:
                    raise VentSimulationError(
                        f"requested desired_state {desired_state!r} does not match the "
                        f"override's requested position {server_desired!r}"
                    )
                if server_desired == reported_state:
                    raise VentSimulationError(
                        f"override's requested position {server_desired!r} is already "
                        "the confirmed reported position; no movement is authorized"
                    )

            self._require_fault_safe_position(conn, report, at)
            effective_policy = decision.get("policy") or {}
            timing = effective_policy.get("timing") if isinstance(effective_policy, dict) else None
            if not isinstance(timing, dict):
                raise VentSimulationError(
                    "validated effective policy has no nested timing contract; refusing to pin deadlines"
                )
            def _require_timing(key):
                value = timing.get(key)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise VentSimulationError(f"validated timing contract entry {key!r} is missing or not a number")
                if not math.isfinite(float(value)) or float(value) <= 0:
                    raise VentSimulationError(f"validated timing contract entry {key!r} must be a positive finite number")
                return float(value)
            pinned_acknowledgment = _require_timing("acknowledgment_deadline_s")
            pinned_movement = _require_timing("movement_deadline_s")
            pinned_result = _require_timing("result_deadline_s")
            evidence_snapshot = {
                "measurement_safety": _canonical_evidence(decision.get("measurement_safety")),
                "humidity_diagnostics": _canonical_evidence(decision.get("humidity_diagnostics")),
                "weather_safety": _canonical_evidence(weather_safety),
                "active_ventilation_reasons": list(decision.get("active_ventilation_reasons") or []),
                "rule3_factors": _canonical_evidence(decision.get("rule3_factors")),
                "humidity_demand": bool(decision.get("humidity_demand")),
                "temperature_demand": bool(decision.get("temperature_demand")),
            }
            snapshot = {
                "schema_version": VENT_SIMULATION_SCHEMA_VERSION,
                "resource_key": key,
                "farm": farm_n,
                "plot": plot_n,
                "crop": crop.lower(),
                "stage": stage.lower(),
                "environment": environment,
                "intended_desired_state": server_desired,
                "previous_reported_state": reported_state,
                "previous_state_version": int(state["state_version"]),
                "relevant_climate_evidence": evidence_snapshot,
                "effective_policy": _canonical_evidence(effective_policy),
                "weather_safety": _canonical_evidence(weather_safety),
                "decision_identity": _fingerprint({
                    "resource_key": key,
                    "crop": crop.lower(),
                    "stage": stage.lower(),
                    "desired_state": server_desired,
                    "active_ventilation_reasons": decision.get("active_ventilation_reasons"),
                    "previous_state_version": int(state["state_version"]),
                    "policy_version": effective_policy.get("version"),
                }),
                "created_at": ts,
                "expiry_constraints": {
                    "acknowledgment_deadline_s": pinned_acknowledgment,
                    "movement_start_deadline_s": MOVEMENT_START_DEADLINE_S,
                    "movement_deadline_s": pinned_movement,
                    "result_deadline_s": pinned_result,
                },
                "authoring": "server_recomputed_vent_decision",
                "simulation": True,
                "simulation_confirmed": True,
            }
            if override_row is not None:
                snapshot["manual_override"] = {
                    "override_id": override_row["override_id"],
                    "override_version": int(override_row["version"]),
                    "scope": override_row["scope"],
                    "requested_position": override_row["requested_position"],
                }

            op = {
                "operation_id": f"vent-op-{event_id}",
                "resource_key": key,
                "farm": farm_n,
                "plot": plot_n,
                "crop": crop.lower(),
                "stage": stage.lower(),
                "environment": environment,
                "status": "awaiting_ack",
                "version": 1,
                "desired_state": server_desired,
                "previous_reported_state": reported_state,
                "created_by_event_id": event_id,
                "created_at": ts,
                "ack_at": None,
                "movement_started_at": None,
                "result_pending_at": None,
                "confirmed_at": None,
                "expired_at": None,
                "failed_at": None,
                "cancelled_at": None,
                "authorization_snapshot": snapshot,
                "evidence": intent.get("evidence"),
                "events": [],
            }
            if override_row is not None:
                op["manual"] = True
                op["override_id"] = override_row["override_id"]
                op["override_version"] = int(override_row["version"])
            create_event = {
                "event_id": event_id,
                "event_type": "create",
                "operation_id": op["operation_id"],
                "resource_key": key,
                "expected_version": 1,
                "timestamp_utc": ts,
                "outcome": "created",
                "payload": {
                    "operation_id": op["operation_id"],
                    "resource_key": key,
                    "manual_override_id": (
                        override_row["override_id"]
                        if override_row is not None else None),
                    "farm": farm_n, "plot": plot_n,
                    "crop": op["crop"], "stage": op["stage"],
                    "environment": environment,
                    "desired_state": server_desired,
                    "requested_desired_state": desired_state,
                    "simulation": True, "simulation_confirmed": True,
                    "evidence": intent["evidence"],
                    "weather_safety": _canonical_evidence(weather_safety),
                },
            }
            op["authorization_snapshot_fingerprint"] = _compute_authorization_snapshot_fingerprint(snapshot)
            op["events"].append(create_event)
            self._persist_op(conn, op)
            self._persist_event(conn, create_event)

            state_payload = dict(state)
            state_payload.update({
                "reported_state": state["reported_state"],
                "reported_quality": state["reported_quality"],
                "last_confirmed_reported_state": state.get("last_confirmed_reported_state") or state["reported_state"],
                "initialization_timestamp": state.get("initialization_timestamp"),
                "last_confirmed_transition_at": state.get("last_confirmed_transition_at"),
                "desired_state": server_desired,
                "active_command_identity": {
                    "command_id": op["operation_id"],
                    "event_id": event_id,
                    "version": 1,
                    "status": "awaiting_ack",
                },
                # Reasons represent the SUCCESSFULLY ESTABLISHED state — never
                # a pending intent. The pending decision is recorded in the
                # authorization snapshot (relevant_climate_evidence); it becomes
                # the established record only on a successful confirmation.
                "active_ventilation_reasons": state.get("active_ventilation_reasons") or [],
                "state_version": int(state["state_version"]) + 1,
                "policy_identity": effective_policy.get("version"),
                "updated_at": ts,
                "initialization_evidence": state.get("initialization_evidence"),
                "schema_version": VENT_SIMULATION_SCHEMA_VERSION,
            })
            self._persist_state(conn, key, state_payload)
            return {
                **op,
                "duplicate": False,
                "event_recorded": {"duplicate": False, "note": "operation created"},
            }

    def _require_fault_safe_position(self, conn, report, at, *, exclude_operation_id=None):
        # Local import avoids a module cycle; assessment shares this transaction.
        from services.vent_fault_assessment import _assess_lane
        fault = _assess_lane(self, conn, report, at,
                             exclude_operation_id=exclude_operation_id)
        if (fault["confirmed_simulated_position"] is None
                or fault["awaiting_reconciliation"]
                or "lifecycle_evidence_future_or_invalid" in fault["issues"]):
            raise VentSimulationError(
                "fault safety requires a trusted position and consistent lifecycle "
                "evidence or reconciliation before movement")
        return fault

    def assess_operation_safety(self, *, operation_id, farm, plot, window,
                                air_t, air_rh, outside_t=None, outside_rh=None,
                                weather_safety, now=None):
        """Observe current safety for an in-flight simulation, without transitions.

        This is not a stop command or evidence of a physical stop. It reads the
        operation, lane, fault and controller assessment from one snapshot.
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle',
                                operation_id=operation_id,
                                farm=farm,
                                plot=plot,
                                window=window,
                                air_t=air_t,
                                air_rh=air_rh,
                                outside_t=outside_t,
                                outside_rh=outside_rh,
                                weather_safety=weather_safety,
                                now=now,
                                )
        from services.vent_fault_assessment import _assess_lane
        key, farm_n, plot_n, window_n = self._key(farm, plot, window)
        at = self._now(now)
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN")
            op = self._row(conn, operation_id)
            if op is None or op.get("resource_key") != key:
                raise VentSimulationError("operation not found for this resource")
            if op.get("status") not in ("moving", "result_pending"):
                raise VentSimulationError("operation is not in flight")
            report = self._project_state_conn(conn, key, farm_n, plot_n,
                                              now=at, window=window_n)
            fault = _assess_lane(self, conn, report, at)
            report = self._align_fault_position(report, fault)
            decision = evaluate_vent_decision(
                crop=op["crop"], stage=op["stage"], environment=op["environment"],
                local_dt=_local_daypart_dt(at, farm_n), air_t=air_t, air_rh=air_rh,
                outside_t=outside_t, outside_rh=outside_rh,
                weather_safety=weather_safety,
                reported_state=self._controller_projection_from_report(report),
                farm=farm_n, plot=plot_n, window=window_n, reference_now=at)
            return {"operation_id": operation_id, "persisted_status": op["status"],
                    "assessed_at": at.isoformat(),
                    "hazard_assessment": decision["hazard_assessment"],
                    "preferred_protective_position": decision["preferred_protective_position"],
                    "confirmed_reported_position": decision["confirmed_reported_position"],
                    "authorized_movement": None, "physical_stop_confirmed": None,
                    "movement_may_still_be_in_progress": fault["movement_may_still_be_in_progress"],
                    "fault_assessment": fault}

    # ---- start-time authorization + state/command-identity verification ---
    def _verify_movement_start_authorization(self, conn, key, op, projection):
        """Fail-closed verification at movement start.

        Authorization snapshot is immutable and bound to resource identity,
        crop/stage context, intended desired state, previous reported state,
        and previous state version. At movement start the persisted state must
        still match that binding, the recorded active command identity must be
        this operation's own identity, and the last recorded transition event
        must be the acknowledgement that preceded this movement.
        """
        snap = op.get("authorization_snapshot")
        if not isinstance(snap, dict):
            raise VentSimulationError(
                f"operation {op['operation_id']!r} is missing its authorization snapshot"
            )
        if snap.get("resource_key") != key:
            raise VentSimulationError(
                f"operation {op['operation_id']!r} authorization snapshot references a different resource"
            )
        if snap.get("intended_desired_state") != op.get("desired_state"):
            raise VentSimulationError(
                f"operation {op['operation_id']!r} desired state does not match the authorization snapshot"
            )
        state = self._state_row(conn, key)
        if state is None:
            raise VentSimulationError(
                f"vent state for {key!r} is not initialized; cannot start movement"
            )
        if state.get("reported_state") != snap.get("previous_reported_state"):
            raise VentSimulationError(
                f"resource state changed since authorization "
                f"(authorized previous_reported_state={snap.get('previous_reported_state')!r} "
                f"vs current {state.get('reported_state')!r}); refusing to start movement"
            )
        active_cmd = state.get("active_command_identity")
        if not isinstance(active_cmd, dict):
            raise VentSimulationError(
                f"state for {key!r} records no active command identity; "
                "cannot start movement"
            )
        if active_cmd.get("command_id") != op["operation_id"]:
            raise VentSimulationError(
                f"state active command identity does not match operation "
                f"{op['operation_id']!r}; refusing to start movement"
            )
        try:
            identity_version = int(active_cmd.get("version"))
        except (TypeError, ValueError) as exc:
            raise VentSimulationError("state active command identity version is not an integer") from exc
        if identity_version != int(op["version"]):
            raise VentSimulationError(
                f"state active command identity version ({identity_version}) does not match "
                f"operation version ({op['version']}); refusing to start movement"
            )
        # Transition history: the last recorded transition event must be the
        # acknowledgment that preceded this movement start.
        events = op.get("events") or []
        last_event_type = events[-1].get("event_type") if events else None
        if last_event_type != "acknowledge":
            raise VentSimulationError(
                f"operation {op['operation_id']!r} transition history does not end with the "
                f"acknowledgement prior to this movement start (last event_type={last_event_type!r}); "
                f"refusing to start movement"
            )

    # ---- lifecycle transitions -------------------------------------------
    def _transition_common(
        self,
        conn,
        *,
        farm_n,
        plot_n,
        key,
        at,
        event_id,
        operation_id,
        event_type,
        intent_payload,
        expected_version_int=None,
    ):
        """Shared atomic transition context.

        Returns the current op record after lazy-reconcile and validation, or
        raises. The transaction is left open for the caller to mutate.
        """
        op = self._row(conn, operation_id)
        if op is None:
            raise VentSimulationError(f"unknown vent simulation operation {operation_id!r}")
        if op.get("resource_key") != key:
            raise VentSimulationError(
                f"operation {operation_id!r} does not belong to this resource scope"
            )
        # Strict positive integer version identity — booleans and strings rejected.
        expected_version_int = _strict_version(expected_version_int)

        # Idempotent replay. Canonical REQUEST identity (event type, resource,
        # operation, expected version, intent) is fingerprinted — server-derived
        # outcome diagnostics are never part of the request identity.
        canonical_intent = _fingerprint({
            "event_type": event_type,
            "resource_key": key,
            "operation_id": operation_id,
            "expected_version": expected_version_int,
            "intent": _canonical_evidence(intent_payload),
        })
        existing = conn.execute(
            "SELECT event_id, event_type, operation_id, expected_version, payload FROM vent_simulation_events WHERE event_id=?",
            (event_id,),
        ).fetchone()
        if existing is not None:
            stored = json.loads(existing["payload"] or "{}")
            if existing["operation_id"] != operation_id:
                raise VentSimulationError(
                    f"event_id {event_id!r} is already recorded for a different operation; "
                    "refusing to reuse it"
                )
            # The canonical stored intent is reconstructed from the STORED event
            # identity and version — never from the requested ones.
            stored_intent = _fingerprint({
                "event_type": existing["event_type"],
                "resource_key": key,
                "operation_id": operation_id,
                "expected_version": int(existing["expected_version"]),
                "intent": _canonical_evidence(stored.get("intent") or {}),
            })
            if stored_intent == canonical_intent:
                # Exact retry — idempotent replay, no state mutation.
                return op, True
            raise VentSimulationError(
                f"event_id {event_id!r} is already recorded with a different intent; "
                "refusing to overwrite inconsistent lifecycle data"
            )

        if op["status"] in TERMINAL_STATES:
            raise VentSimulationError(
                f"operation {operation_id!r} is already terminal (status={op['status']!r}); "
                "no further transitions are allowed"
            )

        # CP03C-B: pre-migration active operations are ambiguous legacy
        # movements — blocked pending explicit reconciliation. Only fail or
        # cancel (honest terminal outcomes that authorize no movement and
        # assert no position) may be recorded; acknowledge/advance/confirm
        # attempts are rejected. Exact event replays were handled above.
        if event_type not in ("fail", "cancel"):
            blocked = conn.execute(
                "SELECT reason FROM vent_legacy_reconciliation WHERE operation_id=?",
                (operation_id,),
            ).fetchone()
            if blocked is not None:
                raise VentSimulationError(
                    f"operation {operation_id!r} is a pre-migration legacy "
                    f"operation pending explicit reconciliation ({blocked['reason']}); "
                    "only fail or cancel may be recorded until it is reconciled"
                )

        if expected_version_int != int(op["version"]):
            raise VentSimulationError(
                f"expected_version {expected_version_int} does not match the current operation version "
                f"{op['version']}; refusing to mutate a stale operation"
            )

        allowed = TRANSITION_RULES.get((op["status"], event_type))
        if allowed is None:
            raise VentSimulationError(
                f"cannot transition operation {operation_id!r} from {op['status']!r} via "
                f"{event_type!r}"
            )
        return op, False

    def _commit_transition(
        self,
        conn,
        *,
        op,
        status_before,
        to_status,
        expected_version,
        event_id,
        event_type,
        at,
        updates,
        state_updates,
        intent_payload,
        outcome="committed",
    ):
        """Persist the transition atomically (op + state + event)."""
        farm_n = op.get("farm")
        plot_n = op.get("plot")
        key = op["resource_key"]
        ts = _utc_iso(at)
        op["status"] = to_status
        op["version"] = int(op["version"]) + 1
        op["updated_at"] = ts
        op.update(updates)
        intent = dict(intent_payload or {})
        event = {
            "event_id": event_id,
            "event_type": event_type,
            "operation_id": op["operation_id"],
            "resource_key": key,
            "expected_version": int(op["version"]) - 1,
            "timestamp_utc": ts,
            "outcome": outcome,
            "payload": {
                "operation_id": op["operation_id"],
                "resource_key": key,
                "intent": _canonical_evidence(intent),
                "status_before": status_before,
                "status_after": to_status,
                "recorded_at": ts,
            },
        }
        # Recording the transition event verbatim in the operation keeps the
        # immutable event record self-describing.
        op.setdefault("events", []).append(event)

        state = self._state_row(conn, key)
        if state is not None:
            state_payload = dict(state)
            state_payload.update(state_updates)
            state_payload["updated_at"] = ts
            self._persist_state(conn, key, state_payload)

        self._persist_op(conn, op)
        self._persist_event(conn, event)
        return op, event, ts

    def acknowledge_operation(
        self,
        *,
        event_id,
        operation_id,
        farm=None,
        plot=None,
        expected_version,
        simulation=None,
        simulation_confirmed=None,
        window=None,
        now=None,
    ):
        """Record the acknowledgement of an awaiting_ack operation."""
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle',
                                event_id=event_id,
                                operation_id=operation_id,
                                farm=farm,
                                plot=plot,
                                expected_version=expected_version,
                                simulation=simulation,
                                simulation_confirmed=simulation_confirmed,
                                window=window,
                                now=now,
                                )
        _require_opt_in(simulation, simulation_confirmed, field="acknowledge_operation")
        event_id = _require_client_event_id(event_id)
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise VentSimulationError("operation_id is required")
        operation_id = operation_id.strip()
        expected_version = _strict_version(expected_version)
        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        key = vent_resource_key(farm_n, plot_n, window_n)
        at = self._now(now)
        ts = _utc_iso(at)

        self._require_owned_operation(operation_id, key)

        self._reconcile_persisted(key, at)

        self._reconcile_persisted(key, at)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            op, duplicate = self._transition_common(
                conn, farm_n=farm_n, plot_n=plot_n, key=key, at=at,
                event_id=event_id, operation_id=operation_id,
                event_type="acknowledge",
                intent_payload={},
                expected_version_int=expected_version,
            )
            if duplicate:
                return {**op, "duplicate": True,
                        "event_recorded": {"duplicate": True, "note": "identical replay"}}

            status_before = op["status"]
            op, event, ts = self._commit_transition(
                conn,
                op=op,
                status_before=status_before,
                to_status="acknowledged",
                expected_version=expected_version,
                event_id=event_id,
                event_type="acknowledge",
                at=at,
                updates={"ack_at": ts},
                state_updates={
                    "active_command_identity": {
                        "command_id": op["operation_id"],
                        "event_id": op.get("created_by_event_id"),
                        "version": int(op["version"]) + 1,
                        "status": "acknowledged",
                    },
                    "state_version": state_version_for(conn, key) + 1,
                },
                intent_payload={},
            )
            return {**op, "duplicate": False,
                    "event_recorded": {"duplicate": False, "note": "ack recorded"}}

    # ---- movement start (with narrow revalidation) ---------------------
    def start_operation(
        self,
        *,
        event_id,
        operation_id,
        farm=None,
        plot=None,
        expected_version,
        air_t,
        air_rh,
        outside_t=None,
        outside_rh=None,
        weather_safety,
        simulation=None,
        simulation_confirmed=None,
        window=None,
        now=None,
    ):
        """Start (begin simulated movement) for an acknowledged operation.

        Revalidates the current ordinary evidence and weather safety context
        for THIS operation before advancing. Narrowly scoped: the revalidation
        protects this operation's movement only, never creates a blanket
        hazard-dependent fault policy.
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle', event_id=event_id, operation_id=operation_id,
                                farm=farm, plot=plot, expected_version=expected_version,
                                air_t=air_t, air_rh=air_rh, outside_t=outside_t, outside_rh=outside_rh,
                                weather_safety=weather_safety, window=window, now=now,
                                simulation=simulation, simulation_confirmed=simulation_confirmed)
        _require_opt_in(simulation, simulation_confirmed, field="start_operation")
        event_id = _require_client_event_id(event_id)
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise VentSimulationError("operation_id is required")
        operation_id = operation_id.strip()
        expected_version = _strict_version(expected_version)
        if not isinstance(weather_safety, dict) or not weather_safety:
            raise VentSimulationError("explicit weather_safety evidence is required")
        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        key = vent_resource_key(farm_n, plot_n, window_n)
        at = self._now(now)
        ts = _utc_iso(at)

        self._require_owned_operation(operation_id, key)

        self._reconcile_persisted(key, at)

        self._reconcile_persisted(key, at)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            op, duplicate = self._transition_common(
                conn, farm_n=farm_n, plot_n=plot_n, key=key, at=at,
                event_id=event_id, operation_id=operation_id,
                event_type="movement_start",
                intent_payload={
                    "evidence": {
                        "air_t": _canonical_evidence(_reading_to_dict(air_t)),
                        "air_rh": _canonical_evidence(_reading_to_dict(air_rh)),
                        "outside_t": _canonical_evidence(_reading_to_dict(outside_t)),
                        "outside_rh": _canonical_evidence(_reading_to_dict(outside_rh)),
                    },
                    "weather_safety": _canonical_evidence(weather_safety),
                },
                expected_version_int=expected_version,
            )
            if duplicate:
                return {**op, "duplicate": True,
                        "event_recorded": {"duplicate": True, "note": "identical replay"}}

            # Safety revalidation for the CURRENT operation. Mask only THIS
            # operation's own attempt from the attempted-command history (the
            # op being started is the one authorized) and the active-command
            # marker; every other condition is recomputed fresh and authoritative.
            # Revalidation failures BLOCK movement until the movement-start
            # deadline expires the operation (the timeout is persisted); they
            # do NOT fail or invalidate the operation.
            report = self._project_state_conn(
                conn, key, farm_n, plot_n, now=at, window=window_n,
                exclude_operation_id=op["operation_id"],
            )
            projection = self._controller_projection_from_report(report)
            active_cmd = projection.get("active_command")
            if active_cmd and active_cmd.get("command_id") == operation_id:
                projection["active_command"] = None
            # Mask only THIS operation from the active list as well; every
            # other unresolved operation keeps blocking the interlock.
            projection["active_operations"] = [
                entry for entry in (projection.get("active_operations") or [])
                if entry.get("operation_id") != operation_id
            ]

            # Authorization + state/command-identity verification against the
            # immutable authorization snapshot and transition history.
            self._verify_movement_start_authorization(conn, key, op, projection)

            # CP04A entry gate (start path): any OTHER unresolved legacy
            # operation in the same scope defers this start — the operation
            # being started is excluded so it can begin its own cycle.
            pending_legacy, legacy_ids = self._legacy_reconciliation_state(
                conn, farm_n, plot_n, exclude_operation_id=operation_id)
            if pending_legacy:
                raise VentSimulationError(
                    "same-scope legacy vent operation(s) "
                    + ", ".join(repr(op_id) for op_id in legacy_ids)
                    + " remain pending explicit reconciliation; deferring "
                    f"movement start for operation {operation_id!r} until "
                    "they are terminalized (fail or cancel)"
                )

            # CP04A binding (manual ops): revalidate the authorizing
            # override AT MOVEMENT START — expired/released authority or a
            # changed override version permits no new movement.
            manual_op = bool(op.get("manual"))
            if manual_op:
                bound_row = self._require_authorizing_override(
                    conn, override_id=op.get("override_id"), farm_n=farm_n,
                    plot_n=plot_n, window_n=window_n, at=at)
                if int(bound_row["version"]) != int(op.get("override_version") or -1):
                    raise VentSimulationError(
                        f"override {bound_row['override_id']!r} version changed "
                        f"(bound {op.get('override_version')}, current "
                        f"{bound_row['version']}); the binding no longer "
                        "authorizes this operation")

            revalidation_ok = False
            # Farm-timezone-aware Rule 3 day/night targeting (UTC fallback) —
            # the same consistent server time and farm scope as creation.
            local_dt = _local_daypart_dt(at, farm_n)
            try:
                revalidation = evaluate_vent_decision(
                    crop=op["crop"], stage=op["stage"], local_dt=local_dt,
                    environment=op["environment"],
                    air_t=air_t, air_rh=air_rh,
                    outside_t=outside_t, outside_rh=outside_rh,
                    reported_state=projection,
                    weather_safety=weather_safety,
                    farm=farm_n, plot=plot_n, window=window_n,
                    reference_now=at,
                )
                if manual_op:
                    # Manual: hard safety only — the automatic
                    # recommendation/demand is superseded by the override.
                    revalidation_ok = revalidation.get("safety_blocked") is False
                elif revalidation.get("status") in ("recommend_open", "recommend_close"):
                    revalidation_ok = (revalidation.get("proposed_movement") or {}).get("to") == op["desired_state"]
            except VentContractError:
                revalidation_ok = False
            if not revalidation_ok:
                # The timeout/reconciliation persists; the start is rejected.
                conn.commit()
                raise VentSimulationError(
                    f"safety revalidation failed for operation {operation_id!r}: "
                    "current evidence no longer supports the requested movement"
                )

            self._require_fault_safe_position(conn, report, at,
                                              exclude_operation_id=operation_id)
            status_before = op["status"]
            op, event, ts = self._commit_transition(
                conn,
                op=op,
                status_before=status_before,
                to_status="moving",
                expected_version=expected_version,
                event_id=event_id,
                event_type="movement_start",
                at=at,
                updates={"movement_started_at": ts},
                state_updates={
                    "active_command_identity": {
                        "command_id": op["operation_id"],
                        "event_id": op.get("created_by_event_id"),
                        "version": int(op["version"]) + 1,
                        "status": "moving",
                    },
                    "state_version": state_version_for(conn, key) + 1,
                },
                intent_payload={
                    "evidence": {
                        "air_t": _canonical_evidence(_reading_to_dict(air_t)),
                        "air_rh": _canonical_evidence(_reading_to_dict(air_rh)),
                        "outside_t": _canonical_evidence(_reading_to_dict(outside_t)),
                        "outside_rh": _canonical_evidence(_reading_to_dict(outside_rh)),
                    },
                    "weather_safety": _canonical_evidence(weather_safety),
                },
            )
            return {**op, "duplicate": False,
                    "event_recorded": {"duplicate": False, "note": "movement started"}}

    # ---- result pending --------------------------------------------------
    def mark_result_pending(
        self,
        *,
        event_id,
        operation_id,
        farm=None,
        plot=None,
        expected_version,
        simulation=None,
        simulation_confirmed=None,
        window=None,
        now=None,
    ):
        """Record that movement completed and the result is pending."""
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle',
                                event_id=event_id,
                                operation_id=operation_id,
                                farm=farm,
                                plot=plot,
                                expected_version=expected_version,
                                simulation=simulation,
                                simulation_confirmed=simulation_confirmed,
                                window=window,
                                now=now,
                                )
        _require_opt_in(simulation, simulation_confirmed, field="mark_result_pending")
        event_id = _require_client_event_id(event_id)
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise VentSimulationError("operation_id is required")
        operation_id = operation_id.strip()
        expected_version = _strict_version(expected_version)
        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        key = vent_resource_key(farm_n, plot_n, window_n)
        at = self._now(now)
        ts = _utc_iso(at)

        self._require_owned_operation(operation_id, key)

        self._reconcile_persisted(key, at)

        self._reconcile_persisted(key, at)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            op, duplicate = self._transition_common(
                conn, farm_n=farm_n, plot_n=plot_n, key=key, at=at,
                event_id=event_id, operation_id=operation_id,
                event_type="result_pending",
                intent_payload={},
                expected_version_int=expected_version,
            )
            if duplicate:
                return {**op, "duplicate": True,
                        "event_recorded": {"duplicate": True, "note": "identical replay"}}

            status_before = op["status"]
            op, event, ts = self._commit_transition(
                conn,
                op=op,
                status_before=status_before,
                to_status="result_pending",
                expected_version=expected_version,
                event_id=event_id,
                event_type="result_pending",
                at=at,
                updates={"result_pending_at": ts},
                state_updates={
                    "active_command_identity": {
                        "command_id": op["operation_id"],
                        "event_id": op.get("created_by_event_id"),
                        "version": int(op["version"]) + 1,
                        "status": "result_pending",
                    },
                    "state_version": state_version_for(conn, key) + 1,
                },
                intent_payload={},
            )
            return {**op, "duplicate": False,
                    "event_recorded": {"duplicate": False, "note": "result pending recorded"}}

    # ---- result confirmation ---------------------------------------------
    def confirm_result(
        self,
        *,
        event_id,
        operation_id,
        farm=None,
        plot=None,
        expected_version,
        reported_state,
        reported_quality,
        evidence_timestamp,
        provenance,
        simulation=None,
        simulation_confirmed=None,
        window=None,
        now=None,
    ):
        """Confirm an explicit simulated result.

        Only a compatible, valid explicit simulated result confirms the
        requested state. A mismatch/failure/lost result preserves mismatch
        evidence and marks the position uncertain/unknown — never a false
        successful position.
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle', event_id=event_id, operation_id=operation_id,
                                farm=farm, plot=plot, expected_version=expected_version,
                                reported_state=reported_state, reported_quality=reported_quality,
                                evidence_timestamp=evidence_timestamp, provenance=provenance,
                                window=window, now=now, simulation=simulation,
                                simulation_confirmed=simulation_confirmed)
        _require_opt_in(simulation, simulation_confirmed, field="confirm_result")
        event_id = _require_client_event_id(event_id)
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise VentSimulationError("operation_id is required")
        operation_id = operation_id.strip()
        expected_version = _strict_version(expected_version)
        try:
            reported_state = validate_reported_state(reported_state, field="reported_state")
        except VentContractError as exc:
            raise VentSimulationError(str(exc)) from exc
        try:
            reported_quality = validate_reported_quality(reported_quality)
        except VentContractError as exc:
            raise VentSimulationError(str(exc)) from exc
        if reported_state == "unknown":
            raise VentSimulationError(
                "reported_state unknown is not a valid confirmation; "
                "use fail_result with evidence instead"
            )
        if not isinstance(provenance, str) or not provenance.strip():
            raise VentSimulationError("explicit result provenance is required")
        provenance = provenance.strip()
        try:
            evidence_ts = _parse_time(evidence_timestamp, "evidence_timestamp")
        except VentSimulationError as exc:
            raise VentSimulationError(str(exc)) from exc
        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        key = vent_resource_key(farm_n, plot_n, window_n)
        at = self._now(now)
        ts = _utc_iso(at)

        evidence = {
            "reported_state": reported_state,
            "reported_quality": reported_quality,
            "evidence_timestamp": _utc_iso(evidence_ts),
            "provenance": provenance,
        }

        self._require_owned_operation(operation_id, key)

        self._reconcile_persisted(key, at)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            op, duplicate = self._transition_common(
                conn, farm_n=farm_n, plot_n=plot_n, key=key, at=at,
                event_id=event_id, operation_id=operation_id,
                event_type="confirm",
                intent_payload={"evidence": evidence},
                expected_version_int=expected_version,
            )
            if duplicate:
                return {**op, "duplicate": True,
                        "event_recorded": {"duplicate": True, "note": "identical replay"}}

            status_before = op["status"]
            intended = op["desired_state"]
            mismatch = reported_state != intended
            quality_unsafe = reported_quality != "ok"

            # Fresh, compatible, EXPLICIT simulated evidence only. Invalid or
            # contradictory evidence is preserved as audit evidence and fails
            # the operation — it is never treated as a successful confirmation.
            evidence_invalid = []
            if provenance not in READING_PROVENANCE_ALLOWED:
                evidence_invalid.append(f"provenance {provenance!r} is not an explicitly labeled simulation context")
            if evidence_ts > at:
                evidence_invalid.append("evidence timestamp is in the future")
            evidence_invalid.extend(_confirm_evidence_invalid(op, evidence_ts, at))
            evidence_invalid_outcome = None
            if evidence_invalid:
                evidence_invalid_outcome = "evidence_invalid"

            if evidence_invalid_outcome or mismatch or quality_unsafe:
                # Compatible-position confirmation failed: preserve mismatch
                # evidence, mark the position uncertain/unknown, fail the op.
                if evidence_invalid_outcome:
                    fail_reason = "; ".join(evidence_invalid)
                    outcome = "result_evidence_invalid"
                elif mismatch:
                    fail_reason = "position_mismatch"
                    outcome = "position_mismatch"
                else:
                    fail_reason = "result_not_ok"
                    outcome = "result_not_ok"
                op, event, ts_ = self._commit_transition(
                    conn,
                    op=op,
                    status_before=status_before,
                    to_status="failed",
                    expected_version=expected_version,
                    event_id=event_id,
                    event_type="confirm",
                    at=at,
                    updates={"failed_at": ts,
                             "mismatch_evidence": evidence, "mismatch_reason": fail_reason},
                    state_updates={
                        "reported_state": "unknown",
                        "reported_quality": "uncertain",
                        # Keep the last confirmed historical timestamp as
                        # historical evidence even though the position is
                        # now uncertain.
                        "desired_state": None,
                        "active_command_identity": None,
                        "active_ventilation_reasons": [],
                        "state_version": state_version_for(conn, key) + 1,
                    },
                    intent_payload={"evidence": evidence},
                    outcome=outcome,
                )
                return {**op, "duplicate": False, "outcome": "failed",
                        "event_recorded": {"duplicate": False, "note": "mismatch evidence preserved"}}

            op, event, ts_ = self._commit_transition(
                conn,
                op=op,
                status_before=status_before,
                to_status="confirmed",
                expected_version=expected_version,
                event_id=event_id,
                event_type="confirm",
                at=at,
                updates={"confirmed_at": ts},
                state_updates={
                    "reported_state": reported_state,
                    "reported_quality": reported_quality,
                    "last_confirmed_reported_state": reported_state,
                    "last_confirmed_transition_at": ts,
                    "desired_state": reported_state,
                    "active_command_identity": None,
                    "active_ventilation_reasons": list((op.get("authorization_snapshot") or {})
                                                       .get("relevant_climate_evidence", {})
                                                       .get("active_ventilation_reasons") or []),
                    "state_version": state_version_for(conn, key) + 1,
                },
                intent_payload={"evidence": evidence},
            )
            return {**op, "duplicate": False,
                    "event_recorded": {"duplicate": False, "note": "result confirmed"}}

    # ---- failure ----------------------------------------------------------
    def fail_operation(
        self,
        *,
        event_id,
        operation_id,
        farm=None,
        plot=None,
        expected_version,
        reason,
        evidence=None,
        simulation=None,
        simulation_confirmed=None,
        window=None,
        now=None,
    ):
        """Record an explicit failure.

        Pre-movement failure preserves the previously confirmed position.
        Post-movement failure marks the position uncertain/unknown (lost result).
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle',
                                event_id=event_id,
                                operation_id=operation_id,
                                farm=farm,
                                plot=plot,
                                expected_version=expected_version,
                                reason=reason,
                                evidence=evidence,
                                simulation=simulation,
                                simulation_confirmed=simulation_confirmed,
                                window=window,
                                now=now,
                                )
        _require_opt_in(simulation, simulation_confirmed, field="fail_operation")
        event_id = _require_client_event_id(event_id)
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise VentSimulationError("operation_id is required")
        operation_id = operation_id.strip()
        expected_version = _strict_version(expected_version)
        if not isinstance(reason, str) or not reason.strip():
            raise VentSimulationError("reason is required")
        reason = reason.strip()
        evidence = _canonical_evidence(evidence or {}) if evidence is not None else {}
        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        key = vent_resource_key(farm_n, plot_n, window_n)
        at = self._now(now)
        ts = _utc_iso(at)

        self._require_owned_operation(operation_id, key)

        self._reconcile_persisted(key, at)

        self._reconcile_persisted(key, at)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            op, duplicate = self._transition_common(
                conn, farm_n=farm_n, plot_n=plot_n, key=key, at=at,
                event_id=event_id, operation_id=operation_id,
                event_type="fail",
                intent_payload={"reason": reason, "evidence": evidence},
                expected_version_int=expected_version,
            )
            if duplicate:
                return {**op, "duplicate": True,
                        "event_recorded": {"duplicate": True, "note": "identical replay"}}

            status_before = op["status"]
            motion_happened = op["status"] in ("moving", "result_pending")

            if motion_happened:
                state_updates = {
                    "reported_state": "unknown",
                    "reported_quality": "uncertain",
                    # Retain the previous confirmed-transition timestamp as
                    # historical evidence even though the position is
                    # now uncertain.
                    "desired_state": None,
                    "active_command_identity": None,
                    "active_ventilation_reasons": [],
                    "state_version": state_version_for(conn, key) + 1,
                }
            else:
                state_updates = {
                    "active_command_identity": None,
                    "desired_state": None,
                    # Established position/reasons survive a pre-movement
                    # failure untouched — the confirmed position is preserved.
                    "state_version": state_version_for(conn, key) + 1,
                }

            op, event, ts = self._commit_transition(
                conn,
                op=op,
                status_before=status_before,
                to_status="failed",
                expected_version=expected_version,
                event_id=event_id,
                event_type="fail",
                at=at,
                updates={"failed_at": ts,
                         "failure_reason": reason, "failure_evidence": evidence},
                state_updates=state_updates,
                intent_payload={"reason": reason, "evidence": evidence},
                outcome="failed",
            )
            return {**op, "duplicate": False,
                    "event_recorded": {"duplicate": False, "note": "failure recorded"}}

    # ---- cancellation -----------------------------------------------------
    def cancel_operation(
        self,
        *,
        event_id,
        operation_id,
        farm=None,
        plot=None,
        expected_version,
        reason=None,
        simulation=None,
        simulation_confirmed=None,
        window=None,
        now=None,
    ):
        """Cancel a pre-movement operation (preserves the previous position)."""
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('vent_lifecycle',
                                event_id=event_id,
                                operation_id=operation_id,
                                farm=farm,
                                plot=plot,
                                expected_version=expected_version,
                                reason=reason,
                                simulation=simulation,
                                simulation_confirmed=simulation_confirmed,
                                window=window,
                                now=now,
                                )
        _require_opt_in(simulation, simulation_confirmed, field="cancel_operation")
        event_id = _require_client_event_id(event_id)
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise VentSimulationError("operation_id is required")
        operation_id = operation_id.strip()
        expected_version = _strict_version(expected_version)
        if reason is not None and not isinstance(reason, str):
            raise VentSimulationError("reason must be a string")
        farm_n, plot_n = _norm_scope(farm, plot)
        window_n = self._norm_window(window)
        key = vent_resource_key(farm_n, plot_n, window_n)
        at = self._now(now)
        ts = _utc_iso(at)

        self._require_owned_operation(operation_id, key)

        self._reconcile_persisted(key, at)

        self._reconcile_persisted(key, at)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            op, duplicate = self._transition_common(
                conn, farm_n=farm_n, plot_n=plot_n, key=key, at=at,
                event_id=event_id, operation_id=operation_id,
                event_type="cancel",
                intent_payload={"reason": reason},
                expected_version_int=expected_version,
            )
            if duplicate:
                return {**op, "duplicate": True,
                        "event_recorded": {"duplicate": True, "note": "identical replay"}}

            status_before = op["status"]

            op, event, ts = self._commit_transition(
                conn,
                op=op,
                status_before=status_before,
                to_status="cancelled",
                expected_version=expected_version,
                event_id=event_id,
                event_type="cancel",
                at=at,
                updates={"cancelled_at": ts,
                         "cancellation_reason": reason},
                state_updates={
                    "active_command_identity": None,
                    "desired_state": None,
                    # Established position/reasons survive a pre-movement
                    # cancellation untouched — the position is preserved.
                    "state_version": state_version_for(conn, key) + 1,
                },
                intent_payload={"reason": reason},
                outcome="cancelled",
            )
            return {**op, "duplicate": False,
                    "event_recorded": {"duplicate": False, "note": "cancellation recorded"}}


def state_version_for(conn, resource_key):
    """Read the current persisted state version (helper for state updates)."""
    row = conn.execute(
        "SELECT state_version FROM vent_simulation_states WHERE resource_key=?",
        (resource_key,),
    ).fetchone()
    if row is None:
        return 0
    return int(row["state_version"])
