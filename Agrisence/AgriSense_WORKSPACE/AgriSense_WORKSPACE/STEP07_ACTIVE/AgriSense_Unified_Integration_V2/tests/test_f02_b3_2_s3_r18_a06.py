"""R18 A06 fail-closed conversion and immutable confirmation-authority probes."""
from __future__ import annotations

import pytest

from datetime import datetime, timedelta, timezone
from _deterministic_clock import FIXTURE_NOW_UTC, install as _install_deterministic_clock


@pytest.fixture(autouse=True)
def _deterministic_decision_clock(monkeypatch):
    """Bind the production decision clocks to the same instant the fixtures use.

    Scope: this module only. Tests that deliberately exercise a midnight boundary
    keep their own explicit instants and are unaffected because they never read
    ``now_utc()``. The patch is applied through ``monkeypatch`` and is restored at
    teardown; production source is not modified and the system clock is untouched.
    """
    return _install_deterministic_clock(monkeypatch)


def now_utc():
    """The single evaluation instant, pinned by the deterministic clock fixture."""
    return FIXTURE_NOW_UTC


from fractions import Fraction
import inspect
import json
import textwrap
import threading

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as app
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation, PumpSimulationError
from test_f02_b3_2_s3_r2 import dump
from test_m3_d_pump_simulation import _confirm, _full_run, _good_confirm_evidence


HUGE = 10 ** 400


def _prepared(tmp_path):
    now = now_utc() - timedelta(seconds=95)
    store = GreenhouseStore(tmp_path / "a06.sqlite3")
    sim = PumpSimulation(store)
    operation, _ = _full_run(sim, now=now)
    confirm_at = now + timedelta(seconds=87)
    return store, sim, operation, confirm_at


def _persist_authority_corruption(store, operation, field):
    with store._connect() as connection:
        row = connection.execute(
            "SELECT payload FROM pump_simulation_operations WHERE operation_id=?",
            (operation["operation_id"],),
        ).fetchone()
        payload = json.loads(row["payload"])
        if field == "authorized_dose_ml":
            payload["authorization"]["decision_snapshot"][field] = HUGE
        elif field == "authorized_runtime_s":
            payload[field] = HUGE
            payload["authorization"]["decision_snapshot"]["estimated_run_s"] = HUGE
        else:  # pragma: no cover - test helper contract
            raise AssertionError(field)
        connection.execute(
            "UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?",
            (json.dumps(payload, allow_nan=False), operation["operation_id"]),
        )


def _persist_runtime_authority_mismatch(store, operation):
    with store._connect() as connection:
        row = connection.execute(
            "SELECT payload FROM pump_simulation_operations WHERE operation_id=?",
            (operation["operation_id"],),
        ).fetchone()
        payload = json.loads(row["payload"])
        immutable_runtime = payload["authorization"]["decision_snapshot"]["estimated_run_s"]
        assert payload["authorized_runtime_s"] == immutable_runtime
        payload["authorized_runtime_s"] = immutable_runtime + 1.0
        connection.execute(
            "UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?",
            (json.dumps(payload, allow_nan=False), operation["operation_id"]),
        )


def _http_confirm(monkeypatch, sim, operation, confirm_at, evidence):
    monkeypatch.setattr(app, "pump_sim", sim)
    body = {
        "event_type": "confirm",
        "event_id": "evt-confirm-1",
        "expected_version": operation["version"],
        "farm": operation["farm"],
        "plot": operation["plot"],
        "simulation": True,
        "simulation_confirmed": True,
        "evidence": evidence,
    }
    path = f"/api/v1/pump-simulation/operations/{operation['operation_id']}/transitions"
    with TestClient(app.app, raise_server_exceptions=False) as client:
        return client.post(
            path,
            content=json.dumps(body, allow_nan=False),
            headers={"content-type": "application/json"},
        )


def test_unrepresentable_reported_duration_is_controlled_direct_error_without_writes(tmp_path):
    store, sim, operation, confirm_at = _prepared(tmp_path)
    before = dump(store)
    evidence = _good_confirm_evidence(confirm_at, execution_duration_s=HUGE)
    with pytest.raises(PumpSimulationError, match="execution_duration_s must be a finite non-negative"):
        _confirm(sim, operation, now=confirm_at, evidence=evidence)
    assert dump(store) == before


def test_unrepresentable_reported_duration_has_http_422_envelope_without_writes(tmp_path, monkeypatch):
    store, sim, operation, confirm_at = _prepared(tmp_path)
    before = dump(store)
    response = _http_confirm(
        monkeypatch,
        sim,
        operation,
        confirm_at,
        _good_confirm_evidence(confirm_at, execution_duration_s=HUGE),
    )
    assert response.status_code == 422, response.text
    assert "execution_duration_s" in response.json()["detail"]
    assert dump(store) == before


@pytest.mark.parametrize("field", ["authorized_dose_ml", "authorized_runtime_s"])
def test_unrepresentable_immutable_authority_is_controlled_direct_error_without_writes(tmp_path, field):
    store, sim, operation, confirm_at = _prepared(tmp_path)
    _persist_authority_corruption(store, operation, field)
    before = dump(store)
    with pytest.raises(PumpSimulationError, match="representable|authorization|authorized runtime"):
        _confirm(sim, operation, now=confirm_at, evidence=_good_confirm_evidence(confirm_at))
    assert dump(store) == before


@pytest.mark.parametrize("field", ["authorized_dose_ml", "authorized_runtime_s"])
def test_unrepresentable_immutable_authority_has_http_422_envelope_without_writes(
    tmp_path, monkeypatch, field
):
    store, sim, operation, confirm_at = _prepared(tmp_path)
    _persist_authority_corruption(store, operation, field)
    before = dump(store)
    response = _http_confirm(
        monkeypatch,
        sim,
        operation,
        confirm_at,
        _good_confirm_evidence(confirm_at),
    )
    assert response.status_code == 422, response.text
    assert "authorization" in str(response.json()["detail"]).lower() or "runtime" in str(response.json()["detail"]).lower()
    assert dump(store) == before


def test_persisted_runtime_authority_mismatch_is_rejected_without_writes(tmp_path):
    store, sim, operation, confirm_at = _prepared(tmp_path)
    _persist_runtime_authority_mismatch(store, operation)
    before = dump(store)
    with pytest.raises(PumpSimulationError, match="inconsistent with the immutable authorization snapshot"):
        _confirm(sim, operation, now=confirm_at, evidence=_good_confirm_evidence(confirm_at))
    assert dump(store) == before


def test_persisted_runtime_authority_mismatch_has_http_422_without_writes(tmp_path, monkeypatch):
    store, sim, operation, confirm_at = _prepared(tmp_path)
    _persist_runtime_authority_mismatch(store, operation)
    before = dump(store)
    response = _http_confirm(
        monkeypatch, sim, operation, confirm_at, _good_confirm_evidence(confirm_at)
    )
    assert response.status_code == 422, response.text
    assert "immutable authorization snapshot" in str(response.json()["detail"]).lower()
    assert dump(store) == before


def test_authorized_runtime_snapshot_guard_omission_recreates_widening(tmp_path, monkeypatch):
    import services.pump_simulation as module

    source = textwrap.dedent(inspect.getsource(PumpSimulation._authorized_runtime_from_snapshot))
    guard = '''    if runtime != authorized:
        raise PumpSimulationError(
            "persisted authorized runtime is inconsistent with the immutable authorization snapshot; failing closed"
        )
'''
    assert source.count(guard) == 1
    namespace = dict(module.__dict__)
    exec(compile(source.replace(guard, "", 1), "<omit-a06-runtime-snapshot-guard>", "exec"), namespace)
    monkeypatch.setattr(
        PumpSimulation, "_authorized_runtime_from_snapshot",
        namespace["_authorized_runtime_from_snapshot"],
    )

    store, sim, operation, confirm_at = _prepared(tmp_path)
    _persist_runtime_authority_mismatch(store, operation)
    before = dump(store)
    confirmed = _confirm(
        sim, operation, now=confirm_at, evidence=_good_confirm_evidence(confirm_at)
    )
    assert confirmed["status"] == "confirmed"
    assert not confirmed["physical_pump_command"]
    snapshot_runtime = confirmed["authorization"]["decision_snapshot"]["estimated_run_s"]
    assert confirmed["authorized_runtime_s"] == snapshot_runtime + 1.0
    assert dump(store) != before


def test_concurrent_policy_commit_between_advisory_and_create_is_recomputed_and_durable(tmp_path):
    """Distinct from R16's in-snapshot writer: creation waits, then reads the commit."""
    from api.unified_workflow import _independent_rule4
    from test_f02_b3_2_s3_r16_numerical import history, request, set_limit
    from test_m3_d_pump_simulation import _create, _irrigation_block

    now = now_utc()
    store = GreenhouseStore(tmp_path / "concurrent-create.sqlite3")
    sim, first, second = history(store, now)
    set_limit(sim, first, now - timedelta(seconds=10), 149.1)
    before_advisory = dump(store)
    stale_advisory = _independent_rule4(request(first, now))
    assert stale_advisory["details"]["dose_ml"] == 0.9
    assert dump(store) == before_advisory

    writer_locked = threading.Event()
    release_writer = threading.Event()
    create_started = threading.Event()
    create_finished = threading.Event()
    outcomes = {}
    key = first["resource_key"]

    def concurrent_policy_writer():
        connection = store._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE pump_simulation_policies SET max_daily_ml=? WHERE resource_key=?",
                (149.0, key),
            )
            writer_locked.set()
            if not release_writer.wait(5):
                raise AssertionError("test writer was not released")
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_from_stale_advisory():
        create_started.set()
        block = _irrigation_block(now)
        block["dose"]["dose_ml"] = stale_advisory["details"]["dose_ml"]
        block["moisture"]["value"] = 22
        try:
            outcomes["operation"] = _create(
                sim, now=now, event_id="a06-concurrent-create", irrigation=block
            )
        except BaseException as exc:  # propagate thread failures to the test
            outcomes["error"] = exc
        finally:
            create_finished.set()

    writer = threading.Thread(target=concurrent_policy_writer, name="a06-policy-writer")
    creator = threading.Thread(target=create_from_stale_advisory, name="a06-creator")
    writer.start()
    assert writer_locked.wait(5), "writer did not acquire BEGIN IMMEDIATE"
    creator.start()
    assert create_started.wait(5)
    assert not create_finished.wait(0.1), "create completed while the competing writer held the write lock"
    release_writer.set()
    writer.join(5)
    creator.join(5)
    assert not writer.is_alive() and not creator.is_alive()
    assert "error" not in outcomes, repr(outcomes.get("error"))

    operation = outcomes["operation"]
    assert operation["reservation_ml"] == 0.8
    assert operation["authorization"]["policy"]["max_daily_ml"] == 149.0
    assert Fraction(first["delivered_ml"]) + Fraction(second["delivered_ml"]) + Fraction(operation["reservation_ml"]) <= Fraction(149)
    assert Fraction(first["delivered_ml"]) + Fraction(second["delivered_ml"]) + Fraction(stale_advisory["details"]["dose_ml"]) > Fraction(149)

    reopened = PumpSimulation(GreenhouseStore(store.db_path))
    durable = reopened.get(operation["operation_id"], now=now)
    assert durable["reservation_ml"] == 0.8
    assert durable["authorization"]["policy"]["max_daily_ml"] == 149.0


def test_workflow_policy_cycle_and_usage_share_one_snapshot_during_concurrent_commit(tmp_path, monkeypatch):
    """R16 changed policy only; this adds concurrent cycle-budget and usage changes."""
    import api.app as api_app
    import api.unified_workflow as workflow
    from api.unified_workflow import _independent_rule4
    from test_f02_b3_2_s3_r16_numerical import history, request, set_limit

    now = now_utc()
    store = GreenhouseStore(tmp_path / "concurrent-snapshot.sqlite3")
    sim, first, second = history(store, now, cycle_limit=149)
    set_limit(sim, first, now - timedelta(seconds=5), 149.0)
    monkeypatch.setattr(api_app, "store", store)
    original_resolver = workflow.resolve_effective_policy

    def concurrent_state_change(connection, key, dose=None):
        # The workflow has already read the cycle and operation rows from its
        # explicit BEGIN snapshot. Commit all three related state changes on a
        # second real SQLite connection before policy resolution continues.
        writer = store._connect()
        try:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute(
                "UPDATE pump_simulation_policies SET max_daily_ml=? WHERE resource_key=?",
                (149.1, key),
            )
            writer.execute(
                "UPDATE pump_simulation_cycles SET budget_ml=? WHERE resource_key=? AND status='active'",
                (300.0, key),
            )
            row = writer.execute(
                "SELECT payload FROM pump_simulation_operations WHERE operation_id=?",
                (first["operation_id"],),
            ).fetchone()
            payload = json.loads(row["payload"])
            payload["delivered_ml"] = 148.5
            writer.execute(
                "UPDATE pump_simulation_operations SET delivered_ml=?,payload=? WHERE operation_id=?",
                (148.5, json.dumps(payload, allow_nan=False), first["operation_id"]),
            )
            writer.commit()
        except BaseException:
            writer.rollback()
            raise
        finally:
            writer.close()
        return original_resolver(connection, key, dose)

    monkeypatch.setattr(workflow, "resolve_effective_policy", concurrent_state_change)
    result = _independent_rule4(request(first, now))
    assert result["effective_policy"]["max_daily_ml"] == 149.0
    assert result["simulation_projection"]["current_cycle_budget_ml"] == 149.0
    assert result["simulation_projection"]["daily_used_ml"] == 148.1
    assert result["simulation_projection"]["current_cycle_usage_ml"] == 148.1
    assert result["details"]["dose_ml"] == 0.8
    assert not result["pump_command_sent"]
    assert Fraction(first["delivered_ml"]) + Fraction(second["delivered_ml"]) + Fraction(result["details"]["dose_ml"]) <= Fraction(149)
    assert Fraction(first["delivered_ml"]) + Fraction(second["delivered_ml"]) + Fraction(0.9) > Fraction(149)

    with store._connect() as connection:
        assert connection.execute(
            "SELECT max_daily_ml FROM pump_simulation_policies WHERE resource_key=?", (first["resource_key"],)
        ).fetchone()[0] == 149.1
        assert connection.execute(
            "SELECT budget_ml FROM pump_simulation_cycles WHERE resource_key=? AND status='active'",
            (first["resource_key"],),
        ).fetchone()[0] == 300.0
        assert connection.execute(
            "SELECT delivered_ml FROM pump_simulation_operations WHERE operation_id=?",
            (first["operation_id"],),
        ).fetchone()[0] == 148.5


def test_valid_immutable_runtime_and_duration_control_still_confirms(tmp_path):
    store, sim, operation, confirm_at = _prepared(tmp_path)
    evidence = _good_confirm_evidence(confirm_at)
    result = _confirm(sim, operation, now=confirm_at, evidence=evidence)
    assert result["status"] == "confirmed"
    assert result["delivered_ml"] > 0
    assert not result["physical_pump_command"]
    with store._connect() as connection:
        row = connection.execute(
            "SELECT payload FROM pump_simulation_operations WHERE operation_id=?",
            (operation["operation_id"],),
        ).fetchone()
        persisted = json.loads(row["payload"])
    assert persisted["authorization"]["decision_snapshot"]["estimated_run_s"] == persisted["authorized_runtime_s"]
