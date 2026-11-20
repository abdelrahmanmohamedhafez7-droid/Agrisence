from datetime import datetime, timedelta, timezone
import pytest

from rules.light_conversion import convert_lux_series_to_ppfd
from rules.rule3_dynamic import compute_dli

PROFILE = {
    "enabled": True,
    "spectrum_profile": "daylight_sunlight",
    "lux_to_ppfd_factor": 0.0185,
    "status": "estimated",
}


def test_bh1750_lux_converts_to_estimated_ppfd():
    now = datetime.now(timezone.utc)
    rows = [
        {"timestamp": now.isoformat(), "value": 20_000, "unit": "lux", "source": "BH1750"},
        {"timestamp": (now + timedelta(minutes=5)).isoformat(), "value": 10_000, "unit": "lux"},
    ]
    ppfd, metadata = convert_lux_series_to_ppfd(rows, PROFILE)
    assert ppfd[0][1].value == pytest.approx(370.0)
    assert ppfd[1][1].value == pytest.approx(185.0)
    assert ppfd[0][1].unit == "µmol/m²/s"
    assert metadata["status"] == "estimated"
    assert metadata["samples_converted"] == 2


def test_lux_conversion_rejects_unknown_spectrum_or_unit():
    now = datetime.now(timezone.utc)
    rows = [{"timestamp": now.isoformat(), "value": 100, "unit": "PPFD"}]
    with pytest.raises(ValueError, match="unit"):
        convert_lux_series_to_ppfd(rows, PROFILE)
    with pytest.raises(ValueError, match="enabled"):
        convert_lux_series_to_ppfd(rows, {**PROFILE, "enabled": False})


def test_dli_integrates_converted_lux_series():
    start = datetime(2026, 6, 1, 6, 0, tzinfo=timezone.utc)
    rows = [
        {"timestamp": (start + timedelta(seconds=900 * i)).isoformat(), "value": 10_000, "unit": "lux"}
        for i in range(49)
    ]
    ppfd, _ = convert_lux_series_to_ppfd(rows, PROFILE)
    dli = compute_dli(ppfd, expected_s=12 * 3600, max_gap_s=900, min_coverage=0.99)
    assert dli["complete"] is True
    assert dli["dli_mol"] == pytest.approx(7.992, rel=1e-3)


def test_backend_rule3_accepts_bh1750_lux_series_and_reports_estimate():
    from rules.backend_adapter import evaluate_request

    now = datetime(2026, 6, 2, 0, 0, tzinfo=timezone.utc)
    light = [
        {"timestamp": (now - timedelta(hours=24) + timedelta(minutes=15 * i)).isoformat(),
         "value": 10_000, "unit": "lux", "source": "BH1750"}
        for i in range(97)
    ]
    stamp = now.isoformat()
    result = evaluate_request({
        "api_version": "1.0",
        "mode": "greenhouse_monitoring",
        "now": stamp,
        "context": {"crop": "tomato", "environment": "greenhouse", "stage": "vegetative", "local_datetime": stamp},
        "readings": {
            "air_temperature": {"value": 27, "unit": "°C", "timestamp": stamp},
            "air_humidity": {"value": 65, "unit": "%RH", "timestamp": stamp},
            "co2": {"value": 500, "unit": "ppm", "timestamp": stamp},
            "lux_series": light,
        },
        "config": {"forecast": {"temp_10m": 27, "rh_10m": 65}},
    })
    rule3 = result["results"]["rule3"]
    assert rule3["details"]["light_conversion"]["input_unit"] == "lux"
    assert rule3["details"]["light_conversion"]["lux_to_ppfd_factor"] == pytest.approx(0.0185)
    assert rule3["details"]["dli"]["complete"] is True
    assert rule3["details"]["dli"]["dli_mol"] == pytest.approx(15.984, rel=1e-3)


def test_backend_rejects_mixed_lux_and_ppfd_series():
    from rules.backend_adapter import evaluate_request
    now = datetime(2026, 6, 1, 18, 0, tzinfo=timezone.utc)
    stamp = now.isoformat()
    request = {
        "api_version": "1.0", "mode": "greenhouse_monitoring", "now": stamp,
        "context": {"crop": "tomato", "environment": "greenhouse", "stage": "vegetative", "local_datetime": stamp},
        "readings": {
            "ppfd_series": [{"timestamp": stamp, "value": 100, "unit": "µmol/m²/s"}],
            "lux_series": [{"timestamp": stamp, "value": 1000, "unit": "lux"}],
        },
        "config": {},
    }
    with pytest.raises(ValueError, match="either ppfd_series or lux_series"):
        evaluate_request(request)


def test_lux_conversion_rejects_invalid_factor_and_non_finite_readings():
    now = datetime.now(timezone.utc)
    row = [{"timestamp": now.isoformat(), "value": 1000, "unit": "lux"}]
    with pytest.raises(ValueError, match="factor"):
        convert_lux_series_to_ppfd(row, {**PROFILE, "lux_to_ppfd_factor": 0})
    with pytest.raises(ValueError, match="finite non-negative"):
        convert_lux_series_to_ppfd([{**row[0], "value": float("nan")}], PROFILE)


def test_lux_conversion_requires_explicit_spectrum_profile():
    now = datetime.now(timezone.utc)
    row = [{"timestamp": now.isoformat(), "value": 1000, "unit": "lux"}]
    with pytest.raises(ValueError, match="spectrum_profile"):
        convert_lux_series_to_ppfd(row, {**PROFILE, "spectrum_profile": ""})


def test_backend_passes_rule1_soil_status_into_rule3():
    from rules.backend_adapter import evaluate_request
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    result = evaluate_request({
        "api_version": "1.0", "mode": "greenhouse_monitoring", "now": stamp,
        "context": {"crop": "tomato", "environment": "greenhouse", "stage": "vegetative",
                    "local_datetime": stamp,
                    "soil_analysis": {"timestamp": stamp, "measurements": {"ph": 6.2},
                                      "npk_mode": "device_reported_unverified"}},
        "readings": {"air_temperature": {"value": 27, "unit": "°C", "timestamp": stamp},
                     "air_humidity": {"value": 65, "unit": "%RH", "timestamp": stamp}},
        "config": {},
    })
    assert "rule1" in result["results"]
    assert result["results"]["rule3"]["details"]["factors"].get("soil") == result["results"]["rule1"]["status"]
