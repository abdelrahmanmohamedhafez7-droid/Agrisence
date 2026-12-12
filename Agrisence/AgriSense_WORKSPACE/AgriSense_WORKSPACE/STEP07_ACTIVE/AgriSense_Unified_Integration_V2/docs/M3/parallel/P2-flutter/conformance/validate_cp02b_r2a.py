"""CP02B-R2A semantic negative controls (19 controls) against the loopback mock adapter.

Each control states what must *not* happen, executes the attempt over HTTP or against the exact
validation function the adapter uses before it sends anything, and records the observation. A
control passes only when the intended refusal is produced by the intended layer.

    python conformance/validate_cp02b_r2a.py [--output evidence/cp02b-r2a/negative-controls.json]
"""
from __future__ import annotations

import argparse
import copy
import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
sys.path.insert(0, str(ROOT / 'mock'))
import server as mock_server  # noqa: E402

CHECKPOINT = 'P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION'
TOKEN = 'Bearer mock-access-token-0001'
BASE_HEADERS = {'x-request-id': 'req-00000001', 'authorization': TOKEN}
DIAGNOSIS_KEYS = ('prediction', 'label', 'confidence', 'diagnosis', 'disease', 'model_version')


class Env:
    def __init__(self, base):
        self.base = base
        self.fixtures = mock_server.FIXTURES
        self.contracts = mock_server.BY_ID

    def call(self, path, method='GET', headers=None, body=None, raw=None, content_type=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        request_headers = dict(headers or {})
        if data is not None:
            request_headers.setdefault('Content-Type', content_type or 'application/json')
        elif content_type:
            request_headers['Content-Type'] = content_type
        try:
            response = urlopen(Request(self.base + path, data=data, headers=request_headers,
                                       method=method), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
        try:
            return response.status, json.loads(payload)
        except ValueError:  # pragma: no cover
            return response.status, {'raw': payload.decode('utf-8', 'replace')}

    def reset(self):
        self.call('/mock/reset', 'POST', {'X-Mock-Reset': 'reset-local-only'})

    def fixture(self, fixture_id):
        return self.fixtures[fixture_id]

    def contract(self, contract_id):
        return self.contracts[contract_id]


def ok(control_id, name, expected, observed, **extra):
    return {'control_id': control_id, 'name': name, 'expected': expected, 'observed': observed,
            'result': 'PASS', **extra}


def bad(control_id, name, expected, observed, **extra):
    return {'control_id': control_id, 'name': name, 'expected': expected, 'observed': observed,
            'result': 'FAIL', **extra}


# --------------------------------------------------------------------------- controls


def ctl_01_unsafe_bind(env):
    """1. A non-loopback bind is refused before a socket is opened."""
    name = 'unsafe bind refused'
    process = subprocess.run([sys.executable, str(ROOT / 'mock/server.py'), '--host', '0.0.0.0',
                              '--port', '8799'], capture_output=True, text=True, timeout=20)
    expected = 'non-zero exit and a loopback requirement on stderr'
    observed = {'exit_code': process.returncode, 'stderr': (process.stderr or '').strip()[-160:]}
    if process.returncode != 0 and '127.0.0.1' in process.stderr:
        return ok('CTL-01', name, expected, observed)
    return bad('CTL-01', name, expected, observed)


def ctl_02_unknown_route(env):
    """2. An unregistered path never reaches a contract handler."""
    name = 'unknown route refused'
    status, body = env.call('/api/v2/production/units/unit-greenhouse-01/ventilation/a/intent',
                            'POST', BASE_HEADERS, {'target': 'OPEN'})
    expected = '404 UNKNOWN_ROUTE in the mock protocol schema, no contract envelope, no live fallback'
    observed = {'status': status, 'code': body.get('error', {}).get('code'),
                'protocol_schema': body.get('mock_protocol', {}).get('protocol_schema_id'),
                'live_fallback_used': body.get('provenance', {}).get('live_fallback_used'),
                'contract_envelope': 'contract' in body}
    if (status == 404 and observed['code'] == 'UNKNOWN_ROUTE'
            and observed['protocol_schema'] == mock_server.PROTOCOL_SCHEMA_ID
            and observed['live_fallback_used'] is False
            and observed['contract_envelope'] is False):
        return ok('CTL-02', name, expected, observed)
    return bad('CTL-02', name, expected, observed)


def ctl_03_wrong_method(env):
    """3. A registered path with an unregistered method is refused, not dispatched."""
    name = 'wrong method refused'
    status, body = env.call('/api/v2/farms', 'DELETE', BASE_HEADERS)
    expected = '405 METHOD_NOT_ALLOWED listing the registered methods'
    observed = {'status': status, 'code': body.get('error', {}).get('code'),
                'details': body.get('error', {}).get('details')}
    if status == 405 and observed['code'] == 'METHOD_NOT_ALLOWED' and observed['details']:
        return ok('CTL-03', name, expected, observed)
    return bad('CTL-03', name, expected, observed)


def ctl_04_malformed_json(env):
    """4. A malformed body is refused with the contract's own validated error envelope."""
    name = 'malformed JSON refused with the contract error schema'
    status, body = env.call('/api/v2/auth/login', 'POST', {}, raw=b'{"identifier":')
    expected = '422 INVALID_INPUT, contract-specific envelope for G01-AUTH-LOGIN-V1'
    observed = {'status': status, 'code': body.get('error', {}).get('code'),
                'contract_id': body.get('contract', {}).get('contract_id'),
                'category': body.get('error', {}).get('category'),
                'pointer': (body.get('error', {}).get('details') or [{}])[0].get('pointer')}
    if (status == 422 and observed['code'] == 'INVALID_INPUT'
            and observed['contract_id'] == 'G01-AUTH-LOGIN-V1'
            and observed['category'] == 'VALIDATION'):
        return ok('CTL-04', name, expected, observed)
    return bad('CTL-04', name, expected, observed)


def ctl_05_unsupported_content_type(env):
    """5. A non-JSON content type is refused before the body is interpreted."""
    name = 'unsupported content type refused'
    status, body = env.call('/api/v2/auth/login', 'POST', {}, raw=b'{"identifier":"x"}',
                            content_type='text/plain')
    expected = '422 INVALID_INPUT naming the content type, or 415 in the protocol schema'
    observed = {'status': status, 'code': body.get('error', {}).get('code'),
                'pointer': (body.get('error', {}).get('details') or [{}])[0].get('pointer')}
    if status in (415, 422) and observed['code'] in ('INVALID_INPUT', 'UNSUPPORTED_MEDIA_TYPE'):
        return ok('CTL-05', name, expected, observed)
    return bad('CTL-05', name, expected, observed)


def ctl_06_missing_property(env):
    """6. A body that omits a required property is refused with a precise pointer."""
    name = 'missing required property refused'
    status, body = env.call('/api/v2/auth/login', 'POST', {}, {})
    expected = '422 INVALID_INPUT with the missing property named in the pointer'
    observed = {'status': status, 'code': body.get('error', {}).get('code'),
                'pointer': (body.get('error', {}).get('details') or [{}])[0].get('pointer'),
                'issue': (body.get('error', {}).get('details') or [{}])[0].get('issue')}
    if (status == 422 and observed['code'] == 'INVALID_INPUT'
            and isinstance(observed['pointer'], str) and observed['pointer'].startswith('/body/')):
        return ok('CTL-06', name, expected, observed)
    return bad('CTL-06', name, expected, observed)


def ctl_07_wrong_response_type(env):
    """7. A recorded payload whose type contradicts its schema is never sent."""
    name = 'wrong response type refused before send'
    fixture = env.fixture('G02-VENT-INTENT-V1__success__happy_path')
    corrupted = copy.deepcopy(fixture['response']['body'])
    corrupted['data']['window']['execution_authority'] = 'SERVER'
    pointer, message = mock_server.response_violation(fixture['schema_refs']['response'], corrupted)
    expected = 'the strict validator reports a violation, so the adapter refuses to send'
    observed = Quality = {'pointer': pointer, 'message': message,
                          'clean_fixture_pointer':
                              mock_server.response_violation(fixture['schema_refs']['response'],
                                                             fixture['response']['body'])[0]}
    if pointer is not None and observed['clean_fixture_pointer'] is None:
        return ok('CTL-07', name, expected, observed)
    return bad('CTL-07', name, expected, observed)


def ctl_08_impossible_timestamp(env):
    """8. Impossible and non-UTC timestamps are refused."""
    name = 'impossible timestamp refused'
    fixture = env.fixture('G02-VENT-INTENT-V1__success__happy_path')
    results = {}
    for label, value in (('february_31', '2026-02-31T09:00:00Z'),
                         ('hour_25', '2026-12-12T25:00:00Z'),
                         ('non_utc_offset', '2026-12-12T09:00:00+02:00'),
                         ('no_z_suffix', '2026-12-12T09:00:00')):
        corrupted = copy.deepcopy(fixture['response']['body'])
        corrupted['data']['window']['expires_at_utc'] = value
        results[label] = mock_server.response_violation(fixture['schema_refs']['response'], corrupted)[0]
    expected = 'every substituted timestamp is rejected by the response schema'
    observed = {'pointers': results}
    if all(pointer is not None for pointer in results.values()):
        return ok('CTL-08', name, expected, observed)
    return bad('CTL-08', name, expected, observed)


def ctl_09_unauthorized_scope(env):
    """9. A unit outside the synthetic session scope is refused."""
    name = 'unauthorized unit scope refused'
    status, body = env.call('/api/v2/units/unit-other-99/devices', 'GET', BASE_HEADERS)
    expected = '403 UNAUTHORIZED_SCOPE for the catalogue unit owned by another farm'
    observed = {'status': status, 'code': body.get('error', {}).get('code'),
                'pointer': (body.get('error', {}).get('details') or [{}])[0].get('pointer')}
    if status == 403 and observed['code'] == 'UNAUTHORIZED_SCOPE':
        return ok('CTL-09', name, expected, observed)
    return bad('CTL-09', name, expected, observed)


def ctl_10_wrong_path_param(env):
    """10. A path parameter that cannot be a resource identifier is refused as invalid input."""
    name = 'malformed path parameter refused'
    status, body = env.call('/api/v2/units/unit-/devices', 'GET', BASE_HEADERS)
    expected = '422 INVALID_INPUT, not a resource lookup and not a 200'
    observed = {'status': status, 'code': body.get('error', {}).get('code'),
                'pointer': (body.get('error', {}).get('details') or [{}])[0].get('pointer')}
    if status == 422 and observed['code'] == 'INVALID_INPUT':
        return ok('CTL-10', name, expected, observed)
    return bad('CTL-10', name, expected, observed)


def ctl_11_duplicate_and_conflict(env):
    """11. A repeated idempotency key is refused deterministically, twice, with distinct codes."""
    name = 'duplicate and conflicting operations refused'
    env.reset()
    vent = {'target': 'OPEN', 'reason_code': 'OPERATOR_REQUEST',
            'crop_session_id': 'cs-tomato-2026a', 'note': None}
    pump = {'crop_session_id': 'cs-tomato-2026a', 'trigger': 'MANUAL', 'requested_volume_ml': 1500,
            'reason_code': 'OPERATOR_REQUEST', 'note': None}
    key = 'idem-00000001'
    headers = dict(BASE_HEADERS, **{'X-Mock-Journey': 'J6', 'x-idempotency-key': key})
    first = env.call('/api/v2/units/unit-greenhouse-01/ventilation/a/intent', 'POST', headers, vent)
    second = env.call('/api/v2/units/unit-greenhouse-01/ventilation/a/intent', 'POST', headers, vent)
    third = env.call('/api/v2/units/unit-greenhouse-01/irrigation/intent', 'POST', headers, pump)
    env.reset()
    observed = {'first': [first[0], first[1].get('error', {}).get('code')],
                'duplicate': [second[0], second[1].get('error', {}).get('code')],
                'conflict': [third[0], third[1].get('error', {}).get('code')]}
    expected = '200 then 409 DUPLICATE_OPERATION then 409 CONFLICT'
    if (observed['first'] == [200, None] and observed['duplicate'] == [409, 'DUPLICATE_OPERATION']
            and observed['conflict'] == [409, 'CONFLICT']):
        return ok('CTL-11', name, expected, observed)
    return bad('CTL-11', name, expected, observed)


def ctl_12_preplant_actuation(env):
    """12. A pre-planting journey exposes no actuation."""
    name = 'pre-planting actuation refused'
    body = {'crop_session_id': 'cs-tomato-2026a', 'trigger': 'MANUAL', 'requested_volume_ml': 1500,
            'reason_code': 'OPERATOR_REQUEST', 'note': None}
    status, payload = env.call('/api/v2/units/unit-greenhouse-01/irrigation/intent', 'POST',
                               dict(BASE_HEADERS, **{'X-Mock-Journey': 'J4',
                                                     'x-idempotency-key': 'idem-00000012'}), body)
    expected = '403 UNAUTHORIZED_SCOPE citing the pre-planting journey, never a 200 intent'
    observed = {'status': status, 'code': payload.get('error', {}).get('code'),
                'issue': (payload.get('error', {}).get('details') or [{}])[0].get('issue')}
    if status == 403 and observed['code'] == 'UNAUTHORIZED_SCOPE' \
            and 'pre-planting' in (observed['issue'] or ''):
        return ok('CTL-12', name, expected, observed)
    return bad('CTL-12', name, expected, observed)


def ctl_13_open_field_ventilation(env):
    """13. An open-field unit exposes no window actuation."""
    name = 'open-field ventilation refused'
    body = {'target': 'OPEN', 'reason_code': 'OPERATOR_REQUEST',
            'crop_session_id': 'cs-tomato-2026a', 'note': None}
    status, payload = env.call('/api/v2/units/unit-open-field-01/ventilation/a/intent', 'POST',
                               dict(BASE_HEADERS, **{'X-Mock-Journey': 'J3',
                                                     'x-idempotency-key': 'idem-00000013'}), body)
    expected = '403 UNAUTHORIZED_SCOPE citing the missing greenhouse capability'
    observed = {'status': status, 'code': payload.get('error', {}).get('code'),
                'issue': (payload.get('error', {}).get('details') or [{}])[0].get('issue')}
    if status == 403 and observed['code'] == 'UNAUTHORIZED_SCOPE' \
            and 'open-field' in (observed['issue'] or ''):
        return ok('CTL-13', name, expected, observed)
    return bad('CTL-13', name, expected, observed)


def ctl_14_window_identity_mismatch(env):
    """14. A request for window B can never be answered by the window A fixture."""
    name = 'window identity mismatch refused'
    fixture = env.fixture('G02-VENT-INTENT-V1__success__happy_path')
    body = fixture['request']['body']
    status, payload = env.call('/api/v2/units/unit-greenhouse-01/ventilation/b/intent', 'POST',
                               dict(BASE_HEADERS, X_Mock_Journey='J6',
                                    **{'X-Mock-Fixture': fixture['fixture_id'],
                                       'X-Mock-Journey': 'J6'}),
                               body)
    expected = '422 FIXTURE_INPUT_MISMATCH, no window A payload under a window B path'
    observed = {'status': status, 'code': payload.get('error', {}).get('code'),
                'fixture_id': fixture['fixture_id'], 'declared_window': 'a', 'requested_window': 'b'}
    if status == 422 and observed['code'] == 'FIXTURE_INPUT_MISMATCH':
        return ok('CTL-14', name, expected, observed)
    return bad('CTL-14', name, expected, observed)


def ctl_15_coupled_windows_false_success(env):
    """15. A single-window intent can never be recorded as a coupled A/B success."""
    name = 'coupled window A/B false success refused'
    fixture = env.fixture('G02-VENT-INTENT-V1__success__happy_path')
    coupled = copy.deepcopy(fixture['response']['body'])
    coupled['data']['window']['window_id'] = 'b'
    coupled['data']['window']['coupled_window'] = {'window_id': 'b', 'requested_target': 'OPEN'}
    violations = mock_server.identity_violations(env.contract('G02-VENT-INTENT-V1'), fixture,
                                                 fixture['request'])
    corrupted = mock_server.response_violation(fixture['schema_refs']['response'], coupled)
    expected = ('the recorded fixture passes its identity rules, and a rewritten window identity is '
                'rejected rather than served')
    observed = {'recorded_violations': violations, 'corrupted_pointer': corrupted[0],
                'corrupted_message': corrupted[1]}
    if not violations and corrupted[0] is not None:
        return ok('CTL-15', name, expected, observed)
    return bad('CTL-15', name, expected, observed)


def ctl_16_capture_identity_mismatch(env):
    """16. A capture status request for an unknown capture is refused, and the served capture echoes."""
    name = 'capture identity mismatch refused'
    status, payload = env.call('/api/v2/units/unit-greenhouse-01/camera/captures/cap-9999', 'GET',
                               BASE_HEADERS)
    happy_status, happy = env.call('/api/v2/units/unit-greenhouse-01/camera/captures/cap-0001', 'GET',
                                   BASE_HEADERS)
    served_capture = (((happy.get('data') or {}).get('capture') or {}).get('capture_id')
                      if happy_status == 200 else None)
    expected = '404 RESOURCE_NOT_FOUND for cap-9999 and cap-0001 echoed for cap-0001'
    observed = {'status': status, 'code': payload.get('error', {}).get('code'),
                'happy_status': happy_status, 'served_capture_id': served_capture}
    if (status == 404 and observed['code'] == 'RESOURCE_NOT_FOUND'
            and happy_status == 200 and served_capture == 'cap-0001'):
        return ok('CTL-16', name, expected, observed)
    return bad('CTL-16', name, expected, observed)


def ctl_17_receipt_not_diagnosis(env):
    """17. Actuation and capture receipts never carry a diagnosis."""
    name = 'receipt is not a diagnosis'
    receipts = {}
    for contract_id in ('G03-CAMERA-CAPTURE-V1', 'G03-IMAGE-UPLOAD-V1'):
        fixture = env.fixture(f'{contract_id}__success__happy_path')
        data = fixture['response']['body'].get('data', {})
        receipts[contract_id] = sorted(key for key in DIAGNOSIS_KEYS if key in data)
    job = env.fixture('G03-DISEASE-JOB-V1__success__happy_path')['response']['body']['data']
    pending = env.fixture('G03-DISEASE-JOB-V1__pending__pending_operation')['response']['body']['data']
    expected = ('no diagnosis keys on any receipt, a diagnosis only on the disease-job contract, and '
                'no classification while the job is not finished')
    observed = {'receipt_diagnosis_keys': receipts,
                'job_keys': sorted(job),
                'job_prediction_classified': (job.get('prediction') or {}).get('status'),
                'pending_state': (pending.get('job') or {}).get('state'),
                'pending_prediction': pending.get('prediction'),
                'pending_diagnosis_confirmed': (((pending.get('rule5') or {}).get('advisory')
                                                 or {}).get('diagnosis_confirmed'))}
    if (not any(receipts.values())
            and observed['job_prediction_classified'] == 'CLASSIFIED'
            and observed['pending_state'] in ('QUEUED', 'RUNNING')
            and observed['pending_prediction'] is None
            and observed['pending_diagnosis_confirmed'] is False):
        return ok('CTL-17', name, expected, observed)
    return bad('CTL-17', name, expected, observed)


def ctl_18_proposed_marked_live(env):
    """18. A payload that claims production approval is never sent."""
    name = 'proposed payload marked live refused'
    fixture = env.fixture('G01-FARMS-LIST-V1__success__happy_path')
    corrupted = copy.deepcopy(fixture['response']['body'])
    corrupted['contract']['classification'] = 'LIVE_PRODUCTION'
    pointer, message = mock_server.response_violation(fixture['schema_refs']['response'], corrupted)
    status, served = env.call('/api/v2/farms', 'GET', BASE_HEADERS)
    expected = ('the classification override is a schema violation and every served payload stays '
                'PROPOSED_MOCK_ONLY with production_approved false')
    observed = {'corrupted_pointer': pointer, 'corrupted_message': message,
                'served_classification': (served.get('contract') or {}).get('classification'),
                'served_production_approved': (served.get('contract') or {}).get('production_approved')}
    if (pointer is not None
            and observed['served_classification'] == 'PROPOSED_MOCK_ONLY'
            and observed['served_production_approved'] is False):
        return ok('CTL-18', name, expected, observed)
    return bad('CTL-18', name, expected, observed)


def ctl_19_unapproved_production_exposure(env):
    """19. No surface exposes or claims a production backend."""
    name = 'unapproved production exposure refused'
    health_status, health = env.call('/mock/health')
    probes = {}
    for path in ('/api/v2/internal/db/units', '/api/v1/units/unit-greenhouse-01/devices',
                 '/api/v2/production/config'):
        status, payload = env.call(path, 'GET', BASE_HEADERS)
        probes[path] = [status, payload.get('error', {}).get('code'),
                        payload.get('provenance', {}).get('live_fallback_used')]
    expected = ('health reports MOCK_ONLY with no production approval or live fallback, and every '
                'production-shaped path is an unknown route with live_fallback_used false')
    observed = {'health': {key: health.get(key) for key in
                           ('environment', 'mode', 'production_approved',
                            'actual_backend_implementation_claim', 'live_fallback', 'bind')},
                'probes': probes}
    if (health_status == 200 and observed['health']['environment'] == 'MOCK_ONLY'
            and observed['health']['production_approved'] is False
            and observed['health']['live_fallback'] is False
            and all(value[0] == 404 and value[1] == 'UNKNOWN_ROUTE' and value[2] is False
                    for value in probes.values())):
        return ok('CTL-19', name, expected, observed)
    return bad('CTL-19', name, expected, observed)


CONTROLS = (
    ('CTL-01', 'unsafe bind refused', ctl_01_unsafe_bind),
    ('CTL-02', 'unknown route refused', ctl_02_unknown_route),
    ('CTL-03', 'wrong method refused', ctl_03_wrong_method),
    ('CTL-04', 'malformed JSON refused', ctl_04_malformed_json),
    ('CTL-05', 'unsupported content type refused', ctl_05_unsupported_content_type),
    ('CTL-06', 'missing required property refused', ctl_06_missing_property),
    ('CTL-07', 'wrong response type refused', ctl_07_wrong_response_type),
    ('CTL-08', 'impossible timestamp refused', ctl_08_impossible_timestamp),
    ('CTL-09', 'unauthorized scope refused', ctl_09_unauthorized_scope),
    ('CTL-10', 'wrong path parameter refused', ctl_10_wrong_path_param),
    ('CTL-11', 'duplicate and conflicting operations refused', ctl_11_duplicate_and_conflict),
    ('CTL-12', 'pre-planting actuation refused', ctl_12_preplant_actuation),
    ('CTL-13', 'open-field ventilation refused', ctl_13_open_field_ventilation),
    ('CTL-14', 'window identity mismatch refused', ctl_14_window_identity_mismatch),
    ('CTL-15', 'coupled window A/B false success refused', ctl_15_coupled_windows_false_success),
    ('CTL-16', 'capture identity mismatch refused', ctl_16_capture_identity_mismatch),
    ('CTL-17', 'receipt is not a diagnosis', ctl_17_receipt_not_diagnosis),
    ('CTL-18', 'proposed payload marked live refused', ctl_18_proposed_marked_live),
    ('CTL-19', 'unapproved production exposure refused', ctl_19_unapproved_production_exposure),
)


def free_port():
    probe = socket.socket()
    probe.bind(('127.0.0.1', 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def run():
    port = free_port()
    process = subprocess.Popen([sys.executable, str(ROOT / 'mock/server.py'), '--host', '127.0.0.1',
                                '--port', str(port)], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    base = f'http://127.0.0.1:{port}'
    env = Env(base)
    results = []
    try:
        for _ in range(200):
            if process.poll() is not None:  # pragma: no cover
                raise RuntimeError('mock exited during startup: ' + (process.stderr.read() or ''))
            try:
                if env.call('/mock/health')[0] == 200:
                    break
            except (URLError, ConnectionError, OSError):
                time.sleep(0.05)
        else:  # pragma: no cover
            raise RuntimeError('mock did not start')
        for control_id, name, function in CONTROLS:
            env.reset()
            try:
                results.append(function(env))
            except Exception as error:  # pragma: no cover - a raised control is a failed control
                results.append(bad(control_id, name, 'a recorded observation',
                                   {'exception': repr(error)}))
    finally:
        process.terminate()
        exit_code = process.wait(timeout=10)
    passed = [record for record in results if record['result'] == 'PASS']
    report = {
        'checkpoint': CHECKPOINT,
        'mode': 'loopback HTTP ceiling-and-refusal controls',
        'control_count': len(results),
        'control_pass_count': len(passed),
        'control_fail_count': len(results) - len(passed),
        'server_exit_code': exit_code,
        'controls': results,
        'verdict': 'CONTROLS_PASS' if len(passed) == len(results) else 'CONTROLS_FAILED',
    }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=None)
    args = parser.parse_args(argv)
    report = run()
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        output = Path(args.output)
        if not output.is_absolute():
            output = ROOT / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding='utf-8')
    print(json.dumps({key: report[key] for key in
                      ('control_count', 'control_pass_count', 'control_fail_count', 'verdict')},
                     indent=2))
    for record in report['controls']:
        if record['result'] != 'PASS':
            print('FAILED', record['control_id'], record['name'], json.dumps(record['observed'])[:300])
    return 0 if report['verdict'] == 'CONTROLS_PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
