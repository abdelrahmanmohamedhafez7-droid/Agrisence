"""P0-1: trusted per-scope timezone for irrigation calendar-day boundaries.

Day boundaries (rollover, daily accumulation, requested-date comparison,
record-path local_day) are derived in the trusted zone, never from the
incoming timestamp's own offset or from the host system clock.

Uses isolated temporary SQLite databases only.
"""
from datetime import datetime, date, timezone, timedelta

import pytest

from zoneinfo import ZoneInfo

from services.persistence import GreenhouseStore

CAIRO = ZoneInfo("Africa/Cairo")


def make_store(tmp_path, tz=None):
    return GreenhouseStore(tmp_path / "state.sqlite3", timezone=tz)


# --- constructor policy ----------------------------------------------------

def test_default_timezone_is_utc(tmp_path):
    store = GreenhouseStore(tmp_path / "s.sqlite3")
    assert str(store.trusted_tz) == "UTC"


def test_timezone_accepts_iana_name_and_tzinfo(tmp_path):
    store = GreenhouseStore(tmp_path / "s.sqlite3", timezone="Africa/Cairo")
    assert store.trusted_tz.key == "Africa/Cairo"
    store2 = GreenhouseStore(tmp_path / "s2.sqlite3", timezone=CAIRO)
    assert store2.trusted_tz.key == "Africa/Cairo"


def test_blank_timezone_string_means_utc(tmp_path):
    store = GreenhouseStore(tmp_path / "s.sqlite3", timezone="   ")
    assert str(store.trusted_tz) == "UTC"


def test_unparseable_timezone_rejected_not_silently_defaulted(tmp_path):
    with pytest.raises(ValueError):
        GreenhouseStore(tmp_path / "s.sqlite3", timezone="Mars/Olympus4")


def test_non_timezone_values_rejected(tmp_path):
    with pytest.raises(ValueError):
        GreenhouseStore(tmp_path / "s.sqlite3", timezone=datetime(2026, 1, 1, tzinfo=timezone.utc))
    with pytest.raises(ValueError):
        GreenhouseStore(tmp_path / "s.sqlite3", timezone=42)


def test_per_call_timezone_override_is_single_call_only(tmp_path):
    store = make_store(tmp_path, "Africa/Cairo")
    # 2026-11-19T00:10:00+02:00 -> Cairo Nov 19. UTC day is Nov 18.
    event_a = datetime(2026, 11, 19, 0, 10, tzinfo=CAIRO)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-a", event_a, 100)
    assert state["daily_date"] == "2026-11-19"
    # A fresh scope with a one-call UTC override records against 2026-11-18.
    state2 = store.record_confirmed_irrigation("pepper", "p", "m", "e-b",
                                               event_a, 100, timezone="UTC")
    assert state2["daily_date"] == "2026-11-18"
    # ... and the store-wide default for the tomato scope still applies.
    state3 = store.record_confirmed_irrigation("tomato", "p", "m", "e-c",
                                               event_a, 100)
    assert state3["daily_date"] == "2026-11-19"


# --- record path: day boundary ---------------------------------------------

def test_two_events_same_cairo_day_accumulate_not_split_by_own_offset(tmp_path):
    """Event A and Event B are the same Cairo day, but different UTC days and
    different local offsets. Both must count in Cairo Nov 19, never 150ml."""
    store = make_store(tmp_path, "Africa/Cairo")
    # Event A: Cairo Nov 19 00:10 (UTC Nov 18 22:10 -> UTC-date Nov 18)
    state_a = store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-a",
        datetime(2026, 11, 19, 0, 10, tzinfo=CAIRO), 100)
    assert state_a["daily_date"] == "2026-11-19"
    # Event B: UTC Nov 18 22:20 == Cairo Nov 19 00:20. Same Cairo day, newer.
    state_b = store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-b",
        datetime(2026, 11, 18, 22, 20, tzinfo=timezone.utc), 150)
    assert state_b["daily_date"] == "2026-11-19"
    assert state_b["daily_used_ml"] == 250
    assert state_b["cycle_used_ml"] == 250


def test_out_of_order_cairo_event_same_day_does_not_roll_back(tmp_path):
    store = make_store(tmp_path, "Africa/Cairo")
    # Newer event first (UTC Nov 18 22:20, Cairo Nov 19 00:20)
    store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-b",
        datetime(2026, 11, 18, 22, 20, tzinfo=timezone.utc), 200)
    # Older event arrives later (UTC Nov 18 22:10, Cairo Nov 19 00:10)
    state = store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-a",
        datetime(2026, 11, 19, 0, 10, tzinfo=CAIRO), 150)
    assert state["event_recorded"]["out_of_order"] is True
    assert state["daily_date"] == "2026-11-19"
    # Same-day accumulation still counts the out-of-order dose, never reduces it
    assert state["daily_used_ml"] == 350
    # last dose remains the newer event (no rollback)
    assert state["last_dose_time"].startswith("2026-11-18T22:20")


def test_daily_rollover_uses_cairo_date_not_utc_date(tmp_path):
    store = make_store(tmp_path, "Africa/Cairo")
    # Cairo Nov 19 23:30 (UTC Nov 19 21:30)
    store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-1",
        datetime(2026, 11, 19, 23, 30, tzinfo=CAIRO), 200)
    # Cairo Nov 20 00:10 (UTC Nov 19 22:10 -> UTC-date Nov 19): rollover to Nov 20
    state = store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-2",
        datetime(2026, 11, 20, 0, 10, tzinfo=CAIRO), 100)
    assert state["daily_date"] == "2026-11-20"
    assert state["daily_used_ml"] == 100


def test_timestamp_offset_never_controls_the_day(tmp_path):
    """Identical instants, two different incoming offsets -> identical day."""
    store = make_store(tmp_path, "Africa/Cairo")
    # Same instant: 2026-11-19T00:10:00+02:00 == 2026-11-18T22:10:00+00:00
    a = datetime(2026, 11, 19, 0, 10, tzinfo=CAIRO)
    b = datetime(2026, 11, 18, 22, 10, tzinfo=timezone.utc)
    assert a.astimezone(timezone.utc) == b
    store.record_confirmed_irrigation("tomato", "p", "m", "e-a", a, 100)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-b", b, 100)
    # Identical instants -> same Cairo day -> accumulate, not reset by the offset
    assert state["daily_date"] == "2026-11-19"
    assert state["daily_used_ml"] == 200


# --- requested-date comparison ----------------------------------------------

def test_get_irrigation_state_datetime_is_converted_to_trusted_zone(tmp_path):
    store = make_store(tmp_path, "Africa/Cairo")
    store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-1",
        datetime(2026, 11, 19, 0, 10, tzinfo=CAIRO), 100)
    state = store.get_irrigation_state(
        "tomato", "p", "m", datetime(2026, 11, 19, 18, 0, tzinfo=CAIRO))
    assert state is not None
    assert state["daily_date"] == "2026-11-19"
    assert state["daily_used_ml"] == 100


def test_get_irrigation_state_naive_datetime_rejected(tmp_path):
    store = make_store(tmp_path, "Africa/Cairo")
    with pytest.raises(ValueError):
        store.get_irrigation_state("tomato", "p", "m", datetime(2026, 11, 19, 18, 0))


def test_requested_older_date_never_resets_authoritative_day(tmp_path):
    store = make_store(tmp_path, "Africa/Cairo")
    store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-1",
        datetime(2026, 11, 19, 0, 10, tzinfo=CAIRO), 150)
    # Query Cairo Nov 18 (older): flagged, never resets
    state = store.get_irrigation_state(
        "tomato", "p", "m", date(2026, 11, 18))
    assert state["requested_date_before_authoritative"] is True
    assert state["daily_used_ml"] == 150


# --- record path validation -------------------------------------------------

def test_record_rejects_naive_timestamp(tmp_path):
    store = make_store(tmp_path, "Africa/Cairo")
    with pytest.raises(ValueError):
        store.record_confirmed_irrigation(
            "tomato", "p", "m", "e-x",
            datetime(2026, 11, 19, 0, 10), 100)


def test_record_rejects_future_timestamp(tmp_path):
    store = make_store(tmp_path, "Africa/Cairo")
    future = datetime.now(timezone.utc) + timedelta(hours=2)
    with pytest.raises(ValueError):
        store.record_confirmed_irrigation("tomato", "p", "m", "e-x", future, 100)
