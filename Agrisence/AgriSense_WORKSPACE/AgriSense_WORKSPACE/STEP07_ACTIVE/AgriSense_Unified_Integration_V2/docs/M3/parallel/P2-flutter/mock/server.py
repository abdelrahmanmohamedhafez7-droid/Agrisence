"""Loopback-only deterministic synthetic fixture adapter for the 27 proposed contracts.

This is the single CP02B mock server. It serves only synthetic, local, mock-only fixture data for
the proposed contracts in `contracts/proposed/contract-index.json`; it never contacts a backend,
broker, device or model, never carries real credentials and never actuates anything.

Contract handling
-----------------
* exact parameterised path matching and method dispatch for all 27 proposed contracts;
* required headers, query typing and duplicate-query rejection;
* request body framing, content type, JSON syntax, required properties, enums, field types and
  no-body contracts, all validated against the proposed request schema;
* synthetic authentication (one fixed mock session token), synthetic farm/unit scope, and the
  greenhouse/open-field and pre-planting safety controls;
* deterministic fixture selection: `X-Mock-Fixture` names one registered fixture, otherwise the
  contract's happy-path fixture is used and only for the exact values it records;
* response schema validation, request/response semantic identity verification and strict UTC
  `Z` timestamps via the same Draft202012Validator and FormatChecker the conformance suite uses.

Error handling
--------------
A failure on a resolved contract is returned with that contract's own documented failure or
unavailable response schema and is validated before it is sent; a code the contract does not
declare is never presented as a contract error. Failures that no contract can express (unknown
route, unsupported method, unaddressable fixture, invalid mock fixture) use the separate versioned
mock protocol error schema in `mock/protocol-error-schema.json`. HTTP 200 is never returned for an
invalid operation merely to satisfy schema validation.

Run:  python mock/server.py --host 127.0.0.1 --port 8765
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
sys.path.insert(0, str(ROOT / 'mock'))
from validate_cp02b_r1b import ERROR_CODES, UNAVAILABLE_CODES, Context, canonical  # noqa: E402
from audit_cp02b_r2a import (  # noqa: E402
    AUTHORIZED_FARMS, AUTHORIZED_UNITS, ECHO_RULES, OTHER_FARMS, OTHER_UNITS,
    resolve as resolve_pointer,
)
from scenario_state import (  # noqa: E402
    MOCK_NAMESPACE, PRECONDITIONS, ScenarioState, FIXED_ACTOR_TOKEN, stamp,
)
import scenario_responses  # noqa: E402

CHECKPOINT = 'P2_CP02B_R2B_JOURNEY_LIFECYCLE_QUALIFICATION'
MOCK_VERSION = '3.0.0'
SCENARIO_SCHEMA_PATH = 'mock/scenario-schemas.json'
SCENARIO_HEADER = 'X-Mock-Mode'
SCENARIO_MODE_VALUE = 'scenario'
REPLAY_MODE_VALUE = 'replay'
PROTOCOL_SCHEMA_ID = 'urn:agrisense:p2:mock:protocol-error:1.0.0'
PROTOCOL_SCHEMA_PATH = 'mock/protocol-error-schema.json'
VALID_SYNTHETIC_TOKEN = 'Bearer mock-access-token-0001'
GENERATED_AT = '2026-12-12T09:00:00Z'  # fixed synthetic stamp keeps replay byte-identical
GENERATED_REQUEST_ID = 'req-mock-00000001'
MAX_BODY_BYTES = 1024 * 1024
CURRENT_TOKEN_HEADERS = ('x-request-id', 'x-correlation-id', 'authorization', 'x-idempotency-key')
CATALOGUE_UNITS = set(AUTHORIZED_UNITS) | set(OTHER_UNITS)
CATALOGUE_FARMS = set(AUTHORIZED_FARMS) | set(OTHER_FARMS)
SAFETY_CONTRACT_PREFIXES = ('G02-PUMP', 'G02-VENT')

CTX = Context(ROOT)
CONTRACTS = CTX.read('contracts/proposed/contract-index.json')['contracts']
BY_ID = {contract['contract_id']: contract for contract in CONTRACTS}
SCHEMAS = CTX.schemas()

FIXTURES = {}
fixture_files = sorted((ROOT / 'fixtures/proposed').glob('*.json'))
for path in fixture_files:
    if path.name == 'fixture-manifest.json':
        continue
    document = json.loads(path.read_text(encoding='utf-8'))
    FIXTURES[document['fixture_id']] = document

PATH_ID_PARAMS = ('alert_id', 'session_id', 'job_id', 'device_id', 'record_id', 'export_id',
                  'membership_id', 'member_id')
BODY_ID_FIELDS = ('crop_session_id', 'auth_session_id', 'device_id', 'alert_id', 'job_id',
                  'record_id', 'export_id', 'membership_id', 'member_id', 'intent_id',
                  'operation_id', 'capture_id', 'evaluation_id')


def reference_catalogue():
    """Synthetic referential identifiers, derived only from the recorded positive fixtures.

    Nothing is invented: an identifier is known because a recorded success or pending fixture
    addresses it. Any other identifier is refused deterministically instead of being served with a
    payload that describes a resource the request does not address.
    """
    path_ids, body_ids = {}, {}
    for fixture in FIXTURES.values():
        if fixture['variant'] not in ('success', 'pending'):
            continue
        for name, value in fixture['request']['path_params'].items():
            if name in PATH_ID_PARAMS:
                path_ids.setdefault(name, set()).add(value)
        body = fixture['request'].get('body')
        if isinstance(body, dict):
            for name in BODY_ID_FIELDS:
                if isinstance(body.get(name), str):
                    body_ids.setdefault(name, set()).add(body[name])
    return path_ids, body_ids


PATH_IDS, BODY_IDS = reference_catalogue()

OBSERVED = {}
for path in sorted((ROOT / 'fixtures/current').glob('*.json')):
    document = json.loads(path.read_text(encoding='utf-8'))
    if 'fixture_id' in document:
        OBSERVED[(document['method'], document['path'])] = document

ROUTES = []
for contract in CONTRACTS:
    parts = re.split(r'(\{[^}]+\})', contract['path'])
    pattern = ''.join('(?P<%s>[^/]+)' % part[1:-1] if part.startswith('{') else re.escape(part)
                      for part in parts)
    ROUTES.append((contract, re.compile('^' + pattern + '$')))

PROTOCOL_SCHEMA = json.loads((ROOT / PROTOCOL_SCHEMA_PATH).read_text(encoding='utf-8'))
SCENARIO_SCHEMA = json.loads((ROOT / SCENARIO_SCHEMA_PATH).read_text(encoding='utf-8'))
JOURNEY_CATALOGUE = json.loads((ROOT / 'mock/scenarios.json').read_text(encoding='utf-8'))


def identity_violations(contract, fixture, request):
    """Re-verify the request/response identity rules the fixture declares."""
    data = fixture['response']['body']
    violations = []
    constants_apply = fixture['scenario'] == 'HAPPY_PATH' or fixture['variant'] == 'pending'
    for pointer, (source, key), description in ECHO_RULES.get(contract['contract_id'], []):
        if source == 'const':
            if not constants_apply:
                continue
            expected = key
        elif source == 'path':
            expected = request['path_params'].get(key)
        elif source == 'body':
            expected = (request.get('body') or {}).get(key)
        elif source == 'query':
            expected = request['query'].get(key)
        else:
            expected = (fixture['scope'] or {}).get(key)
        if expected is None:
            continue
        found, actual = resolve_pointer(data, pointer)
        if not found:
            violations.append((pointer, 'the declared response field is missing'))
        elif actual != expected:
            violations.append((pointer, f'expected {expected!r} for {description}'))
    return violations


def response_violation(schema_id, body):
    """First schema violation of a response body, using the strict validator."""
    return first_error(schema_id, body)


def _protocol_error_body(code, status, message, details=None, request_id=None):
    return {
        'mock_protocol': {
            'protocol_schema_id': PROTOCOL_SCHEMA_ID,
            'schema_version': '1.0.0',
            'classification': 'MOCK_PROTOCOL_ONLY',
            'environment': 'MOCK_ONLY',
            'production_approved': False,
            'actual_backend_implementation_claim': False,
        },
        'request_id': request_id or GENERATED_REQUEST_ID,
        'error': {
            'code': code,
            'http_status': status,
            'message': message,
            'retryable': False,
            'details': details or [],
        },
        'provenance': {'environment': 'MOCK_ONLY', 'mode': 'fixture-replay',
                       'live_fallback_used': False},
    }


def protocol_error_valid(body):
    from jsonschema import Draft202012Validator, FormatChecker
    validator = Draft202012Validator(PROTOCOL_SCHEMA, format_checker=FormatChecker(formats=['date-time']))
    return not list(validator.iter_errors(body))


def schema_id(contract_id, kind):
    return f'urn:agrisense:p2:proposed:contract:{contract_id}:{kind}:1.0.0'


def declared_code(contract, preferred):
    """Return the first code of `preferred` this contract declares, or None."""
    for code in preferred:
        if code in contract['failure_codes'] or code in contract['unavailable_codes']:
            return code
    return None


def first_error(schema_ref, instance):
    errors = sorted(CTX.validator(schema_ref).iter_errors(instance),
                    key=lambda error: list(error.absolute_path))
    if not errors:
        return None, None
    error = errors[0]
    pointer = '/' + '/'.join(str(part) for part in error.absolute_path)
    return pointer, error.message


def echo_payload(body, request):
    """Correlation echo for generated scenario bodies; never changes a data value."""
    if isinstance(body, dict):
        for name, header in (('request_id', 'x-request-id'),
                             ('correlation_id', 'x-correlation-id')):
            if name in body and request['headers'].get(header):
                body[name] = request['headers'][header]
    return body


def request_violation(schema_ref, request):
    """First request-schema violation, with the missing-property pointer made explicit."""
    errors = sorted(CTX.validator(schema_ref).iter_errors(request),
                    key=lambda error: list(error.absolute_path))
    if not errors:
        return None, None
    error = errors[0]
    pointer = '/' + '/'.join(str(part) for part in error.absolute_path)
    if error.validator == 'required' and "is a required property" in error.message:
        missing = error.message.split("'")[1]
        pointer = pointer.rstrip('/') + '/' + missing if pointer != '/' else '/' + missing
    return pointer, error.message


def query_types(contract):
    """Declared query parameter types, so incoming strings are typed like the fixtures."""
    kinds = contract['schemas']
    kind = 'request' if 'request' in kinds else 'no-body'
    schema = SCHEMAS[schema_id(contract['contract_id'], kind)][1]
    properties = schema.get('properties', {}).get('query', {}).get('properties', {})
    types = {}
    for name, node in properties.items():
        declared = node.get('type')
        if isinstance(declared, list):
            declared = next((item for item in declared if item != 'null'), None)
        types[name] = declared
    return types


TYPED_QUERY = {contract['contract_id']: query_types(contract) for contract in CONTRACTS}


def required_query(contract):
    kind = 'request' if 'request' in contract['schemas'] else 'no-body'
    schema = SCHEMAS[schema_id(contract['contract_id'], kind)][1]
    return tuple(schema.get('properties', {}).get('query', {}).get('required', []))


REQUIRED_QUERY = {contract['contract_id']: required_query(contract) for contract in CONTRACTS}


class Handler(BaseHTTPRequestHandler):
    server_version = 'AgriSenseLocalMock/2'
    sys_version = ''

    # -- plumbing ---------------------------------------------------------
    def log_message(self, *args):
        pass

    def send_json(self, status, body, extra_headers=None):
        data = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('X-AgriSense-Environment', 'MOCK_ONLY')
        self.send_header('X-AgriSense-Production-Approved', 'false')
        self.send_header('Content-Length', str(len(data)))
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def send_protocol_error(self, code, status, message, details=None):
        body = _protocol_error_body(code, status, message, details, self.request_id)
        if not protocol_error_valid(body):  # pragma: no cover - schema and builder stay in step
            body = _protocol_error_body('INTERNAL_INVALID_MOCK_FIXTURE', 500,
                                        'the mock produced an invalid protocol error', None,
                                        self.request_id)
        self.send_json(status, body)

    def send_contract_error(self, contract, code, message, pointer=None, issue=None,
                            capability=None, related_resource_id=None):
        """Send a documented contract error, validated against that contract's own schema."""
        if code not in contract['failure_codes'] and code not in contract['unavailable_codes']:
            return self.send_protocol_error(
                'UNDECLARED_CONTRACT_ERROR', 500,
                'the mock refused to present an undeclared contract error code',
                [{'pointer': '', 'issue': f'{code} is not declared by {contract["contract_id"]}'}])
        status, category = ERROR_CODES[code][1], ERROR_CODES[code][0]
        variant = 'unavailable' if code in UNAVAILABLE_CODES else 'failure'
        details = []
        if pointer is not None or issue:
            details.append({'pointer': pointer or '', 'issue': (issue or message)[:300],
                            'field': None})
        body = {
            'contract': {
                'contract_id': contract['contract_id'],
                'contract_version': '1.0.0',
                'schema_version': '1.0.0',
                'classification': 'PROPOSED_MOCK_ONLY',
                'production_approved': False,
                'actual_backend_implementation_claim': False,
                'generated_at_utc': GENERATED_AT,
            },
            'request_id': self.request_id,
            'correlation_id': getattr(self, 'correlation_id', None),
            'scope': None,
            'error': {
                'code': code,
                'http_status': status,
                'category': category,
                'message': message[:500],
                'retryable': code in UNAVAILABLE_CODES,
                'retry_after_seconds': 30 if code in UNAVAILABLE_CODES else None,
                'details': details,
                'capability': capability if code == 'UNSUPPORTED_CAPABILITY' else None,
                'related_resource_id': (related_resource_id if code == 'DUPLICATE_OPERATION'
                                        else None),
            },
        }
        reference = f'urn:agrisense:p2:proposed:contract:{contract["contract_id"]}:{variant}:1.0.0'
        error, _ = first_error(reference, body)
        if error is not None:
            return self.send_protocol_error(
                'INTERNAL_INVALID_MOCK_FIXTURE', 500,
                'the mock produced an invalid contract error response',
                [{'pointer': error, 'issue': 'contract error response failed its own schema'}])
        self.send_json(status, body)

    # -- request reading --------------------------------------------------
    def read_body(self):
        """Return {'present', 'value', 'problem'} without trusting framing headers."""
        encoding = self.headers.get('Transfer-Encoding')
        if encoding:
            return {'present': False, 'value': None, 'problem': ('INVALID_BODY_FRAMING',
                    'transfer-encoded bodies are refused; use Content-Length')}
        raw_length = self.headers.get('Content-Length')
        if raw_length is None:
            return {'present': False, 'value': None, 'problem': None}
        try:
            length = int(raw_length)
        except ValueError:
            return {'present': False, 'value': None,
                    'problem': ('INVALID_BODY_FRAMING', 'invalid Content-Length')}
        if length < 0 or length > MAX_BODY_BYTES:
            return {'present': False, 'value': None,
                    'problem': ('INVALID_BODY_FRAMING', 'body length outside the accepted range')}
        if length == 0:
            return {'present': False, 'value': None, 'problem': None}
        raw = self.rfile.read(length)
        content_type = (self.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        if content_type != 'application/json':
            return {'present': True, 'value': None,
                    'problem': ('UNSUPPORTED_MEDIA_TYPE', 'application/json is required')}
        try:
            return {'present': True, 'value': json.loads(raw), 'problem': None}
        except (ValueError, UnicodeError):
            return {'present': True, 'value': None,
                    'problem': ('MALFORMED_JSON_BODY', 'the body must be valid JSON')}

    def typed_query(self, contract, raw_query):
        kinds = TYPED_QUERY[contract['contract_id']]
        query = {}
        for name, values in raw_query.items():
            if len(values) != 1:
                return None, f'/query/{name}'
            value, declared = values[0], kinds.get(name)
            if declared == 'boolean' and value in ('true', 'false'):
                query[name] = value == 'true'
            elif declared == 'integer':
                try:
                    query[name] = int(value)
                except ValueError:
                    query[name] = value
            else:
                query[name] = value
        return query, None

    # -- dispatch ---------------------------------------------------------
    def dispatch(self):
        url = urlsplit(self.path)
        self.request_id = self.headers.get('x-request-id') or GENERATED_REQUEST_ID
        self.correlation_id = self.headers.get('x-correlation-id')
        if not re.match(r'^req-[a-z0-9][a-z0-9-]{7,63}$', self.request_id):
            return self.send_protocol_error(
                'FIXTURE_INPUT_MISMATCH', 422, 'x-request-id is not a synthetic request identifier',
                [{'pointer': '/headers/x-request-id', 'issue': 'invalid synthetic request id'}])
        if url.path == '/mock/health':
            if self.command != 'GET':
                return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                                'the mock health surface is GET only',
                                                [{'pointer': '', 'issue': self.command}])
            return self.send_json(200, {
                'environment': 'MOCK_ONLY',
                'mode': 'fixture-replay+stateful-scenario',
                'modes': ['replay', 'scenario'],
                'mode_selector': 'X-Mock-Mode: replay|scenario',
                'scenario_namespace': MOCK_NAMESPACE,
                'scenario_preconditions': list(PRECONDITIONS),
                'journeys': [journey['id'] for journey in JOURNEY_CATALOGUE['journeys']],
                'checkpoint': CHECKPOINT,
                'mock_version': MOCK_VERSION,
                'protocol_schema_id': PROTOCOL_SCHEMA_ID,
                'contract_version': '1.0.0',
                'production_approved': False,
                'actual_backend_implementation_claim': False,
                'live_fallback': False,
                'bind': 'loopback-only',
                'proposed_contract_count': len(CONTRACTS),
                'synthetic_fixture_count': len(FIXTURES),
                'observed_fixture_count': len(OBSERVED),
            })
        if url.path == '/mock/reset':
            if self.command != 'POST':
                return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                                'the mock reset surface is POST only')
            if self.headers.get('X-Mock-Reset') != 'reset-local-only':
                return self.send_protocol_error('RESET_DENIED', 403,
                                                'explicit X-Mock-Reset: reset-local-only is required')
            with self.server.lock:
                self.server.operations.clear()
                self.server.scenario.reset()
            return self.send_json(200, {'environment': 'MOCK_ONLY', 'reset': 'local-only',
                                        'scenario_state': 'reset',
                                        'production_approved': False})
        if url.path.startswith('/mock/scenario/'):
            return self.handle_scenario(url)
        return self.handle_contract(url)

    def handle_contract(self, url):
        observed = OBSERVED.get((self.command, url.path))
        if observed:
            return self.handle_observed(observed, url)
        matches = [(contract, match) for contract, pattern in ROUTES
                   if (match := pattern.fullmatch(url.path))]
        if not matches:
            return self.send_protocol_error('UNKNOWN_ROUTE', 404,
                                            'no registered mock route matches this path')
        allowed = [(contract, match) for contract, match in matches if contract['method'] == self.command]
        if not allowed:
            allowed_methods = sorted({contract['method'] for contract, _ in matches})
            return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                            'the method does not match the registered mock route',
                                            [{'pointer': '', 'issue': 'allowed: ' + ', '.join(allowed_methods)}])
        contract, match = allowed[0]
        body_state = self.read_body()
        if body_state['problem']:
            code, message = body_state['problem']
            if body_state['present'] and code == 'MALFORMED_JSON_BODY' and declared_code(contract, ['INVALID_INPUT']):
                return self.send_contract_error(contract, 'INVALID_INPUT',
                                                'the request body is not valid JSON',
                                                '/body', 'the body must be valid JSON')
            if body_state['present'] and code == 'UNSUPPORTED_MEDIA_TYPE' and declared_code(contract, ['INVALID_INPUT']):
                return self.send_contract_error(contract, 'INVALID_INPUT',
                                                'the request content type is not accepted',
                                                '/headers/content-type', 'application/json is required')
            return self.send_protocol_error(code, 400 if code != 'UNSUPPORTED_MEDIA_TYPE' else 415,
                                            message)
        if url.query:
            raw_query = parse_qs(url.query, keep_blank_values=True)
        else:
            raw_query = {}
        query, duplicate = self.typed_query(contract, raw_query)
        if duplicate:
            if declared_code(contract, ['INVALID_INPUT']):
                return self.send_contract_error(contract, 'INVALID_INPUT',
                                                'a query parameter was supplied more than once',
                                                duplicate, 'duplicate query key')
            return self.send_protocol_error('FIXTURE_INPUT_MISMATCH', 422,
                                            'a query parameter was supplied more than once')
        headers = {name: self.headers[name] for name in CURRENT_TOKEN_HEADERS
                   if self.headers.get(name) is not None}
        has_body_kind = 'request' in contract['schemas']
        request = {'path_params': match.groupdict(), 'query': query, 'headers': headers}
        if has_body_kind:
            request['body'] = body_state['value']
        elif body_state['present']:
            if declared_code(contract, ['INVALID_INPUT']):
                return self.send_contract_error(contract, 'INVALID_INPUT',
                                                'this contract accepts no request body',
                                                '/body', 'the contract defines no request body')
            return self.send_protocol_error('FIXTURE_INPUT_MISMATCH', 422,
                                            'this contract accepts no request body')

        if not self.headers.get('X-Mock-Fixture'):
            # Deterministic selection fills only omitted *optional* query parameters from the
            # recorded happy-path request; a supplied value is always compared as supplied.
            reference_fixture = FIXTURES.get(f"{contract['contract_id']}__success__happy_path")
            if reference_fixture is not None:
                for name, value in reference_fixture['request']['query'].items():
                    if name not in request['query'] and name not in REQUIRED_QUERY[contract['contract_id']]:
                        request['query'][name] = value
        mode = (self.headers.get(SCENARIO_HEADER) or '').strip().lower()
        if mode and mode not in (REPLAY_MODE_VALUE, SCENARIO_MODE_VALUE):
            return self.send_protocol_error(
                'FIXTURE_INPUT_MISMATCH', 422, 'the requested mock mode is not registered',
                [{'pointer': '/headers/x-mock-mode', 'issue': 'expected replay or scenario'}])
        if mode == SCENARIO_MODE_VALUE:
            if self.headers.get('X-Mock-Fixture'):
                return self.send_protocol_error(
                    'FIXTURE_INPUT_MISMATCH', 422,
                    'fixture selection cannot be combined with stateful scenario mode',
                    [{'pointer': '/headers/x-mock-fixture',
                      'issue': 'fixture selection may not bypass stateful scenario authorization'}])
            return self.handle_scenario_contract(contract, request)
        selected = self.headers.get('X-Mock-Fixture')
        if selected:
            fixture = FIXTURES.get(selected)
            if fixture is None or fixture['contract_id'] != contract['contract_id']:
                return self.send_protocol_error(
                    'UNKNOWN_FIXTURE', 400,
                    'the requested fixture is not registered for this route',
                    [{'pointer': '/headers/x-mock-fixture', 'issue': 'unknown fixture for contract'}])
            if not self.same_request(fixture, request):
                return self.send_protocol_error(
                    'FIXTURE_INPUT_MISMATCH', 422,
                    'the request does not carry the exact values that recorded this fixture')
            return self.serve_fixture(contract, fixture, request)

        denial = self.auth_denial(contract, request)
        if denial:
            return self.send_contract_error(contract, *denial)
        reference = contract['schemas'].get('request') or contract['schemas'].get('no-body')
        pointer, message = request_violation(reference['schema_id'], request)
        if pointer is not None:
            return self.send_contract_error(contract, 'INVALID_INPUT',
                                            'the request does not satisfy the proposed request schema',
                                            pointer, message)
        for stage in (self.path_scope_denial, self.referential_denial, self.actuation_denial):
            denial = stage(contract, request)
            if denial:
                return self.send_contract_error(contract, *denial)
        fixture = self.select_fixture(contract, request)
        if fixture is None:
            code = declared_code(contract, ['UNSUPPORTED_CAPABILITY'])
            if code:
                return self.send_contract_error(
                    contract, code,
                    'the synthetic adapter records no response for these parameter values',
                    '', 'no deterministic fixture for the supplied values',
                    capability=contract['unsupported_capability'])
            return self.send_protocol_error('FIXTURE_INPUT_MISMATCH', 422,
                                            'no deterministic fixture for the supplied values')
        return self.serve_fixture(contract, fixture, request)

    def select_fixture(self, contract, request):
        """Deterministic selection: variant priority, then fixture id order."""
        priority = ('success', 'pending', 'failure', 'unavailable')
        candidates = sorted(
            (fixture for fixture in FIXTURES.values()
             if fixture['contract_id'] == contract['contract_id']),
            key=lambda fixture: (priority.index(fixture['variant']), fixture['fixture_id']))
        for fixture in candidates:
            if self.same_request(fixture, request):
                return fixture
        return None

    def same_request(self, fixture, request):
        recorded = fixture['request']
        if recorded['path_params'] != request['path_params']:
            return False
        if recorded['query'] != request['query']:
            return False
        if 'body' in recorded and recorded['body'] != request.get('body'):
            return False
        return True

    def auth_denial(self, contract, request):
        """Synthetic authentication precondition."""
        token = request['headers'].get('authorization')
        if contract['authentication_required'] and token != VALID_SYNTHETIC_TOKEN:
            code = declared_code(contract, ['UNAUTHENTICATED', 'INVALID_CREDENTIALS',
                                            'SESSION_EXPIRED'])
            if code:
                return (code, 'the synthetic mock token is required for this contract',
                        '/headers/authorization', 'missing or unrecognized synthetic token')
        return None

    def referential_denial(self, contract, request):
        """Refuse identifiers that no recorded positive fixture addresses."""
        for name, value in request['path_params'].items():
            known = PATH_IDS.get(name)
            if known and value not in known:
                code = declared_code(contract, ['RESOURCE_NOT_FOUND'])
                if code:
                    return (code, 'the addressed resource does not exist in the synthetic catalogue',
                            '/path_params/' + name, 'unknown synthetic resource identifier')
        body = request.get('body')
        if isinstance(body, dict):
            for name, known in BODY_IDS.items():
                value = body.get(name)
                if isinstance(value, str) and value not in known:
                    code = declared_code(contract, ['RESOURCE_NOT_FOUND'])
                    if code:
                        return (code, 'a referenced resource does not exist in the synthetic catalogue',
                                '/body/' + name, 'unknown synthetic resource identifier')
        return None

    def path_scope_denial(self, contract, request):
        """Synthetic farm and unit scope precondition."""
        path = request['path_params']
        farm, unit = path.get('farm_id'), path.get('unit_id')
        if unit is not None:
            if unit not in CATALOGUE_UNITS:
                code = declared_code(contract, ['RESOURCE_NOT_FOUND', 'UNAUTHORIZED_SCOPE'])
                if code:
                    return (code, 'the addressed unit does not exist in the synthetic catalogue',
                            '/path_params/unit_id', 'unknown synthetic unit')
            elif unit not in AUTHORIZED_UNITS:
                code = declared_code(contract, ['UNAUTHORIZED_SCOPE'])
                if code:
                    return (code, 'the synthetic session is not authorized for this unit',
                            '/path_params/unit_id', 'unit outside the authorized synthetic scope')
        if farm is not None:
            if farm not in CATALOGUE_FARMS:
                code = declared_code(contract, ['RESOURCE_NOT_FOUND', 'UNAUTHORIZED_SCOPE'])
                if code:
                    return (code, 'the addressed farm does not exist in the synthetic catalogue',
                            '/path_params/farm_id', 'unknown synthetic farm')
            elif farm not in AUTHORIZED_FARMS:
                code = declared_code(contract, ['UNAUTHORIZED_SCOPE'])
                if code:
                    return (code, 'the synthetic session is not authorized for this farm',
                            '/path_params/farm_id', 'farm outside the authorized synthetic scope')
        return None

    def actuation_denial(self, contract, request):
        """Synthetic actuation precondition: journey context first, then unit capability."""
        contract_id = contract['contract_id']
        path = request['path_params']
        unit = path.get('unit_id')
        if contract_id.startswith('G02-VENT') and unit == 'unit-open-field-01':
            code = declared_code(contract, ['UNAUTHORIZED_SCOPE'])
            if code:
                return (code, 'an open-field unit exposes no greenhouse ventilation',
                        '/path_params/unit_id', 'open-field ventilation refused')
        if contract_id.startswith(SAFETY_CONTRACT_PREFIXES):
            journey = self.headers.get('X-Mock-Journey')
            if journey in ('J1', 'J2', 'J4', 'J5'):
                code = declared_code(contract, ['UNAUTHORIZED_SCOPE'])
                if code:
                    return (code, 'a pre-planting journey exposes no actuation scope',
                            '/headers/x-mock-journey', 'pre-planting actuation refused')
            if (journey, unit) not in (('J3', 'unit-open-field-01'), ('J6', 'unit-greenhouse-01')):
                code = declared_code(contract, ['UNAUTHORIZED_SCOPE'])
                if code:
                    return (code, 'an existing-cultivation journey and matching unit are required',
                            '/headers/x-mock-journey',
                            'no matching synthetic existing-cultivation context')
        return None

    def serve_fixture(self, contract, fixture, request):
        body = copy.deepcopy(fixture['response']['body'])
        if 'request_id' in body:
            body['request_id'] = request['headers'].get('x-request-id', body['request_id'])
        if 'correlation_id' in body:
            body['correlation_id'] = request['headers'].get('x-correlation-id', body.get('correlation_id'))
        reference = fixture['schema_refs']['response']
        if fixture['variant'] in ('success', 'pending'):
            violations = identity_violations(contract, fixture, request)
            if violations:
                return self.send_protocol_error(
                    'INTERNAL_INVALID_MOCK_FIXTURE', 500,
                    'the recorded fixture contradicts the request it declares',
                    [{'pointer': pointer, 'issue': issue} for pointer, issue in violations])
            key = request['headers'].get('x-idempotency-key')
            if key and contract['idempotent']:
                fingerprint = canonical([contract['contract_id'], request['path_params'],
                                         request['query'], request.get('body')]).decode('utf-8')
                with self.server.lock:
                    previous = self.server.operations.get(key)
                    if previous is not None:
                        if previous == fingerprint:
                            code = declared_code(contract, ['DUPLICATE_OPERATION', 'CONFLICT'])
                            if code:
                                return self.send_contract_error(
                                    contract, code,
                                    'the idempotency key already recorded this operation',
                                    '/headers/x-idempotency-key', 'duplicate operation',
                                    related_resource_id=key)
                        code = declared_code(contract, ['CONFLICT', 'DUPLICATE_OPERATION'])
                        if code:
                            return self.send_contract_error(
                                contract, code,
                                'the idempotency key was already used for a different operation',
                                '/headers/x-idempotency-key', 'conflicting operation')
                    self.server.operations[key] = fingerprint
        pointer, message = response_violation(reference, body)
        if pointer is not None:
            return self.send_protocol_error(
                'INTERNAL_INVALID_MOCK_FIXTURE', 500,
                'the recorded fixture response does not satisfy its own schema',
                [{'pointer': pointer, 'issue': 'recorded fixture response is schema-invalid'}])
        self.send_json(fixture['response']['status'], body)

    def handle_observed(self, fixture, url):
        if self.headers.get('X-Mock-Replay') != 'observed':
            return self.send_protocol_error(
                'REPLAY_MODE_REQUIRED', 403,
                'observed fixtures replay only with X-Mock-Replay: observed')
        body_state = self.read_body()
        if body_state['problem']:
            return self.send_protocol_error('REPLAY_REQUEST_MISMATCH', 422,
                                            'the replay request body is not the recorded request')
        recorded = fixture.get('request')
        matches = url.query == '' and (
            (recorded is None and not body_state['present'])
            or (recorded is not None and body_state['present'] and body_state['value'] == recorded))
        if not matches:
            return self.send_protocol_error(
                'REPLAY_REQUEST_MISMATCH', 422,
                'only the exact recorded request can be replayed')
        self.send_json(fixture['http_status'], {
            'environment': 'MOCK_ONLY',
            'provenance': 'OBSERVED_CURRENT_FIXTURE_REPLAY',
            'fixture_id': fixture['fixture_id'],
            'production_approved': False,
            'actual_backend_implementation_claim': False,
            'data': fixture['response'],
        })

    # ------------------------------------------------------------------ scenario surfaces
    def send_scenario(self, name, document):
        schema = SCENARIO_SCHEMA['schemas'][name]
        validator = Draft202012Validator(schema, format_checker=FormatChecker(formats=['date-time']))
        errors = sorted(validator.iter_errors(document), key=lambda error: list(error.absolute_path))
        if errors:
            error = errors[0]
            return self.send_protocol_error(
                'INTERNAL_INVALID_MOCK_FIXTURE', 500,
                'the mock scenario response does not satisfy its own schema',
                [{'pointer': '/' + '/'.join(str(part) for part in error.absolute_path),
                  'issue': error.message[:150]}])
        return self.send_json(200, document)

    def session_snapshot(self):
        state = self.server.scenario
        headers = {name: self.headers[name] for name in CURRENT_TOKEN_HEADERS
                   if self.headers.get(name) is not None}
        actor, refusal = state.authenticate(headers)
        return {
            'environment': 'MOCK_ONLY', 'mode': 'scenario', 'namespace': MOCK_NAMESPACE,
            'schema_version': '1.0.0', 'production_approved': False,
            'actual_backend_implementation_claim': False,
            'authenticated': actor is not None,
            'reason_code': refusal[0] if refusal else None,
            'precondition': state.precondition,
            'preconditions_available': list(PRECONDITIONS),
            'session': ({'auth_session_id': actor['session_id'],
                         'status': actor['session']['status']} if actor else None),
            'account': ({'account_id': actor['account_id'],
                         'identifier': actor['account']['identifier'],
                         'display_name': actor['account']['display_name']} if actor else None),
            'role': actor['account']['role'] if actor else None,
            'membership': actor['account']['membership'] if actor else None,
            'farms': list(actor['account']['farms']) if actor else [],
            'units': list(actor['account']['units']) if actor else [],
            'alert_ids': sorted(state.alerts),
        }

    def state_snapshot(self):
        state = self.server.scenario
        return {
            'environment': 'MOCK_ONLY', 'mode': 'scenario', 'namespace': MOCK_NAMESPACE,
            'schema_version': '1.0.0', 'production_approved': False,
            'actual_backend_implementation_claim': False,
            'precondition': state.precondition,
            'accounts': {account_id: {'role': account['role'],
                                      'membership': account['membership'],
                                      'farms': list(account['farms']),
                                      'units': list(account['units'])}
                         for account_id, account in state.accounts.items()},
            'sessions': state.sessions,
            'operations': state.operations,
            'windows': state.windows,
            'captures': state.captures,
            'uploads': state.uploads,
            'jobs': state.jobs,
            'alerts': state.alerts,
            'scheduler': state.scheduler,
            'notifications': state.notifications,
            'timeline': state.timeline,
        }

    def operation_document(self, record):
        water = dict(record.get('water') or {'reserved_ml': None, 'delivered_ml': None,
                                             'uncertain_ml': None})
        if record['kind'] == 'WINDOW':
            water_state = 'NOT_APPLICABLE'
        elif record['stage'] == 'CONFIRMED':
            water_state = 'KNOWN'
        elif water.get('delivered_ml') is None and water.get('uncertain_ml') is None and \
                water.get('reserved_ml') is not None:
            water_state = 'RESERVED'
        elif water.get('delivered_ml') is None and water.get('uncertain_ml') is None:
            water_state = 'NOT_APPLICABLE'
        elif water.get('delivered_ml') is None:
            water_state = 'UNKNOWN'
        elif water.get('uncertain_ml'):
            water_state = 'PARTIAL'
        else:
            water_state = 'KNOWN'
        document = {
            'environment': 'MOCK_ONLY', 'mode': 'scenario', 'namespace': MOCK_NAMESPACE,
            'schema_version': '1.0.0', 'production_approved': False,
            'actual_backend_implementation_claim': False,
            'provenance': 'SYNTHETIC_STATEFUL_SCENARIO',
            'operation': {
                'operation_id': record['operation_id'],
                'kind': record['kind'],
                'unit_id': record.get('unit_id'),
                'window_id': record.get('window_id'),
                'target': record.get('target'),
                'stage': record['stage'],
                'reason_code': record.get('reason_code'),
                'history': record['history'],
                'physical_state_is_synthetic': True,
                'water': {'reserved_ml': water.get('reserved_ml'),
                          'delivered_ml': water.get('delivered_ml'),
                          'uncertain_ml': water.get('uncertain_ml'),
                          'unit': 'mL',
                          'state': water_state,
                          'reason_code': None},
            },
        }
        return document

    @staticmethod
    def scenario_record(state, identifier):
        if identifier in state.operations:
            return 'operation', state.operations[identifier]
        if identifier in state.pauses:
            return 'pause', state.pauses[identifier]
        if identifier in state.captures:
            return 'capture', state.captures[identifier]
        if identifier in state.jobs:
            return 'job', state.jobs[identifier]
        return None, None

    def lifecycle_document(self, kind, record):
        if kind == 'pause':
            document = {'identifier': record['identifier'], 'kind': 'PAUSE', 'unit_id': None,
                        'crop_session_id': None, 'crop_id': None, 'capture_id': None,
                        'receipt_id': None, 'state': record['state'],
                        'outcome': None, 'reason_code': record.get('reason_code'),
                        'history': [{'event': 'PAUSED', 'at_utc': stamp(0)},
                                    {'event': record['state'],
                                     'at_utc': record.get('resolved_at_utc') or stamp(1)}]}
        elif kind == 'capture':
            history = [{'event': 'REQUESTED', 'at_utc': stamp(0)}]
            if record['status'] not in ('REQUESTED', 'PENDING'):
                history.append({'event': record['status'],
                                'at_utc': record.get('captured_at_utc') or stamp(1)})
            document = {'identifier': record['capture_id'], 'kind': 'CAPTURE',
                        'unit_id': record.get('unit_id'),
                        'crop_session_id': record.get('crop_session_id'),
                        'crop_id': record.get('crop_id'), 'capture_id': record['capture_id'],
                        'receipt_id': record.get('receipt_id'), 'state': record['status'],
                        'outcome': None, 'reason_code': None, 'history': history}
        else:
            document = {'identifier': record['job_id'], 'kind': 'INFERENCE_JOB',
                        'unit_id': record.get('unit_id'),
                        'crop_session_id': record.get('crop_session_id'),
                        'crop_id': record.get('crop_id'),
                        'capture_id': record.get('capture_id'),
                        'receipt_id': record.get('receipt_id'), 'state': record['state'],
                        'outcome': record.get('outcome'),
                        'reason_code': record.get('reason_code'),
                        'history': [{'event': 'QUEUED', 'at_utc': stamp(0)},
                                    {'event': record['state'], 'at_utc': stamp(2)}]}
        document['physical_state_is_synthetic'] = True
        return {'environment': 'MOCK_ONLY', 'mode': 'scenario', 'namespace': MOCK_NAMESPACE,
                'schema_version': '1.0.0', 'production_approved': False,
                'actual_backend_implementation_claim': False,
                'provenance': 'SYNTHETIC_STATEFUL_SCENARIO', 'record': document}

    def handle_scenario(self, url):
        state = self.server.scenario
        path = url.path
        if path == '/mock/scenario/session':
            if self.command != 'GET':
                return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                                'the mock scenario session surface is GET only')
            return self.send_scenario('session', self.session_snapshot())
        if path == '/mock/scenario/state':
            if self.command == 'GET':
                return self.send_scenario('state', self.state_snapshot())
            if self.command != 'POST':
                return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                                'the mock scenario state surface is GET or POST')
            if self.headers.get('X-Mock-Scenario') != 'apply-local-only':
                return self.send_protocol_error(
                    'RESET_DENIED', 403,
                    'explicit X-Mock-Scenario: apply-local-only is required')
            body_state = self.read_body()
            if body_state['problem'] or not isinstance(body_state['value'], dict):
                return self.send_protocol_error(
                    'MALFORMED_JSON_BODY', 400,
                    'a JSON body naming a documented precondition is required')
            name = body_state['value'].get('precondition')
            if not state.apply_precondition(name):
                return self.send_protocol_error(
                    'FIXTURE_INPUT_MISMATCH', 422, 'unknown synthetic precondition',
                    [{'pointer': '/precondition', 'issue': 'not a documented precondition'}])
            with self.server.lock:
                for key in [item for item in self.server.operations if item.startswith('idem:')]:
                    self.server.operations.pop(key, None)
            return self.send_scenario('state', self.state_snapshot())
        if path == '/mock/scenario/journeys':
            if self.command != 'GET':
                return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                                'the mock journey catalogue is GET only')
            journeys = [{'id': journey['id'], 'environment': journey['environment'],
                         'stage': journey['stage'], 'selection': journey['selection'],
                         'steps': len(journey['steps']),
                         'contracts': journey['contracts'],
                         'unavailable': journey.get('unavailable', [])}
                        for journey in JOURNEY_CATALOGUE['journeys']]
            return self.send_scenario('journeyCatalogue', {
                'environment': 'MOCK_ONLY', 'mode': 'scenario', 'namespace': MOCK_NAMESPACE,
                'schema_version': '1.0.0', 'production_approved': False,
                'actual_backend_implementation_claim': False, 'journeys': journeys})
        match = re.fullmatch(r'/mock/scenario/operations/([A-Za-z0-9-]+)', path)
        if match:
            if self.command != 'GET':
                return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                                'the mock operation surface is GET only')
            kind, record = self.scenario_record(state, match.group(1))
            if kind is None:
                return self.send_protocol_error('UNKNOWN_ROUTE', 404,
                                                'no synthetic operation has that identifier')
            if kind != 'operation':
                return self.send_protocol_error(
                    'UNKNOWN_ROUTE', 404,
                    'that identifier is a capture or inference job, not an equipment operation')
            return self.send_scenario('operation', self.operation_document(record))
        match = re.fullmatch(r'/mock/scenario/lifecycles/([A-Za-z0-9-]+)', path)
        if match:
            if self.command != 'GET':
                return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                                'the mock lifecycle surface is GET only')
            kind, record = self.scenario_record(state, match.group(1))
            if kind is None:
                return self.send_protocol_error('UNKNOWN_ROUTE', 404,
                                                'no synthetic lifecycle record has that identifier')
            if kind == 'operation':
                return self.send_scenario('operation', self.operation_document(record))
            return self.send_scenario('lifecycle', self.lifecycle_document(kind, record))
        match = re.fullmatch(r'/mock/scenario/operations/([A-Za-z0-9-]+)/advance', path)
        if match:
            if self.command != 'POST':
                return self.send_protocol_error('METHOD_NOT_ALLOWED', 405,
                                                'the mock operation advance surface is POST only')
            if self.headers.get('X-Mock-Scenario') != 'apply-local-only':
                return self.send_protocol_error(
                    'RESET_DENIED', 403,
                    'explicit X-Mock-Scenario: apply-local-only is required')
            body_state = self.read_body()
            if body_state['problem'] or not isinstance(body_state['value'], dict):
                return self.send_protocol_error('MALFORMED_JSON_BODY', 400,
                                                'a JSON body naming a deterministic event is required')
            identifier = match.group(1)
            kind, record = self.scenario_record(state, identifier)
            if kind is None:
                return self.send_protocol_error('UNKNOWN_ROUTE', 404,
                                                'no synthetic operation has that identifier')
            result = state.advance(identifier, body_state['value'].get('event'),
                                   body_state['value'])
            if result is None or 'error' in result:
                return self.send_protocol_error(
                    'FIXTURE_INPUT_MISMATCH', 422,
                    'the requested deterministic transition is refused',
                    [{'pointer': '/event',
                      'issue': (result or {}).get('error', 'unknown synthetic identifier')}])
            if kind == 'operation':
                return self.send_scenario('operation', self.operation_document(result))
            return self.send_scenario('lifecycle', self.lifecycle_document(kind, result))
        return self.send_protocol_error('UNKNOWN_ROUTE', 404,
                                        'no mock scenario surface matches this path')

    REFUSAL_FALLBACKS = {
        'UNAUTHENTICATED': ('UNAUTHENTICATED', 'INVALID_INPUT'),
        'SESSION_EXPIRED': ('SESSION_EXPIRED', 'UNAUTHENTICATED', 'INVALID_INPUT'),
        'INVALID_CREDENTIALS': ('INVALID_CREDENTIALS', 'INVALID_INPUT'),
        'UNAUTHORIZED_SCOPE': ('UNAUTHORIZED_SCOPE', 'UNAUTHENTICATED', 'INVALID_INPUT'),
        'RESOURCE_NOT_FOUND': ('RESOURCE_NOT_FOUND', 'UNAUTHORIZED_SCOPE', 'INVALID_INPUT'),
        'CONFLICT': ('CONFLICT', 'DUPLICATE_OPERATION', 'INVALID_INPUT'),
        'DUPLICATE_OPERATION': ('DUPLICATE_OPERATION', 'CONFLICT', 'INVALID_INPUT'),
        'INVALID_INPUT': ('INVALID_INPUT',),
    }

    def send_scenario_refusal(self, contract, refusal):
        """Express a synthetic refusal with a code this contract actually declares."""
        code, message, pointer, issue = refusal
        candidates = self.REFUSAL_FALLBACKS.get(code, (code,))
        chosen = declared_code(contract, list(candidates))
        if chosen is None:
            return self.send_protocol_error(
                'UNDECLARED_CONTRACT_ERROR', 500,
                'the mock refused to present a refusal this contract does not declare',
                [{'pointer': '/error/code', 'issue': f'{code} is not declared'}])
        if chosen != code:
            message = f'{message} (the contract declares this refusal as {chosen})'
        return self.send_contract_error(contract, chosen, message, pointer, issue)

    def handle_scenario_contract(self, contract, request):
        """Scenario mode order: authentication, request shape, authorization, journey, idempotency."""
        state = self.server.scenario
        actor = None
        if contract['authentication_required']:
            actor, refusal = state.authenticate(request['headers'])
            if refusal:
                return self.send_scenario_refusal(contract, refusal)
        reference = contract['schemas'].get('request') or contract['schemas'].get('no-body')
        pointer, message = request_violation(reference['schema_id'], request)
        if pointer is not None:
            return self.send_contract_error(contract, 'INVALID_INPUT',
                                            'the request does not satisfy the proposed request schema',
                                            pointer, message)
        if actor is not None:
            refusal = state.authorize(contract['contract_id'], request, actor)
            if refusal:
                return self.send_scenario_refusal(contract, refusal)
        journey = (self.headers.get('X-Mock-Journey') or '').strip().upper() or None
        if actor is not None:
            refusal = state.journey_refusal(contract['contract_id'], request, journey)
            if refusal:
                return self.send_scenario_refusal(contract, refusal)
            key = request['headers'].get('x-idempotency-key')
            if key and contract['idempotent']:
                fingerprint = canonical([contract['contract_id'], request['path_params'],
                                         request['query'],
                                         request.get('body')]).decode('utf-8')
                with self.server.lock:
                    previous = self.server.operations.get('idem:' + key)
                    if previous is not None:
                        if previous == fingerprint:
                            code = declared_code(contract, ['DUPLICATE_OPERATION', 'CONFLICT'])
                            if code:
                                return self.send_contract_error(
                                    contract, code,
                                    'the idempotency key already recorded this operation',
                                    '/headers/x-idempotency-key', 'duplicate operation',
                                    related_resource_id=key)
                        code = declared_code(contract, ['CONFLICT', 'DUPLICATE_OPERATION'])
                        if code:
                            return self.send_contract_error(
                                contract, code,
                                'the idempotency key was already used for a different operation',
                                '/headers/x-idempotency-key', 'conflicting operation')
                    self.server.operations['idem:' + key] = fingerprint
        refusal, payload = self.scenario_contract_response(contract, request, actor, journey)
        if refusal:
            return self.send_scenario_refusal(contract, refusal)
        status, body = payload
        body = echo_payload(body, request)
        body = scenario_responses.addressed_scope(state, request, body)
        kind = 'success' if status < 300 else ('pending' if status == 202 else 'success')
        schema_ref = contract['schemas'][kind]
        pointer, message = first_error(schema_ref['schema_id'], body)
        if pointer is not None:
            return self.send_protocol_error(
                'INTERNAL_INVALID_MOCK_FIXTURE', 500,
                'the synthetic scenario response does not satisfy the contract schema',
                [{'pointer': pointer, 'issue': message[:150]}])
        return self.send_json(status, body)

    def scenario_contract_response(self, contract, request, actor, journey):
        state = self.server.scenario
        state.journey = journey
        cid = contract['contract_id']
        fixtures = FIXTURES
        if cid == 'G01-AUTH-LOGIN-V1':
            result, refusal = state.login(request.get('body') or {})
            if refusal:
                return refusal, None
            actor = {'session_id': result['session_id'], 'account_id': result['account_id'],
                     'account': state.accounts[result['account_id']]}
            return None, scenario_responses.login_response(fixtures, state, actor, request)
        if cid == 'G01-AUTH-LOGOUT-V1':
            result, refusal = state.logout(request.get('body') or {}, actor)
            if refusal:
                return refusal, None
            return None, scenario_responses.logout_response(fixtures, state, result, request)
        if cid == 'G01-AUTH-REFRESH-V1':
            result, refusal = state.refresh(request.get('body') or {})
            if refusal:
                return refusal, None
            return None, scenario_responses.refresh_response(fixtures, state, result, request)
        if cid == 'G02-PUMP-INTENT-V1':
            record = state.create_irrigation(request, actor)
            return None, scenario_responses.irrigation_intent_response(fixtures, state, record,
                                                                       request)
        if cid == 'G02-PUMP-STOP-V1':
            record, refusal = state.stop_irrigation(request, actor)
            if refusal:
                return refusal, None
            return None, scenario_responses.irrigation_stop_response(fixtures, state, record,
                                                                     request)
        if cid == 'G02-VENT-INTENT-V1':
            record, refusal = state.create_window(request, actor)
            if refusal:
                return refusal, None
            return None, scenario_responses.window_intent_response(fixtures, state, record, request)
        if cid == 'G03-CAMERA-CAPTURE-V1':
            record = state.create_capture(request, actor)
            return None, scenario_responses.capture_response(fixtures, state, record, request)
        if cid == 'G03-CAMERA-CAPTURE-STATUS-V1':
            capture = state.captures.get(request['path_params'].get('capture_id'))
            if capture is None:
                return ('RESOURCE_NOT_FOUND',
                        'the addressed synthetic capture does not exist',
                        '/path_params/capture_id', 'unknown synthetic capture'), None
            if capture['account'] != actor['account_id']:
                return ('UNAUTHORIZED_SCOPE', 'the synthetic session is not authorized for this scope',
                        '/path_params/capture_id', 'capture owned by another synthetic account'), None
            return None, scenario_responses.capture_status_response(fixtures, state, capture,
                                                                    request)
        if cid == 'G03-IMAGE-UPLOAD-V1':
            record, refusal = state.register_upload(request, actor)
            if refusal:
                return refusal, None
            job, refusal = state.create_job({'body': {'receipt_id': record['receipt_id']}}, actor)
            if refusal:
                return refusal, None
            record['job_id'] = job['job_id']
            return None, scenario_responses.upload_response(fixtures, state, record, request)
        if cid == 'G03-DISEASE-JOB-V1':
            job = state.jobs.get(request['path_params'].get('job_id'))
            if job is None:
                return ('RESOURCE_NOT_FOUND',
                        'the addressed synthetic inference job does not exist',
                        '/path_params/job_id', 'unknown synthetic inference job'), None
            if job['account'] != actor['account_id']:
                return ('UNAUTHORIZED_SCOPE', 'the synthetic session is not authorized for this scope',
                        '/path_params/job_id', 'job owned by another synthetic account'), None
            return None, scenario_responses.job_response(fixtures, state, job, request)
        if cid in ('G04-ALERTS-ACK-V1', 'G04-ALERTS-RESOLVE-V1'):
            alert, refusal = state.authorize_alert(request['path_params'].get('alert_id'), actor)
            if refusal:
                return refusal, None
            action = 'acknowledge' if cid == 'G04-ALERTS-ACK-V1' else 'resolve'
            if action == 'resolve' and alert['status'] == 'RESOLVED':
                return ('CONFLICT', 'the synthetic alert is already resolved',
                        '/path_params/alert_id', 'terminal synthetic alert'), None
            alert['status'] = 'ACKNOWLEDGED' if action == 'acknowledge' else 'RESOLVED'
            return None, scenario_responses.alert_response(fixtures, cid, alert, request, action)
        if cid == 'G02-AUTOMATION-PAUSE-V1':
            record = state.pause_scheduler(request, actor)
            return None, scenario_responses.pause_response(fixtures, state, record, request)
        if cid == 'G06-PREPLANT-PERSIST-V1':
            return None, scenario_responses.preplant_response(fixtures, cid, request, state)
        return None, scenario_responses.read_response(fixtures, cid, request, actor, state)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = dispatch


def build_server(host, port):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.operations = {}
    server.scenario = ScenarioState(FIXTURES)
    server.lock = threading.Lock()
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--mode', choices=['both', 'replay', 'scenario'], default='both',
                        help='advertised mode label; the mode itself is negotiated per request '
                             'with X-Mock-Mode')
    args = parser.parse_args(argv)
    if args.host != '127.0.0.1' or not 1024 <= args.port <= 65535:
        parser.error('mock requires 127.0.0.1 as the loopback bind address and a port from 1024 to 65535')
    server = build_server(args.host, args.port)
    server.mode_label = args.mode
    print(json.dumps({'environment': 'MOCK_ONLY', 'bind': f'{args.host}:{args.port}',
                      'mode_label': args.mode, 'checkpoint': CHECKPOINT,
                      'mock_version': MOCK_VERSION,
                      'proposed_contract_count': len(CONTRACTS),
                      'synthetic_fixture_count': len(FIXTURES)}), flush=True)

    def stop(signum, frame):  # noqa: ARG001
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        server.serve_forever(poll_interval=0.05)
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
