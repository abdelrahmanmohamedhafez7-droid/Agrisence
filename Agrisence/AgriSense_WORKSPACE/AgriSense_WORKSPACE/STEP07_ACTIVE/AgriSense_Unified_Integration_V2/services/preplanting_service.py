"""Orchestrates the pre-planting workflow without ML inference or actuators."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from services.core_component_registry import invoke
from preprocessing.feature_compatibility import (guard_consumer_evidence, legacy_consumer_disposition,
                                                 separate_optional_rule1_nutrients, separate_optional_s1_evidence,
                                                 s1_unavailable_summary, annotate_s1_nutrition_unavailability)
from services.weather_provider import resolve_weather, WeatherProviderError, load_farm_locations
from rules.greenhouse_observations import OBSERVATION_BOUNDS, validate_observation_payload
from services.greenhouse_structural_context import (
    validate_greenhouse_capability, greenhouse_structural_context_block,
    greenhouse_outdoor_heat_context,
)

def analyze_soil(*args, **kwargs):
    guard_consumer_evidence("rule1", *args, **kwargs)
    return invoke("rule1", *args, **kwargs)

def evaluate_crops(*args, **kwargs):
    guard_consumer_evidence("rule2", *args, **kwargs)
    return invoke("rule2", *args, **kwargs)
from rules.profile_validator import validate_profile_file
from rules.backend_adapter import _load_profile_data
from rules.rule2_comprehensive import _season_region_block as _engine_season_region_block
from rules.nutrition_assessment import assess_nutrition
from rules.soil_texture import analyze_texture

# Required core fields determine pre-planting completeness; optional fields
# (salinity/TDS and nutrient registers) never force "partial" on their own.
_REQUIRED_CORE_FIELDS = ("ph", "ec", "soil_moisture", "soil_temperature")
_OPTIONAL_AUX_FIELDS = ("salinity", "tds", "nitrogen", "phosphorus", "potassium")


def _validate_greenhouse_selectors(observations: dict, profile_data: dict,
                                   target_crop: str | None) -> None:
    """Validate provided selectors against enabled greenhouse profiles.

    Missing selectors remain allowed for a partial assessment. Do not assume
    every configured crop supports the same stage/period vocabulary.
    """
    profiles = profile_data.get("crops", {})
    if target_crop is not None:
        profiles = {target_crop: profiles[target_crop]} if target_crop in profiles else {}
    stage_options = set()
    period_options = set()
    for crop in profiles.values():
        if crop.get("metadata", {}).get("enabled", True) is not True:
            continue
        if "greenhouse" not in crop.get("supported_environments", []):
            continue
        requirements = crop.get("environments", {}).get("greenhouse", {}).get("environmental_requirements", {})
        stages = requirements.get("air", {})
        if not isinstance(stages, dict):
            continue
        stage_options.update(stages)
        for period_map in stages.values():
            if isinstance(period_map, dict):
                period_options.update(period_map)
    stage, period = observations.get("stage"), observations.get("period")
    if stage is not None and (not isinstance(stage, str) or
                              not stage.strip() or (stage_options and stage not in stage_options)):
        raise ValueError(f"Unknown greenhouse stage {stage!r}; accepted stages: {sorted(stage_options)}")
    if period is not None and (not isinstance(period, str) or
                               not period.strip() or (period_options and period not in period_options)):
        raise ValueError(f"Unknown greenhouse period {period!r}; accepted periods: {sorted(period_options)}")



def _parse_planting_date(value):
    """Parse an ISO-8601 date (YYYY-MM-DD). Returns a date object or None."""
    if isinstance(value, str) and value.strip():
        try:
            from datetime import date as _date
            return _date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def _resolve_season_context(payload: dict) -> dict:
    """Trusted farm geography/local date over arbitrary unverified user text.

    Priority (documented):
      1. Trusted, application-configured farm location (config/farm_locations.json):
         a trusted per-farm timezone drives the LOCAL month; a trusted per-farm
         region drives the farm region. This is preferred over any request-declared
         text. A caller-supplied future planting date is honoured as an explicit,
         documented fact and its LOCAL calendar month drives the season check; it
         is never treated as an observed/trusted fact of its own.
      2. Otherwise, the request-declared month/region/planting_date is used but
         honestly labelled as "caller_declared_unverified" (never silently treated
         as trusted).
    Returns {"month": int|None, "farm_region": str|None, "month_source": str|None,
             "farm_region_source": str|None, "farm_region_trusted": bool,
             "planting_date": str|None, "planting_intent": str|None,
             "planting_date_source": str|None, "planting_month": int|None,
             "planting_month_source": str|None}.
    """
    from datetime import date as _date
    from datetime import datetime as _dt
    now_utc = datetime.now(timezone.utc)
    farm = str(payload.get("farm") or payload.get("farm_name") or "").strip().lower() or None
    # P1-1: resolve the trusted farm config from the SAME configured path the
    # weather provider uses (AGRISENCE_FARM_LOCATIONS), so season/region and
    # weather location resolution read identical trusted configuration. An
    # invalid/absent configuration is honest: no trusted farm is assumed.
    _farm_locations_path = None
    try:
        from services.weather_config import from_env as _from_weather_env
        _cfg = _from_weather_env()
        _farm_locations_path = _cfg.farm_locations_path
    except Exception:
        _farm_locations_path = None
    trusted = None
    if farm:
        try:
            trusted = load_farm_locations(_farm_locations_path).get(farm)
        except Exception:
            trusted = None

    trusted_tz = (trusted or {}).get("timezone") if isinstance(trusted, dict) else None
    trusted_region = (trusted or {}).get("region") if isinstance(trusted, dict) else None

    # --- planting date / intent (distinguish future planting from current) ---
    # Calendar intent is derived from the TRUSTED farm-local calendar context,
    # never from an unverified caller label. A trusted farm timezone drives the
    # LOCAL today; without one, the date is caller-declared and labelled unverified.
    from zoneinfo import ZoneInfo as _ZoneInfo
    local_today = None
    if trusted and trusted_tz:
        try:
            local_today = now_utc.astimezone(_ZoneInfo(trusted_tz)).date()
        except Exception:
            local_today = None
    if local_today is None:
        local_today = now_utc.date()
    local_date_source = "trusted_farm_timezone" if (trusted and trusted_tz) else "utc_fallback_unverified"

    planting_date_raw = payload.get("planting_date")
    planting_date = _parse_planting_date(planting_date_raw)
    planting_date_source = None
    planting_date_valid = False
    if planting_date is not None:
        planting_date_valid = True
        planting_date_source = ("trusted_farm_timezone_planting_date"
                               if (trusted and trusted_tz) else "caller_declared_unverified")
    planting_month = None
    planting_month_source = None
    calendar_intent = None
    if planting_date is not None:
        # Planting date is a LOCAL calendar date on the farm (a calendar month,
        # not a UTC instant). A trusted farm timezone confirms the local day;
        # the month itself is the calendar month of the given date.
        planting_month = int(planting_date.month)
        planting_month_source = "planting_date"
        if planting_date > local_today:
            calendar_intent = "future_planting"
        elif planting_date < local_today:
            calendar_intent = "past_planting"
        else:
            calendar_intent = "current_planting"

    # --- intent validation (P1-3): never silently pass a past date off as a
    # genuine future establishment. The caller's label is honest evidence, but
    # the trusted calendar context is authoritative. ---
    caller_intent_raw = payload.get("planting_intent")
    caller_intent = caller_intent_raw.strip().lower() if isinstance(caller_intent_raw, str) and caller_intent_raw.strip() else None
    intent_validation = {
        "caller_intent": caller_intent,
        "calendar_intent": calendar_intent,
        "local_today": local_today.isoformat(),
        "local_date_source": local_date_source,
        "consistent": True,
        "mismatch_reason": None,
        "effective_intent": None,
        "intent_source": None,
    }
    if calendar_intent is not None and caller_intent is not None:
        if caller_intent == calendar_intent:
            intent_validation["consistent"] = True
            intent_validation["effective_intent"] = caller_intent
            intent_validation["intent_source"] = "caller_declared_matches_calendar"
        elif caller_intent == "monitoring":
            # Monitoring an established crop is date-agnostic by definition.
            intent_validation["consistent"] = True
            intent_validation["effective_intent"] = "monitoring"
            intent_validation["intent_source"] = "caller_declared_monitoring"
            intent_validation["mismatch_reason"] = None
        elif caller_intent == "perennial_establishment" and calendar_intent in ("past_planting", "current_planting"):
            # Established perennial context: date is not in the future, so NOT a
            # genuine future establishment. Keep the caller's perennial intent
            # but state explicitly that the date is not a future date.
            intent_validation["consistent"] = False
            intent_validation["effective_intent"] = "perennial_establishment"
            intent_validation["intent_source"] = "caller_declared_perennial_past_date"
            intent_validation["mismatch_reason"] = (
                f"Perennial establishment date {planting_date.isoformat()} is not in the future "
                f"(local today is {local_today.isoformat()}); treated as established/monitoring context, "
                "never as genuine future establishment.")
        elif caller_intent == "perennial_establishment":
            # future date + perennial establishment: genuine future establishment.
            intent_validation["consistent"] = True
            intent_validation["effective_intent"] = "perennial_establishment"
            intent_validation["intent_source"] = "caller_declared_perennial_matches_calendar"
        else:
            # Any other mismatch: the calendar context wins. The caller label is
            # recorded honestly but is never allowed to make an inconsistent date
            # look like a different establishment phase.
            mismatch_notes = {
                ("past_planting", "future_planting"): "past date explicitly labeled future_planting is NOT genuine future establishment",
                ("future_planting", "past_planting"): "future date explicitly labeled past_planting contradicts the declared calendar",
                ("current_planting", "future_planting"): "current date explicitly labeled future_planting contradicts the declared calendar",
                ("current_planting", "past_planting"): "current date explicitly labeled past_planting contradicts the declared calendar",
                ("future_planting", "current_planting"): "future date explicitly labeled current_planting contradicts the declared calendar",
                ("past_planting", "current_planting"): "past date explicitly labeled current_planting contradicts the declared calendar",
                ("future_planting", "perennial_establishment"): "future date labeled perennial_establishment is a future establishment, not a current planting",
                ("past_planting", "perennial_establishment"): "past date labeled perennial_establishment is not a future establishment",
            }
            note = mismatch_notes.get((calendar_intent, caller_intent),
                                      f"caller intent {caller_intent!r} contradicts calendar-derived intent {calendar_intent!r}")
            intent_validation["consistent"] = False
            intent_validation["effective_intent"] = calendar_intent
            intent_validation["intent_source"] = "calendar_context_overrides_caller_label"
            intent_validation["mismatch_reason"] = (
                f"Planting date {planting_date.isoformat()} ({calendar_intent}) cannot be reported as {caller_intent}; {note}.")
    elif calendar_intent is None:
        # No planting date: intent label is honestly unknown/unverifiable. Never
        # invent a future-establishment claim.
        intent_validation["effective_intent"] = caller_intent
        intent_validation["intent_source"] = "caller_declared_no_date" if caller_intent else None
        intent_validation["consistent"] = False if caller_intent else True
        intent_validation["mismatch_reason"] = (
            "No planting_date declared; caller intent label is unverified and cannot confirm establishment phase.") if caller_intent else None
    elif caller_intent is None:
        intent_validation["consistent"] = True
        intent_validation["effective_intent"] = calendar_intent
        intent_validation["intent_source"] = "calendar_derived_no_caller_label"

    intent = intent_validation["effective_intent"]

    # --- effective month: planting date (explicit) > trusted local current > caller ---
    month_source = None
    month = None
    if planting_date_valid:
        month = planting_month
        month_source = planting_month_source  # "planting_date"
    else:
        if trusted and trusted_tz:
            try:
                from zoneinfo import ZoneInfo
                month = now_utc.astimezone(ZoneInfo(trusted_tz)).month
                month_source = "trusted_farm_timezone"
            except Exception:
                month = None
                month_source = None
        if month is None:
            caller_month = payload.get("month")
            if isinstance(caller_month, int) and 1 <= caller_month <= 12:
                month = caller_month
                month_source = "caller_declared_unverified"

    farm_region = None
    farm_region_source = None
    if trusted and trusted_region:
        farm_region = str(trusted_region).strip().lower() or None
        farm_region_source = "trusted_farm_config"
    else:
        caller_region = payload.get("farm_region")
        if isinstance(caller_region, str) and caller_region.strip():
            farm_region = caller_region.strip().lower()
            farm_region_source = "caller_declared_unverified"

    return {
        "month": month,
        "farm_region": farm_region,
        "month_source": month_source,
        "farm_region_source": farm_region_source,
        "farm_region_trusted": bool(trusted and trusted_region),
        "planting_date": planting_date_raw if planting_date_valid else None,
        "planting_intent": intent,
        "planting_date_source": planting_date_source if planting_date_valid else None,
        "planting_month": planting_month,
        "planting_month_source": planting_month_source,
        "planting_intent_validation": intent_validation,
    }


# Exposure-block per-field record: the fields that feed the derived exposure
# screen. The record is honest even when the block is excluded by the engine.
_EXPOSURE_FIELDS = ("weather_exposure", "hourly_forecast", "forecast_exposure",
                    "precipitation_mm", "wind_speed_kmh", "relative_humidity_pct")


def _exposure_block_record(rule2: dict, environment: str) -> dict:
    """Build the caller-side per-field record for the exposure block.

    Honest by construction: every received-but-ineligible sub-field is
    reported as excluded with the same central eligibility gate the engine
    uses. Never substitutes stale/unverified weather as usable evidence.
    """
    try:
        ranked = (rule2 or {}).get("ranked_crops") or []
        excluded_rows = (rule2 or {}).get("excluded") or []
    except Exception:
        ranked, excluded_rows = [], []
    top = ranked[0] if ranked else (excluded_rows[0] if excluded_rows else None)
    prov = (top or {}).get("field_provenance") or None
    if not isinstance(prov, dict):
        prov = {}
    per_field = {}
    for field in _EXPOSURE_FIELDS:
        entry = prov.get(field)
        if isinstance(entry, dict):
            per_field[field] = {
                "presence": entry.get("presence"),
                "applicability": entry.get("applicability"),
                "reason": entry.get("reason"),
            }
        else:
            per_field[field] = None
    exposure = (top or {}).get("weather_exposure")
    engine_sub = None
    if isinstance(exposure, dict):
        engine_sub = exposure.get("subfield_eligibility") if isinstance(exposure.get("subfield_eligibility"), dict) else None
        derived = True
        status = exposure.get("status")
        flags = exposure.get("flags")
        reason = ("Derived from validated fresh weather; advisory only, never a planting clearance."
                  if environment == "open_field" else
                  "Derived as advisory outdoor context for a greenhouse; never an indoor substitute, never a decision modifier.")
    else:
        derived = False
        status = None
        flags = None
        reason = ("Exposure block excluded: no usable fresh weather (stale/unverified/missing/invalid/future-dated) — "
                  "never re-screened from stale or unverified readings.")
    # Per-field honesty with the ENGINE's actual evaluated inputs: every
    # recorded per-field entry carries the engine's own subfield eligibility,
    # so the caller record and the engine's scored/advisory inputs cannot
    # disagree about which sub-fields were usable.
    for field, entry in per_field.items():
        if not isinstance(entry, dict):
            continue
        engine_entry = (engine_sub or {}).get(field) if isinstance(engine_sub, dict) else None
        entry["engine_eligible"] = bool(engine_entry.get("eligible")) if isinstance(engine_entry, dict) else None
        entry["engine_reason"] = engine_entry.get("reason") if isinstance(engine_entry, dict) else None
    humidity_advisory = None
    if isinstance(exposure, dict) and isinstance(exposure.get("humidity_advisory"), str):
        humidity_advisory = exposure.get("humidity_advisory")
    return {
        "derived": derived,
        "status": status,
        "flags": flags,
        "applicability": "contextual_modifier" if (derived and environment == "open_field") else ("informational_only" if derived else "not_applicable"),
        "reason": reason,
        "humidity_advisory": humidity_advisory,
        "excluded_fields": [f for f, v in per_field.items() if v and v.get("applicability") == "invalid_or_stale"],
        "per_field": per_field,
    }


def _service_season_region_block(profile_data: dict, environment: str, target_crop,
                                season_context: dict) -> dict:
    """Service-level season/region advisory block.

    Season and region are ACTIVE contextual factors, never scored inputs, and
    never planting clearances. This block applies the same declared-metadata
    policy as the engine (_season_region_block) for the target/selected crop,
    using ONLY metadata declared in the profile (preferred_months /
    supported_regions) and the resolved context (month / farm_region from the
    trusted farm config when available, else caller-declared and honestly
    labelled "caller_declared_unverified"). No weather, forecast or
    current-day observation is used to infer season suitability.
    """
    crops = profile_data.get("crops", {}) if isinstance(profile_data, dict) else {}
    target = target_crop if target_crop in crops else None
    crop_ids = [target] if target else list(crops)
    advisories = []
    per_crop = {}
    for crop_id in crop_ids:
        crop = crops.get(crop_id)
        if not isinstance(crop, dict):
            continue
        if crop.get("metadata", {}).get("enabled", True) is not True:
            continue
        if environment not in crop.get("supported_environments", []):
            continue
        meta = crop.get("metadata", {}) if isinstance(crop.get("metadata"), dict) else {}
        ctx = {"month": season_context.get("month"),
               "farm_region": season_context.get("farm_region"),
               "month_source": season_context.get("month_source"),
               "farm_region_source": season_context.get("farm_region_source"),
               "farm_region_trusted": season_context.get("farm_region_trusted"),
               "planting_date": season_context.get("planting_date"),
               "planting_intent": season_context.get("planting_intent"),
               "planting_intent_validation": season_context.get("planting_intent_validation")}
        sr = _engine_season_region_block(meta, ctx)
        per_crop[crop_id] = {"season": sr.get("season"), "region": sr.get("region")}
        for advisory in sr.get("advisories", []):
            advisories.append(f"{crop_id}: {advisory}")
    month = season_context.get("month")
    farm_region = season_context.get("farm_region")
    return {"policy": "Season/region are contextual, advisory, never planting clearances. They are compared only against declared crop metadata; an unverified/absent month/region never silently marks any crop suitable.",
            "month": month, "farm_region": farm_region,
            "month_source": season_context.get("month_source"),
            "farm_region_source": season_context.get("farm_region_source"),
            "farm_region_trusted": season_context.get("farm_region_trusted"),
            "planting_date": season_context.get("planting_date"),
            "planting_intent": season_context.get("planting_intent"),
            "planting_intent_validation": season_context.get("planting_intent_validation"),
            "planting_date_source": season_context.get("planting_date_source"),
            "planting_month": season_context.get("planting_month"),
            "planting_month_source": season_context.get("planting_month_source"),
            "per_crop": per_crop, "advisories": advisories}


def evaluate_preplanting(payload: dict, profile_file: str | Path | None = None) -> dict:
    """Evaluate the pre-planting workflow.

    Weather resolution: an explicitly injected `weather` object wins (with
    provenance); otherwise a caller-configured provider (e.g. the explicit
    fixture provider) is consulted. Provider failure is never fabricated.
    Stale, invalid, missing or failed weather is reported honestly and is
    never scored. With neither an injected payload nor a configured source,
    weather is reported as unavailable (nothing is silently substituted).
    """
    excluded_nutrients = ()
    excluded_s1 = ()
    excluded_texture = ()
    if isinstance(payload, dict):
        assessment_context = {"farm": payload.get("farm") or payload.get("farm_name"),
                              "plot": payload.get("plot") or payload.get("plot_name"),
                              "now": datetime.now(timezone.utc)}
        soil, excluded_nutrients = separate_optional_rule1_nutrients(payload.get("soil"), **assessment_context)
        soil, excluded_s1, excluded_texture = separate_optional_s1_evidence(soil, **assessment_context)
        if excluded_nutrients or excluded_s1 or excluded_texture:
            payload = {**payload, "soil": soil}
        guard_consumer_evidence("rule1", payload.get("soil"), _assessment_context=assessment_context)
        guard_consumer_evidence("rule2", environmental_observations=payload.get("greenhouse_observations"), weather=payload.get("weather"), _assessment_context=assessment_context)
    guard_consumer_evidence("preplanting", payload)
    environment = payload.get("environment")
    if environment not in {"open_field", "greenhouse"}:
        raise ValueError("environment must be 'open_field' or 'greenhouse'")
    soil_payload = payload.get("soil")
    if not isinstance(soil_payload, dict):
        raise ValueError("soil object is required")
    soil_payload = {**soil_payload, "environment": environment,
                    "soil_type": payload.get("soil_type", soil_payload.get("soil_type")),
                    "growing_medium": payload.get("growing_medium", soil_payload.get("growing_medium"))}
    medium = soil_payload.get("growing_medium")
    if medium is not None and (not isinstance(medium, str) or not medium.strip()):
        raise ValueError("growing_medium must be a non-empty string when provided")
    soil_type = soil_payload.get("soil_type")
    if soil_type is not None and (not isinstance(soil_type, str) or not soil_type.strip()):
        raise ValueError("soil_type must be a non-empty string when provided")
    # Rule 1 ignores nutrition and texture records: pass only its own view.
    rule1_payload = {key: value for key, value in soil_payload.items()
                     if key not in ("nutrients", "particle_size")}
    soil_result = analyze_soil(rule1_payload)
    path = profile_file or Path(__file__).resolve().parents[1] / "config" / "profiles_dynamic_draft.json"
    validation = validate_profile_file(path)
    if not validation.get("valid"):
        raise ValueError(f"Crop profiles failed validation: {validation.get('errors', [])}")
    profile_data = _load_profile_data(path)
    # Validate the medium against declared crop/environment capabilities. Soil
    # texture remains descriptive because this profile schema has no controlled
    # soil-texture vocabulary or calibrated texture-specific thresholds.
    if medium is not None:
        enabled_media = set()
        for crop in profile_data.get("crops", {}).values():
            if crop.get("metadata", {}).get("enabled", True) is not True:
                continue
            env_profile = crop.get("environments", {}).get(environment, {})
            enabled_media.update(env_profile.get("allowed_media", []))
        if medium not in enabled_media:
            raise ValueError(f"Unknown or unsupported growing_medium '{medium}' for {environment}; accepted values: {sorted(enabled_media)}")
    # --- external weather resolution (never fabricated) ---
    weather_requested = payload.get("weather")
    weather_source = payload.get("weather_source")
    weather_region = payload.get("weather_region")
    weather_resolved = resolve_weather(
        weather_requested if isinstance(weather_requested, dict) else None,
        source=weather_source,
        region=weather_region,
        latitude=payload.get("weather_latitude"),
        longitude=payload.get("weather_longitude"),
        farm=payload.get("farm") or payload.get("farm_name"),
        plot=payload.get("plot") or payload.get("plot_name"),
    )
    # B2 — provider-resolved weather must reach Rule 2 even when no explicit
    # request-level weather object exists. Both environments receive it; Rule 2
    # scores open-field weather and classifies greenhouse outdoor weather as
    # advisory context only (never an indoor substitute, never scored).
    # - a request payload carrying provenance (timestamp/fetched_at or explicit
    #   authoritative status) is normalized and passed as the fully-validated
    #   resolved dict; stale/unverified/invalid/failed evidence is reported as
    #   an honest insufficient-data criterion, never as a verified score;
    # - a raw legacy numeric payload carrying NO provenance is passed through
    #   unchanged so Rule 2 applies the documented legacy provisional path
    #   (explicitly labeled provisional, NEVER a verified current suitability
    #   measurement);
    # - a fixture/http provider resolution (no explicit request object at all)
    #   is passed as the resolved dict so the provider evidence is scored when
    #   eligible.
    if isinstance(weather_requested, dict):
        has_provenance = (
            weather_requested.get("fetched_at") is not None
            or weather_requested.get("timestamp") is not None
            or weather_requested.get("status") is not None
        )
        weather_payload_for_rule2 = weather_resolved if has_provenance else weather_requested
    else:
        # Provider resolution (fixture/http) or honest missing/failure — forwarded
        # so Rule 2 can classify it honestly for both environments.
        weather_payload_for_rule2 = weather_resolved

    observations = payload.get("greenhouse_observations")
    if environment == "greenhouse" and observations is not None:
        if not isinstance(observations, dict):
            raise ValueError("greenhouse_observations must be an object")
        unknown = set(observations) - set(OBSERVATION_BOUNDS) - {"stage", "period"}
        if unknown:
            raise ValueError(f"Unknown greenhouse observation fields: {sorted(unknown)}")
        validate_observation_payload(observations)
        _validate_greenhouse_selectors(observations, profile_data, payload.get("target_crop"))
    # Optional validated greenhouse-capability/structural context — never an
    # assumed capability, never a substitute for indoor sensors.
    greenhouse_capability = validate_greenhouse_capability(
        payload.get("greenhouse_capability")) if environment == "greenhouse" else None
    if environment != "greenhouse" and payload.get("greenhouse_capability") is not None:
        raise ValueError("greenhouse_capability is valid for greenhouse environments only")
    season_context = _resolve_season_context(payload)
    rule2 = evaluate_crops(profile_data, environment=environment, soil_result=soil_result,
                           target_crop=payload.get("target_crop"),
                           measurement_methods=payload.get("measurement_methods"),
                           environmental_observations=observations if environment == "greenhouse" else None,
                           # B2: provider-resolved weather (fixture/http) is forwarded
                           # for BOTH environments; the engine scores open-field
                           # weather and classifies greenhouse outdoor weather as
                           # advisory context only (never an indoor substitute).
                           weather=weather_payload_for_rule2,
                           stage=payload.get("stage") or (observations.get("stage") if isinstance(observations, dict) else None),
                           period=payload.get("period") or (observations.get("period") if isinstance(observations, dict) else None),
                           # B4: trusted farm geography/local date (or honestly
                           # labelled caller-declared context) propagated to Rule2.
                           context={"month": season_context.get("month"),
                                     "farm_region": season_context.get("farm_region"),
                                     "month_source": season_context.get("month_source"),
                                     "farm_region_source": season_context.get("farm_region_source"),
                                     "farm_region_trusted": season_context.get("farm_region_trusted"),
                                     "planting_date": season_context.get("planting_date"),
                                     "planting_intent": season_context.get("planting_intent"),
                                     "planting_date_source": season_context.get("planting_date_source"),
                                     "planting_intent_validation": season_context.get("planting_intent_validation")})
    # --- M3-C: structured nutrient provenance/eligibility + bounded nutrition assessment ---
    # (structured nutrient entries live on the soil payload; Rule 1 never re-enters them)
    # Soil texture advisory is optional context; absence never blocks evaluation.
    nutrition_input = soil_payload.get("nutrients")
    guard_consumer_evidence("nutrition", structured_nutrients=nutrition_input)
    nutrition_assessment = assess_nutrition(
        soil_result,
        structured_nutrients=nutrition_input,
        environment=environment,
        crop=payload.get("target_crop"),
        stage=payload.get("stage"),
        medium=medium,
    )
    annotate_s1_nutrition_unavailability(nutrition_assessment, excluded_s1)
    texture_input = {"soil_type": soil_payload.get("soil_type"),
                     "growing_medium": soil_payload.get("growing_medium"),
                     "particle_size": soil_payload.get("particle_size")}
    guard_consumer_evidence("texture", texture_input)
    soil_texture = ({"status": "input_evidence_unavailable", "classification": None,
                     "input_compatibility": s1_unavailable_summary(excluded_texture)}
                    if excluded_texture else analyze_texture(texture_input))

    # --- required vs optional completeness semantics (never force partial) ---
    rule1_missing = soil_result.get("missing") or []
    missing_required = [f for f in _REQUIRED_CORE_FIELDS if f in rule1_missing]
    missing_optional = [f for f in _OPTIONAL_AUX_FIELDS if f in rule1_missing]
    completeness_detail = {
        "required_missing": missing_required,
        "optional_missing": missing_optional,
        "completeness": "complete" if not missing_required else "partial",
        "note": "Only required core fields (ph, ec, soil_moisture, soil_temperature) determine completeness; salinity/TDS and nutrient registers are optional context and never force partial.",
    }

    # --- season / region context (advisory; never a planting clearance) ---
    season_region_active = _service_season_region_block(
        profile_data, environment, payload.get("target_crop"),
        season_context)

    actual_crop_recommendations = rule2.get("actual_crop_recommendations", [])
    # Outdoor-heat context for a greenhouse: honest advisory risk built from the
    # outdoor reading + caller-declared capability. Never a suitability input.
    greenhouse_heat_context = None
    if environment == "greenhouse":
        greenhouse_heat_context = greenhouse_outdoor_heat_context(
            outdoor_temperature_c=(weather_resolved.get("air_temperature_c")
                                  if weather_resolved.get("status") == "fresh" else None),
            capability=greenhouse_capability,
            indoor_observation_present=(payload.get("greenhouse_observations") is not None),
        )

    # Rule 3/4 are intentionally observation-only/not invoked here. This prevents
    # accidental irrigation/actuator decisions in the pre-planting workflow.
    return {
        "api_version": "1.0",
        "workflow": "pre_planting",
        "input_compatibility": {
            **legacy_consumer_disposition(),
            "excluded_optional_measurements": [
                {"path": "soil.measurements." + field,
                 "status": "unavailable_not_used", "reasons": list(decision.reasons),
                 "dimensional_status": decision.dimensional_status,
                 "method_status": decision.method_status, "scope_status": decision.scope_status,
                 "time_status": decision.time_status, "quality_status": decision.quality_status,
                 "provenance_status": decision.provenance_status,
                 "physical_model_eligible": False}
                for field, decision in excluded_nutrients
            ],
            "excluded_optional_evidence": s1_unavailable_summary(excluded_s1),
            "excluded_texture_evidence": s1_unavailable_summary(excluded_texture),
        },
        "environment": environment,
        "results": {"rule1": soil_result, "rule2": rule2,
                    "rule3": {"observation_only": True, "evaluated": False,
                              "observations_received": bool(payload.get("greenhouse_observations")) if environment == "greenhouse" else False,
                              "reason": "Rule 3 monitoring/control is not executed during pre-planting; greenhouse observations, when supplied, are evaluated as Rule 2 suitability criteria."},
                    "rule4": {"observation_only": True, "evaluated": False,
                              "moisture_context_received": bool(soil_result.get("readings", {}).get("soil_moisture")) if environment == "greenhouse" else False,
                              "reason": "Rule 4 irrigation decisions and pump control are not executed during pre-planting; root-zone moisture is context only."}},
        "context": {"soil_type": soil_payload.get("soil_type"),
                    "growing_medium": soil_payload.get("growing_medium"),
                    "target_crop": payload.get("target_crop"),
                    "completeness": completeness_detail,
                    "season_region": season_region_active,
                    "weather": payload.get("weather"),
                    "greenhouse_observations": payload.get("greenhouse_observations") if environment == "greenhouse" else None,
                    "greenhouse_structural_context": (greenhouse_structural_context_block(greenhouse_capability)
                                                      if environment == "greenhouse" else None),
                    "greenhouse_heat_context": greenhouse_heat_context,
                    "observation_policy": "Only greenhouse observations with explicit crop profile requirements are scored. External weather temperature is scored against crop-specific optimal/stress bands (open field); greenhouse internal readings remain authoritative. Structural/capability context is optional and honest advisory only.",
                    "weather_assessment": {
                        "status": ("scored" if rule2.get("weather_scored")
                                   else ("provisional_unverified" if rule2.get("weather_provisional")
                                          else "not_scored")) if environment == "open_field" else "advisory_greenhouse_not_internal",
                        "received": weather_resolved.get("status") != "missing",
                        "scored": bool(rule2.get("weather_scored")) if environment == "open_field" else False,
                        "provisional": bool(rule2.get("weather_provisional")) if environment == "open_field" else False,
                        "source": weather_resolved.get("source"),
                        "provider": weather_resolved.get("provider"),
                        "read": weather_resolved.get("air_temperature_c"),
                        "unit": weather_resolved.get("unit", "°C"),
                        "fetched_at": weather_resolved.get("fetched_at"),
                        "freshness_seconds": weather_resolved.get("freshness_s"),
                        "fresh": weather_resolved.get("status") == "fresh",
                        "usable_for_scoring": bool(weather_resolved.get("usable_for_scoring")),
                        "provider_status": weather_resolved.get("status"),
                        "reason": weather_resolved.get("reason") or (
                            "Open-field weather temperature was evaluated against crop-specific optimal/stress bands."
                            if environment == "open_field" and rule2.get("weather_scored") else
                            ("Weather was evaluated provisionally from a legacy, timestamp-unverified reading; "
                             "it is not a verified current suitability measurement."
                             if environment == "open_field" and rule2.get("weather_provisional") else
                             ("Insufficient weather evidence; weather is unscored for this assessment."
                              if environment == "open_field" else
                              "External weather is advisory for greenhouse crops; internal readings remain authoritative."))),
                        "provenance": weather_resolved.get("provenance"),
                        # Caller-side field-level provenance for the exposure
                        # block (P0-1): honest per-field record of whether the
                        # exposure screen was derived or excluded, with the same
                        # eligibility gate used by the engine. The excluded
                        # block is never presented as usable evidence.
                        "weather_exposure": _exposure_block_record(rule2, environment),
                    },
                },
        "nutrition_assessment": nutrition_assessment.get("nutrition_assessment"),
        "soil_texture": soil_texture,
        "scope": {
            "farm": payload.get("farm") or payload.get("farm_name"),
            "plot": payload.get("plot") or payload.get("plot_name"),
        },
        "actual_crop_recommendations": actual_crop_recommendations,
        "weather_scored": bool(rule2.get("weather_scored")),
        "weather_provisional": bool(rule2.get("weather_provisional")),
        "weather_usable_for_scoring": bool(weather_resolved.get("usable_for_scoring")),
        "weather_provenance": rule2.get("weather_provenance"),
        "weather_provider_status": weather_resolved.get("status"),
        "weather_location": {
            "farm": payload.get("farm") or payload.get("farm_name"),
            "plot": payload.get("plot") or payload.get("plot_name"),
            # Effective location as resolved by the weather provider (P1-1),
            # never just the request-reported position.
            "latitude": (weather_resolved.get("effective_location") or {}).get("latitude"),
            "longitude": (weather_resolved.get("effective_location") or {}).get("longitude"),
            "region": (weather_resolved.get("effective_location") or {}).get("region"),
            "location_source": (weather_resolved.get("provenance") or {}).get("location_source"),
            "request_latitude": payload.get("weather_latitude"),
            "request_longitude": payload.get("weather_longitude"),
            "request_region": weather_region,
        },
        "profile_validation": validation,
        "safety": {"ml_inference_performed": False, "pump_command_sent": False,
                   "actuator_execution_performed": False,
                   "note": "Pre-planting is an advisory path; it does not invoke Rule 4 control, model inference, or hardware."},
    }
