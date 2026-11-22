"""M3-D water-source contract tests.

Every source type must fail closed on unknown/stale/missing/future evidence.
A float switch never fabricates a percentage. No source is assumed sufficient.
"""
from datetime import datetime, timedelta, timezone
import math
import pytest

from services.water_source import (
    resolve_water_source, AVAILABILITY_OK, AVAILABILITY_UNAVAILABLE,
    AVAILABILITY_STALE, AVAILABILITY_FAULTED, AVAILABILITY_UNKNOWN,
)

NOW = datetime.now(timezone.utc)


def _ts(age_s=0, future_s=0):
    return (NOW - timedelta(seconds=age_s) + timedelta(seconds=future_s)).isoformat()


# ---- tank (continuous %VWC readings stay %-only) ----

def test_tank_level_pct_available():
    spec = {"type": "tank", "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                                  "timestamp": _ts(30), "quality": "ok",
                                                  "source": "sensor"}}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
    assert out["ok"] is True
    assert out["status"] == AVAILABILITY_OK
    assert out["provenance"]["type"] == "tank"
    assert out["provenance"]["mode"] == "continuous_pct"
    assert out["provenance"]["level_pct"] == 80.0


def test_tank_level_pct_at_or_below_minimum_blocks():
    spec = {"type": "tank", "tank": {"level_pct": {"value": 3.0, "unit": "%",
                                                  "timestamp": _ts(30), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNAVAILABLE


def test_tank_level_pct_stale_blocks_not_treated_as_available():
    spec = {"type": "tank", "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                                  "timestamp": _ts(900), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_STALE


def test_tank_level_pct_future_timestamp_blocks():
    spec = {"type": "tank", "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                                  "timestamp": _ts(future_s=3600), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNKNOWN


def test_tank_level_pct_bad_unit_blocks():
    spec = {"type": "tank", "tank": {"level_pct": {"value": 80.0, "unit": "L",
                                                  "timestamp": _ts(30), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNKNOWN


def test_tank_level_pct_nan_inf_zero_bool_values_block():
    for bad in (float("nan"), float("inf"), True, "80", None):
        spec = {"type": "tank", "tank": {"level_pct": {"value": bad, "unit": "%",
                                                      "timestamp": _ts(30), "quality": "ok"}}}
        out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
        assert out["ok"] is False


def test_tank_level_pct_quality_fault_blocks():
    spec = {"type": "tank", "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                                  "timestamp": _ts(30), "quality": "faulted"}}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_FAULTED


# ---- tank (float switch) ----

def test_float_switch_sufficient_closed_when_sufficient():
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": "closed", "polarity": "closed_when_sufficient",
        "timestamp": _ts(5), "quality": "ok", "source": "owner_switch"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is True
    assert out["provenance"]["switch_is_not_a_continuous_percentage"] is True


def test_float_switch_sufficient_open_when_closed_when_low():
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": "open", "polarity": "closed_when_low",
        "timestamp": _ts(5), "quality": "ok", "source": "owner_switch"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is True


def test_float_switch_low_blocks():
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": "open", "polarity": "closed_when_sufficient",
        "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNAVAILABLE


def test_float_switch_polarity_never_inferred():
    # Missing polarity must NEVER be inferred from the switch state.
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": "closed",
        "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNKNOWN
    assert "polarity" in out["reason"]


def test_float_switch_unknown_state_blocks():
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": "maybe", "polarity": "closed_when_sufficient",
        "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNKNOWN


def test_float_switch_never_fabricates_percentage():
    # Even with an explicit percentage-looking field, the switch itself is
    # never treated as a continuous reading.
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": "closed", "polarity": "closed_when_sufficient",
        "level_pct": 80.0,
        "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is True
    assert "level_pct" not in out["provenance"] or out["provenance"].get("mode") == "float_switch"
    assert out["provenance"]["mode"] == "float_switch"


# ---- network ----

def test_network_available():
    spec = {"type": "network", "network": {"availability": "available",
                                          "timestamp": _ts(5), "quality": "ok",
                                          "source": "supply_meter"}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is True


def test_network_unavailable_blocks():
    spec = {"type": "network", "network": {"availability": "unavailable",
                                          "timestamp": _ts(5), "quality": "ok"}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNAVAILABLE


def test_network_unknown_never_sufficient():
    spec = {"type": "network", "network": {"availability": "unknown",
                                          "timestamp": _ts(5), "quality": "ok"}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNKNOWN


def test_network_stale_blocks():
    spec = {"type": "network", "network": {"availability": "available",
                                          "timestamp": _ts(900), "quality": "ok"}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_STALE


# ---- alternative ----

def test_alternative_available():
    spec = {"type": "alternative", "alternative": {"name": "well",
                                                 "availability": "available",
                                                 "timestamp": _ts(5),
                                                 "quality": "ok"}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is True


def test_alternative_unknown_name_fails_closed():
    spec = {"type": "alternative", "alternative": {"name": "deep_ocean_pump",
                                                 "availability": "available",
                                                 "timestamp": _ts(5)}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert "not an explicitly supported source" in out["reason"]


def test_alternative_faulted_blocks():
    spec = {"type": "alternative", "alternative": {"name": "well",
                                                 "availability": "faulted",
                                                 "timestamp": _ts(5)}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_FAULTED


def test_alternative_unknown_availability_never_sufficient():
    spec = {"type": "alternative", "alternative": {"name": "well",
                                                 "availability": "unknown",
                                                 "timestamp": _ts(5)}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False


# ---- unsupported / malformed ----

def test_unsupported_source_type_fails_closed():
    spec = {"type": "pipe", "pipe": {}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == AVAILABILITY_UNKNOWN


def test_non_dict_spec_fails_closed():
    for bad in (None, "network", [], 42):
        out = resolve_water_source(bad, now=NOW)
        assert out["ok"] is False


def test_tank_missing_evidence_fails_closed():
    spec = {"type": "tank", "tank": {}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False


def test_tank_both_level_and_float_switch_confusing_case_fails_closed():
    # Supplying BOTH level_pct and float_switch is ambiguous evidence.
    # M3-D hardening (P1-15): this must fail closed on direct calls too,
    # not merely at the workflow wrapper. (Intentional contract change.)
    spec = {"type": "tank", "tank": {
        "float_switch": {"state": "closed", "polarity": "closed_when_sufficient",
                         "timestamp": _ts(5), "quality": "ok"},
        "level_pct": {"value": 80.0, "unit": "%", "timestamp": _ts(5), "quality": "ok"},
    }}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == "unknown"
    assert "ambiguous" in out["reason"]


def test_future_timestamp_in_tank_level_blocks():
    spec = {"type": "tank", "tank": {"level_pct": {
        "value": 80.0, "unit": "%",
        "timestamp": (NOW + timedelta(hours=2)).isoformat(),
        "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
    assert out["ok"] is False


# --- P1-15 hardening tests -----------------------------------------------
def test_tank_level_pct_out_of_range_above_100_blocks():
    spec = {"type": "tank", "tank": {"level_pct": {
        "value": 101.0, "unit": "%", "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW, tank_max_age_s=600, low_tank_pct=5.0)
    assert out["ok"] is False
    assert "outside 0..100%" in out["reason"]


def test_tank_level_pct_negative_blocks():
    spec = {"type": "tank", "tank": {"level_pct": {
        "value": -1.0, "unit": "%", "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False


def test_tank_missing_quality_fails_closed():
    spec = {"type": "tank", "tank": {"level_pct": {
        "value": 80.0, "unit": "%", "timestamp": _ts(5)}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == "faulted"


def test_float_switch_missing_quality_fails_closed():
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": "closed", "polarity": "closed_when_sufficient", "timestamp": _ts(5)}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == "faulted"


def test_network_missing_quality_fails_closed():
    spec = {"type": "network", "network": {
        "availability": "available", "timestamp": _ts(5)}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == "faulted"


def test_alternative_missing_quality_fails_closed():
    spec = {"type": "alternative", "alternative": {
        "name": "well", "availability": "available", "timestamp": _ts(5)}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
    assert out["status"] == "faulted"


def test_low_tank_pct_nan_rejected():
    spec = {"type": "tank", "tank": {"level_pct": {
        "value": 80.0, "unit": "%", "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW, low_tank_pct=float("nan"))
    assert out["ok"] is False
    assert "low_tank_pct" in out["reason"]


def test_low_tank_pct_out_of_range_rejected():
    spec = {"type": "tank", "tank": {"level_pct": {
        "value": 95.0, "unit": "%", "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW, low_tank_pct=100.0)
    assert out["ok"] is False


def test_tank_level_pct_string_value_rejected():
    spec = {"type": "tank", "tank": {"level_pct": {
        "value": "80", "unit": "%", "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False


def test_tank_level_pct_number_unit_rejected():
    spec = {"type": "tank", "tank": {"level_pct": {
        "value": 80.0, "unit": 100, "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False


def test_float_switch_missing_polarity_fails_closed():
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": "closed", "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False


def test_float_switch_non_string_state_blocked():
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": 1, "polarity": "closed_when_sufficient",
        "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False


def test_float_switch_bool_value_rejected():
    spec = {"type": "tank", "tank": {"float_switch": {
        "state": True, "polarity": "closed_when_sufficient",
        "timestamp": _ts(5), "quality": "ok"}}}
    out = resolve_water_source(spec, now=NOW)
    assert out["ok"] is False
