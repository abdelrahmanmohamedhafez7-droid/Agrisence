"""Orchestrates the pre-planting workflow without ML inference or actuators."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from services.core_component_registry import invoke
from services.weather_provider import resolve_weather, WeatherProviderError, load_farm_locations
from rules.greenhouse_observations import OBSERVATION_BOUNDS, validate_observation_payload

def analyze_soil(*args, **kwargs):
    return invoke("rule1", *args, **kwargs)

def evaluate_crops(*args, **kwargs):
    return invoke("rule2", *args, **kwargs)
from rules.profile_validator import validate_profile_file
from rules.backend_adapter import _load_profile_data
from rules.rule2_comprehensive import _season_region_block as _engine_season_region_block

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
    trusted = None
    if farm:
        try:
            trusted = load_farm_locations().get(farm)
        except Exception:
            trusted = None

    trusted_tz = (trusted or {}).get("timezone") if isinstance(trusted, dict) else None
    trusted_region = (trusted or {}).get("region") if isinstance(trusted, dict) else None

    # --- planting date / intent (distinguish future planting from current) ---
    planting_date_raw = payload.get("planting_date")
    planting_date = _parse_planting_date(planting_date_raw)
    planting_date_source = None
    planting_date_valid = False
    if planting_date is not None:
        planting_date_valid = True
        planting_date_source = ("trusted_farm_timezone_planting_date"
                               if (trusted and trusted_tz) else "caller_declared_unverified")
    if planting_date is not None:
        # Planting date is a LOCAL calendar date on the farm (a calendar month,
        # not a UTC instant). A trusted farm timezone confirms the intent; the
        # month itself is the calendar month of the given date.
        planting_month = int(planting_date.month)
        planting_month_source = "planting_date"
        if planting_date > now_utc.date():
            intent = "future_planting"
        elif planting_date < now_utc.date():
            intent = "past_planting"
        else:
            intent = "current_planting"
    else:
        planting_month = None
        planting_month_source = None
        intent = None

    # Explicit intent override (e.g. perennial establishment). Never invent one.
    caller_intent = payload.get("planting_intent")
    if isinstance(caller_intent, str) and caller_intent.strip():
        intent = caller_intent.strip().lower()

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
               "planting_intent": season_context.get("planting_intent")}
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
    soil_result = analyze_soil(soil_payload)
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
                                     "planting_date_source": season_context.get("planting_date_source")})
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
    # Rule 3/4 are intentionally observation-only/not invoked here. This prevents
    # accidental irrigation/actuator decisions in the pre-planting workflow.
    return {
        "api_version": "1.0",
        "workflow": "pre_planting",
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
                    "observation_policy": "Only greenhouse observations with explicit crop profile requirements are scored. External weather temperature is scored against crop-specific optimal/stress bands (open field); greenhouse internal readings remain authoritative.",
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
                    },
                },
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
