"""M3-E — Versioned vent simulation contract foundation (CP-01).

This module is FOUNDATION ONLY. It defines the stable simulated vent resource
identity, the explicit field set and the versioned policy validation rules for
the software-only greenhouse vent controller.

It does NOT implement control logic, lifecycle persistence, movement, ack,
results, manual override or hazard handling — those belong to CP-02/03/04.

Contract boundaries (do not widen in this milestone):
- Simulation is software-only. ``simulation`` and ``simulation_confirmed`` are
  literal booleans and both must be ``True`` for any simulated-op action;
  they are explicit double opt-in, never strings/ints.
- ``control_enabled`` is ALWAYS ``False`` with this contract and every M3-E
  output: hardware interfaces remain disabled. M3-E never enables automatic
  physical control.
- Logical states are open/closed/unknown. A requested open/closed state is NOT
  a measured window position; no physical calibration is inferred.
- Resource identity is stable farm/plot scope ONLY. Crop/stage/environment/
  device labels are descriptive metadata and never part of identity.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any


VENT_SIMULATION_POLICY_VERSION = "1.0.0"

VENT_DESIRED_STATES = ("open", "closed")
VENTED_REPORTED_STATES = ("open", "closed", "unknown")
VENT_COMMAND_STATUSES = (
    "not_requested",
    "proposed",
    "blocked",
    "awaiting_ack",
    "acknowledged",
    "moving",
    "result_pending",
    "confirmed",
    "expired",
    "failed",
    "cancelled",
)
VENT_REPORTED_QUALITY = ("ok", "uncertain", "unknown")

# Server-defined logical vent identity inside a plot. One intended actuator
# (owner inventory HW-623 SG90 micro servo motor). Logical names only; no
# physical register/channel/position feedback is implied.
VENT_ID = "vent"

# Stable simulation-resource identity prefix for vent simulation.
VENT_RESOURCE_KEY_PREFIX = "vent_v1:"

# Explicit field set required when a simulation authorization or command is
# projected. Controllers/simulators must report every one of these fields.
VENT_SIMULATION_FIELDS = (
    "desired_state",
    "simulated_reported_state",
    "reported_state_quality",
    "simulated_command_status",
    "last_simulated_transition_at",
    "active_command_identity",
    "control_enabled",
    "simulation",
    "simulation_confirmed",
)

# Units (explicit; the simulation never infers units).
VENT_SIMULATION_UNITS = {
    "deadline_s": "seconds",
    "dwell_s": "seconds",
    "interval_s": "seconds",
    "temperature_c": "celsius",
    "hysteresis_c": "celsius",
}

_UTC = timezone.utc


class VentContractError(Exception):
    """Raised on any vent contract validation failure."""


def _norm_scope_part(value, name):
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise VentContractError(f"{name} must be a non-empty string when provided")
    return value.strip().lower()


def vent_resource_key(farm=None, plot=None):
    """Collision-safe, stable vent-resource identity for a farm/plot scope.

    Farm/plot ONLY — never crop/stage/environment/device labels, never
    delimiter-joined identity. Structured (JSON-encoded) to avoid delimiter
    collisions. Mirrors the M3-D irrigation resource convention.
    """
    farm_n = _norm_scope_part(farm, "farm")
    plot_n = _norm_scope_part(plot, "plot")
    if farm_n is None and plot_n is None:
        # Legacy unscoped vent resource — same posture as irrigation: scope
        # is descriptive isolation, not an authentication boundary.
        return VENT_RESOURCE_KEY_PREFIX + json.dumps([None, None], ensure_ascii=False, separators=(",", ":"))
    return VENT_RESOURCE_KEY_PREFIX + json.dumps([farm_n, plot_n], ensure_ascii=False, separators=(",", ":"))


def scope_of(resource_key):
    try:
        parts = json.loads(str(resource_key).removeprefix(VENT_RESOURCE_KEY_PREFIX))
        if isinstance(parts, list):
            return {"farm": parts[0] if len(parts) > 0 else None,
                    "plot": parts[1] if len(parts) > 1 else None}
    except Exception:
        pass
    return {"farm": None, "plot": None}


def canonical_timestamp(value, name, *, allow_future=True):
    """Parse an ISO-8601 timestamp; reject naive datetimes and non-datetimes.

    A timestamp is required evidence, not a hint. Naive datetimes are never
    accepted (no offset can be trusted). Future timestamps are allowed only
    when explicitly requested — callers (e.g. request vs. authoritative
    now) decide whether the clock is authoritative.
    """
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise VentContractError(f"{name} must be an ISO-8601 datetime") from exc
    else:
        raise VentContractError(f"{name} must be an ISO-8601 datetime")
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise VentContractError(f"{name} must include a timezone offset")
    if not allow_future:
        from datetime import timezone as _tz
        now = datetime.now(_tz.utc)
        if dt.astimezone(_tz.utc) > now:
            raise VentContractError(f"{name} is in the future")
    return dt


def _finite_number(value, name, *, allow_zero=False):
    import math
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VentContractError(f"{name} must be a finite number")
    try:
        v = float(value)
    except (TypeError, ValueError) as exc:
        raise VentContractError(f"{name} must be a finite number") from exc
    if not math.isfinite(v):
        raise VentContractError(f"{name} must be finite")
    if v < 0 or (v == 0 and not allow_zero):
        raise VentContractError(f"{name} must be positive")
    return v


def validate_desired_state(value, *, field="desired_state"):
    if not isinstance(value, str) or value not in VENT_DESIRED_STATES:
        raise VentContractError(f"{field} must be one of {VENT_DESIRED_STATES}")
    return value


def validate_reported_state(value, *, field="simulated_reported_state"):
    if not isinstance(value, str) or value not in VENTED_REPORTED_STATES:
        raise VentContractError(f"{field} must be one of {VENTED_REPORTED_STATES}")
    return value


def validate_reported_quality(value, *, field="reported_state_quality"):
    if not isinstance(value, str) or value not in VENT_REPORTED_QUALITY:
        raise VentContractError(f"{field} must be one of {VENT_REPORTED_QUALITY}")
    return value


def validate_command_status(value, *, field="simulated_command_status"):
    if not isinstance(value, str) or value not in VENT_COMMAND_STATUSES:
        raise VentContractError(f"{field} must be one of {VENT_COMMAND_STATUSES}")
    return value


def validate_double_opt_in(value, *, field="simulation_confirmed"):
    """Strict boolean: strings/ints are never accepted."""
    if value is not True:
        raise VentContractError(f"{field} must be literal boolean true")
    return True


def validate_control_enabled(value, *, field="control_enabled"):
    if value is not False:
        raise VentContractError(f"{field} must remain literal boolean false")
    return False


def validate_timestamp(value, field, *, allow_future=True):
    return canonical_timestamp(value, field, allow_future=allow_future)


def validate_policy(policy, *, field="policy"):
    """Validate a versioned vent-simulation policy (finite numbers, strict
    booleans, supported states, units, scope)."""
    if not isinstance(policy, dict):
        raise VentContractError(f"{field} must be an object")
    version = policy.get("version")
    if not isinstance(version, str) or version != VENT_SIMULATION_POLICY_VERSION:
        raise VentContractError(f"{field}.version must equal {VENT_SIMULATION_POLICY_VERSION!r}")
    if policy.get("control_enabled") is not False:
        raise VentContractError(f"{field}.control_enabled must remain literal boolean false")
    if policy.get("simulation") is not True:
        raise VentContractError(f"{field}.simulation must be literal boolean true")
    if policy.get("simulation_confirmed") is not True:
        raise VentContractError(f"{field}.simulation_confirmed must be literal boolean true")
    for key in ("acknowledgment_deadline_s", "movement_deadline_s", "result_deadline_s",
                "min_open_dwell_s", "min_closed_dwell_s", "min_transition_interval_s",
                "anti_chatter_interval_s"):
        if key in policy:
            v = policy[key]
            # Deadlines must be strictly positive; dwell/interval may be zero.
            allow_zero = key in ("min_open_dwell_s", "min_closed_dwell_s",
                                 "min_transition_interval_s", "anti_chatter_interval_s")
            _finite_number(v, f"{field}.{key}", allow_zero=allow_zero)
    for key in ("hysteresis_band_c", "open_temperature_c", "close_temperature_c"):
        if key in policy:
            _finite_number(policy[key], f"{field}.{key}", allow_zero=True)
    if policy.get("states_supported") not in (None, ["open", "closed"]):
        raise VentContractError(f"{field}.states_supported must be ['open', 'closed']")
    if policy.get("status_allowed") not in (None, True):
        raise VentContractError(f"{field}.status_allowed must be literal boolean true or absent")
    for key, value in policy.items():
        if isinstance(value, dict) or isinstance(value, list):
            raise VentContractError(f"{field}.{key}: nested structures are not permitted")
    return {
        "version": version,
        "acknowledgment_deadline_s": policy.get("acknowledgment_deadline_s"),
        "movement_deadline_s": policy.get("movement_deadline_s"),
        "result_deadline_s": policy.get("result_deadline_s"),
        "min_open_dwell_s": policy.get("min_open_dwell_s"),
        "min_closed_dwell_s": policy.get("min_closed_dwell_s"),
        "min_transition_interval_s": policy.get("min_transition_interval_s"),
        "anti_chatter_interval_s": policy.get("anti_chatter_interval_s"),
        "hysteresis_band_c": policy.get("hysteresis_band_c"),
        "open_temperature_c": policy.get("open_temperature_c"),
        "close_temperature_c": policy.get("close_temperature_c"),
        "states_supported": policy.get("states_supported", ["open", "closed"]),
        "control_enabled": False,
        "simulation": True,
        "simulation_confirmed": True,
        "provisional": True,
    }


def validate_scope(farm=None, plot=None):
    farm_n = _norm_scope_part(farm, "farm")
    plot_n = _norm_scope_part(plot, "plot")
    return {"farm": farm_n, "plot": plot_n}
