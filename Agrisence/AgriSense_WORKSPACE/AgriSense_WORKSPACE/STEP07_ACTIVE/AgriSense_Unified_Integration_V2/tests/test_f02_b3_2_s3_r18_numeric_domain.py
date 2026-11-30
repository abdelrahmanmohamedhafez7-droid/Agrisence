"""R18 Package-A discovery: exact ledger sums under adversarial float order.

The lifecycle is real and software-only. These probes do not claim a full
numerical-domain proof; they isolate concrete summation-order and aggregate
representability boundaries with independent exact oracles.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from fractions import Fraction
import json
import math

import pytest

import api.app as app
import api.unified_workflow as workflow
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation, PumpSimulationError
from test_f02_b3_2_s3_r2 import dump
from test_f02_b3_2_s3_r16_numerical import history, request as workflow_request
from test_m3_d_pump_simulation import (
    FARM,
    PLOT,
    _ack,
    _confirm,
    _create,
    _good_confirm_evidence,
    _irrigation_block,
    _start,
    _stop,
)


HUGE_DOSE = 2**53
SMALL_DOSE = 0.5
DAILY_AND_CYCLE_CAP = HUGE_DOSE + 4


def _run_confirmed_operation(sim, *, event_prefix, amount, flow, started_at, moisture_value):
    block = _irrigation_block(started_at)
    block["moisture"]["value"] = moisture_value
    block["dose"].update(
        dose_ml=amount,
        max_daily_ml=DAILY_AND_CYCLE_CAP,
        max_cycle_ml=DAILY_AND_CYCLE_CAP,
        max_run_s=60,
        flow_ml_per_min=flow,
    )
    operation = _create(
        sim,
        now=started_at,
        event_id=f"{event_prefix}-create",
        irrigation=block,
    )
    assert operation["reservation_ml"] == float(amount)

    duration = 10 if amount == HUGE_DOSE else 5
    operation = _ack(
        sim, operation, now=started_at + timedelta(seconds=1),
        event_id=f"{event_prefix}-ack",
    )
    operation = _start(
        sim, operation, now=started_at + timedelta(seconds=2),
        event_id=f"{event_prefix}-start",
    )
    stopped_at = started_at + timedelta(seconds=2 + duration)
    operation = _stop(
        sim, operation, now=stopped_at,
        event_id=f"{event_prefix}-stop",
    )
    confirmed_at = stopped_at + timedelta(seconds=1)
    operation = _confirm(
        sim,
        operation,
        now=confirmed_at,
        event_id=f"{event_prefix}-confirm",
        evidence=_good_confirm_evidence(
            confirmed_at,
            delivered_ml=amount,
            flow_ml_per_min=flow,
            execution_duration_s=duration,
        ),
    )
    assert operation["status"] == "confirmed"
    assert operation["delivered_ml"] == float(amount)
    return operation, confirmed_at


def _set_flow(sim, at, flow, event_id):
    return sim.set_policy(
        event_id=event_id,
        farm=FARM,
        plot=PLOT,
        max_daily_ml=DAILY_AND_CYCLE_CAP,
        max_cycle_ml=DAILY_AND_CYCLE_CAP,
        max_run_s=60,
        nominal_flow_ml_per_min=flow,
        reason="R18 bounded exact-summation fixture",
        now=at,
    )


@pytest.mark.parametrize("order", ["small-first", "large-first"])
def test_actual_lifecycle_exact_daily_and_cycle_sum_is_order_independent(
    tmp_path, monkeypatch, order
):
    store = GreenhouseStore(tmp_path / "numeric-domain.sqlite3")
    sim = PumpSimulation(store)
    zone = sim._timezone(FARM)
    local_base = datetime(2026, 6, 2, 12, 0, tzinfo=zone)
    base = local_base.astimezone(timezone.utc)
    large_flow = 6 * HUGE_DOSE
    small_flow = 6.0

    if order == "small-first":
        first, _ = _run_confirmed_operation(
            sim, event_prefix="sum-small-1", amount=SMALL_DOSE,
            flow=small_flow, started_at=base, moisture_value=20,
        )
        second, _ = _run_confirmed_operation(
            sim, event_prefix="sum-small-2", amount=SMALL_DOSE,
            flow=small_flow, started_at=base + timedelta(seconds=400), moisture_value=21,
        )
        _set_flow(sim, base + timedelta(seconds=410), large_flow, "sum-flow-large")
        third, _ = _run_confirmed_operation(
            sim, event_prefix="sum-large", amount=HUGE_DOSE,
            flow=large_flow, started_at=base + timedelta(seconds=800), moisture_value=22,
        )
        _set_flow(sim, base + timedelta(seconds=820), small_flow, "sum-flow-small-final")
        operations = [first, second, third]
    else:
        first, _ = _run_confirmed_operation(
            sim, event_prefix="sum-large", amount=HUGE_DOSE,
            flow=large_flow, started_at=base, moisture_value=20,
        )
        _set_flow(sim, base + timedelta(seconds=20), small_flow, "sum-flow-small")
        second, _ = _run_confirmed_operation(
            sim, event_prefix="sum-small-1", amount=SMALL_DOSE,
            flow=small_flow, started_at=base + timedelta(seconds=400), moisture_value=21,
        )
        third, _ = _run_confirmed_operation(
            sim, event_prefix="sum-small-2", amount=SMALL_DOSE,
            flow=small_flow, started_at=base + timedelta(seconds=800), moisture_value=22,
        )
        operations = [first, second, third]

    # Both persisted insertion orders contain the same exact supported
    # binary64 quantities: 2**53 + 0.5 + 0.5 == 2**53 + 1 as a rational.
    expected_exact = Fraction(HUGE_DOSE) + Fraction(1)
    with store._connect() as connection:
        payload_rows = connection.execute(
            "SELECT payload FROM pump_simulation_operations "
            "WHERE resource_key=? ORDER BY created_at ASC",
            (operations[0]["resource_key"],),
        ).fetchall()
        persisted = [json.loads(row["payload"]) for row in payload_rows]
    persisted_exact = sum((Fraction(row["delivered_ml"]) for row in persisted), Fraction(0))
    assert persisted_exact == expected_exact
    assert Fraction(DAILY_AND_CYCLE_CAP) - persisted_exact == Fraction(3)

    projection, decision_usage = sim.project_simulation_state(
        FARM,
        PLOT,
        now=base + timedelta(seconds=1200),
        _authorization_usage=True,
    )
    # Ordinary float accumulation ties back down to 2**53 in either row order.
    # The private decision value is directed upward and intentionally
    # conservative at this exact half-ULP boundary.
    assert projection["daily_used_ml"] == float(HUGE_DOSE)
    assert projection["current_cycle_usage_ml"] == float(HUGE_DOSE)
    assert decision_usage["daily_used_ml"] == float(HUGE_DOSE + 2)
    assert decision_usage["cycle_used_ml"] == float(HUGE_DOSE + 2)

    eval_at = base + timedelta(seconds=1200)
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return eval_at.replace(tzinfo=None)
            return eval_at.astimezone(tz)

    monkeypatch.setattr(workflow, "datetime", FrozenDateTime)
    monkeypatch.setattr(app, "store", store)
    monkeypatch.setattr(app, "pump_sim", sim)
    request = workflow_request(operations[-1], eval_at)
    request.irrigation["moisture"]["value"] = 23
    request.irrigation["dose"].update(
        dose_ml=3.1,
        max_daily_ml=DAILY_AND_CYCLE_CAP,
        max_cycle_ml=DAILY_AND_CYCLE_CAP,
        max_run_s=60,
        flow_ml_per_min=small_flow,
    )
    before = dump(store)
    correct = workflow._independent_rule4(request)
    assert correct["evaluated"] is True
    assert correct["details"]["decision"] == "irrigate_recommended"
    assert "dose_ml" in correct["details"]
    assert correct["pump_command_sent"] is False
    correct_dose_value = correct["details"]["dose_ml"]
    assert isinstance(correct_dose_value, (int, float)) and not isinstance(correct_dose_value, bool)
    assert math.isfinite(correct_dose_value) and correct_dose_value > 0
    correct_dose = Fraction(correct_dose_value)
    conservative_daily_left = Fraction(DAILY_AND_CYCLE_CAP) - Fraction(decision_usage["daily_used_ml"])
    conservative_cycle_left = Fraction(DAILY_AND_CYCLE_CAP) - Fraction(decision_usage["cycle_used_ml"])
    max_run_volume = Fraction(60) * Fraction(small_flow) / 60
    expected_conservative_advice = min(
        Fraction(request.irrigation["dose"]["dose_ml"]),
        conservative_daily_left,
        conservative_cycle_left,
        max_run_volume,
    )
    assert correct_dose == expected_conservative_advice == Fraction(2)
    assert correct_dose <= Fraction(DAILY_AND_CYCLE_CAP) - persisted_exact == Fraction(3)
    assert dump(store) == before

    # Causal omission: rounded public usage now hides one exact millilitre.
    # The workflow can advise 3.1 mL even though only 3 mL is exactly unused.
    monkeypatch.setattr(PumpSimulation, "_decision_usage_ceiling", staticmethod(float))
    omitted = workflow._independent_rule4(request)
    assert omitted["details"]["decision"] == "irrigate_recommended", omitted
    omitted_dose = Fraction(omitted["details"]["dose_ml"])
    assert omitted_dose > Fraction(DAILY_AND_CYCLE_CAP) - persisted_exact
    assert dump(store) == before

    # The independent create-side exact-row guard prevents the over-cap
    # advisory from becoming durable authority, even under that omission.
    create_block = _irrigation_block(eval_at)
    create_block["moisture"]["value"] = 23
    create_block["dose"].update(
        dose_ml=float(omitted_dose),
        max_daily_ml=DAILY_AND_CYCLE_CAP,
        max_cycle_ml=DAILY_AND_CYCLE_CAP,
        max_run_s=60,
        flow_ml_per_min=small_flow,
    )
    with pytest.raises(PumpSimulationError, match="represented reservation or runtime exceeds"):
        _create(
            sim,
            now=eval_at,
            event_id=f"sum-order-guard-{order}",
            irrigation=create_block,
        )
    assert dump(store) == before


def test_finite_selected_rows_with_unrepresentable_aggregate_fail_closed_without_writes(
    tmp_path, monkeypatch
):
    """Defensive corrupted-ledger fixture, not an ordinary reachable history."""
    now = datetime.now(timezone.utc)
    store = GreenhouseStore(tmp_path / "aggregate-overflow.sqlite3")
    sim, first, second = history(store, now)
    largest = float.fromhex("0x1.fffffffffffffp+1023")
    assert math.isfinite(largest) and Fraction(largest) > 0

    # Each individual persisted quantity is a valid exact binary64 value, but
    # the paired daily and current-cycle sum cannot be represented finitely.
    with store._connect() as connection:
        for operation in (first, second):
            row = connection.execute(
                "SELECT payload FROM pump_simulation_operations WHERE operation_id=?",
                (operation["operation_id"],),
            ).fetchone()
            payload = json.loads(row["payload"])
            payload["delivered_ml"] = largest
            connection.execute(
                "UPDATE pump_simulation_operations SET delivered_ml=?,payload=? WHERE operation_id=?",
                (largest, json.dumps(payload, allow_nan=False), operation["operation_id"]),
            )

    before = dump(store)
    with pytest.raises(PumpSimulationError, match="exact accounting usage is not representable"):
        sim.project_simulation_state(first["farm"], first["plot"], now=now, _authorization_usage=True)
    assert dump(store) == before

    monkeypatch.setattr(app, "store", store)
    monkeypatch.setattr(app, "pump_sim", sim)
    result = workflow._independent_rule4(workflow_request(first, now))
    assert result["evaluated"] is False
    assert result["status"] == "insufficient_data"
    assert result["missing"] == ["state"]
    assert result["pump_command_sent"] is False
    assert dump(store) == before

    # Causal omission of the finite-ceiling rejection turns an exact aggregate
    # greater than maximum binary64 into a false zero-usage decision input.
    monkeypatch.setattr(PumpSimulation, "_decision_usage_ceiling", staticmethod(lambda exact: 0.0))
    _, unsafe_usage = sim.project_simulation_state(
        first["farm"], first["plot"], now=now, _authorization_usage=True)
    assert unsafe_usage["daily_used_ml"] == 0.0
    assert unsafe_usage["cycle_used_ml"] == 0.0
    exact_corrupt_total = Fraction(largest) * 2
    assert Fraction(unsafe_usage["daily_used_ml"]) < exact_corrupt_total
    assert Fraction(unsafe_usage["cycle_used_ml"]) < exact_corrupt_total
