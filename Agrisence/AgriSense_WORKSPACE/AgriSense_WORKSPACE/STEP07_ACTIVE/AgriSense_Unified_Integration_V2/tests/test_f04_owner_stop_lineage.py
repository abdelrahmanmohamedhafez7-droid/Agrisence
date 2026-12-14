"""Normal coordinator event identities, without claiming any broker execution."""
from dataclasses import replace
from types import SimpleNamespace
import json

import pytest

from iot.f03_contracts import OperationIdentity
from iot.f03_domain import DomainLink, correlation_event_id, validate_original_stop_link
from iot.f03_outbox import DispatchFailure
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation, PumpSimulationError
from test_f04_owner_stop_admission import world  # pytest fixture, normal coordinator


def test_normal_coordinator_distinguishes_both_events_and_persists_creation(world):
    pump, ledger, stop, now, _, op = world
    run = stop.parameters['stop_run_command_id']
    corr = ledger.execute('SELECT event_id FROM f03_domain_link WHERE command_id=?', (run,)).fetchone()[0]
    creation = ledger.execute('SELECT event_id FROM f03_preparation_intent WHERE command_id=?', (run,)).fetchone()[0]
    assert corr == correlation_event_id(run)
    assert corr == stop.parameters['stop_target_event_id']
    assert creation == op['created_by_event_id'] and creation != corr
    result = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    with pump.store._connect() as conn:
        saved = conn.execute('SELECT creation_event_id FROM pump_stop_authorizations WHERE authorization_id=?',
                             (result['authorization_id'],)).fetchone()[0]
    assert saved == creation and saved != corr


def test_incorrect_owner_creation_event_refused(world):
    pump, ledger, stop, now, _, op = world
    with pump.store._connect() as conn:
        record = json.loads(conn.execute('SELECT payload FROM pump_simulation_operations WHERE operation_id=?',
                                          (op['operation_id'],)).fetchone()[0])
        record['created_by_event_id'] = 'wrong-creation'
        conn.execute('UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?',
                     (json.dumps(record), op['operation_id']))
    with pytest.raises(PumpSimulationError, match='row and payload disagree'):
        pump.authorize_stop(ledger=ledger, submission=stop, now=now)


def test_incorrect_dispatch_link_refused_even_when_caller_matches_it(world):
    pump, ledger, stop, now, _, _ = world
    run = stop.parameters['stop_run_command_id']
    ledger.execute('UPDATE f03_domain_link SET event_id=? WHERE command_id=?', ('wrong-correlation', run))
    ledger.commit()
    changed = replace(stop, parameters={**stop.parameters, 'stop_target_event_id': 'wrong-correlation'})
    with pytest.raises(PumpSimulationError, match='dispatch correlation event'):
        pump.authorize_stop(ledger=ledger, submission=changed, now=now)


def test_unrelated_preparation_cannot_authorize_target(world):
    pump, ledger, stop, now, _, _ = world
    ledger.execute("UPDATE f03_preparation_intent SET domain_operation_id='other-operation' WHERE request_id='admission'")
    ledger.commit()
    with pytest.raises(PumpSimulationError, match='linked preparation'):
        pump.authorize_stop(ledger=ledger, submission=stop, now=now)


def test_other_run_same_resource_cannot_inherit(world):
    pump, ledger, stop, now, _, _ = world
    # A second F03 run exists for the same resource, but has no domain link to
    # this owner's operation. This checks actual F03 lookup rather than a fake map.
    from iot.f03_ledger import submit
    from test_f04_pump_lifecycle import _submission
    authority = {'operation_id':'other-operation', 'operation_version':1, 'authorized_runtime_s':5}
    other = _submission(authority, request_id='other-run', expires_at=stop.expires_at_utc)
    issued = submit(ledger, other, now_utc=now.isoformat().replace('+00:00', 'Z'))
    changed = replace(stop, parameters={**stop.parameters, 'stop_run_command_id':issued.command.command_id})
    with pytest.raises(DispatchFailure, match='no durable domain link'):
        pump.authorize_stop(ledger=ledger, submission=changed, now=now)


@pytest.mark.parametrize('scope_change', [{'tenant_id':'other'}, {'environment':'other'}, {'mode':'other'}])
def test_different_deployment_or_tenant_refused(world, scope_change):
    pump, ledger, stop, now, _, _ = world
    # Bypass dataclass construction only to exercise a malformed caller object:
    # accepted scope validation itself may reject unknown deployments first.
    from copy import copy
    altered_scope = copy(stop.scope)
    for key, value in scope_change.items():
        object.__setattr__(altered_scope, key, value)
    changed = replace(stop, scope=altered_scope)
    with pytest.raises((PumpSimulationError, ValueError)):
        pump.authorize_stop(ledger=ledger, submission=changed, now=now)


def test_conflicting_owner_and_command_version_refused(world):
    pump, ledger, stop, now, _, _ = world
    changed = replace(stop, operation=OperationIdentity(stop.operation.operation_id, stop.operation.operation_version + 1))
    with pytest.raises(PumpSimulationError, match='versions differ'):
        pump.authorize_stop(ledger=ledger, submission=changed, now=now)


def test_restart_rechecks_identity_and_exact_replay(world):
    pump, ledger, stop, now, path, _ = world
    first = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    restarted = PumpSimulation(GreenhouseStore(path))
    assert restarted.authorize_stop(ledger=ledger, submission=stop, now=now)['duplicate']
    assert restarted.validate_stop_authorization(ledger=ledger, submission=stop, now=now)['authorization_id'] == first['authorization_id']
    run = stop.parameters['stop_run_command_id']
    ledger.execute('UPDATE f03_domain_link SET event_id=? WHERE command_id=?', ('different',run))
    ledger.commit()
    with pytest.raises(DispatchFailure):
        restarted.validate_stop_authorization(ledger=ledger, submission=stop, now=now)


def test_legacy_link_contract_is_not_reinterpreted():
    old = DomainLink('run','op','resource','legacy-event',resolved=True)
    command = SimpleNamespace(resource_key='resource', parameters={'stop_run_command_id':'run',
        'stop_operation_id':'op', 'stop_operation_version':1, 'stop_target_event_id':'legacy-event'})
    assert validate_original_stop_link(command, {'run':old})[0] == old
    command.parameters['stop_target_event_id'] = 'creation-event'
    with pytest.raises(DispatchFailure):
        validate_original_stop_link(command, {'run':old})


def test_missing_owner_creation_event_is_refused(world):
    pump, ledger, stop, now, _, op = world
    with pump.store._connect() as conn:
        conn.execute('DELETE FROM pump_simulation_events WHERE event_id=?', (op['created_by_event_id'],))
    with pytest.raises(PumpSimulationError, match='owner creation event'):
        pump.authorize_stop(ledger=ledger, submission=stop, now=now)


def test_preparation_creation_event_cannot_be_replaced(world):
    pump, ledger, stop, now, _, _ = world
    ledger.execute("UPDATE f03_preparation_intent SET event_id='wrong-event' WHERE request_id='admission'")
    ledger.commit()
    with pytest.raises(PumpSimulationError, match='linked preparation'):
        pump.authorize_stop(ledger=ledger, submission=stop, now=now)


def test_authority_revocation_between_owner_preflight_and_transaction_fails(world):
    from iot.f03_connected import revoke_current_authority, ConnectedAuthorityRefused
    pump, ledger, stop, now, _, _ = world
    original = pump._stop_lineage
    calls = 0
    def revoke_after_first(*args):
        nonlocal calls
        value = original(*args)
        calls += 1
        if calls == 1:
            revoke_current_authority(ledger, stop.device.node_id, now_utc=now.isoformat().replace('+00:00', 'Z'))
        return value
    pump._stop_lineage = revoke_after_first
    with pytest.raises(ConnectedAuthorityRefused):
        pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_authorizations').fetchone()[0] == 0


def test_live_independent_f03_handle_lease_and_owner_replay(world):
    from concurrent.futures import ThreadPoolExecutor
    from iot.f03_schema import admit_owned
    from iot.f02_b1_preflight import SnapshotRejected
    pump, ledger, stop, now, path, _ = world
    first = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    assignment = ledger.assignment
    # Each handle is opened and consumed on its owning thread. A second live
    # holder of the SAME F03 assignment is forbidden by the accepted lease.
    def compete_for_live_f03():
        with pytest.raises(SnapshotRejected, match='ownership already held'):
            admit_owned(assignment)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(compete_for_live_f03).result(timeout=10)
    ledger.close()
    def reopen_and_validate():
        with admit_owned(assignment) as live:
            other = PumpSimulation(GreenhouseStore(path))
            return (other.validate_stop_authorization(ledger=live, submission=stop, now=now),
                    other.authorize_stop(ledger=live, submission=stop, now=now))
    with ThreadPoolExecutor(max_workers=1) as pool:
        validated, replayed = pool.submit(reopen_and_validate).result(timeout=10)
    assert validated['authorization_id'] == first['authorization_id']
    assert replayed['duplicate'] is True
