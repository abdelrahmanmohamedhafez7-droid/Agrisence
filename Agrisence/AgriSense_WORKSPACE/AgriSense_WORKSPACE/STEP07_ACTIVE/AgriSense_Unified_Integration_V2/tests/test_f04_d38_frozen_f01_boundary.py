"""Frozen F01 source and conservative F04-owned validation budget controls."""
import json
import subprocess
from pathlib import Path

import pytest
from iot import f01_contracts as F01
from iot.f04_recovery_work import CURRENT, RecoveryWork, RecoveryBudgetExhausted, charge_f01_validation

ROOT=Path(__file__).resolve().parents[1]
FIXTURES=json.loads((ROOT/'tests/fixtures/f01_e2r1/positive.json').read_text())


def test_f01_matches_accepted_git_blob():
    blob=subprocess.check_output(['git','hash-object','iot/f01_contracts.py'],cwd=ROOT,text=True).strip()
    accepted=subprocess.check_output(['git','rev-parse',
        '3649cc69e16ecd49d80ca08a0bf806738a1f888f:'+str((ROOT/'iot/f01_contracts.py').relative_to(
            Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],cwd=ROOT,text=True).strip())))],
        cwd=ROOT,text=True).strip()
    assert blob==accepted=='33b3d6330de56f6df14e97790a25e30c21a0f45f'


@pytest.mark.parametrize('name', sorted(FIXTURES))
def test_f01_v3_validation_uses_no_more_than_two_reserved_strict_parses(name,monkeypatch):
    original=F01.parse_strict_json
    calls=[]
    def observed(raw):
        calls.append(1)
        return original(raw)
    monkeypatch.setattr(F01,'parse_strict_json',observed)
    work=RecoveryWork(); token=CURRENT.set(work)
    try:
        charge_f01_validation()
        F01.validate_message(json.dumps(FIXTURES[name]),
            expected_deployment=F01.Deployment('simulation','lab-sim'),
            expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        assert len(calls) in (1,2)
        assert len(calls)<=work.decodes==2
    finally:
        CURRENT.reset(token)


def test_f01_validation_reservation_exhausts_before_validator_entry(monkeypatch):
    called=[]
    monkeypatch.setattr(F01,'validate_message',lambda *a,**k: called.append(True))
    work=RecoveryWork(max_decodes=1); token=CURRENT.set(work)
    try:
        with pytest.raises(RecoveryBudgetExhausted):
            charge_f01_validation()
            F01.validate_message('{}',expected_deployment=F01.Deployment('simulation','lab-sim'))
        assert not called and work.exhausted and work.decodes==0
    finally:
        CURRENT.reset(token)


def test_connected_f01_strict_parse_calls_are_covered_by_boundary_reservations(tmp_path, f04_plugin_path, monkeypatch):
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
    from test_f04_normal_receiver_reconcile import _normal_run
    original_parse=F01.parse_strict_json
    original_resume=DomainReconciliationCoordinator.resume_domain_reconciliation
    actual=[]; observations=[]
    def traced(raw):
        if CURRENT.get() is not None:
            actual.append(1)
        return original_parse(raw)
    def audited(self,**kwargs):
        start=len(actual)
        result=original_resume(self,**kwargs)
        strict_calls=len(actual)-start
        budget=self.last_recovery_work
        observations.append((strict_calls,budget['f01_reserved']))
        assert strict_calls <= budget['f01_reserved'], observations
        return result
    monkeypatch.setattr(F01,'parse_strict_json',traced)
    monkeypatch.setattr(DomainReconciliationCoordinator,'resume_domain_reconciliation',audited)
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,confirm_fault='before')
    assert any(actual_count>0 for actual_count, reserved in observations)
    print('D38_F01_VALIDATION_AUDIT',json.dumps(observations))


def test_indexed_run_correlation_plan_and_actual_budgeted_selection(tmp_path):
    from iot import f03_connected, f04_recovery_index
    from test_f04_pump_lifecycle import _submission, _prepare, _pump_service, NOW
    from iot import f03_ledger
    import f04_lifecycle_support as lifecycle
    handle=lifecycle.admitted_ledger(tmp_path)
    try:
        owner=_pump_service(tmp_path)
        auth=_prepare(handle,owner,'d38-indexed-run')
        submission=_submission(auth,request_id='d38-indexed-run-command')
        command=f03_ledger.submit(handle,submission,now_utc=NOW).command
        f04_recovery_index.install_owned(handle)
        plan=handle.execute('EXPLAIN QUERY PLAN SELECT command_id FROM f03_command_ledger '
            "INDEXED BY f04_recovery_run_lookup_v1 WHERE operation_id=? AND intent='pump_run' LIMIT 2",
            (command.operation_id,)).fetchall()
        assert any('f04_recovery_run_lookup_v1' in row[3] and 'operation_id=?' in row[3] for row in plan),plan
        work=RecoveryWork(); token=CURRENT.set(work)
        try:
            with pytest.raises(f03_connected.OperationEvidenceRefused,match='dangling_run_no_issue'):
                f03_connected._durable_run_for_operation(handle,command.operation_id)
            assert work.commands==1
        finally:
            CURRENT.reset(token)
    finally:
        handle.close()


def test_owned_authoritative_consumer_sees_earlier_append_and_rollback(tmp_path):
    from iot import f03_inbox, f03_ledger, f04_recovery_index
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
    from test_f04_pump_lifecycle import _submission, _prepare, _pump_service, NOW
    import f04_lifecycle_support as lifecycle
    handle=lifecycle.admitted_ledger(tmp_path)
    try:
        auth=_prepare(handle,_pump_service(tmp_path),'d38-owned-append')
        command=f03_ledger.submit(handle,_submission(auth,request_id='d38-owned-append-command'),now_utc=NOW).command
        f04_recovery_index.install_owned(handle)
        worker=DomainReconciliationCoordinator(ledger_conn=handle,domains={},clock=lambda: NOW)
        def store(key,timestamp):
            f03_inbox._store(handle,receipt_id=key,kind='result',command_id=command.command_id,
                command_sha256=command.command_sha256,payload={'observed_at_utc':timestamp,'outcome':'unknown'},
                now_utc=timestamp,applied=True)
        store('late','2026-12-04T00:00:20Z')
        assert worker._admitted_receipt(command.command_id,'result')[0]=='late'
        handle.execute('BEGIN IMMEDIATE')
        store('early','2026-12-04T00:00:01Z')
        assert worker._admitted_receipt(command.command_id,'result')[0]=='early'
        handle.rollback()
        assert worker._admitted_receipt(command.command_id,'result')[0]=='late'
        handle.execute('BEGIN IMMEDIATE')
        store('early','2026-12-04T00:00:01Z')
        handle.commit()
        assert worker._admitted_receipt(command.command_id,'result')[0]=='early'
    finally:
        handle.close()
