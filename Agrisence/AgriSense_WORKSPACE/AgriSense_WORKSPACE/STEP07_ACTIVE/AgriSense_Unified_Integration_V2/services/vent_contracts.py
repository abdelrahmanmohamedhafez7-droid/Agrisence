"""M3-E — Versioned vent simulation contract foundation (CP-01/CP-02).

This module defines the stable simulated vent resource identity, the explicit
field set, the versioned provisional policy validation rules and the
complete effective policy for the software-only greenhouse vent controller.

It does NOT implement control logic (CP-02), lifecycle persistence (CP-03),
movement, ack, results, manual override or hazard handling — those belong to
the later checkpoints.

Contract boundaries (do not widen in this milestone):
- Simulation is software-only. ``simulation`` and ``simulation_confirmed`` are
  literal booleans and both must be ``True`` for any simulated-op action;
  they are explicit double opt-in, never strings/ints.
- ``control_enabled`` is ALWAYS ``False`` with this contract: hardware
  interfaces remain disabled. M3-E never enables automatic physical control.
- Logical states are open/closed/unknown. A requested open/closed state is NOT
  a measured window position; no physical calibration is inferred.
- Resource identity is stable farm/plot scope ONLY. Crop/stage/environment/
  device labels never affect identity; they are validated for eligibility and
  applicability and used for decisions.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone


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

# Dual-window identities (CP03C-B, owner decision D1): one shared greenhouse
# demand with two INDEPENDENT physical windows. Window identity is an
# explicit, canonical dimension of the resource key — never inferred, never
# silently defaulted. "legacy" is the explicit pre-dual-window lane (it maps
# to the original window-less resource key, so migrated records keep their
# exact historical identity).
VENT_WINDOW_IDS = ("a", "b")
VENT_LEGACY_WINDOW = "legacy"
VENT_WINDOWS = ("a", "b", "legacy")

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


class VentContractError(Exception):
    """Raised on any vent contract validation failure."""


def _norm_scope_part(value, name):
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise VentContractError(f"{name} must be a non-empty string when provided")
    return value.strip().lower()


def validate_window(window):
    """Canonical window identity: None (legacy lane), 'a', 'b' or 'legacy'.

    Strict: unknown, empty or non-string values are rejected — window
    identity is never silently defaulted, because a wrong window would
    authorize movement of the wrong physical actuator.
    """
    if window is None:
        return None
    if not isinstance(window, str):
        raise VentContractError("window must be a string when provided")
    canonical = window.strip().lower()
    if not canonical:
        raise VentContractError("window must be a non-empty string when provided")
    if canonical not in VENT_WINDOWS:
        raise VentContractError(
            f"window must be one of {'|'.join(VENT_WINDOWS)} when provided"
        )
    return canonical


def vent_resource_key(farm=None, plot=None, window=None):
    """Collision-safe, stable vent-resource identity for a farm/plot scope.

    Farm/plot ONLY — never crop/stage/environment/device labels, never
    delimiter-joined identity. Structured (JSON-encoded) to avoid delimiter
    collisions. Mirrors the M3-D irrigation resource convention.

    Dual-window extension (CP03C-B): an explicit ``window`` appends a THIRD
    JSON element ('a'/'b'), so windowed and legacy identities can never
    collide (different array lengths). ``window=None`` and ``window='legacy'``
    both denote the ORIGINAL window-less identity — migrated records keep
    their exact historical key, and the legacy lane never claims a physical
    window.
    """
    farm_n = _norm_scope_part(farm, "farm")
    plot_n = _norm_scope_part(plot, "plot")
    window_n = validate_window(window)
    parts: list = [farm_n, plot_n]
    if window_n is not None and window_n != VENT_LEGACY_WINDOW:
        parts.append(window_n)
    return VENT_RESOURCE_KEY_PREFIX + json.dumps(parts, ensure_ascii=False, separators=(",", ":"))


def scope_of(resource_key):
    """Parse and validate a vent resource key.

    Strict: a malformed resource identity raises VentContractError rather
    than silently becoming the legacy unscoped resource. The genuinely valid
    legacy unscoped key ([null, null]) returns {"farm": None, "plot": None}.
    """
    if not isinstance(resource_key, str):
        raise VentContractError("resource_key must be a string")
    if not resource_key.startswith(VENT_RESOURCE_KEY_PREFIX):
        raise VentContractError("resource_key has an unknown prefix")
    payload = resource_key[len(VENT_RESOURCE_KEY_PREFIX):]
    try:
        parts = json.loads(payload)
    except Exception as exc:
        raise VentContractError("resource_key is not valid JSON") from exc
    if not isinstance(parts, list) or len(parts) not in (2, 3):
        raise VentContractError(
            "resource_key payload must be a [farm, plot] or [farm, plot, window] JSON array"
        )
    if len(parts) == 3:
        farm, plot, window = parts
        # Windowed identities carry an explicit physical window; the legacy
        # lane is always the 2-element key, so 'legacy' here is malformed.
        if not isinstance(window, str) or window not in VENT_WINDOW_IDS:
            raise VentContractError(
                f"resource_key window must be one of {'|'.join(VENT_WINDOW_IDS)}"
            )
    else:
        farm, plot = parts
        window = None
    for label, value in (("farm", farm), ("plot", plot)):
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise VentContractError(f"resource_key {label} must be a non-empty string or null")
    if farm is not None and farm != farm.lower().strip():
        raise VentContractError("resource_key farm is not canonical")
    if plot is not None and plot != plot.lower().strip():
        raise VentContractError("resource_key plot is not canonical")
    scope = {"farm": farm, "plot": plot}
    if window is not None:
        # Windowed identities expose their window; legacy (2-element) keys
        # keep the exact historical {farm, plot} shape.
        scope["window"] = window
    return scope


def _finite_number(value, name, *, allow_zero=False, absolute=False):
    """A finite number. Absolute temperatures are any finite value; durations,
    intervals and hysteresis widths are non-negative."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise VentContractError(f"{name} must be a finite number")
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise VentContractError(f"{name} must be a finite number") from exc
    if not math.isfinite(v):
        raise VentContractError(f"{name} must be finite")
    if absolute:
        return v
    if v < 0 or (v == 0 and not allow_zero):
        raise VentContractError(f"{name} must be positive" if not allow_zero else f"{name} must be non-negative")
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
    """Strict boolean: literal True only."""
    if value is not True:
        raise VentContractError(f"{field} must be literal boolean true")
    return True


# --- CP04A persistent manual override contract -------------------------------
# Explicit override scope: window A, window B, or the greenhouse group. A
# windowless request is NEVER silently expanded to "both windows" — the
# caller must declare the scope. The operator identity is DECLARED
# simulation context, never authenticated authorization (provisional
# simulation policy; hardware actuation remains disabled).
VENT_OVERRIDE_SCOPES = ("a", "b", "group")
VENT_OVERRIDE_STATUSES = ("active", "released", "expired")
VENT_OVERRIDE_EVENT_TYPES = ("activate", "release")
# Provisional bounded duration for a persistent manual override: at most
# one hour per activation (documented simulation policy, CP04A).
VENT_OVERRIDE_MAX_DURATION_S = 3600.0
VENT_OVERRIDE_OPERATOR_MAX_LEN = 128
VENT_OVERRIDE_REASON_MAX_LEN = 512


def normalize_override_scope(window):
    """Explicit override scope: 'a' | 'b' | 'group' — never defaulted."""
    if not isinstance(window, str):
        raise VentContractError(
            "override scope must be explicitly one of 'a', 'b' or 'group' "
            "(a windowless request is never silently expanded to both windows)")
    scope = window.strip().lower()
    if scope not in VENT_OVERRIDE_SCOPES:
        raise VentContractError(
            "override scope must be explicitly one of 'a', 'b' or 'group' "
            "(a windowless request is never silently expanded to both windows)")
    return scope


def validate_override_duration(duration_s, *, field="duration_s"):
    """Bounded duration under the documented provisional simulation policy."""
    if isinstance(duration_s, bool) or not isinstance(duration_s, (int, float)):
        raise VentContractError(f"{field} must be a number")
    try:
        value = float(duration_s)
    except (OverflowError, ValueError) as exc:
        raise VentContractError(
            f"{field} must be a finite number > 0 and <= "
            f"{VENT_OVERRIDE_MAX_DURATION_S:.0f} seconds (provisional bounded "
            "override duration, CP04A)") from exc
    if (not math.isfinite(value) or value <= 0.0
            or value > VENT_OVERRIDE_MAX_DURATION_S):
        raise VentContractError(
            f"{field} must be a finite number > 0 and <= "
            f"{VENT_OVERRIDE_MAX_DURATION_S:.0f} seconds (provisional bounded "
            "override duration, CP04A)")
    return value


def validate_override_text(value, *, field, max_len):
    """Non-empty declared override text (operator/reason), bounded."""
    if not isinstance(value, str) or not value.strip():
        raise VentContractError(f"{field} must be a non-empty string")
    normalized = value.strip()
    if len(normalized) > max_len:
        raise VentContractError(
            f"{field} must be at most {max_len} characters")
    return normalized


def validate_control_enabled(value, *, field="control_enabled"):
    if value is not False:
        raise VentContractError(f"{field} must remain literal boolean false")
    return False


def canonical_timestamp(value, name, *, allow_future=True):
    """Parse an ISO-8601 timestamp; reject naive datetimes and non-datetimes."""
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
        now = datetime.now(timezone.utc)
        if dt.astimezone(timezone.utc) > now:
            raise VentContractError(f"{name} is in the future")
    return dt


def validate_timestamp(value, field, *, allow_future=True):
    return canonical_timestamp(value, field, allow_future=allow_future)


# Fields of an effective policy (complete). Values are validated by tier:
# durations are positive (strict), dwells/intervals non-negative, temperatures
# are absolute (any finite value), hysteresis width non-negative.
_DEADLINE_FIELDS = ("acknowledgment_deadline_s", "movement_deadline_s", "result_deadline_s")
_DWELL_FIELDS = ("min_open_dwell_s", "min_closed_dwell_s", "min_transition_interval_s",
                 "anti_chatter_interval_s")
_ABSOLUTE_TEMP_FIELDS = ("open_temperature_c", "close_temperature_c")
_REQUIRED_POLICY_FIELDS = _DEADLINE_FIELDS + _DWELL_FIELDS + _ABSOLUTE_TEMP_FIELDS + ("hysteresis_band_c",)


def validate_policy(policy, *, field="policy"):
    """Validate a complete, coherent versioned vent-simulation effective policy.

    For an active decision the policy must be complete: all timing, dwell and
    hysteresis fields are required. Missing fields are never interpreted as zero.
    """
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
    if "status_allowed" in policy and policy.get("status_allowed") is not True:
        raise VentContractError(f"{field}.status_allowed must be literal boolean true or absent")

    states = policy.get("states_supported")
    if states != ["open", "closed"]:
        raise VentContractError(f"{field}.states_supported must be exactly [\"open\", \"closed\"]")

    missing = [k for k in _REQUIRED_POLICY_FIELDS if k not in policy]
    if missing:
        raise VentContractError(f"{field} is missing required fields: {missing}")

    for key in _DEADLINE_FIELDS:
        _finite_number(policy[key], f"{field}.{key}")
    for key in _DWELL_FIELDS:
        _finite_number(policy[key], f"{field}.{key}", allow_zero=True)
    for key in _ABSOLUTE_TEMP_FIELDS:
        _finite_number(policy[key], f"{field}.{key}", allow_zero=True, absolute=True)
    _finite_number(policy["hysteresis_band_c"], f"{field}.hysteresis_band_c", allow_zero=True)

    open_t = float(policy["open_temperature_c"])
    close_t = float(policy["close_temperature_c"])
    band = float(policy["hysteresis_band_c"])
    if not open_t > close_t:
        raise VentContractError(
            f"{field} threshold ordering invalid: open_temperature_c ({open_t}) must be strictly greater than "
            f"close_temperature_c ({close_t})"
        )
    if band > (open_t - close_t):
        raise VentContractError(
            f"{field} hysteresis_band_c ({band}) cannot exceed the open/close gap ({open_t - close_t})"
        )

    # Unknown fields are never forwarded into the returned policy; nested
    # values are rejected entirely.
    for key, value in policy.items():
        if isinstance(value, dict) or isinstance(value, list):
            if key == "states_supported":
                continue
            raise VentContractError(f"{field}.{key}: nested structures are not permitted")

    return {
        "version": version,
        "acknowledgment_deadline_s": float(policy["acknowledgment_deadline_s"]),
        "movement_deadline_s": float(policy["movement_deadline_s"]),
        "result_deadline_s": float(policy["result_deadline_s"]),
        "min_open_dwell_s": float(policy["min_open_dwell_s"]),
        "min_closed_dwell_s": float(policy["min_closed_dwell_s"]),
        "min_transition_interval_s": float(policy["min_transition_interval_s"]),
        "anti_chatter_interval_s": float(policy["anti_chatter_interval_s"]),
        "hysteresis_band_c": band,
        "open_temperature_c": open_t,
        "close_temperature_c": close_t,
        "states_supported": ["open", "closed"],
        "control_enabled": False,
        "simulation": True,
        "simulation_confirmed": True,
        "provisional": True,
    }


def default_vent_policy():
    """Documented server-governed provisional defaults (all synthetic).

    Sources:
    - Deadlines/dwell/interval/hysteresis: M3-E provisional simulation
      settings — explicitly synthetic, not production agronomic thresholds.
    - open/close temperature thresholds are INTENTIONALLY NOT fixed here:
      they must come from the actual crop/stage/daypart profile targets
      (see services/vent_controller.py), never from arbitrary global numbers.
    - User-supplied policies must satisfy validate_policy(); the controller
      refuses to authorize a decision from an invalid policy.
    """
    return {
        "version": VENT_SIMULATION_POLICY_VERSION,
        "acknowledgment_deadline_s": 30.0,
        "movement_deadline_s": 120.0,
        "result_deadline_s": 300.0,
        "min_open_dwell_s": 300.0,
        "min_closed_dwell_s": 300.0,
        "min_transition_interval_s": 120.0,
        "anti_chatter_interval_s": 30.0,
        # Absolute temperature thresholds are deliberately left out; the
        # controller MUST supply them from the crop profile.
        "hysteresis_band_c": 2.0,
        "control_enabled": False,
        "simulation": True,
        "simulation_confirmed": True,
        "status_allowed": True,
        "states_supported": ["open", "closed"],
    }


def validate_scope(farm=None, plot=None, window=None):
    farm_n = _norm_scope_part(farm, "farm")
    plot_n = _norm_scope_part(plot, "plot")
    window_n = validate_window(window)
    scope = {"farm": farm_n, "plot": plot_n}
    if window_n is not None:
        # The window key appears ONLY when explicitly targeted, so legacy
        # scope shapes stay byte-identical to the pre-dual-window contract.
        scope["window"] = window_n
    return scope
