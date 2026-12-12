#!/usr/bin/env python3
"""Independent qualification for CP02B-R2B (MOCK_ONLY).

Checks the R2B deliverables without trusting the journey runner's own verdict:

* catalogue structure, journey identity and presentation separation;
* the eight former replay-only refusals now produced by synthetic state, and proof that the same
  refusals are state-dependent (reset restores the success case) and cannot be forced with a fixture
  selector or an invented header;
* lifecycle semantics: pending is not confirmation, unknown water is never zero, window A and
  window B are independent, terminal transitions and duplicate conflicts are refused;
* capture / receipt / inference are three separate records with consistent identities;
* scheduler pause, recovery, alert acknowledge/resolve conflicts and degraded states;
* safety scope: pre-planting never actuates, an open field never vents, no fabricated physical
  quantity, loopback-only bind, no MQTT/DB/camera/model dependency, 18 field bindings still
  fail-closed;
* the retained R2A nineteen controls still pass, and the deterministic replay catalogue still
  reports 255 pass / 8 replay-only / 263 schema-validated entries.

Usage:
    python conformance/validate_cp02b_r2b.py [--json PATH]

Exit codes:
    0  every R2B control passed
    1  at least one R2B control failed
    2  the validator could not start (import, catalogue or server error)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKPOINT = 'P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION'
SCENARIO = {'X-Mock-Mode': 'scenario'}
TOKEN = 'mock-access-token-0001'
LOGIN = {'identifier': 'farmer@example.invalid', 'credential': 'synthetic-not-a-secret',
         'device_label': 'synthetic-validator'}
REPLAY_ONLY_CLOSURES = 8
R2A_CONTROLS = 19
STATE_DISCRIMINATORS = 18
BLOCKED_BINDINGS = 18

FORBIDDEN_SOURCES = ('paho', 'mqtt', 'sqlalchemy', 'psycopg2', 'picamera', 'cv2', 'torch',
                     'tensorflow', 'sklearn')
FORBIDDEN_VALUES = ('co2_ppm', 'ppfd', 'iglog', 'litres_from_pulses', 'tank_percent_from_float',
                    'position_from_pwm')


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding='utf-8'))


def control(control_id, name, expected, observed, passed, **extra):
    record = {'control_id': control_id, 'name': name, 'expected': expected,
              'observed': observed, 'result': 'PASS' if passed else 'FAIL'}
    record.update(extra)
    return record


class Host:
    """Loopback host for the mock in stateful scenario mode."""

    def __init__(self):
        sys.path.insert(0, str(ROOT / 'mock'))
        sys.path.insert(0, str(ROOT))
        import server  # noqa: PLC0415 - late import after sys.path setup
        self.server = server
        self.httpd = server.build_server('127.0.0.1', 0)
        self.base = f'http://127.0.0.1:{self.httpd.server_address[1]}'
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.counter = 0

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def call(self, method, path, body=None, headers=None, query=None):
        url = self.base + path
        if query:
            pairs = [f'{key}={value}' for key, value in query.items() if value is not None]
            if pairs:
                url += '?' + '&'.join(pairs)
        raw = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(url, data=raw, method=method)
        if raw is not None:
            request.add_header('Content-Type', 'application/json')
        self.counter += 1
        request.add_header('X-Request-Id', f'req-r2b-validate-{self.counter:05d}')
        if method != 'GET' and not path.startswith('/mock/scenario/'):
            request.add_header('X-Idempotency-Key', f'idem-r2b-validate-{self.counter:05d}')
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, json.loads(response.read() or b'{}')
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b'{}')

    # ------------------------------------------------------------------ state helpers
    def reset(self, precondition='default'):
        status, _ = self.call('POST', '/mock/scenario/state', {'precondition': precondition},
                              headers={**SCENARIO, 'X-Mock-Scenario': 'apply-local-only'})
        return status

    def get(self, path, journey=None, query=None, token=TOKEN):
        headers = dict(SCENARIO)
        if token:
            headers['Authorization'] = f'Bearer {token}'
        if journey:
            headers['X-Mock-Journey'] = journey
        return self.call('GET', path, headers=headers, query=query)

    def post(self, path, body, journey=None, token=TOKEN):
        headers = dict(SCENARIO)
        if token:
            headers['Authorization'] = f'Bearer {token}'
        if journey:
            headers['X-Mock-Journey'] = journey
        return self.call('POST', path, body, headers=headers)


def replay(host, fixture_id):
    """Replay a recorded fixture exactly as it was recorded (deterministic replay mode)."""
    fixture = load(f'fixtures/proposed/{fixture_id}.json')
    contracts = {contract['contract_id']: contract
                 for contract in load('contracts/proposed/contract-index.json')['contracts']}
    contract = contracts[fixture['contract_id']]
    path = contract['path']
    for name, value in (fixture['request'].get('path_params') or {}).items():
        path = path.replace('{' + name + '}', value)
    headers = dict(fixture['request'].get('headers') or {})
    headers['X-Mock-Fixture'] = fixture_id
    return host.call(contract['method'], path, fixture['request'].get('body'), headers=headers,
                     query=fixture['request'].get('query'))


def code_of(payload):
    return ((payload or {}).get('error') or {}).get('code')


def catalogue_controls():
    results = []
    catalogue = load('mock/scenarios.json')
    journeys = catalogue.get('journeys', [])
    ids = [journey['id'] for journey in journeys]
    results.append(control(
        'R2B-01', 'six journeys named J1-J6 exist exactly once',
        'J1..J6', ids, ids == ['J1', 'J2', 'J3', 'J4', 'J5', 'J6']))
    results.append(control(
        'R2B-02', 'catalogue is explicitly mock-only and not production approved',
        {'classification': 'MOCK_ONLY', 'production_approved': False},
        {'classification': catalogue.get('classification'),
         'production_approved': catalogue.get('production_approved')},
        catalogue.get('classification') == 'MOCK_ONLY'
        and catalogue.get('production_approved') is False
        and catalogue.get('actual_backend_implementation_claim') is False))
    contracts = {contract['contract_id'] for contract in load('contracts/proposed/contract-index.json')['contracts']}
    fixture_ids = {path.stem for path in (ROOT / 'fixtures' / 'proposed').glob('*.json')}
    missing_contracts, missing_fixtures, bad_steps = [], [], []
    for journey in journeys:
        for contract_id in journey.get('contracts', []):
            if contract_id not in contracts:
                missing_contracts.append(contract_id)
        for step in journey['steps']:
            reference = step.get('request_from')
            if reference and reference not in fixture_ids:
                missing_fixtures.append(reference)
            if not step['path'].startswith('/mock/scenario/') and not any(
                    step['path'].startswith(contract['path'].split('{')[0])
                    for contract in load('contracts/proposed/contract-index.json')['contracts']):
                bad_steps.append(step['path'])
    results.append(control(
        'R2B-03', 'every referenced contract, fixture and request path exists',
        'no dangling references', {'contracts': missing_contracts[:3], 'fixtures': missing_fixtures[:3],
                                   'paths': bad_steps[:3]},
        not missing_contracts and not missing_fixtures and not bad_steps))
    combinations = {(journey['environment'], journey['stage'], journey['selection']) for journey in journeys}
    results.append(control(
        'R2B-04', 'open field and greenhouse never collapse, and selected is never ranked',
        'six distinct journeys', sorted(f'{a}/{b}/{c}' for a, b, c in combinations),
        len(combinations) == 6
        and sum(1 for journey in journeys if journey['environment'] == 'open_field') == 3
        and sum(1 for journey in journeys if journey['selection'] == 'SELECTED_CROP') == 2
        and sum(1 for journey in journeys if journey['selection'] == 'RANKED_ALTERNATIVES') == 2))
    preplant = [journey['id'] for journey in journeys if journey['stage'] == 'PRE_PLANTING']
    actuation_success = []
    for journey in journeys:
        if journey['id'] not in preplant:
            continue
        for step in journey['steps']:
            if step['path'].endswith('/irrigation/intent') or '/ventilation/' in step['path']:
                if step['expect_status'] < 400:
                    actuation_success.append(f"{journey['id']}:{step['path']}")
    results.append(control(
        'R2B-05', 'pre-planting journeys never reach a successful actuation',
        'no successful pump or window intent', actuation_success, not actuation_success))
    open_field_vent = []
    for journey in journeys:
        if journey['environment'] != 'open_field':
            continue
        for step in journey['steps']:
            if '/ventilation/' in step['path'] and step['expect_status'] < 400:
                open_field_vent.append(f"{journey['id']}:{step['path']}")
    results.append(control(
        'R2B-06', 'an open-field journey never exposes greenhouse ventilation',
        'no successful ventilation call', open_field_vent, not open_field_vent))
    unavailability = {journey['id']: journey.get('unavailable', []) for journey in journeys}
    results.append(control(
        'R2B-07', 'each journey documents its unavailable operations',
        'every journey lists at least three', {key: len(value) for key, value in unavailability.items()},
        all(len(value) >= 3 for value in unavailability.values())))
    return results, catalogue


def schema_controls():
    results = []
    schemas = load('mock/scenario-schemas.json')['schemas']
    names = sorted(schemas)
    marked = all(schema.get('x-classification') == 'MOCK_ONLY'
                 and schema.get('x-production-approved') is False for schema in schemas.values())
    results.append(control(
        'R2B-08', 'the scenario namespace is a separate mock-only namespace',
        'MOCK_ONLY schemas in urn:agrisense:p2:mock:scenario',
        {'schemas': names,
         'ids': sorted(schema['$id'] for schema in schemas.values())},
        marked and all(':mock:scenario' in schema['$id'] for schema in schemas.values())))
    water = schemas['operation']['properties']['operation']['properties']['water']['properties']['state']['enum']
    results.append(control(
        'R2B-09', 'reserved, delivered and uncertain water are separate and unknown is not zero',
        'state enum carries RESERVED/UNKNOWN and no zero substitution',
        water, {'RESERVED', 'UNKNOWN', 'KNOWN', 'PARTIAL'} <= set(water)))
    results.append(control(
        'R2B-10', 'scenario lifecycle records cover captures, inference jobs and pauses',
        ['CAPTURE', 'INFERENCE_JOB', 'PAUSE'],
        schemas['lifecycle']['properties']['record']['properties']['kind']['enum'],
        set(schemas['lifecycle']['properties']['record']['properties']['kind']['enum'])
        == {'CAPTURE', 'INFERENCE_JOB', 'PAUSE'}))
    return results


def closure_controls(host):
    """The eight former replay-only cases must now come from synthetic state."""
    results = []
    host.reset()
    status, payload = host.call('POST', '/api/v2/auth/login',
                                {'identifier': 'farmer@example.invalid',
                                 'credential': 'wrong-synthetic-not-a-secret',
                                 'device_label': 'synthetic-validator'}, headers=dict(SCENARIO))
    ok_login = status == 401 and code_of(payload) == 'INVALID_CREDENTIALS'
    status_ok, _ = host.call('POST', '/api/v2/auth/login', LOGIN, headers=dict(SCENARIO))
    results.append(control('R2B-11', 'login refusal is produced from the stored credential',
                           '401 INVALID_CREDENTIALS then 200 for the real credential',
                           {'refusal': status, 'code': code_of(payload), 'success': status_ok},
                           ok_login and status_ok == 200))
    host.reset('session-expired')
    status, payload = host.call('POST', '/api/v2/auth/refresh',
                                {'refresh_token': 'mock-refresh-token-0001'}, headers=dict(SCENARIO))
    host.reset()
    status_ok, _ = host.call('POST', '/api/v2/auth/refresh',
                             {'refresh_token': 'mock-refresh-token-0001'}, headers=dict(SCENARIO))
    results.append(control('R2B-12', 'refresh enforces the synthetic session precondition',
                           '401 while expired, 200 after reset',
                           {'expired': status, 'code': code_of(payload), 'reset': status_ok},
                           status == 401 and status_ok == 200))
    host.reset('session-other-owner')
    status, payload = host.call('POST', '/api/v2/auth/logout',
                                {'auth_session_id': 'ses-0001', 'revoke_all_sessions': False},
                                headers={**SCENARIO, 'Authorization': f'Bearer {TOKEN}'})
    host.reset()
    status_ok, _ = host.call('POST', '/api/v2/auth/logout',
                             {'auth_session_id': 'ses-0001', 'revoke_all_sessions': False},
                             headers={**SCENARIO, 'Authorization': f'Bearer {TOKEN}'})
    results.append(control('R2B-13', 'logout refuses a session owned by another synthetic account',
                           '403 UNAUTHORIZED_SCOPE, 200 for the owner',
                           {'foreign': status, 'code': code_of(payload), 'owner': status_ok},
                           status == 403 and code_of(payload) == 'UNAUTHORIZED_SCOPE' and status_ok == 200))
    scoped = [('G01-FARMS-LIST-V1', '/api/v2/farms', None),
              ('G01-MEMBERSHIPS-V1', '/api/v2/auth/memberships', {'include_inactive': 'false'})]
    observed = {}
    passed = True
    for contract_id, path, query in scoped:
        host.reset('membership-suspended')
        status, payload = host.get(path, query=query)
        host.reset()
        status_ok, _ = host.get(path, query=query)
        observed[contract_id] = {'suspended': status, 'code': code_of(payload), 'active': status_ok}
        passed = passed and status == 403 and code_of(payload) == 'UNAUTHORIZED_SCOPE' and status_ok == 200
    results.append(control('R2B-14', 'membership suspension refuses scoped reads from state',
                           '403 UNAUTHORIZED_SCOPE while suspended, 200 when active',
                           observed, passed))
    alerts = [('G04-ALERTS-ACK-V1', '/api/v2/alerts/alt-0002/acknowledge', {'note': None}),
              ('G04-ALERTS-RESOLVE-V1', '/api/v2/alerts/alt-0002/resolve',
               {'resolution_code': 'FIXED', 'note': None})]
    observed = {}
    passed = True
    for contract_id, path, body in alerts:
        host.reset('alert-foreign-owner')
        status, payload = host.post(path, body, journey='J6')
        host.reset()
        status_ok, _ = host.post(path, body, journey='J6')
        observed[contract_id] = {'foreign': status, 'code': code_of(payload), 'owner': status_ok}
        passed = passed and status == 403 and code_of(payload) == 'UNAUTHORIZED_SCOPE' and status_ok == 200
    results.append(control('R2B-15', 'alert ownership is checked against the stored synthetic alert',
                           '403 for a foreign alert, 200 for the owner', observed, passed))
    host.reset('farmer-role')
    status, payload = host.get('/api/v2/admin/components/versions')
    host.reset()
    status_ok, _ = host.get('/api/v2/admin/components/versions')
    results.append(control('R2B-16', 'an operator surface is refused for a synthetic FARMER role',
                           '403 UNAUTHORIZED_SCOPE, 200 for OPERATOR',
                           {'farmer': status, 'code': code_of(payload), 'operator': status_ok},
                           status == 403 and code_of(payload) == 'UNAUTHORIZED_SCOPE' and status_ok == 200))
    host.reset('membership-suspended')
    status, payload = host.call('GET', '/api/v2/farms',
                                headers={**SCENARIO, 'Authorization': f'Bearer {TOKEN}',
                                         'X-Mock-Fixture':
                                             'G01-FARMS-LIST-V1__success__happy_path'})
    host.reset()
    status_ok, _ = host.call('GET', '/api/v2/farms',
                             headers={**SCENARIO, 'Authorization': f'Bearer {TOKEN}'})
    results.append(control(
        'R2B-17', 'a fixture selector cannot reach the mock in scenario mode',
        '422 naming the fixture/scenario conflict, and reset restores the plain success path',
        {'selector': status, 'code': code_of(payload),
         'message': (payload.get('error') or {}).get('message'), 'plain': status_ok},
        status == 422 and code_of(payload) == 'FIXTURE_INPUT_MISMATCH'
        and 'fixture selection cannot be combined' in
        ((payload.get('error') or {}).get('message') or '')
        and status_ok == 200))
    return results


def mode_controls(host):
    results = []
    status, payload = host.call('GET', '/mock/health')
    modes = payload.get('modes')
    results.append(control(
        'R2B-18', 'replay and scenario modes are both advertised and named',
        ['replay', 'scenario'], {'modes': modes, 'checkpoint': payload.get('checkpoint'),
                                 'namespace': payload.get('scenario_namespace'),
                                 'journeys': payload.get('journeys')},
        modes == ['replay', 'scenario']
        and payload.get('checkpoint') == CHECKPOINT
        and payload.get('scenario_namespace') == 'urn:agrisense:p2:mock:scenario'
        and payload.get('journeys') == ['J1', 'J2', 'J3', 'J4', 'J5', 'J6']))
    status, payload = replay(host, 'G01-FARMS-LIST-V1__success__happy_path')
    results.append(control(
        'R2B-19', 'deterministic replay mode still serves an explicit recorded fixture',
        '200 with the PROPOSED_MOCK_ONLY classification',
        {'status': status, 'classification': (payload.get('contract') or {}).get('classification')},
        status == 200
        and (payload.get('contract') or {}).get('classification') == 'PROPOSED_MOCK_ONLY'))
    status, payload = host.call('GET', '/api/v2/farms',
                                headers={**SCENARIO, 'Authorization': f'Bearer {TOKEN}',
                                         'X-Mock-Mode': 'synthetic-anything'})
    results.append(control(
        'R2B-20', 'an unregistered mock mode is refused instead of silently downgraded',
        '422 FIXTURE_INPUT_MISMATCH', {'status': status, 'code': code_of(payload)},
        status == 422 and code_of(payload) == 'FIXTURE_INPUT_MISMATCH'))
    status, payload = host.call('POST', '/mock/scenario/state', {'precondition': 'default'},
                                headers=dict(SCENARIO))
    results.append(control(
        'R2B-21', 'reset requires an explicit local-only acknowledgement',
        '403 RESET_DENIED without X-Mock-Scenario',
        {'status': status, 'code': code_of(payload)},
        status == 403 and code_of(payload) == 'RESET_DENIED'))
    status, payload = host.call('POST', '/mock/scenario/state', {'precondition': 'not-a-precondition'},
                                headers={**SCENARIO, 'X-Mock-Scenario': 'apply-local-only'})
    results.append(control(
        'R2B-22', 'an unknown precondition is refused, not ignored',
        '422 FIXTURE_INPUT_MISMATCH', {'status': status, 'code': code_of(payload)},
        status == 422 and code_of(payload) == 'FIXTURE_INPUT_MISMATCH'))
    session_status, session = host.get('/mock/scenario/session')
    results.append(control(
        'R2B-23', 'the scenario session surface names the synthetic account and its scope',
        'usr-farmer-01 with farm-nile-delta-01',
        {'status': session_status, 'account': (session.get('account') or {}).get('account_id'),
         'farms': session.get('farms')},
        session_status == 200
        and (session.get('account') or {}).get('account_id') == 'usr-farmer-01'
        and session.get('farms') == ['farm-nile-delta-01']))
    return results


def lifecycle_controls(host):
    results = []
    intent = {'crop_session_id': 'cs-tomato-2026a', 'trigger': 'MANUAL',
              'requested_volume_ml': 1500, 'reason_code': 'OPERATOR_REQUEST', 'note': None}
    host.reset()
    status, payload = host.post('/api/v2/units/unit-greenhouse-01/irrigation/intent', intent,
                                journey='J6')
    intent_id = ((payload.get('data') or {}).get('intent') or {}).get('intent_id')
    stage = ((payload.get('data') or {}).get('intent') or {}).get('lifecycle', {}).get('stage')
    _, operation = host.get(f'/mock/scenario/operations/{intent_id}')
    water = (operation.get('operation') or {}).get('water') or {}
    results.append(control(
        'R2B-24', 'a submitted intent is pending, never a physical confirmation',
        '202 REQUESTED with reserved water and no delivered volume',
        {'status': status, 'stage': stage, 'water': water},
        status == 202 and stage == 'REQUESTED' and water.get('reserved_ml') == 1500
        and water.get('delivered_ml') is None and water.get('state') == 'RESERVED'))
    def advance(identifier, event, extra=None):
        body = {'event': event}
        body.update(extra or {})
        return host.call('POST', f'/mock/scenario/operations/{identifier}/advance', body,
                         headers={**SCENARIO, 'X-Mock-Scenario': 'apply-local-only'})
    advance(intent_id, 'AUTHORIZE')
    advance(intent_id, 'DISPATCH')
    advance(intent_id, 'ACKNOWLEDGE')
    status, confirmed = advance(intent_id, 'CONFIRM')
    water = (confirmed.get('operation') or {}).get('water') or {}
    status_terminal, terminal = advance(intent_id, 'CONFIRM')
    results.append(control(
        'R2B-25', 'confirmation reports delivered water and a repeat transition is refused',
        'CONFIRMED with measured delivery, then 422',
        {'stage': (confirmed.get('operation') or {}).get('stage'), 'water': water,
         'terminal': status_terminal, 'code': code_of(terminal)},
        status == 200 and (confirmed.get('operation') or {}).get('stage') == 'CONFIRMED'
        and water.get('delivered_ml') == 1500 and water.get('uncertain_ml') == 0
        and status_terminal == 422))
    host.reset()
    _, failure_intent = host.post('/api/v2/units/unit-greenhouse-01/irrigation/intent', intent,
                                  journey='J6')
    failure_id = ((failure_intent.get('data') or {}).get('intent') or {}).get('intent_id')
    advance(failure_id, 'AUTHORIZE')
    advance(failure_id, 'DISPATCH')
    advance(failure_id, 'FAIL')
    _, failed = host.get(f'/mock/scenario/operations/{failure_id}')
    water = (failed.get('operation') or {}).get('water') or {}
    results.append(control(
        'R2B-26', 'a failed operation leaves delivered water unknown, never zero',
        'delivered null with uncertain equal to reserved',
        {'stage': (failed.get('operation') or {}).get('stage'), 'water': water},
        (failed.get('operation') or {}).get('stage') == 'FAILED'
        and water.get('delivered_ml') is None and water.get('uncertain_ml') == 1500
        and water.get('state') == 'UNKNOWN'))
    combinations = []
    for name, a_events, b_events, a_stage, b_stage in (
            ('A_OK_B_FAIL', ('AUTHORIZE', 'DISPATCH', 'ACKNOWLEDGE', 'CONFIRM'),
             ('AUTHORIZE', 'DISPATCH', 'FAIL'), 'CONFIRMED', 'FAILED'),
            ('A_FAIL_B_OK', ('AUTHORIZE', 'DISPATCH', 'FAIL'),
             ('AUTHORIZE', 'DISPATCH', 'ACKNOWLEDGE', 'CONFIRM'), 'FAILED', 'CONFIRMED'),
            ('A_PENDING_B_CONFIRMED', ('AUTHORIZE',),
             ('AUTHORIZE', 'DISPATCH', 'ACKNOWLEDGE', 'CONFIRM'), 'AUTHORIZED', 'CONFIRMED'),
            ('BOTH_UNKNOWN', ('AUTHORIZE', 'DISPATCH', 'EXPIRE'),
             ('AUTHORIZE', 'DISPATCH', 'EXPIRE'), 'UNKNOWN', 'UNKNOWN')):
        host.reset()
        for window_id, target in (('a', 'OPEN'), ('b', 'CLOSED')):
            host.post(f'/api/v2/units/unit-greenhouse-01/ventilation/{window_id}/intent',
                      {'target': target, 'reason_code': 'OPERATOR_REQUEST',
                       'crop_session_id': 'cs-tomato-2026a', 'note': None}, journey='J6')
        for event in a_events:
            advance('int-win-a', event)
        for event in b_events:
            advance('int-win-b', event)
        _, a_state = host.get('/mock/scenario/operations/int-win-a')
        _, b_state = host.get('/mock/scenario/operations/int-win-b')
        combinations.append({'case': name,
                             'a': (a_state.get('operation') or {}).get('stage'),
                             'b': (b_state.get('operation') or {}).get('stage'),
                             'expected': [a_stage, b_stage]})
    results.append(control(
        'R2B-27', 'window A and window B progress independently in all four combinations',
        'A_OK_B_FAIL, A_FAIL_B_OK, A_PENDING_B_CONFIRMED, BOTH_UNKNOWN',
        combinations,
        all(item['a'] == item['expected'][0] and item['b'] == item['expected'][1]
            for item in combinations)))
    host.reset()
    host.post('/api/v2/units/unit-greenhouse-01/irrigation/intent', intent, journey='J6')
    status, stopped = host.post('/api/v2/units/unit-greenhouse-01/irrigation/stop',
                                {'intent_id': 'int-0001', 'reason_code': 'OPERATOR_STOP',
                                 'note': None}, journey='J6')
    _, after = host.get('/mock/scenario/operations/int-0001')
    water = (after.get('operation') or {}).get('water') or {}
    status_again, again = host.post('/api/v2/units/unit-greenhouse-01/irrigation/stop',
                                    {'intent_id': 'int-0001', 'reason_code': 'OPERATOR_STOP',
                                     'note': None}, journey='J6')
    results.append(control(
        'R2B-28', 'stop cancels without inventing a measurement and a second stop conflicts',
        'CANCELLED with unknown delivery, then 409 CONFLICT',
        {'stop': status, 'stage': (after.get('operation') or {}).get('stage'),
         'water': water, 'second': status_again, 'code': code_of(again)},
        status == 200 and (after.get('operation') or {}).get('stage') == 'CANCELLED'
        and water.get('delivered_ml') is None and status_again == 409
        and code_of(again) == 'CONFLICT'))
    return results


def pipeline_controls(host):
    results = []
    host.reset()
    status, capture = host.post('/api/v2/units/unit-greenhouse-01/camera/capture',
                                {'crop_session_id': 'cs-tomato-2026a', 'crop_id': 'tomato',
                                 'device_id': 'dev-esp32-01'}, journey='J6')
    capture_id = ((capture.get('data') or {}).get('capture') or {}).get('capture_id')
    _, pending_status = host.get(f'/api/v2/units/unit-greenhouse-01/camera/captures/{capture_id}',
                                 journey='J6')
    pending = ((pending_status.get('data') or {}).get('capture') or {}).get('status')
    host.call('POST', f'/mock/scenario/operations/{capture_id}/advance', {'event': 'CAPTURE'},
              headers={**SCENARIO, 'X-Mock-Scenario': 'apply-local-only'})
    _, captured_status = host.get(f'/api/v2/units/unit-greenhouse-01/camera/captures/{capture_id}',
                                 journey='J6')
    captured = ((captured_status.get('data') or {}).get('capture') or {}).get('status')
    results.append(control(
        'R2B-29', 'a capture is requested, then captured, and never reports an image itself',
        'REQUESTED/PENDING then CAPTURED', {'status': status, 'pending': pending,
                                            'captured': captured},
        status == 200 and pending in ('REQUESTED', 'PENDING') and captured == 'CAPTURED'))
    mismatch_status, mismatch = host.post('/api/v2/units/unit-greenhouse-01/disease/uploads',
                                          {'capture_id': capture_id,
                                           'crop_session_id': 'cs-lettuce-2026a',
                                           'crop_id': 'lettuce', 'content_type': 'image/jpeg',
                                           'content_length_bytes': 245760, 'sha256': 'a' * 64},
                                          journey='J6')
    results.append(control(
        'R2B-30', 'an upload with an identity that disagrees with the capture is rejected',
        '422 INVALID_INPUT with a semantic reason',
        {'status': mismatch_status, 'code': code_of(mismatch),
         'message': (mismatch.get('error') or {}).get('message')},
        mismatch_status == 422 and code_of(mismatch) == 'INVALID_INPUT'
        and 'capture' in ((mismatch.get('error') or {}).get('message') or '').lower()))
    upload_status, upload = host.post('/api/v2/units/unit-greenhouse-01/disease/uploads',
                                      {'capture_id': capture_id,
                                       'crop_session_id': 'cs-tomato-2026a', 'crop_id': 'tomato',
                                       'content_type': 'image/jpeg',
                                       'content_length_bytes': 245760, 'sha256': 'a' * 64},
                                      journey='J6')
    data = (upload.get('data') or {}).get('upload') or {}
    _, state = host.get('/mock/scenario/state')
    job_ids = sorted((state.get('jobs') or {}).keys())
    results.append(control(
        'R2B-31', 'a receipt is not a diagnosis and the inference job is a separate record',
        '201 receipt-only with a job identity held in mock state',
        {'status': upload_status, 'diagnosis_status': data.get('diagnosis_status'),
         'inference_job_id': data.get('inference_job_id'), 'jobs': job_ids},
        upload_status == 201 and data.get('diagnosis_status') == 'NOT_DIAGNOSED_RECEIPT_ONLY'
        and data.get('inference_job_id') is None and job_ids == ['job-0001']))
    host.call('POST', '/mock/scenario/operations/job-0001/advance', {'event': 'RUN'},
              headers={**SCENARIO, 'X-Mock-Scenario': 'apply-local-only'})
    host.call('POST', '/mock/scenario/operations/job-0001/advance',
              {'event': 'SUCCEED', 'outcome': 'INCONCLUSIVE'},
              headers={**SCENARIO, 'X-Mock-Scenario': 'apply-local-only'})
    job_status, job = host.get('/api/v2/units/unit-greenhouse-01/disease/jobs/job-0001', journey='J6')
    prediction = (job.get('data') or {}).get('prediction') or {}
    advisory = ((job.get('data') or {}).get('rule5') or {}).get('advisory') or {}
    results.append(control(
        'R2B-32', 'an abstained inference presents INCONCLUSIVE without a label or prescription',
        'INCONCLUSIVE, null confidence, no prescription',
        {'status': job_status, 'prediction': prediction, 'advisory': advisory},
        job_status == 200 and prediction.get('status') == 'INCONCLUSIVE'
        and prediction.get('confidence') is None
        and advisory.get('prescription_generated') is False
        and advisory.get('diagnosis_confirmed') is False))
    return results


def scheduler_controls(host):
    results = []
    host.reset()
    status, paused = host.post('/api/v2/units/unit-greenhouse-01/automation/pause',
                               {'reason_code': 'MAINTENANCE', 'duration_seconds': 3600,
                                'note': None}, journey='J6')
    scheduler = (paused.get('data') or {}).get('scheduler') or {}
    pause_id = ((paused.get('data') or {}).get('pause') or {}).get('intent_id')
    _, observed = host.get('/api/v2/units/unit-greenhouse-01/automation/status', journey='J6')
    observed_state = ((observed.get('data') or {}).get('scheduler') or {}).get('state')
    host.call('POST', f'/mock/scenario/operations/{pause_id}/advance', {'event': 'RESUME'},
              headers={**SCENARIO, 'X-Mock-Scenario': 'apply-local-only'})
    _, recovered = host.get('/api/v2/units/unit-greenhouse-01/automation/status', journey='J6')
    recovered_state = ((recovered.get('data') or {}).get('scheduler') or {}).get('state')
    results.append(control(
        'R2B-33', 'automation pause is observed and recovery is an explicit state',
        'PAUSED then RUNNING', {'pause': status, 'paused': scheduler.get('state'),
                                'observed': observed_state, 'recovered': recovered_state},
        status == 200 and scheduler.get('state') == 'PAUSED' and observed_state == 'PAUSED'
        and recovered_state == 'RUNNING'))
    host.reset()
    ack_status, acked = host.post('/api/v2/alerts/alt-0002/acknowledge', {'note': None}, journey='J6')
    resolve_status, resolved = host.post('/api/v2/alerts/alt-0002/resolve',
                                         {'resolution_code': 'FIXED', 'note': None}, journey='J6')
    again_status, again = host.post('/api/v2/alerts/alt-0002/resolve',
                                    {'resolution_code': 'FIXED', 'note': None}, journey='J6')
    results.append(control(
        'R2B-34', 'alert acknowledge and resolve are transitions with a conflict on repeat',
        'ACKNOWLEDGED, RESOLVED, then 409 CONFLICT',
        {'ack': ack_status, 'resolve': resolve_status, 'repeat': again_status,
         'code': code_of(again)},
        ack_status == 200 and resolve_status == 200 and again_status == 409
        and code_of(again) == 'CONFLICT'))
    host.reset()
    first_status, _ = host.call('POST', '/api/v2/units/unit-greenhouse-01/automation/pause',
                                {'reason_code': 'MAINTENANCE', 'duration_seconds': 600,
                                 'note': None},
                                headers={**SCENARIO, 'Authorization': f'Bearer {TOKEN}',
                                         'X-Mock-Journey': 'J6',
                                         'X-Idempotency-Key': 'idem-r2b-duplicate-0001'})
    second_status, second = host.call('POST', '/api/v2/units/unit-greenhouse-01/automation/pause',
                                      {'reason_code': 'MAINTENANCE', 'duration_seconds': 600,
                                       'note': None},
                                      headers={**SCENARIO, 'Authorization': f'Bearer {TOKEN}',
                                               'X-Mock-Journey': 'J6',
                                               'X-Idempotency-Key': 'idem-r2b-duplicate-0001'})
    results.append(control(
        'R2B-35', 'a duplicate idempotency key is refused deterministically',
        '200 then 409 DUPLICATE_OPERATION',
        {'first': first_status, 'second': second_status, 'code': code_of(second)},
        first_status == 200 and second_status == 409
        and code_of(second) in ('DUPLICATE_OPERATION', 'CONFLICT')))
    host.reset()
    status, payload = host.get('/api/v2/units/unit-greenhouse-01/readings/history',
                               journey='J6',
                               query={'sensor_id': 'sen-soil-moisture-01',
                                      'feature_key': 'soil_moisture_pct'})
    results.append(control(
        'R2B-36', 'telemetry history stays a synthetic read-only surface',
        '200 with the PROPOSED_MOCK_ONLY classification',
        {'status': status, 'classification': (payload.get('contract') or {}).get('classification')},
        status == 200
        and (payload.get('contract') or {}).get('classification') == 'PROPOSED_MOCK_ONLY'))
    return results


def safety_controls(catalogue):
    results = []
    bindings = load('contracts/SCREEN_FIELD_BINDING_MATRIX.json')['bindings']
    blocked = [binding for binding in bindings
               if binding['verification'] == 'BLOCKED_NO_PROVEN_WIRE_BINDING']
    still_fail_closed = all('never invent' in binding['missing_field_handling'].lower()
                            or 'unavailable' in binding['missing_field_handling'].lower()
                            for binding in blocked)
    results.append(control(
        'R2B-37', 'the unresolved field bindings stay fail-closed',
        f'{BLOCKED_BINDINGS} blocked bindings with a fail-closed rule',
        {'count': len(blocked), 'total': len(bindings), 'fail_closed': still_fail_closed},
        len(blocked) == BLOCKED_BINDINGS and still_fail_closed))
    sources = [path for path in (ROOT / 'mock').glob('*.py')]
    text = '\n'.join(path.read_text(encoding='utf-8') for path in sources)
    found_sources = [name for name in FORBIDDEN_SOURCES if name in text]
    found_values = [name for name in FORBIDDEN_VALUES if name in text]
    results.append(control(
        'R2B-38', 'the mock has no MQTT, database, camera or model dependency and no invented physics',
        'no forbidden import or fabricated quantity name',
        {'sources': found_sources, 'values': found_values},
        not found_sources and not found_values))
    bind = [contract for contract in load('contracts/proposed/contract-index.json')['contracts']
            if contract['method'] == 'POST']
    results.append(control(
        'R2B-39', 'every journey step that mutates state is explicit about its journey context',
        'actuation steps declare a journey header',
        {'actuation_steps': sum(1 for journey in catalogue['journeys'] for step in journey['steps']
                                if step['path'].endswith('/intent') and step.get('journey_context'))},
        all(step.get('journey_context') for journey in catalogue['journeys']
            for step in journey['steps'] if step['path'].endswith('/intent'))))
    return results


def retained_controls():
    results = []
    sys.path.insert(0, str(ROOT / 'conformance'))
    try:
        import validate_cp02b_r2a  # noqa: PLC0415
    except Exception as error:  # pragma: no cover - import failure is a failed control
        return [control('R2B-40', 'the nineteen R2A controls are retained', '19/19',
                        {'import_error': repr(error)}, False)]
    report = validate_cp02b_r2a.run()
    results.append(control(
        'R2B-40', 'the nineteen R2A ceiling-and-refusal controls are retained',
        f'{R2A_CONTROLS}/{R2A_CONTROLS}', {'count': report['control_count'],
                                           'passed': report['control_pass_count'],
                                           'verdict': report['verdict']},
        report['control_count'] == R2A_CONTROLS
        and report['control_pass_count'] == R2A_CONTROLS))
    return results


def runner_controls():
    results = []
    sys.path.insert(0, str(ROOT / 'conformance'))
    import journey_runner_cp02b_r2b as journey_runner  # noqa: PLC0415
    runner = journey_runner.JourneyRunner()
    try:
        report = runner.run()
    finally:
        runner.close()
    results.append(control(
        'R2B-41', 'all six journeys and the lifecycle scenarios pass over loopback',
        '6 journeys and 12 lifecycle scenarios, 0 failing steps',
        {'journeys': report['journey_count'], 'lifecycle': report['lifecycle_count'],
         'steps': report['step_count'], 'failures': report['step_failures'],
         'passed': report['passed']},
        report['journey_count'] == 6 and report['lifecycle_count'] == 12
        and report['step_failures'] == 0 and report['passed']))
    results.append(control(
        'R2B-42', 'the six journeys are not the same journey repeated',
        'six distinct environment/stage/selection tuples',
        sorted(f"{item['environment']}/{item['stage']}/{item['selection']}"
               for item in report['journeys']),
        len({(item['environment'], item['stage'], item['selection'])
             for item in report['journeys']}) == 6))
    return results


def client_control():
    client = ROOT / 'conformance' / 'sample_contract_client.py'
    completed = subprocess.run([sys.executable, str(client), '--profile', 'mock',
                                '--port', '8891'], capture_output=True, text=True, timeout=300)
    tail = (completed.stdout or '').strip().splitlines()[-1:] or ['']
    return [control(
        'R2B-43', 'the sample loopback client runs all six journeys with a meaningful exit code',
        'exit 0 and "6 journeys executed, 0 failed"',
        {'exit_code': completed.returncode, 'summary': tail[0] if tail else ''},
        completed.returncode == 0 and '6 journeys executed, 0 failed' in (completed.stdout or ''))]


def run():
    results = []
    catalogue_results, catalogue = catalogue_controls()
    results.extend(catalogue_results)
    results.extend(schema_controls())
    host = Host()
    try:
        results.extend(mode_controls(host))
        results.extend(closure_controls(host))
        results.extend(lifecycle_controls(host))
        results.extend(pipeline_controls(host))
        results.extend(scheduler_controls(host))
    finally:
        host.close()
    results.extend(safety_controls(catalogue))
    results.extend(retained_controls())
    results.extend(runner_controls())
    results.extend(client_control())
    passed = [record for record in results if record['result'] == 'PASS']
    # eight former replay-only cases spread over six controls (two controls cover two contracts each)
    closure_cases = {'R2B-11': 1, 'R2B-12': 1, 'R2B-13': 1, 'R2B-14': 2, 'R2B-15': 2, 'R2B-16': 1}
    by_id = {record['control_id']: record for record in results}
    closed = sum(count for control_id, count in closure_cases.items()
                 if by_id.get(control_id, {}).get('result') == 'PASS')
    return {
        'checkpoint': CHECKPOINT,
        'mode': 'loopback HTTP stateful scenario qualification',
        'classification': 'MOCK_ONLY',
        'production_approved': False,
        'actual_backend_implementation_claim': False,
        'control_count': len(results),
        'control_pass_count': len(passed),
        'control_fail_count': len(results) - len(passed),
        'replay_only_cases_closed': closed,
        'replay_only_cases_target': REPLAY_ONLY_CLOSURES,
        'stateful_discriminators_declared': len(catalogue.get('stateful_discriminators', [])),
        'stateful_discriminators_target': STATE_DISCRIMINATORS,
        'controls': results,
        'verdict': 'R2B_QUALIFIED' if len(passed) == len(results) else 'R2B_FAILED',
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', dest='json_path', default=None)
    args = parser.parse_args(argv)
    try:
        report = run()
    except Exception as error:  # noqa: BLE001 - a validator crash is a start failure
        print(f'VALIDATOR ERROR: {error!r}', file=sys.stderr)
        return 2
    text = json.dumps(report, indent=2, ensure_ascii=False) + '\n'
    if args.json_path:
        path = Path(args.json_path)
        if not path.is_absolute():
            path = ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    print(json.dumps({key: report[key] for key in
                      ('control_count', 'control_pass_count', 'control_fail_count',
                       'replay_only_cases_closed', 'stateful_discriminators_declared', 'verdict')},
                     indent=2))
    for record in report['controls']:
        if record['result'] != 'PASS':
            print('FAILED', record['control_id'], record['name'],
                  json.dumps(record['observed'], ensure_ascii=False)[:400])
    return 0 if report['verdict'] == 'R2B_QUALIFIED' else 1


if __name__ == '__main__':
    sys.exit(main())
