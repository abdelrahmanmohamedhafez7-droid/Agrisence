"""R13 actual caller boolean validation and no-mutation regression."""
from datetime import datetime,timezone
import pytest

INVALID=[0,1,'false','true',[],{},]


def carrier(kind):
    from rules.common import Reading,Result
    return Reading(1,'unit') if kind=='reading' else Result('test','ok')


@pytest.mark.parametrize('bad',INVALID+['READING','RESULT'])
def test_pump_create_rejects_unsupported_raw_feedback_before_database(tmp_path,monkeypatch,bad):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_m3_d_pump_simulation import _irrigation_block
    from test_f02_b3_2_s3_r2 import dump
    if bad in ('READING','RESULT'):bad=carrier(bad.lower())
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime.now(timezone.utc);before=dump(store)
    args=dict(event_id='test',farm=None,plot=None,crop='tomato',stage='vegetative',environment='open_field',irrigation=_irrigation_block(now,require_flow_feedback=bad),simulation=True,simulation_confirmed=True,now=now)
    with pytest.raises(PumpSimulationError,match='require_flow_feedback'):sim.create_operation(**args)
    assert dump(store)==before


@pytest.mark.parametrize('bad',INVALID+['READING','RESULT'])
def test_workflow_rejects_unsupported_raw_feedback_before_decision(tmp_path,monkeypatch,bad):
    import api.app as app
    from api.unified_workflow import WorkflowRequest,_independent_rule4,IrrigationInputError
    from services.persistence import GreenhouseStore
    from test_m3_d_safety_contracts import _mk_block,_tank
    from test_f02_b3_2_s3_r2 import dump
    if bad in ('READING','RESULT'):bad=carrier(bad.lower())
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);before=dump(store);now=datetime.now(timezone.utc)
    block=_mk_block(now,water_source=_tank(now));block.update(simulation=True,simulation_confirmed=True,require_flow_feedback=bad)
    req=WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',irrigation=block)
    with pytest.raises(IrrigationInputError,match='require_flow_feedback'):_independent_rule4(req)
    assert dump(store)==before


@pytest.mark.parametrize('bad',INVALID)
def test_workflow_http_classifies_invalid_raw_feedback(tmp_path,monkeypatch,bad):
    import api.app as app
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    from services.persistence import GreenhouseStore
    from test_m3_d_safety_contracts import _mk_block,_tank
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);before=dump(store);now=datetime.now(timezone.utc)
    block=_mk_block(now,water_source=_tank(now));block.update(simulation=True,simulation_confirmed=True,require_flow_feedback=bad)
    body={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','irrigation':block}
    with TestClient(app.app,raise_server_exceptions=False) as c:r=c.post('/api/v1/workflow/evaluate',json=body)
    assert r.status_code==200,r.text
    out=r.json()['rule4_independent'];assert out['evaluated'] is False and 'require_flow_feedback' in out['reason'] and not out['pump_command_sent']
    assert dump(store)==before


@pytest.mark.parametrize('mode',['omitted','none','true','false'])
@pytest.mark.parametrize('caller',['workflow','pump'])
def test_valid_feedback_flags_forward_without_coercion(tmp_path,monkeypatch,mode,caller):
    import api.app as app
    import api.unified_workflow as workflow
    import services.pump_simulation as pump
    from services.persistence import GreenhouseStore
    from test_m3_d_pump_simulation import _irrigation_block
    from test_m3_d_safety_contracts import _mk_block,_tank
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);now=datetime.now(timezone.utc)
    seen=[]
    mod=workflow if caller=='workflow' else pump
    real=mod.simulation_irrigation_decision
    def spy(*args,**kwargs):
        seen.append(kwargs['require_flow_feedback']);return real(*args,**kwargs)
    monkeypatch.setattr(mod,'simulation_irrigation_decision',spy)
    block=_mk_block(now,water_source=_tank(now)) if caller=='workflow' else _irrigation_block(now)
    if mode!='omitted':block['require_flow_feedback']={'none':None,'true':True,'false':False}[mode]
    if caller=='workflow':
        block.update(simulation=True,simulation_confirmed=True)
        req=workflow.WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',irrigation=block)
        result=workflow._independent_rule4(req)
        assert result['evaluated'] and not result['pump_command_sent']
    else:
        result=pump.PumpSimulation(store).create_operation(event_id='evt',farm=None,plot=None,crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
        assert result['physical_pump_command'] is False
    assert seen==[mode=='true'] and isinstance(seen[0],bool)


@pytest.mark.parametrize('bad',INVALID)
def test_pump_rest_schema_rejects_invalid_flags_without_mutation(tmp_path,monkeypatch,bad):
    import api.app as app
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_api_integration import _create_body
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',PumpSimulation(store));before=dump(store)
    with TestClient(app.app,raise_server_exceptions=False) as c:r=c.post('/api/v1/pump-simulation/operations',json=_create_body(require_flow_feedback=bad))
    assert r.status_code==422 and 'require_flow_feedback' in r.text
    assert dump(store)==before


@pytest.mark.parametrize('mode',['omitted','none','true','false'])
def test_pump_rest_valid_nullable_flag_forwarding(tmp_path,monkeypatch,mode):
    import api.app as app
    import services.pump_simulation as pump
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06
    from services.persistence import GreenhouseStore
    from test_m3_d_api_integration import _create_body
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',pump.PumpSimulation(store));seen=[]
    real=pump.simulation_irrigation_decision
    def spy(*a,**kw):seen.append(kw['require_flow_feedback']);return real(*a,**kw)
    monkeypatch.setattr(pump,'simulation_irrigation_decision',spy)
    body=_create_body()
    if mode!='omitted':body['require_flow_feedback']={'none':None,'true':True,'false':False}[mode]
    with TestClient(app.app) as c:r=c.post('/api/v1/pump-simulation/operations',json=body)
    assert r.status_code==200,r.text
    assert seen==[mode=='true'] and r.json()['physical_pump_command'] is False


@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('caller',['workflow','pump'])
def test_typed_feedback_evidence_keeps_original_identity_path(tmp_path,monkeypatch,caller,kind):
    import api.app as app
    from api.unified_workflow import WorkflowRequest,_independent_rule4
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r2 import dump
    from test_m3_d_pump_simulation import _irrigation_block
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);before=dump(store);now=datetime.now(timezone.utc);e=all_wrappers()[kind]
    block=_irrigation_block(now,require_flow_feedback=e)
    with pytest.raises(EvidenceNotEligible) as exc:
        if caller=='workflow':_independent_rule4(WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',irrigation=block))
        else:PumpSimulation(store).create_operation(event_id='e',farm=None,plot=None,crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    assert exc.value.path==('args[0].require_flow_feedback' if caller=='workflow' else 'irrigation.require_flow_feedback')
    assert exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized and dump(store)==before


def test_raw_feedback_validation_precedes_database_access(tmp_path,monkeypatch):
    import api.app as app
    from api.unified_workflow import WorkflowRequest,_independent_rule4,IrrigationInputError
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_m3_d_pump_simulation import _irrigation_block
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);now=datetime.now(timezone.utc);block=_irrigation_block(now,require_flow_feedback='false')
    def forbidden(*a,**k):pytest.fail('reached database before flag validation')
    monkeypatch.setattr(store,'_connect',forbidden)
    with pytest.raises(IrrigationInputError):_independent_rule4(WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',irrigation=block))
    with pytest.raises(PumpSimulationError):PumpSimulation(store).create_operation(event_id='e',farm=None,plot=None,crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)


@pytest.mark.parametrize('caller',['workflow','pump'])
def test_removing_early_feedback_validation_reaches_database_mutation_sentinel(tmp_path,monkeypatch,caller):
    import inspect,textwrap
    import api.app as app
    import api.unified_workflow as workflow
    import services.pump_simulation as pump
    from services.persistence import GreenhouseStore
    from test_m3_d_pump_simulation import _irrigation_block
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);now=datetime.now(timezone.utc);block=_irrigation_block(now,require_flow_feedback='false')
    def forbidden(*a,**k):pytest.fail('mutated flag validator reached database')
    monkeypatch.setattr(store,'_connect',forbidden)
    if caller=='workflow':
        source=inspect.getsource(workflow._independent_rule4)
        old='    elif not isinstance(require_flow_feedback, bool):\n        raise IrrigationInputError("require_flow_feedback must be a boolean when provided")\n'
        assert old in source;ns=dict(workflow.__dict__);exec(compile(source.replace(old,'',1),'<omit-workflow-flag>','exec'),ns)
        req=workflow.WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',irrigation=block)
        call=lambda:ns['_independent_rule4'](req)
    else:
        source=textwrap.dedent(inspect.getsource(pump.PumpSimulation.create_operation))
        old='    _feedback_flag(irrigation.get("require_flow_feedback"))\n'
        assert old in source;ns=dict(pump.__dict__);exec(compile(source.replace(old,'',1),'<omit-pump-flag>','exec'),ns)
        call=lambda:ns['create_operation'](pump.PumpSimulation(store),event_id='e',farm=None,plot=None,crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    with pytest.raises(pytest.fail.Exception,match='mutated flag validator reached database'):call()
