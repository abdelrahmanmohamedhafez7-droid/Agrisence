from datetime import datetime, timedelta, timezone
import pytest

from preprocessing.data_validator import DataValidator
from config.settings import SELECTED_FEATURES


def _readings():
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    rows = []
    for index in range(6):
        row = {
            "Tair": 24.0 + index * 0.1, "Rhair": 65.0,
            "CO2air": 500.0, "VentLee": 20.0, "Ventwind": 10.0,
            "Tout": 20.0, "Rhout": 60.0, "Windsp": 2.0,
            "Rain": 0.0, "Iglob": 150.0,
        }
        row["timestamp"] = start + timedelta(minutes=5 * index)
        rows.append(row)
    return rows


def test_data_validator_accepts_training_sequence_shape_and_timing():
    result = DataValidator().validate(_readings())
    assert len(result) == 6
    assert len(result[0]) == 10


def test_data_validator_rejects_missing_timestamp():
    rows = _readings()
    rows[2].pop("timestamp")
    with pytest.raises(ValueError, match="timestamp"):
        DataValidator().validate(rows)


def test_data_validator_rejects_irregular_cadence():
    rows = _readings()
    rows[3]["timestamp"] += timedelta(minutes=1)
    with pytest.raises(ValueError, match="Reading interval"):
        DataValidator().validate(rows)
