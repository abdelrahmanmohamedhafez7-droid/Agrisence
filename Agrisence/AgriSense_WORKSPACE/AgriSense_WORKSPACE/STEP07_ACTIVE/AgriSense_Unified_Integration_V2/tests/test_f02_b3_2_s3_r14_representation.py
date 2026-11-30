"""R14 representational safety: actual service, causal limits, and mutations."""
import math
import pytest
from test_f02_b3_2_s3_r11_simulation import decide

BASE={'dose_ml':1.0,'wait_s':0,'max_cycle_ml':10.0,'max_daily_ml':10.0,'max_run_s':600.0,'flow_ml_per_min':6.0}
STATE={'daily_used_ml':0.,'cycle_used_ml':0.,'irrigating':False}


def blocked(r):
    assert r.status in ('insufficient_data','needs_adjustment')
    assert r.details['decision'] in ('insufficient_data','limit_reached')
    assert r.details['pump_on'] is False and r.details['irrigating_next'] is False
    assert r.details['simulated'] is True and r.details['approval_status']=='provisional_unverified_not_for_production'
    assert 'dose_ml' not in r.details and 'estimated_run_s' not in r.details


@pytest.mark.parametrize('dose,state',[
 ({**BASE,'dose_ml':0.01},STATE),
 ({**BASE,'flow_ml_per_min':6000},STATE),
 ({**BASE,'dose_ml':0.01,'flow_ml_per_min':6000},STATE),
 ({**BASE,'max_daily_ml':1}, {**STATE,'daily_used_ml':0.95}),
 ({**BASE,'max_cycle_ml':1}, {**STATE,'cycle_used_ml':0.95}),
 ({**BASE,'max_run_s':0.05},STATE),
 ({**BASE,'dose_ml':5e-324,'flow_ml_per_min':1e308},STATE),
 ({'dose_ml':1e308,'wait_s':0,'max_cycle_ml':1e308,'max_daily_ml':1e308,'max_run_s':60,'flow_ml_per_min':1e308},STATE),
 ({**BASE,'max_daily_ml':1}, {**STATE,'daily_used_ml':1}),
 ({**BASE,'max_cycle_ml':1}, {**STATE,'cycle_used_ml':1}),
],ids=['dose-only','runtime-only','both','daily-remainder','cycle-remainder','runtime-cap','underflow','scale-overflow','daily-exhausted','cycle-exhausted'])
def test_zero_or_unrepresentable_never_yields_authority(dose,state):
    blocked(decide(dose=dose,state=state))


@pytest.mark.parametrize('dose,decision,volume,runtime',[
 ({**BASE,'dose_ml':0.099999999},'insufficient_data',None,None),
 ({**BASE,'dose_ml':0.1},'irrigate_recommended',0.1,1.0),
 ({**BASE,'dose_ml':0.100000001},'irrigate_recommended',0.1,1.0),
 ({**BASE,'flow_ml_per_min':60/0.099999999},'insufficient_data',None,None),
 # Binary float 0.1 is greater than the exact 1/10-second bound at 600 mL/min.
 ({**BASE,'flow_ml_per_min':600},'insufficient_data',None,None),
 ({**BASE,'flow_ml_per_min':60/0.100000001},'irrigate_recommended',1.0,0.1),
 (BASE,'irrigate_recommended',1.0,10.0),
],ids=['dose-below','dose-exact','dose-above','runtime-below','runtime-exact','runtime-above','ordinary'])
def test_existing_representation_boundary_is_not_a_physical_threshold(dose,decision,volume,runtime):
    r=decide(dose=dose,state=STATE)
    if decision!='irrigate_recommended':blocked(r);return
    assert r.details['decision']==decision and r.details['dose_ml']==volume and r.details['estimated_run_s']==runtime
    assert r.details['irrigating_next'] is True and r.details['pump_on'] is False
    assert math.isfinite(volume) and math.isfinite(runtime) and volume>0 and runtime>0
    assert volume<=min(dose['dose_ml'],dose['max_daily_ml'],dose['max_cycle_ml'])
    assert runtime<=min(dose['max_run_s'],dose['dose_ml']/dose['flow_ml_per_min']*60)


@pytest.mark.parametrize('which',['dose','runtime'])
def test_zero_representation_guard_omission_reproduces_both(which,monkeypatch):
    import inspect
    import services.rule4_simulation as module
    source=inspect.getsource(module._simulation_decision_body)
    guard='    if safe_amount <= 0 or safe_run_s <= 0:\n        return _stop(result, "insufficient_data", "Calculated dose or run time cannot be represented as positive.")\n'
    assert source.count(guard)==1
    ns=dict(module.__dict__);exec(compile(source.replace(guard,'',1),'<omit-positive-representation-guard>','exec'),ns)
    monkeypatch.setattr(module,'_simulation_decision_body',ns['_simulation_decision_body'])
    # Isolate the zero guard: at flow=1 the separately represented runtime
    # remains within its exact rational bound, so the R15 limit guard does not
    # mask this genuine omission mutation.
    dose={**BASE,'dose_ml':0.01,'flow_ml_per_min':1} if which=='dose' else {**BASE,'flow_ml_per_min':6000}
    result=decide(dose=dose,state=STATE)
    assert result.details['decision']=='irrigate_recommended' and result.details['irrigating_next'] is True
    assert result.details['dose_ml' if which=='dose' else 'estimated_run_s']==0


def test_separate_conservative_rounding_is_not_a_delivery_measurement():
    dose={**BASE,'dose_ml':0.29,'flow_ml_per_min':100}
    r=decide(dose=dose,state=STATE)
    assert r.details['decision']=='irrigate_recommended'
    assert r.details['dose_ml']==0.2 and r.details['estimated_run_s']==0.1
    assert r.details['estimated_run_s']*dose['flow_ml_per_min']/60 < r.details['dose_ml']
    assert r.details['pump_on'] is False and r.details['automatic_actuation'] is False
