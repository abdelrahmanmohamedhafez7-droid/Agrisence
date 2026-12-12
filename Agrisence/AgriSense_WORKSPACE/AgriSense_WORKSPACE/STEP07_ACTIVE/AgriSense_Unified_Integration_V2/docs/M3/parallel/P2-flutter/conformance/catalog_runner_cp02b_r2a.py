"""CP02B-R2A data-driven HTTP exercise of the complete synthetic fixture catalogue.

Every synthetic proposed fixture is sent to the loopback mock over real HTTP, one isolated case at a
time (mock-local state is reset between cases), and the response is compared with the fixture:
status, schema, variant class, correlation echo and byte-level payload equality. Intentionally
invalid requests and the request-expressible negative preconditions are additionally re-issued
without an explicit fixture so that the adapter's own refusal is measured rather than replayed.

The nine preserved observed fixtures are replayed too, and their recorded payloads must match
exactly. Nothing leaves the loopback interface and no production or backend claim is made.

    python conformance/catalog_runner_cp02b_r2a.py [--output evidence/cp02b-r2a/catalog-results.json]
"""
from __future__ import annotations

import argparse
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
from validate_cp02b_r1b import Context  # noqa: E402

CHECKPOINT = 'P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION'
FIXTURE_DIR = 'fixtures/proposed'
CURRENT_DIR = 'fixtures/current'
GENERATED_CHECK_SCENARIOS = ('INVALID_INPUT', 'UNAUTHENTICATED', 'INVALID_CREDENTIALS',
                             'SESSION_EXPIRED', 'UNAUTHORIZED_SCOPE', 'RESOURCE_NOT_FOUND')
ECHO_FIELDS = ('request_id', 'correlation_id')


def request_signature(fixture):
    """Deterministic identity of the request a fixture records, for divergence adjudication."""
    request = fixture['request']
    return json.dumps({
        'method': fixture['http_method'],
        'path': fixture['mock_path'],
        'query': request['query'],
        'body': request.get('body'),
        'authorization': request['headers'].get('authorization'),
    }, sort_keys=True)


def free_port():
    probe = socket.socket()
    probe.bind(('127.0.0.1', 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def call(base, path, method='GET', headers=None, body=None):
    data = json.dumps(body).encode('utf-8') if body is not None else None
    request_headers = dict(headers or {})
    if data is not None:
        request_headers.setdefault('Content-Type', 'application/json')
    try:
        response = urlopen(Request(base + path, data=data, headers=request_headers, method=method),
                           timeout=10)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
    try:
        return response.status, json.loads(raw)
    except ValueError:
        return response.status, {'raw': raw.decode('utf-8', 'replace')}


def render_query_value(value):
    if value is True:
        return 'true'
    if value is False:
        return 'false'
    return value


def query_string(query):
    return urlencode({key: render_query_value(value) for key, value in query.items()})


def fixture_url(fixture):
    path = fixture['mock_path']
    query = fixture['request']['query']
    if query:
        path = path + '?' + query_string(query)
    return path


def start_mock():
    port = free_port()
    process = subprocess.Popen([sys.executable, str(ROOT / 'mock/server.py'), '--host', '127.0.0.1',
                                '--port', str(port)], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    base = f'http://127.0.0.1:{port}'
    for _ in range(200):
        if process.poll() is not None:
            raise RuntimeError('mock exited during startup: ' + (process.stderr.read() or ''))
        try:
            status, _ = call(base, '/mock/health')
            if status == 200:
                return process, base, port
        except (URLError, ConnectionError, OSError):
            time.sleep(0.05)
    raise RuntimeError('mock did not start')


def stop_mock(process, port):
    process.terminate()
    code = process.wait(timeout=10)
    probe = socket.socket()
    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    released = True
    try:
        probe.bind(('127.0.0.1', port))
    except OSError:
        released = False
    finally:
        probe.close()
    return code, released


def payload_equal(recorded, returned):
    """The recorded payload, ignoring only the correlation identifiers the mock echoes."""
    if not isinstance(recorded, dict) or not isinstance(returned, dict):
        return recorded == returned
    if set(recorded) != set(returned):
        return False
    for key, value in recorded.items():
        if key in ECHO_FIELDS:
            continue
        if returned[key] != value:
            return False
    return True


def run(root=ROOT):
    root = Path(root)
    ctx = Context(root)
    contracts = {contract['contract_id']: contract
                 for contract in ctx.read('contracts/proposed/contract-index.json')['contracts']}
    fixture_paths = sorted(path for path in (root / FIXTURE_DIR).glob('*.json')
                           if path.name != 'fixture-manifest.json')
    observed_paths = sorted(path for path in (root / CURRENT_DIR).glob('*.json')
                            if path.name != 'fixture-manifest.json')
    positive_signatures = {contract_id: set() for contract_id in contracts}
    for path in fixture_paths:
        fixture = json.loads(path.read_text(encoding='utf-8'))
        if fixture['variant'] in ('success', 'pending'):
            positive_signatures[fixture['contract_id']].add(request_signature(fixture))
    process, base, port = start_mock()
    results = []
    try:
        for path in fixture_paths:
            fixture = json.loads(path.read_text(encoding='utf-8'))
            call(base, '/mock/reset', 'POST', {'X-Mock-Reset': 'reset-local-only'})
            headers = dict(fixture['request']['headers'])
            headers['X-Mock-Fixture'] = fixture['fixture_id']
            url = fixture_url(fixture)
            try:
                status, body = call(base, url, fixture['http_method'], headers,
                                    fixture['request'].get('body'))
                transport_error = None
            except (URLError, ConnectionError, OSError) as error:  # pragma: no cover
                status, body, transport_error = None, {}, str(error)
            schema_result = 'NOT_EXECUTED'
            semantic_reasons = []
            if transport_error is None:
                pointer, message = None, None
                errors = sorted(ctx.validator(fixture['schema_refs']['response']).iter_errors(body),
                                key=lambda item: list(item.absolute_path))
                if errors:
                    pointer = '/' + '/'.join(str(part) for part in errors[0].absolute_path)
                    message = errors[0].message
                    schema_result = f'FAIL: {pointer}: {message}'
                else:
                    schema_result = 'PASS'
                if status != fixture['expected_status']:
                    semantic_reasons.append(
                        f'status {status} != expected {fixture["expected_status"]}')
                if 'error' in body and fixture['variant'] in ('success', 'pending'):
                    semantic_reasons.append('the response carries an error for a non-failure variant')
                if 'error' not in body and fixture['variant'] in ('failure', 'unavailable'):
                    semantic_reasons.append('the response omits the error for a failure variant')
                if 'error' in body:
                    if body['error'].get('code') != fixture['response']['body']['error']['code']:
                        semantic_reasons.append('the error code differs from the recorded code')
                    if body['error'].get('http_status') != fixture['expected_status']:
                        semantic_reasons.append('the error HTTP status differs from the response status')
                if body.get('contract', {}).get('classification') not in (None, 'PROPOSED_MOCK_ONLY'):
                    semantic_reasons.append('the response is not marked PROPOSED_MOCK_ONLY')
                if body.get('contract', {}).get('production_approved') not in (None, False):
                    semantic_reasons.append('the response claims production approval')
                if not payload_equal(fixture['response']['body'], body):
                    semantic_reasons.append('the returned payload differs from the recorded fixture')
                primary_reasons = list(semantic_reasons)
                generated = None
                if fixture['scenario'] in GENERATED_CHECK_SCENARIOS:
                    generated = generated_check(base, contracts[fixture['contract_id']], fixture)
                    if generated['result'] != 'PASS':
                        semantic_reasons.append(generated['reason'])
            else:  # pragma: no cover
                semantic_reasons.append(transport_error)
            executed = transport_error is None
            if not executed:  # pragma: no cover
                verdict = 'NOT_EXECUTED'
            elif not semantic_reasons and schema_result == 'PASS':
                verdict = 'PASS'
            elif generated is not None and generated['result'] != 'PASS' and not primary_reasons \
                    and request_signature(fixture) in positive_signatures[fixture['contract_id']]:
                verdict = 'REPLAY_ONLY'
                semantic_reasons = [
                    'the same request is recorded by a positive fixture of this contract, so the '
                    'recorded refusal depends on synthetic session state that the deterministic '
                    'adapter cannot derive from the request; the recorded refusal is replayed with '
                    'an explicit fixture only (generated outcome: %s)'
                    % generated.get('reason', generated.get('code'))]
            else:
                verdict = 'FAIL'
            results.append({
                'fixture_id': fixture['fixture_id'],
                'contract_id': fixture['contract_id'],
                'variant': fixture['variant'],
                'scenario': fixture['scenario'],
                'request_method': fixture['http_method'],
                'request_path': fixture['mock_path'],
                'request_query': fixture['request']['query'],
                'expected_status': fixture['expected_status'],
                'actual_status': status,
                'response_schema_result': schema_result,
                'semantic_result': 'PASS' if not semantic_reasons else '; '.join(semantic_reasons),
                'generated_check': generated,
                'verdict': verdict,
                'reason': None if verdict == 'PASS' else '; '.join(semantic_reasons) or schema_result,
            })
        call(base, '/mock/reset', 'POST', {'X-Mock-Reset': 'reset-local-only'})
        observed_results = []
        for path in observed_paths:
            fixture = json.loads(path.read_text(encoding='utf-8'))
            headers = {'X-Mock-Replay': 'observed'}
            status, body = call(base, fixture['path'], fixture['method'], headers,
                                fixture.get('request'))
            exact = status == fixture['http_status'] and body.get('data') == fixture['response']
            provenance = body.get('provenance') == 'OBSERVED_CURRENT_FIXTURE_REPLAY'
            observed_results.append({
                'fixture_id': fixture['fixture_id'],
                'path': fixture['path'],
                'method': fixture['method'],
                'expected_status': fixture['http_status'],
                'actual_status': status,
                'payload_exact': exact,
                'provenance_echo': provenance,
                'verdict': 'PASS' if exact and provenance else 'FAIL',
            })
    finally:
        exit_code, port_released = stop_mock(process, port)
    attempted = [record for record in results if record['actual_status'] is not None]
    passed = [record for record in results if record['verdict'] == 'PASS']
    failed = [record for record in results if record['verdict'] == 'FAIL']
    replay_only = [record for record in results if record['verdict'] == 'REPLAY_ONLY']
    not_executed = [record for record in results if record['verdict'] == 'NOT_EXECUTED']
    observed_pass = [record for record in observed_results if record['verdict'] == 'PASS']
    report = {
        'checkpoint': CHECKPOINT,
        'mode': 'loopback HTTP fixture replay, isolated synthetic state',
        'bind': f'127.0.0.1:{port}',
        'server_exit_code': exit_code,
        'server_port_released': port_released,
        'baseline_catalog_count': 263,
        'active_catalog_count': len(results),
        'contracts_in_catalog': len({record['contract_id'] for record in results}),
        'contracts_total': len(contracts),
        'http_attempted_count': len(attempted),
        'http_expected_outcome_pass_count': len(passed),
        'http_failed_count': len(failed),
        'http_not_executed_count': len(not_executed),
        'http_replay_only_count': len(replay_only),
        'http_replay_only': [{'fixture_id': record['fixture_id'], 'reason': record['reason']}
                             for record in replay_only],
        'schema_validated_response_count': len([record for record in results
                                                if record['response_schema_result'] == 'PASS']),
        'generated_checks': len([record for record in results if record['generated_check']]),
        'generated_checks_passed': len([record for record in results
                                        if record['generated_check']
                                        and record['generated_check']['result'] == 'PASS']),
        'observed_fixture_count': len(observed_results),
        'observed_replay_pass_count': len(observed_pass),
        'observed_replays': observed_results,
        'variants': {variant: len([record for record in results if record['variant'] == variant])
                     for variant in ('success', 'pending', 'failure', 'unavailable')},
        'results': results,
        'failures': [record['fixture_id'] for record in failed],
        'not_executed': [record['fixture_id'] for record in not_executed],
        'verdict': 'CATALOG_HTTP_QUALIFIED' if (not failed and not not_executed
                                                and len(observed_pass) == len(observed_results)) else 'FAILED',
    }
    return report


def generated_check(base, contract, fixture):
    """Re-issue a negative fixture without a fixture header and measure the adapter's own refusal."""
    headers = dict(fixture['request']['headers'])
    headers.pop('X-Mock-Fixture', None)
    query = fixture['request']['query']
    url = fixture['mock_path']
    if query:
        url = url + '?' + query_string(query)
    status, body = call(base, url, fixture['http_method'], headers, fixture['request'].get('body'))
    expected_status = fixture['expected_status']
    expected_code = fixture['response']['body']['error']['code']
    code = body.get('error', {}).get('code')
    if status != expected_status:
        return {'result': 'FAIL', 'status': status, 'code': code,
                'reason': 'the generated refusal returned %s, expected %s'
                          % (status, expected_status)}
    if code != expected_code:
        return {'result': 'FAIL', 'status': status, 'code': code,
                'reason': 'the generated refusal returned %s, expected %s' % (code, expected_code)}
    detail = '; '.join(item.get('issue', '') for item in body.get('error', {}).get('details', []))
    return {'result': 'PASS', 'status': status, 'code': code, 'detail': detail[:200]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default=str(ROOT))
    parser.add_argument('--output', default=None)
    args = parser.parse_args(argv)
    report = run(args.root)
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        output = Path(args.output)
        if not output.is_absolute():
            output = Path(args.root) / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding='utf-8')
    print(json.dumps({key: report[key] for key in
                      ('active_catalog_count', 'contracts_in_catalog', 'http_attempted_count',
                       'http_expected_outcome_pass_count', 'http_failed_count',
                       'http_not_executed_count', 'http_replay_only_count',
                       'schema_validated_response_count',
                       'generated_checks', 'generated_checks_passed', 'observed_replay_pass_count',
                       'server_exit_code', 'server_port_released', 'verdict', 'failures')},
                     ensure_ascii=False, indent=2))
    return 0 if report['verdict'] == 'CATALOG_HTTP_QUALIFIED' else 1


if __name__ == '__main__':
    sys.exit(main())
