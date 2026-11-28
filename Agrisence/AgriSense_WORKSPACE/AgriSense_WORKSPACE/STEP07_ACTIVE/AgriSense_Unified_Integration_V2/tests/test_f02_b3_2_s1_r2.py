"""S1 R2 backend and soil-contract checks; partial S1 coverage."""
import json
from datetime import datetime, timezone
import pytest
from iot.sensor_math_reference import Quantity, source_result
from preprocessing.feature_compatibility import EvidenceNotEligible, separate_optional_s1_evidence, _consumer_feature
from rules.backend_adapter import evaluate_request
from test_f02_b3_2_feature_compatibility import sample

NAMES=('nitrogen','phosphorus','potassium')
REGS={'nitrogen':'0x0004','phosphorus':'0x0005','potassium':'0x0006','salinity':'0x0007','tds':'0x0008'}


def evidence(name):
    return source_result(sample(kind='device_'+name,unit='mg/kg',value=100,sensor='ZTS-3002',method='unverified'))


def valid_request():
    now=datetime.now(timezone.utc).isoformat()
    return {'api_version':'1.0','mode':'greenhouse_monitoring','now':now,
      'context':{'crop':'tomato','environment':'greenhouse','stage':'vegetative','local_datetime':now,
                 'medium':'mineral_soil','moisture_method':'capacitance_calibrated',
                 'soil_analysis':{'timestamp':now,'measurements':{'ph':6.2}}},
      'readings':{'air_temperature':{'value':27,'unit':'°C','timestamp':now},
                  'air_humidity':{'value':65,'unit':'%RH','timestamp':now},
                  'soil_moisture':{'value':42,'unit':'%VWC','timestamp':now},
                  'water_level':{'value':65,'unit':'%','timestamp':now}},
      'config':{'irrigation':{}}}


def test_valid_existing_backend_fixture_runs_before_injection():
    out=evaluate_request(valid_request())
    assert out['results']['rule1']['readings']['ph']['value']==6.2
    assert 'status' in out['results']['rule3'] and 'status' in out['results']['rule4']
    assert out['safety']['actuator_execution_performed'] is False
    assert out['safety']['irrigation_state_persisted'] is False
    assert out['safety']['pump_command_sent'] is False


@pytest.mark.parametrize('name',NAMES)
@pytest.mark.parametrize('shape',['structured','direct','nested','raw_only','coexisting'])
def test_valid_backend_optional_evidence_preserves_other_rule_execution(name,shape,monkeypatch):
    from rules import backend_adapter as adapter
    request=valid_request(); baseline=evaluate_request(request)
    soil=request['context']['soil_analysis']; ev=evidence(name)
    if shape=='structured': soil['nutrients']={name:{'value':ev}}
    if shape=='direct': soil['measurements'][name]=ev; soil['raw_registers']={REGS[name]:88}
    if shape=='nested': soil['measurements'][name]={'value':ev}; soil['raw_registers']={REGS[name]:88}
    if shape=='raw_only': soil['raw_registers']={REGS[name]:ev}
    if shape=='coexisting':
        soil['measurements'][name]=17; soil['raw_registers']={REGS[name]:88}; soil['nutrients']={name:{'value':ev}}
    seen={}; real=adapter.analyze_soil
    def spy(payload,**kwargs):
        seen['soil']=payload
        return real(payload,**kwargs)
    monkeypatch.setattr(adapter,'analyze_soil',spy)
    clean, dec, _=separate_optional_s1_evidence(soil)
    if shape != 'structured' or not dec:
        # Direct without a raw fallback may be handled by the retained narrow helper.
        assert any(d.evidence is ev for _,d in dec)
    else:
        assert dec[0][1].evidence is ev
    out=adapter.evaluate_request(request)
    assert ev in [p[1].evidence for p in dec]
    assert 'nutrients' not in seen['soil'] and 'particle_size' not in seen['soil']
    assert all(value is not ev for value in seen['soil'].get('measurements',{}).values())
    assert all(value is not ev for value in seen['soil'].get('raw_registers',{}).values())
    assert out['results']['rule1']['readings']['ph']['value']==6.2
    if shape in ('direct','nested','raw_only'):
        assert name not in out['results']['rule1']['readings']
    else:
        if shape=='coexisting': assert out['results']['rule1']['readings'][name]['value']==17
    assert out['results']['rule3']['status']==baseline['results']['rule3']['status']
    assert out['results']['rule4']==baseline['results']['rule4']
    assert out['safety']['actuator_execution_performed'] is False
    assert out['safety']['irrigation_state_persisted'] is False and out['safety']['pump_command_sent'] is False
    assert out['input_compatibility']['excluded_optional_evidence']
    assert not out['input_compatibility']['physical_model_eligible']
    assert soil['nutrients'][name]['value'] is ev if shape in ('structured','coexisting') else True
    if shape in ('direct','nested'): assert soil['raw_registers'][REGS[name]]==88
    json.dumps(out)


@pytest.mark.parametrize('name',['salinity','tds'])
@pytest.mark.parametrize('shape',['raw_only','direct','nested'])
def test_optional_auxiliary_unknown_units_are_isolated(name,shape):
    request=valid_request(); soil=request['context']['soil_analysis']
    ev=Quantity('soil_ph',6,'pH','decoded','synthetic')
    if shape=='raw_only': soil['raw_registers']={REGS[name]:ev}
    elif shape=='direct': soil['measurements'][name]=ev
    else: soil['measurements'][name]={'value':ev}; soil['raw_registers']={REGS[name]:42}
    clean, decisions, _=separate_optional_s1_evidence(soil)
    assert any(d.evidence is ev for _,d in decisions)
    out=evaluate_request(request)
    assert name not in out['results']['rule1']['readings']
    assert out['results']['rule1']['readings']['ph']['value']==6.2
    assert out['input_compatibility']['excluded_optional_evidence']
    assert not out['safety']['actuator_execution_performed']


def test_required_core_and_unrelated_fields_remain_fail_closed():
    request=valid_request(); ev=source_result(sample(kind='soil_ph',unit='pH',value=6.2,sensor='ZTS-3002',method='unverified'))
    request['context']['soil_analysis']['measurements']['ph']=ev
    with pytest.raises(EvidenceNotEligible) as exc: evaluate_request(request)
    assert exc.value.decision.evidence is ev and exc.value.decision.consumer_feature=='rule1.ph'
    request=valid_request(); request['readings']['air_temperature']['value']=ev
    with pytest.raises(EvidenceNotEligible) as exc: evaluate_request(request)
    assert exc.value.decision.evidence is ev


def test_invalid_soil_payload_keeps_existing_valueerror():
    request=valid_request(); request['context']['soil_analysis']='not-an-object'
    with pytest.raises(ValueError,match='soil payload must be an object'): evaluate_request(request)


def test_contextual_rule2_paths_and_configured_profile_bounds():
    from pathlib import Path
    from preprocessing.feature_compatibility import _feature_matrix, guard_consumer_evidence
    from rules.rule2_comprehensive import _extract_weather_temperature
    profile=json.loads(Path('config/profiles_dynamic_draft.json').read_text())
    assert _consumer_feature('rule2','soil_result.soil_context.growing_medium')=='rule2.soil_context_growing_medium'
    assert _consumer_feature('rule2','weather.current.temperature_2m')=='rule2.weather_temperature'
    assert _extract_weather_temperature({'current':{'temperature_2m':26}})==(26.0,'current')
    count=0
    for crop, record in profile['crops'].items():
        for env, definition in record.get('environments',{}).items():
            for field,spec in definition.get('measurements',{}).items():
                if field not in ('ph','ec','soil_moisture','soil_temperature') or not isinstance(spec,dict): continue
                for bound in ('min','max'):
                    if bound in spec:
                        path=f'args[0].crops.{crop}.environments.{env}.measurements.{field}.{bound}'
                        feature=_consumer_feature('rule2',path)
                        assert feature==f'rule2.profile_{field}_{bound}'
                        assert _feature_matrix()['contracts'][feature]['category']=='profile_threshold'
                        assert _feature_matrix()['contracts'][feature]['quantity'] is None
                        count+=1
    assert count>0
    assert _consumer_feature('rule2','args[0].crops.made_up.environments.open_field.measurements.ph.min')=='rule2.unmapped_input'
    assert _consumer_feature('rule2','weather.other.temperature_2m')=='rule2.unmapped_input'
    ev=evidence('nitrogen')
    with pytest.raises(EvidenceNotEligible) as exc:
        guard_consumer_evidence('rule2',weather={'current':{'temperature_2m':ev}})
    assert exc.value.decision.consumer_feature=='rule2.weather_temperature' and exc.value.decision.evidence is ev


def test_backend_no_fallback_for_all_three_and_texture(monkeypatch):
    from rules import backend_adapter as adapter
    req=valid_request(); soil=req['context']['soil_analysis']
    values={name:evidence(name) for name in NAMES}
    soil['measurements'].update(values)
    soil['raw_registers']={REGS[name]:i+40 for i,name in enumerate(NAMES)}
    texture=Quantity('soil_ph',6,'pH','decoded','synthetic')
    soil['particle_size']={'sand_pct':texture,'silt_pct':30,'clay_pct':20}
    out=adapter.evaluate_request(req)
    assert not any(name in out['results']['rule1']['readings'] for name in NAMES)
    assert len(out['input_compatibility']['excluded_optional_evidence'])==3
    assert len(out['input_compatibility']['excluded_texture_evidence'])==1
    assert all(soil['measurements'][name] is values[name] and REGS[name] in soil['raw_registers'] for name in NAMES)
    assert soil['particle_size']['sand_pct'] is texture
    assert out['results']['rule1']['readings']['ph']['value']==6.2
    assert not out['safety']['actuator_execution_performed']


def test_finite_ledger_tracks_real_consumers_and_tests():
    import importlib
    from pathlib import Path
    from preprocessing.feature_compatibility import _feature_matrix
    ledger=_feature_matrix()['s1_coverage_ledger']
    assert len(ledger)==8
    fields={'consumer','family','representation','required_optional_conditional','existing_contract',
            'compatibility_decision','boundary','executable_test','remaining_gap'}
    for row in ledger:
        assert set(row)==fields and all(row.values())
        module, function=row['consumer'].rsplit('.',1)
        assert callable(getattr(importlib.import_module(module),function))
        assert Path(row['executable_test']).is_file()
        assert row['remaining_gap'].startswith('Historical R2 checkpoint')  # current status lives in R5 contract coverage
