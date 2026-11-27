"""CP03C-B independent review corrections — B-R1, B-R2, B-R3.

Every test in this module reproduces a confirmed review finding against the
CP03C-B completion checkpoint (`f785ec5`) first: the assertions describe the
CORRECTED behaviour, so they fail on the unfixed code and pin the fix after.

  B-R1  Operation projection and API consistency
        - windowless reads of windowed (A/B) operations must be rejected
          with the SAME controlled 404 as unknown operations (the documented
          explicit-window requirement), never projected through the legacy
          resource key;
        - legacy operation reads and single-snapshot reads stay unchanged.

  B-R2  Group state and safety
        - no eligible group movement while either window is untrusted or
          any group operation is unresolved (simultaneous active operations
          must not lose the active-operation interlock);
        - untrusted is not failed: normal in-flight movement is uncertainty,
          only an actual failure (unknown position after failure) is
          partial_failure; uninitialized, divergent and uncertain stay
          distinguishable via group_status;
        - contradictory internal position-trust projections are rejected;
        - blocked legacy reconciliation is visible on every projection and
          never mistaken for resolved dual-window state.

  B-R3  Migration concurrency
        - schema-version verification happens inside the migration
          transaction, rechecked after the database write lock is held;
        - concurrent store initialization never reseeds already-migrated
          or newly created operations;
        - unsupported future schema versions are rejected safely before
          any DDL runs.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import api.app as api_module
from fastapi.testclient import TestClient

from services.persistence import GreenhouseStore, PersistenceError
from services.vent_contracts import vent_resource_key
from services.vent_controller import (
    _validate_reported_projection,
    evaluate_vent_decision,
)
from test_m3_e_vent_api_integration import (
    _install_clock, _reading_body, _weather_body,
    _evaluate, _transition,
)
from test_m3_e_vent_controller import _decide, _history, _hot, _mk_read, NOW as C_NOW
from test_m3_e_vent_dual_window import (
    FARM, PLOT, NOW, AGE_OPEN,
    _setup, _fixture, _init, _create, _tr, _start_evidence,
    _http_init, _http_create, _http_get_state,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
TERMINAL = ("confirmed", "expired", "failed", "cancelled")


# ---------------------------------------------------------------------------
# B-R1 — operation projection and API consistency
# ---------------------------------------------------------------------------

def test_b_r1_windowless_read_of_windowed_operation_rejected():
    """A/B operation reads require the explicit window (documented 404)."""
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")
    t = NOW + timedelta(seconds=AGE_OPEN)
    op = _create(sim, t, window="a", event_id="r1-create")
    op_id = op["operation_id"]
    _tr(sim, op_id, "r1-ack", "acknowledge", 1, window="a", now=t)

    # Defect (B-R1): the windowless read used to SUCCEED and project the
    # operation through the LEGACY resource key (an uninitialized lane),
    # silently misreporting the owning window's position trust.
    assert sim.project_operation(op_id, farm=FARM, plot=PLOT, now=t) is None
    # Wrong explicit window: identical controlled rejection.
    assert sim.project_operation(op_id, farm=FARM, plot=PLOT,
                                 window="b", now=t) is None
    assert sim.project_operation(op_id, farm=FARM, plot=PLOT,
                                 window="legacy", now=t) is None
    # Correct explicit window: the operation's OWN lane projects honestly.
    view = sim.project_operation(op_id, farm=FARM, plot=PLOT,
                                 window="a", now=t)
    assert view is not None
    assert view["window"] == "a"
    assert view["persisted_status"] == "acknowledged"
    # Window A is initialized and idle-known: trusted — the legacy key's
    # uninitialized projection could never produce this.
    assert view["position_trusted"] is True


def test_b_r1_legacy_operation_reads_remain_windowless_compatible(tmp_path):
    """Legacy (window-less) operations keep their windowless read path."""
    store, sim = _fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)
    view = sim.project_operation("vent-op-fy-c1", farm=FARM, plot=PLOT, now=NOW)
    assert view is not None
    assert view["window"] is None
    assert view["persisted_status"] == "awaiting_ack"
    # Explicit legacy targeting is equally valid.
    view2 = sim.project_operation("vent-op-fy-c1", farm=FARM, plot=PLOT,
                                  window="legacy", now=NOW)
    assert view2 is not None and view2["window"] is None
    # But a physical window may never claim the legacy operation.
    assert sim.project_operation("vent-op-fy-c1", farm=FARM, plot=PLOT,
                                 window="a", now=NOW) is None


def test_b_r1_http_unknown_and_window_mismatch_share_one_404(monkeypatch, tmp_path):
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "r1.sqlite3"))
    from services.vent_simulation import VentSimulation
    sim = VentSimulation(store)
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "vent_sim", sim)
    client = TestClient(api_module.app)
    env = SimpleNamespace(client=client, clock=clock, store=store, sim=sim)

    _http_init(env, window="a", event_id="ia")
    _http_init(env, window="b", event_id="ib")
    env.clock.advance(AGE_OPEN)
    op = _http_create(env, now=env.clock.now(), window="a", event_id="c1")
    assert op.status_code == 200, op.text
    op_id = op.json()["operation"]["operation_id"]

    # For the SAME requested id, a missing window, a wrong window and a
    # genuinely unknown operation are indistinguishable: one controlled
    # detail that only echoes the requested id (no existence/window leak).
    expected = f"unknown vent simulation operation {op_id!r}"
    no_window = client.get(f"/api/v1/vent-simulation/operations/{op_id}",
                           params={"farm": FARM, "plot": PLOT})
    assert no_window.status_code == 404
    assert no_window.json()["detail"] == expected
    wrong = client.get(f"/api/v1/vent-simulation/operations/{op_id}",
                       params={"farm": FARM, "plot": PLOT, "window": "b"})
    assert wrong.status_code == 404
    assert wrong.json()["detail"] == expected
    unknown = client.get("/api/v1/vent-simulation/operations/does-not-exist",
                         params={"farm": FARM, "plot": PLOT})
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == (
        "unknown vent simulation operation 'does-not-exist'")
    ok = client.get(f"/api/v1/vent-simulation/operations/{op_id}",
                    params={"farm": FARM, "plot": PLOT, "window": "a"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["operation"]["window"] == "a"


