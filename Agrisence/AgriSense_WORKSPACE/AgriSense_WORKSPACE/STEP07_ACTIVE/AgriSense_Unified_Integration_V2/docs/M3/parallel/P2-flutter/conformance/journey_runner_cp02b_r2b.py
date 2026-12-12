#!/usr/bin/env python3
"""Durable loopback journey runner for CP02B-R2B (MOCK_ONLY).

Runs the ordered synthetic journeys in `mock/scenarios.json` and the lifecycle scenarios
against the mock server in stateful scenario mode, over loopback HTTP only. Every response
is validated against the contract's own proposed response schema before an assertion is
checked, so a step can only pass when the mock produced a schema-valid, state-derived
response that matches the documented expectation.

Usage:
    python conformance/journey_runner_cp02b_r2b.py [--json PATH] [--journeys J1,J6]
                                                   [--lifecycle-only] [--verbose]

Exit codes:
    0  every executed journey and lifecycle scenario passed
    1  at least one step, assertion or schema check failed
    2  the runner could not start (import, catalogue or fixture error)
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKPOINT = 'P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION'
SCENARIO_HEADER = 'X-Mock-Mode'
SCENARIO_VALUE = 'scenario'


class RunnerError(RuntimeError):
    """Raised when the runner cannot start or a definition is unusable."""


def load_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def pointer(document, path):
    """Resolve a JSON pointer, returning (found, value)."""
    node = document
    for part in [piece for piece in str(path).split('/') if piece]:
        if isinstance(node, list):
            if not part.lstrip('-').isdigit():
                return False, None
            index = int(part)
            if index >= len(node):
                return False, None
            node = node[index]
        elif isinstance(node, dict):
            if part not in node:
                return False, None
            node = node[part]
        else:
            return False, None
    return True, node


def subset(document, match):
    for key, value in match.items():
        if key not in document:
            return False
        if isinstance(value, dict):
            if not subset(document[key], value):
                return False
        elif document[key] != value:
            return False
    return True


class JourneyRunner:
    def __init__(self, verbose=False):
        self.verbose = verbose
        self.records = []
        self.failures = []
        sys.path.insert(0, str(ROOT / 'mock'))
        sys.path.insert(0, str(ROOT))
        try:
            import server  # noqa: PLC0415 - deliberate late import after sys.path setup
        except Exception as error:  # noqa: BLE001 - surfaced as a start failure
            raise RunnerError(f'cannot import mock/server.py: {error}') from error
        self.server = server
        self.catalogue = load_json(ROOT / 'mock/scenarios.json')
        self.contracts = {contract['contract_id']: contract
                          for contract in server.CONTRACTS}
        self.fixtures = server.FIXTURES
        self.httpd = server.build_server('127.0.0.1', 0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.port}'
        self.counter = 0

    # ------------------------------------------------------------------ transport
    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def request(self, method, path, body=None, headers=None, query=None):
        url = self.base + path
        if query:
            pairs = [f'{key}={value}' for key, value in query.items() if value is not None]
            if pairs:
                url += '?' + '&'.join(pairs)
        data = None if body is None else json.dumps(body).encode('utf-8')
        request = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            request.add_header('Content-Type', 'application/json')
        self.counter += 1
        request.add_header('X-Request-Id', f'req-r2b-{self.counter:06d}')
        if method != 'GET' and not path.startswith('/mock/scenario/'):
            request.add_header('X-Idempotency-Key', f'idem-r2b-{self.counter:06d}')
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, json.loads(response.read() or b'{}')
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b'{}')
        except urllib.error.URLError as error:
            raise RunnerError(f'the mock refused the connection: {error}') from error

    # ------------------------------------------------------------------ payloads
    def resolve_body(self, step):
        if 'request_from' in step:
            fixture = self.fixtures.get(step['request_from'])
            if fixture is None:
                raise RunnerError(f"unknown fixture reference {step['request_from']!r}")
            body = json.loads(json.dumps(fixture['request'].get('body')))
            for key, value in (step.get('body_overrides') or {}).items():
                if not isinstance(body, dict) or key not in body:
                    raise RunnerError(
                        f"override {key!r} does not exist on {step['request_from']}")
                body[key] = value
            return body
        if 'body' in step:
            return step['body']
        return None

    def contract_for(self, step):
        if 'contract' in step:
            contract = self.contracts.get(step['contract'])
            if contract is None:
                raise RunnerError(f"unknown contract id {step['contract']!r}")
            return contract
        path = step['path'].split('?')[0]
        for contract in self.contracts.values():
            template = contract['path']
            if contract['method'] != step['method']:
                continue
            template_parts = template.strip('/').split('/')
            path_parts = path.strip('/').split('/')
            if len(template_parts) != len(path_parts):
                continue
            if all(t.startswith('{') or t == p for t, p in zip(template_parts, path_parts)):
                return contract
        return None

    def validate_response(self, contract, status, body):
        if contract is None:
            return None
        schemas = contract['schemas']
        if status >= 400:
            kind = 'failure'
        elif status == contract.get('success_status'):
            kind = 'success'
        elif contract.get('pending_status') and status == contract['pending_status']:
            kind = 'pending'
        else:
            kind = 'pending' if 'pending' in schemas and status == 202 else 'success'
        reference = schemas.get(kind)
        if reference is None:
            return None
        errors = sorted(self.server.CTX.validator(reference['schema_id']).iter_errors(body),
                        key=lambda error: list(error.absolute_path))
        if not errors:
            return None
        error = errors[0]
        where = '/' + '/'.join(str(part) for part in error.absolute_path)
        return f'{kind} schema failure at {where}: {error.message[:180]}'

    # ------------------------------------------------------------------ execution
    def run_scenario(self, scenario, journey_header, kind):
        name = f"{kind}:{scenario['id']}"
        setup_failures = []
        for step in scenario['steps']:
            headers = {SCENARIO_HEADER: SCENARIO_VALUE}
            headers.update(step.get('headers') or {})
            if step.get('auth'):
                headers['Authorization'] = 'Bearer mock-access-token-0001'
            if step.get('journey_context') and journey_header:
                headers['X-Mock-Journey'] = journey_header
            body = self.resolve_body(step)
            status, payload = self.request(step['method'], step['path'], body=body,
                                           headers=headers, query=step.get('query'))
            contract = self.contract_for(step)
            notes = []
            if status != step['expect_status']:
                notes.append(f"expected status {step['expect_status']} but received {status}")
            schema_problem = self.validate_response(contract, status, payload)
            if schema_problem:
                notes.append(schema_problem)
            for path, expected in (step.get('expect') or {}).items():
                found, actual = pointer(payload, path)
                if not found:
                    notes.append(f'pointer {path} is missing')
                elif actual != expected:
                    notes.append(f'pointer {path} is {actual!r} but {expected!r} was expected')
            contains = step.get('expect_contains')
            if contains:
                found, array = pointer(payload, contains['pointer'])
                if not found or not isinstance(array, list):
                    notes.append(f"{contains['pointer']} is not a list")
                elif not any(isinstance(item, dict) and subset(item, contains['match'])
                             for item in array):
                    notes.append(f"{contains['pointer']} contains no entry matching {contains['match']}")
            for rule in step.get('expect_length') or []:
                found, array = pointer(payload, rule['pointer'])
                if not found or not isinstance(array, list):
                    notes.append(f"{rule['pointer']} is not a list")
                elif len(array) < rule.get('minimum', 0):
                    notes.append(f"{rule['pointer']} has {len(array)} entries, "
                                 f"minimum {rule.get('minimum')}")
            record = {'scenario': scenario['id'], 'step': step['step'], 'kind': step['kind'],
                      'request': f"{step['method']} {step['path']}",
                      'expect_status': step['expect_status'], 'status': status,
                      'contract': contract['contract_id'] if contract else None,
                      'passed': not notes, 'notes': notes, 'note': step['note']}
            self.records.append(record)
            if notes:
                setup_failures.append(record)
            if self.verbose:
                print(f"    step {step['step']:>2} {'PASS' if not notes else 'FAIL'} "
                      f"{step['method']} {step['path']}")
                for note in notes:
                    print(f"         {note}")
        passed = not setup_failures
        self.records.append({'scenario': scenario['id'], 'kind': 'summary', 'passed': passed,
                             'steps': len(scenario['steps']),
                             'failures': len(setup_failures)})
        if not passed:
            self.failures.append({'scenario': name, 'failures': setup_failures})
        return passed

    def run(self, journeys=None, include_lifecycle=True):
        results = {'checkpoint': CHECKPOINT, 'classification': 'MOCK_ONLY',
                   'production_approved': False, 'actual_backend_implementation_claim': False,
                   'loopback': self.base, 'journeys': [], 'lifecycle': [],
                   'environment': 'MOCK_ONLY'}
        for journey in self.catalogue['journeys']:
            if journeys and journey['id'] not in journeys:
                continue
            ok = self.run_scenario(journey, journey['journey_header'], 'journey')
            results['journeys'].append({'id': journey['id'], 'title': journey['title'],
                                        'environment': journey['environment'],
                                        'stage': journey['stage'],
                                        'selection': journey['selection'],
                                        'steps': len(journey['steps']), 'passed': ok})
            if self.verbose:
                print(f"  {'PASS' if ok else 'FAIL'} {journey['id']} {journey['title']}")
        if include_lifecycle:
            for scenario in self.catalogue.get('lifecycle_scenarios', []):
                ok = self.run_scenario(scenario, scenario.get('journey_context'), 'lifecycle')
                results['lifecycle'].append({'id': scenario['id'], 'title': scenario['title'],
                                             'steps': len(scenario['steps']), 'passed': ok})
                if self.verbose:
                    print(f"  {'PASS' if ok else 'FAIL'} {scenario['id']} {scenario['title']}")
        results['records'] = self.records
        results['failures'] = self.failures
        results['journeys_passed'] = all(item['passed'] for item in results['journeys'])
        results['lifecycle_passed'] = all(item['passed'] for item in results['lifecycle'])
        results['passed'] = results['journeys_passed'] and results['lifecycle_passed']
        results['journey_count'] = len(results['journeys'])
        results['lifecycle_count'] = len(results['lifecycle'])
        results['step_count'] = sum(1 for record in self.records if record['kind'] != 'summary')
        results['step_failures'] = sum(1 for record in self.records
                                       if record['kind'] != 'summary' and not record['passed'])
        return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', dest='json_path', default=None,
                        help='write the machine-readable result document to this path')
    parser.add_argument('--journeys', default=None,
                        help='comma-separated journey ids to execute (default: all)')
    parser.add_argument('--skip-lifecycle', action='store_true',
                        help='execute only the journeys')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args(argv)
    journeys = None
    if args.journeys:
        journeys = {item.strip().upper() for item in args.journeys.split(',') if item.strip()}
    try:
        runner = JourneyRunner(verbose=args.verbose)
    except RunnerError as error:
        print(f'RUNNER ERROR: {error}', file=sys.stderr)
        return 2
    try:
        results = runner.run(journeys=journeys, include_lifecycle=not args.skip_lifecycle)
    finally:
        runner.close()
    if args.json_path:
        Path(args.json_path).write_text(json.dumps(results, indent=2, ensure_ascii=False) + '\n',
                                        encoding='utf-8')
    print(f"R2B JOURNEY RUNNER: {results['journey_count']} journeys, "
          f"{results['lifecycle_count']} lifecycle scenarios, {results['step_count']} steps, "
          f"{results['step_failures']} failing steps")
    for failure in results['failures']:
        print(f"  FAILED {failure['scenario']}")
        for item in failure['failures']:
            for note in item['notes']:
                print(f"    step {item['step']}: {note}")
    print('RESULT:', 'PASS' if results['passed'] else 'FAIL')
    return 0 if results['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
