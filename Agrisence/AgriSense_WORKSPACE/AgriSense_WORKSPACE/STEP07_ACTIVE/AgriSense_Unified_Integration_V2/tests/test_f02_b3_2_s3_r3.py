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
    from fastapi.testclient import TestClient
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
