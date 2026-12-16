"""D60-R5 deterministic high-water SQLite controls (HW01-HW14)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import sqlite3
import threading

import pytest

import f04_lifecycle_support as L
from f04_test_support import record_f03_authority
from iot import f03_clock, f03_inbox, f03_ledger, f03_outbox, f03_schema
from iot.f03_contracts import (
    AcknowledgementIdentity,
    F03ClockError,
    F03ContractError,
    OperationIdentity,
    compare_instants,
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


def test_HW01_null_high_water_initializes_correctly(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw01')
    try:
        assert f03_clock.high_water(ledger) is None
        assert f03_clock.admit_outside_transaction(
            ledger, '2026-12-11T12:00:08Z', operation='hw01_init'
        ) == '2026-12-11T12:00:08Z'
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08Z'
    finally:
        ledger.close()


def test_HW02_whole_second_z_advances_to_fractional_same_second(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw02')
    try:
        assert f03_clock.admit_outside_transaction(
            ledger, '2026-12-11T12:00:08Z', operation='hw02_seed'
        ) == '2026-12-11T12:00:08Z'
        assert f03_clock.admit_outside_transaction(
            ledger, '2026-12-11T12:00:08.500000Z', operation='hw02_advance'
        ) == '2026-12-11T12:00:08.500000Z'
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08.500000Z'
    finally:
        ledger.close()


def test_HW03_quarter_second_refused_after_half_second_admitted(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw03')
    try:
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='hw03_s0')
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08.500000Z', operation='hw03_s1')
        with pytest.raises(F03ClockError, match='earlier than the durable'):
            f03_clock.admit_outside_transaction(
                ledger, '2026-12-11T12:00:08.250000Z', operation='hw03_regress'
            )
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08.500000Z'
    finally:
        ledger.close()


def test_HW04_whole_second_and_zero_fractional_compare_as_same_instant(tmp_path):
    assert compare_instants('2026-12-11T12:00:08Z', '2026-12-11T12:00:08.000000Z') == 0
    ledger = L.admitted_ledger(tmp_path, name='hw04')
    try:
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='hw04_a')
        assert f03_clock.admit_outside_transaction(
            ledger, '2026-12-11T12:00:08.000000Z', operation='hw04_b'
        ) == '2026-12-11T12:00:08.000000Z'
        assert f03_clock.admit_outside_transaction(
            ledger, '2026-12-11T12:00:08Z', operation='hw04_c'
        ) == '2026-12-11T12:00:08Z'
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08Z'
    finally:
        ledger.close()


def test_HW05_equal_instant_is_admitted_safely(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw05')
    try:
        for instant in ('2026-12-11T12:00:08Z', '2026-12-11T12:00:08.500000Z'):
            assert f03_clock.admit_outside_transaction(ledger, instant, operation='hw05_first') == instant
            assert f03_clock.admit_outside_transaction(ledger, instant, operation='hw05_equal') == instant
            assert f03_clock.high_water(ledger) == instant
    finally:
        ledger.close()


def test_HW06_microsecond_rollover_advances_correctly(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw06')
    try:
        seq = [
            '2026-12-31T23:59:59.999999Z',
            '2027-01-01T00:00:00Z',
            '2027-01-01T00:00:00.000001Z',
        ]
        for idx, inst in enumerate(seq):
            assert f03_clock.admit_outside_transaction(ledger, inst, operation=f'hw06_{idx}') == inst
            assert f03_clock.high_water(ledger) == inst
    finally:
        ledger.close()


def test_HW07_rejected_regression_does_not_mutate_persisted_high_water(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw07')
    try:
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08.500000Z', operation='hw07_seed')
        with pytest.raises(F03ClockError, match='earlier than the durable'):
            f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08.499999Z', operation='hw07_1us_back')
        with pytest.raises(F03ClockError, match='earlier than the durable'):
            f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='hw07_whole_back')
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08.500000Z'
    finally:
        ledger.close()


def test_HW08_failed_or_ignored_update_cannot_report_success(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw08')
    try:
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='hw08_seed')
        # A real SQLite BEFORE UPDATE trigger returning RAISE(IGNORE) produces rowcount=0.
        ledger.execute(
            'CREATE TRIGGER block_hw_update BEFORE UPDATE ON f03_ledger_meta '
            'BEGIN SELECT RAISE(IGNORE); END'
        )
        with pytest.raises(F03ClockError):
            f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:09Z', operation='hw08_blocked')
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08Z'
    finally:
        ledger.close()


def test_HW09_transaction_rollback_restores_previous_durable_state(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw09')
    try:
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08.500000Z', operation='hw09_seed')
        with pytest.raises(RuntimeError, match='abort_tx'):
            with f03_ledger.transaction(ledger):
                assert f03_clock.admit(
                    ledger, '2026-12-11T12:00:09.123456Z', operation='hw09_in_tx'
                ) == '2026-12-11T12:00:09.123456Z'
                assert f03_clock.high_water(ledger) == '2026-12-11T12:00:09.123456Z'
                raise RuntimeError('abort_tx')
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08.500000Z'
    finally:
        ledger.close()


def test_HW10_reopened_sqlite_connection_observes_exact_committed_high_water(tmp_path):
    root = tmp_path / 'hw10'
    ledger1 = L.admitted_ledger(tmp_path, name='hw10')
    try:
        f03_clock.admit_outside_transaction(ledger1, '2026-12-11T12:00:08Z', operation='hw10_s0')
        f03_clock.admit_outside_transaction(ledger1, '2026-12-11T12:00:08.500000Z', operation='hw10_s1')
    finally:
        ledger1.close()

    # Reopen both via F03 open_existing and raw SQLite connection.
    ledger2 = f03_schema.open_existing(root)
    try:
        assert f03_clock.high_water(ledger2) == '2026-12-11T12:00:08.500000Z'
        with pytest.raises(F03ClockError, match='earlier than the durable'):
            f03_clock.admit_outside_transaction(
                ledger2, '2026-12-11T12:00:08.250000Z', operation='hw10_regress'
            )
    finally:
        ledger2.close()

    raw = sqlite3.connect(str(root / f03_schema.LEDGER_FILENAME))
    try:
        row = raw.execute(
            "SELECT trusted_high_water_utc FROM f03_ledger_meta WHERE component='f03_command_ledger'"
        ).fetchone()
        assert row == ('2026-12-11T12:00:08.500000Z',)
    finally:
        raw.close()


def test_HW11_concurrent_writers_cannot_lose_later_admitted_high_water(tmp_path):
    root = tmp_path / 'hw11'
    ledger = L.admitted_ledger(tmp_path, name='hw11')
    try:
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='hw11_seed')
    finally:
        ledger.close()

    db_path = root / f03_schema.LEDGER_FILENAME
    barrier = threading.Barrier(2)

    def _writer(inst: str) -> str:
        c = sqlite3.connect(str(db_path), isolation_level=None, timeout=15.0)
        try:
            barrier.wait(timeout=5.0)
            return f03_clock.admit_outside_transaction(c, inst, operation=f'hw11_{inst}')
        except F03ClockError as exc:
            return f'REFUSED:{type(exc).__name__}'
        finally:
            c.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_late = pool.submit(_writer, '2026-12-11T12:00:08.900000Z')
        f_mid = pool.submit(_writer, '2026-12-11T12:00:08.500000Z')
        r_late = f_late.result(timeout=15.0)
        r_mid = f_mid.result(timeout=15.0)

    assert r_late == '2026-12-11T12:00:08.900000Z'
    assert r_mid in ('2026-12-11T12:00:08.500000Z', 'REFUSED:F03ClockError')

    # Verify CAS protection even on an interleaving without BEGIN IMMEDIATE:
    # if writer B advances between writer A's read and UPDATE, writer A cannot overwrite B.
    reopened = f03_schema.open_existing(root)
    try:
        assert f03_clock.high_water(reopened) == '2026-12-11T12:00:08.900000Z'
    finally:
        reopened.close()

    c1 = sqlite3.connect(str(db_path), isolation_level=None, timeout=15.0)
    c2 = sqlite3.connect(str(db_path), isolation_level=None, timeout=15.0)
    try:
        orig_compare = f03_clock.compare_instants
        interleaved = {'done': False}

        def _race_after_compare(a: str, b: str) -> int:
            res = orig_compare(a, b)
            if not interleaved['done'] and a == '2026-12-11T12:00:09.100000Z':
                interleaved['done'] = True
                f03_clock.admit_outside_transaction(c2, '2026-12-11T12:00:09.900000Z', operation='hw11_racer')
            return res

        # Run without monkeypatching production file permanently: restore in finally.
        f03_clock.compare_instants = _race_after_compare
        try:
            with pytest.raises(F03ClockError):
                f03_clock.admit(c1, '2026-12-11T12:00:09.100000Z', operation='hw11_loser')
        finally:
            f03_clock.compare_instants = orig_compare
        assert f03_clock.high_water(c2) == '2026-12-11T12:00:09.900000Z'
    finally:
        c1.close()
        c2.close()


@pytest.mark.parametrize('bad', [
    '2026-12-11T12:00:08+00:00',
    '2026-12-11T12:00:08',
    '2026-12-11 12:00:08Z',
    '2026-02-31T12:00:08Z',
    '2026-13-01T12:00:08Z',
    '2026-12-11T12:00:08.1234567Z',
    12345,
    None,
])
def test_HW12_malformed_or_noncanonical_instants_remain_refused(tmp_path, bad):
    ledger = L.admitted_ledger(tmp_path, name='hw12')
    try:
        f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='hw12_seed')
        with pytest.raises((F03ClockError, F03ContractError)):
            f03_clock.admit_outside_transaction(ledger, bad, operation='hw12_bad')  # type: ignore[arg-type]
        assert f03_clock.high_water(ledger) == '2026-12-11T12:00:08Z'
    finally:
        ledger.close()


def test_HW13_absent_or_unexpected_ledger_metadata_row_fails_closed(tmp_path):
    ledger = L.admitted_ledger(tmp_path, name='hw13')
    try:
        ledger.execute("DELETE FROM f03_ledger_meta WHERE component='f03_command_ledger'")
        with pytest.raises(F03ClockError):
            f03_clock.admit_outside_transaction(ledger, '2026-12-11T12:00:08Z', operation='hw13_absent')
    finally:
        ledger.close()

    # Duplicate/unexpected metadata rows on an unconstrained metadata table also fail closed.
    mem = sqlite3.connect(':memory:', isolation_level=None)
    try:
        mem.execute(
            'CREATE TABLE f03_ledger_meta ('
            'component TEXT, schema_version INTEGER, installed_at_utc TEXT, '
            'environment TEXT, trusted_high_water_utc TEXT)'
        )
        mem.execute(
            "INSERT INTO f03_ledger_meta VALUES ('f03_command_ledger', 9, '2026-12-11T12:00:00Z', 'broker', NULL)"
        )
        mem.execute(
            "INSERT INTO f03_ledger_meta VALUES ('f03_command_ledger', 9, '2026-12-11T12:00:00Z', 'broker', NULL)"
        )
        with pytest.raises(F03ClockError):
            f03_clock.admit(mem, '2026-12-11T12:00:08Z', operation='hw13_multi')
    finally:
        mem.close()


def test_HW14_stop_expiry_replay_and_outbox_enforce_monotone_contract_after_subsecond_advance(tmp_path):
    t0 = datetime(2026, 12, 11, 12, 0, 8, tzinfo=timezone.utc)
    t_half = t0.replace(microsecond=500000)
    t_quarter = t0.replace(microsecond=250000)

    ledger = L.admitted_ledger(tmp_path, name='hw14')
    try:
        record_f03_authority(ledger, device_id='dev-1')
        pump = PumpSimulation(GreenhouseStore(tmp_path / 'hw14_pump.sqlite'))
        authority = _prepare(ledger, pump, 'hw14-run', now=_z(t0))
        gw, _ = gateway(ledger, pump, t0)

        run_cmd = gw.issue_command(
            submission=_submission(authority, request_id='hw14-run', expires_at=_z(t0 + timedelta(hours=1)))
        ).command
        mark_prepared_command_linked(ledger, request_id='hw14-run', command_id=run_cmd.command_id, now_utc=_z(t0))
        coord = DomainReconciliationCoordinator(
            ledger_conn=ledger,
            domains={'pump': {'service': pump, 'farm': 'farm-1', 'plot': 'plot-1'}},
            clock=lambda: t0,
        )
        corr = coord.correlate(run_cmd)
        coord.resolve_after_wire(run_cmd, correlation=corr)
        op = _start(pump, _ack(pump, pump.get(authority['operation_id'], now=t0), t0), t0)

        # Advance F03 high-water from whole-second 12:00:08Z to 12:00:08.500000Z.
        assert f03_clock.admit_outside_transaction(ledger, _z(t_half), operation='hw14_subsecond_advance') == _z(t_half)
        assert f03_clock.high_water(ledger) == _z(t_half)

        # Outbox claim at regressed 12:00:08.250000Z must refuse; at 12:00:08.500000Z must succeed.
        stop_sub = replace(
            _submission(authority, request_id='hw14-stop', expires_at='2026-12-11T12:00:09Z'),
            intent='pump_stop',
            operation=OperationIdentity(op['operation_id'], op['version']),
            parameters={
                'stop_operation_id': op['operation_id'],
                'stop_operation_version': op['version'],
                'stop_run_command_id': run_cmd.command_id,
                'stop_target_event_id': corr.send_event_id,
            },
        )
        # Re-bind gateway clock to t_half for stop issuance/admission.
        gw._clock = lambda: t_half
        stop_cmd = gw.issue_command(submission=stop_sub).command

        with pytest.raises(F03ClockError, match='earlier than the durable'):
            f03_outbox.claim_next(ledger, owner_token='w1', now_utc=_z(t_quarter))

        claim = f03_outbox.claim_specific(ledger, stop_cmd.command_id, 1, owner_token='w1', now_utc=_z(t_half))
        with pytest.raises(F03ClockError, match='earlier than the durable'):
            f03_outbox._reserve_for_send(ledger, claim, _z(t_quarter))
        pump.record_stop_publication_intent(
            ledger=ledger, submission=stop_sub, command_id=stop_cmd.command_id,
            attempt_no=1, owner_token='w1', now=t_half,
        )
        assert f03_outbox._reserve_for_send(ledger, claim, _z(t_half)).refusal is None
        admission = pump.admit_reserved_stop_publication(
            ledger=ledger, submission=stop_sub, command_id=stop_cmd.command_id,
            attempt_no=1, owner_token='w1', now=t_half,
        )

        # STOP handoff consumption at regressed .250000Z must refuse (0 consumption rows);
        # at .500000Z must succeed.
        with pytest.raises(PumpSimulationError, match='behind the durable F03 high-water'):
            pump.consume_reserved_stop_publication(
                ledger=ledger, submission=stop_sub, command_id=stop_cmd.command_id,
                attempt_no=1, owner_token='w1', wrapper_sha256=admission['wrapper_sha256'],
                now=t_quarter,
            )
        with pump.store._connect() as conn:
            assert conn.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0] == 0

        consumed = pump.consume_reserved_stop_publication(
            ledger=ledger, submission=stop_sub, command_id=stop_cmd.command_id,
            attempt_no=1, owner_token='w1', wrapper_sha256=admission['wrapper_sha256'],
            now=t_half,
        )
        assert consumed['consumed_at_utc'] == '2026-12-11T12:00:08.500000Z'

        # Expiry at exact 12:00:09Z refuses dispatch; replay of ack at 12:00:08.500000Z stays duplicate.
        pump_exp = PumpSimulation(GreenhouseStore(tmp_path / 'hw14_pump_exp.sqlite'))
        authority_exp = _prepare(ledger, pump_exp, 'hw14-exp', now=_z(t_half))
        exp_sub = _submission(authority_exp, request_id='hw14-exp', expires_at='2026-12-11T12:00:09Z')
        exp_cmd = gw.issue_command(submission=exp_sub).command
        assert exp_cmd is not None
        exp_claim = f03_outbox.claim_specific(ledger, exp_cmd.command_id, 1, owner_token='w2', now_utc=_z(t_half))
        exp_res = f03_outbox._reserve_for_send(ledger, exp_claim, '2026-12-11T12:00:09Z')
        assert exp_res.refusal is not None
        assert exp_res.refusal.reason == 'EXPIRED'

        wire_sha = ledger.execute(
            'SELECT wire_sha256 FROM f03_command_ledger WHERE command_id=?',
            (run_cmd.command_id,),
        ).fetchone()[0]
        ack = AcknowledgementIdentity(
            command_id=run_cmd.command_id,
            command_sha256=wire_sha,
            status='received',
            source_id='hw14-src',
        )
        with pytest.raises(F03ClockError, match='earlier than the durable'):
            f03_inbox.apply_ack(ledger, ack, now_utc='2026-12-11T12:00:08.750000Z')
        r1 = f03_inbox.apply_ack(ledger, ack, now_utc='2026-12-11T12:00:09Z')
        r2 = f03_inbox.apply_ack(ledger, ack, now_utc='2026-12-11T12:00:09Z')
        assert r1.outcome == 'recorded_historical'
        assert r2.outcome == 'duplicate'
        r3 = f03_inbox.apply_ack(
            ledger,
            AcknowledgementIdentity(
                command_id=run_cmd.command_id,
                command_sha256=wire_sha,
                status='rejected',
                source_id='hw14-src',
            ),
            now_utc='2026-12-11T12:00:09Z',
        )
        assert r3.outcome == 'conflict'
    finally:
        ledger.close()
