from datetime import datetime, timedelta, timezone

import pytest

from config.settings import SELECTED_FEATURES
from preprocessing.data_validator import DataValidator


def valid_readings():
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    values = {
        "Tair": 25.0, "Rhair": 65.0, "CO2air": 500.0,
        "VentLee": 20.0, "Ventwind": 10.0, "Tout": 20.0,
        "Rhout": 60.0, "Windsp": 2.0, "Rain": 0.0, "Iglob": 250.0,
    }
    return [
        {**values, "timestamp": start + timedelta(minutes=5 * i)}
        for i in range(6)
    ]


@pytest.mark.parametrize("feature,value", [
    ("Tair", -50.1), ("Tair", 60.1),
    ("Rhair", -0.1), ("Rhair", 100.1),
    ("CO2air", -1), ("CO2air", 10001),
    ("VentLee", -1), ("VentLee", 100.1),
    ("Ventwind", -1), ("Ventwind", 100.1),
    ("Tout", -50.1), ("Tout", 60.1),
    ("Rhout", -0.1), ("Rhout", 100.1),
    ("Windsp", -0.001),
    ("Rain", -0.001), ("Rain", 1.001), ("Rain", 0.5),
    ("Iglob", -0.001), ("Iglob", 2000.1),
])
def test_rejects_values_outside_configured_physical_or_sanity_bounds(feature, value):
    rows = valid_readings()
    rows[2][feature] = value
    with pytest.raises(ValueError, match=feature):
        DataValidator().validate(rows)


def test_normalizes_only_tiny_binary_rain_floating_point_noise():
    rows = valid_readings()
    rows[0]["Rain"] = 1.0 - 5e-7
    rows[1]["Rain"] = 5e-7
    result = DataValidator().validate(rows)
    rain_index = SELECTED_FEATURES.index("Rain")
    assert result[0][rain_index] == 1.0
    assert result[1][rain_index] == 0.0


def test_wind_speed_upper_bound_is_not_guessed_without_a_documented_unit():
    rows = valid_readings()
    rows[0]["Windsp"] = 1000.0
    assert len(DataValidator().validate(rows)) == 6
