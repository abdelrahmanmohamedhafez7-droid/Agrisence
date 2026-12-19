"""S3-R4 independent, bounded water-source container contract checks.

The expectations below are transcribed from resolve_water_source and its
callers, independently of the generator. They are not a complete S3 oracle.
"""
import copy
import re
from datetime import datetime, timezone

import pytest
from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix
from services.water_source import resolve_water_source
from test_f02_b3_1_r2a_authority import synthetic_registry_clock

PREFIXES = {
    'water_source': 'water_source',
    'rule4_simulation': 'water_source',
    'irrigation': 'args[0].water_source',
    'pump_create': 'irrigation.water_source',
    'pump_transition': 'evidence.water_source',
}
CONTAINERS = ('', '.type', '.tank', '.tank.level_pct', '.tank.float_switch', '.network', '.alternative')


def check_container_bindings(matrix):
    rows = matrix['s3_contract_coverage']
    for consumer, prefix in PREFIXES.items():
        for suffix in CONTAINERS:
            path = prefix + suffix
            matches = [r for r in rows if r['consumer'] == consumer and re.fullmatch(r['path_pattern'], path)]
            assert len(matches) == 1, (consumer, path, len(matches))
            row = matches[0]
            expected = 's3.water_water_source' + suffix.replace('.', '_')
            assert row['feature'] == expected
            assert row['category'] == 'advisory_context'
            assert row.get('contract_family') == 'water_source_container'
            assert matrix['contracts'][expected]['category'] == 'advisory_context'
            aliases = [a for a in matrix['path_aliases'] if consumer == a['consumer'] and re.fullmatch(a['pattern'], path)]
            assert len(aliases) == 1 and aliases[0]['feature'] == expected, (consumer, path, aliases)
    return True


def test_water_container_contracts():
    matrix = _feature_matrix()
    assert check_container_bindings(matrix)
    for consumer, prefix in PREFIXES.items():
        assert _consumer_feature(consumer, prefix + '.unrelated') == consumer + '.unmapped_input'


@pytest.mark.parametrize('mutation', ['row_removed', 'family', 'category', 'feature', 'alias_removed', 'alias_ambiguous'])
def test_water_container_oracle_detects_mutations(mutation):
    matrix = copy.deepcopy(_feature_matrix())
    rows = matrix['s3_contract_coverage']
    row = next(r for r in rows if r['consumer'] == 'water_source' and r['path_pattern'] == '^water_source$')
    if mutation == 'row_removed': rows.remove(row)
    elif mutation == 'family': row['contract_family'] = 'measurement'
    elif mutation == 'category': row['category'] = 'measurement'
    elif mutation == 'feature': row['feature'] = 's3.water_water_source_type'
    else:
        a = next(a for a in matrix['path_aliases'] if 'water_source' == a['consumer'] and a['pattern'] == '^water_source$')
        if mutation == 'alias_removed': matrix['path_aliases'].remove(a)
        else: matrix['path_aliases'].append(copy.deepcopy(a))
    with pytest.raises(AssertionError): check_container_bindings(matrix)


@pytest.mark.parametrize('spec', [None, {}, {'type':'invalid'}, {'type':'tank'}, {'type':'network'},
    {'type':'alternative'}, {'type':'tank','tank':{}},
    {'type':'tank','tank':{'level_pct':{},'float_switch':{}}}])
def test_actual_water_container_missing_and_ambiguous_fail_closed(spec):
    result = resolve_water_source(spec, now=datetime(2025, 1, 1, tzinfo=timezone.utc))
    assert result['ok'] is False and result['status'] == 'unknown'


def test_managed_flow_to_actual_s3_boundaries_and_trusted_accounting(tmp_path, monkeypatch):
    """A synthetic reference is never a physical confirmation or a scalar."""
    from datetime import timedelta
    from iot.f02_managed_database import ManagedSimulation
    from test_f02_b3_1_r2c_priority_b import provision_counter, auth, sessions, counter_context, T
    from test_f02_b3_2_s3_r2 import dump
    from test_confirmed_dose_trusted_adapter import _client, _payload, ADAPTER, _event_count
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from rules.backend_adapter import greenhouse_irrigation_decision, evaluate_request
    from services.rule4_simulation import simulation_irrigation_decision
    from services.pump_simulation import PumpSimulation
    from api.unified_workflow import WorkflowRequest, _independent_rule4

    client, store = _client(monkeypatch, tmp_path)
    before = dump(store)
    (tmp_path / 'managed').mkdir(); root = provision_counter(tmp_path / 'managed')
    clock = [T]
    with ManagedSimulation(root, environment='sim', require_b23=True) as lease:
        managed_before = tuple(lease._conn.iterdump())
        with counter_context(auth(), sessions(lease), clock) as c:
            previous = c.capture({'counter': (98, 'good')})['counter']
            clock[0] += timedelta(seconds=60)
            current = c.capture({'counter': (2, 'good')})['counter']
            delta = c.counter_delta(previous, current)
            volume = c.evidence(c.counter_flow(delta, quantity='volume'))
            rate = c.evidence(c.counter_flow(delta, quantity='flow'))
            assert (volume.calculation.value, volume.calculation.unit) == (20, 'mL')
            assert (rate.calculation.value, rate.calculation.unit) == (20, 'mL/min')
            assert volume.sources[0].authority.channel == 'synthetic-counter'
            assert volume.sources[0].authority.binding_revision == 5
            assert volume.context_details[0] is rate.context_details[0]
            assert not volume.scientifically_supported_physical_measurement
            sim = PumpSimulation(store)
            calls = [
                (lambda: greenhouse_irrigation_decision('tomato','vegetative','soil',None,None,{}, {}, method='capacitive_calibrated', actual_flow_ml=volume), 'actual_flow_ml'),
                (lambda: simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {}, method='capacitive_calibrated', actual_flow_ml=volume), 'actual_flow_ml'),
                (lambda: _independent_rule4(WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',irrigation={'actual_flow_ml':volume})), 'args[0].actual_flow_ml'),
                (lambda: evaluate_request({'config': {'irrigation': {'actual_flow_ml': volume}}}), 'args[0].config.irrigation.actual_flow_ml'),
                (lambda: sim.create_operation(event_id='synthetic',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation={'dose':{'flow_ml_per_min':rate}},simulation=True,simulation_confirmed=True), 'irrigation.dose.flow_ml_per_min'),
                (lambda: sim.transition('missing',event_type='confirm',event_id='synthetic',expected_version=1,evidence={'delivered_ml':volume},simulation=True,simulation_confirmed=True), 'evidence.delivered_ml'),
            ]
            for call, path in calls:
                with pytest.raises(EvidenceNotEligible) as exc: call()
                assert exc.value.path == path and exc.value.decision.evidence is (rate if 'flow_ml_per_min' in path else volume)
                assert not exc.value.decision.actuator_authorized
            assert dump(store) == before and _event_count(store) == 0
        assert tuple(lease._conn.iterdump()) == managed_before
    # Separate explicitly trusted adapter event, not the synthetic reference.
    rejected = client.post('/api/v1/irrigation/confirmed-dose', json=_payload(event_id='untrusted'))
    assert rejected.status_code == 403 and dump(store) == before
    accepted = client.post('/api/v1/irrigation/confirmed-dose', json=_payload(event_id='independent-trusted'), headers=ADAPTER)
    assert accepted.status_code == 200 and accepted.json()['state']['daily_used_ml'] == 120
    after = dump(store)
    duplicate = client.post('/api/v1/irrigation/confirmed-dose', json=_payload(event_id='independent-trusted'), headers=ADAPTER)
    assert duplicate.status_code == 200 and duplicate.json()['state']['duplicate'] is True
    assert duplicate.json()['state']['daily_used_ml'] == 120 and dump(store) == after
    conflict = client.post('/api/v1/irrigation/confirmed-dose', json=_payload(event_id='independent-trusted',delivered_ml=121), headers=ADAPTER)
    assert conflict.status_code == 422 and dump(store) == after


@pytest.mark.parametrize('failure', ['quality', 'unconfirmed_wrap', 'interval', 'boot'])
def test_managed_counter_rejections_leave_accounting_unchanged(tmp_path, failure):
    from datetime import timedelta
    from iot import sensor_math_reference as math
    from iot.f02_database import ProvisioningError
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_registry import SyntheticAdministrator
    from services.persistence import GreenhouseStore
    from test_f02_b3_1_r2c_priority_b import provision_counter, auth, sessions, counter_context, PRINCIPAL, T
    from test_f02_b3_2_s3_r2 import dump
    store = GreenhouseStore(tmp_path/'accounting.sqlite'); before = dump(store)
    (tmp_path/'managed').mkdir(); root = provision_counter(tmp_path/'managed'); clock = [T]
    with ManagedSimulation(root, environment='sim') as lease:
        s = sessions(lease)
        with counter_context(auth(), s, clock) as c:
            if failure == 'quality':
                with pytest.raises(math.MeasurementRejected): c.capture({'counter': (98,'fault')})
            else:
                old = c.capture({'counter': (98,'good')})['counter']
                clock[0] += timedelta(seconds=61 if failure == 'interval' else 60)
                new = c.capture({'counter': (3 if failure == 'unconfirmed_wrap' else 2,'good')})['counter']
                if failure == 'boot':
                    s.start_boot(PRINCIPAL,'other-boot','boot-session',authorization=SyntheticAdministrator(),new_boot=True)
                with pytest.raises((math.MeasurementRejected, ProvisioningError)):
                    c.counter_delta(old, new)
            # No output is manufactured from any rejection.
            assert dump(store) == before


def test_managed_switch_diagnostic_cannot_become_tank_level(tmp_path):
    from iot.f02_managed_database import ManagedSimulation
    from test_f02_b3_1_r2c_priority_b import provision_v4, auth, sessions, switch_context, T
    from test_f02_b3_2_s3_r2 import dump
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from services.rule4_simulation import simulation_irrigation_decision
    from preprocessing.feature_compatibility import EvidenceNotEligible
    store = GreenhouseStore(tmp_path/'accounting.sqlite'); before = dump(store)
    (tmp_path/'managed').mkdir(); root = provision_v4(tmp_path/'managed'); clock = [T]
    with ManagedSimulation(root,environment='sim') as lease:
        with switch_context(auth(),sessions(lease),clock) as c:
            switches = c.capture_switches({'low':(True,'good'),'high':(False,'good')})
            diagnostic = c.evidence(c.interpret_switches(switches['low'],switches['high']))
            assert diagnostic.calculation.value == 'uncommissioned'
            assert diagnostic.calculation.unit == 'discrete_state'
            assert not diagnostic.context_details[0].pump_authorized
            sim = PumpSimulation(store)
            for call in (
                lambda: simulation_irrigation_decision('tomato','vegetative','soil',None,diagnostic,{}, {},method='capacitive_calibrated'),
                lambda: sim.create_operation(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation={'water_level':diagnostic},simulation=True,simulation_confirmed=True),
                lambda: sim.transition('missing',event_type='start',event_id='e',expected_version=1,evidence={'water_level':diagnostic},simulation=True,simulation_confirmed=True),
            ):
                with pytest.raises(EvidenceNotEligible) as exc: call()
                assert exc.value.decision.evidence is diagnostic and not exc.value.decision.actuator_authorized
            assert dump(store) == before


from test_m3_e_climate_cycle_vent import cycle_env


@pytest.mark.parametrize('environment', ['open_field', 'greenhouse'])
def test_disease_component_unavailable_preserves_independent_monitoring(cycle_env, monkeypatch, environment):
    import json
    import agrisense.api as disease_api
    from test_m3_e_climate_cycle_vent import _buffer, _initialize, _evidence, FARM, PLOT
    from test_m3_d_safety_contracts import _mk_block, _legacy
    from test_f02_b3_2_s3_r2 import dump
    env = cycle_env
    block = _mk_block(env.now, water_level=_legacy(env.now)); block.update(simulation=True,simulation_confirmed=True)
    req = {'environment':environment,'scenario':'monitor_existing_crop','crop':'tomato','stage':'vegetative','farm':FARM,'plot':PLOT,'irrigation':block}
    if environment == 'greenhouse':
        _buffer(env); _initialize(env, 'a'); _initialize(env, 'b')
        ev = _evidence(env); ev.pop('window')
        req.update(run_climate_cycle=True, climate_context={'ventilation_safety':ev})
    before = dump(env.store)
    baseline = env.client.post('/api/v1/workflow/monitor',data={'request_json':json.dumps(req)})
    assert baseline.status_code == 200, baseline.text
    async def unavailable(*args, **kwargs):
        raise disease_api.DiseaseComponentUnavailable(status_code=503, detail='private diagnostic')
    monkeypatch.setattr(disease_api, 'disease_predict', unavailable)
    response = env.client.post('/api/v1/workflow/monitor',data={'request_json':json.dumps(req)},files={'file':('leaf.jpg',b'synthetic','image/jpeg')})
    assert response.status_code == 200, response.text
    body = response.json(); original = baseline.json()
    assert body['disease_monitoring']['status'] == 'disease_inference_unavailable'
    assert 'private diagnostic' not in response.text
    assert body['rule4_independent']['evaluated'] is True
    assert body['rule4_independent'] == original['rule4_independent']
    assert body['ventilation'] == original['ventilation']
    assert not body['safety']['pump_command_sent'] and not body['safety']['actuator_execution_performed']
    if environment == 'open_field': assert body['ventilation']['status'] == 'not_applicable'
    else:
        assert set(body['ventilation']['windows']) == {'a','b'}
        assert body['ventilation']['command'] is None and not body['ventilation']['executed']
    assert dump(env.store) == before


def test_missing_climate_model_preserves_independent_irrigation(cycle_env, monkeypatch):
    import api.app as api_module
    from test_m3_e_climate_cycle_vent import _buffer, FARM, PLOT
    from test_m3_d_safety_contracts import _mk_block, _legacy
    from test_f02_b3_2_s3_r2 import dump
    env=cycle_env; _buffer(env)
    block=_mk_block(env.now,water_level=_legacy(env.now));block.update(simulation=True,simulation_confirmed=True)
    request={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato','stage':'vegetative','farm':FARM,'plot':PLOT,'run_climate_cycle':True,'irrigation':block}
    before=dump(env.store)
    class NoAvailableModels:
        def list_crops(self): return []
    monkeypatch.setattr(api_module,'crop_router',NoAvailableModels())
    r=env.client.post('/api/v1/workflow/evaluate',json=request)
    assert r.status_code == 200, r.text
    body=r.json()
    assert body['environment_monitoring']['status']=='climate_cycle_unavailable'
    assert body['ventilation']['status']=='climate_cycle_unavailable'
    assert body['rule4_independent']['evaluated'] is True and not body['rule4_independent']['pump_command_sent']
    assert body['disease_monitoring']['status']=='awaiting_leaf_image'
    assert not body['safety']['actuator_execution_performed'] and dump(env.store)==before


@pytest.mark.parametrize('environment,scenario', [('open_field','plant_selected_crop'),('open_field','recommend_crop'),('greenhouse','plant_selected_crop'),('greenhouse','recommend_crop')])
def test_preplant_journey_control_rejection_and_evaluation_are_durable_read_only(tmp_path,monkeypatch,environment,scenario):
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    import api.app as app
    from services.persistence import GreenhouseStore
    from test_f02_b3_2_s3_r2 import dump
    from test_six_journey_contracts import _req
    store=GreenhouseStore(tmp_path/'store.sqlite');monkeypatch.setattr(app,'store',store)
    req=_req(environment,scenario,crop='tomato' if scenario=='plant_selected_crop' else None)
    before=dump(store)
    with TestClient(app.app) as client:
        rejected=client.post('/api/v1/workflow/evaluate',json={**req,'run_climate_cycle':True,'irrigation':{}})
        assert rejected.status_code==422 and dump(store)==before
        result=client.post('/api/v1/workflow/evaluate',json=req)
    assert result.status_code==200,result.text
    b=result.json();assert b['ventilation']['status']=='not_applicable'
    assert not b['safety']['pump_command_sent'] and not b['safety']['actuator_execution_performed']
    assert dump(store)==before


@pytest.mark.parametrize('environment',['open_field','greenhouse'])
def test_unqualified_monitoring_irrigation_unavailable_without_mutation(tmp_path,monkeypatch,environment):
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    import api.app as app
    from services.persistence import GreenhouseStore
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'store.sqlite');monkeypatch.setattr(app,'store',store)
    request={'environment':environment,'scenario':'monitor_existing_crop','crop':'tomato','farm':'f','plot':'p','irrigation':{'simulation':True,'simulation_confirmed':True}}
    before=dump(store)
    with TestClient(app.app) as client: result=client.post('/api/v1/workflow/evaluate',json=request)
    assert result.status_code==200,result.text
    b=result.json();assert not b['rule4_independent']['evaluated']
    assert b['rule4_independent']['status'] in ('insufficient_data','unavailable')
    assert not b['rule4_independent']['pump_command_sent'] and not b['safety']['actuator_execution_performed']
    assert dump(store)==before
