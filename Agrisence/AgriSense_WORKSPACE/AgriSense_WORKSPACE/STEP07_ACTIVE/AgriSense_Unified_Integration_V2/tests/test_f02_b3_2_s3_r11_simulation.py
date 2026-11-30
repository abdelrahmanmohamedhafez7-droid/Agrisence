"""R11 actual simulation timing/freshness probes; bounded, not whole-consumer proof."""
from datetime import datetime, timedelta, timezone
import pytest

NOW=datetime(2026,11,23,12,tzinfo=timezone.utc)


def decide(**overrides):
    from rules.common import Reading
    from services.rule4_simulation import simulation_irrigation_decision
    from test_f02_b3_2_s3_r7 import simulation_entry
    args=dict(crop='tomato',stage='vegetative',medium='peat_perlite',
        moisture=Reading(30,'%VWC',timestamp=NOW,method='capacitive_calibrated'),
        water_level=Reading(80,'%',timestamp=NOW),
        dose={'dose_ml':150,'wait_s':300,'max_cycle_ml':300,'max_daily_ml':500,'max_run_s':600,'flow_ml_per_min':20},
        state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False},method='capacitive_calibrated',
        now=NOW,tank_unit='%',simulation_profiles={42:simulation_entry()})
    args.update(overrides)
    return simulation_irrigation_decision(**args)


@pytest.mark.parametrize('bad',[0,False,'',[],{}])
def test_supplied_falsy_time_is_invalid_not_server_clock(bad):
    r=decide(now=bad)
    assert r.status=='insufficient_data' and 'now' in r.missing and r.details['pump_on'] is False


@pytest.mark.parametrize('source',['moisture','legacy_tank'])
def test_none_age_cannot_disable_legacy_freshness(source):
    from rules.common import Reading
    if source=='moisture':
        r=decide(max_age_s=None,moisture=Reading(30,'%VWC',timestamp=NOW-timedelta(days=10),method='capacitive_calibrated'))
        assert r.details['decision']=='blocked_sensor'
    else:
        r=decide(tank_max_age_s=None,water_level=Reading(80,'%',timestamp=NOW-timedelta(days=10)))
        assert r.details['decision']=='blocked_tank'
    assert r.status=='insufficient_data' and r.details['pump_on'] is False


def test_default_clock_and_age_still_support_fresh_advisory():
    from rules.common import Reading
    now=datetime.now(timezone.utc)
    r=decide(now=None,moisture=Reading(30,'%VWC',timestamp=now,method='capacitive_calibrated'),water_level=Reading(80,'%',timestamp=now))
    assert r.details['decision']=='irrigate_recommended' and r.details['pump_on'] is False


@pytest.mark.parametrize('source',['moisture','legacy_tank'])
@pytest.mark.parametrize('offset,expected',[(600,'irrigate_recommended'),(601,'blocked')])
def test_freshness_inclusive_boundary(source,offset,expected):
    from rules.common import Reading
    if source=='moisture':
        r=decide(max_age_s=600,moisture=Reading(30,'%VWC',timestamp=NOW-timedelta(seconds=offset),method='capacitive_calibrated'))
    else:
        r=decide(tank_max_age_s=600,water_level=Reading(80,'%',timestamp=NOW-timedelta(seconds=offset)))
    if expected=='blocked':assert r.details['decision']==('blocked_sensor' if source=='moisture' else 'blocked_tank')
    else:assert r.details['decision']==expected
    assert r.details['pump_on'] is False


def test_structured_source_none_freshness_is_blocked():
    r=decide(water_source={'type':'network','network':{'available':True,'timestamp':NOW.isoformat()}},tank_max_age_s=None)
    assert r.details['decision']=='blocked_tank' and r.details['pump_on'] is False


@pytest.mark.parametrize('mutation',['falsy_time','moisture_none','tank_none'])
def test_time_and_freshness_omission_mutations_are_detected(monkeypatch,mutation):
    import inspect
    import services.rule4_simulation as module
    from rules.common import Reading
    source=inspect.getsource(module._simulation_decision_body)
    if mutation=='falsy_time':
        old='    if now is None:\n        now = datetime.now(timezone.utc)\n'
        new='    now = now or datetime.now(timezone.utc)\n'
        # Use real-current timestamps so substitution is observable, rather than stale.
        t=datetime.now(timezone.utc)
        args=dict(now=False,moisture=Reading(30,'%VWC',timestamp=t,method='capacitive_calibrated'),water_level=Reading(80,'%',timestamp=t))
    elif mutation=='moisture_none':
        old='    if max_age_s is None:\n        return _stop(result, "blocked_sensor", "Moisture freshness limit is required.", missing=["moisture"])\n'
        new='';args=dict(max_age_s=None,moisture=Reading(30,'%VWC',timestamp=NOW-timedelta(days=10),method='capacitive_calibrated'))
    else:
        old='        if tank_max_age_s is None:\n            return _stop(result, "blocked_tank", "Tank freshness limit is required.", missing=["water_level"])\n'
        new='';args=dict(tank_max_age_s=None,water_level=Reading(80,'%',timestamp=NOW-timedelta(days=10)))
    assert old in source
    ns=dict(module.__dict__);exec(compile(source.replace(old,new,1),'<intentional-time-or-age-omission>','exec'),ns)
    monkeypatch.setattr(module,'_simulation_decision_body',ns['_simulation_decision_body'])
    result=decide(**args)
    assert result.details['decision']=='irrigate_recommended' and result.details['pump_on'] is False
    with pytest.raises(AssertionError):assert result.details['decision'] in ('insufficient_data','blocked_sensor','blocked_tank')
