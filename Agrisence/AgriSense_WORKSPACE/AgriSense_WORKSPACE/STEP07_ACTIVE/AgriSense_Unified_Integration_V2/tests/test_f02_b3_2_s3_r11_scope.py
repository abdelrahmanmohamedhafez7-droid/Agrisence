"""R11: actual malformed scope must not alias an absent resource identity."""
from datetime import datetime, timezone
import pytest


def malformed(kind):
    from rules.common import Result, Reading
    return {'int':7,'bool':True,'list':[],'dict':{},'result':Result('r','ok'),
            'reading':Reading(1,'unit'),'empty':'','whitespace':'  '}[kind]


@pytest.mark.parametrize('component',['farm','plot'])
@pytest.mark.parametrize('kind',['int','bool','list','dict','result','reading','empty','whitespace'])
def test_policy_malformed_scope_cannot_update_absent_resource(tmp_path,component,kind,monkeypatch):
    from test_f02_b3_2_s3_r10_policy import _baseline_policy,_args
    from test_f02_b3_2_s3_r2 import dump
    from services.pump_simulation import PumpSimulationError
    farm,plot=(None,'plot') if component=='farm' else ('farm',None)
    store,sim=_baseline_policy(tmp_path,farm,plot);before=dump(store);args=_args();args.update(farm=farm,plot=plot);args[component]=malformed(kind)
    with pytest.raises(PumpSimulationError,match=component):sim.set_policy(**args)
    assert dump(store)==before


@pytest.mark.parametrize('component',['farm','plot'])
@pytest.mark.parametrize('kind',['int','bool','list','dict','result','reading','empty','whitespace'])
def test_create_malformed_scope_cannot_create_absent_resource(tmp_path,component,kind):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_f02_b3_2_s3_r2 import dump
    from test_m3_d_pump_simulation import _irrigation_block
    now=datetime.now(timezone.utc);store=GreenhouseStore(tmp_path/'create.sqlite');sim=PumpSimulation(store);before=dump(store)
    args=dict(event_id='create',farm=None,plot=None,crop='tomato',stage='vegetative',environment='open_field',irrigation=_irrigation_block(now),simulation=True,simulation_confirmed=True,now=now)
    args[component]=malformed(kind)
    with pytest.raises(PumpSimulationError,match=component):sim.create_operation(**args)
    assert dump(store)==before


@pytest.mark.parametrize('component',['farm','plot'])
@pytest.mark.parametrize('kind',['int','bool','list','dict','result','reading','empty','whitespace'])
def test_transition_malformed_scope_cannot_mutate_unscoped_operation(tmp_path,component,kind):
    from datetime import timedelta
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_f02_b3_2_s3_r2 import dump
    from test_m3_d_pump_simulation import _create
    now=datetime.now(timezone.utc);store=GreenhouseStore(tmp_path/'transition.sqlite');sim=PumpSimulation(store)
    op=_create(sim,now=now,farm=None,plot=None);before=dump(store)
    args=dict(operation_id=op['operation_id'],event_type='acknowledge',event_id='ack',expected_version=op['version'],farm=None,plot=None,now=now+timedelta(seconds=1),simulation=True,simulation_confirmed=True)
    args[component]=malformed(kind)
    with pytest.raises(PumpSimulationError,match=component):sim.transition(**args)
    assert dump(store)==before


@pytest.mark.parametrize('component',['farm','plot'])
def test_scope_rejected_before_db_access_all_pump_boundaries(tmp_path,component,monkeypatch):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_f02_b3_2_s3_r10_policy import _args
    from test_m3_d_pump_simulation import _irrigation_block
    now=datetime.now(timezone.utc);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store)
    def forbidden(*a,**k):pytest.fail('invalid scope reached database')
    monkeypatch.setattr(store,'_connect',forbidden)
    args=_args();args[component]=42
    with pytest.raises(PumpSimulationError,match=component):sim.set_policy(**args)
    args=dict(event_id='x',farm=None,plot=None,crop='tomato',stage='vegetative',environment='open_field',irrigation=_irrigation_block(now),simulation=True,simulation_confirmed=True,now=now);args[component]=42
    with pytest.raises(PumpSimulationError,match=component):sim.create_operation(**args)
    args=dict(operation_id='x',event_type='acknowledge',event_id='x',expected_version=1,farm=None,plot=None,simulation=True,simulation_confirmed=True,now=now);args[component]=42
    with pytest.raises(PumpSimulationError,match=component):sim.transition(**args)
    args={'farm':None,'plot':None,'now':now};args[component]=42
    with pytest.raises(PumpSimulationError,match=component):sim.project_simulation_state(**args)


def test_policy_none_scope_and_string_normalization_are_preserved(tmp_path):
    from services.pump_simulation import resource_key
    from test_f02_b3_2_s3_r10_policy import _baseline_policy,_args
    from test_f02_b3_2_s3_r2 import dump
    store,sim=_baseline_policy(tmp_path,farm=None,plot='plot');args=_args();args.update(farm=None,plot=' Plot ')
    out=sim.set_policy(**args)
    assert out['resource_key']==resource_key(None,'plot') and out['max_daily_ml']==1200
    assert out['configured_by_event_id']=='event' and out['changes_audit'][-1]['reason']=='test'
    assert resource_key(' A|B ','C')!=resource_key('a','b|c')
    assert resource_key(' Farm ',' Plot ')==resource_key('farm','plot')


@pytest.mark.parametrize('component',['farm','plot'])
def test_scope_typed_evidence_keeps_original_guard_diagnostic(tmp_path,component):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r10_policy import _baseline_policy,_args
    from test_f02_b3_2_s3_r2 import dump
    store,sim=_baseline_policy(tmp_path);before=dump(store);e=all_wrappers()['MeasurementResult'];args=_args();args[component]=e
    with pytest.raises(EvidenceNotEligible) as exc:sim.set_policy(**args)
    assert exc.value.path==component and exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized
    assert dump(store)==before


def test_scope_validation_omission_mutation_is_detected(tmp_path,monkeypatch):
    import inspect
    from services.pump_simulation import PumpSimulation
    from test_f02_b3_2_s3_r10_policy import _baseline_policy,_args
    from test_f02_b3_2_s3_r2 import dump
    source=inspect.getsource(PumpSimulation.set_policy)
    import textwrap
    source=textwrap.dedent(source)
    old='    key = resource_key(farm, plot)\n'
    assert old in source
    namespace=dict(__import__('services.pump_simulation',fromlist=['x']).__dict__)
    exec(compile(source.replace(old,'    key = resource_key(*_norm_scope(farm, plot))\n',1),'<scope-validation-omission>','exec'),namespace)
    store,sim=_baseline_policy(tmp_path,farm=None,plot='plot');before=dump(store);args=_args();args.update(farm=7,plot='plot')
    out=namespace['set_policy'](sim,**args)
    assert out['max_daily_ml']==1200 and dump(store)!=before
    with pytest.raises(AssertionError):assert dump(store)==before
