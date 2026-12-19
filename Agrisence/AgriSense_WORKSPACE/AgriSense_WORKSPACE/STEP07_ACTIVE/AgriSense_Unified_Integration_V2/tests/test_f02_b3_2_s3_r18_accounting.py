"""R18 accounting evidence: real event-day histories, plus defensive fallback."""
import pytest
from datetime import datetime,timedelta,timezone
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
import pytest
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation,PumpSimulationError
from test_f02_b3_2_s3_r16_numerical import assert_persisted_accounting_exact
from test_m3_d_pump_simulation import _create,_ack,_start,_stop,_confirm,_good_confirm_evidence,_irrigation_block


@pytest.mark.parametrize('kind',['fail','cancel','failed-confirm'])
def test_actual_fault_event_day_not_creation_day_with_cross_midnight(kind,tmp_path,monkeypatch):
    now=datetime(2026,6,2,23,59,0,tzinfo=timezone.utc);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now)
    if kind=='failed-confirm':
        op=_ack(sim,op,now=now+timedelta(seconds=1));op=_start(sim,op,now=now+timedelta(seconds=2));op=_stop(sim,op,now=now+timedelta(seconds=86));fault=now+timedelta(seconds=87)
        out=_confirm(sim,op,now=fault,evidence=_good_confirm_evidence(fault,delivered_ml=1))
        assert out['status']=='failed'
    else:
        fault=now+timedelta(seconds=61)
        out=sim.transition(op['operation_id'],event_type=kind,event_id='cross-midnight-'+kind,expected_version=op['version'],now=fault,farm=op['farm'],plot=op['plot'],simulation=True,simulation_confirmed=True,evidence={'reason':'synthetic fixture'})
        assert out['status']==('failed' if kind=='fail' else 'cancelled')
    assert out['uncertain_ml']==150 and out['delivered_ml']==0 and not out['physical_pump_command']
    tz=sim._timezone(op['farm']);yesterday=assert_persisted_accounting_exact(sim,op,now,tz);today=assert_persisted_accounting_exact(sim,op,fault,tz)
    assert yesterday['_exact_daily_used']==0 and today['_exact_daily_used']==150
    assert today['_exact_cycle_used']==Fraction(150)
    with store._connect() as c:
        event=c.execute('SELECT event_type,outcome,timestamp_utc FROM pump_simulation_events WHERE operation_id=? ORDER BY rowid DESC LIMIT 1',(op['operation_id'],)).fetchone()
    assert event['event_type']==('confirm' if kind=='failed-confirm' else kind)
    assert event['outcome']==('flow_fault' if kind=='failed-confirm' else out['status'])
    assert datetime.fromisoformat(event['timestamp_utc']).date()==fault.date()

    # Causal attribution mutation: using creation day instead of the persisted
    # fail/cancel/failed-confirm event day erases this reachable uncertainty
    # from the next day's daily usage while leaving cycle usage unchanged.
    original = sim._op_day_evidence
    def created_day_only(record, events, zone):
        if record.get('operation_id') == op['operation_id']:
            created = datetime.fromisoformat(record['created_at'])
            return None, sim._local_day(created, zone)
        return original(record, events, zone)
    monkeypatch.setattr(sim, '_op_day_evidence', created_day_only)
    with store._connect() as connection:
        mutated = sim._usage_today_and_lifetime(
            connection, op['resource_key'], fault, tz, exact_authorization=True)
    assert mutated['_exact_daily_used'] == 0
    assert mutated['_exact_cycle_used'] == Fraction(150)


def test_missing_fault_event_created_day_fallback_defensive_malformed_fixture(tmp_path):
    now=datetime(2026,6,2,23,59,0,tzinfo=timezone.utc);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now);fault=now+timedelta(seconds=61)
    out=sim.transition(op['operation_id'],event_type='fail',event_id='fault-to-remove',expected_version=op['version'],now=fault,farm=op['farm'],plot=op['plot'],simulation=True,simulation_confirmed=True,evidence={'reason':'synthetic'})
    assert out['status']=='failed'
    # Deliberately corrupt the event history to exercise the legacy/defensive
    # fallback; this is not a reachable ordinary transition.
    with store._connect() as c:c.execute("DELETE FROM pump_simulation_events WHERE event_id='fault-to-remove'")
    tz=sim._timezone(op['farm']);before=assert_persisted_accounting_exact(sim,op,now,tz);after=assert_persisted_accounting_exact(sim,op,fault,tz)
    assert before['_exact_daily_used']==150 and after['_exact_daily_used']==0
    assert after['_exact_cycle_used']==150


INVALID_ROWS=[('missing','missing'),('none',None),('empty',''),('numeric-string','1'),('true',True),('false',False),('negative',-1),('infinite',float('inf')),('nan',float('nan')),('overflow',10**400),('inexact-int',2**53+1)]


def corrupt_selected(store,op,field,value):
    import json
    with store._connect() as c:
        record=json.loads(c.execute('SELECT payload FROM pump_simulation_operations WHERE operation_id=?',(op['operation_id'],)).fetchone()[0])
        if value=='missing':record.pop(field)
        else:record[field]=value
        c.execute('UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?',(json.dumps(record),op['operation_id']))


def selected_history(tmp_path,kind):
    from test_m3_d_pump_simulation import _full_run
    now=datetime(2026,6,2,12,0,0,tzinfo=timezone.utc);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store)
    if kind=='active':op=_create(sim,now=now);field='reservation_ml'
    elif kind=='confirmed':
        op,_=_full_run(sim,now=now);t=now+timedelta(seconds=87);op=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t));field='delivered_ml'
    else:
        op=_create(sim,now=now);op=sim.transition(op['operation_id'],event_type='fail',event_id='failed',expected_version=op['version'],farm=op['farm'],plot=op['plot'],now=now+timedelta(seconds=1),simulation=True,simulation_confirmed=True,evidence={'reason':'synthetic'});field='uncertain_ml'
    return store,sim,op,field,now+timedelta(seconds=100)


@pytest.mark.parametrize('kind',['active','confirmed','failed'])
@pytest.mark.parametrize('label,value',INVALID_ROWS,ids=[x[0] for x in INVALID_ROWS])
def test_selected_malformed_persisted_accounting_value_is_controlled_and_not_written(tmp_path,kind,label,value):
    from services.pump_simulation import PumpSimulationError,resource_key
    from test_f02_b3_2_s3_r2 import dump
    store,sim,op,field,now=selected_history(tmp_path,kind);corrupt_selected(store,op,field,value);before=dump(store)
    with pytest.raises(PumpSimulationError,match='stored accounting value'):
        sim.project_simulation_state(op['farm'],op['plot'],now=now,_authorization_usage=True)
    with store._connect() as c:
        cycle=sim._current_cycle(c,resource_key(op['farm'],op['plot']))
        with pytest.raises(PumpSimulationError,match='stored accounting value'):
            sim._cycle_usage(c,resource_key(op['farm'],op['plot']),cycle['cycle_number'],now,sim._timezone(op['farm']))
    assert dump(store)==before


def test_malformed_confirmed_delivery_direct_http_workflow_fails_closed_and_mutation_recreates(tmp_path,monkeypatch):
    from datetime import datetime,timezone,timedelta
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    import api.app as app
    from api.unified_workflow import _independent_rule4
    from test_f02_b3_2_s3_r16_numerical import history,set_limit,request
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now);set_limit(sim,one,now-timedelta(seconds=5),149);monkeypatch.setattr(app,'store',store)
    req=request(one,now);good=_independent_rule4(req);assert good['details']['dose_ml']==0.8
    corrupt_selected(store,one,'delivered_ml','missing');before=dump(store)
    direct=_independent_rule4(req)
    with TestClient(app.app,raise_server_exceptions=False) as client:r=client.post('/api/v1/workflow/evaluate',json=req.model_dump(mode='json'))
    assert r.status_code==200
    for out in (direct,r.json()['rule4_independent']):
        assert out['evaluated'] is False and out['status']=='insufficient_data' and out['missing']==['state']
        assert not out['pump_command_sent']
    assert dump(store)==before
    # Disable only the new persisted selected-value check: no independent
    # positive workflow guard masks the old omission and falsey default.
    def old_selected(cls,row):
        field=('reservation_ml' if row['status'] in {'command_created','acknowledged','simulated_running','awaiting_confirmation'} else
               'delivered_ml' if row['status']=='confirmed' else 'uncertain_ml')
        return float(row.get(field) or 0.0)
    monkeypatch.setattr(PumpSimulation,'_selected_accounting_value',classmethod(old_selected))
    unsafe=_independent_rule4(req)
    assert unsafe['details']['decision']=='irrigate_recommended' and unsafe['details']['dose_ml']==0.9
    assert unsafe['simulation_projection']['daily_used_ml']==0.1 and dump(store)==before


@pytest.mark.parametrize('kind,value',[('active',150),('confirmed',148),('failed',150),('confirmed',2**53+2)])
def test_selected_exact_integer_storage_preserves_exact_existing_quantity(tmp_path,kind,value):
    store,sim,op,field,now=selected_history(tmp_path,kind);corrupt_selected(store,op,field,value)
    snap=sim.project_simulation_state(op['farm'],op['plot'],now=now,_authorization_usage=True)
    projection,bounds=snap
    assert projection['daily_used_ml']==float(value) and bounds['daily_used_ml']==float(value)
    assert bounds['cycle_used_ml']==float(value)


def test_stale_advisory_does_not_authorize_later_creation_after_policy_change(tmp_path,monkeypatch):
    import api.app as app
    from api.unified_workflow import _independent_rule4
    from test_f02_b3_2_s3_r16_numerical import history,set_limit,request
    from test_m3_d_pump_simulation import _irrigation_block
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now);monkeypatch.setattr(app,'store',store)
    set_limit(sim,one,now-timedelta(seconds=10),149.1);before=dump(store)
    advisory=_independent_rule4(request(one,now));assert advisory['details']['dose_ml']==0.9 and dump(store)==before
    set_limit(sim,one,now-timedelta(seconds=5),149.0)
    block=_irrigation_block(now);block['dose']['dose_ml']=0.9;block['moisture']['value']=22
    op=_create(sim,now=now,event_id='stale-advice-create',irrigation=block)
    assert op['reservation_ml']==0.8 and not op['physical_pump_command']
    assert Fraction(one['delivered_ml'])+Fraction(two['delivered_ml'])+Fraction(op['reservation_ml'])<=Fraction(149)
    assert Fraction(one['delivered_ml'])+Fraction(two['delivered_ml'])+Fraction(advisory['details']['dose_ml'])>Fraction(149)


def test_malformed_confirmed_accounting_blocks_actual_create_without_writes(tmp_path):
    from services.pump_simulation import PumpSimulationError
    from test_f02_b3_2_s3_r16_numerical import history,set_limit
    from test_m3_d_pump_simulation import _irrigation_block
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now);set_limit(sim,one,now-timedelta(seconds=5),149.0)
    corrupt_selected(store,one,'delivered_ml','missing');before=dump(store)
    block=_irrigation_block(now);block['dose']['dose_ml']=0.9;block['moisture']['value']=22
    with pytest.raises(PumpSimulationError,match='stored accounting value'):_create(sim,now=now,event_id='corrupt-create',irrigation=block)
    assert dump(store)==before


def closed_uncertain_cycle(store,now):
    from test_m3_d_pump_simulation import _irrigation_block
    sim=PumpSimulation(store);op=_create(sim,now=now)
    op=sim.transition(op['operation_id'],event_type='cancel',event_id='carry-cancel',expected_version=op['version'],farm=op['farm'],plot=op['plot'],simulation=True,simulation_confirmed=True,evidence={'reason':'synthetic'},now=now+timedelta(seconds=1))
    end=now+timedelta(seconds=400);block=_irrigation_block(end);block['moisture']['value']=50
    with pytest.raises(PumpSimulationError,match='legitimately completed'):_create(sim,now=end,event_id='carry-complete',irrigation=block)
    return sim,op,end


@pytest.mark.parametrize('value',['', 'bad', -1, float('inf'), 'nan'])
def test_malformed_closed_cycle_carried_uncertainty_blocks_new_cycle_without_write(tmp_path,value):
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,op,end=closed_uncertain_cycle(store,now)
    with store._connect() as c:c.execute("UPDATE pump_simulation_cycles SET unresolved_uncertainty_ml=? WHERE resource_key=?",(value,op['resource_key']))
    before=dump(store)
    with pytest.raises(PumpSimulationError,match='stored accounting value'):
        _create(sim,now=end+timedelta(seconds=200),event_id='after-corrupt-carry',irrigation=_irrigation_block(end+timedelta(seconds=200)))
    assert dump(store)==before


def test_closed_cycle_uncertainty_default_omission_mutation_reopens_unauthorized_cycle(tmp_path,monkeypatch):
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,op,end=closed_uncertain_cycle(store,now)
    with store._connect() as c:c.execute("UPDATE pump_simulation_cycles SET unresolved_uncertainty_ml='' WHERE resource_key=?",(op['resource_key'],))
    before=dump(store);t=end+timedelta(seconds=200)
    monkeypatch.setattr(sim,'_carried_unresolved_uncertainty',lambda conn,key: 0.0)
    created=_create(sim,now=t,event_id='omitted-carry-guard',irrigation=_irrigation_block(t))
    assert created['cycle_number']==2 and created['status']=='command_created'
    assert not created['physical_pump_command'] and dump(store)!=before


def test_malformed_active_reservation_cannot_timeout_reconcile_to_zero(tmp_path,monkeypatch):
    from services.pump_simulation import PumpSimulationError
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now)
    corrupt_selected(store,op,'reservation_ml','missing');before=dump(store);later=now+timedelta(hours=1)
    with pytest.raises(PumpSimulationError,match='stored accounting value'):
        _create(sim,now=later,event_id='timeout-after-corruption',irrigation=_irrigation_block(later))
    assert dump(store)==before
    # Omitting only this persisted-value validation allows timeout reconciliation
    # to convert the absent reservation into zero uncertainty and create anew.
    monkeypatch.setattr(PumpSimulation,'_selected_accounting_value',classmethod(lambda cls,row: 0.0))
    before=dump(store)
    created=_create(sim,now=later,event_id='timeout-omission',irrigation=_irrigation_block(later))
    assert created['status']=='command_created' and created['operation_id']!=op['operation_id']
    assert dump(store)!=before
    prior=sim.get(op['operation_id'],now=later)
    assert prior['status']=='failed' and prior['uncertain_ml']==0.0


def test_valid_closed_cycle_uncertainty_still_blocks_new_cycle(tmp_path):
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,op,end=closed_uncertain_cycle(store,now)
    before=dump(store);t=end+timedelta(seconds=200)
    with pytest.raises(PumpSimulationError,match='unresolved simulated uncertainty'):
        _create(sim,now=t,event_id='valid-carry-block',irrigation=_irrigation_block(t))
    assert dump(store)==before


@pytest.mark.parametrize('value',['', 'malformed', -1, float('inf'), 'nan'])
def test_malformed_persisted_current_cycle_budget_fails_closed_without_write(tmp_path,value):
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now)
    with store._connect() as c:c.execute("UPDATE pump_simulation_cycles SET budget_ml=? WHERE resource_key=?",(value,op['resource_key']))
    before=dump(store)
    with pytest.raises(PumpSimulationError,match='stored (accounting value|current-cycle budget_ml)'):
        sim.project_simulation_state(op['farm'],op['plot'],now=now,_authorization_usage=True)
    assert dump(store)==before


def test_exact_integer_current_cycle_budget_is_preserved(tmp_path):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now)
    with store._connect() as c:c.execute("UPDATE pump_simulation_cycles SET budget_ml=300 WHERE resource_key=?",(op['resource_key'],))
    projection=sim.project_simulation_state(op['farm'],op['plot'],now=now)
    assert projection['current_cycle_budget_ml']==300.0


def test_operation_cycle_payload_relational_binding_mismatch_fails_closed_and_omission_recreates(tmp_path,monkeypatch):
    import json
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    import api.app as app
    from api.unified_workflow import _independent_rule4
    from test_f02_b3_2_s3_r16_numerical import history,set_limit,request
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now,cycle_limit=149);set_limit(sim,one,now-timedelta(seconds=5),400)
    monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',sim)
    req=request(one,now);intact=_independent_rule4(req)
    assert intact['simulation_projection']['current_cycle_budget_ml']==149
    assert intact['simulation_projection']['current_cycle_usage_ml']==148.1
    assert intact['details']['dose_ml']==0.8
    with store._connect() as c:
        row=c.execute('SELECT payload FROM pump_simulation_operations WHERE operation_id=?',(one['operation_id'],)).fetchone()
        payload=json.loads(row['payload']);payload['cycle_number']=2
        c.execute('UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?',(json.dumps(payload),one['operation_id']))
    before=dump(store)
    direct=_independent_rule4(req)
    with TestClient(app.app,raise_server_exceptions=False) as client:r=client.post('/api/v1/workflow/evaluate',json=req.model_dump(mode='json'))
    assert r.status_code==200
    for result in (direct,r.json()['rule4_independent']):
        assert result['evaluated'] is False and result['status']=='insufficient_data' and result['missing']==['state']
        assert not result['pump_command_sent']
    assert dump(store)==before
    # Removing only the payload/relational cycle-binding check recreates the
    # exact undercount: 148.0 disappears from current cycle use and 0.9 is advised.
    monkeypatch.setattr(PumpSimulation,'_validate_cycle_identity',classmethod(lambda cls,record,column: record))
    unsafe=_independent_rule4(req)
    assert unsafe['details']['dose_ml']==0.9
    assert unsafe['simulation_projection']['current_cycle_usage_ml']==0.1
    assert dump(store)==before


def test_legacy_payload_missing_cycle_number_uses_migration_backfill(tmp_path):
    import json
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now)
    with store._connect() as c:
        row=c.execute('SELECT payload,cycle_number FROM pump_simulation_operations WHERE operation_id=?',(op['operation_id'],)).fetchone()
        payload=json.loads(row['payload']);payload.pop('cycle_number');c.execute('UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?',(json.dumps(payload),op['operation_id']))
        assert row['cycle_number']==1
    before=dump(store);projection=sim.project_simulation_state(op['farm'],op['plot'],now=now)
    assert projection['active_operation']['operation_id']==op['operation_id']
    assert projection['current_cycle_number']==1 and projection['current_cycle_usage_ml']==150
    assert dump(store)==before


@pytest.mark.parametrize('value',[None,True,'1',0,-1,2,10**400])
def test_malformed_operation_cycle_identity_fails_closed_without_write(tmp_path,value):
    import json
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now)
    with store._connect() as c:
        row=c.execute('SELECT payload FROM pump_simulation_operations WHERE operation_id=?',(op['operation_id'],)).fetchone();payload=json.loads(row['payload']);payload['cycle_number']=value
        c.execute('UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?',(json.dumps(payload),op['operation_id']))
    before=dump(store)
    with pytest.raises(PumpSimulationError,match='stored operation cycle identity'):
        sim.project_simulation_state(op['farm'],op['plot'],now=now,_authorization_usage=True)
    assert dump(store)==before


def test_active_negative_zero_reservation_cannot_timeout_reconcile_to_zero(tmp_path,monkeypatch):
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store)
    op=_create(sim,now=now);corrupt_selected(store,op,'reservation_ml',-0.0);before=dump(store)
    later=now+timedelta(hours=1)
    with pytest.raises(PumpSimulationError,match='active reservation_ml must be positive'):
        _create(sim,now=later,event_id='negative-zero-reservation',irrigation=_irrigation_block(later))
    assert dump(store)==before

    # Causal omission of the status-specific positivity check lets legitimate
    # timeout reconciliation turn the signed-zero reservation into zero
    # uncertainty, then authorizes a new operation in the same cycle.
    def legacy_selected(cls,record):
        status=record['status']
        field=('reservation_ml' if status in NON_TERMINAL_STATES else
               'delivered_ml' if status=='confirmed' else 'uncertain_ml')
        return cls._stored_accounting_value(record.get(field),field)
    from services.pump_simulation import NON_TERMINAL_STATES
    monkeypatch.setattr(PumpSimulation,'_selected_accounting_value',classmethod(legacy_selected))
    created=_create(sim,now=later,event_id='negative-zero-reservation',irrigation=_irrigation_block(later))
    prior=sim.get(op['operation_id'],now=later)
    assert created['status']=='command_created' and created['operation_id']!=op['operation_id']
    assert prior['status']=='failed' and prior['uncertain_ml']==0.0
    assert dump(store)!=before


def test_zero_confirmed_delivery_fails_closed_in_workflow_and_http(tmp_path,monkeypatch):
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    import api.app as app
    from api.unified_workflow import _independent_rule4
    from test_f02_b3_2_s3_r16_numerical import history,set_limit,request
    from test_f02_b3_2_s3_r2 import dump
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now)
    set_limit(sim,one,now-timedelta(seconds=5),149.0)
    corrupt_selected(store,one,'delivered_ml',0.0);before=dump(store)
    monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',sim)
    req=request(one,now);direct=_independent_rule4(req)
    with TestClient(app.app,raise_server_exceptions=False) as client:
        response=client.post('/api/v1/workflow/evaluate',json=req.model_dump(mode='json'))
    assert response.status_code==200,response.text
    for result in (direct,response.json()['rule4_independent']):
        assert result['evaluated'] is False
        assert result['status']=='insufficient_data' and result['missing']==['state']
        assert result['pump_command_sent'] is False
    assert dump(store)==before

    # Without the status-specific positivity check, the confirmed history is
    # falsely counted as only 0.1 mL and the workflow recommends 0.9 mL instead
    # of the existing conservative 0.8 mL boundary.
    def legacy_selected(cls,record):
        status=record['status']
        field=('reservation_ml' if status in NON_TERMINAL_STATES else
               'delivered_ml' if status=='confirmed' else 'uncertain_ml')
        return cls._stored_accounting_value(record.get(field),field)
    from services.pump_simulation import NON_TERMINAL_STATES
    monkeypatch.setattr(PumpSimulation,'_selected_accounting_value',classmethod(legacy_selected))
    unsafe=_independent_rule4(req)
    assert unsafe['details']['decision']=='irrigate_recommended'
    assert unsafe['details']['dose_ml']==0.9
    assert unsafe['simulation_projection']['daily_used_ml']==0.1
    assert dump(store)==before
