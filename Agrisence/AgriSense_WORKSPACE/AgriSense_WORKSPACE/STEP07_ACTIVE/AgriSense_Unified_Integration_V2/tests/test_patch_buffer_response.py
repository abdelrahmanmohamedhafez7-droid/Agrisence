"""BUG-09: the caller must be told when the buffer has really restarted."""
from datetime import datetime, timedelta, timezone

from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import pytest

import api.app as api_module
from config.settings import SELECTED_FEATURES
from data_collection.data_buffer import DataBuffer, ReadingIntervalRestarted


def reading(timestamp):
    return {**{key: 1.0 for key in SELECTED_FEATURES}, "timestamp": timestamp}


def payload(timestamp):
    return {
        "timestamp": timestamp.isoformat(),
        "features": {"Tair": 25, "Rhair": 65, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
                     "Tout": 20, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 100},
    }


def test_buffer_restart_event_is_distinct_from_unstored_rejection():
    b = DataBuffer()
    t = datetime.now(timezone.utc) - timedelta(minutes=20)
    b.add_reading(reading(t))
    with pytest.raises(ReadingIntervalRestarted, match="Buffer restarted"):
        b.add_reading(reading(t + timedelta(minutes=10)))
    assert len(b) == 1
    assert b.buffer[0]["timestamp"] == t + timedelta(minutes=10)
    with pytest.raises(ValueError, match="later than"):
        b.add_reading(reading(t + timedelta(minutes=10)))
    assert len(b) == 1


def test_single_reading_restart_returns_202_with_truthful_state():
    client = TestClient(api_module.app)
    api_module.buffer.clear()
    try:
        t = datetime.now(timezone.utc) - timedelta(minutes=15)
        assert client.post("/api/v1/readings", json=payload(t)).status_code == 200
        r = client.post("/api/v1/readings", json=payload(t + timedelta(minutes=10)))
        assert r.status_code == 202, r.text
        body = r.json()
        assert body["status"] == "buffer_restarted"
        assert body["current_reading_stored"] is True
        assert body["previous_buffer_discarded"] is True
        assert body["readings_collected"] == 1
        assert client.get("/api/v1/health").json()["buffered_readings"] == 1
        assert client.post("/api/v1/readings", json=payload(t + timedelta(minutes=15))).status_code == 200
    finally:
        api_module.buffer.clear()


def test_batch_restart_reports_partial_and_unprocessed_items():
    client = TestClient(api_module.app)
    api_module.buffer.clear()
    try:
        t = datetime.now(timezone.utc) - timedelta(minutes=25)
        batch = [payload(t), payload(t + timedelta(minutes=5)),
                 payload(t + timedelta(minutes=15)), payload(t + timedelta(minutes=20))]
        r = client.post("/api/v1/readings/batch", json=batch)
        assert r.status_code == 202, r.text
        body = r.json()
        assert body["status"] == "buffer_restarted"
        assert body["index"] == 2
        assert body["accepted_before_restart"] == 2
        assert body["remaining_items_not_processed"] == 1
        assert body["current_reading_stored"] is True
        assert body["readings_collected"] == 1
        assert client.get("/api/v1/health").json()["buffered_readings"] == 1
    finally:
        api_module.buffer.clear()


def test_other_batch_errors_still_return_422_and_do_not_store_failed_row():
    client = TestClient(api_module.app)
    api_module.buffer.clear()
    try:
        t = datetime.now(timezone.utc) - timedelta(minutes=10)
        r = client.post("/api/v1/readings/batch", json=[payload(t), payload(t)])
        assert r.status_code == 422, r.text
        detail = r.json()["detail"]
        assert detail["index"] == 1
        assert detail["accepted_before_error"] == 1
        assert detail["current_reading_stored"] is False
        assert detail["readings_collected"] == 1
    finally:
        api_module.buffer.clear()
