#!/usr/bin/env python3
"""Export real integration examples from the loopback mock for the CP02B-R3 documents.

Every example is captured by executing the ordered steps of `mock/scenarios.json` against
`mock/server.py` in stateful scenario mode over loopback HTTP, in the same order the qualified
journey runner uses. Nothing is hand-written: the exporter records the exact request envelope,
status and response body the mock produced, together with the contract id and the schema that
was validated before send.

Current-backend examples are read from the nine sanitized observed fixtures in `fixtures/current/`,
which are runtime observations of the pinned backend; they are labelled `OBSERVED_RUNTIME_RESPONSE`
and never mixed with proposed mock responses.

Usage:
    python conformance/export_integration_examples.py [--output PATH] [--journeys J1,J6]

Exit codes:
    0  the example document was written and every captured step passed its journey assertions
    1  a captured step failed, so the examples would misrepresent the package
    2  the exporter could not start
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKPOINT = 'P2_CP02B_R3_INTEGRATION_QUALIFICATION'
DEFAULT_OUTPUT = 'evidence/cp02b-r3/integration-examples.json'

HEADER_ALLOWLIST = ('X-Mock-Mode', 'X-Mock-Journey', 'X-Mock-Scenario', 'X-Request-Id',
                    'X-Idempotency-Key', 'X-Mock-Fixture', 'Content-Type')


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha256_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


class ExporterError(RuntimeError):
    """Raised when the exporter cannot start or the capture is incomplete."""


def recording_runner(journeys):
    sys.path.insert(0, str(ROOT / 'conformance'))
    sys.path.insert(0, str(ROOT / 'mock'))
    sys.path.insert(0, str(ROOT))
    try:
        import journey_runner_cp02b_r2b as runner_module  # noqa: PLC0415 - late import
    except Exception as error:  # noqa: BLE001 - surfaced as a start failure
        raise ExporterError(f'cannot import the journey runner: {error}') from error

    class RecordingRunner(runner_module.JourneyRunner):
        def __init__(self):
            super().__init__(verbose=False)
            self.exchanges = []

        def request(self, method, path, body=None, headers=None, query=None):
            status, payload = super().request(method, path, body=body, headers=headers, query=query)
            self.exchanges.append({'method': method, 'path': path, 'query': query or {},
                                   'body': body, 'status': status, 'response': payload,
                                   'headers': {name: value for name, value in (headers or {}).items()
                                               if name in HEADER_ALLOWLIST}})
            return status, payload

        def close(self):
            try:
                super().close()
            except Exception:  # noqa: BLE001 - best-effort close
                pass

    return runner_module, RecordingRunner()


def capture(runner, results, family):
    """Attach the recorded HTTP exchanges to the runner's own step records, in order.

    `family` maps a scenario id to ``journey`` or ``lifecycle``; the runner's step records carry
    the step kind (READ, LOGIN, ...), not the scenario family.
    """
    steps = [record for record in results['records'] if record['kind'] != 'summary']
    if len(steps) != len(runner.exchanges):
        raise ExporterError(f'{len(steps)} step records but {len(runner.exchanges)} exchanges')
    captured = []
    seen = set()
    for record, exchange in zip(steps, runner.exchanges):
        key = f"{exchange['method']} {exchange['path']} {exchange['status']}"
        # Contract responses dedupe per (contract, status); mock scenario surfaces have no
        # contract, so their path keeps each record distinct (operation and lifecycle reads).
        exemplar = (record['contract'], exchange['status']) if record['contract'] else \
            (record['contract'], exchange['status'], exchange['path'])
        entry = {
            'scenario': record['scenario'],
            'step': record['step'],
            'kind': family.get(record['scenario'], 'unknown'),
            'step_kind': record['kind'],
            'contract_id': record['contract'],
            'request': {name: exchange[name] for name in ('method', 'path', 'query', 'body', 'headers')},
            'status': exchange['status'],
            'passed': record['passed'],
            'notes': record['notes'],
            'step_note': record['note'],
            'response_sha256': sha256_text(json.dumps(exchange['response'], sort_keys=True)),
            'exemplar_of': None,
        }
        if exemplar in seen:
            entry['exemplar_of'] = f'{exemplar[0]}:{exemplar[1]}'
            entry['response'] = None
            entry['response_omitted'] = 'duplicate of the first response for this contract and status'
        else:
            seen.add(exemplar)
            entry['response'] = exchange['response']
        entry['identity'] = key
        captured.append(entry)
    return captured


SUPPLEMENTARY = (
    ('SUP-01', 'an unauthenticated scoped read is refused',
     {'precondition': 'default', 'method': 'GET', 'path': '/api/v2/farms', 'token': None,
      'expect_status': 401, 'expect_code': 'UNAUTHENTICATED'}),
    ('SUP-02', 'a rotated synthetic credential is refused',
     {'precondition': 'credential-rotated', 'method': 'POST', 'path': '/api/v2/auth/login',
      'token': None, 'body': {'identifier': 'farmer@example.invalid',
                              'credential': 'synthetic-not-a-secret',
                              'device_label': 'integration-doc-client'},
      'expect_status': 401, 'expect_code': 'INVALID_CREDENTIALS'}),
    ('SUP-03', 'session refresh',
     {'precondition': 'default', 'method': 'POST', 'path': '/api/v2/auth/refresh',
      'body': {'refresh_token': 'mock-refresh-token-0001'}, 'token': None,
      'expect_status': 200}),
    ('SUP-04', 'session logout',
     {'precondition': 'default', 'method': 'POST', 'path': '/api/v2/auth/logout',
      'body': {'auth_session_id': 'ses-0001', 'revoke_all_sessions': False},
      'expect_status': 200}),
    ('SUP-05', 'device list for a greenhouse unit',
     {'precondition': 'default', 'method': 'GET',
      'path': '/api/v2/units/unit-greenhouse-01/devices', 'expect_status': 200}),
    ('SUP-06', 'capture and receipt history for a unit',
     {'precondition': 'default', 'method': 'GET',
      'path': '/api/v2/units/unit-greenhouse-01/disease-images', 'expect_status': 200}),
    ('SUP-07', 'telemetry history with its required query parameters',
     {'precondition': 'default', 'method': 'GET',
      'path': '/api/v2/units/unit-greenhouse-01/readings/history',
      'query': {'feature_key': 'Tair', 'sensor_id': 'sen-bme280-01', 'max_points': 60},
      'expect_status': 200}),
    ('SUP-08', 'report export with the required period',
     {'precondition': 'default', 'method': 'GET',
      'path': '/api/v2/units/unit-greenhouse-01/reports',
      'query': {'period_start_utc': '2026-12-11T09:00:00Z',
                'period_end_utc': '2026-12-12T09:00:00Z'},
      'expect_status': 200}),
    ('SUP-09', 'component rollout read for an operator',
     {'precondition': 'default', 'method': 'GET', 'path': '/api/v2/admin/components/versions',
      'expect_status': 200}),
    ('SUP-10', 'component rollout refused for a farmer-role session',
     {'precondition': 'farmer-role', 'method': 'GET', 'path': '/api/v2/admin/components/versions',
      'expect_status': 403, 'expect_code': 'UNAUTHORIZED_SCOPE'}),
    ('SUP-11', 'unknown capture identity',
     {'precondition': 'default', 'method': 'GET',
      'path': '/api/v2/units/unit-greenhouse-01/camera/captures/cap-9999',
      'expect_status': 404, 'expect_code': 'RESOURCE_NOT_FOUND'}),
    ('SUP-12', 'pre-planting persistence with an incomplete body',
     {'precondition': 'default', 'method': 'POST',
      'path': '/api/v2/units/unit-open-field-01/pre-planting/records', 'journey': 'J1',
      'body': {'crop_session_id': 'cs-lettuce-2026a'}, 'expect_status': 422,
      'expect_code': 'INVALID_INPUT'}),
    ('SUP-13', 'capture status of a known capture',
     {'precondition': 'default', 'method': 'POST',
      'path': '/api/v2/units/unit-greenhouse-01/camera/capture', 'journey': 'J6',
      'body': {'crop_session_id': 'cs-tomato-2026a', 'crop_id': 'tomato',
               'device_id': 'dev-esp32-01'},
      'expect_status': 200}),
)


def supplementary(runner):
    """Capture the documented refusal and read cases a journey does not reach."""
    captured = []
    for identifier, label, step in SUPPLEMENTARY:
        status, _ = runner.request(
            'POST', '/mock/scenario/state', {'precondition': step['precondition']},
            headers={'X-Mock-Mode': 'scenario', 'X-Mock-Scenario': 'apply-local-only'})
        if status != 200:
            raise ExporterError(f'cannot apply precondition for {identifier}')
        headers = {'X-Mock-Mode': 'scenario'}
        if step.get('token', 'mock-access-token-0001'):
            headers['Authorization'] = f"Bearer {step.get('token') or 'mock-access-token-0001'}"
        if step.get('journey'):
            headers['X-Mock-Journey'] = step['journey']
        status, payload = runner.request(step['method'], step['path'], body=step.get('body'),
                                         headers=headers, query=step.get('query'))
        code = ((payload or {}).get('error') or {}).get('code')
        captured.append({
            'id': identifier, 'label': label, 'precondition': step['precondition'],
            'contract_id': step.get('contract_id'),
            'request': {'method': step['method'], 'path': step['path'],
                        'query': step.get('query') or {}, 'body': step.get('body'),
                        'headers': {name: value for name, value in headers.items()
                                    if name in HEADER_ALLOWLIST}},
            'status': status, 'error_code': code,
            'expected_status': step['expect_status'],
            'expected_code': step.get('expect_code'),
            'passed': status == step['expect_status'] and code == step.get('expect_code'),
            'response': payload,
        })
    return captured


def current_observed():
    manifest = load_json(ROOT / 'fixtures/current/fixture-manifest.json')
    examples = []
    for fixture in manifest['fixtures']:
        document = load_json(ROOT / 'fixtures/current' / fixture['path'])
        examples.append({
            'fixture_id': document['fixture_id'],
            'endpoint_id': document['endpoint_id'],
            'method': document['method'],
            'path': document['path'],
            'provenance_classification': document['provenance_classification'],
            'http_status': document['http_status'],
            'verification_environment': document['verification_environment'].get('execution_kind'),
            'request': document.get('request'),
            'response': document.get('response'),
            'payload_sha256': document.get('payload_sha256'),
            'non_exhaustive_caveat': document.get('non_exhaustive_caveat'),
        })
    return examples


def build(journeys=None):
    runner_module, runner = recording_runner(journeys)
    try:
        results = runner.run(journeys=journeys)
        family = {scenario['id']: 'journey' for scenario in runner.catalogue['journeys']}
        family.update({scenario['id']: 'lifecycle'
                       for scenario in runner.catalogue.get('lifecycle_scenarios', [])})
        captured = capture(runner, results, family)
        extra = supplementary(runner)
    finally:
        runner.close()
    scenarios = [item for item in captured if item['kind'] == 'journey']
    lifecycle = [item for item in captured if item['kind'] == 'lifecycle']
    document = {
        'checkpoint': CHECKPOINT,
        'classification': 'MOCK_ONLY',
        'production_approved': False,
        'actual_backend_implementation_claim': False,
        'source': 'mock/server.py executed over loopback HTTP in stateful scenario mode',
        'scenario_catalogue': 'mock/scenarios.json',
        'contract_index': 'contracts/proposed/contract-index.json',
        'journey_results': {'journeys': results['journey_count'],
                            'lifecycle_scenarios': results['lifecycle_count'],
                            'steps': results['step_count'],
                            'step_failures': results['step_failures'],
                            'passed': results['passed']},
        'journey_examples': scenarios,
        'lifecycle_examples': lifecycle,
        'supplementary_examples': extra,
        'current_observed_examples': current_observed(),
        'statistics': {
            'journey_exchanges': len(scenarios),
            'lifecycle_exchanges': len(lifecycle),
            'current_observed_fixtures': len(current_observed()),
            'supplementary_exchanges': len(extra),
            'supplementary_failures': sum(1 for item in extra if not item['passed']),
            'distinct_contracts_exercised': len({item['contract_id'] for item in captured
                                                 if item['contract_id']}),
        },
    }
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=str(ROOT / DEFAULT_OUTPUT))
    parser.add_argument('--journeys', default=None)
    args = parser.parse_args(argv)
    journeys = None
    if args.journeys:
        journeys = {item.strip().upper() for item in args.journeys.split(',') if item.strip()}
    try:
        document = build(journeys)
    except ExporterError as error:
        print(f'EXPORT FAILED: {error}', file=sys.stderr)
        return 2
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    stats = document['statistics']
    print(f"exported {stats['journey_exchanges']} journey and {stats['lifecycle_exchanges']} "
          f"lifecycle exchanges over {stats['distinct_contracts_exercised']} contracts "
          f"({stats['current_observed_fixtures']} observed current fixtures) to {output}")
    if not document['journey_results']['passed']:
        print('the captured run did not pass, so the example document is not trustworthy',
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
