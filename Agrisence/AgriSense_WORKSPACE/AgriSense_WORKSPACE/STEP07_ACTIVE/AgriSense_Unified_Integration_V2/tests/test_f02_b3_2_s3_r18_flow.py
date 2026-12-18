"""R18 owner-approved, bounded original flow representation validation."""
from datetime import datetime,timedelta,timezone
import inspect,json,math,textwrap
import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as app
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation,PumpSimulationError
from test_f02_b3_2_s3_r2 import dump
from test_m3_d_pump_simulation import _full_run,_confirm,_good_confirm_evidence,_create
from test_f02_b3_2_s3_r17_flow_discovery import run_confirmation


INVALID=[2**53+1,2**53+3,10**400,0,-0.0,-1,False,True,float('inf'),float('-inf'),float('nan'),'105',{},None]
VALID=[105,105.0,2**53,2**53+2,5e-324,1e308]


def prepared(tmp_path):
    now=datetime.now(timezone.utc)-timedelta(seconds=95);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op,_=_full_run(sim,now=now);return store,sim,op,now+timedelta(seconds=87)


@pytest.mark.parametrize('flow',INVALID,ids=['round-down','round-up','unrepresentable','zero','negative-zero','negative','false','true','infinity','negative-infinity','nan','string','object','none'])
def test_actual_direct_rejects_invalid_flow_without_durable_mutation(tmp_path,flow):
    store,sim,op,t=prepared(tmp_path)
    # A separate resource demonstrates unrelated state is not affected.
    _create(sim,now=t,event_id='other-create',farm='other',plot='other')
    before=dump(store)
    with pytest.raises(PumpSimulationError,match='flow_ml_per_min'):
        _confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,flow_ml_per_min=flow))
    assert dump(store)==before


@pytest.mark.parametrize('flow',VALID,ids=['ordinary-integer','ordinary-float','2p53','2p53-plus-2','minimum-subnormal','large-finite'])
def test_actual_valid_representation_continues_existing_consistency_checks(tmp_path,flow):
    store,sim,op,t=prepared(tmp_path)
    result=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,flow_ml_per_min=flow))
    assert result['status']==('confirmed' if flow in (105,105.0) else 'failed')
    assert not result['physical_pump_command']
    with store._connect() as c:
        ev=json.loads(c.execute("SELECT payload FROM pump_simulation_events WHERE event_id='evt-confirm-1'").fetchone()[0])
    assert ev['evidence']['flow_ml_per_min']==flow


@pytest.mark.parametrize('flow',[2**53+1,2**53+3,10**400,0,-0.0,False,'105',{},float('nan'),float('inf')],ids=['round-down','round-up','overflow','zero','negative-zero','boolean','string','object','nan','inf'])
def test_actual_http_invalid_flow_is_controlled_422_and_does_not_write(tmp_path,monkeypatch,flow):
    store,sim,op,t=prepared(tmp_path);before=dump(store);monkeypatch.setattr(app,'pump_sim',sim)
    body={'event_type':'confirm','event_id':'evt-confirm-1','expected_version':op['version'],'farm':op['farm'],'plot':op['plot'],'simulation':True,'simulation_confirmed':True,'evidence':_good_confirm_evidence(t,flow_ml_per_min=flow)}
    # Explicit content distinguishes application validation of parsed NaN/Inf
    # from the HTTP client's refusal to serialize non-finite JSON.
    with TestClient(app.app,raise_server_exceptions=False) as client:
        response=client.post(f"/api/v1/pump-simulation/operations/{op['operation_id']}/transitions",content=json.dumps(body),headers={'content-type':'application/json'})
    assert response.status_code==422,response.text
    assert 'flow_ml_per_min' in response.json()['detail'] and dump(store)==before


def test_invalid_flow_does_not_bypass_scope_or_version(tmp_path):
    store,sim,op,t=prepared(tmp_path);before=dump(store);ev=_good_confirm_evidence(t,flow_ml_per_min=2**53+1)
    with pytest.raises(PumpSimulationError,match='scope|does not match'):_confirm(sim,op,now=t,evidence=ev,farm='other')
    with pytest.raises(PumpSimulationError,match='version'):_confirm(sim,op,now=t,evidence=ev,expected_version=op['version']+1)
    with pytest.raises(PumpSimulationError,match='unknown operation'):
        sim.transition('missing',event_type='confirm',event_id='missing-event',expected_version=op['version'],farm=op['farm'],plot=op['plot'],now=t,simulation=True,simulation_confirmed=True,evidence=ev)
    assert dump(store)==before


def test_actual_flow_representation_guard_omission_recreates_historical_confirmation(tmp_path,monkeypatch):
    import services.pump_simulation as module
    source=textwrap.dedent(inspect.getsource(PumpSimulation._validate_confirm_evidence))
    old='''    if (converted_flow is None or not math.isfinite(converted_flow) or
            converted_flow <= 0 or converted_flow != flow):'''
    new='''    if (converted_flow is None or not math.isfinite(converted_flow) or
            converted_flow <= 0):'''
    assert source.count(old)==1
    ns=dict(module.__dict__);exec(compile(source.replace(old,new,1),'<omit-original-flow-equality>','exec'),ns)
    monkeypatch.setattr(PumpSimulation,'_validate_confirm_evidence',ns['_validate_confirm_evidence'])
    sim,op,out=run_confirmation(GreenhouseStore(tmp_path/'db'),datetime.now(timezone.utc),2**53+1)
    assert out['status']=='confirmed' and not out['physical_pump_command']
    assert out['delivered_ml']<=op['authorization']['decision_snapshot']['authorized_dose_ml']
    with sim.store._connect() as c:
        event=json.loads(c.execute("SELECT payload FROM pump_simulation_events WHERE event_id='evt-confirm-1'").fetchone()[0])
        assert event['evidence']['flow_ml_per_min']==2**53+1


@pytest.mark.parametrize('flow,expected',[(125.0,'confirmed'),(math.nextafter(125.0,0.0),'failed')],ids=['inclusive-limit','adjacent-outside'])
def test_existing_consistency_inclusive_limit_and_adjacent_outside(tmp_path,flow,expected):
    from test_m3_d_pump_simulation import _ack,_start,_stop
    now=datetime.now(timezone.utc);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store)
    op=_create(sim,now=now);op=_ack(sim,op,now=now+timedelta(seconds=1));op=_start(sim,op,now=now+timedelta(seconds=2));op=_stop(sim,op,now=now+timedelta(seconds=62));t=now+timedelta(seconds=63)
    expected_volume=flow*60/60.0;gap=abs(150.0-expected_volume)/max(expected_volume,1e-9)
    assert (gap>0.15+0.05)==(expected=='failed')
    out=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,delivered_ml=150,flow_ml_per_min=flow,execution_duration_s=60))
    assert out['status']==expected and not out['physical_pump_command']


def test_actual_http_valid_flow_and_framework_malformed_json_are_distinct(tmp_path,monkeypatch):
    store,sim,op,t=prepared(tmp_path);monkeypatch.setattr(app,'pump_sim',sim);before=dump(store)
    with TestClient(app.app,raise_server_exceptions=False) as client:
        path=f"/api/v1/pump-simulation/operations/{op['operation_id']}/transitions"
        bad=client.post(path,content='{broken',headers={'content-type':'application/json'})
        assert bad.status_code==422 and isinstance(bad.json()['detail'],list) and dump(store)==before
        body={'event_type':'confirm','event_id':'evt-confirm-1','expected_version':op['version'],'farm':op['farm'],'plot':op['plot'],'simulation':True,'simulation_confirmed':True,'evidence':_good_confirm_evidence(t,flow_ml_per_min=105)}
        good=client.post(path,json=body)
    assert good.status_code==200,good.text
    assert good.json()['operation']['status']=='confirmed' and not good.json()['physical_pump_command']


def test_invalid_representable_flow_after_deadline_preserves_legitimate_timeout_reconciliation(tmp_path):
    now=datetime.now(timezone.utc);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op,_=_full_run(sim,now=now);late=now+timedelta(seconds=1000)
    with pytest.raises(PumpSimulationError,match='terminal'):
        _confirm(sim,op,now=late,evidence=_good_confirm_evidence(late,flow_ml_per_min=2**53+1))
    fetched=sim.get(op['operation_id'],now=late)
    assert fetched['status']=='failed' and fetched['delivered_ml']==0 and fetched['uncertain_ml']>=op['reservation_ml']
    timeout=[x for x in fetched['events'] if x['event_type']=='fail'];assert len(timeout)==1
    assert not any(x['event_id']=='evt-confirm-1' for x in fetched['events'])
    before=dump(store);sim.get(op['operation_id'],now=late+timedelta(seconds=1));assert dump(store)==before
