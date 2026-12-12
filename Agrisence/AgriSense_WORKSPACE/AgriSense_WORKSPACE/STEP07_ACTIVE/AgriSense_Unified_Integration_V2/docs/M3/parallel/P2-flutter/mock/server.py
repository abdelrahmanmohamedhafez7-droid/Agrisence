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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
from validate_cp02b_r1b import ERROR_CODES, UNAVAILABLE_CODES, Context, canonical  # noqa: E402
from audit_cp02b_r2a import (  # noqa: E402
    AUTHORIZED_FARMS, AUTHORIZED_UNITS, ECHO_RULES, OTHER_FARMS, OTHER_UNITS,
    resolve as resolve_pointer,
)

CHECKPOINT = 'P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION'
MOCK_VERSION = '2.0.0'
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
                'mode': 'fixture-replay',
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
            return self.send_json(200, {'environment': 'MOCK_ONLY', 'reset': 'local-only',
                                        'production_approved': False})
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

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = dispatch


def build_server(host, port):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.operations = {}
    server.lock = threading.Lock()
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--scenario', choices=['fixture-replay'], default='fixture-replay')
    args = parser.parse_args(argv)
    if args.host != '127.0.0.1' or not 1024 <= args.port <= 65535:
        parser.error('mock requires 127.0.0.1 as the loopback bind address and a port from 1024 to 65535')
    server = build_server(args.host, args.port)
    print(json.dumps({'environment': 'MOCK_ONLY', 'bind': f'{args.host}:{args.port}',
                      'checkpoint': CHECKPOINT, 'mock_version': MOCK_VERSION,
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
