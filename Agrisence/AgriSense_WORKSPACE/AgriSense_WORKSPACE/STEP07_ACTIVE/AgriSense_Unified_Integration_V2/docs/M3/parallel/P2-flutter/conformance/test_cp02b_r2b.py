"""Pytest surface for CP02B-R2B (MOCK_ONLY).

Each test exercises one qualifying property of the stateful scenario mock. Nothing here talks to a
backend: every request goes to a loopback mock server started inside the test process.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
sys.path.insert(0, str(ROOT / 'mock'))

import journey_runner_cp02b_r2b as journey_runner  # noqa: E402
import validate_cp02b_r2b as validator  # noqa: E402

CHECKPOINT = validator.CHECKPOINT


@pytest.fixture(scope='module')
def catalogue():
    return json.loads((ROOT / 'mock' / 'scenarios.json').read_text(encoding='utf-8'))


@pytest.fixture()
def host():
    instance = validator.Host()
    try:
        yield instance
    finally:
        instance.close()


@pytest.fixture(scope='module')
def r2b_report():
    return validator.run()


def test_checkpoint_is_named_in_the_catalogue(catalogue):
    assert catalogue['checkpoint'] == CHECKPOINT
    assert catalogue['classification'] == 'MOCK_ONLY'
    assert catalogue['production_approved'] is False


def test_six_journeys_with_distinct_identity(catalogue):
    ids = [journey['id'] for journey in catalogue['journeys']]
    assert ids == ['J1', 'J2', 'J3', 'J4', 'J5', 'J6']
    tuples = {(journey['environment'], journey['stage'], journey['selection'])
              for journey in catalogue['journeys']}
    assert len(tuples) == 6


def test_preplant_journeys_never_actuate(catalogue):
    for journey in catalogue['journeys']:
        if journey['stage'] != 'PRE_PLANTING':
            continue
        for step in journey['steps']:
            if step['path'].endswith('/intent'):
                assert step['expect_status'] >= 400, (journey['id'], step['path'])


def test_open_field_never_vents(catalogue):
    for journey in catalogue['journeys']:
        if journey['environment'] != 'open_field':
            continue
        for step in journey['steps']:
            if '/ventilation/' in step['path']:
                assert step['expect_status'] == 403, (journey['id'], step['path'])


def test_scenario_namespace_is_mock_only():
    schemas = json.loads((ROOT / 'mock' / 'scenario-schemas.json')
                         .read_text(encoding='utf-8'))['schemas']
    for schema in schemas.values():
        assert schema['x-classification'] == 'MOCK_ONLY'
        assert schema['x-production-approved'] is False
        assert ':mock:scenario' in schema['$id']


def test_pending_intent_is_not_confirmation(host):
    host.reset()
    status, payload = host.post('/api/v2/units/unit-greenhouse-01/irrigation/intent',
                                {'crop_session_id': 'cs-tomato-2026a', 'trigger': 'MANUAL',
                                 'requested_volume_ml': 1500, 'reason_code': 'OPERATOR_REQUEST',
                                 'note': None}, journey='J6')
    assert status == 202
    intent = payload['data']['intent']
    assert intent['lifecycle']['stage'] == 'REQUESTED'
    _, operation = host.get('/mock/scenario/operations/int-0001')
    water = operation['operation']['water']
    assert water['reserved_ml'] == 1500
    assert water['delivered_ml'] is None
    assert water['state'] == 'RESERVED'


def test_unknown_delivery_is_never_zero(host):
    host.reset()
    host.post('/api/v2/units/unit-greenhouse-01/irrigation/intent',
              {'crop_session_id': 'cs-tomato-2026a', 'trigger': 'MANUAL',
               'requested_volume_ml': 1500, 'reason_code': 'OPERATOR_REQUEST', 'note': None},
              journey='J6')
    for event in ('AUTHORIZE', 'DISPATCH', 'FAIL'):
        host.call('POST', '/mock/scenario/operations/int-0001/advance', {'event': event},
                  headers={'X-Mock-Mode': 'scenario', 'X-Mock-Scenario': 'apply-local-only'})
    _, operation = host.get('/mock/scenario/operations/int-0001')
    water = operation['operation']['water']
    assert operation['operation']['stage'] == 'FAILED'
    assert water['delivered_ml'] is None
    assert water['uncertain_ml'] == 1500


def test_windows_are_independent(host):
    host.reset()
    for window_id in ('a', 'b'):
        host.post(f'/api/v2/units/unit-greenhouse-01/ventilation/{window_id}/intent',
                  {'target': 'OPEN', 'reason_code': 'OPERATOR_REQUEST',
                   'crop_session_id': 'cs-tomato-2026a', 'note': None}, journey='J6')
    for event in ('AUTHORIZE', 'DISPATCH', 'ACKNOWLEDGE', 'CONFIRM'):
        host.call('POST', '/mock/scenario/operations/int-win-a/advance', {'event': event},
                  headers={'X-Mock-Mode': 'scenario', 'X-Mock-Scenario': 'apply-local-only'})
    for event in ('AUTHORIZE', 'DISPATCH', 'FAIL'):
        host.call('POST', '/mock/scenario/operations/int-win-b/advance', {'event': event},
                  headers={'X-Mock-Mode': 'scenario', 'X-Mock-Scenario': 'apply-local-only'})
    _, a_state = host.get('/mock/scenario/operations/int-win-a')
    _, b_state = host.get('/mock/scenario/operations/int-win-b')
    assert a_state['operation']['stage'] == 'CONFIRMED'
    assert b_state['operation']['stage'] == 'FAILED'


def test_capture_receipt_and_job_are_separate(host):
    host.reset()
    _, capture = host.post('/api/v2/units/unit-greenhouse-01/camera/capture',
                           {'crop_session_id': 'cs-tomato-2026a', 'crop_id': 'tomato',
                            'device_id': 'dev-esp32-01'}, journey='J6')
    capture_id = capture['data']['capture']['capture_id']
    host.call('POST', f'/mock/scenario/operations/{capture_id}/advance', {'event': 'CAPTURE'},
              headers={'X-Mock-Mode': 'scenario', 'X-Mock-Scenario': 'apply-local-only'})
    status, upload = host.post('/api/v2/units/unit-greenhouse-01/disease/uploads',
                               {'capture_id': capture_id, 'crop_session_id': 'cs-tomato-2026a',
                                'crop_id': 'tomato', 'content_type': 'image/jpeg',
                                'content_length_bytes': 245760, 'sha256': 'a' * 64}, journey='J6')
    assert status == 201
    assert upload['data']['upload']['diagnosis_status'] == 'NOT_DIAGNOSED_RECEIPT_ONLY'
    assert upload['data']['upload']['inference_job_id'] is None
    _, state = host.get('/mock/scenario/state')
    assert sorted(state['jobs']) == ['job-0001']
    assert sorted(state['captures']) == [capture_id]
    assert sorted(state['uploads']) == ['rcp-0001']


def test_abstained_inference_has_no_prescription(host):
    host.reset()
    host.post('/api/v2/units/unit-greenhouse-01/camera/capture',
              {'crop_session_id': 'cs-tomato-2026a', 'crop_id': 'tomato',
               'device_id': 'dev-esp32-01'}, journey='J6')
    host.post('/api/v2/units/unit-greenhouse-01/disease/uploads',
              {'capture_id': 'cap-0001', 'crop_session_id': 'cs-tomato-2026a',
               'crop_id': 'tomato', 'content_type': 'image/jpeg',
               'content_length_bytes': 245760, 'sha256': 'a' * 64}, journey='J6')
    for body in ({'event': 'RUN'}, {'event': 'SUCCEED', 'outcome': 'INCONCLUSIVE'}):
        host.call('POST', '/mock/scenario/operations/job-0001/advance', body,
                  headers={'X-Mock-Mode': 'scenario', 'X-Mock-Scenario': 'apply-local-only'})
    _, job = host.get('/api/v2/units/unit-greenhouse-01/disease/jobs/job-0001', journey='J6')
    assert job['data']['prediction']['status'] == 'INCONCLUSIVE'
    assert job['data']['prediction']['confidence'] is None
    advisory = job['data']['rule5']['advisory']
    assert advisory['prescription_generated'] is False
    assert advisory['diagnosis_confirmed'] is False


def test_fixture_selection_cannot_bypass_state(host):
    host.reset('membership-suspended')
    status, payload = host.call('GET', '/api/v2/farms',
                                headers={'X-Mock-Mode': 'scenario',
                                         'Authorization': f'Bearer {validator.TOKEN}',
                                         'X-Mock-Fixture':
                                             'G01-FARMS-LIST-V1__success__happy_path'})
    assert status == 422
    assert payload['error']['code'] == 'FIXTURE_INPUT_MISMATCH'
    assert 'fixture selection cannot be combined' in payload['error']['message']


def test_every_replay_only_case_is_closed_by_state(host):
    cases = {
        'login': (lambda: host.call('POST', '/api/v2/auth/login',
                                    {'identifier': 'farmer@example.invalid',
                                     'credential': 'wrong-synthetic',
                                      'device_label': 'synthetic-validator'},
                                    headers={'X-Mock-Mode': 'scenario'}), 401),
        'refresh': (lambda: host.call('POST', '/api/v2/auth/refresh',
                                      {'refresh_token': 'mock-refresh-token-0001'},
                                      headers={'X-Mock-Mode': 'scenario'}), 401),
        'logout': (lambda: host.call('POST', '/api/v2/auth/logout',
                                     {'auth_session_id': 'ses-0001',
                                      'revoke_all_sessions': False},
                                     headers={'X-Mock-Mode': 'scenario',
                                              'Authorization': f'Bearer {validator.TOKEN}'}), 404),
    }
    host.reset('session-expired')
    status, _ = cases['refresh'][0]()
    assert status == cases['refresh'][1]
    host.reset()
    _, payload = host.call('POST', '/api/v2/auth/login',
                           {'identifier': 'farmer@example.invalid', 'credential': 'wrong-synthetic-not-a-secret',
                            'device_label': 'synthetic-validator'},
                           headers={'X-Mock-Mode': 'scenario'})
    assert payload['error']['code'] == 'INVALID_CREDENTIALS'
    host.reset('session-other-owner')
    status, _ = cases['logout'][0]()
    assert status == 403
    host.reset('membership-suspended')
    status, payload = host.get('/api/v2/farms')
    assert status == 403 and payload['error']['code'] == 'UNAUTHORIZED_SCOPE'
    status, payload = host.get('/api/v2/auth/memberships',
                               query={'include_inactive': 'false'})
    assert status == 403 and payload['error']['code'] == 'UNAUTHORIZED_SCOPE'
    host.reset('alert-foreign-owner')
    status, _ = host.post('/api/v2/alerts/alt-0002/acknowledge', {'note': None}, journey='J6')
    assert status == 403
    status, _ = host.post('/api/v2/alerts/alt-0002/resolve',
                          {'resolution_code': 'FIXED', 'note': None}, journey='J6')
    assert status == 403
    host.reset('farmer-role')
    status, _ = host.get('/api/v2/admin/components/versions')
    assert status == 403


def test_journey_runner_passes(r2b_report):
    runner = journey_runner.JourneyRunner()
    try:
        report = runner.run()
    finally:
        runner.close()
    assert report['journey_count'] == 6
    assert report['lifecycle_count'] == 12
    assert report['step_failures'] == 0
    assert report['passed'] is True


def test_sample_client_exit_code_is_meaningful():
    completed = subprocess.run([sys.executable,
                                str(ROOT / 'conformance' / 'sample_contract_client.py'),
                                '--profile', 'mock', '--port', '8893'],
                               capture_output=True, text=True, timeout=300)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert '6 journeys executed, 0 failed' in completed.stdout


def test_denied_staging_profile(r2b_report):
    completed = subprocess.run([sys.executable,
                                str(ROOT / 'conformance' / 'sample_contract_client.py'),
                                '--profile', 'approved_staging_candidate'],
                               capture_output=True, text=True, timeout=120)
    assert completed.returncode == 2
    assert 'requires separate approval' in completed.stderr


def test_full_validator_report_is_qualified(r2b_report):
    assert r2b_report['verdict'] == 'R2B_QUALIFIED'
    assert r2b_report['control_pass_count'] == r2b_report['control_count']
    assert r2b_report['replay_only_cases_closed'] == 8
    assert r2b_report['stateful_discriminators_declared'] == 18
    assert r2b_report['checkpoint'] == CHECKPOINT
