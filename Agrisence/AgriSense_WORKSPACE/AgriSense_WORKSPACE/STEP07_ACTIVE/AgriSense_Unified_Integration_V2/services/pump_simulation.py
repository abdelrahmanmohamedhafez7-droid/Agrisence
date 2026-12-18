"""Persistent software-only pump simulation lifecycle (M3-D).

A separate simulation accounting boundary, distinct from the production
confirmed-delivery ledger. Simulated deliveries are permanently marked
simulated and are never written to irrigation_events (which records measured,
physically-delivered water).

States (see docs/M3/M3_D_PUMP_SIMULATION_STATE_MACHINE.md):

    command_created -> command_acknowledged -> simulated_running
      -> awaiting_confirmation -> confirmed
    any non-terminal state -> failed | cancelled   (terminal outcomes)

Hardened M3-D architecture (independent-review corrections):
- A lifecycle operation is created ONLY from a valid, positive, server-recomputed
  Rule 4 simulation decision (atomic, inside the same transaction as the
  reservation/authorization). No caller-supplied dose, limit, runtime or
  tolerance can grant authority.
- Strict double opt-in (simulation=true AND simulation_confirmed=true) at the
  lifecycle authorization boundary; the persisted authorization is verified on
  every transition.
- Resource identity is stable: canonical farm/plot scope ("v1:"-encoded,
  collision-safe). Descriptive metadata (crop, medium, method, environment,
  stage) never resets the resource's accounting.
- Authoritative limits are server-governed: a persisted per-resource policy
  (limits + tolerance) established from the first validated decision governs
  all future operations. Arbitrary limit changes are rejected; legitimate
  changes are explicit, auditable and only allowed with no active operation.
- Runtime enforcement is op-specific: estimated runtime is server-computed;
  simulated runtime is bounded by max_run_s and enforced lazily on
  advance/query/create/transition.
- Water-source safety evidence is re-validated at start (fresh, matching the
  bound source type) and at stop (adverse events fail the op explicitly).
- Confirmation is hard-capped by server-governed tolerance AND the remaining
  daily/cycle limits; excessive evidence becomes an explicit fault, never a
  clipped success.
- Authoritative reads fail closed: store read failures or malformed payloads
  never fall back to zero usage.
- Lazy timeout reconciliation is committed exactly once and before any
  rejection transition attempt.
- Day attribution uses trusted per-farm timezone and event timestamps (never
  caller-supplied offsets).
- get / list_operations / accounting_for_resource / create / transition all
  reconcile lazily, consistently, and commit the reconciliation.
- list_operations/create/accounting distinguish read-only rendering from
  documented lazy reconciliation.

The module performs NO physical actuation of any kind.
"""
from __future__ import annotations

import json
import sqlite3
import math
import os
from fractions import Fraction
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from services.water_source import resolve_water_source
from services.rule4_simulation import (
    Rule4SimulationError,
    load_simulation_thresholds,
    simulation_irrigation_decision,
)

TERMINAL_STATES = ("confirmed", "failed", "cancelled")
NON_TERMINAL_STATES = ("command_created", "command_acknowledged", "simulated_running", "awaiting_confirmation")
VALID_EVENT_TYPES = ("acknowledge", "start", "stop", "confirm", "fail", "cancel")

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

# Fixed lazy-timeout windows (seconds) per non-running state, detected on
# advance/query. simulated_running is governed by the op-specific authorized
# runtime deadline (started_at + max_run_s) — never a fixed 600s value.
TIMEOUTS = {
    "command_created": 300,
    "command_acknowledged": 300,
    "awaiting_confirmation": 900,
}

DEFAULT_FLOW_TOLERANCE_PCT = 15.0
DEFAULT_LOW_TANK_PCT = 5.0
DEFAULT_TANK_MAX_AGE_S = 600.0
DEFAULT_WAIT_S = 300.0
DEFAULT_MIN_RESPONSE_PCT = 0.5
AUTHORIZATION_FRESHNESS_S = 900  # 15 minutes; operations start after expiry are rejected
CONFIRM_FUTURE_GRACE_S = 60
TIMING_SLEEP_SLACK_S = 1
# Declared temporal-resolution floor (seconds) below which a simulated
# duration/rate/volume comparison is not a meaningful measurement.
# Below the floor the confirm path reports an explicit insufficient-evidence
# outcome — it is NEVER confirmed merely because the recorded duration is short.
MIN_OBSERVABLE_DURATION_S = 5.0


class PumpSimulationError(ValueError):
    """Hard validation error for the pump simulation subsystem."""
    pass


def _feedback_flag(value):
    """Optional absent claim defaults false; supplied flags must be booleans."""
    if value is None:
        return False
    if not isinstance(value, bool):
        raise PumpSimulationError("require_flow_feedback must be a boolean when provided")
    return value


def _utc_iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _f03_utc_z(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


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


def _norm_scope(farm, plot):
    farm_n = farm.strip().lower() if isinstance(farm, str) and farm.strip() else None
    plot_n = plot.strip().lower() if isinstance(plot, str) and plot.strip() else None
    return farm_n, plot_n


def resource_key(farm, plot):
    """Collision-safe, stable simulation-resource identity.

    For this single-resource-per-plot design, the canonical identity is the
    (farm, plot) scope ONLY — never crop, medium, method, environment, stage
    or any other descriptive metadata. Structured (JSON-encoded) to avoid
    delimiter collisions (P0-5).
    """
    if farm is not None and not isinstance(farm, str):
        raise PumpSimulationError("farm must be a non-empty string when provided")
    if plot is not None and not isinstance(plot, str):
        raise PumpSimulationError("plot must be a non-empty string when provided")
    if farm is not None and not farm.strip():
        raise PumpSimulationError("farm must be a non-empty string when provided")
    if plot is not None and not plot.strip():
        raise PumpSimulationError("plot must be a non-empty string when provided")
    farm_n, plot_n = _norm_scope(farm, plot)
    return "v1:" + json.dumps([farm_n, plot_n], ensure_ascii=False, separators=(",", ":"))


def legacy_resource_key(farm, plot, crop, medium, method, environment):
    """REMOVED legacy identity (pipe-joined, descriptive-metadata-dependent).

    Kept only so tests can document the intentional replacement contract.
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
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str, allow_nan=False)


def _canonical_evidence(raw):
    """Canonicalize an evidence payload for replay identity.

    Only server-generated, non-semantic derived metadata is excluded:
    ``freshness_seconds`` (a server-computed value recomputed at read time).
    Measurement facts are NEVER dropped: values, units, types, modes, quality,
    and timestamps are safety-relevant observations. A replay that carries a
    different measurement time, degraded quality, or different values is a
    safety-relevant NEW observation and must not compare equal to the recorded
    event (it needs a fresh event identity). A replay with identical
    measurements is the idempotent duplicate.
    """
    if isinstance(raw, dict):
        out = {}
        for k, v in raw.items():
            if k == "freshness_seconds":
                continue
            out[k] = _canonical_evidence(v)
        return out
    if isinstance(raw, list):
        return [_canonical_evidence(v) for v in raw]
    return raw


def _trusted_farm_timezone(farm):
    """Use the shared strict trusted calendar resolver, not advisory fallback."""
    from services.weather_provider import trusted_farm_timezone
    return trusted_farm_timezone(farm)


def _source_is_ok(evidence, now, policy=None):
    """Resolve a structured water-source evidence object without raising.

    Hard safety constraints (tank max age, low-tank threshold) come from the
    server-persisted policy when supplied — never from the caller.
    """
    if not isinstance(evidence, dict):
        return False
    try:
        return bool(resolve_water_source(
            evidence, now=now,
            tank_max_age_s=float((policy or {}).get("tank_max_age_s", DEFAULT_TANK_MAX_AGE_S)),
            low_tank_pct=float((policy or {}).get("low_tank_pct", DEFAULT_LOW_TANK_PCT)),
        ).get("ok"))
    except Exception:
        return False


def _source_reason(evidence, now, policy=None):
    if not isinstance(evidence, dict):
        return "source evidence unreadable"
    try:
        ws = resolve_water_source(
            evidence, now=now,
            tank_max_age_s=float((policy or {}).get("tank_max_age_s", DEFAULT_TANK_MAX_AGE_S)),
            low_tank_pct=float((policy or {}).get("low_tank_pct", DEFAULT_LOW_TANK_PCT)),
        )
        return str(ws.get("reason") or ws.get("status") or "unknown")
    except Exception:
        return "source evidence unreadable"


def _legacy_level_ok(evidence, now, policy=None):
    """Validate legacy water_level evidence (continuous tank reading, legacy scope).

    Hard safety constraints come from the server-persisted policy — never from
    the caller: the value must be strictly above the effective low-tank
    threshold, and its age must be within the effective freshness window
    (``tank_max_age_s``). A small future-slack (60 s) is allowed for clock
    skew. Never silently healed.
    """
    if not isinstance(evidence, dict):
        return False
    value = evidence.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        return False
    value = float(value)
    if not 0.0 <= value <= 100.0:
        return False
    low_tank_pct = float((policy or {}).get("low_tank_pct", DEFAULT_LOW_TANK_PCT))
    tank_max_age_s = float((policy or {}).get("tank_max_age_s", DEFAULT_TANK_MAX_AGE_S))
    if not (0.0 <= low_tank_pct < 100.0):
        return False
    if not math.isfinite(tank_max_age_s) or tank_max_age_s <= 0:
        return False
    if value <= low_tank_pct:
        return False
    unit = evidence.get("unit", "%")
    if not isinstance(unit, str) or unit.strip().lower() != "%":
        return False
    quality = evidence.get("quality")
    if not isinstance(quality, str) or quality.strip().lower() not in ("ok", "healthy"):
        return False
    ts = evidence.get("timestamp")
    try:
        ts = _parse_time(ts, "water_level.timestamp") if ts is not None else None
    except Exception:
        return False
    if ts is None:
        return False
    age = (now - ts).total_seconds()
    return -60 <= age <= tank_max_age_s


def _record_source_identity(source_type, source=None):
    """Canonical, replay-stable water-source identity of an authorized source.

    Only identity-bearing fields are captured (type, mode, alternative name,
    float-switch polarity). State-bearing fields (levels, switch state,
    availability, freshness, quality, timestamps) are NEVER part of the
    identity — they are re-observed from later evidence.
    """
    identity = {"type": source_type, "mode": None, "name": None, "polarity": None}
    if source_type == "tank":
        tank = (source or {}).get("tank") if isinstance(source, dict) else None
        if isinstance(tank, dict) and "float_switch" in tank:
            identity["mode"] = "float_switch"
            sw = tank.get("float_switch")
            polarity = sw.get("polarity") if isinstance(sw, dict) else None
            identity["polarity"] = polarity.strip().lower() if isinstance(polarity, str) and polarity.strip() else None
        else:
            identity["mode"] = "continuous_pct"
    elif source_type == "network":
        identity["mode"] = "network"
    elif source_type == "alternative":
        identity["mode"] = "alternative"
        alt = (source or {}).get("alternative") if isinstance(source, dict) else None
        name = alt.get("name") if isinstance(alt, dict) else None
        identity["name"] = name.strip().lower() if isinstance(name, str) and name.strip() else None
    elif source_type == "legacy_water_level":
        identity["mode"] = "legacy_water_level"
    return identity


def _source_identity_mismatch(auth, evidence):
    """Compare the authorized (persisted) water-source identity with the
    evidence's resolved identity.

    Returns a mismatch reason string, or None when the evidence is bound to
    the authorized source. A missing authorization identity is a mismatch —
    never silently accepted.
    """
    if not isinstance(evidence, dict):
        return "water_source evidence is not an object"
    expected = ((auth or {}).get("decision_snapshot") or {}).get("water_source_identity")
    if not isinstance(expected, dict):
        return "authorization snapshot has no recorded water-source identity"
    expected_type = expected.get("type")
    evidence_type = evidence.get("type")
    if evidence_type != expected_type:
        return (f"water source evidence type {evidence_type!r} does not match the authorized source "
                f"type {expected_type!r}")
    if expected_type == "legacy_water_level":
        # Legacy scope is bound separately (identity of the legacy reading).
        return None
    actual = _record_source_identity(evidence_type, evidence)
    if actual.get("mode") != expected.get("mode"):
        return (f"water source evidence mode {actual.get('mode')!r} does not match the authorized "
                f"source mode {expected.get('mode')!r}")
    if expected.get("polarity") is not None and actual.get("polarity") != expected.get("polarity"):
        return (f"water source evidence float-switch polarity {actual.get('polarity')!r} does not match the "
                f"authorized polarity {expected.get('polarity')!r}")
    if expected.get("name") is not None and actual.get("name") != expected.get("name"):
        return (f"water source evidence alternative {actual.get('name')!r} does not match the authorized "
                f"alternative {expected.get('name')!r}")
    return None


def _require_safe_policy_float(label, value, *, flow=False):
    """Never widen an existing limit when storing accepted numeric values.

    A flow rate affects volume and runtime in opposite directions, so it must
    convert exactly; a maximum may only convert exactly or downward.
    """
    converted = Fraction(float(value))
    original = Fraction(value)
    if (flow and converted != original) or (not flow and converted > original):
        raise PumpSimulationError(f"{label} cannot be represented without widening a limit")


def _first_operation_policy(resource_key, dose):
    """Documented first-operation effective policy.

    The FIRST policy for a resource is established from the validated
    decision-input dose (operational limits only — max_daily_ml,
    max_cycle_ml, max_run_s, nominal_flow_ml_per_min). These remain synthetic
    (research) values: they are NOT agronomist-verified. The hard safety
    constraints (low_tank_pct, tank_max_age_s, wait_s, min_response_pct) and
    the flow tolerance are always server-document defaults, never caller-
    supplied.
    """
    return {
        "resource_key": resource_key,
        "max_daily_ml": float(dose["max_daily_ml"]),
        "max_cycle_ml": float(dose["max_cycle_ml"]),
        "max_run_s": float(dose["max_run_s"]),
        "nominal_flow_ml_per_min": float(dose["flow_ml_per_min"]),
        "tolerance_pct": DEFAULT_FLOW_TOLERANCE_PCT,
        "low_tank_pct": DEFAULT_LOW_TANK_PCT,
        "tank_max_age_s": DEFAULT_TANK_MAX_AGE_S,
        "wait_s": DEFAULT_WAIT_S,
        "min_response_pct": DEFAULT_MIN_RESPONSE_PCT,
        "configured_by_event_id": None,
        "configured_at": None,
        "changes_audit": [],
        "source": "first_operation",
    }


def resolve_effective_policy(conn, resource_key, dose=None):
    """One shared, small policy-resolution mechanism.

    Returns ``(effective_policy, source)`` where source is ``"persisted"``
    (the server-governed per-resource policy — never caller-widened) or
    ``"first_operation"`` (documented first-operation defaults — operational
    limits from the validated dose; hard safety constraints and tolerance are
    server-document defaults).

    * Policy genuinely absent  → first-operation effective policy (requires a
      validated dose from the decision inputs).
    * Policy read failure      → exception propagates (fail closed).
    * Malformed persisted policy → PumpSimulationError (fail closed — never a
      more permissive default is substituted).
    """
    try:
        row = conn.execute(
            "SELECT * FROM pump_simulation_policies WHERE resource_key=?",
            (resource_key,),
        ).fetchone()
    except sqlite3.Error as exc:
        raise PumpSimulationError(
            "persisted policy is unreadable"
        ) from exc
    if row is not None:
        try:
            audit = json.loads(row["changes_audit"])
            if not isinstance(audit, list) or any(not isinstance(item, dict) for item in audit):
                raise ValueError("audit payload is not a list of records")
            if row["resource_key"] != resource_key:
                raise ValueError("policy resource identity mismatch")
            for label in ("configured_by_event_id", "configured_at"):
                if not isinstance(row[label], str) or not row[label].strip():
                    raise ValueError("policy configuration identity missing")
            _parse_time(row["configured_at"], "policy configured_at")
            # Empty audit is a supported legacy representation. Non-empty
            # records must match the fields written by policy establishment
            # and update; neither malformed dates nor missing identity can be
            # promoted into authoritative history.
            for change in audit:
                for label in ("at", "event_id", "reason"):
                    if not isinstance(change.get(label), str) or not change[label].strip():
                        raise ValueError("policy audit identity missing")
                _parse_time(change["at"], "policy audit at")
                if not isinstance(change.get("changes"), (dict, list)):
                    raise ValueError("policy audit changes invalid")
            for label in ("max_daily_ml", "max_cycle_ml", "max_run_s", "nominal_flow_ml_per_min", "tolerance_pct", "low_tank_pct", "tank_max_age_s", "wait_s", "min_response_pct"):
                if isinstance(row[label], bool):
                    raise ValueError("boolean is not a policy number")
            policy = {
                "resource_key": row["resource_key"],
                "max_daily_ml": float(row["max_daily_ml"]),
                "max_cycle_ml": float(row["max_cycle_ml"]),
                "max_run_s": float(row["max_run_s"]),
                "nominal_flow_ml_per_min": float(row["nominal_flow_ml_per_min"]),
                "tolerance_pct": float(row["tolerance_pct"]),
                "low_tank_pct": float(row["low_tank_pct"] if row["low_tank_pct"] is not None else DEFAULT_LOW_TANK_PCT),
                "tank_max_age_s": float(row["tank_max_age_s"] if row["tank_max_age_s"] is not None else DEFAULT_TANK_MAX_AGE_S),
                "wait_s": float(row["wait_s"] if row["wait_s"] is not None else DEFAULT_WAIT_S),
                "min_response_pct": float(row["min_response_pct"] if row["min_response_pct"] is not None else DEFAULT_MIN_RESPONSE_PCT),
                "configured_by_event_id": row["configured_by_event_id"],
                "configured_at": row["configured_at"],
                "changes_audit": audit,
                "source": "persisted",
            }
            # Share the very same bounds enforced by policy establishment and
            # updates; do not substitute new limits for a malformed row.
            PumpSimulation._validated_limits(policy)
        except (ValueError, TypeError, KeyError, IndexError, OverflowError) as exc:
            raise PumpSimulationError(
                f"persisted policy for resource {resource_key!r} is unreadable or malformed"
            ) from exc
        return policy, "persisted"
    # A missing policy is only a first-operation case if the resource has no
    # existing simulation history. Never re-establish limits over an existing
    # reservation or historical cycle after a policy row has disappeared.
    try:
        for table in ("pump_simulation_operations", "pump_simulation_cycles"):
            if conn.execute(f"SELECT 1 FROM {table} WHERE resource_key=? LIMIT 1", (resource_key,)).fetchone() is not None:
                raise PumpSimulationError("persisted policy missing for existing simulation history")
    except sqlite3.Error as exc:
        raise PumpSimulationError("simulation history unavailable for policy establishment") from exc
    # Genuinely absent: documented first-operation establishment — requires a
    # validated dose from the decision inputs. Caller-supplied operational
    # limits are the ONLY documented first-operation establishment path; the
    # hard safety constraints always come from the server document defaults.
    if not isinstance(dose, dict):
        raise PumpSimulationError(
            "no persisted policy exists for this resource; a validated decision-input "
            "dose is required to establish the first-operation policy"
        )
    for label in ("max_daily_ml", "max_cycle_ml", "max_run_s", "flow_ml_per_min"):
        v = dose.get(label)
        try:
            valid = (not isinstance(v, bool) and isinstance(v, (int, float)) and
                     math.isfinite(float(v)) and float(v) > 0)
        except OverflowError:
            valid = False
        if not valid:
            raise PumpSimulationError(f"dose.{label} must be a finite positive number")
        _require_safe_policy_float(f"dose.{label}", v, flow=label == "flow_ml_per_min")
    return _first_operation_policy(resource_key, dose), "first_operation"


def _resource_farm(resource_key):
    """Parse the farm from a "v1:" resource_key (for timezone resolution)."""
    try:
        parts = json.loads(str(resource_key).removeprefix("v1:"))
        if isinstance(parts, list) and parts:
            return parts[0]
    except Exception:
        pass
    return None


def _resource_scope(resource_key):
    """Parse the scope from a "v1:" resource_key."""
    try:
        parts = json.loads(str(resource_key).removeprefix("v1:"))
        if isinstance(parts, list):
            return {"farm": parts[0] if len(parts) > 0 else None,
                    "plot": parts[1] if len(parts) > 1 else None}
    except Exception:
        pass
    return {"farm": None, "plot": None}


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

    def _timezone(self, farm):
        return _trusted_farm_timezone(farm) or self.store.trusted_tz

    def _local_day(self, ts, tz):
        return ts.astimezone(tz).date().isoformat()

    def _row(self, conn, operation_id):
        row = conn.execute(
            "SELECT payload FROM pump_simulation_operations WHERE operation_id=?",
            (operation_id,),
        ).fetchone()
        if row is None:
            return None
        try:
            return json.loads(row["payload"])
        except (ValueError, TypeError) as exc:
            raise PumpSimulationError(
                f"stored payload for operation {operation_id!r} is unreadable ({exc}); "
                "refusing to silently reinterpret it"
            ) from exc

    def _events(self, conn, operation_id):
        rows = conn.execute(
            "SELECT event_id, event_type, expected_version, timestamp_utc, outcome, payload FROM pump_simulation_events "
            "WHERE operation_id=? ORDER BY timestamp_utc ASC, rowid ASC",
            (operation_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @classmethod
    def _validate_cycle_identity(cls, record, relational_cycle_number):
        """Keep the payload's cycle binding equal to its persisted row key.

        Older accepted rows may omit the payload field; their relational column
        is the migration-backed value (defaulting to cycle one), so use it only
        for that legacy omission. Never coerce a present malformed/mismatched
        binding into a different cycle.
        """
        if (isinstance(relational_cycle_number, bool) or
                not isinstance(relational_cycle_number, int) or relational_cycle_number < 1):
            raise PumpSimulationError("stored operation cycle identity is malformed")
        if "cycle_number" not in record:
            record["cycle_number"] = relational_cycle_number
        else:
            payload_cycle = record["cycle_number"]
            if (isinstance(payload_cycle, bool) or not isinstance(payload_cycle, int) or
                    payload_cycle < 1 or payload_cycle != relational_cycle_number):
                raise PumpSimulationError("stored operation cycle identity is malformed or inconsistent")
        return record

    def _row_for_resource(self, conn, resource_key):
        rows = conn.execute(
            "SELECT payload, cycle_number FROM pump_simulation_operations WHERE resource_key=? ORDER BY created_at ASC",
            (resource_key,),
        ).fetchall()
        records = []
        for row in rows:
            try:
                record = json.loads(row["payload"])
            except (ValueError, TypeError) as exc:
                raise PumpSimulationError(
                    f"stored payload for a resource {resource_key!r} operation is unreadable ({exc}); "
                    "refusing to silently reinterpret it"
                ) from exc
            if not isinstance(record, dict):
                raise PumpSimulationError("stored operation payload must be an object")
            records.append(self._validate_cycle_identity(record, row["cycle_number"]))
        return records

    def _dict(self, record):
        out = {k: v for k, v in record.items() if k != "_record_fingerprint"}
        out["simulated_pump_running"] = record["status"] == "simulated_running"
        out["simulated"] = True
        out["physical_pump_command"] = False
        out["actuation_enabled"] = False
        return out

    # ---- policy ------------------------------------------------------------
    def _load_policy(self, conn, resource_key):
        """Read the PERSISTED policy only (None when genuinely absent).

        Malformed/unreadable persisted policy → fail closed (never fall back to
        more permissive defaults). Hard safety constraints are never accepted
        from the caller.
        """
        row = conn.execute(
            "SELECT 1 FROM pump_simulation_policies WHERE resource_key=?",
            (resource_key,),
        ).fetchone()
        if row is None:
            return None
        return resolve_effective_policy(conn, resource_key)[0]

    def _persist_policy(self, conn, policy):
        conn.execute("""INSERT INTO pump_simulation_policies (
            resource_key, max_daily_ml, max_cycle_ml, max_run_s,
            nominal_flow_ml_per_min, tolerance_pct,
            low_tank_pct, tank_max_age_s, wait_s, min_response_pct,
            configured_by_event_id, configured_at, changes_audit)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(resource_key) DO UPDATE SET
                max_daily_ml=excluded.max_daily_ml,
                max_cycle_ml=excluded.max_cycle_ml,
                max_run_s=excluded.max_run_s,
                nominal_flow_ml_per_min=excluded.nominal_flow_ml_per_min,
                tolerance_pct=excluded.tolerance_pct,
                low_tank_pct=excluded.low_tank_pct,
                tank_max_age_s=excluded.tank_max_age_s,
                wait_s=excluded.wait_s,
                min_response_pct=excluded.min_response_pct,
                configured_by_event_id=excluded.configured_by_event_id,
                configured_at=excluded.configured_at,
                changes_audit=excluded.changes_audit""", (
            policy["resource_key"], policy["max_daily_ml"], policy["max_cycle_ml"],
            policy["max_run_s"], policy["nominal_flow_ml_per_min"], policy["tolerance_pct"],
            float(policy.get("low_tank_pct", DEFAULT_LOW_TANK_PCT)),
            float(policy.get("tank_max_age_s", DEFAULT_TANK_MAX_AGE_S)),
            float(policy.get("wait_s", DEFAULT_WAIT_S)),
            float(policy.get("min_response_pct", DEFAULT_MIN_RESPONSE_PCT)),
            policy["configured_by_event_id"], policy["configured_at"],
            json.dumps(policy.get("changes_audit") or [], ensure_ascii=False, allow_nan=False),
        ))

    @staticmethod
    def _validated_limits(policy):
        for label in ("max_daily_ml", "max_cycle_ml", "max_run_s", "nominal_flow_ml_per_min"):
            v = policy.get(label)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)) or float(v) <= 0:
                raise PumpSimulationError(f"policy {label} must be a finite positive number")
        tol = policy.get("tolerance_pct")
        if isinstance(tol, bool) or not isinstance(tol, (int, float)) or not math.isfinite(float(tol)) or not 0 <= float(tol) <= 100:
            raise PumpSimulationError("policy tolerance_pct must be between 0 and 100")
        # Hard safety constraints (server-governed, never caller-widenable):
        low_tank_pct = policy.get("low_tank_pct")
        if isinstance(low_tank_pct, bool) or not isinstance(low_tank_pct, (int, float)) or not math.isfinite(float(low_tank_pct)) or not 0 <= float(low_tank_pct) <= 100:
            raise PumpSimulationError("policy low_tank_pct must be between 0 and 100")
        tank_max_age_s = policy.get("tank_max_age_s")
        if isinstance(tank_max_age_s, bool) or not isinstance(tank_max_age_s, (int, float)) or not math.isfinite(float(tank_max_age_s)) or float(tank_max_age_s) <= 0:
            raise PumpSimulationError("policy tank_max_age_s must be a finite positive number")
        wait_s = policy.get("wait_s")
        if isinstance(wait_s, bool) or not isinstance(wait_s, (int, float)) or not math.isfinite(float(wait_s)) or float(wait_s) < 0:
            raise PumpSimulationError("policy wait_s must be a finite non-negative number")
        min_response_pct = policy.get("min_response_pct")
        if isinstance(min_response_pct, bool) or not isinstance(min_response_pct, (int, float)) or not math.isfinite(float(min_response_pct)) or not 0 <= float(min_response_pct) <= 100:
            raise PumpSimulationError("policy min_response_pct must be between 0 and 100")
        return True

    # ---- lazy reconciliation -------------------------------------------
    def _deadline_exceeded(self, record, now):
        """True when an op is past an authorized runtime/timeout window."""
        status = record.get("status")
        if status in TERMINAL_STATES:
            return False
        updated = _parse_time(record["updated_at"], "updated_at")
        if status == "simulated_running":
            started_at = record.get("simulated_started_at")
            # The op-specific authorized runtime is the deadline (server-computed
            # at creation, always bounded by the policy max_run_s).
            authorized_runtime = float(record.get("authorized_runtime_s") or 0.0)
            policy_max_run = float(record.get("max_run_s") or 0.0)
            max_run = authorized_runtime if authorized_runtime > 0 else policy_max_run
            if max_run > 0:
                start_ts = _parse_time(started_at, "simulated_started_at") if started_at else updated
                return now > start_ts + timedelta(seconds=max_run)
            # Missing start/runtime metadata: fail closed, never silent
            # indefinite running.
            return True
        timeout = TIMEOUTS.get(status)
        if timeout is None:
            return False
        return (now - updated).total_seconds() > timeout

    def _reconcile_one(self, conn, record, now):
        """Persist a lazy timeout for a single record; returns updated record.

        The caller is responsible for committing. Idempotent: a terminal or
        already-reconciled record is returned unchanged.
        """
        if record["status"] in TERMINAL_STATES:
            return record
        if not self._deadline_exceeded(record, now):
            return record
        prior_status = record["status"]
        timeout_event_id = f"timeout:{record['operation_id']}:{record['version']}"
        already = conn.execute(
            "SELECT 1 FROM pump_simulation_events WHERE event_id=?", (timeout_event_id,),
        ).fetchone()
        if already:
            return record
        # Do not turn a missing or malformed active reservation into zero
        # uncertainty during a legitimate timeout reconciliation.
        self._selected_accounting_value(record)
        if prior_status == "simulated_running":
            authorized = float(record.get("authorized_runtime_s") or record.get("max_run_s") or 0.0)
            reason = (
                f"runtime_exceeded: exceeded authorized runtime="
                f"{authorized:.1f}s after simulated start "
                f"({prior_status!r})"
            )
        else:
            reason = f"timeout: exceeded {TIMEOUTS.get(prior_status, 600)}s in state {prior_status!r}"
        new_version = int(record["version"]) + 1
        new = {
            **record,
            "status": "failed",
            "version": new_version,
            "reservation_ml": 0.0,
            "uncertain_ml": float(record.get("reservation_ml") or 0.0)
                            + float(record.get("uncertain_ml") or 0.0),
            "updated_at": _utc_iso(now),
        }
        self._persist(conn, new)
        conn.execute("""INSERT INTO pump_simulation_events (
            event_id, operation_id, resource_key, event_type, expected_version,
            timestamp_utc, outcome, cycle_number, payload)
            VALUES (?,?,?,?,?,?,?,?,?)""", (
            timeout_event_id, new["operation_id"], new["resource_key"], "fail",
            int(new["version"]) - 1, _utc_iso(now), "timeout",
            int(new.get("cycle_number", 1) or 1),
            json.dumps({
                "event_type": "fail",
                "expected_version": int(new["version"]) - 1,
                "from_state": prior_status,
                "to_state": "failed",
                "reason": reason,
                "evidence": {},
                "cycle_number": int(new.get("cycle_number", 1) or 1),
                "note": "lazy reconciliation on advance, query or create",
            }, ensure_ascii=False, allow_nan=False),
        ))
        return new

    def _reconcile_resource(self, conn, resource_key, now):
        for record in self._row_for_resource(conn, resource_key):
            if record["status"] in TERMINAL_STATES:
                continue
            self._reconcile_one(conn, record, now)
        # Note: a cycle is NEVER auto-closed here — budget exhaustion is not
        # completion evidence. Exhaustion only blocks further irrigation.

    def _persist(self, conn, record):
        conn.execute("""UPDATE pump_simulation_operations SET
            status=?, version=?, reservation_ml=?, delivered_ml=?, uncertain_ml=?,
            estimated_run_s=?, updated_at=?, cycle_number=?, payload=?
            WHERE operation_id=?""", (
            record["status"], record["version"], record["reservation_ml"],
            record["delivered_ml"], record["uncertain_ml"], record["estimated_run_s"],
            record["updated_at"], int(record.get("cycle_number", 1) or 1),
            json.dumps(record, ensure_ascii=False, allow_nan=False),
            record["operation_id"],
        ))

    def _persist_event(self, conn, event_id, operation_id, resource_key, event_type,
                       expected_version, timestamp_utc, outcome, payload,
                       cycle_number=None):
        cycle_number = int(cycle_number) if cycle_number is not None else int(
            (payload or {}).get("cycle_number", 1) or 1
        )
        conn.execute("""INSERT INTO pump_simulation_events (
            event_id, operation_id, resource_key, event_type, expected_version,
            timestamp_utc, outcome, cycle_number, payload)
            VALUES (?,?,?,?,?,?,?,?,?)""", (
            event_id, operation_id, resource_key, event_type, expected_version,
            timestamp_utc, outcome, cycle_number,
            json.dumps(payload, ensure_ascii=False, allow_nan=False),
        ))

    # ---- carried unresolved uncertainty (closed cycles) -----------------
    def _carried_unresolved_uncertainty(self, conn, resource_key):
        """Unresolved uncertainty carried on CLOSED cycles for the resource.

        Lifetime-level, never reconciled or reset by this code: the record is
        carried on the closed-cycle record and must be treated as operational
        evidence — an operator inspection, never an automatic reconciliation,
        is required before a new cycle can be opened.
        """
        rows = conn.execute(
            "SELECT unresolved_uncertainty_ml FROM pump_simulation_cycles "
            "WHERE resource_key=? AND status='closed'",
            (resource_key,),
        ).fetchall()
        values = [self._stored_accounting_value(
            row["unresolved_uncertainty_ml"], "closed-cycle unresolved_uncertainty_ml")
            for row in rows]
        total = sum(values)
        if not math.isfinite(total):
            raise PumpSimulationError("stored closed-cycle uncertainty total is not representable")
        return total

    def carried_unresolved_uncertainty_ml(self, resource_key, *, now=None):
        """Public helper: carried unresolved uncertainty across CLOSED cycles."""
        now = self._now(now)
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            return self._carried_unresolved_uncertainty(conn, resource_key)

    # ---- cycle lifecycle (P0-5) --------------------------------------
    def _current_cycle(self, conn, resource_key):
        """Return the resource's active cycle record (or None)."""
        row = conn.execute(
            "SELECT * FROM pump_simulation_cycles WHERE resource_key=? AND status='active'",
            (resource_key,),
        ).fetchone()
        if row is None:
            return None
        cycle = dict(row)
        cycle["budget_ml"] = self._stored_accounting_value(cycle.get("budget_ml"), "current-cycle budget_ml")
        if cycle["budget_ml"] <= 0:
            raise PumpSimulationError("stored current-cycle budget_ml must be positive")
        cycle["unresolved_uncertainty_ml"] = self._stored_accounting_value(
            cycle.get("unresolved_uncertainty_ml"), "current-cycle unresolved_uncertainty_ml")
        return cycle

    def _open_next_cycle(self, conn, resource_key, now, budget_ml, wait_s=None, notes=None):
        """Persist and return the next cycle after the resource's last cycle."""
        budget = float(budget_ml)
        if not isinstance(budget_ml, bool) and (not isinstance(budget, float) or not math.isfinite(budget) or budget <= 0):
            raise PumpSimulationError("cycle budget must be a finite positive number")
        last = conn.execute(
            "SELECT MAX(cycle_number) AS m FROM pump_simulation_cycles WHERE resource_key=?",
            (resource_key,),
        ).fetchone()["m"]
        next_number = int(last) + 1 if last is not None else 1
        wait = float(wait_s) if wait_s is not None else DEFAULT_WAIT_S
        ts = _utc_iso(now)
        conn.execute(
            """INSERT INTO pump_simulation_cycles (
                resource_key, cycle_number, status, budget_ml, wait_s,
                opened_at, notes)
                VALUES (?,?,?,?,?,?,?)""",
            (resource_key, next_number, "active", budget, wait, ts, notes),
        )
        return {
            "resource_key": resource_key, "cycle_number": next_number,
            "status": "active", "budget_ml": budget, "wait_s": wait,
            "opened_at": ts, "closed_at": None, "completion_reason": None,
            "unresolved_uncertainty_ml": 0.0, "notes": notes,
        }

    def _ensure_current_cycle(self, conn, resource_key, now, *, budget_ml=None, wait_s=None, notes=None):
        """Return the resource's active cycle, opening one if none exists.

        Budget/wait come from the caller (the server-derived policy) when
        opening; existing active cycles are never mutated here. Opening a new
        cycle is possible ONLY when no active cycle exists (legitimate
        completion already closed the previous one) — never automatically on
        budget exhaustion.
        """
        row = self._current_cycle(conn, resource_key)
        if row is not None:
            return row
        return self._open_next_cycle(conn, resource_key, now, budget_ml, wait_s=wait_s, notes=notes)

    @staticmethod
    def _stored_accounting_value(value, field):
        """Convert only an exact supported persisted accounting scalar.

        Persisted lifecycle quantities originate as JSON-compatible ints or
        floats. Missing, boolean, string, non-finite, negative or inexact values
        are not zero usage. No row is rewritten or migrated by this check.
        """
        try:
            converted = float(value) if not isinstance(value, bool) and isinstance(value, (int, float)) else None
        except OverflowError:
            converted = None
        if (converted is None or not math.isfinite(converted) or converted < 0 or converted != value):
            raise PumpSimulationError(
                f"stored accounting value {field} must be a finite non-negative exactly representable number"
            )
        return converted

    @classmethod
    def _selected_accounting_value(cls, record):
        """Return the persisted quantity that contributes for this status.

        Reachable non-terminal reservations and confirmed deliveries are
        strictly positive. A persisted signed zero is exactly representable
        but cannot stand in for either authority; accepting it would erase
        usage during projection or timeout reconciliation. Failed/cancelled
        uncertainty remains non-negative because its reachable semantics can
        include a known-zero outcome.
        """
        status = record["status"]
        field = ("reservation_ml" if status in NON_TERMINAL_STATES else
                 "delivered_ml" if status == "confirmed" else "uncertain_ml")
        value = cls._stored_accounting_value(record.get(field), field)
        if status in NON_TERMINAL_STATES and value <= 0:
            raise PumpSimulationError("stored active reservation_ml must be positive")
        if status == "confirmed" and value <= 0:
            raise PumpSimulationError("stored confirmed delivered_ml must be positive")
        return value

    def _cycle_usage(self, conn, resource_key, cycle_number, now, tz):
        """Quantities scoped to ONE persisted cycle.

        Never conflated with lifetime or today quantities: reserved/delivered/
        uncertain are all scoped to the cycle record.
        """
        rows = [r for r in self._row_for_resource(conn, resource_key)
                if int(r.get("cycle_number", 1) or 1) == int(cycle_number)]
        events_by_op = self._events_by_op(conn, [r["operation_id"] for r in rows])
        reserved = 0.0
        delivered = 0.0
        uncertain = 0.0
        for r in rows:
            value = self._selected_accounting_value(r)
            status = r["status"]
            if status in NON_TERMINAL_STATES:
                reserved += value
            elif status == "confirmed":
                delivered += value
            else:
                uncertain += value
        return {
            "reserved_ml": reserved,
            "delivered_ml": delivered,
            "uncertain_ml": uncertain,
            "total_ml": reserved + delivered + uncertain,
        }

    def _close_active_cycle(self, conn, resource_key, now, reason, unresolved_uncertainty_ml=0.0):
        """Close the active cycle (legitimate completion ONLY).

        A cycle closes ONLY when the fresh-evidence Rule 4 decision accepts the
        completion — NEVER on budget exhaustion alone. Unresolved uncertainty is
        carried on the closed record, never silently absorbed. Returns the
        closed cycle record, or None if no cycle is active.
        """
        current = self._current_cycle(conn, resource_key)
        if current is None:
            return None
        conn.execute(
            """UPDATE pump_simulation_cycles SET
                status='closed', closed_at=?, completion_reason=?,
                unresolved_uncertainty_ml=?
                WHERE resource_key=? AND cycle_number=?""",
            (_utc_iso(now), str(reason), float(unresolved_uncertainty_ml or 0.0),
             resource_key, int(current["cycle_number"])),
        )
        row = conn.execute(
            "SELECT * FROM pump_simulation_cycles WHERE resource_key=? AND cycle_number=?",
            (resource_key, int(current["cycle_number"])),
        ).fetchone()
        return dict(row) if row is not None else None

    def _events_by_op(self, conn, op_ids):
        if not op_ids:
            return {}
        placeholders = ",".join("?" for _ in op_ids)
        rows = conn.execute(f"""SELECT operation_id, event_type, timestamp_utc, outcome
                              FROM pump_simulation_events WHERE operation_id IN ({placeholders})
                              ORDER BY timestamp_utc ASC, rowid ASC""", tuple(op_ids)).fetchall()
        out = {}
        for row in rows:
            out.setdefault(row["operation_id"], []).append(dict(row))
        return out

    def _op_day_evidence(self, record, events, tz):
        """(confirmation_day, fault_day) for an operation row, from its events.

        The confirmation day is the day of the confirm event ONLY when the
        operation actually reached the confirmed outcome (outcome ==
        "confirmed"); a confirm event that failed the operation is a fault
        day, not a confirmation day. Faults are attributed to the fault day:
        the fail/cancel event day, or — for a failed confirmation — the day
        of the confirm event (never silently the creation day).
        """
        confirmed_day = None
        failed_day = None
        for ev in events or []:
            ts = _parse_time(ev["timestamp_utc"], "timestamp_utc")
            if ev["event_type"] == "confirm":
                outcome = (ev.get("outcome") or "").strip().lower()
                if outcome == "confirmed":
                    confirmed_day = self._local_day(ts, tz)
                else:
                    # Failed confirmation: attribute the uncertainty to the
                    # fault (confirmation) day, never the creation day.
                    failed_day = self._local_day(ts, tz)
            elif ev["event_type"] in ("fail", "cancel"):
                failed_day = self._local_day(ts, tz)
        return confirmed_day, failed_day

    def _usage_today_and_lifetime(self, conn, resource_key, now, tz, *, exact_authorization=False):
        """Single consistent accounting snapshot (fail-closed).

        Creation can request exact sums of the same persisted float values,
        without changing the existing public accounting projection.
        """
        rows = self._row_for_resource(conn, resource_key)
        events_by_op = self._events_by_op(conn, [r["operation_id"] for r in rows])
        today = self._local_day(now, tz)
        current = self._current_cycle(conn, resource_key)
        current_cycle_number = int(current["cycle_number"]) if current is not None else None
        exact_daily = Fraction(0)
        exact_cycle = Fraction(0)
        reserved_today = 0.0
        delivered_today = 0.0
        uncertain_today = 0.0
        reserved_lifetime = 0.0
        delivered_lifetime = 0.0
        uncertain_lifetime = 0.0
        for r in rows:
            created_day = self._local_day(_parse_time(r["created_at"], "created_at"), tz)
            events = events_by_op.get(r["operation_id"], [])
            confirmed_day, failed_day = self._op_day_evidence(r, events, tz)
            selected = self._selected_accounting_value(r)
            status = r["status"]
            res = selected if status in NON_TERMINAL_STATES else 0.0
            dlv = selected if status == "confirmed" else 0.0
            unc = selected if status not in NON_TERMINAL_STATES and status != "confirmed" else 0.0
            if status in NON_TERMINAL_STATES:
                # An active reservation counts against the CURRENT calendar day
                # regardless of the day it was created — an operation that
                # crosses midnight never disappears from today's capacity.
                reserved_today += res
                reserved_lifetime += res
            elif status == "confirmed":
                if confirmed_day == today:
                    delivered_today += dlv
                delivered_lifetime += dlv
            else:
                day = failed_day or created_day
                if day == today:
                    uncertain_today += unc
                uncertain_lifetime += unc
            if exact_authorization:
                # Identical day/status attribution to the existing accounting
                # above, with no rounded addition or subtraction in the guard.
                chosen = res if status in NON_TERMINAL_STATES else (dlv if status == "confirmed" else unc)
                if not math.isfinite(chosen) or chosen < 0:
                    raise PumpSimulationError("stored accounting value must be finite and non-negative")
                exact_value = Fraction(chosen)
                if (status in NON_TERMINAL_STATES or
                        status == "confirmed" and confirmed_day == today or
                        status not in NON_TERMINAL_STATES and status != "confirmed" and (failed_day or created_day) == today):
                    exact_daily += exact_value
                if current_cycle_number is not None and int(r.get("cycle_number", 1) or 1) == current_cycle_number:
                    exact_cycle += exact_value
        current_cycle_usage = None
        if current is not None:
            usage = self._cycle_usage(conn, resource_key, current_cycle_number, now, tz)
            current_cycle_usage = usage
        lifetime_used = reserved_lifetime + delivered_lifetime + uncertain_lifetime
        snapshot = {
            "today": today,
            "reserved_today_ml": reserved_today,
            "delivered_today_ml": delivered_today,
            "uncertain_today_ml": uncertain_today,
            "reserved_lifetime_ml": reserved_lifetime,
            "delivered_lifetime_ml": delivered_lifetime,
            "uncertain_lifetime_ml": uncertain_lifetime,
            "daily_used_ml": reserved_today + delivered_today + uncertain_today,
            # Current-cycle quantities — never conflated with lifetime.
            "current_cycle_number": current_cycle_number,
            "current_cycle_status": current["status"] if current is not None else None,
            "current_cycle_budget_ml": float(current["budget_ml"]) if current is not None else None,
            "current_cycle_usage_ml": (current_cycle_usage["total_ml"] if current_cycle_usage is not None else 0.0),
            "current_cycle_reserved_ml": (current_cycle_usage["reserved_ml"] if current_cycle_usage is not None else 0.0),
            "current_cycle_delivered_ml": (current_cycle_usage["delivered_ml"] if current_cycle_usage is not None else 0.0),
            "current_cycle_uncertain_ml": (current_cycle_usage["uncertain_ml"] if current_cycle_usage is not None else 0.0),
            # Kept for compatibility: the CURRENT cycle usage (not lifetime).
            "cycle_used_ml": (current_cycle_usage["total_ml"] if current_cycle_usage is not None else 0.0),
            "lifetime_used_ml": lifetime_used,
            "lifetime_reserved_ml": reserved_lifetime,
            "lifetime_delivered_ml": delivered_lifetime,
            "lifetime_uncertain_ml": uncertain_lifetime,
        }
        if exact_authorization:
            snapshot["_exact_daily_used"] = exact_daily
            snapshot["_exact_cycle_used"] = exact_cycle
        return snapshot

    @staticmethod
    def _decision_usage_ceiling(exact):
        """Smallest binary64 no smaller than a nonnegative exact ledger sum.

        This is private decision input, never a replacement for the public
        accounting display or a fabricated delivery. If it cannot be finite,
        no numerical decision can safely be made.
        """
        try:
            value = float(exact)
        except OverflowError as exc:
            raise PumpSimulationError("exact accounting usage is not representable") from exc
        if not math.isfinite(value) or value < 0:
            raise PumpSimulationError("exact accounting usage is not representable")
        if Fraction(value) < exact:
            value = math.nextafter(value, math.inf)
        if not math.isfinite(value):
            raise PumpSimulationError("exact accounting usage is not representable")
        return value

    # ---- ledger state projection (UNIFORM, used by decisions & tests) ----
    def project_simulation_state(self, farm=None, plot=None, *, now=None, _conn=None, _authorization_usage=False):
        """Authoritative simulated-history projection for one resource scope.

        Read-only (no lazy reconciliation, no mutation). Fail-closed: malformed
        ledger data raises PumpSimulationError.

        When `_conn` is supplied, the projection runs inside the caller's
        transaction (used by create/transition); otherwise a fresh connection
        is opened. This keeps the projection consistent with any lazy
        reconciliation already performed in the transaction.
        """
        now = self._now(now)
        key = resource_key(farm, plot)  # validate before normalization can erase malformed scope
        farm_n, plot_n = _norm_scope(farm, plot)
        tz = self._timezone(farm_n)

        def _body(conn):
            rows = self._row_for_resource(conn, key)
            events_by_op = self._events_by_op(conn, [r["operation_id"] for r in rows])
            today = self._local_day(now, tz)
            active = [r for r in rows if r["status"] in NON_TERMINAL_STATES]
            cycle_rows = conn.execute(
                "SELECT * FROM pump_simulation_cycles WHERE resource_key=?",
                (key,),
            ).fetchall()
            closed_cycles = [r for r in cycle_rows if r["status"] == "closed"]
            active_cycle_row = next((r for r in cycle_rows if r["status"] == "active"), None)
            carried_uncertain = self._carried_unresolved_uncertainty(conn, key)
            # Validate selected persisted accounting values before reading any
            # confirmed delivery into the decision-state projection.
            usage = self._usage_today_and_lifetime(conn, key, now, tz, exact_authorization=_authorization_usage)
            last_dose_ts = None
            last_dose_ml = None
            prev_moisture_vwc_pct = None
            for r in rows:
                if r["status"] != "confirmed":
                    continue
                events = events_by_op.get(r["operation_id"], [])
                confirms = [_parse_time(ev["timestamp_utc"], "timestamp_utc") for ev in events if ev["event_type"] == "confirm"]
                if not confirms:
                    continue
                ts = max(confirms)
                if last_dose_ts is None or ts > last_dose_ts:
                    last_dose_ts = ts
                    last_dose_ml = float(r.get("delivered_ml") or 0.0)
                    snap = (r.get("authorization") or {}).get("decision_snapshot") or {}
                    prev_moisture_vwc_pct = snap.get("moisture_vwc_pct")
            active_op = active[-1] if active else None
            projection = {
                "resource_key": key,
                "resource_scope": {"farm": farm_n, "plot": plot_n},
                "irrigation_day": today,
                "timezone_name": getattr(tz, "key", str(tz)),
                "active_operation_id": active_op["operation_id"] if active_op else None,
                "active_operation_status": active_op["status"] if active_op else None,
                # Only a running simulated pump means "irrigating" — an
                # acknowledged/awaiting-confirmation op is not irrigating.
                "irrigating": bool(active_op and active_op["status"] == "simulated_running"),
                "active_operation": ({
                    "operation_id": active_op["operation_id"],
                    "status": active_op["status"],
                    "version": int(active_op["version"]),
                    "reservation_ml": float(active_op["reservation_ml"]),
                    "estimated_run_s": float(active_op.get("estimated_run_s") or 0.0),
                    "authorized_runtime_s": float(active_op.get("authorized_runtime_s") or 0.0),
                    "created_at": active_op.get("created_at"),
                } if active_op else None),
                "active_count": len(active),
                "total_operations": len(rows),
                "reserved_today_ml": usage["reserved_today_ml"],
                "delivered_today_ml": usage["delivered_today_ml"],
                "uncertain_today_ml": usage["uncertain_today_ml"],
                "reserved_lifetime_ml": usage["reserved_lifetime_ml"],
                "delivered_lifetime_ml": usage["delivered_lifetime_ml"],
                "uncertain_lifetime_ml": usage["uncertain_lifetime_ml"],
                "daily_used_ml": usage["daily_used_ml"],
                "current_cycle_number": usage["current_cycle_number"],
                "current_cycle_status": usage["current_cycle_status"],
                # Explicit persisted cycle-state semantics (never inferred from
                # the pump running or from a historical dose):
                "cycle_active": active_cycle_row is not None,
                "closed_cycle_count": len(closed_cycles),
                "carried_unresolved_uncertainty_ml": carried_uncertain,
                "current_cycle_budget_ml": usage["current_cycle_budget_ml"],
                "current_cycle_usage_ml": usage["current_cycle_usage_ml"],
                "current_cycle_remaining_ml": (
                    max(0.0, float(usage["current_cycle_budget_ml"]) - float(usage["current_cycle_usage_ml"]))
                    if usage["current_cycle_budget_ml"] is not None else None
                ),
                "current_cycle_reserved_ml": usage["current_cycle_reserved_ml"],
                "current_cycle_delivered_ml": usage["current_cycle_delivered_ml"],
                "current_cycle_uncertain_ml": usage["current_cycle_uncertain_ml"],
                "cycle_used_ml": usage["cycle_used_ml"],
                "lifetime_used_ml": usage["lifetime_used_ml"],
                "lifetime_reserved_ml": usage["lifetime_reserved_ml"],
                "lifetime_delivered_ml": usage["lifetime_delivered_ml"],
                "lifetime_uncertain_ml": usage["lifetime_uncertain_ml"],
                "last_dose_time": _utc_iso(last_dose_ts) if last_dose_ts else None,
                "last_dose_ml": float(last_dose_ml) if last_dose_ml else None,
                "prev_moisture_vwc_pct": prev_moisture_vwc_pct,
                "state_basis": "simulation_ledger",
            }
            if _authorization_usage:
                return projection, {
                    "daily_used_ml": self._decision_usage_ceiling(usage["_exact_daily_used"]),
                    "cycle_used_ml": self._decision_usage_ceiling(usage["_exact_cycle_used"]),
                }
            return projection

        if _conn is not None:
            return _body(_conn)
        with self.store._lock, self.store._connect() as conn:
            return _body(conn)

    # ---- authorization & recompute ---------------------------------------
    @staticmethod
    def _reading_from_block(raw, name):
        if not isinstance(raw, dict):
            raise PumpSimulationError(f"{name} must be an object")
        ts = raw.get("timestamp")
        try:
            ts_parsed = datetime.fromisoformat(ts.replace("Z", "+00:00")) if isinstance(ts, str) else ts
        except ValueError:
            raise PumpSimulationError(f"{name}.timestamp must be ISO-8601")
        if not isinstance(ts_parsed, datetime):
            raise PumpSimulationError(f"{name}.timestamp must be timezone-aware")
        if ts_parsed.tzinfo is None or ts_parsed.utcoffset() is None:
            raise PumpSimulationError(f"{name}.timestamp must include timezone information")
        value = raw.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise PumpSimulationError(f"{name}.value must be a number")
        unit = raw.get("unit")
        method = raw.get("method")
        quality = raw.get("quality")
        source = raw.get("source", "sensor")
        from rules.common import Reading
        return Reading(value=float(value), unit=unit or "", method=method,
                       timestamp=ts_parsed, quality=quality if quality is not None else "ok", source=source)

    def _recompute_decision(self, conn, farm, plot, crop, stage, environment, irrigation, now, tz):
        """Recompute the common Rule 4 simulation decision from the supplied inputs.

        NEVER trusts caller-supplied dose, limits, runtime or tolerance. Raises
        PumpSimulationError when the decision cannot be evaluated or is not
        positive. Returns the decision dict with a `details` mapping.
        """
        medium = irrigation.get("medium")
        moisture_method = irrigation.get("moisture_method")
        moisture_in = irrigation.get("moisture")
        water_level_in = irrigation.get("water_level")
        water_source_in = irrigation.get("water_source")
        dose = irrigation.get("dose")
        tank_unit = irrigation.get("tank_unit", "%")
        actual_flow_ml = irrigation.get("actual_flow_ml")
        require_flow_feedback = _feedback_flag(irrigation.get("require_flow_feedback"))

        if not isinstance(medium, str) or not medium.strip():
            raise PumpSimulationError("medium is required")
        if not isinstance(moisture_method, str) or not moisture_method.strip():
            raise PumpSimulationError("moisture_method is required")
        if not isinstance(dose, dict) or not dose:
            raise PumpSimulationError("dose is required")
        if not isinstance(moisture_in, dict) or not isinstance(moisture_in.get("value"), (int, float)) or isinstance(moisture_in.get("value"), bool):
            raise PumpSimulationError("moisture must be an object with a numeric value")

        moisture_reading = self._reading_from_block(moisture_in, "moisture")
        water_level_reading = self._reading_from_block(water_level_in, "water_level") if isinstance(water_level_in, dict) else None

        # Client-supplied state is a claim, never authoritative. The server-owned
        # simulated-ledger projection is authoritative for this scope.
        if isinstance(irrigation.get("state"), dict):
            # intentionally ignored — the authoritative projection is used instead.
            pass

        # Authoritative simulated-history projection (pure read; no mutation).
        # Runs against the caller's transaction so any lazy reconciliation in
        # this transaction is visible.
        projection, authorization_usage = self.project_simulation_state(
            farm, plot, now=now, _conn=conn, _authorization_usage=True)
        if projection.get("active_operation_id"):
            raise PumpSimulationError(
                f"an active simulated operation {projection['active_operation_id']!r} is already running for this resource; "
                "fail or cancel it first"
            )

        key = resource_key(farm, plot)
        # One shared, small effective-policy resolution mechanism — consumed
        # identically by the workflow evaluate path and the lifecycle recompute.
        # Persisted policy → authoritative, never caller-widenable. Genuinely
        # absent → documented first-operation defaults (validated dose).
        # Malformed/unreadable persisted policy → raise (fail closed).
        effective_policy, policy_source = resolve_effective_policy(
            conn, key, dose=dose,
        )
        low_tank_pct = float(effective_policy["low_tank_pct"])
        tank_max_age_s = float(effective_policy["tank_max_age_s"])
        flow_tolerance_pct = float(effective_policy.get("tolerance_pct", DEFAULT_FLOW_TOLERANCE_PCT))
        # Server-governed constraints: caller-supplied values are never trusted.
        dose = dict(dose)
        dose["max_daily_ml"] = float(effective_policy["max_daily_ml"])
        dose["max_run_s"] = float(effective_policy["max_run_s"])
        dose["flow_ml_per_min"] = float(effective_policy["nominal_flow_ml_per_min"])
        dose["wait_s"] = float(effective_policy["wait_s"])
        dose["min_response_pct"] = float(effective_policy["min_response_pct"])
        # The ACTIVE cycle budget is immutable (fixed at cycle open) — never
        # widened to a later policy value. When an active cycle exists the
        # decision must compute against the persisted cycle budget.
        active_budget = projection.get("current_cycle_budget_ml")
        if active_budget is not None:
            dose["max_cycle_ml"] = float(active_budget)
        else:
            dose["max_cycle_ml"] = float(effective_policy["max_cycle_ml"])

        last_dose_ts = projection.get("last_dose_time")
        last_dose_time = _parse_time(last_dose_ts, "last_dose_time") if last_dose_ts else None
        last_dose_ml = projection.get("last_dose_ml")
        effective_state = {
            "daily_used_ml": authorization_usage["daily_used_ml"],
            "cycle_used_ml": authorization_usage["cycle_used_ml"],
            "irrigating": bool(projection.get("irrigating")),
            "daily_date": projection["irrigation_day"],
            "last_dose_time": last_dose_time,
            "last_dose_ml": last_dose_ml,
            "prev_moisture_vwc_pct": projection.get("prev_moisture_vwc_pct"),
            # Explicit persisted cycle-state semantics (never inferred):
            "cycle_active": bool(projection.get("cycle_active")),
            "carried_unresolved_uncertainty_ml": float(projection.get("carried_unresolved_uncertainty_ml") or 0.0),
        }
        if last_dose_time is not None and (not isinstance(last_dose_ml, (int, float)) or float(last_dose_ml) <= 0):
            raise PumpSimulationError(
                "ledger reports last_dose_time without a valid last_dose_ml; refusing to decide"
            )

        if water_source_in is None and water_level_in is None:
            raise PumpSimulationError("one of water_source or water_level is required")

        try:
            simulation_profiles = load_simulation_thresholds()
        except Rule4SimulationError as exc:
            raise PumpSimulationError(f"software-only simulation configuration unavailable: {exc}")

        try:
            result = simulation_irrigation_decision(
                crop, stage, medium.strip(), moisture_reading, water_level_reading,
                dose, effective_state,
                method=moisture_method.strip(), now=now,
                tank_unit=tank_unit, low_tank_pct=low_tank_pct,
                tank_max_age_s=tank_max_age_s,
                actual_flow_ml=actual_flow_ml,
                require_flow_feedback=require_flow_feedback,
                simulation_profiles=simulation_profiles,
                environment=environment,
                water_source=water_source_in,
                flow_tolerance_pct=flow_tolerance_pct,
            )
        except Rule4SimulationError as exc:
            raise PumpSimulationError(str(exc)) from exc

        output = result.to_dict() if hasattr(result, "to_dict") else result
        output["evaluated"] = True
        return output

    def _establish_policy(self, conn, key, event_id, decision, irrigation, now, tz):
        """Establish the server-governed policy from the validated decision."""
        dose = irrigation.get("dose")
        if not isinstance(dose, dict):
            raise PumpSimulationError("dose config is required to establish the resource policy")
        policy = {
            "resource_key": key,
            "max_daily_ml": float(dose["max_daily_ml"]),
            "max_cycle_ml": float(dose["max_cycle_ml"]),
            "max_run_s": float(dose["max_run_s"]),
            "nominal_flow_ml_per_min": float(dose["flow_ml_per_min"]),
            "tolerance_pct": DEFAULT_FLOW_TOLERANCE_PCT,
            "low_tank_pct": DEFAULT_LOW_TANK_PCT,
            "tank_max_age_s": DEFAULT_TANK_MAX_AGE_S,
            "wait_s": DEFAULT_WAIT_S,
            "min_response_pct": DEFAULT_MIN_RESPONSE_PCT,
            "configured_by_event_id": event_id,
            "configured_at": _utc_iso(now),
            "changes_audit": [{
                "at": _utc_iso(now),
                "event_id": event_id,
                "reason": "initial policy establishment from the validated server-recomputed Rule 4 decision",
                "changes": {
                    "max_daily_ml": float(dose["max_daily_ml"]),
                    "max_cycle_ml": float(dose["max_cycle_ml"]),
                    "max_run_s": float(dose["max_run_s"]),
                    "nominal_flow_ml_per_min": float(dose["flow_ml_per_min"]),
                    "tolerance_pct": DEFAULT_FLOW_TOLERANCE_PCT,
                },
            }],
        }
        self._validated_limits(policy)
        self._persist_policy(conn, policy)
        return policy

    @staticmethod
    def _create_canonical_fingerprint(payload):
        """Fingerprint the full canonical create intent (free-form non-semantic
        payload is excluded by construction — the fingerprint reads only the
        canonical fields)."""
        return _fingerprint({
            "event_type": "create",
            "resource_key": payload.get("resource_key"),
            "farm": payload.get("farm"),
            "plot": payload.get("plot"),
            "crop": payload.get("crop"),
            "stage": payload.get("stage"),
            "environment": payload.get("environment"),
            "medium": payload.get("medium"),
            "method": payload.get("method"),
            "irrigation": _canonical_evidence(payload.get("irrigation")),
            "simulation": payload.get("simulation"),
            "simulation_confirmed": payload.get("simulation_confirmed"),
        })

    # ---- create ---------------------------------------------------------
    def create_operation(
        self,
        *,
        event_id: str,
        farm: Optional[str],
        plot: Optional[str],
        crop: str,
        stage: str,
        environment: str,
        irrigation: dict,
        simulation: bool = None,
        simulation_confirmed: bool = None,
        now=None,
        payload: Optional[dict] = None,
    ) -> dict:
        """Create a persistent simulated lifecycle operation.

        Atomic server-side recomputation of the common Rule 4 decision from the
        supplied decision inputs; the server-derived decision binds every
        authority-relevant parameter. The operation is never created from
        caller-supplied dose, limits, runtime, flow or tolerance. Caller state is
        never trusted; only the server-owned simulated-ledger projection is.
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('pump_create', event_id=event_id, farm=farm, plot=plot, crop=crop,
                                stage=stage, environment=environment, irrigation=irrigation,
                                simulation=simulation, simulation_confirmed=simulation_confirmed,
                                now=now, payload=payload)
        if not isinstance(event_id, str) or not event_id.strip():
            raise PumpSimulationError("event_id is required")
        event_id = event_id.strip()
        # Double opt-in at the lifecycle authorization boundary: both literal
        # booleans must be true, never a string/int coercion of either.
        if simulation is not True or simulation_confirmed is not True:
            raise PumpSimulationError(
                "both simulation=true and simulation_confirmed=true are required "
                "(literal booleans) to create a software-only simulated operation"
            )
        if not isinstance(crop, str) or not crop.strip():
            raise PumpSimulationError("crop is required")
        crop = crop.strip()
        if not isinstance(stage, str) or not stage.strip():
            raise PumpSimulationError("stage is required")
        stage = stage.strip()
        if not isinstance(environment, str) or environment not in ("open_field", "greenhouse"):
            raise PumpSimulationError("environment must be 'open_field' or 'greenhouse'")
        if not isinstance(irrigation, dict) or not irrigation:
            raise PumpSimulationError("irrigation decision inputs are required")
        _feedback_flag(irrigation.get("require_flow_feedback"))
        now = self._now(now)
        key = resource_key(farm, plot)
        farm_n, plot_n = _norm_scope(farm, plot)
        tz = self._timezone(farm_n)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")

            # Idempotent replay detection against the full canonical intent.
            create_intent_fingerprint = self._create_canonical_fingerprint({
                "event_type": "create",
                "resource_key": key,
                "farm": farm_n, "plot": plot_n,
                "crop": crop.lower(), "stage": stage.lower(), "environment": environment,
                "medium": str(irrigation.get("medium") or "").strip().lower(),
                "method": str(irrigation.get("moisture_method") or "").strip().lower(),
                "irrigation": irrigation,
                "simulation": True, "simulation_confirmed": True,
            })

            existing = conn.execute(
                "SELECT operation_id, payload FROM pump_simulation_events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing is not None:
                stored = json.loads(existing["payload"] or "{}")
                if self._create_canonical_fingerprint(stored) == create_intent_fingerprint:
                    op = self._row(conn, existing["operation_id"])
                    return {**self._dict(op), "duplicate": True,
                            "event_recorded": {"duplicate": True, "note": "identical create replay"}}
                raise PumpSimulationError(
                    f"event_id {event_id!r} is already recorded with a different create payload; "
                    "refusing to overwrite inconsistent create data"
                )

            # Lazy reconciliation of the resource's operations (expired actives
            # become failed; the reconciliation commits inside this transaction).
            self._reconcile_resource(conn, key, now)

            active = [r for r in self._row_for_resource(conn, key) if r["status"] in NON_TERMINAL_STATES]
            if active:
                raise PumpSimulationError(
                    f"an incompatible active simulated operation {active[0]['operation_id']!r} already exists "
                    f"for this resource (status={active[0]['status']!r}); fail or cancel it first"
                )

            # Authoritative decision recompute (server-owned; a failed recompute
            # is never a successful creation).
            decision = self._recompute_decision(conn, farm_n, plot_n, crop, stage, environment, irrigation, now, tz)
            decision_details = decision.get("details") or {}
            if decision.get("evaluated") is not True:
                raise PumpSimulationError(
                    "Rule 4 decision is not evaluated; cannot authorize an operation"
                )
            decision_name = decision_details.get("decision")

            # Legitimate cycle completion — the ONLY way a cycle closes.
            # Fresh moisture evidence + the accepted Rule 4 completion decision
            # (stop_target_reached / target_reached / no_action) close the active
            # cycle with its unresolved uncertainty carried on the record.
            # Budget exhaustion alone NEVER closes a cycle.
            COMPLETION_DECISIONS = ("stop_target_reached", "target_reached", "no_action")
            if decision_name in COMPLETION_DECISIONS:
                current_cycle = self._current_cycle(conn, key)
                if current_cycle is not None:
                    usage_now = self._cycle_usage(conn, key, int(current_cycle["cycle_number"]), now, tz)
                    self._close_active_cycle(
                        conn, key, now, reason=decision_name,
                        unresolved_uncertainty_ml=float(usage_now["uncertain_ml"]),
                    )
                    # Persist BEFORE any rejection: the legitimate completion is an
                    # event of record, not a transactional side-effect of the block.
                    conn.commit()
                    raise PumpSimulationError(
                        f"cycle {int(current_cycle['cycle_number'])} legitimately completed "
                        f"({decision_name}); no irrigation is authorized"
                    )
                raise PumpSimulationError(
                    f"Rule 4 decision is not a positive irrigation recommendation "
                    f"(decision={decision_name!r}); cannot authorize an operation"
                )

            if decision_name != "irrigate_recommended":
                raise PumpSimulationError(
                    f"Rule 4 decision is not a positive irrigation recommendation "
                    f"(decision={decision_name!r}); cannot authorize an operation"
                )

            # Policy (server-governed): load or establish from the decision.
            policy = self._load_policy(conn, key)
            if policy is None:
                policy = self._establish_policy(conn, key, event_id, decision, irrigation, now, tz)
            self._validated_limits(policy)

            # Persisted cycle lifecycle (P0-5): the active cycle is opened on
            # first use and reused for all operations of this resource. Budget
            # snapshot is taken against the ACTIVE cycle — never against a
            # lifetime total that conflates closed and open cycles. A cycle is
            # NEVER auto-closed: budget exhaustion blocks further irrigation
            # (never grants a new cycle), and only the legitimately completed
            # cycle above may open the next one.
            current_cycle = self._current_cycle(conn, key)
            if current_cycle is not None:
                usage = self._usage_today_and_lifetime(conn, key, now, tz)
                remaining_cycle = max(
                    0.0,
                    float(current_cycle["budget_ml"]) - float(usage["current_cycle_usage_ml"]),
                )
                if remaining_cycle <= 0.0:
                    raise PumpSimulationError(
                        f"cycle {int(current_cycle['cycle_number'])} is exhausted "
                        f"(usage {float(usage['current_cycle_usage_ml']):.1f}ml >= budget "
                        f"{float(current_cycle['budget_ml']):.1f}ml); no new cycle is opened "
                        "automatically — budget exhaustion is NOT evidence of completion; "
                        "legitimate completion requires fresh moisture evidence and an "
                        "accepted Rule 4 completion condition"
                    )
            # A new cycle can be opened ONLY when no active cycle exists.
            # Unresolved uncertainty carried on CLOSED cycles is operational
            # evidence — never an unrestricted fresh budget. The carried
            # uncertainty is never silently reconciled or reset here; an
            # operator is required to inspect and reconcile it first.
            if current_cycle is None:
                carried = self._carried_unresolved_uncertainty(conn, key)
                if carried > 0.0:
                    raise PumpSimulationError(
                        f"unresolved simulated uncertainty of {carried:.1f} ml carried on closed "
                        f"cycle(s); operator inspection is required before a new cycle can be opened "
                        "(no reconciliation mechanism exists in this path; the uncertainty is preserved, "
                        "never reset)"
                    )
            current_cycle = self._ensure_current_cycle(
                conn, key, now,
                budget_ml=float(policy["max_cycle_ml"]),
                wait_s=float(policy.get("wait_s", DEFAULT_WAIT_S)),
            )
            cycle_number = int(current_cycle["cycle_number"])

            # Single consistent budget snapshot (fail-closed). Exact sums use
            # the same persisted rows and attribution as the public projection.
            usage = self._usage_today_and_lifetime(conn, key, now, tz, exact_authorization=True)

            remaining_daily = max(0.0, float(policy["max_daily_ml"]) - usage["daily_used_ml"])
            remaining_cycle = max(
                0.0,
                float(current_cycle["budget_ml"]) - float(usage["current_cycle_usage_ml"]),
            )

            # The server-derived decision binds the dose; caller-proposed amounts
            # are never used for authorization.
            server_dose = float(decision_details.get("dose_ml") or 0.0)
            if server_dose <= 0:
                raise PumpSimulationError("Rule 4 recomputation returned no usable dose")
            proposed = min(server_dose, remaining_daily, remaining_cycle)
            if proposed <= 0:
                raise PumpSimulationError(
                    "no permitted irrigation volume remains for this resource "
                    f"(daily remaining={remaining_daily:.1f}ml, cycle remaining={remaining_cycle:.1f}ml)"
                )

            flow = float(policy["nominal_flow_ml_per_min"])
            run_est = proposed / flow * 60.0
            if not math.isfinite(run_est):
                raise PumpSimulationError("calculated reservation runtime is not finite")
            if run_est > float(policy["max_run_s"]):
                run_est = float(policy["max_run_s"])
                proposed = run_est / 60.0 * flow
            if not math.isfinite(proposed * 10):
                raise PumpSimulationError("calculated reservation cannot be represented")
            dose = math.floor(proposed * 10) / 10.0
            scaled_run = (dose / flow * 60.0) * 10
            if not math.isfinite(scaled_run):
                raise PumpSimulationError("calculated reservation runtime cannot be represented")
            run_final = math.floor(scaled_run) / 10.0
            if run_final > float(policy["max_run_s"]):
                run_final = float(policy["max_run_s"])
                scaled_dose = (run_final / 60.0 * flow) * 10
                if not math.isfinite(scaled_dose):
                    raise PumpSimulationError("calculated reservation cannot be represented")
                dose = math.floor(scaled_dose) / 10.0
            if dose <= 0 or run_final <= 0:
                raise PumpSimulationError(
                    "no permitted irrigation volume remains for this resource after runtime bounding"
                )
            # Independent final authority check: compare the actual represented
            # floats as exact rationals against original policy, cycle and
            # snapshot values, not rounded float subtraction or sums.
            exact_dose, exact_run = Fraction(dose), Fraction(run_final)
            exact_flow = Fraction(flow)
            exact_max_run = Fraction(policy["max_run_s"])
            if (exact_dose > Fraction(server_dose) or
                    exact_dose + usage["_exact_daily_used"] > Fraction(policy["max_daily_ml"]) or
                    exact_dose + usage["_exact_cycle_used"] > Fraction(current_cycle["budget_ml"]) or
                    exact_dose * 60 > exact_max_run * exact_flow or
                    exact_run > exact_max_run or
                    exact_run * exact_flow > exact_dose * 60):
                raise PumpSimulationError("represented reservation or runtime exceeds an existing limit")

            # P0-4: authorized volume is FIXED at creation. The reservation is
            # never widened beyond tolerance — only consumed (zeroed) or
            # re-bound by completion/uncertainty.
            authorized_runtime_s = run_final

            operation_id = f"sim-{event_id}"
            ts = _utc_iso(now)
            water_source_in = irrigation.get("water_source")
            source_type = "legacy_water_level"
            source_mode = "legacy_water_level"
            if isinstance(water_source_in, dict):
                source_type = str(water_source_in.get("type") or "unknown")
                if source_type == "tank":
                    tank = water_source_in.get("tank") or {}
                    source_mode = "float_switch" if isinstance(tank, dict) and "float_switch" in tank else "continuous_pct"
                elif source_type == "network":
                    source_mode = "network"
                elif source_type == "alternative":
                    source_mode = "alternative"

            authorization = {
                "schema_version": "1.0",
                "authorized_at": ts,
                "authorized_by": "server_recomputed_rule4",
                "simulation": True,
                "simulation_confirmed": True,
                "crop": crop.lower(),
                "stage": stage.lower(),
                "medium": str(irrigation.get("medium") or "").strip().lower(),
                "method": str(irrigation.get("moisture_method") or "").strip().lower(),
                "environment": environment,
                "resource_key": key,
                "farm": farm_n,
                "plot": plot_n,
                "source_type": source_type,
                "source_mode": source_mode,
                "decision": decision_details.get("decision"),
                "policy": {
                    "max_daily_ml": float(policy["max_daily_ml"]),
                    "max_cycle_ml": float(policy["max_cycle_ml"]),
                    "max_run_s": float(policy["max_run_s"]),
                    "nominal_flow_ml_per_min": float(policy["nominal_flow_ml_per_min"]),
                    "tolerance_pct": float(policy["tolerance_pct"]),
                    "low_tank_pct": float(policy.get("low_tank_pct", DEFAULT_LOW_TANK_PCT)),
                    "tank_max_age_s": float(policy.get("tank_max_age_s", DEFAULT_TANK_MAX_AGE_S)),
                    "wait_s": float(policy.get("wait_s", DEFAULT_WAIT_S)),
                    "min_response_pct": float(policy.get("min_response_pct", DEFAULT_MIN_RESPONSE_PCT)),
                },
                "decision_snapshot": {
                    "decision": decision_details.get("decision"),
                    "moisture_vwc_pct": decision_details.get("moisture_vwc_pct"),
                    "thresholds_pct_vwc": decision_details.get("thresholds_pct_vwc"),
                    "water_source_type": source_type,
                    "water_source_mode": source_mode,
                    "water_source_identity": _record_source_identity(source_type, water_source_in),
                    "water_source_status": decision_details.get("water_source_status")
                                          or decision_details.get("tank_state"),
                    "wait_s": decision_details.get("wait_s"),
                    "estimated_run_s": run_final,
                    "authorized_dose_ml": dose,
                    "irrigating_next": True,
                    "remaining_daily_ml": round(remaining_daily, 2),
                    "remaining_cycle_ml": round(remaining_cycle, 2),
                },
            }

            record = {
                "operation_id": operation_id,
                "resource_key": key,
                "farm": farm_n,
                "plot": plot_n,
                "crop": crop.lower(),
                "stage": stage.lower(),
                "medium": str(irrigation.get("medium") or "").strip().lower(),
                "method": str(irrigation.get("moisture_method") or "").strip().lower(),
                "environment": environment,
                "status": "command_created",
                "version": 1,
                "cycle_number": int(cycle_number),
                "proposed_dose_ml": float(server_dose),
                "reserved_dose_ml": float(dose),
                "estimated_run_s": float(run_final),
                "authorized_runtime_s": float(authorized_runtime_s),
                "nominal_flow_ml_per_min": float(policy["nominal_flow_ml_per_min"]),
                "reservation_ml": float(dose),
                "delivered_ml": 0.0,
                "uncertain_ml": 0.0,
                "max_daily_ml": float(policy["max_daily_ml"]),
                "max_cycle_ml": float(policy["max_cycle_ml"]),
                "max_run_s": float(policy["max_run_s"]),
                "tolerance_pct": float(policy["tolerance_pct"]),
                "created_by_event_id": event_id,
                "created_at": ts,
                "updated_at": ts,
                "simulated_started_at": None,
                "authorization": authorization,
                "payload": payload or {},
            }

            # Insert the operation + event inside the same transaction; either
            # both commit or neither does.
            conn.execute("""INSERT INTO pump_simulation_operations (
                operation_id, resource_key, farm, plot, crop, medium, method, environment,
                status, version, proposed_dose_ml, estimated_run_s, nominal_flow_ml_per_min,
                reservation_ml, delivered_ml, uncertain_ml, created_by_event_id,
                created_at, updated_at, cycle_number, payload)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                record["operation_id"], record["resource_key"], record["farm"], record["plot"],
                record["crop"], record["medium"], record["method"], record["environment"],
                record["status"], record["version"], record["proposed_dose_ml"],
                record["estimated_run_s"], record["nominal_flow_ml_per_min"],
                record["reservation_ml"], record["delivered_ml"], record["uncertain_ml"],
                record["created_by_event_id"], record["created_at"], record["updated_at"],
                int(record.get("cycle_number", 1) or 1),
                json.dumps(record, ensure_ascii=False, allow_nan=False),
            ))

            # The create event's payload is the full canonical intent, EXCLUDING
            # free-form non-authoritative `payload` (documented as non-semantic).
            event_payload = {
                "event_type": "create",
                "resource_key": key,
                "farm": farm_n, "plot": plot_n,
                "crop": crop.lower(), "stage": stage.lower(), "environment": environment,
                "medium": record["medium"], "method": record["method"],
                "irrigation": irrigation,
                "simulation": True, "simulation_confirmed": True,
                "proposed_dose_ml": float(server_dose),
                "estimated_run_s": float(run_final),
                "nominal_flow_ml_per_min": float(policy["nominal_flow_ml_per_min"]),
                "max_daily_ml": float(policy["max_daily_ml"]),
                "max_cycle_ml": float(policy["max_cycle_ml"]),
                "max_run_s": float(policy["max_run_s"]),
                "tolerance_pct": float(policy["tolerance_pct"]),
                "authorized_dose_ml": float(dose),
                "cycle_number": int(cycle_number),
                "authorized_runtime_s": float(authorized_runtime_s),
                "note": "created from a server-recomputed Rule 4 decision; free-form payload is excluded from identity",
            }
            self._persist_event(conn, event_id, operation_id, key, "create", 0, ts, "created",
                                event_payload, cycle_number=int(record.get("cycle_number", 1) or 1))

        return {**self._dict(record), "duplicate": False}

    # ---- policy changeable endpoint --------------------------------------
    def get_policy(self, resource_key, *, now=None):
        now = self._now(now)
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._reconcile_resource(conn, resource_key, now)
            return self._load_policy(conn, resource_key)

    def set_policy(self, *, event_id, farm=None, plot=None, max_daily_ml, max_cycle_ml,
                    max_run_s, nominal_flow_ml_per_min, tolerance_pct=None,
                    reason=None, now=None):
        # IMPORTANT: hard safety constraints (low_tank_pct, tank_max_age_s,
        # wait_s, min_response_pct) are NOT parameters here — they are
        # server-governed and immutable through this path. Only the operational
        # limits are changeable, and exclusively via this audited, reasoned,
        # active-operation-guarded path (P0-6). Never let a caller-supplied
        # dict pass through here.
        """Explicit, validated, audited policy change (no active operation).

        Never erases existing usage or reservations: future operations bind to
        the new policy; existing records keep their (immutable) original limits.
        """
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('pump_policy', event_id=event_id, farm=farm, plot=plot,
                                max_daily_ml=max_daily_ml, max_cycle_ml=max_cycle_ml,
                                max_run_s=max_run_s, nominal_flow_ml_per_min=nominal_flow_ml_per_min,
                                tolerance_pct=tolerance_pct, reason=reason, now=now)
        if not isinstance(event_id, str) or not event_id.strip():
            raise PumpSimulationError("event_id is required")
        event_id = event_id.strip()
        now = self._now(now)
        key = resource_key(farm, plot)
        if not isinstance(reason, str) or not reason.strip():
            raise PumpSimulationError("an explicit reason is required for a policy change")
        reason = reason.strip()

        # Callers never overwrite or shorten the hard safety constraints.
        # Those are server-governed (low_tank_pct, tank_max_age_s, wait_s,
        # min_response_pct); only the operational limits may be changed,
        # and only in the audited path below.
        for label, value in (("max_daily_ml", max_daily_ml),
                             ("max_cycle_ml", max_cycle_ml),
                             ("max_run_s", max_run_s),
                             ("nominal_flow_ml_per_min", nominal_flow_ml_per_min)):
            try:
                valid = (not isinstance(value, bool) and isinstance(value, (int, float))
                         and math.isfinite(float(value)) and float(value) > 0)
            except OverflowError:
                valid = False
            if not valid:
                raise PumpSimulationError(f"{label} must be a finite positive number")
            _require_safe_policy_float(label, value, flow=label == "nominal_flow_ml_per_min")
        if tolerance_pct is None:
            tolerance_pct = DEFAULT_FLOW_TOLERANCE_PCT
        try:
            valid_tolerance = (not isinstance(tolerance_pct, bool) and isinstance(tolerance_pct, (int, float))
                               and math.isfinite(float(tolerance_pct)) and 0 <= float(tolerance_pct) <= 100)
        except OverflowError:
            valid_tolerance = False
        if not valid_tolerance:
            raise PumpSimulationError("tolerance_pct must be between 0 and 100")

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._reconcile_resource(conn, key, now)
            active = [r for r in self._row_for_resource(conn, key) if r["status"] in NON_TERMINAL_STATES]
            if active:
                raise PumpSimulationError(
                    "cannot change the policy while an operation is active; "
                    "fail or cancel it first"
                )
            policy = self._load_policy(conn, key)
            if policy is None:
                raise PumpSimulationError(
                    "no policy exists for this resource; the first policy is established by creating an operation"
                )
            changes = []
            new_policy = dict(policy)
            new_values = {"max_daily_ml": float(max_daily_ml), "max_cycle_ml": float(max_cycle_ml),
                          "max_run_s": float(max_run_s), "nominal_flow_ml_per_min": float(nominal_flow_ml_per_min)}
            for label, new_value in new_values.items():
                # A strict change, even by one float step, can narrow a hard
                # authorization bound and must not be erased by an epsilon.
                if new_value != float(policy[label]):
                    changes.append({"field": label, "from": float(policy[label]), "to": new_value})
                    new_policy[label] = new_value
            if abs(float(tolerance_pct) - float(policy["tolerance_pct"])) > 1e-9:
                changes.append({"field": "tolerance_pct", "from": float(policy["tolerance_pct"]), "to": float(tolerance_pct)})
                new_policy["tolerance_pct"] = float(tolerance_pct)
            if not changes:
                raise PumpSimulationError("policy change is a no-op; no differing values supplied")
            new_policy.update({
                "configured_by_event_id": event_id,
                "configured_at": _utc_iso(now),
                "changes_audit": list(policy.get("changes_audit") or []) + [{
                    "at": _utc_iso(now), "event_id": event_id, "reason": reason,
                    "changes": changes,
                }],
            })
            self._validated_limits(new_policy)
            self._persist_policy(conn, new_policy)
            return self._load_policy(conn, key)

    def _validate_stop_owner_identity(self, conn, record, lineage):
        """Verify owner row and creation event against independently read lineage."""
        run = lineage['run']
        row = conn.execute(
            'SELECT operation_id,resource_key,created_by_event_id,version,status,farm,plot,environment '
            'FROM pump_simulation_operations WHERE operation_id=?', (lineage['target'],)).fetchone()
        names = ('operation_id', 'resource_key', 'created_by_event_id', 'version',
                 'status', 'farm', 'plot', 'environment')
        if row is None or tuple(row) != tuple(record.get(name) for name in names):
            raise PumpSimulationError('owner operation row and payload disagree')
        event = conn.execute('SELECT operation_id,resource_key,event_type,outcome '
                             'FROM pump_simulation_events WHERE event_id=?',
                             (lineage['creation_event_id'],)).fetchone()
        if event is None or tuple(event) != (run.operation_id, run.resource_key, 'create', 'created'):
            raise PumpSimulationError('owner creation event does not match original preparation')

    def _stop_lineage(self, ledger, submission, now):
        """Resolve the original run from admitted F03 state, not caller identity.

        This is a cross-owner read, not a distributed transaction. The consumer
        must revalidate it; this preliminary owner admission never enables dispatch.
        """
        import re
        from types import SimpleNamespace
        from iot.f03_schema import require_live_owned_handle
        from iot.f03_contracts import CommandSubmission, require_utc_instant
        from iot import f03_connected, f03_domain, f03_ledger, f03_wire, f03_prepare
        require_live_owned_handle(ledger, consumer='pump_stop_owner_authorization')
        if not isinstance(submission, CommandSubmission) or submission.intent != 'pump_stop':
            raise PumpSimulationError('a validated pump_stop submission is required')
        params = submission.parameters
        f03_wire.command_wire_parameters('pump_stop', params)
        for name in ('stop_operation_id', 'stop_run_command_id', 'stop_target_event_id'):
            value = params.get(name)
            if not isinstance(value, str) or not value or value != value.strip() or '\x00' in value:
                raise PumpSimulationError(f'{name} must be a nonempty exact identity')
        version = params.get('stop_operation_version')
        if type(version) is not int or version < 1:
            raise PumpSimulationError('stop_operation_version must be a positive integer')
        if type(submission.operation.operation_version) is not int or submission.operation.operation_version < 1:
            raise PumpSimulationError('operation_version must be a positive integer')
        if submission.operation.operation_version != version:
            raise PumpSimulationError('submission and target owner versions differ')
        for value in (submission.request_id, submission.device.node_id, submission.device.device_id,
                      submission.scope.mode, submission.scope.environment, submission.scope.tenant_id,
                      submission.resource.resource_key, submission.operation.operation_id):
            if not isinstance(value, str) or not value or value != value.strip() or '\x00' in value:
                raise PumpSimulationError('stop identity fields must be nonempty exact strings')
        require_utc_instant(submission.expires_at_utc, name='expires_at_utc')
        if _parse_time(submission.expires_at_utc, 'expires_at_utc') <= now:
            raise PumpSimulationError('stop authorization is expired')
        digest = submission.request_digest()
        if not isinstance(digest, str) or re.fullmatch('[0-9a-f]{64}', digest) is None:
            raise PumpSimulationError('invalid request digest')
        command = SimpleNamespace(parameters=params, resource_key=submission.resource.resource_key)
        link, target, target_version = f03_domain.validate_original_stop_link(
            command, f03_domain.DomainLinkStore(ledger))
        run = f03_ledger.get_command(ledger, params['stop_run_command_id'])
        if run is None or run.intent != 'pump_run' or run.resource_type != 'pump':
            raise PumpSimulationError('original issued pump run is missing')
        if (run.operation_id != submission.operation.operation_id or target != run.operation_id or
                run.resource_key != submission.resource.resource_key or
                (run.mode, run.environment, run.tenant_id, run.farm, run.plot) !=
                (submission.scope.mode, submission.scope.environment, submission.scope.tenant_id,
                 submission.scope.farm, submission.scope.plot) or
                (run.node_id, run.device_id) != (submission.device.node_id, submission.device.device_id)):
            raise PumpSimulationError('stop does not match original run identity and scope')
        # stop_target_event_id retains its historical F03 meaning: the dispatch
        # correlation event in the run's link, NOT the owner's creation event.
        if link.event_id != f03_domain.correlation_event_id(run.command_id):
            raise PumpSimulationError('original run dispatch correlation event is invalid')
        preparation = ledger.execute(
            "SELECT environment,resource_key,event_id,domain_operation_id,state,command_id "
            "FROM f03_preparation_intent WHERE request_id=?", (run.request_id,)).fetchone()
        if (preparation is None or tuple(preparation)[1:] !=
                (run.resource_key, f03_prepare.preparation_event_id(run.request_id),
                 run.operation_id, 'linked', run.command_id)):
            raise PumpSimulationError('original run has no matching linked preparation')
        issued = f03_connected._durable_run_for_operation(ledger, run.operation_id)
        if issued['command_id'] != run.command_id:
            raise PumpSimulationError('original run is ambiguous')
        f03_connected._revalidated_command(ledger, issued)
        current = f03_connected.current_authority(ledger, run.node_id)
        issuance = ledger.execute('SELECT wire_session_id,wire_device_id,wire_issuer_node,wire_authority_revision '
                                  'FROM f03_command_ledger WHERE command_id=?', (run.command_id,)).fetchone()
        if (current.device_id != run.device_id or issuance is None or
                tuple(issuance) != (current.session_id, current.device_id, current.node_id,
                                    current.authority_revision)):
            raise PumpSimulationError('original issuance authority is not current')
        return {'run': run, 'link': link, 'target': target, 'version': target_version,
                'request_digest': digest, 'session': current.session_id,
                'owner_environment': preparation[0], 'creation_event_id': preparation[2]}

    def authorize_stop(self, *, ledger, submission, now=None):
        """Admit one exact stop intent under the pump owner's SQLite transaction.

        Admission is not a stop, a wire binding, or permission to dispatch. F03
        lineage is read separately and must be revalidated at every consumption.
        """
        import hashlib
        now = self._now(now)
        lineage = self._stop_lineage(ledger, submission, now)
        run = lineage['run']
        scoped_request = hashlib.sha256(_fingerprint({
            'scope': list(submission.scope.key()), 'request_id': submission.request_id,
        }).encode()).hexdigest()
        auth_id = 'stop-' + scoped_request
        fields = (auth_id, scoped_request, run.command_id, run.operation_id, lineage['target'],
                  lineage['version'], lineage['creation_event_id'], run.resource_key, run.mode,
                  run.environment, run.tenant_id, run.node_id, lineage['session'],
                  submission.expires_at_utc, lineage['request_digest'])
        admission_digest = hashlib.sha256(_fingerprint(list(fields)).encode()).hexdigest()
        with self.store._lock, self.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            # Re-read F03 while owner writes are serialized. These databases are
            # not one transaction: the consumer must repeat both checks.
            if self._stop_lineage(ledger, submission, now) != lineage:
                raise PumpSimulationError('original run lineage changed during admission')
            record = self._row(conn, lineage['target'])
            if record is None:
                raise PumpSimulationError('original pump operation is missing')
            self._verify_persisted_authorization(record)
            record = self._reconcile_one(conn, record, now)
            if record['status'] in TERMINAL_STATES:
                conn.commit()
                raise PumpSimulationError('original pump operation is terminal')
            self._validate_stop_owner_identity(conn, record, lineage)
            if (record.get('resource_key') != run.resource_key or
                    record.get('created_by_event_id') != lineage['creation_event_id'] or
                    record.get('farm') != run.farm or record.get('plot') != run.plot or
                    record.get('environment') != lineage['owner_environment']):
                raise PumpSimulationError('owner operation identity does not match original lineage')
            if type(record.get('version')) is not int or record['version'] != lineage['version']:
                raise PumpSimulationError('owner version is stale or future')
            if record.get('status') != 'simulated_running':
                raise PumpSimulationError('original pump operation is not running')
            existing = conn.execute('SELECT * FROM pump_stop_authorizations WHERE request_key=?',
                                    (scoped_request,)).fetchone()
            if existing is not None:
                stored = tuple(existing[name] for name in ('authorization_id','request_key','run_command_id',
                    'device_operation_id','domain_operation_id','owner_version','creation_event_id',
                    'resource_key','deployment_mode','deployment_environment','tenant_id','node_id',
                    'issuance_session_id','expires_at_utc','request_digest'))
                marker = conn.execute('SELECT admission_digest FROM pump_stop_admissions WHERE authorization_id=?',
                                      (auth_id,)).fetchone()
                if stored != fields or marker is None or marker['admission_digest'] != admission_digest:
                    raise PumpSimulationError('stop request conflict or missing admission evidence')
                return {'authorization_id': auth_id, 'duplicate': True, 'state': existing['state']}
            conflict = conn.execute("SELECT 1 FROM pump_stop_authorizations WHERE domain_operation_id=? "
                                    "AND state NOT IN ('invalidated','resolved')", (lineage['target'],)).fetchone()
            if conflict:
                raise PumpSimulationError('another stop authorization is unresolved')
            conn.execute('INSERT INTO pump_stop_authorizations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         fields + ('authorized', _utc_iso(now)))
            conn.execute('INSERT INTO pump_stop_admissions VALUES (?,?)', (auth_id, admission_digest))
            return {'authorization_id': auth_id, 'duplicate': False, 'state': 'authorized'}

    def _validate_stop_admission_in_tx(self, conn, *, ledger, submission, now, lineage, allowed_states):
        """Recheck owner evidence under a caller-owned IMMEDIATE transaction."""
        import hashlib
        key = hashlib.sha256(_fingerprint({'scope': list(submission.scope.key()),
                                          'request_id': submission.request_id}).encode()).hexdigest()
        if self._stop_lineage(ledger, submission, now) != lineage:
            raise PumpSimulationError('original run lineage changed during validation')
        row = conn.execute('SELECT * FROM pump_stop_authorizations WHERE request_key=?', (key,)).fetchone()
        if row is None:
            raise PumpSimulationError('stop owner authorization missing')
        names = ('authorization_id','request_key','run_command_id','device_operation_id',
                 'domain_operation_id','owner_version','creation_event_id','resource_key',
                 'deployment_mode','deployment_environment','tenant_id','node_id',
                 'issuance_session_id','expires_at_utc','request_digest')
        fields = tuple(row[name] for name in names)
        run = lineage['run']
        expected = ('stop-'+key, key, run.command_id, run.operation_id, lineage['target'],
                    lineage['version'], lineage['creation_event_id'], run.resource_key, run.mode, run.environment,
                    run.tenant_id, run.node_id, lineage['session'], submission.expires_at_utc,
                    lineage['request_digest'])
        marker = conn.execute('SELECT admission_digest FROM pump_stop_admissions WHERE authorization_id=?',
                              (row['authorization_id'],)).fetchone()
        digest = hashlib.sha256(_fingerprint(list(expected)).encode()).hexdigest()
        if fields != expected or marker is None or marker['admission_digest'] != digest or row['state'] not in allowed_states:
            raise PumpSimulationError('stop admission evidence missing or mismatched')
        record = self._row(conn, lineage['target'])
        if record is None:
            raise PumpSimulationError('original pump operation is missing')
        self._verify_persisted_authorization(record)
        record = self._reconcile_one(conn, record, now)
        if record['status'] in TERMINAL_STATES:
            conn.commit()
            raise PumpSimulationError('original pump operation is terminal')
        self._validate_stop_owner_identity(conn, record, lineage)
        if (record.get('status') != 'simulated_running' or type(record.get('version')) is not int or
                record['version'] != lineage['version'] or record.get('resource_key') != run.resource_key or
                record.get('created_by_event_id') != lineage['creation_event_id'] or
                (record.get('farm'), record.get('plot')) != (run.farm, run.plot) or
                record.get('environment') != lineage['owner_environment']):
            raise PumpSimulationError('owner operation no longer matches authorization')
        return row

    def validate_stop_authorization(self, *, ledger, submission, now=None):
        """Revalidate admission; no binding or publication permission is implied."""
        now = self._now(now)
        lineage = self._stop_lineage(ledger, submission, now)
        with self.store._lock, self.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = self._validate_stop_admission_in_tx(conn, ledger=ledger, submission=submission,
                now=now, lineage=lineage, allowed_states=('authorized',))
            return {'authorization_id': row['authorization_id'], 'state': row['state']}

    def _stop_command_binding(self, ledger, submission, command_id):
        """Read and revalidate exact F03/F01 stop issuance, never caller-supplied bytes."""
        import re
        from iot import f01_contracts as F01, f03_connected, f03_ledger, f03_wire
        if not isinstance(command_id, str) or not command_id or command_id != command_id.strip():
            raise PumpSimulationError('stop command identity required')
        command = f03_ledger.get_command(ledger, command_id)
        if command is None or command.intent != 'pump_stop' or command.disposition != 'AUTHORIZED':
            raise PumpSimulationError('stop command is missing or not authorized')
        if (command.request_id != submission.request_id or command.request_digest != submission.request_digest() or
                (command.mode, command.environment, command.tenant_id, command.farm, command.plot) !=
                (submission.scope.mode, submission.scope.environment, submission.scope.tenant_id,
                 submission.scope.farm, submission.scope.plot) or
                (command.node_id, command.device_id) != (submission.device.node_id, submission.device.device_id) or
                (command.operation_id, command.operation_version, command.resource_type, command.resource_key) !=
                (submission.operation.operation_id, submission.operation.operation_version,
                 submission.resource.resource_type, submission.resource.resource_key) or
                command.parameters != submission.parameters or command.expires_at_utc != submission.expires_at_utc):
            raise PumpSimulationError('stop command does not match owner admission request')
        row = ledger.execute('SELECT wire_sha256,wire_payload,wire_payload_sha256,wire_session_id,'
                             'wire_device_id,wire_issuer_node,wire_authority_revision '
                             'FROM f03_command_ledger WHERE command_id=?', (command_id,)).fetchone()
        current = f03_connected.current_authority(ledger, command.node_id)
        if (row is None or not isinstance(row[0], str) or re.fullmatch('[0-9a-f]{64}', row[0]) is None or
                row[1] is None or row[2] != row[0] or
                tuple(row[3:]) != (current.session_id, current.device_id, current.node_id, current.authority_revision) or
                current.device_id != command.device_id or type(current.authority_revision) is not int or
                current.authority_revision < 1):
            raise PumpSimulationError('stop issued wire or current authority is missing or mismatched')
        frame = f03_connected._revalidated_command(ledger, {
            'command_id': command_id, 'node_id': command.node_id,
            'wire_payload': bytes(row[1]), 'wire_sha256': row[0]})
        body = frame.body
        if (not isinstance(body, F01.CommandV2) or not isinstance(body.parameters, F01.PumpStopParameters) or
                (body.command_id, body.operation_id, body.operation_version, body.resource.resource_type,
                 body.resource.resource_key, body.intent, body.expires_at) !=
                (command_id, command.operation_id, command.operation_version, 'pump', command.resource_key,
                 'stop', command.expires_at_utc) or
                f03_wire.command_wire_parameters('pump_stop', command.parameters) != {}):
            raise PumpSimulationError('issued stop wire does not match durable command')
        return (command_id, row[0], current.authority_revision, current.session_id)

    def bind_stop_command(self, *, ledger, submission, command_id, now=None):
        """Bind one existing issued stop and queue it; this is NOT permission to publish."""
        now = self._now(now)
        lineage = self._stop_lineage(ledger, submission, now)
        binding = self._stop_command_binding(ledger, submission, command_id)
        with self.store._lock, self.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = self._validate_stop_admission_in_tx(conn, ledger=ledger, submission=submission,
                now=now, lineage=lineage, allowed_states=('authorized', 'queued'))
            if self._stop_command_binding(ledger, submission, command_id) != binding:
                raise PumpSimulationError('stop issued command changed during binding')
            if conn.execute('SELECT 1 FROM pump_stop_publication_intents WHERE authorization_id=?',
                            (row['authorization_id'],)).fetchone() is not None:
                raise PumpSimulationError('stop publication uncertainty already exists; no rebinding or retry')
            outbox = ledger.execute('SELECT attempt_no,state,reserved_at_utc FROM f03_command_outbox '
                                    'WHERE command_id=? ORDER BY attempt_no', (command_id,)).fetchall()
            if len(outbox) != 1 or tuple(outbox[0]) != (1, 'PENDING', None):
                raise PumpSimulationError('stop command lacks exactly one pending unreserved outbox intent')
            saved = conn.execute('SELECT * FROM pump_stop_command_bindings WHERE authorization_id=?',
                                 (row['authorization_id'],)).fetchone()
            if saved is not None:
                if row['state'] != 'queued' or tuple(saved)[1:5] != binding:
                    raise PumpSimulationError('immutable stop command binding conflict')
                return {'authorization_id': row['authorization_id'], 'state': 'queued', 'duplicate': True}
            if row['state'] != 'authorized':
                raise PumpSimulationError('queued stop lacks binding evidence')
            conn.execute('INSERT INTO pump_stop_command_bindings VALUES (?,?,?,?,?,?)',
                         (row['authorization_id'], *binding, _utc_iso(now)))
            conn.execute("UPDATE pump_stop_authorizations SET state='queued' WHERE authorization_id=?",
                         (row['authorization_id'],))
            return {'authorization_id': row['authorization_id'], 'state': 'queued', 'duplicate': False}

    def validate_queued_stop_claim(self, *, ledger, submission, command_id, attempt_no, owner_token, now=None):
        """Pre-reservation check; neither intent nor dispatch authority.

        Protective owner timeout reconciliation may still make a safety transition.
        F03 and owner state are distinct transactions and can change after return.
        The real consumer must revalidate at the effect boundary; this is not a
        substitute for recording possible-send or for a qualified publication fence.
        """
        if type(attempt_no) is not int or attempt_no < 1 or not isinstance(owner_token, str) or not owner_token:
            raise PumpSimulationError('an exact claimed attempt and owner token are required')
        now = self._now(now)
        lineage = self._stop_lineage(ledger, submission, now)
        binding = self._stop_command_binding(ledger, submission, command_id)
        with self.store._lock, self.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = self._validate_stop_admission_in_tx(conn, ledger=ledger, submission=submission,
                now=now, lineage=lineage, allowed_states=('queued',))
            if self._stop_command_binding(ledger, submission, command_id) != binding:
                raise PumpSimulationError('stop issued command changed during claim validation')
            saved = conn.execute('SELECT * FROM pump_stop_command_bindings WHERE authorization_id=?',
                                 (row['authorization_id'],)).fetchone()
            if saved is None or tuple(saved)[1:5] != binding:
                raise PumpSimulationError('stop claim requires exact durable binding')
            if conn.execute('SELECT 1 FROM pump_stop_publication_intents WHERE authorization_id=?',
                            (row['authorization_id'],)).fetchone() is not None:
                raise PumpSimulationError('stop already has unresolved publication intent')
            claims = ledger.execute('SELECT attempt_no,state,owner_token,reserved_at_utc FROM f03_command_outbox '
                                    'WHERE command_id=? ORDER BY attempt_no', (command_id,)).fetchall()
            if len(claims) != 1 or tuple(claims[0]) != (attempt_no, 'CLAIMED', owner_token, None):
                raise PumpSimulationError('stop requires the unique unreserved owned claim')
            return {'authorization_id':row['authorization_id'], 'state':'queued',
                    'dispatch_authorized':False}

    def record_stop_publication_intent(self, *, ledger, submission, command_id, attempt_no, owner_token, now=None):
        """Conservatively record possible send before publication, never perform one.

        This is not integrated with F04 and must not be used as a dispatch permit.
        A persisted intent is never reverted or retried by this API.
        """
        import hashlib
        if type(attempt_no) is not int or attempt_no < 1 or not isinstance(owner_token, str) or not owner_token:
            raise PumpSimulationError('an exact claimed attempt and owner token are required')
        now = self._now(now)
        lineage = self._stop_lineage(ledger, submission, now)
        binding = self._stop_command_binding(ledger, submission, command_id)
        with self.store._lock, self.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = self._validate_stop_admission_in_tx(conn, ledger=ledger, submission=submission,
                now=now, lineage=lineage, allowed_states=('queued',))
            if self._stop_command_binding(ledger, submission, command_id) != binding:
                raise PumpSimulationError('stop issued command changed before publication intent')
            saved = conn.execute('SELECT * FROM pump_stop_command_bindings WHERE authorization_id=?',
                                 (row['authorization_id'],)).fetchone()
            if saved is None or tuple(saved)[1:5] != binding:
                raise PumpSimulationError('stop publication requires exact durable binding')
            claims = ledger.execute('SELECT attempt_no,state,owner_token,reserved_at_utc FROM f03_command_outbox '
                                    'WHERE command_id=? ORDER BY attempt_no', (command_id,)).fetchall()
            if len(claims) != 1 or tuple(claims[0]) != (attempt_no, 'CLAIMED', owner_token, None):
                raise PumpSimulationError('stop publication requires the unique unreserved owned claim')
            conn.execute('INSERT INTO pump_stop_publication_intents VALUES (?,?,?,?)',
                         (row['authorization_id'], attempt_no,
                          hashlib.sha256(owner_token.encode('utf-8')).hexdigest(), _utc_iso(now)))
            conn.execute("UPDATE pump_stop_authorizations SET state='possibly_sent' WHERE authorization_id=?",
                         (row['authorization_id'],))
            return {'authorization_id': row['authorization_id'], 'state': 'possibly_sent',
                    'dispatch_authorized': False, 'automatic_retry_allowed': False}

    def admit_reserved_stop_publication(self, *, ledger, submission, command_id, attempt_no, owner_token, now=None):
        """Commit one final owner admission for an already reserved exact attempt.

        Bounded in-flight policy F04_INFLIGHT_STOP_POLICY_01. This is not a
        network send, not an execution receipt and not a reusable caller permit.
        Owner and F03 are separate stores; a consumer must check current F03
        authority again at handoff and never retry after a possibly-sent boundary.
        """
        import hashlib
        import json
        import rfc8785
        from iot import f03_outbox, f03_ledger, f03_connected
        from iot.f03_contracts import compare_instants
        if type(attempt_no) is not int or attempt_no < 1 or not isinstance(owner_token,str) or not owner_token:
            raise PumpSimulationError('an exact reserved attempt and owner token are required')
        now = self._now(now)
        now_iso = _f03_utc_z(now)
        lineage = self._stop_lineage(ledger,submission,now)
        binding = self._stop_command_binding(ledger,submission,command_id)
        token_hash = hashlib.sha256(owner_token.encode()).hexdigest()
        with self.store._lock, self.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = self._validate_stop_admission_in_tx(conn,ledger=ledger,submission=submission,
                now=now,lineage=lineage,allowed_states=('possibly_sent',))
            if self._stop_command_binding(ledger,submission,command_id) != binding:
                raise PumpSimulationError('stop issued command changed before final admission')
            saved=conn.execute('SELECT * FROM pump_stop_command_bindings WHERE authorization_id=?',(row['authorization_id'],)).fetchone()
            intent=conn.execute('SELECT * FROM pump_stop_publication_intents WHERE authorization_id=?',(row['authorization_id'],)).fetchone()
            if saved is None or tuple(saved)[1:5] != binding or intent is None or tuple(intent)[1:3] != (attempt_no,token_hash):
                raise PumpSimulationError('exact binding and possible-send intent are required')
            if conn.execute('SELECT 1 FROM pump_stop_publication_admissions WHERE authorization_id=? OR command_id=?',
                            (row['authorization_id'],command_id)).fetchone():
                raise PumpSimulationError('publication admission already exists; no resend')
            claims=ledger.execute('SELECT attempt_no,state,owner_token,reserved_at_utc,reserved_by,sent_at_utc '
                                  'FROM f03_command_outbox WHERE command_id=? ORDER BY attempt_no',(command_id,)).fetchall()
            if (len(claims)!=1 or claims[0][0]!=attempt_no or claims[0][1]!='CLAIMED' or
                    claims[0][2]!=owner_token or not claims[0][3] or claims[0][4]!=owner_token or claims[0][5] is not None):
                raise PumpSimulationError('exact unique reserved owned attempt is required')
            command=f03_ledger.get_command(ledger,command_id)
            reason=f03_outbox._authority_refusal(ledger,command,now_iso)
            if reason is not None or compare_instants(now_iso,command.expires_at_utc)>=0:
                raise PumpSimulationError('current publication authority or expiry refused: '+str(reason))
            content_row=ledger.execute('SELECT wire_payload,wire_session_id FROM f03_command_ledger WHERE command_id=?',(command_id,)).fetchone()
            content=json.loads(bytes(content_row[0]))
            current=f03_connected.current_authority(ledger,command.node_id)
            if content.get('binding_revision') != current.binding_revision:
                raise PumpSimulationError('current binding revision differs from issued wire')
            wrapper=rfc8785.dumps({'content':content,'session_id':content_row[1],'sha256':binding[1]})
            wrapper_hash=hashlib.sha256(wrapper).hexdigest()
            conn.execute('INSERT INTO pump_stop_publication_admissions VALUES (?,?,?,?,?,?,?,?)',
                (row['authorization_id'],command_id,binding[1],wrapper_hash,attempt_no,token_hash,claims[0][3],now_iso))
            return {'authorization_id':row['authorization_id'],'command_id':command_id,
                    'attempt_no':attempt_no,'wrapper_sha256':wrapper_hash,'admitted_at_utc':now_iso}

    def consume_reserved_stop_publication(self, *, ledger, submission, command_id,
                                          attempt_no, owner_token, wrapper_sha256, now=None):
        """Consume the exact owner admission once, without spanning network I/O."""
        import hashlib
        from iot import f03_clock, f03_ledger, f03_outbox, f03_schema
        from iot.f03_contracts import compare_instants
        now = self._now(now)
        now_iso = _f03_utc_z(now)
        holder = f03_schema.require_live_owned_handle(ledger, consumer='stop handoff')
        high_water = f03_clock.high_water(ledger)
        if high_water is None or compare_instants(now_iso, high_water) < 0:
            raise PumpSimulationError('handoff clock is behind the durable F03 high-water')
        if holder.assignment.environment != submission.scope.environment:
            raise PumpSimulationError('handoff assignment mismatch')
        lineage = self._stop_lineage(ledger, submission, now)
        binding = self._stop_command_binding(ledger, submission, command_id)
        token_hash = hashlib.sha256(owner_token.encode()).hexdigest()
        with self.store._lock, self.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = self._validate_stop_admission_in_tx(conn, ledger=ledger, submission=submission,
                now=now, lineage=lineage, allowed_states=('possibly_sent',))
            if self._stop_command_binding(ledger, submission, command_id) != binding:
                raise PumpSimulationError('stop binding changed at handoff')
            saved = conn.execute('SELECT * FROM pump_stop_command_bindings WHERE authorization_id=?',
                                 (row['authorization_id'],)).fetchone()
            intent = conn.execute('SELECT * FROM pump_stop_publication_intents WHERE authorization_id=?',
                                  (row['authorization_id'],)).fetchone()
            admission = conn.execute('SELECT * FROM pump_stop_publication_admissions WHERE authorization_id=?',
                                     (row['authorization_id'],)).fetchone()
            claims = ledger.execute('SELECT attempt_no,state,owner_token,reserved_at_utc,reserved_by,sent_at_utc '
                                    'FROM f03_command_outbox WHERE command_id=? ORDER BY attempt_no', (command_id,)).fetchall()
            if (saved is None or tuple(saved)[1:5] != binding or intent is None or
                tuple(intent)[1:3] != (attempt_no, token_hash) or len(claims) != 1 or
                claims[0][0:3] != (attempt_no, 'CLAIMED', owner_token) or
                not claims[0][3] or claims[0][4] != owner_token or claims[0][5] is not None or
                admission is None or tuple(admission)[1:7] !=
                (command_id, binding[1], wrapper_sha256, attempt_no, token_hash, claims[0][3]) or
                compare_instants(now_iso, admission['admitted_at_utc']) < 0 or
                compare_instants(now_iso, claims[0][3]) < 0):
                raise PumpSimulationError('exact reserved admission is required')
            command = f03_ledger.get_command(ledger, command_id)
            if (command is None or command.disposition != 'AUTHORIZED' or
                f03_outbox._authority_refusal(ledger, command, now_iso) is not None or
                compare_instants(now_iso, command.expires_at_utc) >= 0):
                raise PumpSimulationError('handoff authority, disposition or expiry refused')
            conn.execute('INSERT INTO pump_stop_publication_consumptions VALUES (?,?,?)',
                         (row['authorization_id'], command_id, now_iso))
            return {'authorization_id': row['authorization_id'], 'consumed_at_utc': now_iso}

    # ---- transitions -----------------------------------------------------
    def transition(self, operation_id, *, event_type, event_id, expected_version,
                  now=None, evidence=None, farm=None, plot=None,
                  simulation=None, simulation_confirmed=None) -> dict:
        from preprocessing.feature_compatibility import guard_consumer_evidence
        guard_consumer_evidence('pump_transition', operation_id=operation_id, event_type=event_type,
                                event_id=event_id, expected_version=expected_version, now=now,
                                evidence=evidence, farm=farm, plot=plot, simulation=simulation,
                                simulation_confirmed=simulation_confirmed)
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise PumpSimulationError("operation_id is required")
        if not isinstance(event_type, str) or event_type not in VALID_EVENT_TYPES:
            raise PumpSimulationError("event_type must be one of acknowledge|start|stop|confirm|fail|cancel")
        if not isinstance(event_id, str) or not event_id.strip():
            raise PumpSimulationError("event_id is required")
        event_id = event_id.strip()
        if isinstance(expected_version, bool) or not isinstance(expected_version, int) or expected_version < 1:
            raise PumpSimulationError("expected_version must be a positive integer")
        # Double opt-in required on every lifecycle mutation (literal booleans).
        if simulation is not True or simulation_confirmed is not True:
            raise PumpSimulationError(
                "both simulation=true and simulation_confirmed=true are required "
                "(literal booleans) for a lifecycle mutation"
            )
        now = self._now(now)
        # Reject malformed supplied scope before reading or reconciling any
        # operation. None remains the supported explicitly absent component.
        resource_key(farm, plot)

        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            record = self._row(conn, operation_id)
            if record is None:
                raise PumpSimulationError(f"unknown operation {operation_id!r}")

            # Scope: explicitly scoped operations require the matching canonical scope
            # (omitting farm/plot does NOT bypass an existing scoped operation).
            scoped = bool(record.get("farm")) or bool(record.get("plot"))
            if scoped:
                if farm is None or plot is None:
                    raise PumpSimulationError(
                        "farm and plot are required when transitioning a scoped operation"
                    )
                farm_n, plot_n = _norm_scope(farm, plot)
                if record.get("farm") != farm_n or record.get("plot") != plot_n:
                    raise PumpSimulationError(
                        f"farm/plot {farm!r}/{plot!r} does not match the operation scope "
                        f"{record.get('farm')!r}/{record.get('plot')!r}"
                    )
            else:
                # Legacy default scope: caller may omit scope or pass matching absent scope.
                farm_n, plot_n = _norm_scope(farm, plot)
                if farm_n is not None:
                    raise PumpSimulationError("farm does not match the operation's (absent) farm")
                if plot_n is not None:
                    raise PumpSimulationError("plot does not match the operation's (absent) plot")

            # Every lifecycle mutation re-verifies the persisted authorized
            # simulation (literal booleans, resource/crop/medium/method/
            # environment match) before any state check, replay check or mutation.
            self._verify_persisted_authorization(record)
            # An authority-bearing continuation may not proceed under a
            # corrupt trusted calendar even if the operation predates it.
            if event_type in ("acknowledge", "start", "confirm"):
                self._timezone(record.get("farm"))

            # Replay detection on the full canonical intent (never on the free-form payload).
            try:
                incoming_fingerprint = _fingerprint({
                    "event_type": event_type,
                    "expected_version": int(expected_version),
                    "evidence": _canonical_evidence(evidence or {}),
                    "farm": record.get("farm"),
                    "plot": record.get("plot"),
                    "resource_key": record.get("resource_key"),
                    "crop": record.get("crop"),
                    "medium": record.get("medium"),
                    "method": record.get("method"),
                    "environment": record.get("environment"),
                    "stage": record.get("stage"),
                })
            except ValueError as exc:
                # JSON fingerprinting rejects NaN/Infinity before confirm
                # validation is reached. Preserve the controlled service
                # envelope for these two explicitly validated confirm scalars.
                flow = evidence.get("flow_ml_per_min") if isinstance(evidence, dict) else None
                if event_type == "confirm" and isinstance(flow, float) and not math.isfinite(flow):
                    raise PumpSimulationError("confirm evidence flow_ml_per_min must be a finite positive number exactly representable as a float") from exc
                delivered_value = evidence.get("delivered_ml") if isinstance(evidence, dict) else None
                if (event_type == "confirm" and isinstance(delivered_value, float)
                        and not math.isfinite(delivered_value)):
                    raise PumpSimulationError("confirm evidence delivered_ml must be a finite positive number") from exc
                raise
            existing_event = conn.execute(
                "SELECT operation_id, payload FROM pump_simulation_events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing_event is not None:
                stored_payload = json.loads(existing_event["payload"] or "{}")
                stored_fingerprint = _fingerprint({
                    "event_type": stored_payload.get("event_type"),
                    "expected_version": stored_payload.get("expected_version"),
                    "evidence": _canonical_evidence(stored_payload.get("evidence") or {}),
                    "farm": record.get("farm"),
                    "plot": record.get("plot"),
                    "resource_key": record.get("resource_key"),
                    "crop": stored_payload.get("crop"),
                    "medium": stored_payload.get("medium"),
                    "method": stored_payload.get("method"),
                    "environment": stored_payload.get("environment"),
                    "stage": stored_payload.get("stage"),
                })
                if stored_fingerprint == incoming_fingerprint:
                    if existing_event["operation_id"] != operation_id:
                        raise PumpSimulationError(
                            f"event_id {event_id!r} is already recorded for a different operation; "
                            "cannot reuse the same event id across operations"
                        )
                    return {**self._dict(record), "duplicate": True,
                            "event_recorded": {"duplicate": True, "note": "identical replay"}}
                raise PumpSimulationError(
                    f"event_id {event_id!r} is already recorded with a different payload; "
                    "refusing to overwrite inconsistent transition data"
                )

            # Validate authoritative policy before deadline reconciliation can
            # commit state changes. Missing policy blocks authority-bearing
            # transitions; safety-ending events may still be recorded.
            policy_for_resource = self._load_policy(conn, record.get("resource_key"))
            if policy_for_resource is None and event_type in ("acknowledge", "start", "confirm"):
                raise PumpSimulationError("persisted policy missing for existing operation")

            # Lazy reconciliation: persist BEFORE any rejection (committed exactly once).
            record = self._reconcile_one(conn, record, now)
            if record["status"] in TERMINAL_STATES:
                conn.commit()
                raise PumpSimulationError(
                    f"operation {operation_id!r} is already in terminal state {record['status']!r}; "
                    "no further transitions are allowed"
                )

            # Clock ordering: events cannot move backwards relative to the last event.
            last_ts = _parse_time(record["updated_at"], "updated_at")
            if now < last_ts - timedelta(seconds=TIMING_SLEEP_SLACK_S):
                raise PumpSimulationError(
                    "event timestamp predates the most recent recorded event; "
                    "events cannot be applied out of order"
                )

            if int(expected_version) != int(record["version"]):
                raise PumpSimulationError(
                    f"expected_version {expected_version!r} does not match current version {record['version']}; "
                    "stale or out-of-order events cannot advance an operation"
                )

            # ---- structural transition check FIRST (no evidence mutation) ----
            if event_type not in ALLOWED_TRANSITIONS.get(record["status"], ()):
                raise PumpSimulationError(
                    f"invalid transition {event_type!r} from state {record['status']!r}"
                )

            # Every ordinary transition below carries or replaces the active
            # reservation; a malformed authoritative value is not zero.
            self._selected_accounting_value(record)

            # ---- event-type-specific evidence validation ----
            confirm_deliverable = None
            confirm_outcome = None
            fail_reason = None
            cancel_reason = None
            source_fault_reason = None
            runtime_exceeded_stop = False

            if event_type == "acknowledge":
                pass
            elif event_type == "start":
                self._authorize_start(record, evidence, now, policy_for_resource)
            elif event_type == "stop":
                # Enforce the authorized runtime deadline at stop time — the
                # same op-specific deadline the lazy reconciliation enforces.
                started = record.get("simulated_started_at")
                authorized_runtime = float(record.get("authorized_runtime_s") or 0.0)
                policy_max_run = float(record.get("max_run_s") or 0.0)
                max_run = authorized_runtime if authorized_runtime > 0 else policy_max_run
                if started is not None and max_run > 0:
                    start_ts = _parse_time(started, "simulated_started_at")
                    if now > start_ts + timedelta(seconds=max_run):
                        runtime_exceeded_stop = True
                # Adverse source evidence while running fails the operation.
                ws_evidence = evidence.get("water_source") if isinstance(evidence, dict) else None
                legacy_evidence = evidence.get("water_level") if isinstance(evidence, dict) else None
                if isinstance(ws_evidence, dict):
                    identity_reason = _source_identity_mismatch(record.get("authorization"), ws_evidence)
                    if identity_reason is not None:
                        if not runtime_exceeded_stop:
                            source_fault_reason = f"source_fault_while_running: {identity_reason}"
                    elif not _source_is_ok(ws_evidence, now, policy_for_resource):
                        if not runtime_exceeded_stop:
                            source_fault_reason = f"source_fault_while_running: {_source_reason(ws_evidence, now, policy_for_resource)}"
                elif isinstance(legacy_evidence, dict) and not _legacy_level_ok(legacy_evidence, now, policy_for_resource):
                    if not runtime_exceeded_stop:
                        source_fault_reason = "source_fault_while_running: legacy water_level is not available"
            elif event_type == "confirm":
                if policy_for_resource is None:
                    raise PumpSimulationError(
                        "no policy exists for this resource; cannot confirm"
                    )
                confirm_deliverable, confirm_outcome = self._validate_confirm_evidence(
                    record, evidence, now, conn, policy_for_resource)
            elif event_type == "fail":
                if not isinstance(evidence, dict) or not isinstance(evidence.get("reason"), str) or not evidence["reason"].strip():
                    raise PumpSimulationError("fail requires an evidence object with a non-empty reason")
                fail_reason = evidence["reason"].strip()
                ws_evidence = evidence.get("water_source")
                if isinstance(ws_evidence, dict) and not _source_is_ok(ws_evidence, now, policy_for_resource):
                    fail_reason = f"source_fault_recorded: {fail_reason} ({_source_reason(ws_evidence, now, policy_for_resource)})"
            elif event_type == "cancel":
                cancel_reason = (evidence.get("reason").strip()
                                 if isinstance(evidence, dict) and isinstance(evidence.get("reason"), str) and evidence.get("reason").strip()
                                 else "cancelled")

            old_status = record["status"]
            new_version = int(record["version"]) + 1
            old_reservation = float(record.get("reservation_ml") or 0.0)

            if event_type == "stop" and runtime_exceeded_stop:
                new_status = "failed"
                delivered = float(record.get("delivered_ml") or 0.0)
                new_reservation = 0.0
                new_uncertain = old_reservation + float(record.get("uncertain_ml") or 0.0)
                reason = (
                    f"runtime_exceeded: execution stopped after the authorized "
                    f"runtime={float(record.get('authorized_runtime_s') or record.get('max_run_s') or 0.0):.1f}s"
                )
                outcome = "source_fault"
            elif event_type == "stop" and source_fault_reason:
                new_status = "failed"
                delivered = float(record.get("delivered_ml") or 0.0)
                new_reservation = 0.0
                new_uncertain = old_reservation + float(record.get("uncertain_ml") or 0.0)
                reason = source_fault_reason
                outcome = "source_fault"
            elif event_type == "confirm":
                if confirm_outcome == "confirmed":
                    new_status = "confirmed"
                    delivered = float(confirm_deliverable["delivered_ml"])
                    new_reservation = 0.0
                    new_uncertain = float(record.get("uncertain_ml") or 0.0)
                    reason = None
                    outcome = "confirmed"
                else:
                    new_status = "failed"
                    delivered = 0.0
                    new_reservation = 0.0
                    # Conservative: retain the largest plausible delivery (never
                    # underestimate a reported larger delivery).
                    reported = float(confirm_deliverable.get("delivered_ml") or 0.0)
                    new_uncertain = max(old_reservation, reported) + float(record.get("uncertain_ml") or 0.0)
                    reason = confirm_outcome
                    outcome = "flow_fault"
            elif event_type == "fail":
                new_status = "failed"
                new_reservation = 0.0
                delivered = float(record.get("delivered_ml") or 0.0)
                new_uncertain = old_reservation + float(record.get("uncertain_ml") or 0.0)
                reason = fail_reason
                outcome = "failed"
            elif event_type == "cancel":
                new_status = "cancelled"
                new_reservation = 0.0
                delivered = float(record.get("delivered_ml") or 0.0)
                new_uncertain = old_reservation + float(record.get("uncertain_ml") or 0.0)
                reason = cancel_reason
                outcome = "cancelled"
            else:
                new_status = STATUS_FROM_EVENT[event_type]
                new_reservation = float(record.get("reservation_ml") or 0.0)
                delivered = float(record.get("delivered_ml") or 0.0)
                new_uncertain = float(record.get("uncertain_ml") or 0.0)
                reason = None
                outcome = "applied"

            record = {
                **record,
                "status": new_status,
                "version": new_version,
                "reservation_ml": new_reservation,
                "delivered_ml": delivered,
                "uncertain_ml": new_uncertain,
                "updated_at": _utc_iso(now),
            }
            if event_type == "start":
                record["simulated_started_at"] = _utc_iso(now)
            self._persist(conn, record)

            # No auto-close here either: a cycle closes ONLY via fresh-evidence
            # Rule 4 completion conditions (see the create path), never via
            # terminal-state mutations tripping a budget.

            event_payload = {
                "event_type": event_type,
                "expected_version": int(record["version"]) - 1,
                "from_state": old_status,
                "to_state": new_status,
                "reason": reason,
                "evidence": evidence or {},
                "farm": record.get("farm"),
                "plot": record.get("plot"),
                "resource_key": record.get("resource_key"),
                "crop": record.get("crop"),
                "medium": record.get("medium"),
                "method": record.get("method"),
                "environment": record.get("environment"),
                "stage": record.get("stage"),
                "cycle_number": int(record.get("cycle_number", 1) or 1),
            }
            self._persist_event(conn, event_id, record["operation_id"], record["resource_key"],
                                event_type, int(record["version"]) - 1, _utc_iso(now), outcome,
                                event_payload, cycle_number=int(record.get("cycle_number", 1) or 1))

            return {**self._dict(record),
                    "event_recorded": {"duplicate": False, "outcome": outcome, "event_id": event_id}}

    # ---- start authorization ----------------------------------------------
    def _verify_persisted_authorization(self, record):
        """Re-validate the persisted authorization (simulation literals + match).

        Every lifecycle mutation re-verifies this, regardless of event type.
        Freshness is verified at start only."""
        auth = record.get("authorization") or {}
        if auth.get("simulation") is not True or auth.get("simulation_confirmed") is not True:
            raise PumpSimulationError(
                "operation carries no valid explicit software-only simulation authorization; "
                "mutations are refused"
            )
        if auth.get("crop") != record.get("crop") or auth.get("medium") != record.get("medium") or \
           auth.get("method") != record.get("method") or auth.get("environment") != record.get("environment") or \
           auth.get("resource_key") != record.get("resource_key"):
            raise PumpSimulationError(
                "operation record no longer matches its authorization snapshot; "
                "mutations are refused"
            )

    def _authorize_start(self, record, evidence, now, policy=None):
        """Re-validate the persisted authorization and fresh water-source evidence."""
        auth = record.get("authorization") or {}
        self._verify_persisted_authorization(record)
        authorized_at = _parse_time(auth.get("authorized_at") or record.get("created_at"), "authorized_at")
        age = (now - authorized_at).total_seconds()
        if age > AUTHORIZATION_FRESHNESS_S:
            raise PumpSimulationError(
                f"authorization is stale ({age:.0f}s old; freshness window {AUTHORIZATION_FRESHNESS_S}s); "
                "recompute the recommendation via the workflow before starting this operation"
            )
        if auth.get("crop") != record.get("crop") or auth.get("medium") != record.get("medium") or \
           auth.get("method") != record.get("method") or auth.get("environment") != record.get("environment") or \
           auth.get("resource_key") != record.get("resource_key"):
            raise PumpSimulationError(
                "operation record no longer matches its authorization snapshot; "
                "refusing to start an unauthorized operation"
            )
        # Fresh applicable water-source evidence required.
        if not isinstance(evidence, dict):
            raise PumpSimulationError("start requires evidence.water_source (or evidence.water_level)")
        ws_evidence = evidence.get("water_source")
        legacy_evidence = evidence.get("water_level")
        source_type = auth.get("source_type")
        if source_type == "legacy_water_level":
            if not isinstance(legacy_evidence, dict):
                raise PumpSimulationError("start requires evidence.water_level for this legacy-scope operation")
            if not _legacy_level_ok(legacy_evidence, now, policy):
                raise PumpSimulationError(
                    "start is blocked: fresh legacy water_level evidence is not available or is not ok"
                )
            return
        if not isinstance(ws_evidence, dict):
            raise PumpSimulationError("start requires evidence.water_source for this operation")
        identity_reason = _source_identity_mismatch(auth, ws_evidence)
        if identity_reason is not None:
            raise PumpSimulationError(f"start is blocked: {identity_reason}")
        ws = resolve_water_source(
            ws_evidence, now=now,
            tank_max_age_s=float((policy or {}).get("tank_max_age_s", DEFAULT_TANK_MAX_AGE_S)),
            low_tank_pct=float((policy or {}).get("low_tank_pct", DEFAULT_LOW_TANK_PCT)),
        )
        if not ws.get("ok"):
            raise PumpSimulationError(f"start is blocked: water source is not available: {ws.get('reason')}")

    # ---- confirm ----------------------------------------------------------
    def _authorized_dose_from_snapshot(self, record):
        """Immutable, operation-specific authorized dose from the persisted
        authorization snapshot.

        Fail-closed: a missing or malformed authorization is never treated as
        unlimited or as zero. The persisted authorization is checked for
        internal consistency with the recorded reservation — any mismatch
        means the record was tampered with or is stale, so mutation is refused.
        """
        auth = record.get("authorization")
        if not isinstance(auth, dict):
            raise PumpSimulationError(
                "confirm requires a persisted authorization snapshot; "
                "missing authorization fails closed"
            )
        snap = auth.get("decision_snapshot")
        if not isinstance(snap, dict):
            raise PumpSimulationError(
                "confirm requires a persisted decision_snapshot in the authorization; "
                "missing authorization fails closed"
            )
        authorized = snap.get("authorized_dose_ml")
        if isinstance(authorized, bool) or not isinstance(authorized, (int, float)):
            raise PumpSimulationError(
                "persisted authorization decision_snapshot.authorized_dose_ml is missing or malformed; "
                "failing closed"
            )
        try:
            authorized = float(authorized)
        except OverflowError as exc:
            raise PumpSimulationError(
                "persisted authorization decision_snapshot.authorized_dose_ml is not representable; failing closed"
            ) from exc
        if not math.isfinite(authorized) or authorized <= 0:
            raise PumpSimulationError(
                "persisted authorization decision_snapshot.authorized_dose_ml must be a "
                "finite positive number; failing closed"
            )
        reservation = record.get("reservation_ml")
        if reservation is None:
            raise PumpSimulationError(
                "persisted reservation_ml is missing; failing closed"
            )
        if isinstance(reservation, bool):
            raise PumpSimulationError(
                "persisted reservation_ml is malformed; failing closed"
            )
        try:
            reservation = float(reservation)
        except (TypeError, ValueError, OverflowError):
            raise PumpSimulationError(
                "persisted reservation_ml is malformed; failing closed"
            )
        if not math.isfinite(reservation) or reservation <= 0:
            raise PumpSimulationError(
                "persisted reservation_ml is malformed; failing closed"
            )
        # Authorization/reservation consistency: the immutable authorized dose
        # is fixed at creation together with the recorded reservation. Any
        # mismatch (beyond negligible floating-point noise) means the record
        # is stale or tampered — fail closed rather than trusting the cap.
        if abs(authorized - reservation) > 1e-6:
            raise PumpSimulationError(
                f"persisted authorization (authorized_dose_ml={authorized:.1f}ml) is inconsistent "
                f"with the recorded reservation (reservation_ml={reservation:.1f}ml); failing closed"
            )
        return authorized

    def _authorized_runtime_from_snapshot(self, record):
        """Validate immutable runtime authority against its creation snapshot."""
        auth = record.get("authorization")
        snap = auth.get("decision_snapshot") if isinstance(auth, dict) else None
        if not isinstance(snap, dict):
            raise PumpSimulationError(
                "confirm requires a persisted decision_snapshot for authorized runtime; failing closed"
            )
        stored_runtime = record.get("authorized_runtime_s")
        snapshot_runtime = snap.get("estimated_run_s")
        try:
            runtime = (float(stored_runtime)
                       if not isinstance(stored_runtime, bool) and isinstance(stored_runtime, (int, float))
                       else None)
            authorized = (float(snapshot_runtime)
                          if not isinstance(snapshot_runtime, bool) and isinstance(snapshot_runtime, (int, float))
                          else None)
        except OverflowError as exc:
            raise PumpSimulationError(
                "persisted authorized runtime is not representable; failing closed"
            ) from exc
        if (runtime is None or authorized is None or not math.isfinite(runtime) or
                not math.isfinite(authorized) or runtime <= 0 or authorized <= 0 or
                runtime != stored_runtime or authorized != snapshot_runtime):
            raise PumpSimulationError(
                "persisted authorized runtime is missing, malformed, or non-finite; failing closed"
            )
        if runtime != authorized:
            raise PumpSimulationError(
                "persisted authorized runtime is inconsistent with the immutable authorization snapshot; failing closed"
            )
        return runtime

    def _validate_confirm_evidence(self, record, evidence, now, conn, policy):
        if not isinstance(evidence, dict):
            raise PumpSimulationError("confirm requires an evidence object")
        # P0-1: the immutable, op-specific authorized volume comes from the
        # persisted authorization snapshot (never caller-supplied, never
        # widened by tolerance). Missing/malformed authorization fails closed.
        authorized_dose_ml = self._authorized_dose_from_snapshot(record)
        delivered = evidence.get("delivered_ml")
        try:
            valid_delivered = (not isinstance(delivered, bool) and isinstance(delivered, (int, float))
                               and math.isfinite(float(delivered)) and float(delivered) > 0)
        except OverflowError:
            valid_delivered = False
        if not valid_delivered:
            raise PumpSimulationError("confirm evidence delivered_ml must be a finite positive number")
        original_delivered = Fraction(delivered)
        delivered = float(delivered)
        flow = evidence.get("flow_ml_per_min")
        try:
            converted_flow = float(flow) if not isinstance(flow, bool) and isinstance(flow, (int, float)) else None
        except OverflowError:
            converted_flow = None
        if (converted_flow is None or not math.isfinite(converted_flow) or
                converted_flow <= 0 or converted_flow != flow):
            raise PumpSimulationError("confirm evidence flow_ml_per_min must be a finite positive number exactly representable as a float")
        flow = converted_flow

        quality = evidence.get("quality")
        if not isinstance(quality, str) or quality.strip().lower() != "ok":
            raise PumpSimulationError("confirm evidence quality is required and must be explicitly 'ok'")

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
                "feedback must come after the stop event"
            )
        if ts > now + timedelta(seconds=CONFIRM_FUTURE_GRACE_S):
            raise PumpSimulationError("confirm evidence timestamp is in the future")

        provenance = evidence.get("calibration_provenance")
        if not isinstance(provenance, str) or not provenance.strip():
            raise PumpSimulationError(
                "confirm evidence requires calibration_provenance (e.g. 'synthetic_fixture' or 'unverified'); "
                "no fabricated calibration is allowed"
            )
        provenance = provenance.strip().lower()
        if provenance == "synthetic_fixture" and evidence.get("synthetic") is not True:
            raise PumpSimulationError("synthetic_fixture calibration requires evidence.synthetic to be true")
        if provenance not in ("synthetic_fixture", "unverified"):
            raise PumpSimulationError(
                "calibration_provenance must be 'synthetic_fixture' or 'unverified'; "
                "verified physical calibration is out of scope for the simulation"
            )
        if "tolerance_pct" in evidence:
            # Tolerance is server-governed; caller-supplied tolerance is rejected.
            raise PumpSimulationError(
                "confirm evidence tolerance_pct is not accepted; tolerance is server-governed by the policy"
            )

        # Execution-duration evidence: a recorded start and stop must exist.
        events = self._events(conn, record["operation_id"])
        started = _parse_time(record.get("simulated_started_at"), "simulated_started_at") if record.get("simulated_started_at") else None
        stops = [_parse_time(ev["timestamp_utc"], "stop") for ev in events if ev["event_type"] == "stop"]
        last_stop = stops[-1] if stops else None
        if started is None or last_stop is None:
            raise PumpSimulationError("confirm requires a recorded simulated start and stop event")
        computed_duration = (last_stop - started).total_seconds()
        if computed_duration <= 0:
            raise PumpSimulationError("confirm requires a non-zero execution duration")
        reported_duration = evidence.get("execution_duration_s")
        if reported_duration is not None:
            try:
                reported_duration_value = (
                    float(reported_duration)
                    if not isinstance(reported_duration, bool) and isinstance(reported_duration, (int, float))
                    else None
                )
            except OverflowError:
                reported_duration_value = None
            if (reported_duration_value is None or not math.isfinite(reported_duration_value) or
                    reported_duration_value < 0):
                raise PumpSimulationError("execution_duration_s must be a finite non-negative number when provided")
            if abs(reported_duration_value - computed_duration) > computed_duration * 0.10:
                raise PumpSimulationError(
                    f"reported execution_duration_s={reported_duration_value:.1f}s is inconsistent with the recorded "
                    f"operation duration ({computed_duration:.1f}s)"
                )
        # Op-specific authorized runtime (fixed at creation, never widened):
        # a recorded duration beyond it is a consistency fault. The recorded
        # runtime is bounded by the same deadline as the stop/lazy
        # reconciliation paths. No temporal-resolution tolerance extends the
        # immutable authorized runtime.
        authorized_runtime = self._authorized_runtime_from_snapshot(record)
        if computed_duration > authorized_runtime:
            return {"delivered_ml": delivered, "flow_ml_per_min": flow}, (
                f"flow_fault: recorded execution duration {computed_duration:.1f}s exceeds the "
                f"operation-specific authorized runtime {authorized_runtime:.1f}s"
            )

        # Hard caps: delivery must not exceed remaining daily/cycle limits
        # (current-cycle budget — never a lifetime total that conflates
        # closed and open cycles).
        tz = self._timezone(record.get("farm"))
        key = record.get("resource_key")
        usage = self._usage_today_and_lifetime(conn, key, now, tz, exact_authorization=True)
        this_op_reserved_today = float(record.get("reservation_ml") or 0.0) if record["status"] in NON_TERMINAL_STATES else 0.0
        others_daily = usage["daily_used_ml"] - this_op_reserved_today
        this_op_reserved_current_cycle = float(record.get("reservation_ml") or 0.0) if record["status"] in NON_TERMINAL_STATES else 0.0
        others_current_cycle = float(usage["current_cycle_usage_ml"]) - this_op_reserved_current_cycle
        current_cycle = self._current_cycle(conn, key)
        current_cycle_budget = (
            float(current_cycle["budget_ml"])
            if current_cycle is not None
            else float(policy["max_cycle_ml"])
        )

        reservation = float(record.get("reservation_ml") or 0.0)
        if reservation <= 0:
            raise PumpSimulationError("no reservation remains for this operation")

        # P0-1: hard cap from the persisted immutable authorization snapshot.
        # Tolerance never widens it — an excessive delivery is an explicit fault
        # (excessive volume is preserved in the audit event, never clipped into
        # success). No caller-supplied value may substitute for this bound.
        if original_delivered > Fraction(authorized_dose_ml):
            return {"delivered_ml": self._decision_usage_ceiling(original_delivered), "flow_ml_per_min": flow}, (
                f"hard_cap_fault: delivered_ml={delivered:.1f} exceeds the immutable authorized dose "
                f"{authorized_dose_ml:.1f}ml"
            )
        # A successful confirmation must not persist a different delivery
        # from the original supported int/float evidence. A failed event keeps
        # that raw evidence and conservatively accounts for its ceiling.
        if Fraction(delivered) != original_delivered:
            return {"delivered_ml": self._decision_usage_ceiling(original_delivered), "flow_ml_per_min": flow}, (
                "insufficient_evidence: delivered volume cannot be represented exactly"
            )

        tolerance = float(policy["tolerance_pct"])
        lower = reservation * (1 - tolerance / 100)
        upper = reservation * (1 + tolerance / 100)
        if delivered < lower or delivered > upper:
            return {"delivered_ml": delivered, "flow_ml_per_min": flow}, (
                "flow_fault: under-delivery" if delivered < lower
                else "flow_fault: over-delivery"
            )

        remaining_daily_after = float(policy["max_daily_ml"]) - others_daily
        remaining_cycle_after = current_cycle_budget - others_current_cycle
        exact_others_daily = usage["_exact_daily_used"] - Fraction(this_op_reserved_today)
        exact_others_cycle = usage["_exact_cycle_used"] - Fraction(this_op_reserved_current_cycle)
        if (Fraction(delivered) + exact_others_daily > Fraction(policy["max_daily_ml"]) or
                Fraction(delivered) + exact_others_cycle > Fraction(current_cycle_budget)):
            return {"delivered_ml": delivered, "flow_ml_per_min": flow}, (
                "hard_cap_fault: delivered_ml="
                f"{delivered:.1f} exceeds the remaining daily/cycle hard limit "
                f"(remaining daily={remaining_daily_after:.1f}ml, remaining cycle={remaining_cycle_after:.1f}ml)"
            )

        # Consistency of the reported simulated rate with the recorded duration.
        # ALWAYS applied — the short-duration bypass is removed. Below the
        # declared temporal-resolution floor (MIN_OBSERVABLE_DURATION_S) a
        # wall-clock duration cannot meaningfully compare a reported rate against
        # an implied volume, so the explicit outcome is insufficient evidence —
        # never a confirmation merely because the duration is short.
        expected_volume = flow * computed_duration / 60.0
        if not math.isfinite(expected_volume) or expected_volume <= 0:
            # Insufficient measurement resolution / degenerate calculation:
            # fail closed, never confirm on a degenerate comparison.
            return {"delivered_ml": delivered, "flow_ml_per_min": flow}, (
                f"insufficient_evidence: degenerate measurement (recorded duration {computed_duration:.1f}s, "
                f"reported flow {flow:.1f} ml/min); rate/volume cannot be validated"
            )
        if computed_duration < MIN_OBSERVABLE_DURATION_S:
            return {"delivered_ml": delivered, "flow_ml_per_min": flow}, (
                f"insufficient_evidence: recorded execution duration {computed_duration:.1f}s is below the "
                f"declared temporal-resolution floor ({MIN_OBSERVABLE_DURATION_S:.1f}s); rate/volume cannot be "
                f"meaningfully validated"
            )
        consistency_gap = abs(delivered - expected_volume) / max(expected_volume, 1e-9)
        if consistency_gap > tolerance / 100 + 0.05:
            return {"delivered_ml": delivered, "flow_ml_per_min": flow}, (
                f"flow_fault: reported rate {flow:.1f} ml/min over {computed_duration:.1f}s implies "
                f"{expected_volume:.1f} ml, inconsistent with delivered {delivered:.1f} ml"
            )

        return {
            "delivered_ml": delivered,
            "flow_ml_per_min": flow,
            "calibration_provenance": provenance,
            "synthetic": bool(evidence.get("synthetic")),
            "tolerance_pct": tolerance,
            "execution_duration_s": computed_duration,
            "note": f"within server-governed tolerance ({tolerance:.1f}%) of reservation {reservation:.1f}ml",
        }, "confirmed"

    # ---- get / list / accounting ------------------------------------------
    def get(self, operation_id, *, now=None):
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise PumpSimulationError("operation_id is required")
        now = self._now(now)
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            record = self._row(conn, operation_id)
            if record is None:
                raise PumpSimulationError(f"unknown operation {operation_id!r}")
            record = self._reconcile_one(conn, record, now)
            out = self._dict(record)
            out["events"] = self._events(conn, operation_id)
            return out

    def list_operations(self, resource_key=None, *, status=None, now=None,
                        resource_keys=None, scope_constraints=None):
        """List operations, optionally constrained to an authorized key population.

        ``resource_keys`` constrains the **query** to the scopes the caller is
        authorized for (GC-S07 §4A), so another tenant's rows are never fetched
        and then filtered in the response. ``None`` keeps the unrestricted
        service behaviour for internal/administrative callers.
        """
        now = self._now(now)
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if scope_constraints is not None and resource_key is None:
                # canonical stored identity: (farm, plot) columns, never a string
                # prefix of the encoded resource key. A farm-wide membership is a
                # farm constraint, so every plot of that farm is selected
                # (GC-S08 §5: the S07 exact-key form under-selected).
                clauses, params = [], []
                for farm, plot in scope_constraints:
                    if farm in (None, ""):
                        continue
                    if plot in (None, ""):
                        clauses.append("farm = ?")
                        params.append(farm)
                    else:
                        clauses.append("(farm = ? AND plot = ?)")
                        params.extend([farm, plot])
                if not clauses:
                    return []
                rows = [json.loads(r["payload"]) for r in conn.execute(
                    "SELECT payload FROM pump_simulation_operations WHERE "
                    + " OR ".join(clauses) + " ORDER BY created_at DESC",
                    params).fetchall()]
                out = []
                for record in rows:
                    record = self._reconcile_one(conn, record, now)
                    if status is not None:
                        if status == "non_terminal" and record["status"] in TERMINAL_STATES:
                            continue
                        if status != "non_terminal" and record["status"] != status:
                            continue
                    out.append(self._dict(record))
                return out
            if resource_keys is not None and resource_key is None:
                allowed = sorted({key for key in resource_keys})
                if not allowed:
                    return []
                marks = ",".join("?" for _ in allowed)
                rows = [json.loads(r["payload"]) for r in conn.execute(
                    "SELECT payload FROM pump_simulation_operations "
                    f"WHERE resource_key IN ({marks}) ORDER BY created_at DESC",
                    allowed).fetchall()]
                out = []
                for record in rows:
                    record = self._reconcile_one(conn, record, now)
                    if status is not None:
                        if status == "non_terminal" and record["status"] in TERMINAL_STATES:
                            continue
                        if status != "non_terminal" and record["status"] != status:
                            continue
                    out.append(self._dict(record))
                return out
            if resource_key is not None:
                self._reconcile_resource(conn, resource_key, now)
                rows = self._row_for_resource(conn, resource_key)
            else:
                rows = [json.loads(r["payload"]) for r in conn.execute(
                    "SELECT payload FROM pump_simulation_operations ORDER BY created_at DESC").fetchall()]
                for record in rows:
                    record = self._reconcile_one(conn, record, now)
                rows = [json.loads(r["payload"]) for r in conn.execute(
                    "SELECT payload FROM pump_simulation_operations ORDER BY created_at DESC").fetchall()]
            out = []
            for record in rows:
                if status is not None:
                    if status == "non_terminal" and record["status"] in TERMINAL_STATES:
                        continue
                    if status != "non_terminal" and record["status"] != status:
                        continue
                out.append(self._dict(record))
            return out

    def accounting_for_resource(self, resource_key, *, now=None):
        now = self._now(now)
        tz = self._timezone(_resource_farm(resource_key))
        with self.store._lock, self.store._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._reconcile_resource(conn, resource_key, now)
            usage = self._usage_today_and_lifetime(conn, resource_key, now, tz)
            counts = self._row_for_resource(conn, resource_key)
            current = self._current_cycle(conn, resource_key)
            return {
                "resource_key": resource_key,
                "resource_scope": _resource_scope(resource_key),
                "today": usage["today"],
                "reserved_today_ml": usage["reserved_today_ml"],
                "delivered_today_ml": usage["delivered_today_ml"],
                "uncertain_today_ml": usage["uncertain_today_ml"],
                "reserved_lifetime_ml": usage["reserved_lifetime_ml"],
                "delivered_lifetime_ml": usage["delivered_lifetime_ml"],
                "uncertain_lifetime_ml": usage["uncertain_lifetime_ml"],
                "intended_reserved_ml": usage["reserved_today_ml"],
                "delivered_ml": usage["delivered_lifetime_ml"],
                "uncertain_ml": usage["uncertain_lifetime_ml"],
                "daily_used_ml": usage["daily_used_ml"],
                "current_cycle_number": usage["current_cycle_number"],
                "current_cycle_status": usage["current_cycle_status"],
                "current_cycle_budget_ml": usage["current_cycle_budget_ml"],
                "current_cycle_usage_ml": usage["current_cycle_usage_ml"],
                "current_cycle_remaining_ml": (
                    max(0.0, float(usage["current_cycle_budget_ml"]) - float(usage["current_cycle_usage_ml"]))
                    if usage["current_cycle_budget_ml"] is not None else None
                ),
                "current_cycle_reserved_ml": usage["current_cycle_reserved_ml"],
                "current_cycle_delivered_ml": usage["current_cycle_delivered_ml"],
                "current_cycle_uncertain_ml": usage["current_cycle_uncertain_ml"],
                "current_cycle": ({
                    "cycle_number": int(current["cycle_number"]),
                    "status": current["status"],
                    "budget_ml": float(current["budget_ml"]),
                    "wait_s": float(current.get("wait_s", 0.0)),
                    "opened_at": current.get("opened_at"),
                    "closed_at": current.get("closed_at"),
                    "completion_reason": current.get("completion_reason"),
                    "unresolved_uncertainty_ml": float(current.get("unresolved_uncertainty_ml") or 0.0),
                    "notes": current.get("notes"),
                } if current is not None else None),
                "current_cycle_quantities_ml": usage["current_cycle_usage_ml"],
                "lifetime_quantities_ml": usage["lifetime_used_ml"],
                "lifetime_reserved_ml": usage["lifetime_reserved_ml"],
                "lifetime_delivered_ml": usage["lifetime_delivered_ml"],
                "lifetime_uncertain_ml": usage["lifetime_uncertain_ml"],
                "cycle_quantities_ml": usage["current_cycle_usage_ml"],
                "lifetime_total_ml": usage["lifetime_used_ml"],
                "cycle_note": (
                    "Current-cycle quantities are scoped to the active persisted cycle; "
                    "lifetime quantities sum all cycles. Neither is conflated with "
                    "uncertainty (fail/fail-confirm/timeout) amounts."
                ),
                "non_terminal_operations": sum(1 for r in counts if r["status"] in NON_TERMINAL_STATES),
                "terminal_operations": sum(1 for r in counts if r["status"] in TERMINAL_STATES),
                "timezone_name": getattr(tz, "key", str(tz)),
                "state_basis": "simulation_ledger",
            }
