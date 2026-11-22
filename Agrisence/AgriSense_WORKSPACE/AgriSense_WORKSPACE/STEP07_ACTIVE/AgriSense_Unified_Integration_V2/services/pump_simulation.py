"""Persistent software-only pump simulation lifecycle (M3-D).

A separate simulation accounting boundary, distinct from the production
confirmed-delivery ledger. Simulated deliveries are permanently marked
simulated and are never written to irrigation_events (which records measured,
physically-delivered water).

States (see docs/M3/M3_D_PUMP_SIMULATION_STATE_MACHINE.md):

    command_created -> command_acknowledged -> simulated_running
      -> awaiting_confirmation -> confirmed
    any non-terminal state -> failed | cancelled   (terminal outcomes)

Design contract:
- Recommendation is read-only: nothing in this module records a recommendation.
- Each transition is an explicit event bound to the operation, farm, plot,
  expected version and a relevant timestamp.
- Replay is idempotent only for an identical event (same id + scope + payload).
- Transactional persistence via SQLite BEGIN IMMEDIATE; a failure cannot leave
  a partially committed state/ledger update.
- Injected clock for repeatable tests; no real-time sleeps.
- Timeouts are detected when the simulator is advanced or queried (documented);
  there is no always-running physical watchdog.
- `simulated_pump_running` is reported separately from `pump_on`; no physical
  command, pump or actuator exists anywhere in this module.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

TERMINAL_STATES = ("confirmed", "failed", "cancelled")
NON_TERMINAL_STATES = ("command_created", "command_acknowledged", "simulated_running", "awaiting_confirmation")
VALID_EVENT_TYPES = ("create", "acknowledge", "start", "stop", "confirm", "fail", "cancel")

STATUS_FROM_EVENT = {
    "acknowledge": "command_acknowledged",
    "start": "simulated_running",
    "stop": "awaiting_confirmation",
    "confirm": "confirmed",
    "fail": "failed",
    "cancel": "cancelled",
}

ALLOWED_TRANSITIONS = {
    "command_created": ("acknowledge", "fail", "cancel"),
    "command_acknowledged": ("start", "fail", "cancel"),
    "simulated_running": ("stop", "fail", "cancel"),
    "awaiting_confirmation": ("confirm", "fail", "cancel"),
    "confirmed": (),
    "failed": (),
    "cancelled": (),
}

# Timeout (seconds) in each pending state, detected lazily at advance/query.
TIMEOUTS = {
    "command_created": 300,
    "command_acknowledged": 300,
    "simulated_running": 600,
    "awaiting_confirmation": 900,
}

DEFAULT_FLOW_TOLERANCE_PCT = 15.0


class PumpSimulationError(ValueError):
    pass


def _utc_iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _parse_time(value, field):
    if isinstance(value, datetime):
        ts = value
    elif isinstance(value, str):
        try:
            ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise PumpSimulationError(f"{field} must be ISO-8601") from exc
    else:
        raise PumpSimulationError(f"{field} must be an ISO-8601 timestamp or datetime")
    if ts.tzinfo is None or ts.utcoffset() is None:
        raise PumpSimulationError(f"{field} must include timezone information")
    return ts


def resource_key(farm, plot, crop, medium, method, environment):
    """Stable simulation-resource identity.

    Descriptive metadata (stage, comments, request identity) is deliberately NOT
    part of the identity: changing it must never reset the resource's active
    operation or usage budget.
    """
    if not isinstance(crop, str) or not crop.strip():
        raise PumpSimulationError("crop is required")
    if not isinstance(medium, str) or not medium.strip():
        raise PumpSimulationError("medium is required")
    if not isinstance(method, str) or not method.strip():
        raise PumpSimulationError("method is required")
    if not isinstance(environment, str) or environment not in ("open_field", "greenhouse"):
        raise PumpSimulationError("environment must be 'open_field' or 'greenhouse'")
    if farm is not None and (not isinstance(farm, str) or not farm.strip()):
        raise PumpSimulationError("farm must be a non-empty string when provided")
    if plot is not None and (not isinstance(plot, str) or not plot.strip()):
        raise PumpSimulationError("plot must be a non-empty string when provided")
    return "|".join([
        farm.strip().lower() if farm else "-",
        plot.strip().lower() if plot else "-",
        crop.strip().lower(),
        medium.strip().lower(),
        method.strip().lower(),
        environment.lower(),
    ])


def _fingerprint(payload):
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)


class PumpSimulation:
    """Persistent software-only pump simulation lifecycle.

    `store` is a services.persistence.GreenhouseStore (ledger schema).
    No physical pump/actuator is involved.
    """

    def __init__(self, store):
        self.store = store

    # ---- helpers --------------------------------------------------------
    def _now(self, now=None):
        if now is None:
            return datetime.now(timezone.utc)
        return _parse_time(now, "now")

    def _local_day(self, ts, tz):
        return ts.astimezone(tz).date().isoformat()

    def _row(self, conn, operation_id):
        row = conn.execute(
            "SELECT payload FROM pump_simulation_operations WHERE operation_id=?",
            (operation_id,),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["payload"])

    def _events(self, conn, operation_id):
        rows = conn.execute(
            "SELECT event_id, event_type, expected_version, timestamp_utc, outcome, payload FROM pump_simulation_events "
            "WHERE operation_id=? ORDER BY timestamp_utc ASC, rowid ASC",
            (operation_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def _dict(self, record):
        out = {k: v for k, v in record.items() if k != "_record_fingerprint"}
        out["simulated_pump_running"] = record["status"] == "simulated_running"
        out["simulated"] = True
        out["physical_pump_command"] = False
        return out

    # ---- lazy timeout -----------------------------------------------------
    def _maybe_timeout(self, conn, record, now):
        """Timeout detection (lazy — on advance/query). Returns updated record."""
        if record["status"] in TERMINAL_STATES:
            return record
        updated = _parse_time(record["updated_at"], "updated_at")
        timeout = TIMEOUTS.get(record["status"], 600)
        if (now - updated).total_seconds() <= timeout:
            return record
        prior_status = record["status"]
        # Append a timeout event (deterministic id, never replays).
        timeout_event_id = f"timeout:{record['operation_id']}:{record['version']}"
        already = conn.execute(
            "SELECT 1 FROM pump_simulation_events WHERE event_id=?", (timeout_event_id,),
        ).fetchone()
        if already:
            return record
        new_version = int(record["version"]) + 1
        record = {
            **record,
            "status": "failed",
            "version": new_version,
            "reservation_ml": 0.0,
            "uncertain_ml": float(record.get("reservation_ml") or 0.0),
            "updated_at": _utc_iso(now),
        }
        self._persist(conn, record)
        conn.execute("""INSERT INTO pump_simulation_events (
            event_id, operation_id, resource_key, event_type, expected_version,
            timestamp_utc, outcome, payload)
            VALUES (?,?,?,?,?,?,?,?)""", (
            timeout_event_id, record["operation_id"], record["resource_key"], "fail",
            int(record["version"]) - 1, _utc_iso(now), "timeout",
            json.dumps({
                "event_type": "fail",
                "expected_version": int(record["version"]) - 1,
                "from_state": prior_status,
                "to_state": "failed",
                "reason": f"timeout: exceeded {timeout}s in state {prior_status!r}",
                "evidence": {},
                "note": "lazy timeout on advance or query",
            }, ensure_ascii=False, allow_nan=False),
        ))
        return record

    def _persist(self, conn, record):
        conn.execute("""UPDATE pump_simulation_operations SET
            status=?, version=?, reservation_ml=?, delivered_ml=?, uncertain_ml=?,
            estimated_run_s=?, updated_at=?, payload=?
            WHERE operation_id=?""", (
            record["status"], record["version"], record["reservation_ml"],
            record["delivered_ml"], record["uncertain_ml"], record["estimated_run_s"],
            record["updated_at"],
            json.dumps(record, ensure_ascii=False, allow_nan=False),
            record["operation_id"],
        ))

    # ---- create ---------------------------------------------------------
    def create_operation(
        self,
        *,
        event_id: str,
        farm: Optional[str],
        plot: Optional[str],
        crop: str,
        medium: str,
        method: str,
        environment: str,
        proposed_dose_ml: float,
        estimated_run_s: float,
        nominal_flow_ml_per_min: float,
        max_daily_ml: float,
        max_cycle_ml: float,
        max_run_s: float,
        now=None,
        payload: Optional[dict] = None,
    ) -> dict:
        if not isinstance(event_id, str) or not event_id.strip():
            raise PumpSimulationError("event_id is required")
        event_id = event_id.strip()
        now = self._now(now)
        key = resource_key(farm, plot, crop, medium, method, environment)

        for label, value in (("proposed_dose_ml", proposed_dose_ml),
                             ("nominal_flow_ml_per_min", nominal_flow_ml_per_min),
                             ("max_daily_ml", max_daily_ml),
                             ("max_cycle_ml", max_cycle_ml),
                             ("max_run_s", max_run_s)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise PumpSimulationError(f"{label} must be a finite number")
        if proposed_dose_ml <= 0:
            raise PumpSimulationError("proposed_dose_ml must be positive")
        if nominal_flow_ml_per_min <= 0:
            raise PumpSimulationError("nominal_flow_ml_per_min must be positive")
        if max_daily_ml <= 0 or max_cycle_ml <= 0 or max_run_s <= 0:
            raise PumpSimulationError("limits and max_run_s must be positive")
        if estimated_run_s is not None and (isinstance(estimated_run_s, bool)
                                             or not isinstance(estimated_run_s, (int, float))
                                             or not math.isfinite(float(estimated_run_s))
                                             or estimated_run_s < 0):
            raise PumpSimulationError("estimated_run_s must be a finite non-negative number when provided")

        tz = self.store.trusted_tz
        today = self._local_day(now, tz)

        create_fingerprint = _fingerprint({
            "event_type": "create",
            "resource_key": key, "farm": farm, "plot": plot,
            "crop": crop, "medium": medium, "method": method,
            "environment": environment,
            "proposed_dose_ml": float(proposed_dose_ml),
            "estimated_run_s": estimated_run_s,
            "nominal_flow_ml_per_min": float(nominal_flow_ml_per_min),
            "max_daily_ml": float(max_daily_ml),
            "max_cycle_ml": float(max_cycle_ml),
            "max_run_s": float(max_run_s),
        })

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")

            # idempotent create replay
            existing = conn.execute(
                "SELECT operation_id, payload FROM pump_simulation_events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing is not None:
                if _fingerprint(json.loads(existing["payload"] or "{}")) == create_fingerprint:
                    op = self._row(conn, existing["operation_id"])
                    return {**self._dict(op), "duplicate": True,
                            "event_recorded": {"duplicate": True, "note": "identical create replay"}}
                raise PumpSimulationError(
                    f"event_id {event_id!r} is already recorded with a different create payload; "
                    "refusing to overwrite inconsistent create data"
                )

            # at most one active operation per resource
            active = conn.execute(
                "SELECT operation_id, status FROM pump_simulation_operations WHERE resource_key=? AND status IN (?,?,?,?)",
                (key, *NON_TERMINAL_STATES),
            ).fetchall()
            if active:
                raise PumpSimulationError(
                    f"an incompatible active simulated operation {active[0]['operation_id']!r} already exists "
                    f"for this resource (status={active[0]['status']!r}); fail or cancel it first"
                )

            # ---- accounting ----
            persisted_daily = 0.0
            persisted_cycle = 0.0
            try:
                stored = self.store.get_irrigation_state(crop, medium, method, now,
                                                         farm=farm, plot=plot, timezone=tz)
            except Exception:
                stored = None
            if stored:
                try:
                    persisted_daily = float(stored.get("daily_used_ml") or 0.0)
                    persisted_cycle = float(stored.get("cycle_used_ml") or 0.0)
                except (TypeError, ValueError):
                    persisted_daily = 0.0
                    persisted_cycle = 0.0

            sim_rows = conn.execute(
                "SELECT status, reservation_ml, delivered_ml, uncertain_ml, created_at "
                "FROM pump_simulation_operations WHERE resource_key=?", (key,),
            ).fetchall()
            intended_today = 0.0
            delivered_today = 0.0
            cycle_extra = 0.0
            for row in sim_rows:
                status = row["status"]
                try:
                    created_ts = _parse_time(row["created_at"], "created_at")
                    created_day = self._local_day(created_ts, tz)
                except Exception:
                    created_day = today
                reservation = float(row["reservation_ml"] or 0.0)
                delivered = float(row["delivered_ml"] or 0.0)
                uncertain = float(row["uncertain_ml"] or 0.0)
                if status in NON_TERMINAL_STATES:
                    intended_today += reservation
                    cycle_extra += reservation
                elif status == "confirmed":
                    cycle_extra += delivered
                    if created_day == today:
                        delivered_today += delivered
                else:
                    # failed/cancelled: uncertain, conservatively never disappears
                    cycle_extra += uncertain
                    if created_day == today:
                        intended_today += uncertain

            used_daily = persisted_daily + intended_today + delivered_today
            remaining_daily = max(0.0, float(max_daily_ml) - used_daily)
            used_cycle = persisted_cycle + cycle_extra
            remaining_cycle = max(0.0, float(max_cycle_ml) - used_cycle)

            proposed = min(float(proposed_dose_ml), remaining_daily, remaining_cycle)
            run_est = proposed / float(nominal_flow_ml_per_min) * 60.0
            if run_est > float(max_run_s):
                run_est = float(max_run_s)
                proposed = run_est / 60.0 * float(nominal_flow_ml_per_min)
            dose = math.floor(proposed * 10) / 10.0
            run_final = math.floor((dose / float(nominal_flow_ml_per_min) * 60.0) * 10) / 10.0
            if run_final > float(max_run_s):
                run_final = float(max_run_s)
                dose = math.floor((run_final / 60.0 * float(nominal_flow_ml_per_min)) * 10) / 10.0
            if dose <= 0 or run_final <= 0:
                raise PumpSimulationError(
                    "no permitted irrigation volume remains for this resource "
                    f"(daily remaining={remaining_daily:.1f}ml, cycle remaining={remaining_cycle:.1f}ml)"
                )

            operation_id = f"sim-{event_id}"
            ts = _utc_iso(now)
            record = {
                "operation_id": operation_id,
                "resource_key": key,
                "farm": farm.strip() if farm else None,
                "plot": plot.strip() if plot else None,
                "crop": crop,
                "medium": medium,
                "method": method,
                "environment": environment,
                "status": "command_created",
                "version": 1,
                "proposed_dose_ml": float(proposed_dose_ml),
                "reserved_dose_ml": float(dose),
                "estimated_run_s": float(estimated_run_s) if estimated_run_s is not None else run_final,
                "nominal_flow_ml_per_min": float(nominal_flow_ml_per_min),
                "reservation_ml": float(dose),
                "delivered_ml": 0.0,
                "uncertain_ml": 0.0,
                "max_daily_ml": float(max_daily_ml),
                "max_cycle_ml": float(max_cycle_ml),
                "max_run_s": float(max_run_s),
                "created_by_event_id": event_id,
                "created_at": ts,
                "updated_at": ts,
                "payload": payload or {},
            }
            conn.execute("""INSERT INTO pump_simulation_operations (
                operation_id, resource_key, farm, plot, crop, medium, method, environment,
                status, version, proposed_dose_ml, estimated_run_s, nominal_flow_ml_per_min,
                reservation_ml, delivered_ml, uncertain_ml, created_by_event_id,
                created_at, updated_at, payload)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                record["operation_id"], record["resource_key"], record["farm"], record["plot"],
                record["crop"], record["medium"], record["method"], record["environment"],
                record["status"], record["version"], record["proposed_dose_ml"],
                record["estimated_run_s"], record["nominal_flow_ml_per_min"],
                record["reservation_ml"], record["delivered_ml"], record["uncertain_ml"],
                record["created_by_event_id"], record["created_at"], record["updated_at"],
                json.dumps(record, ensure_ascii=False, allow_nan=False),
            ))
            conn.execute("""INSERT INTO pump_simulation_events (
                event_id, operation_id, resource_key, event_type, expected_version,
                timestamp_utc, outcome, payload)
                VALUES (?,?,?,?,?,?,?,?)""", (
                event_id, operation_id, key, "create", 0,
                ts, "created",
                json.dumps({
                    "event_type": "create",
                    "resource_key": key, "farm": farm, "plot": plot,
                    "crop": crop, "medium": medium, "method": method,
                    "environment": environment,
                    "proposed_dose_ml": float(proposed_dose_ml),
                    "estimated_run_s": estimated_run_s,
                    "nominal_flow_ml_per_min": float(nominal_flow_ml_per_min),
                    "max_daily_ml": float(max_daily_ml),
                    "max_cycle_ml": float(max_cycle_ml),
                    "max_run_s": float(max_run_s),
                }, ensure_ascii=False, allow_nan=False),
            ))

        return self._dict(record)

    # ---- transitions ------------------------------------------------------
    def transition(self, operation_id, *, event_type, event_id, expected_version,
                  now=None, evidence=None, farm=None, plot=None) -> dict:
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise PumpSimulationError("operation_id is required")
        if event_type not in VALID_EVENT_TYPES or event_type == "create":
            raise PumpSimulationError("event_type must be one of acknowledge|start|stop|confirm|fail|cancel")
        if not isinstance(event_id, str) or not event_id.strip():
            raise PumpSimulationError("event_id is required")
        event_id = event_id.strip()
        now = self._now(now)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            record = self._row(conn, operation_id)
            if record is None:
                raise PumpSimulationError(f"unknown operation {operation_id!r}")

            # farm/plot scope contract (optional on the call; must not conflict)
            if farm is not None and farm != record["farm"]:
                raise PumpSimulationError(
                    f"farm {farm!r} does not match the operation's farm {record['farm']!r}")
            if plot is not None and plot != record["plot"]:
                raise PumpSimulationError(
                    f"plot {plot!r} does not match the operation's plot {record['plot']!r}")

            # replay of this event: identical payload -> idempotent duplicate
            incoming_fingerprint = _fingerprint({
                "event_type": event_type,
                "expected_version": expected_version,
                "evidence": evidence or {},
            })
            existing_event = conn.execute(
                "SELECT operation_id, payload FROM pump_simulation_events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing_event is not None:
                stored_payload = json.loads(existing_event["payload"] or "{}")
                stored_fingerprint = _fingerprint({
                    "event_type": stored_payload.get("event_type"),
                    "expected_version": stored_payload.get("expected_version"),
                    "evidence": stored_payload.get("evidence") or {},
                })
                if stored_fingerprint == incoming_fingerprint:
                    if existing_event["operation_id"] != operation_id:
                        raise PumpSimulationError(
                            f"event_id {event_id!r} is already recorded for a different operation; "
                            "cannot reuse the same event id across operations")
                    return {**self._dict(record), "duplicate": True,
                            "event_recorded": {"duplicate": True, "note": "identical replay"}}
                raise PumpSimulationError(
                    f"event_id {event_id!r} is already recorded with a different payload; "
                    "refusing to overwrite inconsistent transition data"
                )

            # lazy timeout handling (advance/query). A timed-out operation is now
            # failed; a subsequent transition attempt is then rejected honestly.
            record = self._maybe_timeout(conn, record, now)

            if record["status"] in TERMINAL_STATES:
                raise PumpSimulationError(
                    f"operation {operation_id!r} is already in terminal state {record['status']!r}; "
                    "no further transitions are allowed"
                )

            if int(expected_version) != int(record["version"]):
                raise PumpSimulationError(
                    f"expected_version {expected_version!r} does not match current version {record['version']}; "
                    "stale or out-of-order events cannot advance an operation"
                )

            # event-type-specific evidence validation
            confirm_outcome = None
            fail_reason = None
            cancel_reason = None
            confirm_deliverable = None

            if event_type == "acknowledge":
                pass
            elif event_type == "start":
                pass
            elif event_type == "stop":
                pass
            elif event_type == "confirm":
                confirm_deliverable, confirm_outcome = self._validate_confirm_evidence(
                    record, evidence, now, conn)
            elif event_type == "fail":
                if not isinstance(evidence, dict) or not isinstance(evidence.get("reason"), str) or not evidence["reason"].strip():
                    raise PumpSimulationError("fail requires an evidence object with a non-empty reason")
                fail_reason = evidence["reason"].strip()
            elif event_type == "cancel":
                cancel_reason = (evidence.get("reason").strip()
                                 if isinstance(evidence, dict) and isinstance(evidence.get("reason"), str) and evidence.get("reason").strip()
                                 else "cancelled")

            if event_type not in ALLOWED_TRANSITIONS.get(record["status"], ()):
                raise PumpSimulationError(
                    f"invalid transition {event_type!r} from state {record['status']!r}")

            old_status = record["status"]
            new_version = int(record["version"]) + 1
            old_reservation = float(record.get("reservation_ml") or 0.0)

            if event_type == "confirm":
                if confirm_outcome == "confirmed":
                    new_status = "confirmed"
                    delivered = float(confirm_deliverable["delivered_ml"])
                    new_reservation = 0.0
                    new_delivered = delivered
                    new_uncertain = float(record.get("uncertain_ml") or 0.0)
                    boundary_note = confirm_outcome
                else:  # flow fault (under/over delivery) -> failed, never confirmed
                    new_status = "failed"
                    delivered = 0.0
                    new_reservation = 0.0
                    new_delivered = 0.0
                    new_uncertain = old_reservation
                    boundary_note = confirm_outcome
            elif event_type == "fail":
                new_status = "failed"
                new_reservation = 0.0
                new_delivered = float(record.get("delivered_ml") or 0.0)
                new_uncertain = old_reservation + float(record.get("uncertain_ml") or 0.0)
            elif event_type == "cancel":
                new_status = "cancelled"
                new_reservation = 0.0
                new_delivered = float(record.get("delivered_ml") or 0.0)
                new_uncertain = old_reservation + float(record.get("uncertain_ml") or 0.0)
            else:
                new_status = STATUS_FROM_EVENT[event_type]
                new_reservation = float(record.get("reservation_ml") or 0.0)
                new_delivered = float(record.get("delivered_ml") or 0.0)
                new_uncertain = float(record.get("uncertain_ml") or 0.0)

            record = {
                **record,
                "status": new_status,
                "version": new_version,
                "reservation_ml": new_reservation,
                "delivered_ml": new_delivered,
                "uncertain_ml": new_uncertain,
                "updated_at": _utc_iso(now),
            }
            self._persist(conn, record)

            if event_type == "fail":
                outcome = "failed"
                reason = fail_reason
            elif event_type == "cancel":
                outcome = "cancelled"
                reason = cancel_reason
            elif event_type == "confirm" and confirm_outcome != "confirmed":
                outcome = "flow_fault"
                reason = confirm_outcome
            else:
                outcome = "applied"
                reason = None

            event_payload = {
                "event_type": event_type,
                "expected_version": int(record["version"]) - 1,
                "from_state": old_status,
                "to_state": new_status,
                "reason": reason,
                "evidence": evidence or {},
            }

            conn.execute("""INSERT INTO pump_simulation_events (
                event_id, operation_id, resource_key, event_type, expected_version,
                timestamp_utc, outcome, payload)
                VALUES (?,?,?,?,?,?,?,?)""", (
                event_id, record["operation_id"], record["resource_key"],
                event_type, int(record["version"]) - 1, _utc_iso(now), outcome,
                json.dumps(event_payload, ensure_ascii=False, allow_nan=False),
            ))

            return {**self._dict(record),
                    "event_recorded": {"duplicate": False, "outcome": outcome, "event_id": event_id}}

    def _validate_confirm_evidence(self, record, evidence, now, conn):
        if not isinstance(evidence, dict):
            raise PumpSimulationError("confirm requires an evidence object")
        delivered = evidence.get("delivered_ml")
        if isinstance(delivered, bool) or not isinstance(delivered, (int, float)) or not math.isfinite(float(delivered)) or float(delivered) <= 0:
            raise PumpSimulationError("confirm evidence delivered_ml must be a finite positive number")
        ts = evidence.get("timestamp")
        if ts is None:
            raise PumpSimulationError("confirm evidence requires a timestamp")
        try:
            ts = _parse_time(ts, "evidence.timestamp")
        except PumpSimulationError:
            raise PumpSimulationError("confirm evidence timestamp must be timezone-aware")
        updated = _parse_time(record.get("updated_at"), "updated_at")
        if ts < updated - timedelta(seconds=1):
            raise PumpSimulationError(
                "confirm evidence timestamp precedes the most recent operation event; "
                "feedback must come after the stop event")
        if ts > now + timedelta(seconds=60):
            raise PumpSimulationError("confirm evidence timestamp is in the future")
        quality = evidence.get("quality", "ok")
        if isinstance(quality, str) and quality.strip().lower() in ("faulted", "invalid", "failed"):
            raise PumpSimulationError(f"confirm evidence quality is not ok: {quality!r}")

        provenance = evidence.get("calibration_provenance")
        if not isinstance(provenance, str) or not provenance.strip():
            raise PumpSimulationError(
                "confirm evidence requires calibration_provenance (e.g. 'synthetic_fixture' or 'unverified'); "
                "no fabricated calibration is allowed")
        provenance = provenance.strip().lower()
        if provenance == "synthetic_fixture" and evidence.get("synthetic") is not True:
            raise PumpSimulationError("synthetic_fixture calibration requires evidence.synthetic to be true")
        if provenance not in ("synthetic_fixture", "unverified"):
            raise PumpSimulationError(
                "calibration_provenance must be 'synthetic_fixture' or 'unverified'; "
                "verified physical calibration is out of scope for the simulation")

        reservation = float(record.get("reservation_ml") or 0.0)
        if reservation <= 0:
            raise PumpSimulationError("no reservation remains for this operation")
        tolerance = evidence.get("tolerance_pct")
        if tolerance is None:
            tolerance = DEFAULT_FLOW_TOLERANCE_PCT
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or not math.isfinite(float(tolerance)) or not 0 <= float(tolerance) <= 100:
            raise PumpSimulationError("confirm evidence tolerance_pct must be between 0 and 100")
        tolerance = float(tolerance)
        lower = reservation * (1 - tolerance / 100)
        upper = reservation * (1 + tolerance / 100)
        tolerance_note = f"within tolerance of reservation {reservation:.1f}ml"
        if float(delivered) < lower or float(delivered) > upper:
            return {"delivered_ml": float(delivered)}, (
                "flow_fault: under-delivery" if float(delivered) < lower
                else "flow_fault: over-delivery"
            )
        return {"delivered_ml": float(delivered), "calibration_provenance": provenance,
                "synthetic": bool(evidence.get("synthetic")), "tolerance_pct": tolerance,
                "note": tolerance_note}, "confirmed"

    # ---- replay introspection --------------------------------------------
    def get(self, operation_id, *, now=None):
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise PumpSimulationError("operation_id is required")
        now = self._now(now)
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            record = self._row(conn, operation_id)
            if record is None:
                raise PumpSimulationError(f"unknown operation {operation_id!r}")
            record = self._maybe_timeout(conn, record, now)
            out = self._dict(record)
            out["events"] = self._events(conn, operation_id)
            return out

    def list_operations(self, resource_key=None, *, status=None):
        with self.store._connect() as conn:
            if resource_key is None:
                rows = conn.execute(
                    "SELECT payload FROM pump_simulation_operations ORDER BY created_at DESC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload FROM pump_simulation_operations WHERE resource_key=? ORDER BY created_at DESC",
                    (resource_key,),
                ).fetchall()
            out = []
            for row in rows:
                record = json.loads(row["payload"])
                if status is not None:
                    if status == "non_terminal" and record["status"] in TERMINAL_STATES:
                        continue
                    if status != "non_terminal" and record["status"] != status:
                        continue
                out.append(self._dict(record))
            return out

    def accounting_for_resource(self, resource_key, *, now=None, farm=None, plot=None,
                                 crop=None, medium=None, method=None, environment=None):
        """Intended/reserved/delivered/uncertain accounting for one resource.

        Conservative: failures/cancellations never disappear from accounting;
        they remain as uncertain quantities.
        """
        now = self._now(now)
        tz = self.store.trusted_tz
        today = self._local_day(now, tz)
        with self.store._connect() as conn:
            rows = conn.execute(
                "SELECT status, reservation_ml, delivered_ml, uncertain_ml, created_at "
                "FROM pump_simulation_operations WHERE resource_key=?",
                (resource_key,),
            ).fetchall()
        intended = 0.0
        delivered_today = 0.0
        uncertain_all = 0.0
        cycle_extra = 0.0
        for row in rows:
            status = row["status"]
            reservation = float(row["reservation_ml"] or 0.0)
            delivered = float(row["delivered_ml"] or 0.0)
            uncertain = float(row["uncertain_ml"] or 0.0)
            try:
                created_day = self._local_day(_parse_time(row["created_at"], "created_at"), tz)
            except Exception:
                created_day = today
            if status in NON_TERMINAL_STATES:
                intended += reservation
                cycle_extra += reservation
            elif status == "confirmed":
                cycle_extra += delivered
                if created_day == today:
                    delivered_today += delivered
            else:
                uncertain_all += uncertain
                cycle_extra += uncertain
        return {
            "resource_key": resource_key,
            "intended_reserved_ml": intended,
            "delivered_simulated_today_ml": delivered_today,
            "uncertain_ml": uncertain_all,
            "cycle_quantities_ml": cycle_extra,
            "non_terminal_operations": sum(1 for r in rows if r["status"] in NON_TERMINAL_STATES),
            "terminal_operations": sum(1 for r in rows if r["status"] in TERMINAL_STATES),
        }


