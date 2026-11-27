"""Read-only, simulation-only vent fault assessment (CP04B-2).

Reads authoritative lifecycle and state together in one SQLite snapshot. No
transport/heartbeat or independent physical feedback contract exists in this
simulation; absence of one is unknown, not proof of disconnection or a jam.
The assessment never performs reconciliation, retries, or physical actuation.
"""
from __future__ import annotations

import json

from services.vent_contracts import vent_resource_key
from services.vent_controller import READING_PROVENANCE_ALLOWED
from services.vent_simulation import VentSimulationError, _confirm_evidence_invalid, _parse_time


_TIMEOUT_CODES = {
    "awaiting_ack": "acknowledgment_timeout",
    "acknowledged": "movement_start_timeout",
    "moving": "movement_timeout",
    "result_pending": "confirmation_timeout",
}
_FAILURE_ISSUES = frozenset(_TIMEOUT_CODES.values()) | {
    "simulated_position_mismatch", "invalid_feedback", "operation_failed",
}


def _confirmed_mismatch(conn, op, event, now):
    """Only matching durable, quality-ok simulated evidence supports mismatch."""
    evidence = op.get("mismatch_evidence")
    if not isinstance(evidence, dict) or not isinstance(event, dict):
        return False
    payload = event.get("payload")
    intent = payload.get("intent") if isinstance(payload, dict) else None
    if not isinstance(intent, dict):
        return False
    if (op.get("status") != "failed" or op.get("mismatch_reason") != "position_mismatch"
            or event.get("event_type") != "confirm" or event.get("outcome") != "position_mismatch"
            or intent.get("evidence") != evidence
            or evidence.get("reported_quality") != "ok"
            or evidence.get("provenance") not in READING_PROVENANCE_ALLOWED
            or evidence.get("reported_state") not in ("open", "closed")
            or op.get("desired_state") not in ("open", "closed")
            or evidence["reported_state"] == op["desired_state"]):
        return False
    stored = conn.execute(
        "SELECT operation_id, resource_key, event_type, timestamp_utc, outcome, payload "
        "FROM vent_simulation_events WHERE event_id=?", (event.get("event_id"),)
    ).fetchone()
    if stored is None:
        return False
    try:
        if (stored["operation_id"] != op.get("operation_id")
                or stored["resource_key"] != op.get("resource_key")
                or stored["event_type"] != event.get("event_type")
                or stored["timestamp_utc"] != event.get("timestamp_utc")
                or stored["outcome"] != event.get("outcome")
                or json.loads(stored["payload"]) != payload):
            return False
        event_at = _parse_time(event.get("timestamp_utc"), "event timestamp")
        evidence_at = _parse_time(evidence.get("evidence_timestamp"), "evidence timestamp")
        return (event_at <= now and evidence_at <= event_at
                and not _confirm_evidence_invalid(op, evidence_at, event_at))
    except (VentSimulationError, TypeError, KeyError):
        return False


def _assess_lane(sim, conn, projection, now, *, exclude_operation_id=None):
    # Keep the excluded operation in timestamp validation; it is omitted only
    # from interlocks when revalidating its own pre-movement start.
    all_active = projection.get("active_operations") or []
    active = [entry for entry in all_active
              if entry.get("operation_id") != exclude_operation_id]
    terminal = projection.get("last_terminal_operation")
    ids = [op["operation_id"] for op in all_active]
    if isinstance(terminal, dict) and terminal.get("operation_id") not in ids:
        ids.append(terminal["operation_id"])
    records = [sim._row(conn, op_id) for op_id in ids]
    records = [op for op in records if op is not None]
    issues = []
    recovery = []
    feedback = "unavailable"
    jam = "unknown"
    unresolved_motion = False
    invalid_timing = False
    # Do not present future-dated initialization/confirmation as current truth.
    if projection.get("state") == "initialized":
        for field in ("initialization_timestamp", "last_confirmed_transition_at",
                      "last_command_attempt_at"):
            raw = projection.get(field)
            if raw is None and field != "initialization_timestamp":
                continue
            try:
                if _parse_time(raw, field) > now:
                    invalid_timing = True
            except VentSimulationError:
                invalid_timing = True

    for op in records:
        for field in ("created_at", "ack_at", "movement_started_at", "result_pending_at",
                      "confirmed_at", "failed_at", "expired_at", "cancelled_at"):
            raw = op.get(field)
            if raw is None and field != "created_at":
                continue
            try:
                if _parse_time(raw, field) > now:
                    invalid_timing = True
            except VentSimulationError:
                invalid_timing = True
        for event in op.get("events") or []:
            try:
                if _parse_time(event.get("timestamp_utc"), "event timestamp") > now:
                    invalid_timing = True
            except (VentSimulationError, TypeError, AttributeError):
                invalid_timing = True
    if invalid_timing:
        issues.append("lifecycle_evidence_future_or_invalid")
        recovery.append("obtain a consistent authoritative lifecycle snapshot")

    # Active status and timeout are computed by the existing projection using
    # each operation's immutable deadline contract; a read never persists expiry.
    for entry in active:
        prior = entry.get("persisted_status")
        if prior in ("moving", "result_pending"):
            unresolved_motion = True
            feedback = "awaiting_confirmation"
        if entry.get("due_timeout") is True and not invalid_timing:
            issues.append(_TIMEOUT_CODES.get(prior, "lifecycle_timeout"))
            if prior in ("moving", "result_pending"):
                feedback = "missing_confirmation"
            recovery.append("reconcile the evidenced timeout without assuming movement stopped")

    # A terminal failure/expiry is NOT evidence of a physical stop. Inspect
    # only the projection's latest terminal operation; older history remains
    # in the ledger and is not silently declared resolved by this assessment.
    last = next((op for op in records if isinstance(terminal, dict)
                 and op.get("operation_id") == terminal.get("operation_id")), None)
    if last and not active and not invalid_timing:
        status = last.get("status")
        events = last.get("events") or []
        event = events[-1] if events and isinstance(events[-1], dict) else {}
        if status == "expired":
            prior = last.get("previous_status")
            issues.append(_TIMEOUT_CODES.get(prior, "lifecycle_timeout"))
            if prior in ("moving", "result_pending"):
                unresolved_motion = True
                feedback = "missing_confirmation"
                recovery.append("obtain independent position and movement evidence")
        elif status == "failed":
            if last.get("movement_started_at") is not None:
                unresolved_motion = True
                recovery.append("obtain independent position and movement evidence")
            if _confirmed_mismatch(conn, last, event, now):
                issues.append("simulated_position_mismatch")
                feedback = "mismatch"
                jam = "possible_not_confirmed"
            elif event.get("event_type") == "confirm":
                issues.append("invalid_feedback")
                reason = str(last.get("mismatch_reason") or "")
                feedback = ("stale_or_out_of_sequence" if "evidence timestamp precedes" in reason
                            else "invalid")
            else:
                issues.append("operation_failed")
                if last.get("movement_started_at") is not None:
                    feedback = "missing_confirmation"
        elif status == "confirmed":
            feedback = "confirmed_at_result"

    if projection.get("legacy_reconciliation_pending") is True:
        issues.append("legacy_reconciliation_pending")
        recovery.append("explicitly reconcile legacy operations")
    if projection.get("awaiting_reconciliation") is True:
        recovery.append("reconcile pending lifecycle expiry")
    trusted = (projection.get("position_trusted") is True and not invalid_timing
               and projection.get("legacy_reconciliation_pending") is not True
               and projection.get("reported_state") in ("open", "closed"))
    position = projection.get("reported_state") if trusted else None
    if position is None:
        recovery.append("establish a trusted current position from appropriate evidence")
    # There is deliberately no age limit for an otherwise confirmed historical
    # position: the existing lifecycle defines no periodic feedback freshness
    # contract. Missing confirmation after its pinned deadline is handled above.
    if feedback == "unavailable" and projection.get("state") == "initialized" and trusted:
        feedback = "no_current_feedback_contract"
    recovery.append("obtain authoritative communication evidence; none is available")
    return {
        "window": projection.get("window"),
        "issues": list(dict.fromkeys(issues)),
        "confirmed_simulated_position": position,
        "historical_reported_position": (projection.get("last_confirmed_reported_state")
                                          if not invalid_timing else None),
        "feedback_status": feedback,
        "feedback_freshness": "not_established",
        "fault_history_resolution": "not_assessed",
        "communication_status": "unavailable",
        "communication_loss_confirmed": None,
        "suspected_actuator_jam": jam,
        "physical_fault_confirmed": None,
        # False would claim a physical stop, which this simulation cannot prove.
        "movement_may_still_be_in_progress": True if unresolved_motion else None,
        "awaiting_reconciliation": bool(projection.get("awaiting_reconciliation")
                                        or projection.get("legacy_reconciliation_pending")),
        "recovery_requirements": list(dict.fromkeys(recovery)),
        "automatic_retry_allowed": False,
        "active_operations": active,
        "last_terminal_operation": terminal,
    }


def _assess_projection(sim, conn, projection, at):
    """Assess an already-projected lane or group in the caller's snapshot."""
    if projection.get("group") is True:
        lanes = {name: _assess_lane(sim, conn, lane, at)
                 for name, lane in projection["windows"].items()}
        failed = [name for name, lane in lanes.items()
                  if _FAILURE_ISSUES.intersection(lane["issues"])]
        usable = [name for name, lane in lanes.items()
                  if not lane["issues"] and lane["confirmed_simulated_position"] is not None]
        result = {
            "group": True, "windows": lanes,
            "partial_failure": len(failed) == 1 and len(usable) == 1,
            "partial_position_unavailable": sum(lane["confirmed_simulated_position"] is None
                                                for lane in lanes.values()) == 1,
            "confirmed_simulated_position": (projection.get("reported_state")
                if projection.get("position_trusted") is True
                and all(lane["confirmed_simulated_position"] == projection.get("reported_state")
                        for lane in lanes.values()) else None),
        }
    else:
        result = {"group": False, **_assess_lane(sim, conn, projection, at)}
    return result


def assess_vent_faults(sim, *, farm, plot, window=None, now=None):
    """Assess one window or the existing group projection, without writes.

    Only internal authoritative service/store evidence is accepted. Omitted
    window follows project_state: group when windowed state exists, otherwise
    legacy. Communication loss and physical failure cannot be confirmed with
    the available simulation evidence. `now` is the injected service clock.
    """
    at = sim._now(now)
    key, farm_n, plot_n, window_n = sim._key(farm, plot, window)
    with sim.store._lock, sim.store._connect() as conn:
        conn.execute("BEGIN")
        if window_n is None:
            key_a = vent_resource_key(farm_n, plot_n, "a")
            key_b = vent_resource_key(farm_n, plot_n, "b")
            if sim._state_row(conn, key_a) is not None or sim._state_row(conn, key_b) is not None:
                projection = sim._project_group_conn(conn, farm_n, plot_n, now=at)
            else:
                projection = sim._project_state_conn(conn, key, farm_n, plot_n, now=at, window=None)
        else:
            projection = sim._project_state_conn(conn, key, farm_n, plot_n, now=at, window=window_n)
        result = _assess_projection(sim, conn, projection, at)
    return {**result, "farm": farm_n, "plot": plot_n, "assessed_at": at.isoformat(),
            "simulation_only": True, "control_enabled": False,
            "hardware_actuated": False, "automatic_retry_allowed": False}
