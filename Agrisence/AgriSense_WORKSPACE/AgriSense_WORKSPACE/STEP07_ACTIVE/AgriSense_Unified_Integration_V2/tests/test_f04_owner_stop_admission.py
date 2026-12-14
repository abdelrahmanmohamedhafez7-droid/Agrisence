"""Owner admission controls; these do not establish permission to dispatch."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

import f04_lifecycle_support as L
from f04_test_support import record_f03_authority
from iot.f03_contracts import CommandSubmission, OperationIdentity
from iot.f03_domain import DomainLinkStore
from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
from iot.f03_outbox import DispatchFailure
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation, PumpSimulationError
from test_f04_pump_connected import _prepare
from iot.f03_prepare import mark_prepared_command_linked
from test_f04_pump_lifecycle import _submission
from test_m3_d_pump_simulation import _ack, _start


@pytest.fixture
def world(tmp_path):
    now = datetime.now(timezone.utc)
    ledger = L.admitted_ledger(tmp_path, name='owner-admission-ledger')
    record_f03_authority(ledger, device_id='dev-1')
    path = tmp_path / 'pump.sqlite'
    pump = PumpSimulation(GreenhouseStore(path))
    timestamp = now.isoformat().replace('+00:00', 'Z')
    authority = _prepare(ledger, pump, 'admission', now=timestamp)
    class Transport:
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = True
        def receive(self, timeout_s):
            return None
        def close(self):
            pass
    gateway = L.integrated_gateway(executor=None, environment=L.BROKER_ENV, transport=Transport(),
        clock=lambda: now, ledger_conn=ledger, backend_root=None, enforce_preflight=False)
    issued = gateway.issue_command(submission=_submission(authority, request_id='admission',
        expires_at=(now + timedelta(hours=1)).isoformat().replace('+00:00', 'Z')))
    run = issued.command
    mark_prepared_command_linked(ledger, request_id='admission', command_id=run.command_id, now_utc=timestamp)
    # Normal coordinator records the distinct dispatch-correlation event. The
    # explicit resolution is a unit-level setup, not evidence of MQTT delivery.
    coordinator = DomainReconciliationCoordinator(ledger_conn=ledger,
        domains={'pump': {'service': pump, 'farm': 'farm-1', 'plot': 'plot-1'}},
        clock=lambda: now)
    correlation = coordinator.correlate(run)
    coordinator.resolve_after_wire(run, correlation=correlation)
    assert correlation.send_event_id != authority['event_id']
    op = pump.get(authority['operation_id'], now=now)
    op = _start(pump, _ack(pump, op, now), now)
    run_submission = _submission(authority, request_id='admission-stop',
        expires_at=(now + timedelta(seconds=50)).isoformat().replace('+00:00', 'Z'))
    params = {'stop_operation_id': op['operation_id'], 'stop_operation_version': op['version'],
              'stop_run_command_id': run.command_id, 'stop_target_event_id': correlation.send_event_id}
    stop = replace(run_submission, intent='pump_stop', parameters=params,
                   operation=OperationIdentity(op['operation_id'], op['version']))
    yield pump, ledger, stop, now, path, op
    ledger.close()


def test_owner_admits_and_independent_instance_replays(world):
    pump, ledger, stop, now, path, op = world
    first = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    second = PumpSimulation(GreenhouseStore(path))
    assert second.validate_stop_authorization(ledger=ledger, submission=stop, now=now)['authorization_id'] == first['authorization_id']
    assert second.authorize_stop(ledger=ledger, submission=stop, now=now)['duplicate'] is True
    assert pump.get(op['operation_id'], now=now)['version'] == op['version']


@pytest.mark.parametrize('version', [1, 2, 4, 5])
def test_stale_and_future_owner_versions_refused(world, version):
    pump, ledger, stop, now, _, _ = world
    changed = replace(stop, parameters={**stop.parameters, 'stop_operation_version': version},
                      operation=OperationIdentity(stop.operation.operation_id, version))
    with pytest.raises(PumpSimulationError, match='version'):
        pump.authorize_stop(ledger=ledger, submission=changed, now=now)


@pytest.mark.parametrize('field,value', [('stop_run_command_id','wrong'),
                                         ('stop_target_event_id','wrong'),
                                         ('stop_operation_id','wrong')])
def test_wrong_lineage_refused(world, field, value):
    pump, ledger, stop, now, _, _ = world
    changed = replace(stop, parameters={**stop.parameters, field:value})
    with pytest.raises((PumpSimulationError, DispatchFailure)):
        pump.authorize_stop(ledger=ledger, submission=changed, now=now)


def test_competing_requests_are_serialized_across_instances(world):
    pump, ledger, stop, now, path, _ = world
    other = replace(stop, request_id='different')
    # The F03 live handle is thread-affine. Validate both F03 snapshots on its
    # owning thread, then race only the two real owner SQLite transactions.
    first_lineage = pump._stop_lineage(ledger, stop, now)
    second_lineage = pump._stop_lineage(ledger, other, now)
    first, second = PumpSimulation(GreenhouseStore(path)), PumpSimulation(GreenhouseStore(path))
    first._stop_lineage = lambda *_: first_lineage
    second._stop_lineage = lambda *_: second_lineage
    barrier = Barrier(2)
    def run(service, request):
        barrier.wait(timeout=5)
        try:
            return service.authorize_stop(ledger=ledger, submission=request, now=now)['state']
        except PumpSimulationError as exc:
            return str(exc)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run, first, stop), pool.submit(run, second, other)]
        outcomes = [f.result(timeout=15) for f in futures]
    assert outcomes.count('authorized') == 1
    assert sum('unresolved' in x for x in outcomes) == 1
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_authorizations').fetchone()[0] == 1
        assert conn.execute('SELECT count(*) FROM pump_stop_admissions').fetchone()[0] == 1


def test_lone_raw_row_never_counts_as_admission(world):
    pump, ledger, stop, now, _, _ = world
    admitted = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    with pump.store._connect() as conn:
        row = tuple(conn.execute('SELECT * FROM pump_stop_authorizations WHERE authorization_id=?',
                                 (admitted['authorization_id'],)).fetchone())
        conn.execute('DELETE FROM pump_stop_admissions WHERE authorization_id=?', (admitted['authorization_id'],))
        conn.execute('DELETE FROM pump_stop_authorizations WHERE authorization_id=?', (admitted['authorization_id'],))
        # An otherwise exact raw row alone is not proof of the owner transaction.
        conn.execute('INSERT INTO pump_stop_authorizations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', row)
    with pytest.raises(PumpSimulationError, match='admission evidence'):
        pump.validate_stop_authorization(ledger=ledger, submission=stop, now=now)
    with pytest.raises(PumpSimulationError, match='admission evidence'):
        pump.authorize_stop(ledger=ledger, submission=stop, now=now)


def test_protective_fail_is_not_blocked_and_invalidates_consumption(world):
    pump, ledger, stop, now, _, op = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    failed = pump.transition(op['operation_id'], event_type='fail', event_id='safety-fail',
        expected_version=op['version'], farm=op['farm'], plot=op['plot'], now=now,
        simulation=True, simulation_confirmed=True, evidence={'reason':'safety'})
    assert failed['status'] == 'failed'
    with pytest.raises(PumpSimulationError, match='terminal'):
        pump.validate_stop_authorization(ledger=ledger, submission=stop, now=now)


@pytest.mark.parametrize('value', [True, False, 0, -1, 1.0, '3'])
def test_non_integer_target_versions_refused(world, value):
    pump, ledger, stop, now, _, _ = world
    stop.parameters['stop_operation_version'] = value
    with pytest.raises((PumpSimulationError, ValueError)):
        pump.authorize_stop(ledger=ledger, submission=stop, now=now)


def test_session_change_refuses_consumption(world):
    pump, ledger, stop, now, _, _ = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    record_f03_authority(ledger, device_id='dev-1', session_id='new', authority_revision=2)
    with pytest.raises(PumpSimulationError, match='issuance authority'):
        pump.validate_stop_authorization(ledger=ledger, submission=stop, now=now)


def test_expiry_does_not_remove_existing_owner_row(world):
    pump, ledger, stop, now, _, _ = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    with pytest.raises(PumpSimulationError, match='expired'):
        pump.validate_stop_authorization(ledger=ledger, submission=stop, now=now + timedelta(seconds=51))
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0] == 'authorized'


def test_missing_linked_preparation_refuses(world):
    pump, ledger, stop, now, _, _ = world
    ledger.execute("UPDATE f03_preparation_intent SET state='prepared',command_id=NULL WHERE request_id='admission'")
    ledger.commit()
    with pytest.raises(PumpSimulationError, match='linked preparation'):
        pump.authorize_stop(ledger=ledger, submission=stop, now=now)


def test_timeout_remains_protective(world):
    pump, ledger, stop, now, _, op = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    # Running timeout is service-owned and independent of stop authorization expiry.
    failed = pump.get(op['operation_id'], now=now + timedelta(seconds=400))
    assert failed['status'] == 'failed'
    assert failed['uncertain_ml'] > 0
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0] == 'authorized'


def test_changed_request_conflict_preserves_prior_admission(world):
    pump, ledger, stop, now, _, _ = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    changed = replace(stop, expires_at_utc=(now + timedelta(seconds=55)).isoformat().replace('+00:00', 'Z'))
    with pytest.raises(PumpSimulationError, match='conflict'):
        pump.authorize_stop(ledger=ledger, submission=changed, now=now)
    assert pump.validate_stop_authorization(ledger=ledger, submission=stop, now=now)['state'] == 'authorized'


def test_device_mismatch_is_refused(world):
    pump, ledger, stop, now, _, _ = world
    changed = replace(stop, device=replace(stop.device, device_id='wrong-device'))
    with pytest.raises(PumpSimulationError, match='original run'):
        pump.authorize_stop(ledger=ledger, submission=changed, now=now)
