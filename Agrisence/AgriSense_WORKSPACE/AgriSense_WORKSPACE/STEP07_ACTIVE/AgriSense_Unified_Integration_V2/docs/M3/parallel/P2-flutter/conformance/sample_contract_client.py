#!/usr/bin/env python3
"""Loopback-only sample client that runs the six synthetic journeys (MOCK_ONLY).

This is the reference HTTP client for the Flutter team: it starts the mock on 127.0.0.1 (or attaches
to one that is already running), negotiates the explicit stateful scenario mode with
`X-Mock-Mode: scenario`, and executes the ordered journeys in `mock/scenarios.json` exactly as the
documents describe them. Every response is a synthetic mock response; nothing here is a backend.

Usage:
    python conformance/sample_contract_client.py --profile mock [--port 8765] [--journey all]
                                                  [--reuse] [--verbose]

Exit codes:
    0  every executed journey passed
    1  a journey step failed its documented status or expectation
    2  the mock could not be started, or the target did not identify itself as MOCK_ONLY
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
TOKEN = 'mock-access-token-0001'
LOGIN = {'identifier': 'farmer@example.invalid', 'credential': 'synthetic-not-a-secret',
         'device_label': 'synthetic-sample-client'}


def call(base, method, path, body=None, headers=None, query=None, timeout=10):
    url = base + path
    if query:
        pairs = [f'{key}={value}' for key, value in query.items() if value is not None]
        if pairs:
            url += '?' + '&'.join(pairs)
    raw = None if body is None else json.dumps(body).encode()
    prepared = dict(headers or {})
    if raw is not None:
        prepared['Content-Type'] = 'application/json'
    try:
        with urlopen(Request(url, data=raw, headers=prepared, method=method), timeout=timeout) as r:
            return r.status, json.loads(r.read() or b'{}')
    except HTTPError as error:
        return error.code, json.loads(error.read() or b'{}')


def pointer(document, path):
    node = document
    for part in [piece for piece in str(path).split('/') if piece]:
        if isinstance(node, list):
            if not part.lstrip('-').isdigit() or int(part) >= len(node):
                return False, None
            node = node[int(part)]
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


def resolve_body(fixtures, step):
    if 'request_from' in step:
        fixture = fixtures.get(step['request_from'])
        if fixture is None:
            raise ValueError(f"unknown fixture reference {step['request_from']!r}")
        body = json.loads(json.dumps(fixture['request'].get('body')))
        for key, value in (step.get('body_overrides') or {}).items():
            body[key] = value
        return body
    return step.get('body')


def run_journey(base, journey, fixtures, verbose):
    counter = 0
    problems = []
    for step in journey['steps']:
        counter += 1
        headers = {'X-Mock-Mode': 'scenario', 'X-Request-Id': f'req-sample-{counter:06d}'}
        headers.update(step.get('headers') or {})
        if step.get('auth'):
            headers['Authorization'] = f'Bearer {TOKEN}'
        if step.get('journey_context'):
            headers['X-Mock-Journey'] = journey['journey_header']
        if step['method'] != 'GET' and not step['path'].startswith('/mock/scenario/'):
            headers['X-Idempotency-Key'] = f"idem-sample-{journey['id'].lower()}-{counter:06d}"
        status, payload = call(base, step['method'], step['path'], resolve_body(fixtures, step),
                               headers, step.get('query'))
        notes = []
        if status != step['expect_status']:
            notes.append(f"status {status} != {step['expect_status']}")
        for path, expected in (step.get('expect') or {}).items():
            found, actual = pointer(payload, path)
            if not found:
                notes.append(f'{path} missing')
            elif actual != expected:
                notes.append(f'{path} = {actual!r}, expected {expected!r}')
        contains = step.get('expect_contains')
        if contains:
            found, array = pointer(payload, contains['pointer'])
            if not found or not isinstance(array, list) or not any(
                    isinstance(item, dict) and subset(item, contains['match']) for item in array):
                notes.append(f"{contains['pointer']} has no entry matching {contains['match']}")
        for rule in step.get('expect_length') or []:
            found, array = pointer(payload, rule['pointer'])
            if not found or not isinstance(array, list) or len(array) < rule.get('minimum', 0):
                notes.append(f"{rule['pointer']} is shorter than {rule.get('minimum')}")
        if notes:
            problems.append((step['step'], step['method'], step['path'], notes))
            print(f"    FAIL step {step['step']} {step['method']} {step['path']}")
            for note in notes:
                print(f"         {note}")
        elif verbose:
            print(f"    ok   step {step['step']} {step['method']} {step['path']}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=['mock', 'approved_staging_candidate'], required=True)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--journey', choices=['all', 'J1', 'J2', 'J3', 'J4', 'J5', 'J6'],
                        default='all')
    parser.add_argument('--reuse', action='store_true',
                        help='attach to a mock that is already listening instead of starting one')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args(argv)
    if args.profile != 'mock':
        parser.error('only explicit loopback mock profile is executable; a staging candidate '
                     'requires separate approval and is not runnable from this client')
    if not 1024 <= args.port <= 65535:
        parser.error('the mock requires a loopback port from 1024 to 65535')
    base = f'http://127.0.0.1:{args.port}'
    process = None
    attached = args.reuse
    try:  # a healthy mock already listening on the requested loopback port is reused
        probe_status, _ = call(base, 'GET', '/mock/health', timeout=1)
        attached = attached or probe_status == 200
    except (URLError, OSError):
        attached = args.reuse
    if not attached:
        process = subprocess.Popen(
            [sys.executable, str(ROOT / 'mock' / 'server.py'), '--host', '127.0.0.1',
             '--port', str(args.port)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        status = None
        for _ in range(60):
            try:
                status, health = call(base, 'GET', '/mock/health', timeout=2)
                break
            except (URLError, OSError):
                time.sleep(0.1)
        if status != 200:
            print('mock client failed: the loopback mock did not become healthy', file=sys.stderr)
            return 2
        if health.get('environment') != 'MOCK_ONLY' or 'scenario' not in health.get('modes', []):
            print('mock client failed: the target is not an explicitly mock-only scenario target',
                  file=sys.stderr)
            return 2
        print('attached' if attached else 'started', base)
        print('health', json.dumps({key: health[key] for key in
                                    ('environment', 'modes', 'checkpoint', 'mock_version')},
                                   sort_keys=True))
        catalogue = json.loads((ROOT / 'mock' / 'scenarios.json').read_text())
        fixtures = {}
        for path in sorted((ROOT / 'fixtures' / 'proposed').glob('*.json')):
            fixtures[path.stem] = json.loads(path.read_text())
        failures = 0
        executed = 0
        for journey in catalogue['journeys']:
            if args.journey not in ('all', journey['id']):
                continue
            executed += 1
            print(f"  {journey['id']} {journey['title']} "
                  f"({journey['environment']}/{journey['stage']}/{journey['selection']})")
            problems = run_journey(base, journey, fixtures, args.verbose)
            if problems:
                failures += 1
                print(f"  {journey['id']} FAILED ({len(problems)} steps)")
            else:
                print(f"  {journey['id']} PASSED ({len(journey['steps'])} steps)")
        print(f'SAMPLE CLIENT: {executed} journeys executed, {failures} failed')
        return 0 if failures == 0 else 1
    finally:
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == '__main__':
    sys.exit(main())
