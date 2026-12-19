"""S3-R3: real service and HTTP boundary failure classifications."""
import sqlite3
import pytest
from services.persistence import PersistenceError
from services.vent_simulation import VentSimulationError
from test_f02_b3_2_s3_r2 import dump
from test_m3_e_climate_cycle_vent import cycle_env, _buffer, _cycle, FARM, PLOT


@pytest.mark.parametrize('exception,status',[(RuntimeError,500),(ValueError,500),(PersistenceError,503),(sqlite3.OperationalError,503)])
@pytest.mark.parametrize('endpoint',['cycle','workflow/evaluate'])
def test_cycle_state_read_failure_classified_without_leak_or_mutation(cycle_env,monkeypatch,exception,status,endpoint):
    env=cycle_env;_buffer(env); before=dump(env.store)
    def fail(*a,**k):raise exception('private-token /private/db')
    monkeypatch.setattr(env.store,'get_irrigation_state',fail)
    payload={'crop':'tomato','stage':'vegetative','farm':FARM,'plot':PLOT}
    if endpoint=='cycle':payload.update(irrigation={},medium='mineral_soil',moisture_method='capacitive_calibrated')
    else:payload.update(environment='greenhouse',scenario='monitor_existing_crop',run_climate_cycle=True,climate_context={'irrigation':{},'medium':'mineral_soil','moisture_method':'capacitive_calibrated'})
    r=env.client.post('/api/v1/'+endpoint,json=payload)
    assert r.status_code==status,r.text
    assert 'private-token' not in r.text and '/private/db' not in r.text
    assert dump(env.store)==before


@pytest.mark.parametrize('seam',['snapshot','assessment'])
@pytest.mark.parametrize('exception,kind',[(VentSimulationError,'service_unavailable'),(PersistenceError,'service_unavailable'),(sqlite3.OperationalError,'service_unavailable'),(RuntimeError,'internal_error'),(ValueError,'internal_error')])
def test_vent_failure_is_classified_and_independent(cycle_env,monkeypatch,seam,exception,kind):
    import api.app as app
    env=cycle_env;_buffer(env);before=dump(env.store)
    def fail(*a,**k):raise exception('private-token /private/db')
    monkeypatch.setattr(env.sim if seam=='snapshot' else app,'safety_snapshot' if seam=='snapshot' else '_cycle_ventilation',fail)
    r=_cycle(env);assert r.status_code==200,r.text
    v=r.json()['controllers']['ventilation'];assert v['failure_kind']==kind and v['command'] is None and not v['executed']
    assert r.json()['safety']['pump_command_sent'] is False and 'private-token' not in r.text and '/private/db' not in r.text
    assert dump(env.store)==before


def test_cycle_explicit_input_errors_and_missing_history(cycle_env):
    env=cycle_env
    assert _cycle(env).status_code==409
    _buffer(env)
    assert _cycle(env,local_datetime='2026-01-01T12:00:00').status_code==422
    assert _cycle(env,ppfd_series=[],lux_series=[]).status_code==422


@pytest.mark.parametrize('content',[
 '{bad', '[]', '{}', '{"farms":[]}', '{"farms":{"f":[]}}',
 '{"farms":{"f":{"timezone":null}}}', '{"farms":{"f":{"timezone":"Not/AZone"}}}',
 '{"farms":{"F":{"timezone":"UTC"}," f ":{}}}',
 '{"farms":{"f":{"timezone":"UTC","timezone":"UTC"}}}',
])
def test_trusted_timezone_corruption_blocks_without_fallback(tmp_path,monkeypatch,content):
    import services.weather_provider as w
    import api.app as app
    import services.pump_simulation as pump
    from services.persistence import GreenhouseStore,TrustedTimezoneUnavailable
    p=tmp_path/'locations.json';p.write_text(content);monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(p))
    store=GreenhouseStore(tmp_path/'db.sqlite');before=dump(store)
    for call in (lambda:app._trusted_farm_timezone('f'),lambda:pump.PumpSimulation(store)._timezone('f')):
        with pytest.raises(TrustedTimezoneUnavailable):call()
    assert dump(store)==before
    # Weather's legacy permissive advisory API is not changed.
    assert isinstance(w.load_farm_locations(p),dict)


def test_trusted_timezone_absent_valid_explicit_missing_and_dst(tmp_path,monkeypatch):
    import json
    from datetime import datetime, timezone
    import services.weather_provider as w
    from services.persistence import GreenhouseStore,TrustedTimezoneUnavailable
    from services.pump_simulation import PumpSimulation
    monkeypatch.delenv('AGRISENCE_FARM_LOCATIONS',raising=False)
    monkeypatch.setattr(w,'DEFAULT_FARM_LOCATIONS',tmp_path/'absent-default')
    store=GreenhouseStore(tmp_path/'db',timezone='UTC');sim=PumpSimulation(store)
    assert sim._timezone('f')==store.trusted_tz
    monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(tmp_path/'missing'))
    with pytest.raises(TrustedTimezoneUnavailable):sim._timezone('f')
    p=tmp_path/'valid';p.write_text(json.dumps({'farms':{'Farm':{'timezone':'America/New_York'},'other':{}}}));monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(p))
    tz=sim._timezone(' farm ')
    assert datetime(2025,3,9,6,30,tzinfo=timezone.utc).astimezone(tz).hour==1
    assert datetime(2025,3,9,7,30,tzinfo=timezone.utc).astimezone(tz).hour==3
    assert datetime(2025,1,1,2,tzinfo=timezone.utc).astimezone(tz).date().isoformat()=='2024-12-31'
    assert sim._timezone('other')==store.trusted_tz


def test_trusted_timezone_unreadable_and_unexpected_are_distinguished(tmp_path,monkeypatch):
    import services.weather_provider as w
    from pathlib import Path
    from services.persistence import TrustedTimezoneUnavailable
    monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(tmp_path/'file'))
    def denied(*a,**k):raise PermissionError('private path')
    monkeypatch.setattr(Path,'read_text',denied)
    with pytest.raises(TrustedTimezoneUnavailable):w.trusted_farm_timezone('f')
    def broken(*a,**k):raise RuntimeError('bug')
    monkeypatch.setattr(Path,'read_text',broken)
    with pytest.raises(RuntimeError):w.trusted_farm_timezone('f')


def test_invalid_timezone_blocks_actual_workflow_and_pump_without_mutation(tmp_path,monkeypatch):
    from datetime import datetime,timezone
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    import api.app as app
    from services.persistence import GreenhouseStore,TrustedTimezoneUnavailable
    from services.pump_simulation import PumpSimulation
    from test_m3_d_safety_contracts import _mk_block,_tank
    p=tmp_path/'invalid';p.write_text('{bad');monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(p))
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);sim=PumpSimulation(store);before=dump(store)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_source=_tank(now));block.update(simulation=True,simulation_confirmed=True)
    body={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','farm':'f','plot':'p','irrigation':block}
    with TestClient(app.app) as client:r=client.post('/api/v1/workflow/evaluate',json=body)
    assert r.status_code==200,r.text
    assert r.json()['rule4_independent']['failure_kind']=='service_unavailable' and not r.json()['rule4_independent']['evaluated']
    with pytest.raises(TrustedTimezoneUnavailable):sim.create_operation(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    assert dump(store)==before


POLICY_FIELDS=['max_daily_ml','max_cycle_ml','max_run_s','nominal_flow_ml_per_min','tolerance_pct','low_tank_pct','tank_max_age_s','wait_s','min_response_pct']


def _valid_policy_row(key):
    return dict(resource_key=key,max_daily_ml=1000.,max_cycle_ml=500.,max_run_s=60.,nominal_flow_ml_per_min=200.,tolerance_pct=15.,low_tank_pct=5.,tank_max_age_s=600.,wait_s=300.,min_response_pct=.5,configured_by_event_id='event',configured_at='2025-01-01T00:00:00+00:00',changes_audit='[]')


@pytest.mark.parametrize('field',POLICY_FIELDS)
@pytest.mark.parametrize('value',[-1.,float('inf'),float('-inf'),float('nan'),'bad',True,10**400])
def test_corrupt_policy_values_never_resolve(field,value):
    from services.pump_simulation import resolve_effective_policy,PumpSimulationError
    row=_valid_policy_row('synthetic');row[field]=value
    class Conn:
        def execute(self,*a):return self
        def fetchone(self):return row
    with pytest.raises(PumpSimulationError):resolve_effective_policy(Conn(),'synthetic')


@pytest.mark.parametrize('field,value',[('max_daily_ml',0),('max_cycle_ml',0),('max_run_s',0),('nominal_flow_ml_per_min',0),('tank_max_age_s',0),('tolerance_pct',101),('low_tank_pct',101),('min_response_pct',101)])
def test_invalid_persisted_policy_sqlite_blocks_evaluation_and_create(tmp_path,monkeypatch,field,value):
    from datetime import datetime,timezone
    import api.app as app
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation, PumpSimulationError, resource_key, resolve_effective_policy
    from test_m3_d_safety_contracts import _mk_block,_tank
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);key=resource_key('f','p');row=_valid_policy_row(key)
    cols=list(row)
    with store._connect() as conn:
        conn.execute('INSERT INTO pump_simulation_policies ('+','.join(cols)+') VALUES ('+','.join('?' for _ in cols)+')',tuple(row.values()))
        conn.execute('UPDATE pump_simulation_policies SET '+field+'=? WHERE resource_key=?',(value,key))
    before=dump(store)
    with store._connect() as conn:
        with pytest.raises(PumpSimulationError):resolve_effective_policy(conn,key)
    now=datetime.now(timezone.utc);block=_mk_block(now,water_source=_tank(now));block.update(simulation=True,simulation_confirmed=True,low_tank_pct=0)
    sim=PumpSimulation(store)
    with pytest.raises(PumpSimulationError):sim.create_operation(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    with TestClient(app.app) as client:r=client.post('/api/v1/workflow/evaluate',json={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','farm':'f','plot':'p','irrigation':block})
    assert r.status_code==200,r.text
    out=r.json()['rule4_independent'];assert not out['evaluated'] and out['failure_kind']=='service_unavailable' and not out['pump_command_sent']
    assert dump(store)==before and sim.list_operations()==[]


@pytest.mark.parametrize('patch',[{'resource_key':'wrong'},{'configured_by_event_id':''},{'configured_at':None},{'changes_audit':'bad'},{'changes_audit':'null'},{'changes_audit':'[1]'}])
def test_invalid_policy_identity_or_audit_is_not_absent(patch):
    from services.pump_simulation import resolve_effective_policy,PumpSimulationError
    row=_valid_policy_row('synthetic');row.update(patch)
    class Conn:
        def execute(self,*a):return self
        def fetchone(self):return row
    with pytest.raises(PumpSimulationError):resolve_effective_policy(Conn(),'synthetic')


def test_policy_valid_edge_values_and_nullable_legacy_fields():
    from services.pump_simulation import resolve_effective_policy
    row=_valid_policy_row('synthetic');row.update(tolerance_pct=0.,low_tank_pct=None,tank_max_age_s=None,wait_s=None,min_response_pct=None)
    class Conn:
        def execute(self,*a):return self
        def fetchone(self):return row
    result,source=resolve_effective_policy(Conn(),'synthetic')
    assert source=='persisted' and result['low_tank_pct']==5 and result['tank_max_age_s']==600
    row.update(tolerance_pct=100,low_tank_pct=100,wait_s=0,min_response_pct=100)
    assert resolve_effective_policy(Conn(),'synthetic')[1]=='persisted'


def test_broken_trusted_timezone_blocks_confirmed_delivery_and_cycle(cycle_env,monkeypatch,tmp_path):
    from test_confirmed_dose_trusted_adapter import _payload,ADAPTER
    env=cycle_env;_buffer(env);before=dump(env.store)
    p=tmp_path/'bad.json';p.write_text('{not json');monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(p));monkeypatch.setenv('AGRISENCE_TRUSTED_ADAPTER_TOKEN','test-trust-token')
    result=env.client.post('/api/v1/irrigation/confirmed-dose',json=_payload(farm=FARM,plot=PLOT),headers=ADAPTER)
    assert result.status_code==503 and str(p) not in result.text
    result=_cycle(env)
    assert result.status_code==503 and str(p) not in result.text
    assert dump(env.store)==before


def test_invalid_policy_cannot_change_existing_cycle_or_reservation(tmp_path):
    from datetime import datetime,timezone,timedelta
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation, PumpSimulationError,resource_key
    from test_m3_d_pump_simulation import _create,_ack,FARM,PLOT
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime.now(timezone.utc)
    op=_create(sim,now=now); key=resource_key(FARM,PLOT)
    with store._connect() as conn:conn.execute('UPDATE pump_simulation_policies SET low_tank_pct=-1 WHERE resource_key=?',(key,))
    before=dump(store)
    with pytest.raises(PumpSimulationError):_ack(sim,op,now+timedelta(seconds=1))
    with pytest.raises(PumpSimulationError):sim.set_policy(event_id='change',farm=FARM,plot=PLOT,max_daily_ml=10000,max_cycle_ml=10000,max_run_s=300,nominal_flow_ml_per_min=105,reason='synthetic',now=now)
    assert dump(store)==before


def test_policy_missing_required_fields_fail_closed():
    from services.pump_simulation import resolve_effective_policy,PumpSimulationError
    class Conn:
        def __init__(self,row):self.row=row
        def execute(self,*a):return self
        def fetchone(self):return self.row
    for field in _valid_policy_row('synthetic'):
        row=_valid_policy_row('synthetic');del row[field]
        with pytest.raises(PumpSimulationError):resolve_effective_policy(Conn(row),'synthetic')


def test_missing_policy_for_existing_operation_is_not_first_operation(tmp_path):
    from datetime import datetime,timezone,timedelta
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError,resource_key,resolve_effective_policy
    from test_m3_d_pump_simulation import _create,_ack,_start,FARM,PLOT,_irrigation_block
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime.now(timezone.utc)
    op=_create(sim,now=now);op=_ack(sim,op,now+timedelta(seconds=1));key=resource_key(FARM,PLOT)
    with store._connect() as conn:conn.execute('DELETE FROM pump_simulation_policies WHERE resource_key=?',(key,))
    before=dump(store)
    with store._connect() as conn:
        with pytest.raises(PumpSimulationError):resolve_effective_policy(conn,key,dose=_irrigation_block(now)['dose'])
    with pytest.raises(PumpSimulationError):_start(sim,op,now+timedelta(seconds=2))
    assert dump(store)==before


def test_independent_dose_contract_oracle():
    from preprocessing.feature_compatibility import _feature_matrix
    from rules.rule4_dynamic import _validate_dose_config
    matrix=_feature_matrix();base={'dose_ml':1,'wait_s':0,'max_cycle_ml':1,'max_daily_ml':1,'max_run_s':1,'flow_ml_per_min':1}
    assert _validate_dose_config(base)[0]
    expected={'dose_ml':'required finite positive number in mL','wait_s':'required finite non-negative number in seconds','max_cycle_ml':'required finite positive cycle limit in mL','max_daily_ml':'required finite positive daily limit in mL','max_run_s':'required finite positive run limit in seconds','flow_ml_per_min':'required finite positive configured flow in mL/min','min_response_pct':'optional finite percentage between 0 and 100 inclusive'}
    for field,description in expected.items():
        rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='rule4_simulation' and r['feature']=='rule4.dose_'+field]
        assert len(rows)==1 and rows[0]['validation']==description
        bad={**base,field:-1};assert not _validate_dose_config(bad)[0]
        if field!='min_response_pct':
            missing={**base};missing.pop(field);assert not _validate_dose_config(missing)[0]
        else:assert not _validate_dose_config({**base,field:101})[0]


def test_independent_weather_contract_oracle():
    from datetime import datetime,timezone
    from services.vent_controller import _validate_weather_safety
    from preprocessing.feature_compatibility import _feature_matrix
    now=datetime.now(timezone.utc);scope={'farm':'f','plot':'p'}
    weather={'provenance':'synthetic_fixture','hazard_state':'clear','quality':'ok','timestamp':now.isoformat(),'scope':scope}
    assert _validate_weather_safety(weather,now,scope)['eligible_for_movement']
    for field,value in [('provenance',None),('hazard_state','unknown'),('quality','fault'),('timestamp',None),('scope',None),('wind_speed_m_s',201),('rain_mm',1001)]:
        assert not _validate_weather_safety({**weather,field:value},now,scope)['eligible_for_movement']
    for field in ('farm','plot'):
        assert not _validate_weather_safety({**weather,'scope':{**scope,field:'other'}},now,scope)['eligible_for_movement']
    matrix=_feature_matrix()
    for consumer in ('ventilation','vent_lifecycle'):
        for feature in ('s3.vent_weather_safety','s3.weather_provenance','s3.weather_hazard_state','s3.weather_quality','s3.weather_timestamp','s3.weather_scope','s3.weather_scope_farm','s3.weather_scope_plot','s3.weather_wind_speed_m_s','s3.weather_rain_mm'):
            rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']==consumer and r['feature']==feature]
            assert len(rows)==1 and not rows[0]['validation'].startswith('legacy input follows ') and not rows[0]['missing_behavior'].startswith('existing ')
            assert 'physical' in rows[0]['authority_restriction']


def test_ledger_mutations_on_semantics_and_aliases_are_detected():
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    m=_feature_matrix()
    def audit(matrix):
        rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']=='ventilation' and r['path_pattern']==r'^weather_safety\.hazard_state$']
        assert len(rows)==1
        r=rows[0]
        assert r['feature']=='s3.weather_hazard_state' and r['category']=='device_declaration'
        assert r['validation']=='explicit clear, adverse or unknown hazard state; only clear is eligible'
        assert r['missing_behavior']=='missing, invalid, adverse or unknown blocks weather eligibility'
    audit(m)
    for what in ('mapping','category','validation','missing','family'):
        changed=copy.deepcopy(m)
        row=next(r for r in changed['s3_contract_coverage'] if r['consumer']=='ventilation' and r['path_pattern']==r'^weather_safety\.hazard_state$')
        if what=='family':changed['s3_contract_coverage'].remove(row)
        else:row[{'mapping':'feature','category':'category','validation':'validation','missing':'missing_behavior'}[what]]='wrong'
        with pytest.raises(AssertionError):audit(changed)


def test_invalid_policy_blocks_even_expired_transition_before_reconciliation(tmp_path):
    from datetime import datetime,timezone,timedelta
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError,resource_key
    from test_m3_d_pump_simulation import _create,_ack,FARM,PLOT
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime.now(timezone.utc)
    op=_create(sim,now=now);key=resource_key(FARM,PLOT)
    with store._connect() as conn:conn.execute('UPDATE pump_simulation_policies SET low_tank_pct=-1 WHERE resource_key=?',(key,))
    before=dump(store)
    with pytest.raises(PumpSimulationError):_ack(sim,op,now+timedelta(days=1))
    assert dump(store)==before


def test_corrupt_timezone_blocks_existing_start_without_mutation(tmp_path,monkeypatch):
    from datetime import datetime,timezone,timedelta
    from services.persistence import GreenhouseStore,TrustedTimezoneUnavailable
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _create,_ack,_start
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime.now(timezone.utc)
    op=_ack(sim,_create(sim,now=now),now+timedelta(seconds=1));before=dump(store)
    bad=tmp_path/'bad';bad.write_text('{broken');monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(bad))
    with pytest.raises(TrustedTimezoneUnavailable):_start(sim,op,now+timedelta(seconds=2))
    assert dump(store)==before


@pytest.mark.parametrize('endpoint',['confirmed-dose','state'])
@pytest.mark.parametrize('error',[ValueError,RuntimeError])
def test_unexpected_trusted_timezone_error_is_500_not_leaked(tmp_path,monkeypatch,endpoint,error):
    import api.app as app
    from test_confirmed_dose_trusted_adapter import _client,_payload,ADAPTER
    client,store=_client(monkeypatch,tmp_path);before=dump(store)
    def fail(*a,**kw):raise error('private /database/path')
    monkeypatch.setattr(app,'_trusted_farm_timezone',fail)
    r=client.post('/api/v1/irrigation/confirmed-dose',json=_payload(farm='f',plot='p'),headers=ADAPTER) if endpoint=='confirmed-dose' else client.get('/api/v1/irrigation/state',params={'crop':'tomato','farm':'f','plot':'p'})
    assert r.status_code==500 and '/database/path' not in r.text and dump(store)==before


@pytest.mark.parametrize('error,status',[(RuntimeError,500),(ValueError,500),(PersistenceError,503),(sqlite3.OperationalError,503)])
def test_vent_http_unexpected_failure_is_not_client_error_or_leaked(cycle_env,monkeypatch,error,status):
    env=cycle_env;before=dump(env.store)
    def fail(*a,**k):raise error('already recorded /private/database')
    monkeypatch.setattr(env.sim,'initialize_state',fail)
    payload={'farm':'f','plot':'p','window':'a','state':'closed','quality':'ok','initialization_evidence':{'provenance':'synthetic_fixture','synthetic':True},'event_id':'e','simulation':True,'simulation_confirmed':True}
    r=env.client.post('/api/v1/vent-simulation/initialize',json=payload)
    assert r.status_code==status,r.text
    assert '/private/database' not in r.text and dump(env.store)==before


@pytest.mark.parametrize('error,status',[(RuntimeError,500),(ValueError,500),(PersistenceError,503),(sqlite3.OperationalError,503)])
@pytest.mark.parametrize('endpoint',['create','transition'])
def test_pump_http_unexpected_errors_are_sanitized(cycle_env,monkeypatch,error,status,endpoint):
    import api.app as app
    from test_m3_d_pump_simulation import _irrigation_block
    env=cycle_env
    if endpoint=='create':
        before=dump(env.store)
        def fail(*a,**k):raise error('private /database/path')
        monkeypatch.setattr(app.pump_sim,'create_operation',fail)
        block=_irrigation_block(env.now);body={'event_id':'evt','crop':'tomato','stage':'vegetative','environment':'open_field',**block,'simulation':True,'simulation_confirmed':True}
        url='/api/v1/pump-simulation/operations'
    else:
        # A genuine authorized simulated operation must exist first: the transition
        # route resolves the record before it mutates, so a placeholder id only ever
        # proves the 404 path. Create it through the real route and use its own id.
        block=_irrigation_block(env.now)
        # one active simulated operation per resource, so each case owns its own plot
        plot=f'tr-{error.__name__.lower()}'
        created=env.client.post('/api/v1/pump-simulation/operations',
            json={'event_id':f'evt-transition-{error.__name__}','farm':'f','plot':plot,
                  'crop':'tomato','stage':'vegetative','environment':'open_field',**block,
                  'simulation':True,'simulation_confirmed':True})
        assert created.status_code in (200,201),created.text
        op=created.json()['operation'];operation_id=op['operation_id']
        assert env.store is app.store
        before=dump(env.store)
        def fail(*a,**k):raise error('private /database/path')
        monkeypatch.setattr(app.pump_sim,'transition',fail)
        body={'event_id':'evt-ack','event_type':'acknowledge','expected_version':1,
              'simulation':True,'simulation_confirmed':True,'farm':op['farm'],'plot':op['plot']}
        url=f'/api/v1/pump-simulation/operations/{operation_id}/transitions'
    r=env.client.post(url,json=body)
    assert r.status_code==status,r.text
    assert '/database/path' not in r.text and dump(env.store)==before


@pytest.mark.parametrize('error,status',[(RuntimeError,500),(ValueError,500),(PersistenceError,503),(sqlite3.OperationalError,503)])
def test_confirmed_delivery_store_failure_sanitized(tmp_path,monkeypatch,error,status):
    from test_confirmed_dose_trusted_adapter import _client,_payload,ADAPTER
    client,store=_client(monkeypatch,tmp_path);before=dump(store)
    def fail(*a,**k):raise error('synthetic-secret /private/dose-db')
    monkeypatch.setattr(store,'record_confirmed_irrigation',fail)
    r=client.post('/api/v1/irrigation/confirmed-dose',json=_payload(farm='f',plot='p'),headers=ADAPTER)
    assert r.status_code==status and 'synthetic-secret' not in r.text and '/private' not in r.text and dump(store)==before


def test_corrupt_existing_confirmed_state_blocks_delivery(tmp_path,monkeypatch):
    from test_confirmed_dose_trusted_adapter import _client,_payload,ADAPTER
    client,store=_client(monkeypatch,tmp_path)
    p=_payload(farm='f',plot='p');r=client.post('/api/v1/irrigation/confirmed-dose',json=p,headers=ADAPTER);assert r.status_code==200,r.text
    with store._connect() as conn:conn.execute("UPDATE irrigation_states SET payload='not-json'")
    before=dump(store);p['event_id']='other-event'
    r=client.post('/api/v1/irrigation/confirmed-dose',json=p,headers=ADAPTER)
    assert r.status_code==503 and dump(store)==before


def test_corrupt_trusted_timezone_blocks_vent_movement_without_mutation(cycle_env,monkeypatch,tmp_path):
    from test_m3_e_climate_cycle_vent import _initialize,_evidence,FARM,PLOT
    from services.persistence import TrustedTimezoneUnavailable
    env=cycle_env;_initialize(env);before=dump(env.store)
    p=tmp_path/'bad';p.write_text('{malformed');monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(p))
    ev=_evidence(env)
    r=env.client.post('/api/v1/vent-simulation/evaluate',json={'farm':FARM,'plot':PLOT,'crop':'tomato','stage':'vegetative','environment':'greenhouse',**ev})
    assert r.status_code==503,r.text
    assert str(p) not in r.text and dump(env.store)==before
    with pytest.raises(TrustedTimezoneUnavailable):
        env.sim.create_operation(event_id='e',farm=FARM,plot=PLOT,window='a',crop='tomato',stage='vegetative',environment='greenhouse',air_t=None,air_rh=None,weather_safety=ev['weather_safety'],desired_state='open',now=env.now,simulation=True,simulation_confirmed=True)
    assert dump(env.store)==before


@pytest.mark.parametrize('patch',[{'configured_at':'bad date'},{'configured_at':'2025-01-01T00:00:00'},{'changes_audit':'[{}]'},{'changes_audit':'[{"at":"bad","event_id":"e","reason":"r","changes":{}}]'},{'changes_audit':'[{"at":"2025-01-01T00:00:00Z","event_id":"e","reason":"r","changes":null}]'}])
def test_persisted_policy_bad_audit_or_timestamp_rejected(patch):
    from services.pump_simulation import PumpSimulationError,resolve_effective_policy
    row=_valid_policy_row('synthetic');row.update(patch)
    class Conn:
        def execute(self,*a):return self
        def fetchone(self):return row
    with pytest.raises(PumpSimulationError):resolve_effective_policy(Conn(),'synthetic')
