"""Actual connected-owner recovery under synthetic ineligible F03 history."""
from dataclasses import replace
from datetime import timedelta

from iot import f03_inbox, f03_ledger, f04_recovery_index
from iot.f03_contracts import OperationIdentity
from test_f04_normal_receiver_reconcile import _normal_run
from test_f04_pump_lifecycle import _submission, _iso


def _populate_owned_history(ledger, run, stop, authority, clock):
    # Explicitly provision the one-time index outside the measured recovery calls.
    f04_recovery_index.install_owned(ledger)
    now = _iso(clock())
    before = _iso(clock() - timedelta(seconds=1))
    prototype = _submission(authority, request_id='history-prototype', expires_at=before)
    # Real F03 submit creates expired commands, so no synthetic history carries
    # dispatch authority or adds an outbox intent. Each gets a unique operation.
    for i in range(10000):
        submission = replace(prototype, request_id=f'history-{i:05d}',
                             operation=OperationIdentity(f'history-op-{i:05d}', 1))
        result = f03_ledger.submit(ledger, submission, now_utc=now,
                                   command_id=f'000-history-{i:05d}')
        assert result.command.disposition == 'EXPIRED'
    # These are explicit disposable, historical applied=0 stress rows, not
    # authenticated device reports or measurement provenance. The real RUN/STOP
    # and the qualifying measurement above arrived over the connected path.
    ledger.execute('BEGIN IMMEDIATE')
    try:
        for command, prefix in ((run, 'run'), (stop, 'stop')):
            for i in range(5000):
                payload = {'evidence_kind': 'operation_evidence', 'delivered_ml': None, 'stress': i}
                f03_inbox._store(ledger, receipt_id=f'000-{prefix}-{i:05d}', kind='result',
                                 command_id=command.command_id,
                                 command_sha256=command.command_sha256,
                                 payload=payload, now_utc=now, applied=False)
        ledger.commit()
    except BaseException:
        ledger.rollback()
        raise


def test_d37_actual_connected_recovery_after_10000_commands_and_5000_receipts_each(tmp_path, f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, measurement=True,
                confirm_fault='before', recovery_hook=_populate_owned_history)


def test_d37_decode_exhaustion_is_incomplete_then_recovers_without_debit(tmp_path, f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, measurement=True,
                confirm_fault='before', exhaust_first_recovery=True)


def _populate_for_command_mutation(ledger, run, stop, authority, clock):
    _populate_owned_history(ledger,run,stop,authority,clock)
    now = _iso(clock())
    prototype = _submission(authority, request_id='mutation-prototype',
                            expires_at=_iso(clock() - timedelta(seconds=1)))
    # Nine extra ineligible rows put the actual connected operation at the end
    # of the outer page, exposing nested work beyond the shared budget.
    for i in range(9):
        submission=replace(prototype,request_id=f'mutation-history-{i}',
                           operation=OperationIdentity(f'mutation-op-{i}',1))
        result=f03_ledger.submit(ledger,submission,now_utc=now,
                                 command_id=f'000-history-z-{i}')
        assert result.command.disposition=='EXPIRED'


def test_d37_mutating_command_enforcement_violates_actual_connected_budget(tmp_path, f04_plugin_path, monkeypatch):
    from iot.f04_recovery_work import RecoveryWork
    original=RecoveryWork.require
    def mutant(self,name,amount=1):
        if name != 'commands':
            original(self,name,amount)
    monkeypatch.setattr(RecoveryWork,'require',mutant)
    _normal_run(tmp_path, f04_plugin_path, qualified=True, measurement=True,
                confirm_fault='before', recovery_hook=_populate_for_command_mutation,
                expect_budget_violation=True)
