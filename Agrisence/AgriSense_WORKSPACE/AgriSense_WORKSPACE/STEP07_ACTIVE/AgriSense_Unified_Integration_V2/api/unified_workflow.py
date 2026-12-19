"""Unified scenario routing built on the team's V1.2.4 core and the disease V1.5 package.

No device operations. Pre-planting uses the team's Rule 1/2. Existing-crop
monitoring runs the greenhouse Rule 3/4 climate cycle only when opted in and
six valid readings are buffered. Disease inference occurs only with an uploaded
leaf image. This module never interprets weather without configured thresholds.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, model_validator

from datetime import datetime, timezone
from typing import Any as AnyT
from services.weather_provider import resolve_weather, WeatherProviderError
from rules.common import Reading
from services.core_component_registry import active_module, invoke, selected
from preprocessing.feature_compatibility import (guard_consumer_evidence, EvidenceNotEligible, legacy_consumer_disposition,
                                                 separate_optional_rule1_nutrients, separate_optional_s1_evidence,
                                                 s1_unavailable_summary, annotate_s1_nutrition_unavailability)
# GC-G06-S01 CP01: Rule 1 is executed through the reviewed lifecycle, not by importing the module
# here. The two auxiliary analyses below are resolved from the *active* rule1 version's module when
# it provides them, and otherwise from the pinned reviewed helper module - with the resolution
# recorded in the response so a caller can see which one ran.
from rules.nutrition_assessment import assess_nutrition as _pinned_assess_nutrition
from rules.soil_texture import analyze_texture as _pinned_analyze_texture


def _routing_record(*names):
    """The reviewed versions that answered, resolved at request time.

    Reported on every journey, not only the monitoring branch: a route a caller cannot see is a
    route a caller cannot check. The value is read from the registry, which is the same registry the
    execution used, in the same request.
    """
    out = {}
    for name in names:
        try:
            key, _entry = selected(name)
            out[name] = {"component_key": key,
                         "route": "services.core_component_registry.invoke",
                         "direct_module_import": False}
        except Exception as exc:                               # noqa: BLE001 - recorded, not hidden
            out[name] = {"component_key": None,
                         "route": "unavailable",
                         "direct_module_import": False,
                         "reason": type(exc).__name__}
    return out


def _active_rule1_auxiliary(attribute, fallback):
    """Resolve an auxiliary analysis from the active rule1 version, else the pinned helper."""
    try:
        key, module = active_module("rule1")
    except Exception as exc:                                   # noqa: BLE001 - recorded, not hidden
        return fallback, {"resolution": "pinned-reviewed-helper", "component_key": None,
                          "reason": f"active rule1 module unavailable: {type(exc).__name__}"}
    candidate = getattr(module, attribute, None)
    if callable(candidate):
        return candidate, {"resolution": "active-version-module", "component_key": key}
    return fallback, {"resolution": "pinned-reviewed-helper", "component_key": key,
                      "reason": "the active rule1 version does not define this auxiliary analysis"}
from services.g01 import api_scope
from services.preplanting_service import evaluate_preplanting
from services.profile_service import ProfileService
from services.workflow_graph import plan_for, WorkflowGraphError
from services.outdoor_weather_screening import screen_outdoor_weather, provisional_combined_ranking
from services.persistence import GreenhouseStore, PersistenceError
from services.greenhouse_structural_context import (
    validate_greenhouse_capability as _validate_gh_capability,
    greenhouse_structural_context_block as _gh_structural_block,
    greenhouse_outdoor_heat_context as _greenhouse_outdoor_heat_block,
)


def _greenhouse_heat_block(item, weather_resolved):
    """Advisory outdoor-heat context for a greenhouse (service parity).

    Never a suitability score or a cooling-performance claim; indoor readings
    remain authoritative.
    """
    if not isinstance(weather_resolved, dict) or weather_resolved.get("status") != "fresh":
        temp = None
    else:
        temp = weather_resolved.get("air_temperature_c")
    return _greenhouse_outdoor_heat_block(
        temp,
        capability=_validate_gh_capability(item.greenhouse_capability),
        indoor_observation_present=(item.greenhouse_observations is not None),
    )
from services.rule4_simulation import (
    load_simulation_thresholds,
    simulation_irrigation_decision,
    Rule4SimulationError,
)
from services.pump_simulation import (PumpSimulation, PumpSimulationError, resource_key,
                                       DEFAULT_LOW_TANK_PCT, DEFAULT_TANK_MAX_AGE_S,
                                       DEFAULT_WAIT_S, DEFAULT_MIN_RESPONSE_PCT,
                                       DEFAULT_FLOW_TOLERANCE_PCT,
                                       resolve_effective_policy)

router = APIRouter(prefix="/api/v1/workflow", tags=["Unified Workflow"])


class WorkflowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environment: Literal["open_field", "greenhouse"]
    scenario: Literal["recommend_crop", "plant_selected_crop", "monitor_existing_crop"]
    crop: str | None = None
    soil: dict[str, Any] | None = None
    soil_type: str | None = None
    growing_medium: str | None = None
    measurement_methods: dict[str, str] = Field(default_factory=dict)
    weather: dict[str, Any] | None = None
    greenhouse_observations: dict[str, Any] | None = None
    stage: str = "vegetative"
    run_climate_cycle: bool = False
    climate_context: dict[str, Any] | None = None
    # Optional registered disease checkpoint for monitoring A/B/preflight tests.
    # Never overrides the active model registry unless explicitly requested.
    disease_model_version: str | None = None
    # Optional explicit external weather source selection. When absent, no
    # provider is silently selected. The `weather` object is injected
    # explicitly and wins over the provider; its provenance is reported.
    weather_source: str | None = None
    weather_region: str | None = None
    # Optional farm/plot location for live weather resolution. Used by the
    # HTTP provider directly; never a fixed-city fallback.
    weather_latitude: float | None = None
    weather_longitude: float | None = None
    # Optional farm/plot identity for the whole request. This is the
    # canonical scope for the unified workflow: climate buffer, light history,
    # irrigation state, weather provenance and the effective response identity
    # all derive from it. It is NOT an authentication boundary.
    farm: str | None = None
    plot: str | None = None
    # Optional season/region context for the unified API. Trusted farm
    # geography (config/farm_locations.json) always wins over caller-declared
    # values; caller-declared month/region are honestly labelled unverified and
    # never elevated to trusted. P0-C: planting_date (ISO YYYY-MM-DD) and
    # planting_intent distinguish a future planting / perennial establishment
    # from the current month; the season check uses the planting month when a
    # future date is declared.
    month: int | None = None
    farm_region: str | None = None
    planting_date: str | None = None
    planting_intent: str | None = None
    # Optional, validated greenhouse-capability/structural context — never an
    # assumed capability, never a substitute for indoor sensors.
    greenhouse_capability: dict[str, Any] | None = None
    # Optional independent Rule 4 (irrigation) block for greenhouse monitoring.
    # Rule 4 does NOT require the climate model or Rule 3; it runs independently
    # when its own inputs are supplied. Never actuates. The block may carry
    # `farm`, `plot`, `simulation` (explicit software-only simulation opt-in)
    # and an optional `state` claim: the server-persisted state is authoritative
    # and a client state is never trusted to lower daily/cycle usage.
    irrigation: dict[str, AnyT] | None = None

    @model_validator(mode="after")
    def validate_scope_fields(self):
        for label in ("farm", "plot"):
            value = getattr(self, label)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{label} must be a non-empty string when provided")
        if self.month is not None and (not isinstance(self.month, int) or isinstance(self.month, bool) or not 1 <= self.month <= 12):
            raise ValueError("month must be an integer in 1..12 when provided")
        if self.farm_region is not None and (not isinstance(self.farm_region, str) or not self.farm_region.strip()):
            raise ValueError("farm_region must be a non-empty string when provided")
        if self.planting_date is not None:
            if not isinstance(self.planting_date, str) or not self.planting_date.strip():
                raise ValueError("planting_date must be a non-empty ISO-8601 date string (YYYY-MM-DD) when provided")
            try:
                from datetime import date as _date
                _date.fromisoformat(self.planting_date.strip())
            except ValueError as exc:
                raise ValueError("planting_date must be an ISO-8601 date (YYYY-MM-DD)") from exc
        if self.greenhouse_capability is not None:
            if not isinstance(self.greenhouse_capability, dict):
                raise ValueError("greenhouse_capability must be an object when provided")
            if self.environment != "greenhouse":
                raise ValueError("greenhouse_capability is valid for greenhouse environments only")
        if self.planting_intent is not None:
            if not isinstance(self.planting_intent, str) or not self.planting_intent.strip():
                raise ValueError("planting_intent must be a non-empty string when provided")
            if self.planting_intent.strip().lower() not in ("current_planting", "future_planting", "perennial_establishment", "monitoring"):
                raise ValueError("planting_intent must be one of current_planting|future_planting|perennial_establishment|monitoring when provided")
            if self.scenario == "monitor_existing_crop" and self.planting_intent.strip().lower() == "perennial_establishment":
                # Monitoring does not re-run crop recommendations; perennial
                # establishment is a pre-planting intent. Rejecting avoids a
                # misleading pre-planting signal on a monitoring journey.
                raise ValueError("planting_intent=perennial_establishment is not valid for monitor_existing_crop")
        return self

    @model_validator(mode="after")
    def validate_scenario(self):
        if self.scenario == "recommend_crop":
            if self.crop is not None:
                raise ValueError("recommend_crop must not supply a selected crop")
        elif not isinstance(self.crop,str) or not self.crop.strip():
            raise ValueError("A crop is required for the selected/monitoring scenarios")
        if self.scenario != "monitor_existing_crop" and self.soil is None:
            raise ValueError("A soil object is required for pre-planting scenarios")
        if self.environment == "open_field" and self.greenhouse_observations is not None:
            raise ValueError("Greenhouse observations cannot be used in open_field")
        if self.environment != "greenhouse" and self.run_climate_cycle:
            raise ValueError("Climate greenhouse cycle cannot run in open_field")
        if self.scenario != "monitor_existing_crop" and self.run_climate_cycle:
            raise ValueError("Climate/irrigation control cannot run during pre-planting")
        if self.disease_model_version is not None:
            if self.scenario != "monitor_existing_crop":
                raise ValueError("Disease model version is available for monitoring only")
            if not self.disease_model_version.strip():
                raise ValueError("disease_model_version cannot be blank")
        if self.weather_source is not None and self.weather_source not in ("fixture", "http"):
            raise ValueError("weather_source must be 'fixture' or 'http'")
        if self.irrigation is not None:
            if self.scenario != "monitor_existing_crop":
                raise ValueError("Independent irrigation evaluation is available during monitoring only")
            if not isinstance(self.irrigation, dict):
                raise ValueError("irrigation must be an object")
            for key in ("farm", "plot"):
                if self.irrigation.get(key) is not None:
                    if not isinstance(self.irrigation.get(key), str) or not self.irrigation.get(key).strip():
                        raise ValueError(f"irrigation.{key} must be a non-empty string when provided")
            # M3-D: water-source contract — a structured water_source is the
            # versioned M3-D contract; a legacy water_level reading remains
            # accepted for backward compatibility (greenhouse tank compatibility).
            # Exactly one of the two is required.
            ws = self.irrigation.get("water_source")
            wl = self.irrigation.get("water_level")
            if ws is not None and wl is not None:
                raise ValueError(
                    "irrigation: supply exactly one of water_source or water_level; both together are not allowed"
                )
            if ws is not None:
                if not isinstance(ws, dict):
                    raise ValueError("irrigation.water_source must be an object")
                ws_type = ws.get("type")
                if ws_type not in ("tank", "network", "alternative"):
                    raise ValueError(
                        "irrigation.water_source.type must be one of tank|network|alternative"
                    )
                if ws_type == "tank":
                    tank = ws.get("tank")
                    if not isinstance(tank, dict):
                        raise ValueError("irrigation.water_source.tank must be an object")
                    if "float_switch" in tank and "level_pct" in tank:
                        raise ValueError("irrigation.water_source.tank must supply exactly one of float_switch or level_pct")
                    if "float_switch" not in tank and "level_pct" not in tank:
                        raise ValueError("irrigation.water_source.tank must supply float_switch or level_pct")
                if ws_type == "network":
                    if not isinstance(ws.get("network"), dict):
                        raise ValueError("irrigation.water_source.network must be an object")
                if ws_type == "alternative":
                    if not isinstance(ws.get("alternative"), dict):
                        raise ValueError("irrigation.water_source.alternative must be an object")
            if ws is None and wl is not None:
                # legacy tank reading path (greenhouse compatibility)
                if not isinstance(wl, dict):
                    raise ValueError("irrigation.water_level must be an object")
            # Simulation opt-in is strict: only literal booleans are accepted.
            # Strings ("yes", "true", "false"), integers, null and similar
            # ambiguous values are always rejected, even when simulation is
            # not being requested.
            sim = self.irrigation.get("simulation")
            sim_confirm = self.irrigation.get("simulation_confirmed")
            for label, value in (("simulation", sim), ("simulation_confirmed", sim_confirm)):
                if value is not None and not isinstance(value, bool):
                    raise ValueError(
                        f"irrigation.{label} must be a literal boolean (true or false); "
                        "string/integer/null values are not accepted"
                    )
            if sim is True:
                if sim_confirm is not True:
                    raise ValueError(
                        "irrigation.simulation=true also requires irrigation.simulation_confirmed=true "
                        "(explicit double opt-in for software-only simulation)"
                    )
            if sim_confirm is True and sim is not True:
                raise ValueError(
                    "irrigation.simulation_confirmed=true without irrigation.simulation=true is not a valid opt-in"
                )
        if self.climate_context is not None and self.climate_context.get("irrigation") is not None and self.irrigation is not None:
            raise ValueError("Cannot supply both climate_context.irrigation and an independent irrigation block; supply one")
        return self


def _crop_is_supported(crop: str, environment: str):
    # Profiles are authoritative: a disabled/deleted crop cannot silently use an
    # installed disease checkpoint or an older hard-coded crop dictionary.
    try:
        profile = ProfileService().get_crop(crop)
    except KeyError as exc:
        raise ValueError(f"Unknown crop {crop!r}") from exc
    if profile.get("metadata", {}).get("enabled") is not True:
        raise ValueError(f"Crop {crop!r} is disabled")
    if environment not in profile.get("supported_environments", []):
        raise ValueError(f"Crop {crop!r} is not enabled for {environment}")




def _recommendation_contract(*, environment: str,
                             weather_scored: bool,
                             weather_provisional: bool = False) -> dict[str, AnyT]:
    """One explicit, honest recommendation contract for the pre-planting response.

    Everything is advisory. Nothing here authorizes planting, irrigation or any
    physical actuation. Legacy fields remain present for compatibility but this
    block is the authoritative statement of what the response means.
    """
    return {
        "schema_version": "1.0",
        "authority": "advisory_not_planting_permit",
        "advisory_only": True,
        "final_crop_recommendation": None,
        "no_final_crop_recommendation": True,
        "recommendation_basis": "Rule 2 advisory ranking (soil + weather where a fresh reading was evaluated) plus qualitative outdoor heat/cold stress screen; not a certified crop suitability score",
        "field_semantics": {
            "actual_crop_recommendations": "Rule 2 advisory top-5 crop ranking for this environment (advisory context; never a permit)",
            "ranked_crops": "Rule 2 advisory ranking with per-criterion evidence (advisory; never a permit)",
            "combined_advisory_ranking": "qualitative combined soil+heat/cold view; not a certified score",
            "weather_scored": "true only when a fresh, timestamp-verified, unit-verified weather reading was evaluated by Rule 2; never implies planting clearance",
            "weather_provisional": "true when only a provisional, timestamp-unverified legacy reading was evaluated; never a verified current suitability measurement; never implies planting clearance",
            "weather_suitability_scored": "always false: a single qualitative stress screen is never a numerical weather score",
            "no_final_crop_recommendation": "always true: the API never returns a final crop selection",
        },
        "weather_scored": bool(weather_scored),
        "weather_provisional": bool(weather_provisional),
        "weather_suitability_scored": False,
        "no_final_crop_recommendation": True,
        "note": "Full multi-day weather suitability is NOT evaluated; any verified weather score is a single-reading advisory screen only; provisional evidence is not a verified current suitability measurement",
    }


def _decode_state(state: dict, name: str = "state") -> dict:
    """Decode a client- or store-supplied state into a safe decision dict."""
    out = dict(state or {})
    last_dose_time = out.get("last_dose_time")
    if last_dose_time is not None:
        if isinstance(last_dose_time, str):
            try:
                out["last_dose_time"] = datetime.fromisoformat(last_dose_time.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"{name}.last_dose_time must be ISO-8601") from exc
        elif not isinstance(last_dose_time, datetime):
            raise ValueError(f"{name}.last_dose_time must be ISO-8601")
        if out["last_dose_time"].tzinfo is None or out["last_dose_time"].utcoffset() is None:
            raise ValueError(f"{name}.last_dose_time must include timezone information")
    return out


class IrrigationInputError(ValueError):
    """A specifically validated caller input error, not an internal failure."""


class IrrigationInternalError(RuntimeError):
    """Unexpected internal irrigation failure, never a caller input error."""


class IrrigationServiceUnavailable(RuntimeError):
    """Known unavailable or malformed authoritative service state."""


def _irrigation_dependency_call(label, call, *args, **kwargs):
    """Classify known storage failures; unexpected defects remain internal.

    Preserve server-side exception chaining, never public details; no failure
    substitutes an empty authoritative state or weaker policy.
    """
    try:
        return call(*args, **kwargs)
    except (PumpSimulationError, PersistenceError, sqlite3.Error) as exc:
        raise IrrigationServiceUnavailable(label) from exc
    except Exception as exc:
        raise IrrigationInternalError("Unexpected irrigation service failure") from exc


def _independent_rule4(item: "WorkflowRequest") -> dict[str, AnyT]:
    """Independent Rule 4 evaluation for greenhouse monitoring.

    Runs when the caller supplies an `irrigation` block with its own inputs.
    It does NOT depend on the climate model, climate cycle or Rule 3.

    Security contract (see technical review):
    - The server-persisted irrigation state for the (farm, plot, crop, medium,
      method) scope is authoritative. A client-supplied `state` is an untrusted
      claim: it is validated and reported, but never used to lower or reset
      daily/cycle usage. Fresh client state objects cannot bypass dose/cycle
      protection.
    - Repeated identical calls are idempotent by construction (evaluate-only;
      nothing is written to the store here).
    - A `simulation: true` opt-in is explicit (`simulation_confirmed: true`
      must also be present) and is software-only research/evaluation; the
      result is marked `simulated` and never counts toward production decisions.
    - The effective farm/plot scope is the request-level scope. A block
      supplied with a different scope fails earlier in _resolve_effective_scope.
    """
    guard_consumer_evidence("irrigation", item.irrigation)
    effective_scope = _resolve_effective_scope(item)
    effective_farm, effective_plot = effective_scope
    block = dict(item.irrigation or {})
    # The resolved request scope is authoritative even when a nested source
    # explicitly supplied None. setdefault would let None override top scope.
    block["farm"] = effective_farm
    block["plot"] = effective_plot
    now = datetime.now(timezone.utc)
    missing = []
    medium = block.get("medium")
    moisture_method = block.get("moisture_method")
    moisture_in = block.get("moisture")
    water_level_in = block.get("water_level")
    water_source_in = block.get("water_source")
    dose = block.get("dose")
    farm, plot = effective_scope
    tank_unit = block.get("tank_unit", "%")
    # Hard safety constraints are server-governed, never caller-overridable:
    # low_tank_pct, tank_max_age_s, wait_s and min_response_pct for the decision
    # come from the server-persisted policy (or the documented first-operation
    # defaults), never from the caller's block. A caller-supplied different
    # value is reported as an ignored claim and ignored.
    caller_low_tank_pct = block.get("low_tank_pct")
    caller_tank_max_age_s = block.get("tank_max_age_s")
    caller_wait_s = dose.get("wait_s") if isinstance(dose, dict) else None
    caller_min_response_pct = dose.get("min_response_pct") if isinstance(dose, dict) else None
    caller_max_daily_ml = dose.get("max_daily_ml") if isinstance(dose, dict) else None
    caller_max_cycle_ml = dose.get("max_cycle_ml") if isinstance(dose, dict) else None
    caller_max_run_s = dose.get("max_run_s") if isinstance(dose, dict) else None
    caller_flow_ml_per_min = dose.get("flow_ml_per_min") if isinstance(dose, dict) else None
    low_tank_pct = DEFAULT_LOW_TANK_PCT
    tank_max_age_s = DEFAULT_TANK_MAX_AGE_S
    wait_s = DEFAULT_WAIT_S
    min_response_pct = DEFAULT_MIN_RESPONSE_PCT
    tolerance_pct = DEFAULT_FLOW_TOLERANCE_PCT
    actual_flow_ml = block.get("actual_flow_ml")
    require_flow_feedback = block.get("require_flow_feedback")
    if require_flow_feedback is None:
        require_flow_feedback = False
    elif not isinstance(require_flow_feedback, bool):
        raise IrrigationInputError("require_flow_feedback must be a boolean when provided")

    if not isinstance(medium, str) or not medium.strip():
        missing.append("medium")
    if not isinstance(moisture_method, str) or not moisture_method.strip():
        missing.append("moisture_method")
    if not isinstance(dose, dict) or not dose:
        missing.append("dose")
    if not isinstance(moisture_in, dict) or not isinstance(moisture_in.get("value"), (int, float)):
        missing.append("moisture")
    # M3-D: a structured water_source (preferred, both environments) OR the
    # legacy continuous-tank water_level reading for greenhouse compatibility.
    if water_source_in is not None:
        if not isinstance(water_source_in, dict):
            missing.append("water_source")
    elif not isinstance(water_level_in, dict) or not isinstance(water_level_in.get("value"), (int, float)):
        missing.append("water_level")
    if missing:
        return {
            "evaluated": False,
            "status": "insufficient_data",
            "missing": missing,
            "reason": "Independent irrigation decision requires a medium, moisture, dose, and a water source "
                       "(water_source for the common architecture, or a legacy water_level tank reading); "
                       "none fabricated here",
            "pump_command_sent": False,
            "farm": farm,
            "plot": plot,
        }

    def _claim_float(value, name):
        try:
            return float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise IrrigationInputError(f"{name} must be numeric") from exc

    def _reading(raw, name):
        if isinstance(raw, Reading):
            return raw
        ts = raw.get("timestamp")
        try:
            from datetime import datetime as _dt
            ts_parsed = _dt.fromisoformat(ts.replace("Z", "+00:00")) if isinstance(ts, str) else ts
        except ValueError:
            raise IrrigationInputError(f"{name}.timestamp must be ISO-8601")
        if ts_parsed is not None and not isinstance(ts_parsed, _dt):
            raise IrrigationInputError(f"{name}.timestamp must be ISO-8601")
        if ts_parsed is not None and ts_parsed.tzinfo is None:
            raise IrrigationInputError(f"{name}.timestamp must include timezone information")
        return Reading(
            value=raw.get("value"), unit=raw.get("unit") or "",
            method=raw.get("method"), timestamp=ts_parsed,
            quality=raw.get("quality", "ok"), source=raw.get("source", "sensor"),
        )

    moisture_reading = _reading(moisture_in, "moisture")
    water_level_reading = None
    if water_source_in is None:
        water_level_reading = _reading(water_level_in, "water_level")

    # --- Determine the software-only simulation opt-in first; the authoritative
    # state source differs when simulation is requested. ---
    simulation = bool(block.get("simulation"))
    simulation_profiles = None
    sim_error = None
    if simulation:
        try:
            simulation_profiles = load_simulation_thresholds()
        except Rule4SimulationError:
            # Config file errors may include local paths; never echo them.
            sim_error = "Software-only simulation configuration is unavailable or invalid"

    # --- Load the authoritative scoped state from persistent storage ---
    import api.app as api_module
    store: GreenhouseStore = api_module.store
    client_claim = None
    claim_conflicts: list[str] = []
    raw_claim = block.get("state")
    if raw_claim is not None:
        if not isinstance(raw_claim, dict):
            raise IrrigationInputError("state must be an object when supplied")
        try:
            client_claim = _decode_state(raw_claim, "state")
        except ValueError as exc:
            return {
                "evaluated": False,
                "status": "insufficient_data",
                "missing": ["state"],
                "reason": str(exc),
                "pump_command_sent": False,
                "farm": farm,
                "plot": plot,
            }
    # P0-1: calendar-day boundaries come from the trusted per-farm timezone,
    # never from the system-local clock (now.astimezone() with no zone argument).
    import api.app as api_module_tz
    try:
        farm_tz = _irrigation_dependency_call(
            "trusted farm timezone", api_module_tz._trusted_farm_timezone, farm)
    except IrrigationServiceUnavailable:
        return {"evaluated": False, "status": "insufficient_data",
                "missing": ["trusted_timezone"], "failure_kind": "service_unavailable",
                "reason": "Trusted farm timezone unavailable; no irrigation decision was made",
                "pump_command_sent": False, "farm": farm, "plot": plot}
    effective_tz = farm_tz or store.trusted_tz
    now_local = now.astimezone(effective_tz)
    local_date = now_local.date()
    persisted = None
    sim_projection = None
    effective_policy = None
    policy_source = None
    if simulation:
        # P0-9: the authoritative simulated-history projection is used for the
        # simulation path — never the production irrigation ledger. Read-only:
        # the evaluate-only workflow never mutates simulation lifecycle state.
        try:
            pump_sim = _irrigation_dependency_call("simulation ledger", PumpSimulation, store)
            # SQLite read transaction binds policy, cycle and exact ledger
            # usage to one snapshot. Public projection stays display-only.
            def _read_simulation_snapshot():
                with store._lock, store._connect() as conn:
                    conn.execute("BEGIN")
                    projection, decision_usage = _irrigation_dependency_call(
                        "simulation ledger", pump_sim.project_simulation_state,
                        farm, plot, now=now, _conn=conn, _authorization_usage=True)
                    policy, source = _irrigation_dependency_call(
                        "simulation policy", resolve_effective_policy,
                        conn, resource_key(farm, plot), dose=dose)
                    return projection, decision_usage, policy, source
            sim_projection, decision_usage, effective_policy, policy_source = _read_simulation_snapshot()
        except (IrrigationServiceUnavailable, PumpSimulationError, PersistenceError, sqlite3.Error) as exc:
            is_policy = isinstance(exc, IrrigationServiceUnavailable) and str(exc) == "simulation policy"
            return {
                "evaluated": False,
                "status": "insufficient_data",
                "missing": ["policy" if is_policy else "state"],
                "reason": ("Effective simulation policy unavailable; no irrigation decision was made" if is_policy else
                           "Simulation ledger unavailable; no irrigation decision was made"),
                "failure_kind": "service_unavailable",
                "pump_command_sent": False,
                "farm": farm,
                "plot": plot,
                "simulated": True,
            }
        last_dose_ts = None
        if sim_projection.get("last_dose_time"):
            try:
                from datetime import datetime as _dt
                ts = sim_projection["last_dose_time"]
                if isinstance(ts, str):
                    ts = _dt.fromisoformat(ts.replace("Z", "+00:00"))
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                last_dose_ts = ts
            except (ValueError, TypeError):
                return {
                    "evaluated": False,
                    "status": "insufficient_data",
                    "missing": ["state"],
                    "reason": "Simulation ledger last_dose_time is unreadable; refusing to decide",
                    "pump_command_sent": False,
                    "farm": farm,
                    "plot": plot,
                    "simulated": True,
                }
        effective_state = {
            "daily_used_ml": decision_usage["daily_used_ml"],
            "cycle_used_ml": decision_usage["cycle_used_ml"],
            "irrigating": bool(sim_projection.get("irrigating")),
            "daily_date": sim_projection.get("irrigation_day"),
            "last_dose_time": last_dose_ts,
            "last_dose_ml": sim_projection.get("last_dose_ml"),
            "prev_moisture_vwc_pct": sim_projection.get("prev_moisture_vwc_pct"),
            # Explicit persisted cycle-state semantics — never inferred from
            # the pump running or from a historical dose.
            "cycle_active": bool(sim_projection.get("cycle_active")),
            "carried_unresolved_uncertainty_ml": float(sim_projection.get("carried_unresolved_uncertainty_ml") or 0.0),
        }
        state_source = "simulation_ledger"
        # One shared, small policy-resolution mechanism — the same effective
        # constraints the lifecycle create path binds into its authorization.
        # Genuinely absent → documented first-operation defaults (validated
        # dose). Malformed/unreadable persisted policy → fail closed (never a
        # positive recommendation based on more permissive defaults).
        low_tank_pct = float(effective_policy["low_tank_pct"])
        tank_max_age_s = float(effective_policy["tank_max_age_s"])
        wait_s = float(effective_policy["wait_s"])
        min_response_pct = float(effective_policy["min_response_pct"])
        tolerance_pct = float(effective_policy.get("tolerance_pct", DEFAULT_FLOW_TOLERANCE_PCT))
        # Claim conflicts: caller-supplied constraint values that differ from
        # the effective server-governed policy — reported as ignored claims,
        # never used for decision semantics.
        if caller_low_tank_pct is not None and abs(_claim_float(caller_low_tank_pct, 'low_tank_pct') - float(low_tank_pct)) > 1e-9:
            claim_conflicts.append(
                f"caller-supplied low_tank_pct={caller_low_tank_pct} is server-governed ({low_tank_pct}); ignored"
            )
        if caller_tank_max_age_s is not None and abs(_claim_float(caller_tank_max_age_s, 'tank_max_age_s') - float(tank_max_age_s)) > 1e-9:
            claim_conflicts.append(
                f"caller-supplied tank_max_age_s={caller_tank_max_age_s} is server-governed ({tank_max_age_s}); ignored"
            )
        if caller_wait_s is not None and abs(_claim_float(caller_wait_s, 'wait_s') - float(wait_s)) > 1e-9:
            claim_conflicts.append(
                f"caller-supplied wait_s={caller_wait_s} is server-governed ({wait_s}); ignored"
            )
        if caller_min_response_pct is not None and abs(_claim_float(caller_min_response_pct, 'min_response_pct') - float(min_response_pct)) > 1e-9:
            claim_conflicts.append(
                f"caller-supplied min_response_pct={caller_min_response_pct} is server-governed ({min_response_pct}); ignored"
            )
        if policy_source == "persisted":
            if caller_max_daily_ml is not None and abs(_claim_float(caller_max_daily_ml, 'max_daily_ml') - float(effective_policy["max_daily_ml"])) > 1e-9:
                claim_conflicts.append(
                    f"caller-supplied max_daily_ml={caller_max_daily_ml} is server-governed ({effective_policy['max_daily_ml']}); ignored"
                )
            if caller_max_cycle_ml is not None and abs(_claim_float(caller_max_cycle_ml, 'max_cycle_ml') - float(effective_policy["max_cycle_ml"])) > 1e-9:
                claim_conflicts.append(
                    f"caller-supplied max_cycle_ml={caller_max_cycle_ml} is server-governed ({effective_policy['max_cycle_ml']}); ignored"
                )
            if caller_max_run_s is not None and abs(_claim_float(caller_max_run_s, 'max_run_s') - float(effective_policy["max_run_s"])) > 1e-9:
                claim_conflicts.append(
                    f"caller-supplied max_run_s={caller_max_run_s} is server-governed ({effective_policy['max_run_s']}); ignored"
                )
            if caller_flow_ml_per_min is not None and abs(_claim_float(caller_flow_ml_per_min, 'flow_ml_per_min') - float(effective_policy["nominal_flow_ml_per_min"])) > 1e-9:
                claim_conflicts.append(
                    f"caller-supplied flow_ml_per_min={caller_flow_ml_per_min} is server-governed ({effective_policy['nominal_flow_ml_per_min']}); ignored"
                )
        # Bind the decision to the effective server-governed constraints:
        # the caller's values are never authoritative for decision semantics.
        # The ACTIVE cycle budget is immutable — never widened to a later
        # policy value. Genuinely absent policy → documented first-operation
        # establishment (validated dose); hard safety constraints stay server-
        # document defaults.
        dose = dict(dose)
        dose["max_daily_ml"] = float(effective_policy["max_daily_ml"])
        dose["max_run_s"] = float(effective_policy["max_run_s"])
        dose["flow_ml_per_min"] = float(effective_policy["nominal_flow_ml_per_min"])
        dose["wait_s"] = float(effective_policy["wait_s"])
        dose["min_response_pct"] = float(effective_policy["min_response_pct"])
        active_budget = sim_projection.get("current_cycle_budget_ml")
        if active_budget is not None:
            dose["max_cycle_ml"] = float(active_budget)
        else:
            dose["max_cycle_ml"] = float(effective_policy["max_cycle_ml"])
    else:
        try:
            persisted = _irrigation_dependency_call(
                "persisted irrigation state", store.get_irrigation_state,
                item.crop, medium, moisture_method, now_local, farm=farm, plot=plot, timezone=farm_tz)
        except IrrigationServiceUnavailable:
            return {
                "evaluated": False,
                "status": "insufficient_data",
                "missing": ["state"],
                "reason": "Persisted irrigation state unavailable; no irrigation decision was made",
                "failure_kind": "service_unavailable",
                "pump_command_sent": False,
                "farm": farm,
                "plot": plot,
            }
        if persisted is not None:
            persisted = _decode_state(persisted, "persisted_state")
            effective_state = persisted
            state_source = "persisted"
        else:
            # No persisted state: use an empty honest baseline. A client-supplied
            # `state` is never allowed to bootstrap itself into "low usage" — it is
            # reported as a claim, not used for the decision.
            effective_state = {
                "daily_used_ml": 0.0,
                "cycle_used_ml": 0.0,
                "irrigating": False,
                "daily_date": local_date.isoformat(),
            }
            state_source = "empty_baseline"
    if client_claim is not None:
        # Compare what the client claimed against what the server persists.
        for key in ("daily_used_ml", "cycle_used_ml"):
            claimed = client_claim.get(key, 0.0)
            trusted = effective_state.get(key, 0.0)
            try:
                if float(claimed) != float(trusted):
                    claim_conflicts.append(
                        f"client-state {key}={claimed} differs from authoritative {trusted}; ignored"
                    )
            except (TypeError, ValueError):
                claim_conflicts.append(f"client-state {key}={claimed} is not a number; ignored")
        # Never let the client's claim stand in for freshness/last-dose evidence.
        if "last_dose_time" in client_claim and client_claim.get("last_dose_time") != effective_state.get("last_dose_time"):
            claim_conflicts.append("client-state last_dose_time differs from authoritative state; ignored")

    # --- Optional explicit software-only simulation opt-in (loaded above) ---
    if sim_error is not None:
        return {
            "evaluated": False,
            "status": "insufficient_data",
            "missing": ["simulation_config"],
            "reason": sim_error,
            "pump_command_sent": False,
            "farm": farm,
            "plot": plot,
            "simulated": True,
            "state_source": state_source,
            "client_state_claim": {"provided": True, "ignored_conflicts": claim_conflicts},
        }

    # M3-D open-field honest gate: the production Rule 4 path does not accept
    # open-field crops (verified thresholds exist only for the greenhouse path).
    # Open-field independent evaluation requires the software-only simulation
    # opt-in and is honestly marked.
    if item.environment == "open_field" and not simulation:
        return {
            "evaluated": False,
            "status": "insufficient_data",
            "missing": ["simulation"],
            "reason": "Open-field irrigation evaluation requires the explicit software-only simulation opt-in "
                       "(simulation=true and simulation_confirmed=true). Production irrigation thresholds are "
                       "not trusted or verified for open-field monitoring; this path never actuates.",
            "pump_command_sent": False,
            "independent_of_climate_model": True,
            "farm": farm,
            "plot": plot,
            "state_source": state_source,
            "simulation_requested": False,
            "simulated": False,
            "client_state_claim": {
                "provided": client_claim is not None,
                "ignored_conflicts": claim_conflicts,
                "authoritative_state_used": state_source,
            },
        }

    try:
        if simulation:
            # Explicit software-only simulation opt-in: provisional thresholds,
            # advisory decisions only, never production.
            result = simulation_irrigation_decision(
                item.crop, item.stage, medium, moisture_reading, water_level_reading,
                dose, effective_state,
                method=moisture_method, now=now, tank_unit=tank_unit,
                low_tank_pct=low_tank_pct, actual_flow_ml=actual_flow_ml,
                require_flow_feedback=require_flow_feedback,
                simulation_profiles=simulation_profiles,
                environment=item.environment,
                water_source=water_source_in,
                tank_max_age_s=tank_max_age_s,
                flow_tolerance_pct=tolerance_pct,
            )
        else:
            # Production path: the production rule's caller-supplied threshold
            # is unchanged (production contract, not the M3-D simulation gate).
            prod_low_tank_pct = (_claim_float(caller_low_tank_pct, 'low_tank_pct')
                                 if caller_low_tank_pct is not None
                                 else DEFAULT_LOW_TANK_PCT)
            result = invoke(
                "rule4", item.crop, item.stage, medium, moisture_reading, water_level_reading,
                dose, effective_state,
                method=moisture_method, now=now, tank_unit=tank_unit,
                low_tank_pct=prod_low_tank_pct, actual_flow_ml=actual_flow_ml,
                require_flow_feedback=require_flow_feedback,
            )
    except Rule4SimulationError:
        return {
            "evaluated": False,
            "status": "insufficient_data",
            "missing": ["simulation_config"],
            "reason": "Software-only simulation configuration is unavailable or invalid",
            "pump_command_sent": False,
            "farm": farm,
            "plot": plot,
            "simulated": True if simulation else False,
            "state_source": state_source,
            "client_state_claim": {"provided": client_claim is not None, "ignored_conflicts": claim_conflicts},
        }
    output = result.to_dict() if hasattr(result, "to_dict") else result
    # Explicit inspection-required gate for carried unresolved uncertainty:
    # a positive decision when NO active cycle exists would open a NEW cycle —
    # and the carried uncertainty is operational evidence. Never an
    # unrestricted fresh budget; block with an explicit inspection-required
    # outcome (never a silent reconciliation).
    if simulation:
        carried = float(sim_projection.get("carried_unresolved_uncertainty_ml") or 0.0)
        cycle_active = bool(sim_projection.get("cycle_active"))
        decision_name = ((output.get("details") or {}) or {}).get("decision")
        if decision_name == "irrigate_recommended" and not cycle_active and carried > 0.0:
            return {
                "evaluated": False,
                "status": "insufficient_data",
                "missing": ["unresolved_uncertainty"],
                "reason": (
                    f"unresolved simulated uncertainty of {carried:.1f} ml carried on closed "
                    "cycle(s); operator inspection is required before a new cycle can be opened "
                    "(no reconciliation mechanism exists in this path; the uncertainty is preserved, "
                    "never reset)"
                ),
                "pump_command_sent": False,
                "farm": farm,
                "plot": plot,
                "simulated": True,
                "state_source": state_source,
                "client_state_claim": {"provided": client_claim is not None, "ignored_conflicts": claim_conflicts},
            }
    output["evaluated"] = True
    output["pump_command_sent"] = False
    output["independent_of_climate_model"] = True
    output["farm"] = farm
    output["plot"] = plot
    output["state_source"] = state_source
    output["simulation_requested"] = simulation
    output["simulated"] = bool(simulation)
    output["environment"] = item.environment
    output["irrigation_architecture"] = "common_simulation_decision_v1"
    output["client_state_claim"] = {
        "provided": client_claim is not None,
        "ignored_conflicts": claim_conflicts,
        "authoritative_state_used": state_source,
    }
    output["idempotent_repeated_calls"] = True
    if simulation:
        # P0-9 (projection): the simulation-specific authoritative projection is
        # reported alongside the decision. It is NOT a production-delivery record;
        # it is the simulated-history view used to gate the next decision.
        output["simulation_projection"] = sim_projection
        output["simulation_projection_note"] = (
            "Simulated-history projection (active operation, reservation, delivered, "
            "uncertain, last dose, previous moisture, cooldown, cycle state). "
            "Never written to the production irrigation ledger."
        )
        if effective_policy is not None:
            # Advisory report of the ONE shared, server-governed effective
            # constraint set — the same numbers the lifecycle create binds
            # into its authorization. Informational, never production advice.
            output["effective_policy"] = {
                "source": policy_source,
                "max_daily_ml": effective_policy["max_daily_ml"],
                "max_cycle_ml": effective_policy["max_cycle_ml"],
                "max_run_s": effective_policy["max_run_s"],
                "nominal_flow_ml_per_min": effective_policy["nominal_flow_ml_per_min"],
                "tolerance_pct": effective_policy["tolerance_pct"],
                "low_tank_pct": effective_policy["low_tank_pct"],
                "tank_max_age_s": effective_policy["tank_max_age_s"],
                "wait_s": effective_policy["wait_s"],
                "min_response_pct": effective_policy["min_response_pct"],
                "active_cycle_budget_ml": (
                    float(sim_projection.get("current_cycle_budget_ml"))
                    if sim_projection.get("current_cycle_budget_ml") is not None else None
                ),
                "carried_unresolved_uncertainty_ml": float(sim_projection.get("carried_unresolved_uncertainty_ml") or 0.0),
            }
        # P0-3: the evaluate path is decision-only; it never creates, acknowledges,
        # starts or confirms a simulation lifecycle operation. The honest next
        # step is explicit: authorize + create through the lifecycle endpoint,
        # with the software-only simulation double opt-in. This block carries the
        # contract machine-readably so a caller cannot fabricate a lifecycle here.
        output["lifecycle_authorization"] = {
            "endpoint": "/api/v1/pump-simulation/operations",
            "method": "POST",
            "required_flags": ["simulation", "simulation_confirmed"],
            "flags_must_be_true": True,
            "note": (
                "Decision-only evaluation. The lifecycle operation is NOT created by this "
                "response; the caller must explicitly authorize it via POST "
                "/api/v1/pump-simulation/operations with the double opt-in "
                "(simulation=true and simulation_confirmed=true). The recommendation is "
                "advisory; it is never a physical actuation or an execution receipt."
            ),
            "recommended_dose_ml": ((output.get("details") or {}) or {}).get("dose_ml"),
            "wait_s": ((output.get("details") or {}) or {}).get("wait_s"),
        }
        output["replay_note"] = (
            "Evaluate-only; no delivery confirmation is recorded here and no simulation "
            "lifecycle operation is created here. To authorize a lifecycle operation, "
            "POST to /api/v1/pump-simulation/operations with the software-only simulation "
            "double opt-in (simulation=true and simulation_confirmed=true)."
        )
    else:
        output["replay_note"] = (
            "Evaluate-only; no delivery confirmation is recorded here. "
            "Use /api/v1/irrigation/confirmed-dose for idempotent confirmed-delivery recording."
        )
    return output


def _canonical_pair(source_label: str, pair: dict) -> tuple:
    """Return a canonical (farm, plot) tuple for one supplied source."""
    if not isinstance(pair, dict):
        return None
    farm = pair.get("farm")
    plot = pair.get("plot")
    if farm is None and plot is None:
        return None
    if farm is not None and (not isinstance(farm, str) or not farm.strip()):
        raise ValueError(f"{source_label}.farm must be a non-empty string when provided")
    if plot is not None and (not isinstance(plot, str) or not plot.strip()):
        raise ValueError(f"{source_label}.plot must be a non-empty string when provided")
    return ((farm.strip() if isinstance(farm, str) else None) or None,
            (plot.strip() if isinstance(plot, str) else None) or None)


def _resolve_effective_scope(item: WorkflowRequest) -> tuple:
    """Resolve ONE canonical (farm, plot) scope for the whole workflow request.

    Priority (documented):
      1. Top-level farm/plot on the request — the canonical identity.
      2. The single farm/plot supplied by any component (climate_context,
         irrigation block).
      3. Unscoped (None, None) — legacy compatibility.

    Any supplied scope that disagrees with the effective scope is an explicit
    conflict and is rejected (never silently mixed).
    """
    def _norm(pair):
        return (pair[0].strip().lower() if pair and pair[0] else None,
                pair[1].strip().lower() if pair and pair[1] else None)

    top_pair = _canonical_pair("request", {"farm": item.farm, "plot": item.plot})
    cli_pair = _canonical_pair("climate_context", item.climate_context or {}) if item.climate_context else None
    irr_pair = _canonical_pair("irrigation", item.irrigation or {}) if item.irrigation else None
    supplied = [("climate_context", cli_pair), ("irrigation", irr_pair)]
    supplied = [(label, pair) for label, pair in supplied if pair is not None]
    if top_pair is not None:
        effective = top_pair
        norm_top = _norm(top_pair)
        for label, pair in supplied:
            if _norm(pair) != norm_top:
                raise ValueError(
                    f"{label} scope (farm={pair[0]!r}, plot={pair[1]!r}) conflicts with the "
                    f"request-level scope (farm={effective[0]!r}, plot={effective[1]!r})"
                )
        return effective
    if supplied:
        distinct = {_norm(pair) for _, pair in supplied}
        if len(distinct) > 1:
            descr = ", ".join(f"{label}: farm={pair[0]!r} plot={pair[1]!r}" for label, pair in supplied)
            raise ValueError(f"Conflicting farm/plot scopes supplied across components ({descr})")
        return supplied[0][1]
    return (None, None)


def _unassessed_ventilation(status: str, reason: str) -> dict[str, Any]:
    """No climate assessment: never imply state, faults, or movement authority."""
    return {"device": "ventilation", "mode": "recommendation_only",
            "status": status, "reason": reason, "decision": None,
            "state": None, "fault_assessment": None, "windows": {},
            "command": None, "executed": False, "simulation_only": True,
            "physical_vent_command": False, "actuation_enabled": False}


def _validate_climate_identity(item: WorkflowRequest) -> None:
    # Validate even if the climate cycle is skipped or history is missing.
    # A context is supplemental inputs, never a replacement for the selected
    # workflow identity. Scope conflicts are handled by _resolve_effective_scope.
    context = item.climate_context or {}
    for field in ("crop", "stage", "environment"):
        if field in context and context[field] != getattr(item, field):
            raise ValueError(f"climate_context cannot override selected {field}")


#: GC-G06-S02 CP00 (Central finding B6). The evaluation routes are classified with this
#: permission in ``services.g01.route_policy``; the middleware proves it is held somewhere
#: and this module binds it to the request's own authoritative scope.
WORKFLOW_EVALUATE_PERMISSION = "workflow:evaluate"


def _authorize_evaluation(actor, item: "WorkflowRequest") -> tuple:
    """Bind one workflow evaluation to the caller's authoritative farm/plot scope.

    The scope of a workflow travels in the *body*, so it is a claim, never a credential.
    Two refusals happen here, before any evaluation or durable effect:

    * no explicit scope -> 422 (an unscoped evaluation has no scope to be authorized in);
    * a scope the principal does not hold the evaluation permission for -> 403.

    The identity itself was already resolved from the session by the G01 route middleware
    and by ``api_scope.current_actor``; nothing here accepts a user, farm or role from the
    payload as identity.
    """
    from services.g01 import api_scope

    farm, plot = _resolve_effective_scope(item)
    if farm is None:
        # Legacy unscoped evaluation: there is no tenant scope to bind to, so the only
        # authorization available is the permission itself, held on at least one of the
        # principal's own memberships. No scope is derived and none is claimed; the
        # request is never admitted *as* another tenant.
        from services.g01.identity import AuthorizationDenied

        try:
            api_scope.authority().require_any(actor, WORKFLOW_EVALUATE_PERMISSION)
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return farm, plot
    api_scope.require_farm(actor, WORKFLOW_EVALUATE_PERMISSION, farm, plot)
    return farm, plot


def _result(item: WorkflowRequest) -> dict[str, Any]:
    if item.crop is not None:
        _crop_is_supported(item.crop, item.environment)
    effective_scope = _resolve_effective_scope(item)
    _validate_climate_identity(item)
    effective_farm, effective_plot = effective_scope

    scenario = item.scenario
    declared_plan = plan_for(item.environment, scenario)
    result: dict[str, Any] = {
        "workflow_version": "unified_v1",
        "scenario_id": f"{item.environment}:{scenario}:{item.crop or 'discovery'}",
        "environment": item.environment,
        "scenario": scenario,
        "input_compatibility": legacy_consumer_disposition(),
        "declared_execution_plan": declared_plan,
        "crop": item.crop,
        "data_sources": {
            "soil": "request_payload_unverified" if item.soil is not None else "missing",
            "weather": "request_payload" if item.weather is not None else "provider",
        },
        "safety": {"actuator_execution_performed": False, "pump_command_sent": False,
                   "automatic_treatment": False, "hardware_connected": False},
        "executed_components": [],
        "skipped_components": [],
    }
    if scenario in ("recommend_crop", "plant_selected_crop"):
        result["ventilation"] = _unassessed_ventilation(
            "not_applicable", "Ventilation is not evaluated during pre-planting.")
        payload = {"environment":item.environment, "soil": item.soil,
                   "target_crop":item.crop, "soil_type":item.soil_type,
                   "growing_medium":item.growing_medium,
                   "measurement_methods":item.measurement_methods,
                   "weather":item.weather,
                   "greenhouse_observations": item.greenhouse_observations,
                   "weather_source":item.weather_source,
                   "weather_region":item.weather_region,
                   "weather_latitude":item.weather_latitude,
                   "weather_longitude":item.weather_longitude,
                   "farm": effective_farm,
                   "plot": effective_plot,
                   "month":item.month,
                   "farm_region":item.farm_region,
                   "planting_date":item.planting_date,
                   "planting_intent":item.planting_intent,
                   "greenhouse_capability":item.greenhouse_capability}
        observations_stage = item.greenhouse_observations.get("stage") if isinstance(item.greenhouse_observations, dict) else None
        observations_period = item.greenhouse_observations.get("period") if isinstance(item.greenhouse_observations, dict) else None
        payload["stage"] = observations_stage
        payload["period"] = observations_period
        output = evaluate_preplanting(payload)
        result["pre_planting"] = output
        result["executed_components"] = ["rule1_team_soil_analysis", "rule2_team_crop_suitability"]
        result["skipped_components"] = ["rule3_control", "rule4_irrigation", "disease_model", "rule5_disease"]
        result["weather_assessment"] = output["context"]["weather_assessment"]
        # Caller-side honest record for the exposure block: never presented as
        # usable evidence when the block is excluded by the engine gate.
        result["weather_exposure"] = (output.get("context", {}).get("weather_assessment", {}) or {}).get("weather_exposure")
        # Optional validated greenhouse structural context — advisory only, never
        # an equipment assumption, never a substitute for indoor sensors.
        if item.environment == "greenhouse":
            result["greenhouse_structural_context"] = (output.get("context", {}) or {}).get("greenhouse_structural_context")
            result["greenhouse_heat_context"] = (output.get("context", {}) or {}).get("greenhouse_heat_context")
            if isinstance(item.greenhouse_observations, dict):
                result["greenhouse_observations"] = {
                    "received": sorted(item.greenhouse_observations),
                    "status": "advisory_inputs_for_suitability_not_monitoring",
                    "reason": "Greenhouse observations are evaluated as Rule 2 suitability criteria (pre-planting); "
                              "they are never monitoring decisions and never actuation inputs.",
                    "excluded_from_monitoring": True,
                }
        if item.environment == "open_field":
            candidate_crops = [item.crop] if item.crop else [r['crop_id'] for r in output['results']['rule2']['ranked_crops']]
            weather_reading = output.get("context", {}).get("weather_assessment", {})
            # Only a fresh, verified reading reaches the qualitative stress screen.
            # Stale, unverified, missing or failed weather is never screened as if current.
            screen_payload = None
            if (weather_reading.get("fresh") is True and weather_reading.get("usable_for_scoring") is True
                    and weather_reading.get("read") is not None):
                screen_payload = {"air_temperature_c": weather_reading.get("read")}
            weather_screen_output = screen_outdoor_weather(screen_payload, candidate_crops)
            if screen_payload is None and weather_reading.get("provider_status") not in (None, "missing"):
                weather_screen_output["reason"] = (
                    f"Not screened: weather status={weather_reading.get('provider_status')}; "
                    f"{weather_reading.get('reason') or 'unverified/stale reading; not screened as current'}"
                )
            # Carry the weather provenance honestly into the advisory screen.
            weather_screen_output["weather_provenance"] = weather_reading.get("provenance")
            weather_screen_output["weather_provider_status"] = (
                weather_reading.get("provider_status") or weather_reading.get("status"))
            result["outdoor_weather_risk_screen"] = weather_screen_output
            result["combined_advisory_ranking"] = provisional_combined_ranking(
                output["results"]["rule2"]["ranked_crops"], result["outdoor_weather_risk_screen"])
            # Qualitative stress-screening remains separate and unscientifically
            # uncalibrated; it is NOT a certified soil+weather suitability score.
            result["recommendation_limit"] = "Weather screening is qualitative and not a certified suitability score; Rule2's advisory score does not authorize planting"
        # M3-C: separate bounded nutrition assessment + texture advisory, exposed
        # honestly. Neither affects Rule 2 scoring; both are absent-by-default.
        result["nutrition_assessment"] = output.get("nutrition_assessment")
        result["soil_texture"] = output.get("soil_texture")
        # There are no verified crop-specific outdoor weather criteria in the
        # supplied profiles. Do not treat a partial score as planting clearance.
        result["planting_clearance"] = {
            "authorized": False,
            "status": "pending_full_environment_and_agronomic_validation",
            "reason": "Crop-specific weather/production thresholds are unverified or absent; ranking is advisory only.",
        }
        result["status"] = output["results"]["rule2"]["status"]
        result["weather_scored"] = bool(output.get("weather_scored"))
        result["weather_provisional"] = bool(output.get("weather_provisional"))
        result["actual_crop_recommendations"] = output.get("actual_crop_recommendations", [])
        # P0-C: effective season/region/trust/source exposure at the top level,
        # shared by all four pre-planting journeys (recommend/plant × open field/
        # greenhouse). Monitoring journeys never move crops here.
        season_block = (output.get("context", {}) or {}).get("season_region")
        if isinstance(season_block, dict):
            result["season_region"] = season_block
            result["effective_season"] = {
                "month": season_block.get("month"),
                "month_source": season_block.get("month_source"),
                "planting_date": season_block.get("planting_date"),
                "planting_intent": season_block.get("planting_intent"),
                "planting_date_source": season_block.get("planting_date_source"),
                "planting_intent_validation": season_block.get("planting_intent_validation"),
            }
            result["effective_region"] = {
                "farm_region": season_block.get("farm_region"),
                "farm_region_source": season_block.get("farm_region_source"),
                "farm_region_trusted": season_block.get("farm_region_trusted"),
            }
        result["recommendation_policy"] = "Advisory ranked selection, not a planting permit; profiles are provisional and unverified."
        # CP01(b) correspondence: pre-planting executes Rules 1 and 2 through the same reviewed
        # lifecycle, so it reports the same route as the monitoring branch.
        result["rule_routing"] = _routing_record("rule1", "rule2")
        if result["rule_routing"]["rule1"]["component_key"] is not None:
            result["rule1_routing"] = result["rule_routing"]["rule1"]
        # --- weather provenance + sourcing (honest) ---
        weather_assessment = output.get("context", {}).get("weather_assessment", {})
        result["weather_provenance"] = weather_assessment.get("provenance")
        result["weather_provider_status"] = weather_assessment.get("provider_status") or weather_assessment.get("status")
        result["scope"] = {"farm": effective_farm, "plot": effective_plot}
        effective_loc = weather_assessment.get("provenance", {}).get("effective_location") if isinstance(weather_assessment.get("provenance"), dict) else None
        result["weather_location"] = {
            # Effective location as resolved by the weather provider (P1-1),
            # with the request-reported values kept alongside for transparency.
            "latitude": (effective_loc or {}).get("latitude"),
            "longitude": (effective_loc or {}).get("longitude"),
            "region": (effective_loc or {}).get("region"),
            "farm": effective_farm,
            "plot": effective_plot,
            "location_source": (weather_assessment.get("provenance") or {}).get("location_source"),
            "request_latitude": item.weather_latitude,
            "request_longitude": item.weather_longitude,
            "request_region": item.weather_region,
        }
        # Honest provider status (not the score/not_scored flag used for the
        # ranking contract). Both signals are kept, clearly labeled.
        result["weather_provider_state"] = weather_assessment.get("provider_status") or weather_assessment.get("status")
        result["weather_provider_reason"] = weather_assessment.get("reason")
        result["data_sources"]["weather"] = (
            "request_payload" if item.weather is not None
            else f"provider:{weather_assessment.get('provider', 'unknown')}"
        )
        # --- recommendation contract: one explicit interpretation of the fields ---
        result["recommendation_contract"] = _recommendation_contract(
            environment=item.environment,
            weather_scored=result["weather_scored"],
            weather_provisional=result["weather_provisional"],
        )
        result["weather_suitability_scored"] = False
        result["no_final_crop_recommendation"] = True
        return result

    # == Existing crop. In both environments, soil may be supplied from the
    # 7-in-1 adapter; no reading is fabricated if absent. ==
    result["executed_components"] = []
    if item.soil is not None:
        payload = dict(item.soil)
        payload.update(environment=item.environment,
                       soil_type=item.soil_type or payload.get("soil_type"),
                       growing_medium=item.growing_medium or payload.get("growing_medium"))
        assessment_context = {"farm": effective_farm, "plot": effective_plot, "now": datetime.now(timezone.utc)}
        payload, excluded_nutrients = separate_optional_rule1_nutrients(payload, **assessment_context)
        payload, excluded_s1, excluded_texture = separate_optional_s1_evidence(payload, **assessment_context)
        try:
            guard_consumer_evidence("rule1", payload, _assessment_context=assessment_context)
        except EvidenceNotEligible as exc:
            result["soil_monitoring"] = {"status": "input_evidence_unavailable", "reason": str(exc),
                "execution_authorized": False,
                "input_compatibility": {"path": exc.path, "feature": exc.decision.consumer_feature,
                    "reasons": list(exc.decision.reasons), "dimensional_status": exc.decision.dimensional_status,
                    "method_status": exc.decision.method_status, "scope_status": exc.decision.scope_status,
                    "time_status": exc.decision.time_status, "quality_status": exc.decision.quality_status,
                    "provenance_status": exc.decision.provenance_status, "physical_model_eligible": False}}
            result["skipped_components"].extend(["rule1_incompatible_evidence", "nutrition_incompatible_evidence"])
            payload = None
        if payload is not None:
            rule1_payload = {key: value for key, value in payload.items()
                             if key not in ("nutrients", "particle_size")}
            rule1_key, _rule1_entry = selected("rule1")
            result["soil_monitoring"] = invoke("rule1", rule1_payload)
            result["rule1_routing"] = {"component_key": rule1_key,
                                       "route": "services.core_component_registry.invoke",
                                       "direct_module_import": False}
            result["soil_monitoring"]["input_compatibility"] = {
                **legacy_consumer_disposition(),
                "excluded_optional_measurements": [
                    {"path": "soil.measurements." + field, "status": "unavailable_not_used",
                     "reasons": list(decision.reasons), "dimensional_status": decision.dimensional_status,
                     "method_status": decision.method_status, "scope_status": decision.scope_status,
                     "time_status": decision.time_status, "quality_status": decision.quality_status,
                     "provenance_status": decision.provenance_status, "physical_model_eligible": False}
                    for field, decision in excluded_nutrients],
                "excluded_optional_evidence": s1_unavailable_summary(excluded_s1),
                "excluded_texture_evidence": s1_unavailable_summary(excluded_texture),
            }
            result["executed_components"].append("rule1_team_soil_analysis")
        # M3-C: structured per-nutrient provenance/eligibility + bounded nutrition
        # assessment (separate from Rule 2 suitability) and texture advisory.
        # Monitoring never re-runs pre-planting Rule 2 ranking; it only exposes
        # the optional bounded nutrition assessment and texture context.
        if payload is not None:
            nutrition_input = payload.get("nutrients")
            guard_consumer_evidence("nutrition", structured_nutrients=nutrition_input)
            _nutrition_fn, _nutrition_route = _active_rule1_auxiliary(
                "assess_nutrition", _pinned_assess_nutrition)
            result["rule1_auxiliary"] = {"nutrition": _nutrition_route}
            nutrition_result = _nutrition_fn(
                result["soil_monitoring"],
                structured_nutrients=nutrition_input,
                environment=item.environment,
                crop=item.crop,
                stage=item.stage,
                medium=payload.get("growing_medium"),
            )
            annotate_s1_nutrition_unavailability(nutrition_result, excluded_s1)
            result["nutrition_assessment"] = nutrition_result.get("nutrition_assessment")
            texture_input = {"soil_type": payload.get("soil_type"),
                             "growing_medium": payload.get("growing_medium"),
                             "particle_size": payload.get("particle_size")}
            guard_consumer_evidence("texture", texture_input)
            _texture_fn, _texture_route = _active_rule1_auxiliary(
                "analyze_texture", _pinned_analyze_texture)
            result["rule1_auxiliary"] = {**result.get("rule1_auxiliary", {}),
                                         "texture": _texture_route}
            result["soil_texture"] = ({"status": "input_evidence_unavailable", "classification": None,
                                       "input_compatibility": s1_unavailable_summary(excluded_texture)}
                                      if excluded_texture else _texture_fn(texture_input))
    else:
        result["soil_monitoring"] = {"status":"awaiting_7in1_soil_sensor_data"}
        result["skipped_components"].append("rule1_missing_soil_data")

    # External weather: advisory-only provenance for both environments. It is
    # NEVER treated as indoor/greenhouse observation or as planting clearance.
    _irrigation_farm = effective_farm
    _irrigation_plot = effective_plot
    weather_resolved = resolve_weather(
        item.weather if isinstance(item.weather, dict) else None,
        source=item.weather_source,
        region=item.weather_region,
        latitude=item.weather_latitude,
        longitude=item.weather_longitude,
        farm=_irrigation_farm,
        plot=_irrigation_plot,
    )
    advisory: dict = {
        "status": weather_resolved.get("status"),
        "read": weather_resolved.get("air_temperature_c"),
        "unit": weather_resolved.get("unit"),
        "source": weather_resolved.get("source"),
        "provider": weather_resolved.get("provider"),
        "fetched_at": weather_resolved.get("fetched_at"),
        "freshness_seconds": weather_resolved.get("freshness_s"),
        "unit_verified": weather_resolved.get("unit_verified"),
        "usable_for_scoring": bool(weather_resolved.get("usable_for_scoring")),
        "unit_source": weather_resolved.get("unit_source"),
        "provenance": weather_resolved.get("provenance"),
        "role": "advisory_external_not_planting_clearance",
        "reason": weather_resolved.get("reason"),
        "forecast_role": "advisory_external_not_planting_clearance",
        "forecast_is_advisory": True,
    }
    for optional_key in (
        "relative_humidity_pct",
        "precipitation_mm",
        "wind_speed_kmh",
        "units_detail",
        "forecast_horizon_hours",
        "forecast_completeness",
    ):
        if weather_resolved.get(optional_key) is not None:
            advisory[optional_key] = weather_resolved.get(optional_key)
    # Optional validated greenhouse-capability/structural context — advisory
    # only, never an equipment assumption, never a substitute for indoor sensors.
    if item.environment == "greenhouse":
        capability = _validate_gh_capability(item.greenhouse_capability)
        advisory["greenhouse_structural_context"] = _gh_structural_block(capability)
        advisory["greenhouse_capability_received"] = len(capability) > 0
        advisory["greenhouse_heat_context"] = _greenhouse_heat_block(item, weather_resolved)
    hourly = weather_resolved.get("hourly_forecast")
    if isinstance(hourly, list):
        advisory["hourly_forecast"] = hourly
        advisory["hourly_forecast_note"] = (
            "Initial 24-hour advisory forecast from the configured external weather source; "
            "not a planting clearance or suitability score."
        )
    if weather_resolved.get("hourly_units"):
        advisory["hourly_units"] = weather_resolved.get("hourly_units")
    result["weather_advisory"] = advisory
    result["data_sources"]["weather"] = (
        "request_payload" if item.weather is not None
        else f"provider:{weather_resolved.get('provider', 'unknown')}"
    )
    result["weather_provider_status"] = weather_resolved.get("status")
    result["weather_provenance"] = weather_resolved.get("provenance")
    result["scope"] = {"farm": _irrigation_farm, "plot": _irrigation_plot}
    effective_loc = weather_resolved.get("effective_location")
    prov_loc = (weather_resolved.get("provenance") or {}).get("effective_location")
    if effective_loc is None and isinstance(prov_loc, dict):
        effective_loc = prov_loc
    result["weather_location"] = {
        # Effective location as resolved by the weather provider (P1-1),
        # with the request-reported values kept alongside for transparency.
        "latitude": (effective_loc or {}).get("latitude"),
        "longitude": (effective_loc or {}).get("longitude"),
        "region": (effective_loc or {}).get("region"),
        "farm": _irrigation_farm,
        "plot": _irrigation_plot,
        "location_source": (weather_resolved.get("provenance") or {}).get("location_source"),
        "request_latitude": item.weather_latitude,
        "request_longitude": item.weather_longitude,
        "request_region": item.weather_region,
    }

    if item.environment == "open_field":
        result["ventilation"] = _unassessed_ventilation(
            "not_applicable", "Greenhouse ventilation is not applicable to open-field monitoring.")
        result["environment_monitoring"] = {
            "status": "weather_context_only_not_scored",
            "weather_received": item.weather is not None,
            "reason": "Monitoring does not re-score crop suitability; the weather advisory is informational only. Use the pre-planting workflow for suitability advisory.",
        }
        # Rule 4 is an independent declared branch: it is reported only via the
        # independent-rule4 block below (executed when irrigation inputs are
        # supplied, skipped_not_requested otherwise) — never declared in the
        # graph and simultaneously reported as unexecuted.
        result["skipped_components"].extend(["greenhouse_climate_model", "rule3_greenhouse"])
    elif item.run_climate_cycle:
        from api import app as api_module
        from api.app import CycleContext
        context = {"crop":item.crop, "stage":item.stage,"environment":"greenhouse",
                   "farm": effective_farm, "plot": effective_plot}
        context.update(item.climate_context or {})
        context.update(crop=item.crop, stage=item.stage, environment=item.environment,
                       farm=effective_farm, plot=effective_plot)
        cycle_context = CycleContext.model_validate(context)
        climate_scope_farm = context.get("farm")
        climate_scope_plot = context.get("plot")
        scope_buffer = api_module._buffer_for(climate_scope_farm, climate_scope_plot)
        if not scope_buffer.is_ready():
            result["environment_monitoring"] = {
                "status":"awaiting_six_cadenced_readings",
                "received":len(scope_buffer),
                "required":api_module.REQUIRED_READINGS,
                "scope":{"farm":climate_scope_farm,"plot":climate_scope_plot},
                "prediction_performed":False,
            }
            result["ventilation"] = _unassessed_ventilation(
                "awaiting_climate_history", "The climate cycle requires six cadenced readings; no ventilation assessment was performed.")
            result["skipped_components"].extend(["climate_model_missing_history", "rule3"])
        else:
            try:
                cycle = api_module.run_cycle(cycle_context)
            except HTTPException as exc:
                if not isinstance(exc, api_module.ClimateComponentUnavailable):
                    raise
                # A missing/incompatible optional model must not suppress the
                # separately evaluated irrigation and disease branches. A
                # failure may occur after inference began; do not claim that no
                # inference occurred, nor report a partial cycle as completed.
                result["environment_monitoring"] = {
                    "status": "climate_cycle_unavailable",
                    "reason": "Climate cycle did not complete; its inputs or model are unavailable or invalid.",
                    "cycle_status_code": exc.status_code,
                    "prediction_performed": None,
                    "scope": {"farm": climate_scope_farm, "plot": climate_scope_plot},
                }
                result["ventilation"] = _unassessed_ventilation(
                    "climate_cycle_unavailable", "The climate cycle did not complete; no movement is authorized.")
                result["skipped_components"].extend(["climate_cycle_not_completed", "rule3_cycle_not_completed"])
            else:
                result["environment_monitoring"] = cycle
                vent = (cycle.get("controllers") or {}).get("ventilation")
                result["ventilation"] = vent if isinstance(vent, dict) else _unassessed_ventilation(
                    "unavailable", "The cycle returned no ventilation assessment; no movement is authorized.")
                result["executed_components"].extend(["team_climate_model", "rule3_team_greenhouse"])
                if context.get("irrigation") is not None:
                    result["executed_components"].append("rule4_team_irrigation")
    else:
        result["ventilation"] = _unassessed_ventilation(
            "not_requested", "The climate cycle was not requested; no ventilation assessment was performed.")
        result["environment_monitoring"] = {
            "status":"climate_cycle_not_requested",
            "instructions":"Submit 6 valid five-minute readings using /api/v1/readings before requesting run_climate_cycle",
        }
        result["skipped_components"].extend(["climate_model", "rule3"])

    # --- independent Rule 4 evaluation (when its own inputs are supplied) ---
    # M3-D: the same common independent-Rule-4 entry point runs for open-field
    # and greenhouse monitoring. Open-field remains gated by simulation opt-in
    # (software-only); greenhouse retains the accepted production path.
    if item.irrigation is None:
        # Independent Rule 4 was not requested. This is NOT a climate-model gate.
        if "rule4_irrigation_not_requested" not in result.get("skipped_components", []):
            result["skipped_components"].append("rule4_irrigation_not_requested")
        result["rule4_independent"] = {"evaluated": False, "status": "not_requested",
                                       "reason": "No independent irrigation block was supplied; Rule 4 is independent of the climate model and Rule 3",
                                       "independent_of_climate_model": True,
                                       "pump_command_sent": False}
    else:
        try:
            rule4_out = _independent_rule4(item)
        except (EvidenceNotEligible, IrrigationInputError) as exc:
            rule4_out = {"evaluated": False, "status": "insufficient_data",
                         "reason": str(exc), "pump_command_sent": False,
                         "independent_of_climate_model": True}
        except IrrigationInternalError:
            raise
        except Exception as exc:
            # Only specifically validated caller errors above are public input
            # failures; other defects must not be surfaced as 422/insufficient.
            raise IrrigationInternalError("Unexpected irrigation service failure") from exc
        result["rule4_independent"] = rule4_out
        if rule4_out.get("evaluated"):
            if "rule4_team_irrigation" not in result["executed_components"]:
                result["executed_components"].append("rule4_team_irrigation")
        else:
            result["skipped_components"].append("rule4_irrigation_insufficient_inputs")

    # Monitoring climate inference consumes the 6-sample validated /readings
    # buffer. Optional one-off pre-planting observations are NOT a substitute;
    # report them explicitly rather than silently ignoring a submitted input.
    if item.environment == "greenhouse" and item.greenhouse_observations is not None:
        result["supplementary_observations"] = {
            "status": "received_not_used_for_monitoring_decisions",
            "fields_received": sorted(item.greenhouse_observations),
            "reason": "Submit six 5-minute readings through /api/v1/readings for the greenhouse climate model. The greenhouse_observations field is for pre-planting Rule 2 suitability, not Rule 3/4 monitoring.",
            "structural_context": "Outdoor weather and greenhouse-capability context are advisory only; indoor sensor readings remain authoritative and no equipment is assumed to exist.",
        }
    result["disease_monitoring"] = {
        "status": "awaiting_leaf_image",
        "image_endpoint": "/api/v1/disease/predict",
        "combined_monitor_endpoint": "/api/v1/workflow/monitor",
    }
    if item.disease_model_version is not None:
        result["disease_monitoring"]["requested_model_version"] = item.disease_model_version
    if "disease_model_no_image" not in result["skipped_components"]:
        result["skipped_components"].extend(["disease_model_no_image", "rule5_no_prediction"])
    result["status"] = "monitoring_partial_without_image"
    return result


@router.post("/evaluate")
def evaluate_workflow(payload: WorkflowRequest,
                      actor=Depends(api_scope.current_actor)):
    """Six scenario groups; 10 concrete crop/environment acceptance cases.

    GC-G06-S02 CP00: this route requires a verified session, a held evaluation permission
    and an authoritative farm/plot scope (see ``_authorize_evaluation``).
    """
    try:
        _authorize_evaluation(actor, payload)
        return _result(payload)
    except HTTPException:
        raise
    except IrrigationInternalError as exc:
        raise HTTPException(status_code=500, detail="Internal irrigation service failure") from exc
    except (ValueError,WorkflowGraphError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


@router.post("/monitor")
async def monitor_with_optional_image(
    request_json: str = Form(...),
    file: UploadFile | None = File(None),
    actor=Depends(api_scope.current_actor),
):
    """Single monitoring response with optional real disease-model inference.

    request_json must match WorkflowRequest with monitor_existing_crop scenario.
    Calls the existing V1.5 disease endpoint function rather than re-implementing
    preprocessing, confidence gates, guidance mapping or model version selection.
    """
    try:
        data = json.loads(request_json)
        payload = WorkflowRequest.model_validate(data)
        if payload.scenario != "monitor_existing_crop":
            raise ValueError("Multipart monitor only accepts monitor_existing_crop")
        _authorize_evaluation(actor, payload)
        response = _result(payload)
    except IrrigationInternalError as exc:
        raise HTTPException(status_code=500, detail="Internal irrigation service failure") from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    if file is None:
        return response
    from agrisense.api import disease_predict, DiseaseComponentUnavailable
    from agrisense.registry import CROPS as DISEASE_MODEL_CROPS

    def disease_unavailable(reason):
        response["disease_monitoring"] = {
            "status": "disease_inference_unavailable",
            "image_received": True,
            "image_validation": "not_established",
            "prediction": None,
            "rule5_guidance": None,
            "reason": reason,
        }
        response["skipped_components"] = [x for x in response["skipped_components"]
                                          if x not in ("disease_model_no_image", "rule5_no_prediction")]
        response["skipped_components"].extend(["disease_model_unavailable", "rule5_no_prediction"])
        response["status"] = "monitoring_partial_disease_unavailable"
        return response

    if payload.crop not in DISEASE_MODEL_CROPS:
        # Do not hide an explicitly invalid MIME type or a requested model
        # version behind the optional-component degradation response.
        if file.content_type not in ('image/jpeg', 'image/png', 'application/octet-stream'):
            raise HTTPException(415, 'Content type must be image/jpeg or image/png')
        if payload.disease_model_version is not None:
            raise HTTPException(422, 'No disease model is registered for this crop and requested version.')
        return disease_unavailable("No disease model is registered for this crop; no fallback model was selected.")
    try:
        result = await disease_predict(file=file, crop_type=payload.crop,
                                       stage=payload.stage, setting=payload.environment,
                                       model_version=payload.disease_model_version)
    except HTTPException as exc:
        if not isinstance(exc, DiseaseComponentUnavailable):
            raise
        # Inference and/or guidance may have failed after validation; receipt
        # alone cannot be reported as image validity or a prediction.
        return disease_unavailable("Disease inference or guidance did not complete; unrelated monitoring remains available.")
    response["disease_monitoring"] = result
    response["executed_components"].extend(["disease_model", "rule5_disease"])
    response["skipped_components"] = [x for x in response["skipped_components"]
                                       if x not in ("disease_model_no_image", "rule5_no_prediction")]
    response["status"] = "monitoring_with_disease_result"
    # Rule 5 may request an environmental review for a humidity-associated
    # disease. This is a one-way, non-actuating advisory handoff: it must never
    # inject a new Rule 3/4 device command or treat one RH reading as proof.
    rule5_details = result.get("rule_5", {}).get("details", {})
    note = rule5_details.get("note")
    if isinstance(note, dict) and note.get("advisory_only") is True and note.get("to_decision_engine"):
        climate = response.get("environment_monitoring", {})
        response["disease_environment_advisory"] = {
            "signal": note["to_decision_engine"],
            "status": "advisory_review_only",
            "environment_status": climate.get("status", "unavailable"),
            "source": "unconfirmed_disease_image_hypothesis",
            "single_rh_reading_is_not_diagnostic": True,
            "actuator_request_generated": False,
            "requires_independent_sensor_and_agronomic_review": True,
        }
    return response
