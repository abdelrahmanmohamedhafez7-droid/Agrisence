"""R12 controlled actual Rule4 simulation freshwater causal probe."""
from datetime import timedelta
import pytest
from test_f02_b3_2_s3_r11_simulation import decide,NOW
from test_f02_b3_2_s3_r10_water import fixture


@pytest.mark.parametrize('age,limit,expected',[(0,600,'irrigate_recommended'),(600,600,'irrigate_recommended'),(601,600,'blocked_tank'),(0,None,'blocked_tank')])
def test_network_freshness_uses_valid_source_and_limit_causally(age,limit,expected):
    source=fixture('network');source['network']['timestamp']=NOW-timedelta(seconds=age)
    r=decide(water_source=source,tank_max_age_s=limit)
    assert r.details['decision']==expected
    assert r.details['pump_on'] is False
    if expected=='irrigate_recommended':assert r.details['automatic_actuation'] is False
    if limit is None:assert r.details['water_source_status']=='unknown'
    if age==601:assert r.details['water_source_status']=='stale'


def test_none_freshness_changes_only_limit():
    source=fixture('network');source['network']['timestamp']=NOW
    good=decide(water_source=source,tank_max_age_s=600)
    bad=decide(water_source=source,tank_max_age_s=None)
    assert good.details['decision']=='irrigate_recommended'
    assert bad.details['decision']=='blocked_tank' and bad.details['water_source_status']=='unknown'
    assert good.details['pump_on'] is bad.details['pump_on'] is False


@pytest.mark.parametrize('field',['moisture_value','tank_value','moisture_age','tank_age','dose','state'])
def test_unrepresentable_numeric_values_fail_closed_without_overflow(field):
    from rules.common import Reading
    huge=10**400
    if field=='moisture_value':args={'moisture':Reading(huge,'%VWC',timestamp=NOW,method='capacitive_calibrated')};expected='blocked_sensor'
    elif field=='tank_value':args={'water_level':Reading(huge,'%',timestamp=NOW)};expected='blocked_tank'
    elif field=='moisture_age':args={'max_age_s':huge};expected='blocked_sensor'
    elif field=='tank_age':args={'tank_max_age_s':huge};expected='blocked_tank'
    elif field=='dose':args={'dose':{'dose_ml':huge,'wait_s':0,'max_cycle_ml':300,'max_daily_ml':500,'max_run_s':600,'flow_ml_per_min':20}};expected='insufficient_data'
    else:args={'state':{'daily_used_ml':huge,'cycle_used_ml':0,'irrigating':False}};expected='state_invalid'
    r=decide(**args)
    assert r.status=='insufficient_data' and r.details['decision']==expected and r.details['pump_on'] is False


@pytest.mark.parametrize('field',['cycle_active','require_flow_feedback'])
@pytest.mark.parametrize('value',[{'active':True},['active'],__import__('rules.common',fromlist=['Result']).Result('r','ok')],ids=['dict','list','result'])
def test_non_boolean_control_carriers_are_not_interpreted_as_flags(field,value):
    from rules.common import Reading
    state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False,'last_dose_time':NOW-timedelta(seconds=301),'last_dose_ml':150,'prev_moisture_vwc_pct':30}
    args={'state':state,'moisture':Reading(40,'%VWC',timestamp=NOW,method='capacitive_calibrated')}
    if field=='cycle_active':state[field]=value
    else:args[field]=value
    r=decide(**args)
    assert r.status=='insufficient_data' and r.details['decision'] in ('state_invalid','insufficient_data') and r.details['pump_on'] is False


@pytest.mark.parametrize('active,expected',[(False,'no_action'),(True,'irrigate_recommended')])
def test_literal_cycle_active_changes_hysteresis_advisory_only(active,expected):
    from rules.common import Reading
    state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False,'last_dose_time':NOW-timedelta(seconds=301),'last_dose_ml':150,'prev_moisture_vwc_pct':30,'cycle_active':active}
    r=decide(state=state,moisture=Reading(40,'%VWC',timestamp=NOW,method='capacitive_calibrated'))
    assert r.details['decision']==expected and r.details['pump_on'] is False


@pytest.mark.parametrize('required,expected',[(False,'no_action'),(True,'flow_fault')])
def test_literal_feedback_requirement_preserves_advisory_gating(required,expected):
    from rules.common import Reading
    state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False,'last_dose_time':NOW-timedelta(seconds=301),'last_dose_ml':150,'prev_moisture_vwc_pct':30,'cycle_active':False}
    r=decide(state=state,moisture=Reading(40,'%VWC',timestamp=NOW,method='capacitive_calibrated'),require_flow_feedback=required)
    assert r.details['decision']==expected and r.details['pump_on'] is False


@pytest.mark.parametrize('field',['threshold','low_tank','previous_moisture','actual_flow','flow_tolerance'])
def test_unrepresentable_decision_and_feedback_values_fail_closed(field):
    from test_f02_b3_2_s3_r7 import simulation_entry
    huge=10**400
    state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False,'last_dose_time':NOW-timedelta(seconds=301),'last_dose_ml':150,'prev_moisture_vwc_pct':30}
    if field=='threshold':
        entry=simulation_entry();entry['start']=huge;args={'simulation_profiles':{42:entry}};expected='insufficient_data'
    elif field=='low_tank':args={'low_tank_pct':huge};expected='insufficient_data'
    elif field=='previous_moisture':args={'state':{**state,'prev_moisture_vwc_pct':huge}};expected='state_invalid'
    elif field=='actual_flow':args={'state':state,'actual_flow_ml':huge};expected='flow_fault'
    else:args={'state':state,'actual_flow_ml':150,'flow_tolerance_pct':huge};expected='flow_fault'
    r=decide(**args)
    assert r.status=='insufficient_data' and r.details['decision']==expected and r.details['pump_on'] is False


@pytest.mark.parametrize('field',['cycle_active','require_flow_feedback'])
def test_flag_validation_omission_mutation_is_detected(monkeypatch,field):
    import inspect
    import services.rule4_simulation as module
    from rules.common import Reading,Result
    source=inspect.getsource(module._simulation_decision_body)
    if field=='cycle_active':
        old='    if not isinstance(state.get("cycle_active", False), bool):\n        return _stop(result, "state_invalid", "cycle_active must be boolean.", missing=["state"])\n'
    else:
        old='    if not isinstance(require_flow_feedback, bool):\n        return _stop(result, "insufficient_data", "require_flow_feedback must be boolean.", missing=["require_flow_feedback"])\n'
    assert old in source
    ns=dict(module.__dict__);exec(compile(source.replace(old,'',1),'<intentional flag omission>','exec'),ns)
    monkeypatch.setattr(module,'_simulation_decision_body',ns['_simulation_decision_body'])
    state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False,'last_dose_time':NOW-timedelta(seconds=301),'last_dose_ml':150,'prev_moisture_vwc_pct':30}
    args={'state':state,'moisture':Reading(40,'%VWC',timestamp=NOW,method='capacitive_calibrated')}
    if field=='cycle_active':state[field]=Result('r','ok')
    else:args[field]=Result('r','ok')
    r=decide(**args)
    assert r.details['decision']==('irrigate_recommended' if field=='cycle_active' else 'flow_fault')
    with pytest.raises(AssertionError):assert r.details['decision'] in ('state_invalid','insufficient_data')
