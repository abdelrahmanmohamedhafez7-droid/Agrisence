"""M1-B: confirmed-irrigation event ordering, idempotency and replay safety.

Uses isolated temporary SQLite databases only.
"""
from datetime import datetime, timezone, timedelta
import threading
from pathlib import Path

import pytest

from services.persistence import GreenhouseStore, PersistenceError

DAY = datetime(2026, 11, 20, tzinfo=timezone.utc)


def utc(hour, minute=0):
    return DAY.replace(hour=hour, minute=minute, second=0, microsecond=0)


def make_store(tmp_path):
    return GreenhouseStore(tmp_path / "state.sqlite3")


def test_two_events_same_day_accumulate(tmp_path):
    store = make_store(tmp_path)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(10), 100)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-2", utc(12), 100)
    assert state["daily_used_ml"] == 200
    assert state["cycle_used_ml"] == 200
    assert state["last_dose_ml"] == 100
    assert state["last_dose_time"] == utc(12).isoformat()


def test_yesterday_event_arriving_after_today_does_not_roll_back(tmp_path):
    store = make_store(tmp_path)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(14), 200)
    assert state["daily_used_ml"] == 200
    later = store.record_confirmed_irrigation(
        "tomato", "p", "m", "e-yesterday",
        utc(14) - timedelta(days=1), 150)
    assert later["event_recorded"]["out_of_order"] is True
    assert later["daily_date"] == DAY.date().isoformat()
    assert later["daily_used_ml"] == 200  # unchanged, never reduced
    assert later["cycle_used_ml"] == 350  # conservative cumulative total
    assert later["last_dose_time"] == utc(14).isoformat()  # not rolled back
    assert store.get_irrigation_state("tomato", "p", "m", DAY.date())["daily_used_ml"] == 200


def test_midnight_rollover_resets_daily_counter(tmp_path):
    store = make_store(tmp_path)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(23), 200)
    next_day = DAY + timedelta(days=1)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-2",
                                              next_day.replace(hour=1), 100)
    assert state["daily_date"] == next_day.date().isoformat()
    assert state["daily_used_ml"] == 100
    assert state["cycle_used_ml"] == 300


def test_midnight_equivalent_instant_different_offsets_same_ordering(tmp_path):
    """Equivalent instants (same UTC) with different date strings must not double-count."""
    store = make_store(tmp_path)
    t_utc = datetime(2026, 11, 20, 23, 30, tzinfo=timezone.utc)
    t_plus_two = t_utc.astimezone(timezone(timedelta(hours=2)))  # 2026-11-21T01:30+02:00
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", t_utc, 100)
    # replaying the SAME instant (offset rewritten) is identical despite different date strings
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-1", t_plus_two, 100)
    assert state["duplicate"] is True
    assert state["daily_used_ml"] == 100


def test_duplicate_identical_event_is_idempotent(tmp_path):
    store = make_store(tmp_path)
    ts = utc(10)
    first = store.record_confirmed_irrigation("tomato", "p", "m", "e-1", ts, 100, 25)
    second = store.record_confirmed_irrigation("tomato", "p", "m", "e-1", ts, 100, 25)
    assert first["daily_used_ml"] == 100
    assert second["duplicate"] is True
    assert second["daily_used_ml"] == 100
    assert second["cycle_used_ml"] == 100


def test_duplicate_id_conflicting_dose_is_rejected(tmp_path):
    store = make_store(tmp_path)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(10), 100)
    with pytest.raises(PersistenceError):
        store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(10), 999)


def test_duplicate_id_conflicting_timestamp_is_rejected(tmp_path):
    store = make_store(tmp_path)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(10), 100)
    with pytest.raises(PersistenceError):
        store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(11), 100)


def test_duplicate_id_across_scopes_is_rejected(tmp_path):
    store = make_store(tmp_path)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(10), 100, farm="farm-a")
    with pytest.raises(PersistenceError):
        store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(10), 100, farm="farm-b")


def test_parallel_same_id_records_once(tmp_path):
    store = make_store(tmp_path)
    ts = utc(10)
    errors = []
    def write(i):
        try:
            store.record_confirmed_irrigation("tomato", "p", "m", "shared-id", ts, 80)
        except PersistenceError as exc:
            errors.append(str(exc))
    threads = [threading.Thread(target=write, args=(i,)) for i in range(4)]
    for t in threads: t.start()
    for t in threads: t.join()
    final = store.get_irrigation_state("tomato", "p", "m", DAY.date())
    assert final["daily_used_ml"] == 80


def test_parallel_distinct_events_accumulate(tmp_path):
    store = make_store(tmp_path)
    ts = utc(10)
    errors = []
    def write(i):
        try:
            store.record_confirmed_irrigation("tomato", "p", "m", f"e-{i}", ts, 50)
        except PersistenceError as exc:
            errors.append(str(exc))
    threads = [threading.Thread(target=write, args=(i,)) for i in range(4)]
    for t in threads: t.start()
    for t in threads: t.join()
    final = store.get_irrigation_state("tomato", "p", "m", DAY.date())
    assert final["daily_used_ml"] == 200


def test_state_reload_after_store_restart(tmp_path):
    db = tmp_path / "state.sqlite3"
    store = GreenhouseStore(db)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(10), 100)
    reopened = GreenhouseStore(db)
    state = reopened.get_irrigation_state("tomato", "p", "m", DAY.date())
    assert state["daily_used_ml"] == 100
    assert state["last_dose_time"] == utc(10).isoformat()


def test_daily_and_cycle_limits_survive_out_of_order_events(tmp_path):
    """A late event must not silently reduce the authoritative consumption figure."""
    store = make_store(tmp_path)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(14), 500)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-2", utc(15), 500)
    # now record an out-of-order same-day event (earlier than both)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-0", utc(13), 100)
    assert state["cycle_used_ml"] == 1100  # 500 + 500 + 100
    assert state["daily_used_ml"] == 1100  # same day: 500 + 500 + 100


def test_last_dose_time_never_regresses(tmp_path):
    store = make_store(tmp_path)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(14), 100)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-2", utc(15), 100)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-3", utc(16), 100)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-old", utc(11), 100)
    assert state["last_dose_time"] == utc(16).isoformat()


def test_out_of_order_event_is_still_recorded_immutably(tmp_path):
    store = make_store(tmp_path)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(14), 100)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-2", utc(15), 100)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-3", utc(10), 50)
    assert state["event_recorded"]["out_of_order"] is True
    # The event really exists in the immutable log
    assert store.event_is_missing("e-3") is False


def test_get_irrigation_state_never_rolls_back_authoritative_day(tmp_path):
    store = make_store(tmp_path)
    state = store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(14), 250)
    # Querying an older date must not reset the authoritative day counter
    older = store.get_irrigation_state("tomato", "p", "m", (DAY - timedelta(days=1)).date())
    assert older["daily_used_ml"] == 250
    assert older.get("requested_date_before_authoritative") is True
    # Querying today keeps the authoritative figure
    current = store.get_irrigation_state("tomato", "p", "m", DAY.date())
    assert current["daily_used_ml"] == 250


def test_rule4_simulation_observes_authoritative_persisted_state(tmp_path):
    """Rule 4 must see the persisted (never client-claimed) state."""
    store = GreenhouseStore(tmp_path / "state.sqlite3")
    store.record_confirmed_irrigation("tomato", "coco", "tensiometer", "e-1", utc(14), 250)
    state = store.get_irrigation_state("tomato", "coco", "tensiometer", DAY.date())
    assert state["cycle_used_ml"] == 250
    # and an out-of-order replay must not reduce what Rule 4 would read
    store.record_confirmed_irrigation("tomato", "coco", "tensiometer", "e-0", utc(13), 50)
    state = store.get_irrigation_state("tomato", "coco", "tensiometer", DAY.date())
    assert state["cycle_used_ml"] == 300
    assert state["daily_used_ml"] == 300


def test_get_state_with_same_date_is_idempotent(tmp_path):
    store = make_store(tmp_path)
    store.record_confirmed_irrigation("tomato", "p", "m", "e-1", utc(14), 100)
    s1 = store.get_irrigation_state("tomato", "p", "m", DAY.date())
    s2 = store.get_irrigation_state("tomato", "p", "m", DAY.date())
    assert s1["daily_used_ml"] == s2["daily_used_ml"] == 100
