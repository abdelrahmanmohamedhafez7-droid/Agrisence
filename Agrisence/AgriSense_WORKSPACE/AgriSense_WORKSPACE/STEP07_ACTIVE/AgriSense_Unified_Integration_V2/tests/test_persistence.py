from datetime import datetime, timezone, timedelta

import pytest

from services.persistence import GreenhouseStore


def test_light_history_survives_store_restart_and_deduplicates(tmp_path):
    db = tmp_path / "state.sqlite3"
    store = GreenhouseStore(db)
    now = datetime.now(timezone.utc).replace(hour=8, minute=0, second=0, microsecond=0)
    samples = [
        {"timestamp": (now - timedelta(minutes=15)).isoformat(), "value": 300, "unit": "umol/m2/s"},
        {"timestamp": now.isoformat(), "value": 320, "unit": "umol/m2/s"},
    ]
    assert store.add_light_samples("ppfd", samples) == 2
    assert store.add_light_samples("ppfd", samples) == 0
    reopened = GreenhouseStore(db)
    restored = reopened.get_light_samples("ppfd", now.date(), timezone.utc)
    assert len(restored) == 2
    assert [x["value"] for x in restored] == [300, 320]


def test_light_history_is_scoped_to_local_calendar_day(tmp_path):
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    utc = timezone.utc
    samples = [
        {"timestamp": "2026-11-14T22:30:00+00:00", "value": 100, "unit": "lux"},
        {"timestamp": "2026-11-15T02:30:00+00:00", "value": 200, "unit": "lux"},
    ]
    store.add_light_samples("lux", samples)
    # UTC+02:00 local date is Nov 15 for both readings.
    from datetime import timezone as tz, timedelta as td
    local_tz = tz(td(hours=2))
    assert len(store.get_light_samples("lux", datetime(2026,11,15,tzinfo=local_tz).date(), local_tz)) == 2


def test_irrigation_state_survives_restart_and_daily_usage_resets(tmp_path):
    db = tmp_path / "state.sqlite3"
    store = GreenhouseStore(db)
    day1 = datetime(2026, 11, 14, 12, tzinfo=timezone.utc)
    state = {
        "daily_used_ml": 120,
        "cycle_used_ml": 250,
        "last_dose_time": day1.isoformat(),
        "last_dose_ml": 120,
        "prev_moisture_vwc_pct": 22,
        "irrigating": False,
        "daily_date": day1.date().isoformat(),
    }
    store.save_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated", state)
    reopened = GreenhouseStore(db)
    restored = reopened.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated", day1.date())
    assert restored["daily_used_ml"] == 120
    assert restored["cycle_used_ml"] == 250
    next_day = reopened.get_irrigation_state("tomato", "peat_perlite", "capacitive_calibrated", day1.date() + timedelta(days=1))
    assert next_day["daily_used_ml"] == 0
    assert next_day["cycle_used_ml"] == 250


def test_confirmed_irrigation_event_is_idempotent(tmp_path):
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    ts = datetime(2026, 11, 15, 7, tzinfo=timezone.utc)
    first = store.record_confirmed_irrigation("tomato", "peat_perlite", "capacitive_calibrated", "evt-1", ts, 100, 25)
    second = store.record_confirmed_irrigation("tomato", "peat_perlite", "capacitive_calibrated", "evt-1", ts, 100, 25)
    assert first["daily_used_ml"] == 100
    assert second["daily_used_ml"] == 100
    assert second["cycle_used_ml"] == 100
    assert second["last_dose_ml"] == 100


def test_invalid_irrigation_state_is_rejected(tmp_path):
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    with pytest.raises(ValueError):
        store.save_irrigation_state("tomato", "peat", "sensor", {"daily_used_ml": -1})


def test_confirmed_dose_duplicate_is_safe_across_store_instances(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    db = tmp_path / "state.sqlite3"
    store_a = GreenhouseStore(db)
    store_b = GreenhouseStore(db)
    ts = datetime(2026, 11, 15, 7, tzinfo=timezone.utc)
    def write(store):
        return store.record_confirmed_irrigation(
            "tomato", "peat_perlite", "capacitive_calibrated", "shared-event", ts, 80, 24
        )
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(write, [store_a, store_b]))
    final = GreenhouseStore(db).get_irrigation_state(
        "tomato", "peat_perlite", "capacitive_calibrated", ts.date()
    )
    assert final["daily_used_ml"] == 80
    assert final["cycle_used_ml"] == 80
