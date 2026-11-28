"""Config-driven sensor ingestion for AgriSense AI.

The trained model contract remains fixed. Physical/logical sources are mapped to
canonical feature names through config/feature_mapping.json.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import SELECTED_FEATURES, BASE_DIR

REGISTRY_PATH = BASE_DIR / "config" / "sensors_registry.json"
MAPPING_PATH = BASE_DIR / "config" / "feature_mapping.json"


class SensorsManager:
    def __init__(self, registry_path: str | Path | None = None,
                 mapping_path: str | Path | None = None):
        self.registry_path = Path(registry_path) if registry_path else REGISTRY_PATH
        self.mapping_path = Path(mapping_path) if mapping_path else MAPPING_PATH
        self.registry: dict = {}
        self.mapping: dict = {}
        self.reload()

    @staticmethod
    def _read_json(path: Path) -> dict:
        try:
            with path.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to load sensor configuration {path}: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"Configuration root must be an object: {path}")
        return value

    def reload(self) -> dict:
        registry = self._read_json(self.registry_path)
        mapping = self._read_json(self.mapping_path)
        sensors = registry.get("sensors")
        feature_map = mapping.get("features")
        if not isinstance(registry.get("schema_version"), str) or not registry.get("schema_version", "").strip():
            raise ValueError("Sensor registry schema_version must be a non-empty string.")
        if not isinstance(mapping.get("schema_version"), str) or not mapping.get("schema_version", "").strip():
            raise ValueError("Feature mapping schema_version must be a non-empty string.")
        if not isinstance(sensors, dict) or not isinstance(feature_map, dict):
            raise ValueError("Sensor registry must contain 'sensors' and feature mapping must contain 'features'.")
        for sensor_id, sensor in sensors.items():
            if not isinstance(sensor_id, str) or not sensor_id.strip() or not isinstance(sensor, dict):
                raise ValueError("Each sensor must have a non-empty id and object configuration.")
            if not isinstance(sensor.get("enabled"), bool):
                raise ValueError(f"Sensor '{sensor_id}'.enabled must be boolean.")
            if not isinstance(sensor.get("source_type"), str) or not sensor.get("source_type", "").strip():
                raise ValueError(f"Sensor '{sensor_id}'.source_type must be a non-empty string.")
            declared = sensor.get("features")
            if (not isinstance(declared, list) or not declared
                    or any(not isinstance(item, str) or not item.strip() for item in declared)
                    or len(set(declared)) != len(declared)):
                raise ValueError(f"Sensor '{sensor_id}'.features must be a non-empty unique list of names.")

        model_features = mapping.get("model_contract", {}).get("features")
        if model_features != SELECTED_FEATURES:
            raise ValueError("feature_mapping model_contract.features must exactly match the trained model feature order.")

        errors = []
        unknown_mappings = set(feature_map) - set(SELECTED_FEATURES)
        missing_mappings = set(SELECTED_FEATURES) - set(feature_map)
        if unknown_mappings:
            errors.append(f"unknown feature mappings: {sorted(unknown_mappings)}")
        if missing_mappings:
            errors.append(f"missing feature mappings: {sorted(missing_mappings)}")
        for feature in SELECTED_FEATURES:
            item = feature_map.get(feature)
            if not isinstance(item, dict) or item.get("required_for_model") is not True:
                errors.append(f"{feature}: required model feature mapping is missing")
                continue
            sources = item.get("sources")
            if not isinstance(sources, list) or not sources:
                errors.append(f"{feature}: at least one source mapping is required")
                continue
            active_source = False
            for source in sources:
                if not isinstance(source, dict):
                    errors.append(f"{feature}: invalid source mapping")
                    continue
                sensor_id = source.get("sensor_id")
                sensor = sensors.get(sensor_id)
                if isinstance(sensor, dict) and sensor.get("enabled") is True:
                    active_source = True
                    source_key = source.get("key")
                    if not isinstance(source_key, str) or not source_key:
                        errors.append(f"{feature}: source key is missing")
                    elif source_key not in sensor.get("features", []):
                        errors.append(
                            f"{feature}: source key '{source_key}' is not declared by sensor '{sensor_id}'"
                        )
            if not active_source:
                errors.append(f"{feature}: no enabled source is registered")
        optional_features = mapping.get("optional_rule_features", {})
        if not isinstance(optional_features, dict):
            errors.append("optional_rule_features must be an object")
            optional_features = {}
        for optional_feature, optional in optional_features.items():
            sensor_id = optional.get("sensor_id") if isinstance(optional, dict) else None
            sensor = sensors.get(sensor_id) if isinstance(sensor_id, str) else None
            if not isinstance(sensor, dict):
                errors.append(f"optional feature {optional_feature}: sensor '{sensor_id}' is not registered")
            elif optional_feature not in sensor.get("features", []):
                errors.append(f"optional feature {optional_feature}: sensor '{sensor_id}' does not declare this feature")
            elif not isinstance(optional.get("enabled", False), bool):
                errors.append(f"optional feature {optional_feature}: enabled must be boolean")
        if errors:
            raise ValueError("Invalid sensor configuration: " + "; ".join(errors))

        self.registry, self.mapping = registry, mapping
        return self.get_configuration()

    def _commit_registry(self, candidate: dict) -> dict:
        """Atomically persist a sensor registry only if the full mapping remains valid."""
        self._validate_candidate(candidate)
        self._atomic_json(self.registry_path, candidate)
        return self.reload()

    @staticmethod
    def _atomic_json(path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                             prefix=f".{path.name}.", suffix=".tmp", delete=False) as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
                temp_path = Path(stream.name)
            os.replace(temp_path, path)
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink()

    def _validate_candidate(self, candidate: dict) -> None:
        """Validate a candidate registry against the current immutable model mapping."""
        old_registry = self.registry
        try:
            self._atomic_json(self.registry_path.with_suffix(self.registry_path.suffix + ".candidate"), candidate)
            candidate_path = self.registry_path.with_suffix(self.registry_path.suffix + ".candidate")
            probe = SensorsManager(candidate_path, self.mapping_path)
            del probe
        finally:
            candidate_path = self.registry_path.with_suffix(self.registry_path.suffix + ".candidate")
            if candidate_path.exists():
                candidate_path.unlink()

    def upsert_sensor(self, sensor_id: str, spec: dict) -> dict:
        if not isinstance(sensor_id, str) or not sensor_id.strip() or not isinstance(spec, dict):
            raise ValueError("sensor_id must be non-empty and spec must be an object")
        candidate = json.loads(json.dumps(self.registry))
        candidate.setdefault("sensors", {})[sensor_id] = spec
        return self._commit_registry(candidate)

    def delete_sensor(self, sensor_id: str) -> dict:
        if sensor_id not in self.registry.get("sensors", {}):
            raise KeyError(sensor_id)
        candidate = json.loads(json.dumps(self.registry))
        del candidate["sensors"][sensor_id]
        return self._commit_registry(candidate)

    def get_configuration(self) -> dict:
        return {"registry": self.registry, "mapping": self.mapping}

    @staticmethod
    def _finite_number(value: Any, feature: str) -> float:
        if isinstance(value, bool):
            raise ValueError(f"{feature} must be numeric, not boolean.")
        if not isinstance(value, (int, float, str)):
            from preprocessing.feature_compatibility import reject_b31_evidence
            reject_b31_evidence(feature, value)
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{feature} must be numeric.") from exc
        if not math.isfinite(number):
            raise ValueError(f"{feature} must be finite; NaN/Infinity are rejected.")
        return number

    @classmethod
    def _extract_source_value(cls, raw: Any, feature: str, source: dict,
                              reference_timestamp: datetime) -> float:
        if isinstance(raw, dict):
            quality = raw.get("quality", "ok")
            if quality not in ("ok", "good", "valid"):
                raise ValueError(f"{feature} source quality is not acceptable: {quality!r}.")
            expected_unit = source.get("unit")
            actual_unit = raw.get("unit")
            if expected_unit and actual_unit and actual_unit != expected_unit:
                raise ValueError(
                    f"{feature} unit mismatch: expected {expected_unit!r}, got {actual_unit!r}."
                )
            if expected_unit and not actual_unit:
                raise ValueError(f"{feature} source envelope must include unit {expected_unit!r}.")
            source_timestamp = raw.get("timestamp")
            if source_timestamp is not None:
                parsed = cls._timestamp(source_timestamp)
                skew = abs((parsed.astimezone(timezone.utc) -
                            reference_timestamp.astimezone(timezone.utc)).total_seconds())
                if skew > 120:
                    raise ValueError(f"{feature} source timestamp is not aligned ({skew:.1f}s skew).")
            raw = raw.get("value")
        return cls._finite_number(raw, feature)

    @staticmethod
    def _timestamp(value: Any) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("timestamp must be ISO-8601.") from exc
        if not isinstance(value, datetime):
            raise TypeError("timestamp must be a datetime or ISO-8601 string.")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include timezone information.")
        return value

    def process_reading(self, sensor_data: dict[str, Any],
                        external_data: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(sensor_data, dict):
            raise TypeError("Sensor payload must be a JSON object.")

        timestamp = self._timestamp(sensor_data.get("timestamp"))
        direct = {k: v for k, v in sensor_data.items()
                  if k not in {"timestamp", "external", "features", "sensors"}}
        features = sensor_data.get("features") or {}
        nested = sensor_data.get("sensors") or {}
        external = external_data if external_data is not None else sensor_data.get("external", {})

        for label, value in (("features", features), ("sensors", nested), ("external", external)):
            if not isinstance(value, dict):
                raise TypeError(f"{label} must be a JSON object.")

        known_optional = set(self.mapping.get("optional_rule_features", {}))
        allowed = set(SELECTED_FEATURES) | known_optional
        unknown = (set(direct) | set(features) | set(external)) - allowed
        if unknown:
            raise ValueError(f"Unknown feature keys: {sorted(unknown)}")

        registered_ids = set(self.registry["sensors"])
        unknown_sensors = set(nested) - registered_ids
        if unknown_sensors:
            raise ValueError(f"Unregistered sensor IDs: {sorted(unknown_sensors)}")
        for sensor_id in nested:
            sensor_config = self.registry["sensors"][sensor_id]
            if sensor_config.get("enabled") is not True:
                raise ValueError(f"Sensor '{sensor_id}' is disabled in the registry.")
            if not isinstance(nested[sensor_id], dict):
                raise TypeError(f"sensors.{sensor_id} must be an object.")
            unsupported = set(nested[sensor_id]) - set(sensor_config.get("features", []))
            if unsupported:
                raise ValueError(
                    f"Sensor '{sensor_id}' returned unregistered features: {sorted(unsupported)}"
                )

        source_payloads: dict[str, list[dict[str, Any]]] = {
            "legacy_indoor_payload": [direct],
            "client_external_payload": [external],
        }
        for sensor_id, values in nested.items():
            source_payloads.setdefault(sensor_id, []).append(values)

        result: dict[str, Any] = {"timestamp": timestamp}
        for feature, feature_config in self.mapping["features"].items():
            candidates = []
            # The generic `features` object is a canonical-feature adapter and
            # may supply any model feature regardless of its physical source.
            # Its expected unit must come from the canonical source mapping
            # (`sources[].unit`), never from a top-level `unit` field that the
            # mapping does not declare. Features with no documented canonical
            # unit (VentLee, Ventwind, Windsp, Rain) are NOT assigned an
            # invented unit — their structured envelopes are validated only for
            # quality, finiteness and timestamp alignment.
            if feature in features:
                expected_unit = None
                for source in feature_config.get("sources", []) or []:
                    candidate_unit = source.get("unit")
                    if isinstance(candidate_unit, str) and candidate_unit.strip():
                        expected_unit = candidate_unit
                        break
                candidates.append(("features", self._extract_source_value(
                    features[feature], feature, {"unit": expected_unit},
                    timestamp,
                )))
            for source in feature_config.get("sources", []):
                sensor_id = source["sensor_id"]
                sensor_config = self.registry["sensors"].get(sensor_id, {})
                if sensor_config.get("enabled") is not True:
                    continue
                key = source.get("key", feature)
                for payload in source_payloads.get(sensor_id, []):
                    if key in payload:
                        value = self._extract_source_value(
                            payload[key], feature, source, timestamp
                        )
                        candidates.append((sensor_id, value))
            if candidates:
                first_source, first_value = candidates[0]
                conflicts = [(sid, val) for sid, val in candidates[1:]
                             if not math.isclose(val, first_value, rel_tol=1e-7, abs_tol=1e-7)]
                if conflicts:
                    names = [first_source] + [sid for sid, _ in conflicts]
                    raise ValueError(f"Conflicting sources for '{feature}': {names}")
                result[feature] = first_value

        # Keep optional rule-only measurements available for future sensor adapters.
        for optional_feature, optional_config in self.mapping.get("optional_rule_features", {}).items():
            sensor_id = optional_config.get("sensor_id")
            if optional_config.get("enabled") and sensor_id in nested:
                if optional_feature in nested[sensor_id]:
                    result[optional_feature] = nested[sensor_id][optional_feature]

        return result
