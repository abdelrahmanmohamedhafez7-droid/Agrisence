"""D60-R4 mandatory deterministic clock and STOP-boundary discriminators (CLOCK01-CLOCK12)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import f04_lifecycle_support as L
from f04_test_support import record_f03_authority
from iot import f03_clock, f03_outbox
from iot.f03_contracts import (
    F03ClockError,
    F03ContractError,
    OperationIdentity,
    compare_instants,
    instant_sort_key,
    require_utc_instant,
)
from iot.f03_prepare import mark_prepared_command_linked
from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation, PumpSimulationError
from test_f04_owner_gateway_submission import gateway
from test_f04_pump_connected import _prepare
from test_f04_pump_lifecycle import _submission
from test_m3_d_pump_simulation import _ack, _start


def _z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def _build_whole_second_stop_world(tmp_path, *, now: datetime):
    ledger = L.admitted_ledger(tmp_path, name='clock-stop-ledger')
    record_f03_authority(ledger, device_id='dev-1')
    pump = PumpSimulation(GreenhouseStore(tmp_path / 'pump.sqlite'))
    ts = _z(now)
    authority = _prepare(ledger, pump, 'clock-run', now=ts)
    gw, transport = gateway(ledger, pump, now)
    run_cmd = gw.issue_command(
        submission=_submission(authority, request_id='clock-run', expires_at=_z(now + timedelta(hours=1)))
    ).command
    mark_prepared_command_linked(ledger, request_id='clock-run', command_id=run_cmd.command_id, now_utc=ts)
    coordinator = DomainReconciliationCoordinator(
        ledger_conn=ledger,
        domains={'pump': {'service': pump, 'farm': 'farm-1', 'plot': 'plot-1'}},
        clock=lambda: now,
    )
    correlation = coordinator.correlate(run_cmd)
    coordinator.resolve_after_wire(run_cmd, correlation=correlation)
    op = pump.get(authority['operation_id'], now=now)
    op = _start(pump, _ack(pump, op, now), now)
    stop_sub = replace(
        _submission(authority, request_id='clock-stop', expires_at=_z(now + timedelta(minutes=5))),
        intent='pump_stop',
        operation=OperationIdentity(op['operation_id'], op['version']),
        parameters={
            'stop_operation_id': op['operation_id'],
            'stop_operation_version': op['version'],
            'stop_run_command_id': run_cmd.command_id,
            'stop_target_event_id': correlation.send_event_id,
        },
    )
    return pump, ledger, stop_sub, gw, transport


def test_CLOCK01_identical_whole_second_z_instants_compare_equal():
    a = '2026-12-11T12:00:08Z'
    b = '2026-12-11T12:00:08Z'
    assert instant_sort_key(a) == instant_sort_key(b)
    assert compare_instants(a, b) == 0


def test_CLOCK02_whole_second_z_and_zero_fractional_compare_equal():
    whole = '2026-12-11T12:00:08Z'
    zero_frac = '2026-12-11T12:00:08.000000Z'
    assert instant_sort_key(whole) == instant_sort_key(zero_frac)
    assert compare_instants(whole, zero_frac) == 0
    assert compare_instants(zero_frac, whole) == 0


def test_CLOCK03_whole_second_z_sorts_before_positive_fractional_same_second():
    whole = '2026-12-11T12:00:08Z'
    one_us = '2026-12-11T12:00:08.000001Z'
    frac = '2026-12-11T12:00:08.123456Z'
    assert compare_instants(whole, one_us) == -1
    assert compare_instants(one_us, whole) == 1
    assert compare_instants(whole, frac) == -1
    assert compare_instants(frac, whole) == 1


def test_CLOCK04_fractional_values_with_different_precision_compare_chronologically():
    assert compare_instants('2026-12-11T12:00:08.1Z', '2026-12-11T12:00:08.100000Z') == 0
    assert compare_instants('2026-12-11T12:00:08.05Z', '2026-12-11T12:00:08.5Z') == -1
    assert compare_instants('2026-12-11T12:00:08.5Z', '2026-12-11T12:00:08.12Z') == 1
    assert compare_instants('2026-12-11T12:00:08.000009Z', '2026-12-11T12:00:08.00001Z') == -1


def test_CLOCK05_adjacent_second_ordering_remains_correct():
    assert compare_instants('2026-12-11T12:00:07Z', '2026-12-11T12:00:08Z') == -1
    assert compare_instants('2026-12-11T12:00:07.999999Z', '2026-12-11T12:00:08Z') == -1
    assert compare_instants('2026-12-11T12:00:08Z', '2026-12-11T12:00:07.999999Z') == 1


def test_CLOCK06_microsecond_rollover_from_999999_to_next_whole_second():
    samples = [
        '2026-12-31T23:59:59.999999Z',
        '2027-01-01T00:00:00Z',
        '2027-01-01T00:00:00.000001Z',
    ]
    assert sorted(reversed(samples), key=instant_sort_key) == samples
    assert compare_instants(samples[0], samples[1]) == -1
    assert compare_instants(samples[1], samples[2]) == -1


def test_CLOCK07_internal_utc_plus_00_00_conversion_to_canonical_comparison_boundary(tmp_path):
    whole_dt = datetime(2026, 12, 11, 12, 0, 8, tzinfo=timezone.utc)
    pump, ledger, stop_sub, gw, _ = _build_whole_second_stop_world(tmp_path, now=whole_dt)
    try:
        cmd = gw.issue_command(submission=stop_sub).command
        claim = f03_outbox.claim_specific(ledger, cmd.command_id, 1, owner_token='worker', now_utc=_z(whole_dt))
        pump.record_stop_publication_intent(
            ledger=ledger, submission=stop_sub, command_id=cmd.command_id,
            attempt_no=1, owner_token='worker', now=whole_dt,
        )
        assert f03_outbox._reserve_for_send(ledger, claim, _z(whole_dt)).refusal is None
        admission = pump.admit_reserved_stop_publication(
            ledger=ledger, submission=stop_sub, command_id=cmd.command_id,
            attempt_no=1, owner_token='worker', now=whole_dt,
        )
        assert admission['admitted_at_utc'] == '2026-12-11T12:00:08Z'
        consumed = pump.consume_reserved_stop_publication(
            ledger=ledger, submission=stop_sub, command_id=cmd.command_id,
            attempt_no=1, owner_token='worker', wrapper_sha256=admission['wrapper_sha256'],
            now=whole_dt.astimezone(timezone(timedelta(hours=2))),
        )
        assert consumed['consumed_at_utc'] == '2026-12-11T12:00:08Z'
        assert compare_instants(_z(whole_dt), consumed['consumed_at_utc']) == 0
    finally:
        ledger.close()


@pytest.mark.parametrize('bad', [
    '2026-12-11T12:00:08+00:00',
    '2026-12-11T12:00:08',
    '2026-12-11 12:00:08Z',
    '2026-02-31T12:00:08Z',
    '2026-13-01T12:00:08Z',
    '2026-12-11T12:00:08.1234567Z',
    12345,
])
def test_CLOCK08_noncanonical_or_invalid_wire_timestamps_refused(bad):
    with pytest.raises(F03ContractError):
        require_utc_instant(bad, name='wire_ts')
    with pytest.raises(F03ContractError):
        instant_sort_key(bad)  # type: ignore[arg-type]
    with pytest.raises(F03ContractError):
        compare_instants(bad, '2026-12-11T12:00:08Z')  # type: ignore[arg-type]


def test_CLOCK09_truly_regressed_instant_remains_refused(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='clock-regress-ledger')
    try:
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='seed')
        with pytest.raises(F03ClockError, match='earlier than the durable'):
            f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:07.999999Z', operation='regress_1us')
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08Z'
    finally:
        ledger.close()


def test_CLOCK10_genuine_later_instant_remains_admitted(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='clock-advance-ledger')
    try:
        assert f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:07.999999Z', operation='t0') == '2026-12-11T12:00:07.999999Z'
        assert f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='t1') == '2026-12-11T12:00:08Z'
        assert f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:09.123456Z', operation='t2') == '2026-12-11T12:00:09.123456Z'
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:09.123456Z'
    finally:
        ledger.close()


def test_CLOCK11_expiry_and_equal_instant_semantics_at_whole_fractional_boundaries(tmp_path):
    # At expires_at == 12:00:08.000001Z, now == 12:00:08Z is NOT expired (< 0).
    assert compare_instants('2026-12-11T12:00:08Z', '2026-12-11T12:00:08.000001Z') < 0
    # At expires_at == 12:00:08.000000Z, now == 12:00:08Z IS expired (>= 0).
    assert compare_instants('2026-12-11T12:00:08Z', '2026-12-11T12:00:08.000000Z') >= 0
    whole_dt = datetime(2026, 12, 11, 12, 0, 8, tzinfo=timezone.utc)
    pump, ledger, stop_sub, gw, _ = _build_whole_second_stop_world(tmp_path, now=whole_dt)
    try:
        sub_frac_exp = replace(stop_sub, expires_at_utc='2026-12-11T12:00:08.000001Z')
        cmd = gw.issue_command(submission=sub_frac_exp).command
        claim = f03_outbox.claim_specific(ledger, cmd.command_id, 1, owner_token='worker', now_utc='2026-12-11T12:00:08Z')
        assert claim.command.command_id == cmd.command_id
        with pytest.raises(Exception):
            f03_outbox.claim_specific(ledger, cmd.command_id, 2, owner_token='worker', now_utc='2026-12-11T12:00:08.000001Z')
    finally:
        ledger.close()


def test_CLOCK12_wrong_clock_cannot_authorize_stop_publish_or_debit_water(tmp_path):
    whole_dt = datetime(2026, 12, 11, 12, 0, 8, tzinfo=timezone.utc)
    pump, ledger, stop_sub, gw, transport = _build_whole_second_stop_world(tmp_path, now=whole_dt)
    try:
        cmd = gw.issue_command(submission=stop_sub).command
        claim = f03_outbox.claim_specific(ledger, cmd.command_id, 1, owner_token='worker', now_utc=_z(whole_dt))
        pump.record_stop_publication_intent(
            ledger=ledger, submission=stop_sub, command_id=cmd.command_id,
            attempt_no=1, owner_token='worker', now=whole_dt,
        )
        assert f03_outbox._reserve_for_send(ledger, claim, _z(whole_dt)).refusal is None
        admission = pump.admit_reserved_stop_publication(
            ledger=ledger, submission=stop_sub, command_id=cmd.command_id,
            attempt_no=1, owner_token='worker', now=whole_dt,
        )
        wrong_dt = whole_dt - timedelta(microseconds=1)
        with pytest.raises(PumpSimulationError, match='behind the durable F03 high-water'):
            pump.consume_reserved_stop_publication(
                ledger=ledger, submission=stop_sub, command_id=cmd.command_id,
                attempt_no=1, owner_token='worker', wrapper_sha256=admission['wrapper_sha256'],
                now=wrong_dt,
            )
        with pump.store._connect() as conn:
            assert conn.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0] == 0
        assert pump.accounting_for_resource(stop_sub.resource.resource_key, now=whole_dt)['delivered_today_ml'] == 0
        assert not transport.sent
    finally:
        ledger.close()
