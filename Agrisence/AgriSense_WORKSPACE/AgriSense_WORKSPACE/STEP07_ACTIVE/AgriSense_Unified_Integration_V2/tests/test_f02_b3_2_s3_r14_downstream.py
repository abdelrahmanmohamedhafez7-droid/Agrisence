"""Real downstream transaction and HTTP boundaries for R14 blocked outputs."""
from datetime import datetime, timedelta, timezone
import pytest


def input_block(now,which):
    from test_m3_d_pump_simulation import _irrigation_block
    b=_irrigation_block(now)
    if which=='dose':b['dose']['dose_ml']=0.01
    else:b['dose'].update(dose_ml=1,flow_ml_per_min=6000)
    return b


@pytest.mark.parametrize('which',['dose','runtime'])
def test_actual_pump_transaction_rejects_blocked_recommendation_without_records(tmp_path,which):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime.now(timezone.utc);before=dump(store)
    with pytest.raises(PumpSimulationError,match='not a positive irrigation recommendation'):
        sim.create_operation(event_id='blocked',farm='f',plot='p',crop='tomato',stage='vegetative',environment='open_field',irrigation=input_block(now,which),simulation=True,simulation_confirmed=True,now=now)
    assert dump(store)==before


@pytest.mark.parametrize('which',['dose','runtime'])
def test_actual_workflow_http_reports_block_without_recommendation_or_write(tmp_path,monkeypatch,which):
    import api.app as app
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    from services.persistence import GreenhouseStore
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);now=datetime.now(timezone.utc);before=dump(store)
    block=input_block(now,which);block.update(simulation=True,simulation_confirmed=True)
    body={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','stage':'vegetative','farm':'f','plot':'p','irrigation':block}
    with TestClient(app.app,raise_server_exceptions=False) as c:r=c.post('/api/v1/workflow/evaluate',json=body)
    assert r.status_code==200,r.text
    out=r.json()['rule4_independent'];assert out['status']=='insufficient_data' and out['details']['decision']=='insufficient_data'
    assert out['details']['irrigating_next'] is False and out['details']['pump_on'] is False
    assert out['lifecycle_authorization']['recommended_dose_ml'] is None and out['pump_command_sent'] is False
    assert out['details']['approval_status']=='provisional_unverified_not_for_production' and dump(store)==before


@pytest.mark.parametrize('which',['dose','runtime'])
def test_actual_pump_http_rejects_block_without_reservation(tmp_path,monkeypatch,which):
    import api.app as app
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_f02_b3_2_s3_r2 import dump
    from test_m3_d_api_integration import _create_body
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',PumpSimulation(store))
    now=datetime.now(timezone.utc);b=input_block(now,which);body=_create_body(now);body['dose']=b['dose'];before=dump(store)
    with TestClient(app.app,raise_server_exceptions=False) as c:r=c.post('/api/v1/pump-simulation/operations',json=body)
    assert r.status_code==422 and 'not a positive irrigation recommendation' in r.json()['detail'],r.text
    assert dump(store)==before


def test_same_scope_confirmed_usage_is_not_reset_by_blocked_dose(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_m3_d_pump_simulation import _full_run,_confirm,_good_confirm_evidence
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store)
    past=datetime.now(timezone.utc)-timedelta(seconds=500)
    op,_=_full_run(sim,now=past);confirm_at=past+timedelta(seconds=87)
    _confirm(sim,op,now=confirm_at,evidence=_good_confirm_evidence(confirm_at))
    now=past+timedelta(seconds=500);before=dump(store)
    b=input_block(now,'dose');b['moisture']['value']=25
    with pytest.raises(PumpSimulationError,match='not a positive irrigation recommendation'):
        sim.create_operation(event_id='blocked-after-delivery',farm=op['farm'],plot=op['plot'],crop='tomato',stage='vegetative',environment='open_field',irrigation=b,simulation=True,simulation_confirmed=True,now=now)
    assert dump(store)==before


def test_independently_rounded_advice_is_reinterpreted_by_lifecycle_not_as_delivery(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _irrigation_block
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime.now(timezone.utc)
    block=_irrigation_block(now);block['dose'].update(dose_ml=0.29,flow_ml_per_min=100)
    op=sim.create_operation(event_id='rounding',farm='f',plot='p',crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    assert op['reserved_dose_ml']==0.2 and op['estimated_run_s']==0.1
    assert op['estimated_run_s']*100/60 < op['reserved_dose_ml']
    assert op['status']=='command_created'
    assert op.get('delivered_ml',0)==0
