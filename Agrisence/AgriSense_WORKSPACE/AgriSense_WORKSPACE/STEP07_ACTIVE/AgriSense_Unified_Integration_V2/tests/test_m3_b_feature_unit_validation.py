"""M3-B — Canonical feature unit validation (reproduce + fix regression).

The generic `features` canonical-adapter path in `sensors_manager.py` previously
called _extract_source_value with {"unit": feature_config.get("unit")}. The
declared units live inside feature_config["sources"], so expected_unit was None
and NO unit validation occurred on the features path.

These tests assert that, after the fix, the generic features path enforces the
unit declared by the canonical mapping — while preserving legacy scalar-payload
compatibility and the honest non-enforcement for features with no documented
canonical unit (VentLee, Ventwind, Windsp, Rain).
"""
from datetime import datetime, timezone

import pytest

from data_collection.sensors_manager import SensorsManager


def _manager():
    return SensorsManager()


def _envelope(value, unit, ts=None):
    ts = ts or datetime.now(timezone.utc)
    return {"value": value, "unit": unit, "timestamp": ts.isoformat(), "quality": "ok"}


def _valid_canonical_features(**overrides):
    """A complete canonical features payload with all ten model features valid."""
    base = {
        "Tair": 23.5,
        "Rhair": 78.0,
        "CO2air": 435,
        "VentLee": 1.0,
        "Ventwind": 0.0,
        "Tout": 18.5,
        "Rhout": 82.0,
        "Windsp": 2.5,
        "Rain": 0,
        "Iglob": 100,   # W/m²
    }
    base.update(overrides)
    return base


def test_defect_repro_iglob_lux_envelope_rejected():
    """Iglob = {"unit": "lux", "value": 100} must be rejected (W/m² expected)."""
    manager = _manager()
    features = _valid_canonical_features()
    features["Iglob"] = _envelope(100.0, "lux")
    with pytest.raises(ValueError, match="unit mismatch|expected"):
        manager.process_reading({"features": features})


def test_tair_incompatible_unit_rejected():
    manager = _manager()
    features = _valid_canonical_features(Tair=_envelope(23.5, "°F" if False else "°C"))
    features["Tair"] = _envelope(23.5, "K")
    with pytest.raises(ValueError, match="unit mismatch"):
        manager.process_reading({"Tair": 23.5, "Rhair": 78.0, "CO2air": 435,
                                 "VentLee": 1.0, "Ventwind": 0.0,
                                 "Tout": 18.5, "Rhout": 82.0,
                                 "Windsp": 2.5, "Rain": 0,
                                 "features": features})


def test_rh_incompatible_unit_rejected():
    manager = _manager()
    features = _valid_canonical_features(Rhair=_envelope(78.0, "g/kg"))
    with pytest.raises(ValueError, match="unit mismatch"):
        manager.process_reading({"features": features})


def test_co2air_raw_voltage_unit_rejected():
    manager = _manager()
    features = _valid_canonical_features(CO2air=_envelope(435.0, "V"))
    with pytest.raises(ValueError, match="unit mismatch"):
        manager.process_reading({"features": features})


def test_missing_unit_in_structured_envelope_rejected():
    manager = _manager()
    # Structured envelope without unit for a documented-unit feature
    features = _valid_canonical_features()
    features["Tout"] = {"value": 18.5, "quality": "ok"}
    with pytest.raises(ValueError, match="unit"):
        manager.process_reading({"features": features})


def test_invalid_quality_rejected():
    manager = _manager()
    features = _valid_canonical_features(Iglob=_envelope(100.0, "W/m²"))
    features["Iglob"]["quality"] = "stale"
    with pytest.raises(ValueError, match="quality"):
        manager.process_reading({"features": features})


def test_non_finite_value_rejected():
    manager = _manager()
    features = _valid_canonical_features(Tair=_envelope(float("nan"), "°C"))
    with pytest.raises(ValueError, match="numeric|finite"):
        manager.process_reading({"features": features})


def test_incompatible_source_timestamp_rejected():
    manager = _manager()
    old = datetime(2025, 1, 1, tzinfo=timezone.utc)
    features = _valid_canonical_features(Tout=_envelope(18.5, "°C", old))
    with pytest.raises(ValueError, match="aligned|skew"):
        manager.process_reading({"features": features})


def test_duplicate_source_conflict_rejected():
    manager = _manager()
    # Same feature supplied from the external path AND the generic features
    # path with conflicting values -> pre-existing conflict detection.
    with pytest.raises(ValueError, match="Conflicting sources"):
        manager.process_reading({
            "Tair": 23.5, "Rhair": 78.0, "CO2air": 435, "VentLee": 1.0,
            "Ventwind": 0.0,
            "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0,
                         "Iglob": 100.0},
            "features": _valid_canonical_features(Tout=18.5, Rhout=82.0,
                                                  Windsp=2.5, Rain=0,
                                                  Iglob="features_path=200" if False else 200.0),
        })


def test_legacy_scalar_payload_still_accepted():
    """Legacy M2 scalar payloads are preserved (no unit validation)."""
    manager = _manager()
    result = manager.process_reading({
        "Tair": 23.5, "Rhair": 78.0, "CO2air": 435, "VentLee": 1.0,
        "Ventwind": 0.0,
        "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0,
                     "Iglob": 100},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    # Indoor legacy values pass through as-is.
    assert result["Tair"] == pytest.approx(23.5)
    assert result["Rhair"] == pytest.approx(78.0)
    # Outdoor legacy values come via the external path.
    assert result["Tout"] == pytest.approx(18.5)
    assert result["Iglob"] == pytest.approx(100.0)


def test_undocumented_unit_features_not_rejected_for_missing_unit():
    """VentLee/Windsp/Rain have no documented canonical unit — no unit invention.
    Structured envelopes with unknown/undocumented units are NOT rejected; only
    quality/finite/timestamp are enforced."""
    manager = _manager()
    features = _valid_canonical_features()
    features["Ventwind"] = {"value": 0.0, "quality": "ok"}  # no unit, no canonical unit documented
    features["Windsp"] = {"value": 2.5, "quality": "ok"}
    features["Rain"] = {"value": 0, "quality": "ok"}
    result = manager.process_reading({"features": features})
    assert result["Ventwind"] == pytest.approx(0.0)
    assert result["Windsp"] == pytest.approx(2.5)


def test_api_provider_merge_path_enforces_unit():
    """Provider-supplied structured envelopes with mismatched units are rejected."""
    from data_collection.data_merger import DataMerger
    merger = DataMerger()
    # Merged sensor_data uses scalar values (post-process_reading) — an empty
    # merge with a single conflicting provider envelope is unit-validated.
    sensor = {"timestamp": datetime.now(timezone.utc).isoformat()}
    for f, v in {"Tair": 23.5, "Rhair": 78.0, "CO2air": 435, "VentLee": 1.0,
                 "Ventwind": 0.0, "Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5,
                 "Rain": 0, "Iglob": 100.0}.items():
        sensor[f] = v
    provider = {"Iglob": {"value": 101.0, "unit": "lux", "quality": "ok"}}
    with pytest.raises(ValueError, match="unit mismatch"):
        merger.merge(sensor, {"bad_provider": provider})
