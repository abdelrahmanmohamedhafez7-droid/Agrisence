"""Dynamic AgriSense Profiles validator.

Structural validity is separate from agronomic verification. A structurally
valid profile may still be provisional and unsuitable for live control.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

VALID_ENVIRONMENTS = {"open_field", "greenhouse"}
VALID_INTERPRETATIONS = {"range", "maximum_threshold", "minimum_threshold", "target"}
EVIDENCE_FIELDS = (
    "title", "publisher", "url", "year", "section", "method",
    "verified_by", "verified_at",
)


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _issue(items: list, path: str, code: str, message: str) -> None:
    items.append({"path": path, "code": code, "message": message})


def validate_profiles(data: dict) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []

    if not isinstance(data, dict):
        return {
            "valid": False, "production_ready": False,
            "errors": [{"path": "$", "code": "root_type",
                        "message": "Profiles root must be a JSON object"}],
            "warnings": [],
            "summary": {"crop_count": 0, "reference_count": 0,
                        "irrigation_threshold_count": 0,
                        "error_count": 1, "warning_count": 0},
        }

    crops = data.get("crops")
    registry = data.get("reference_registry", {})

    def err(path, code, message):
        _issue(errors, path, code, message)

    def warn(path, code, message):
        _issue(warnings, path, code, message)

    if not isinstance(data.get("schema_version"), str) or not data.get("schema_version", "").strip():
        err("schema_version", "schema_version_required",
            "schema_version must be a non-empty string")
    if not isinstance(crops, dict) or not crops:
        err("crops", "required_object", "crops must be a non-empty object")
        crops = {}
    if not isinstance(registry, dict):
        err("reference_registry", "required_object",
            "reference_registry must be an object")
        registry = {}

    # Light conversion is explicit and profile-driven. A daylight factor is
    # always reported as estimated unless the operator supplies a calibrated
    # factor and provenance; this validator never promotes it to verified.
    rule3_settings = data.get("settings", {}).get("rule3", {}) if isinstance(data.get("settings", {}), dict) else {}
    if isinstance(rule3_settings, dict) and rule3_settings.get("ppfd_log", "24h") not in {"24h", "daylight"}:
        err("settings.rule3.ppfd_log", "ppfd_log_invalid", "ppfd_log must be '24h' or 'daylight'")
    light_conversion = rule3_settings.get("light_conversion") if isinstance(rule3_settings, dict) else None
    if light_conversion is not None:
        if not isinstance(light_conversion, dict):
            err("settings.rule3.light_conversion", "light_conversion_type", "light_conversion must be an object")
        else:
            if not isinstance(light_conversion.get("enabled"), bool):
                err("settings.rule3.light_conversion.enabled", "enabled_type", "enabled must be boolean")
            factor = light_conversion.get("lux_to_ppfd_factor")
            if not _is_number(factor) or not 0 < float(factor) <= 0.1:
                err("settings.rule3.light_conversion.lux_to_ppfd_factor", "factor_invalid", "factor must be finite and in (0, 0.1]")
            if not isinstance(light_conversion.get("spectrum_profile"), str) or not light_conversion.get("spectrum_profile", "").strip():
                err("settings.rule3.light_conversion.spectrum_profile", "spectrum_required", "spectrum_profile is required")
            if light_conversion.get("status", "estimated") not in {"estimated", "calibrated", "verified"}:
                err("settings.rule3.light_conversion.status", "status_invalid", "status must be estimated, calibrated, or verified")
            if light_conversion.get("status") == "verified" and not light_conversion.get("calibration_reference"):
                err("settings.rule3.light_conversion.calibration_reference", "calibration_reference_required", "verified conversion requires calibration_reference")

    seen_ids = set()
    for crop_key, crop in crops.items():
        base = f"crops.{crop_key}"
        if not isinstance(crop_key, str) or not crop_key.strip():
            err(base, "invalid_crop_key", "Crop key must be a non-empty string")
            continue
        if not isinstance(crop, dict):
            err(base, "crop_type", "Crop profile must be an object")
            continue

        meta = crop.get("metadata")
        if not isinstance(meta, dict):
            err(base + ".metadata", "metadata_required", "metadata object is required")
            meta = {}
        crop_id = meta.get("id")
        if not isinstance(crop_id, str) or not crop_id.strip():
            err(base + ".metadata.id", "crop_id_required",
                "metadata.id must be a non-empty string")
        elif crop_id in seen_ids:
            err(base + ".metadata.id", "duplicate_crop_id",
                f"Crop id {crop_id!r} is duplicated")
        else:
            seen_ids.add(crop_id)
        if isinstance(crop_id, str) and crop_id and crop_id != crop_key:
            warn(base + ".metadata.id", "crop_key_id_mismatch",
                 "metadata.id differs from the crop dictionary key")
        if not isinstance(meta.get("display_name"), str) or not meta.get("display_name", "").strip():
            err(base + ".metadata.display_name", "display_name_required",
                "display_name is required")
        if not isinstance(meta.get("enabled", True), bool):
            err(base + ".metadata.enabled", "enabled_type", "enabled must be boolean")
        data_status_value = meta.get("data_status")
        if not isinstance(data_status_value, str) or not data_status_value.strip():
            warn(base + ".metadata.data_status", "unverified_crop",
                 "Crop data is not marked as agronomically verified")
        elif data_status_value.strip().lower() not in {"verified", "verified_local"}:
            # Any data_status that does not explicitly declare local verification
            # must surface as a warning, preventing silent production readiness.
            warn(base + ".metadata.data_status", "unverified_crop",
                 "Crop data is not marked as agronomically verified")

        supported = crop.get("supported_environments")
        envs = crop.get("environments")
        if not isinstance(supported, list) or not supported:
            err(base + ".supported_environments", "supported_environments_required",
                "At least one supported environment is required")
            supported = []
        else:
            valid_env_names = [x for x in supported if isinstance(x, str)]
            if len(valid_env_names) != len(supported):
                err(base + ".supported_environments", "environment_type",
                    "Environment names must be strings")
            if len(set(valid_env_names)) != len(supported):
                err(base + ".supported_environments", "duplicate_environment",
                    "Supported environments must be unique")
            for env in valid_env_names:
                if env not in VALID_ENVIRONMENTS:
                    err(base + ".supported_environments", "unknown_environment",
                        f"Unsupported environment {env!r}")

        if not isinstance(envs, dict):
            err(base + ".environments", "environments_required",
                "environments must be an object")
            envs = {}
        for env in supported:
            if isinstance(env, str) and env not in envs:
                err(base + f".environments.{env}", "environment_missing",
                    "Declared supported environment has no profile")

        for env, env_data in envs.items():
            ep = base + f".environments.{env}"
            if env not in VALID_ENVIRONMENTS:
                err(ep, "unknown_environment", f"Unsupported environment {env!r}")
            if isinstance(env, str) and env not in supported:
                warn(ep, "undeclared_environment",
                     "Environment exists but is not listed in supported_environments")
            if not isinstance(env_data, dict):
                err(ep, "environment_type", "Environment profile must be an object")
                continue

            media = env_data.get("allowed_media")
            if (not isinstance(media, list) or not media
                    or any(not isinstance(x, str) or not x.strip() for x in media)):
                err(ep + ".allowed_media", "allowed_media_required",
                    "allowed_media must be a non-empty list of names")
            elif len(set(media)) != len(media):
                err(ep + ".allowed_media", "duplicate_media",
                    "allowed_media entries must be unique")

            measurements = env_data.get("measurements", {})
            if not isinstance(measurements, dict):
                err(ep + ".measurements", "measurements_type",
                    "measurements must be an object")
                measurements = {}
            if isinstance(media, list):
                for measurement, spec in measurements.items() if isinstance(measurements, dict) else []:
                    if isinstance(spec, dict) and isinstance(spec.get("media"), list):
                        unsupported = sorted(set(spec["media"]) - set(media))
                        if unsupported:
                            err(ep + f".measurements.{measurement}.media", "measurement_media_not_allowed",
                                f"Measurement media must be included in allowed_media: {unsupported}")
            for measurement, spec in measurements.items():
                mp = ep + f".measurements.{measurement}"
                if not isinstance(spec, dict):
                    err(mp, "measurement_type",
                        "Measurement specification must be an object")
                    continue
                interpretation = spec.get("interpretation")
                if interpretation not in VALID_INTERPRETATIONS:
                    err(mp + ".interpretation", "interpretation_invalid",
                        "A supported interpretation is required")
                elif interpretation == "range":
                    lo, hi = spec.get("min"), spec.get("max")
                    if not (_is_number(lo) and _is_number(hi) and lo <= hi):
                        err(mp, "range_invalid",
                            "Range requires finite numeric min <= max")
                elif interpretation in {"maximum_threshold", "minimum_threshold"}:
                    key = "max" if interpretation == "maximum_threshold" else "min"
                    if not _is_number(spec.get(key)):
                        err(mp + "." + key, "threshold_invalid",
                            f"{key} must be a finite number")
                elif interpretation == "target" and not _is_number(spec.get("value")):
                    err(mp + ".value", "target_invalid",
                        "Target interpretation requires a finite numeric value")

                methods = spec.get("methods")
                if (not isinstance(methods, list) or not methods
                        or any(not isinstance(x, str) or not x.strip() for x in methods)):
                    err(mp + ".methods", "methods_required",
                        "At least one measurement method is required")
                ref_ids = spec.get("reference_ids", [])
                if not isinstance(ref_ids, list):
                    err(mp + ".reference_ids", "reference_ids_type",
                        "reference_ids must be a list")
                    ref_ids = []
                for ref_id in ref_ids:
                    if not isinstance(ref_id, str) or ref_id not in registry:
                        err(mp + ".reference_ids", "reference_missing",
                            f"Reference {ref_id!r} is not in reference_registry")
                if spec.get("status") not in {
                    "verified", "provisional_unverified", "draft", None
                }:
                    warn(mp + ".status", "unknown_status",
                         f"Unknown measurement status {spec.get('status')!r}")

            req = env_data.get("environmental_requirements", {})
            if req is not None and not isinstance(req, dict):
                err(ep + ".environmental_requirements", "requirements_type",
                    "environmental_requirements must be an object")
                req = {}
            air = req.get("air", {}) if isinstance(req, dict) else {}
            if air and not isinstance(air, dict):
                err(ep + ".environmental_requirements.air", "air_type",
                    "air requirements must be an object keyed by growth stage")
            elif isinstance(air, dict):
                for stage, dayparts in air.items():
                    sp = ep + f".environmental_requirements.air.{stage}"
                    if not isinstance(dayparts, dict):
                        err(sp, "stage_type", "Stage requirements must be an object")
                        continue
                    for part in ("day", "night"):
                        if part not in dayparts:
                            warn(sp + "." + part, "daypart_missing",
                                 "Day/night requirement is missing")
                            continue
                        values = dayparts[part]
                        if not isinstance(values, dict):
                            err(sp + "." + part, "daypart_type",
                                "Daypart must be an object")
                            continue
                        for key in ("t", "rh"):
                            pair = values.get(key)
                            if (not isinstance(pair, list) or len(pair) != 2
                                    or not all(_is_number(x) for x in pair)
                                    or pair[0] > pair[1]):
                                err(sp + f".{part}.{key}", "pair_invalid",
                                    f"{key} must be a finite [min, max] pair")
                            elif key == "rh" and (pair[0] < 0 or pair[1] > 100):
                                err(sp + ".{}.rh".format(part), "rh_bounds",
                                    "RH range must be within 0..100 %")
            for req_name in ("co2_ppm", "dli_mol"):
                spec = req.get(req_name) if isinstance(req, dict) else None
                if spec is not None and (
                    not isinstance(spec, dict)
                    or not _is_number(spec.get("min"))
                    or not _is_number(spec.get("max"))
                    or spec["min"] > spec["max"]
                ):
                    err(ep + f".environmental_requirements.{req_name}",
                        "requirement_range_invalid",
                        "Requirement must contain finite min <= max")

    for ref_id, ref in registry.items():
        rp = f"reference_registry.{ref_id}"
        if not isinstance(ref, dict):
            err(rp, "reference_type", "Reference entry must be an object")
            continue
        if "verified" in ref and not isinstance(ref.get("verified"), bool):
            err(rp + ".verified", "verified_type", "verified must be boolean")
        if ref.get("verified") is True:
            missing = [field for field in EVIDENCE_FIELDS if not ref.get(field)]
            if missing:
                err(rp, "verified_reference_evidence_missing",
                    "Verified reference is missing: " + ", ".join(missing))
        else:
            warn(rp, "reference_unverified", "Reference is not verified")

    irrigation = data.get("irrigation", {})
    if irrigation is not None and not isinstance(irrigation, dict):
        err("irrigation", "irrigation_type", "irrigation must be an object")
        irrigation = {}
    thresholds = irrigation.get("threshold_profiles", {}) if isinstance(irrigation, dict) else {}
    if not isinstance(thresholds, dict):
        err("irrigation.threshold_profiles", "threshold_profiles_type",
            "threshold_profiles must be an object")
        thresholds = {}

    for key, spec in thresholds.items():
        tp = f"irrigation.threshold_profiles.{key}"
        if isinstance(key, str) and key.startswith("_"):
            continue
        if not isinstance(spec, dict):
            err(tp, "threshold_profile_type", "Threshold profile must be an object")
            continue
        start, target, stop = (spec.get(x) for x in ("start", "target", "stop"))
        if not all(_is_number(x) for x in (start, target, stop)):
            err(tp, "threshold_order_invalid",
                "start, target and stop must be finite numeric values")
        elif not (0 <= start < target <= stop <= 100):
            err(tp, "threshold_order_invalid",
                "Rule 4 requires 0 <= start < target <= stop <= 100")

        if spec.get("unit") != "%VWC":
            err(tp + ".unit", "threshold_unit_invalid",
                "Current Rule 4 requires irrigation threshold unit %VWC")
        if not isinstance(spec.get("method"), str) or not spec.get("method", "").strip():
            err(tp + ".method", "threshold_method_required",
                "A measurement method is required")
        if not isinstance(spec.get("media"), str) or not spec.get("media", "").strip():
            warn(tp + ".media", "threshold_media_missing",
                 "Add explicit growing medium to match thresholds by medium/method")

        verified = spec.get("verified", False)
        status = spec.get("status")
        if not isinstance(verified, bool):
            err(tp + ".verified", "verified_type", "verified must be boolean")
        if status not in {"verified", "provisional_unverified", "draft", None}:
            warn(tp + ".status", "unknown_status", f"Unknown threshold status {status!r}")
        if verified is True and status != "verified":
            err(tp, "verification_status_conflict",
                "verified=true requires status='verified' to match Rule 4")
        if status == "verified" and verified is not True:
            err(tp, "verification_flag_conflict",
                "status='verified' requires verified=true to match Rule 4")

        if verified is True and status == "verified":
            missing = [x for x in EVIDENCE_FIELDS if not spec.get(x)]
            missing.extend(x for x in (
                "sensor_model", "calibration_record", "medium", "conditions"
            ) if not spec.get(x))
            if missing:
                err(tp, "verified_threshold_evidence_missing",
                    "Verified threshold is missing: " + ", ".join(missing))
        else:
            warn(tp, "threshold_unverified",
                 "Irrigation threshold is not verified; live irrigation must remain blocked")

    valid = not errors
    production_ready = valid and not warnings
    return {
        "valid": valid,
        "production_ready": production_ready,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "crop_count": len(crops),
            "reference_count": len(registry),
            "irrigation_threshold_count": sum(
                1 for key in thresholds
                if not (isinstance(key, str) and key.startswith("_"))
            ),
            "error_count": len(errors),
            "warning_count": len(warnings),
        },
    }


def _resolve_profile_path(path: str | Path) -> Path:
    """Resolve a relative profile path from CWD or the project config folder."""
    candidate = Path(path).expanduser()
    if candidate.is_absolute():
        return candidate
    rules_dir = Path(__file__).resolve().parent
    project_root = rules_dir.parent
    candidates = (
        Path.cwd() / candidate,
        project_root / candidate,
        project_root / "config" / candidate,
        rules_dir / candidate,
    )
    for item in candidates:
        if item.is_file():
            return item
    return project_root / "config" / candidate


def validate_profile_file(path: str | Path) -> dict:
    """Load a JSON profile file and return structured validation results."""
    resolved = _resolve_profile_path(path)
    try:
        with resolved.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        return {
            "valid": False,
            "production_ready": False,
            "errors": [{
                "path": str(resolved),
                "code": "profile_load_failed",
                "message": str(exc),
            }],
            "warnings": [],
            "summary": {"error_count": 1, "warning_count": 0},
        }
    return validate_profiles(data)
