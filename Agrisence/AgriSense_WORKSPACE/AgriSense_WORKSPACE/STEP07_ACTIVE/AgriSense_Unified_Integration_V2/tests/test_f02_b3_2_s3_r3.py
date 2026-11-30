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
