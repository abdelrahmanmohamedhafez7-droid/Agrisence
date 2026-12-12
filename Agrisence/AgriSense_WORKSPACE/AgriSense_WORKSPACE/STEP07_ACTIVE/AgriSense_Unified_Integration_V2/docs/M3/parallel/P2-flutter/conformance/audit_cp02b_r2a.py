"""CP02B-R2A deterministic semantic audit of the synthetic proposed fixtures.

Read-only. For every synthetic fixture this module compares the declared request with the
expected response according to the proposed contract that the fixture claims, and reports each
violation as a separate finding. JSON Schema validity alone is not treated as semantic proof:
the audit checks resource identity, scope, correlation, query filters, pagination, lifecycle and
timestamp ordering, unknown/unavailable nullity, actuation safety constants, error-envelope
conformance and cross-fixture resource consistency.

It contacts no network, starts no server, reads no credentials, mutates nothing and approves
nothing. Run:

    python conformance/audit_cp02b_r2a.py [--output evidence/cp02b-r2a/fixture-semantic-audit.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
from validate_cp02b_r1b import ERROR_CODES, UNAVAILABLE_CODES, Context  # noqa: E402

CHECKPOINT = 'P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION'
R2A_ENTRY = 'c6c0a45a31bf609d3f670be6f29b6f134c14d1f1'
INDEX_PATH = 'contracts/proposed/contract-index.json'
FIXTURE_DIR = 'fixtures/proposed'
FIXTURE_MANIFEST = 'fixtures/proposed/fixture-manifest.json'
STAGE_ORDER = ['REQUESTED', 'AUTHORIZED', 'DISPATCHED', 'ACKNOWLEDGED', 'CONFIRMED']
TERMINAL_STAGES = ['CONFIRMED', 'FAILED', 'UNKNOWN', 'CANCELLED']
UNKNOWN_STATES = ['UNKNOWN', 'UNAVAILABLE', 'NOT_APPLICABLE']
UNIT_ENVIRONMENT = {'unit-greenhouse-01': 'greenhouse', 'unit-open-field-01': 'open_field'}
UNIT_FARM = {'unit-greenhouse-01': 'farm-nile-delta-01', 'unit-open-field-01': 'farm-nile-delta-01'}

# ---------------------------------------------------------------------------
# Per-contract request/response echo rules
#
# ('<pointer>', (<source>, <key>), <description>)
#   source 'path'  -> request.path_params[key]
#   source 'body'  -> request.body[key]
#   source 'query' -> request.query[key]
#   source 'scope' -> fixture.scope[key]
#   source 'const' -> a literal the proposed contract requires
# Only pointers that the proposed success/pending schema actually defines for the contract are
# listed, so a rule never invents a field.
# ---------------------------------------------------------------------------
ECHO_RULES = {
    'G01-AUTH-LOGIN-V1': [
        ('/data/session/status', ('const', 'ACTIVE'), 'sign-in establishes an active proposed session'),
        ('/data/tokens/token_type', ('const', 'Bearer'), 'token type'),
    ],
    'G01-AUTH-LOGOUT-V1': [
        ('/data/session/auth_session_id', ('body', 'auth_session_id'), 'sign-out addresses the submitted session'),
        ('/data/session/status', ('const', 'SIGNED_OUT'), 'sign-out result'),
    ],
    'G01-AUTH-REFRESH-V1': [
        ('/data/session/status', ('const', 'ACTIVE'), 'refresh keeps the proposed session active'),
    ],
    'G01-MEMBERSHIPS-V1': [
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G01-FARMS-LIST-V1': [
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G01-UNITS-LIST-V1': [
        ('/data/farm_id', ('path', 'farm_id'), 'unit list is scoped to the requested farm'),
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G01-DEVICES-LIST-V1': [
        ('/data/unit_id', ('path', 'unit_id'), 'device list is scoped to the requested unit'),
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G01-SESSIONS-LIST-V1': [
        ('/data/unit_id', ('path', 'unit_id'), 'session list is scoped to the requested unit'),
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G01-IMAGE-HISTORY-V1': [
        ('/data/unit_id', ('path', 'unit_id'), 'image history is scoped to the requested unit'),
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G01-REPORTS-EXPORT-V1': [
        ('/data/report/scope/unit_id', ('path', 'unit_id'), 'report scope matches the requested unit'),
        ('/data/report/scope/period_start_utc', ('query', 'period_start_utc'), 'report window start'),
        ('/data/report/scope/period_end_utc', ('query', 'period_end_utc'), 'report window end'),
    ],
    'G02-AUTOMATION-STATUS-V1': [
        ('/data/execution_authority', ('const', 'BACKEND_ONLY'), 'actuation authority stays backend-only'),
        ('/data/client_direct_actuation_permitted', ('const', False), 'clients never actuate directly'),
    ],
    'G02-SCHEDULER-JOBS-V1': [
        ('/data/unit_id', ('path', 'unit_id'), 'job list is scoped to the requested unit'),
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G02-AUTOMATION-PAUSE-V1': [
        ('/data/scheduler/state', ('const', 'PAUSED'), 'pause result'),
        ('/data/execution_authority', ('const', 'BACKEND_ONLY'), 'actuation authority stays backend-only'),
        ('/data/client_direct_actuation_permitted', ('const', False), 'clients never actuate directly'),
    ],
    'G02-PUMP-INTENT-V1': [
        ('/data/intent/crop_session_id', ('body', 'crop_session_id'), 'intent is bound to the requested crop session'),
        ('/data/intent/trigger', ('body', 'trigger'), 'intent echoes the requested trigger'),
        ('/data/intent/execution_authority', ('const', 'BACKEND_ONLY'), 'actuation authority stays backend-only'),
        ('/data/intent/client_direct_actuation_permitted', ('const', False), 'clients never actuate directly'),
    ],
    'G02-PUMP-STOP-V1': [
        ('/data/intent/intent_id', ('body', 'intent_id'), 'stop addresses the submitted intent'),
        ('/data/intent/execution_authority', ('const', 'BACKEND_ONLY'), 'actuation authority stays backend-only'),
        ('/data/intent/client_direct_actuation_permitted', ('const', False), 'clients never actuate directly'),
    ],
    'G02-VENT-INTENT-V1': [
        ('/data/window/window_id', ('path', 'window_id'), 'intent addresses exactly the requested window'),
        ('/data/window/requested_target', ('body', 'target'), 'intent echoes the requested target'),
        ('/data/window/execution_authority', ('const', 'BACKEND_ONLY'), 'actuation authority stays backend-only'),
        ('/data/window/client_direct_actuation_permitted', ('const', False), 'clients never actuate directly'),
    ],
    'G02-TELEMETRY-HISTORY-V1': [
        ('/data/unit_id', ('path', 'unit_id'), 'series is scoped to the requested unit'),
        ('/data/sensor_id', ('query', 'sensor_id'), 'series echoes the requested sensor'),
        ('/data/feature_key', ('query', 'feature_key'), 'series echoes the requested feature'),
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G03-CAMERA-CAPTURE-V1': [
        ('/data/capture/crop_session_id', ('body', 'crop_session_id'), 'capture is bound to the requested crop session'),
        ('/data/capture/crop_id', ('body', 'crop_id'), 'capture echoes the requested crop'),
        ('/data/capture/receipt_id', ('const', None), 'a capture request never produces an upload receipt'),
        ('/data/guidance/crop_id', ('body', 'crop_id'), 'guidance is for the requested crop'),
    ],
    'G03-CAMERA-CAPTURE-STATUS-V1': [
        ('/data/capture/capture_id', ('path', 'capture_id'), 'status describes exactly the requested capture'),
    ],
    'G03-IMAGE-UPLOAD-V1': [
        ('/data/upload/capture_id', ('body', 'capture_id'), 'receipt is bound to the uploaded capture'),
        ('/data/upload/crop_session_id', ('body', 'crop_session_id'), 'receipt echoes the crop session'),
        ('/data/upload/crop_id', ('body', 'crop_id'), 'receipt echoes the crop'),
        ('/data/upload/content_type', ('body', 'content_type'), 'receipt echoes the uploaded content type'),
        ('/data/upload/content_length_bytes', ('body', 'content_length_bytes'), 'receipt echoes the uploaded length'),
        ('/data/upload/sha256', ('body', 'sha256'), 'receipt echoes the uploaded digest'),
        ('/data/upload/diagnosis_status', ('const', 'NOT_DIAGNOSED_RECEIPT_ONLY'),
         'an upload receipt is never a diagnosis'),
        ('/data/upload/inference_job_id', ('const', None), 'a receipt never carries an inference job'),
    ],
    'G03-DISEASE-JOB-V1': [
        ('/data/job/job_id', ('path', 'job_id'), 'job describes exactly the requested inference job'),
        ('/data/rule5/advisory/automatic_treatment', ('const', False), 'no automatic treatment'),
        ('/data/rule5/advisory/diagnosis_confirmed', ('const', False), 'no confirmed diagnosis'),
    ],
    'G04-ALERTS-LIST-V1': [
        ('/data/unit_id', ('path', 'unit_id'), 'alert list is scoped to the requested unit'),
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G04-ALERTS-ACK-V1': [
        ('/data/alert/alert_id', ('path', 'alert_id'), 'acknowledgement addresses exactly the requested alert'),
        ('/data/alert/status', ('const', 'ACKNOWLEDGED'), 'acknowledgement result'),
    ],
    'G04-ALERTS-RESOLVE-V1': [
        ('/data/alert/alert_id', ('path', 'alert_id'), 'resolution addresses exactly the requested alert'),
        ('/data/alert/status', ('const', 'RESOLVED'), 'resolution result'),
        ('/data/alert/resolution_code', ('body', 'resolution_code'), 'resolution echoes the submitted code'),
    ],
    'G04-NOTIF-PREFS-V1': [
        ('/data/preferences', ('body', 'preferences'), 'stored preferences echo the submitted preferences'),
    ],
    'G05-COMPONENTS-ROLLOUT-V1': [
        ('/data/pagination/page_size', ('query', 'page_size'), 'pagination echoes the requested page size'),
    ],
    'G06-PREPLANT-PERSIST-V1': [
        ('/data/record/crop_session_id', ('body', 'crop_session_id'), 'record echoes the crop session'),
        ('/data/record/selected_crop_id', ('body', 'selected_crop_id'), 'record echoes the selected crop'),
        ('/data/safety/actuation_permitted', ('const', False), 'a pre-planting record never actuates'),
        ('/data/safety/planting_clearance_authorized', ('const', False),
         'a pre-planting record is not a clearance'),
    ],
}

# Query filters that a list response must honour when the item objects carry the same key.
LIST_FILTERS = ('status', 'severity', 'environment', 'state')

# Immutable attributes used for cross-fixture resource consistency. Mutable state (status,
# lifecycle, position, timestamps, acknowledgement, resolution) is deliberately excluded.
RESOURCE_SPECS = {
    'capture': ('capture_id', ('crop_session_id', 'crop_id')),
    'job': ('job_id', ('capture_id', 'receipt_id', 'crop.crop_id')),
    'alert': ('alert_id', ('farm_id', 'unit_id', 'category', 'severity', 'crop_session_id', 'window_id')),
    'intent': ('intent_id', ('crop_session_id', 'trigger')),
    'upload': ('receipt_id', ('capture_id', 'crop_session_id', 'crop_id', 'content_type',
                              'content_length_bytes', 'sha256')),
    'report': ('report_id', ('scope.unit_id', 'scope.period_start_utc', 'scope.period_end_utc')),
    'record': ('record_id', ('crop_session_id', 'selected_crop_id')),
    'series': ('sensor_id', ('feature_key', 'unit', 'unit_status')),
}

# Authorization scope the synthetic catalogue actually defines. A negative 'unauthorized scope'
# fixture must address something outside it, otherwise the declared failure is not exercised.
AUTHORIZED_FARMS = ('farm-nile-delta-01',)
AUTHORIZED_UNITS = ('unit-greenhouse-01', 'unit-open-field-01')
# The synthetic catalogue also holds a second, unauthorized farm and unit: they exist (an attempt
# on them is a scope refusal) but they are not addressable by the mock token.
OTHER_FARMS = ('farm-other-99', 'farm-fayoum-02')
OTHER_UNITS = ('unit-other-99',)
VALID_SYNTHETIC_TOKEN = 'Bearer mock-access-token-0001'
PATH_SCOPE_KEYS = ('farm_id', 'unit_id')
BODY_RESOURCE_KEYS = ('auth_session_id', 'intent_id', 'capture_id', 'job_id', 'alert_id', 'crop_session_id')
# Scenarios whose precondition is synthetic mock state or client intent rather than something the
# closed request schema can express. They are recorded as explicit dispositions, not as defects.
SCENARIO_PRECONDITIONS = ('CONFLICT', 'DUPLICATE_OPERATION', 'UNSUPPORTED_CAPABILITY')

RULES = [
    ('ENV-01', 'Fixture identity, contract identity and synthetic provenance flags'),
    ('ENV-02', 'Method, exact mock path, expected status and schema-reference kinds'),
    ('ENV-03', 'Declared scope block agrees with the path parameters and the indexed contract scope'),
    ('ENV-04', 'Response scope block echoes the declared request scope'),
    ('ENV-05', 'Request and correlation identifiers are echoed, and no synthetic secret is echoed back'),
    ('SEM-01', 'Response resource identity and request body identity echo the addressed request'),
    ('SEM-02', 'Declared response state constants hold for the variant'),
    ('SEM-03', 'Query filters are honoured by every list the response returns'),
    ('SEM-04', 'Pagination counters agree with the returned collections'),
    ('SEM-05', 'Lifecycle stage, terminal timestamps and timestamp ordering are consistent'),
    ('SEM-06', 'Unknown and unavailable values stay null and are never replaced by zero'),
    ('SEM-07', 'A requested target never becomes a confirmed physical state without evidence'),
    ('SEM-08', 'Capture receipts are never presented as disease inference'),
    ('SEM-09', 'Error envelope code, category, HTTP status and details agree with the contract'),
    ('SEM-10', 'Intentionally invalid requests are rejected at the declared location'),
    ('SEM-11', 'The same synthetic resource keeps the same immutable attributes in every fixture'),
    ('SEM-12', 'A negative fixture request actually exhibits the failure it declares'),
]


def unit_farm(unit):
    return UNIT_FARM.get(unit)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def walk(node, pointer=''):
    """Yield (pointer, leaf) for every leaf of a JSON document; '*' for array indexes."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield from walk(value, f'{pointer}/{key}')
    elif isinstance(node, list):
        for value in node:
            yield from walk(value, f'{pointer}/*')
    else:
        yield pointer, node


def resolve(document, pointer):
    """Return (found, value) for a JSON pointer, tolerating '*' array indexes."""
    node = document
    for segment in pointer.strip('/').split('/') if pointer.strip('/') else []:
        if isinstance(node, list) and segment == '*':
            return True, node
        if isinstance(node, list):
            try:
                node = node[int(segment)]
                continue
            except (ValueError, IndexError):
                return False, None
        if not isinstance(node, dict) or segment not in node:
            return False, None
        node = node[segment]
    return True, node


def objects_with(node, keys, pointer='', parent=None):
    """Yield (pointer, object) for every dict carrying all of `keys`."""
    if isinstance(node, dict):
        if all(key in node for key in keys):
            yield pointer, node
        for key, value in node.items():
            yield from objects_with(value, keys, f'{pointer}/{key}', node)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from objects_with(value, keys, f'{pointer}/{index}', None)


def arrays_of_objects(data):
    """Yield (pointer, list) for every array of objects inside a response data block."""
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
                yield f'/data/{key}', value
            else:
                yield from arrays_of_objects(value)
    elif isinstance(data, list):
        for value in data:
            yield from arrays_of_objects(value)


def parse_ts(value):
    if not isinstance(value, str) or not value.endswith('Z'):
        return None
    try:
        return datetime.fromisoformat(value[:-1])
    except ValueError:
        return None


def first_error_path(ctx, schema_id, instance):
    errors = sorted(ctx.validator(schema_id).iter_errors(instance), key=lambda e: list(e.absolute_path))
    if not errors:
        return None, None
    error = errors[0]
    return '/' + '/'.join(str(part) for part in error.absolute_path), error.message


DEFAULT_CLASSIFICATION = {
    'ENV-01': 'METADATA_DEFECT',
    'ENV-02': 'METADATA_DEFECT',
    'ENV-03': 'METADATA_DEFECT',
    'ENV-04': 'RESPONSE_DEFECT',
    'ENV-05': 'RESPONSE_DEFECT',
    'SEM-10': 'REQUEST_DEFECT',
}


def finding(rule, expected, actual, pointer=None, classification=None):
    return {'rule': rule, 'expected': expected, 'actual': actual, 'pointer': pointer,
            'classification': classification or DEFAULT_CLASSIFICATION.get(rule, 'RESPONSE_DEFECT')}


# ---------------------------------------------------------------------------
# Individual audit rules
# ---------------------------------------------------------------------------

def audit_envelope(fixture, contract, ctx, record):
    findings = []
    cid, variant, scenario = fixture['contract_id'], fixture['variant'], fixture['scenario']
    if fixture['fixture_id'] != f'{cid}__{variant}__{scenario.lower()}':
        findings.append(finding('ENV-01', f'fixture_id {cid}__{variant}__{scenario.lower()}',
                                fixture['fixture_id']))
    if (fixture['classification'] != 'PROPOSED_MOCK_ONLY' or fixture['production_approved'] is not False
            or fixture['actual_backend_implementation_claim'] is not False):
        findings.append(finding('ENV-01', 'PROPOSED_MOCK_ONLY with false production and backend claims',
                                {k: fixture[k] for k in ('classification', 'production_approved',
                                                         'actual_backend_implementation_claim')}))
    provenance = fixture['synthetic_provenance']
    if provenance.get('synthetic') is not True or provenance.get('source_observation') is not None:
        findings.append(finding('ENV-01', 'synthetic provenance with no observation',
                                provenance))
    if (fixture['contract_version'], fixture['schema_version']) != ('1.0.0', '1.0.0'):
        findings.append(finding('ENV-01', 'contract_version 1.0.0 and schema_version 1.0.0',
                                [fixture['contract_version'], fixture['schema_version']]))
    if fixture['http_method'] != contract['method']:
        findings.append(finding('ENV-02', contract['method'], fixture['http_method'], 'http_method'))
    expected_path = contract['path']
    for key, value in fixture['request']['path_params'].items():
        expected_path = expected_path.replace('{' + key + '}', value)
    if fixture['mock_path'] != expected_path:
        findings.append(finding('ENV-02', expected_path, fixture['mock_path'], 'mock_path'))
    if fixture['response']['status'] != fixture['expected_status']:
        findings.append(finding('ENV-02', fixture['expected_status'], fixture['response']['status'],
                                'response/status'))
    if fixture['variant'] == 'success' and fixture['expected_status'] != contract['success_status']:
        findings.append(finding('ENV-02', contract['success_status'], fixture['expected_status'],
                                'expected_status'))
    if fixture['variant'] == 'pending' and fixture['expected_status'] != contract['pending_status']:
        findings.append(finding('ENV-02', contract['pending_status'], fixture['expected_status'],
                                'expected_status'))
    checks = {
        'request': fixture['schema_refs']['request'],
        'response': fixture['schema_refs']['response'],
    }
    request_kind = 'request' if 'request' in contract['schemas'] else 'no-body'
    if not checks['request'].endswith(f':{request_kind}:1.0.0'):
        findings.append(finding('ENV-02', f'{request_kind} request schema',
                                checks['request'], 'schema_refs/request'))
    if not checks['response'].endswith(f':{variant}:1.0.0') and not (
            variant == 'success' and checks['response'].endswith(':success:1.0.0')):
        findings.append(finding('ENV-02', f'{variant} response schema',
                                checks['response'], 'schema_refs/response'))
    if scenario == 'PENDING_OPERATION' and not checks['response'].endswith(':pending:1.0.0'):
        findings.append(finding('ENV-02', 'pending response schema', checks['response'],
                                'schema_refs/response'))
    return findings


def audit_scope(fixture, contract, ctx, record):
    findings = []
    scope, request = fixture['scope'], fixture['request']
    body = fixture['response']['body']
    if scope is None:
        # A failure response resolves no scope; the response must not claim one either.
        if body.get('scope') is not None:
            findings.append(finding('ENV-04', None, body.get('scope'), 'response/scope'))
        record['scope_state'] = 'UNRESOLVED_BY_FAILURE'
        return findings
    record['scope_state'] = 'DECLARED'
    if scope['scope_level'] != contract['scope']:
        findings.append(finding('ENV-03', contract['scope'], scope['scope_level'], 'scope/scope_level'))
    for key in ('farm_id', 'unit_id', 'window_id'):
        declared, addressed = scope.get(key), request['path_params'].get(key)
        if addressed is not None and declared != addressed:
            findings.append(finding('ENV-03', addressed, declared, f'scope/{key}'))
        if declared is not None and addressed is None and key != 'window_id':
            # A declared farm or unit that the path does not address is acceptable when the
            # addressed unit implies it, and for a user- or admin-scoped contract that resolves
            # the resource indirectly.
            implied = unit_farm(request['path_params'].get('unit_id'))
            if key == 'farm_id' and implied == declared:
                continue
            # A unit-scoped contract addressed through another resource identifier (an alert, a
            # capture, an inference job) resolves its farm and unit from that resource.
            resource_addressed = any(name.endswith('_id') and name not in ('farm_id', 'unit_id')
                                     for name in request['path_params'])
            if contract['scope'] == 'UNIT' and resource_addressed:
                continue
            if contract['scope'] not in ('USER', 'ADMIN'):
                findings.append(finding('ENV-03', f'no {key} in the request path',
                                        declared, f'scope/{key}'))
    unit = request['path_params'].get('unit_id') or scope.get('unit_id')
    if unit in UNIT_ENVIRONMENT and scope.get('environment') != UNIT_ENVIRONMENT[unit]:
        findings.append(finding('ENV-03', UNIT_ENVIRONMENT[unit], scope.get('environment'),
                                'scope/environment'))
    if 'scope' in body and isinstance(body['scope'], dict):
        for key in ('scope_level', 'farm_id', 'unit_id', 'environment', 'timezone', 'window_id'):
            declared, echoed = scope.get(key), body['scope'].get(key)
            if declared is not None and echoed is not None and declared != echoed:
                findings.append(finding('ENV-04', declared, echoed, f'response/scope/{key}'))
    return findings


def audit_negative_precondition(fixture, contract, ctx, record):
    """A negative fixture must request something that can actually produce the declared failure."""
    findings = []
    scenario, request = fixture['scenario'], fixture['request']
    record['precondition'] = None
    if fixture['variant'] not in ('failure',):
        return findings
    if scenario in SCENARIO_PRECONDITIONS:
        record['precondition'] = 'SCENARIO_PRECONDITION_NOT_EXPRESSED_BY_THE_CLOSED_REQUEST_SCHEMA'
        return findings
    if scenario in ('UNAUTHENTICATED', 'INVALID_CREDENTIALS', 'SESSION_EXPIRED'):
        token = request['headers'].get('authorization')
        if token == VALID_SYNTHETIC_TOKEN:
            findings.append(finding('SEM-12', 'a request without the recognized synthetic session',
                                    token, 'request/headers/authorization',
                                    classification='REQUEST_DEFECT'))
            record['precondition'] = 'VIOLATED'
        else:
            record['precondition'] = 'SATISFIED'
        return findings
    if scenario == 'UNAUTHORIZED_SCOPE':
        addressed = {key: request['path_params'][key] for key in PATH_SCOPE_KEYS
                     if key in request['path_params']}
        outside = False
        for key, value in addressed.items():
            if key == 'farm_id' and value not in AUTHORIZED_FARMS:
                outside = True
            if key == 'unit_id' and value not in AUTHORIZED_UNITS:
                outside = True
        if not addressed:
            # The refused scope is a session/body state, not a path address.
            record['precondition'] = 'STATE_PRECONDITION_SESSION_LACKS_THE_REQUIRED_ROLE'
        elif not outside:
            findings.append(finding('SEM-12', 'an address outside the authorized synthetic scope',
                                    addressed, 'request', classification='REQUEST_DEFECT'))
            record['precondition'] = 'VIOLATED'
        else:
            record['precondition'] = 'SATISFIED'
        return findings
    if scenario == 'RESOURCE_NOT_FOUND':
        addressed = {key: value for key, value in request['path_params'].items()
                     if key.endswith('_id') and key != 'window_id'}
        for key in BODY_RESOURCE_KEYS:
            if key in (request.get('body') or {}):
                addressed[key] = request['body'][key]
        known = record['known_identifiers']
        unknown = [key for key, value in addressed.items() if value not in known]
        if not addressed:
            record['precondition'] = 'STATE_PRECONDITION_RESOURCE_ABSENT_FROM_SYNTHETIC_STATE'
        elif not unknown:
            findings.append(finding('SEM-12', 'an identifier absent from the synthetic catalogue',
                                    addressed, 'request', classification='REQUEST_DEFECT'))
            record['precondition'] = 'VIOLATED'
        else:
            record['precondition'] = 'SATISFIED'
        return findings
    record['precondition'] = 'NOT_STATICALLY_DECIDABLE'
    return findings


def audit_correlation(fixture, contract, ctx, record):
    findings = []
    headers, body = fixture['request']['headers'], fixture['response']['body']
    for header, field in (('x-request-id', 'request_id'), ('x-correlation-id', 'correlation_id')):
        expected = headers.get(header)
        if expected is None:
            continue
        actual = body.get(field)
        if actual != expected:
            findings.append(finding('ENV-05', expected, actual, f'response/{field}'))
    request_body = fixture['request'].get('body') or {}
    secrets = [value for key, value in request_body.items()
               if key in ('credential', 'refresh_token', 'access_token') and isinstance(value, str)]
    serialized = json.dumps(body, ensure_ascii=False)
    for secret in secrets:
        if secret in serialized:
            findings.append(finding('ENV-05', 'submitted secret is never echoed',
                                    f'{secret}', 'response'))
    return findings


def audit_echo(fixture, contract, ctx, record):
    findings = []
    cid, request, data = contract['contract_id'], fixture['request'], fixture['response']['body']
    const_applies = (fixture['variant'] == 'pending'
                     or (fixture['variant'] == 'success' and fixture['scenario'] == 'HAPPY_PATH'))
    for pointer, (source, key), description in ECHO_RULES.get(cid, []):
        if source == 'const':
            if not const_applies:
                # The unknown/unavailable scenario states a different, explicit value; only the
                # happy path and the pending variant commit to the success constants.
                continue
            expected = key
        elif source == 'path':
            expected = request['path_params'].get(key)
        elif source == 'body':
            expected = (request.get('body') or {}).get(key)
        elif source == 'query':
            expected = request['query'].get(key)
        else:
            expected = fixture['scope'].get(key)
        if expected is None:
            continue
        found, actual = resolve(data, pointer)
        if not found:
            record['unresolved_pointers'].append(pointer)
            continue
        if actual != expected:
            findings.append(finding('SEM-01', expected, actual, pointer))
    return findings


def audit_lists(fixture, contract, ctx, record):
    findings = []
    data, query = fixture['response']['body'].get('data', {}), fixture['request']['query']
    for filter_key in LIST_FILTERS:
        if filter_key not in query:
            continue
        wanted = query[filter_key]
        for pointer, items in arrays_of_objects(data):
            if not all(filter_key in item for item in items):
                continue
            for index, item in enumerate(items):
                if item[filter_key] != wanted:
                    findings.append(finding('SEM-03', f'{filter_key}={wanted}',
                                            item[filter_key], f'{pointer}/{index}/{filter_key}'))
    pagination_hits = list(objects_with(data, ['page_size']))
    for pointer, pagination in pagination_hits:
        if 'page_size' in query and pagination.get('page_size') != query['page_size']:
            findings.append(finding('SEM-04', query['page_size'], pagination.get('page_size'),
                                    f'{pointer}/page_size'))
        if 'returned_count' in pagination:
            # returned_count counts the returned entities, so it must equal at least one of the
            # entity collections the response carries (some contracts also return a mapping
            # table beside the entity list).
            lengths = [len(items) for array_pointer, items in arrays_of_objects(data)
                       if array_pointer.count('/') == 2]
            if lengths and pagination['returned_count'] not in lengths:
                findings.append(finding('SEM-04', lengths, pagination['returned_count'],
                                        f'{pointer}/returned_count'))
        if 'has_more' in pagination and pagination['has_more'] and pagination.get('next_cursor') is None:
            findings.append(finding('SEM-04', 'a non-null cursor when has_more is true',
                                    pagination.get('next_cursor'), f'{pointer}/next_cursor'))
    return findings


def audit_lifecycle(fixture, contract, ctx, record):
    findings = []
    data = fixture['response']['body'].get('data', {})
    for pointer, lifecycle in objects_with(data, ['stage', 'timestamps']):
        stage, stamps = lifecycle['stage'], lifecycle['timestamps']
        if stage in STAGE_ORDER:
            reached = STAGE_ORDER[:STAGE_ORDER.index(stage) + 1]
            for name in reached:
                field = f'{name.lower()}_at_utc'
                if field in stamps and stamps[field] is None:
                    findings.append(finding('SEM-05', f'non-null {field} for stage {stage}',
                                            None, f'{pointer}/timestamps/{field}'))
            for name in STAGE_ORDER[STAGE_ORDER.index(stage) + 1:]:
                field = f'{name.lower()}_at_utc'
                if field in stamps and stamps[field] is not None and stage != 'CONFIRMED':
                    findings.append(finding('SEM-05', f'null {field} for stage {stage}',
                                            stamps[field], f'{pointer}/timestamps/{field}'))
        ordered = [(name, parse_ts(value)) for name, value in stamps.items() if value is not None]
        ordered = [(name, value) for name, value in ordered if value is not None]
        for (first_name, first), (second_name, second) in zip(ordered, ordered[1:]):
            if second < first:
                findings.append(finding('SEM-05', f'{first_name} <= {second_name}',
                                        f'{stamps[first_name]} > {stamps[second_name]}',
                                        f'{pointer}/timestamps'))
        if fixture['variant'] == 'pending' and stage in TERMINAL_STAGES:
            findings.append(finding('SEM-05', 'a non-terminal stage for a pending variant',
                                    stage, f'{pointer}/stage'))
    for pointer, series in objects_with(data, ['series']):
        stamps = [parse_ts(item.get('timestamp_utc')) for item in series['series']]
        stamps = [stamp for stamp in stamps if stamp is not None]
        for first, second in zip(stamps, stamps[1:]):
            if second < first:
                findings.append(finding('SEM-05', 'ascending series timestamps',
                                        f'{first} > {second}', f'{pointer}/series'))
    return findings


def audit_unknown_state(fixture, contract, ctx, record):
    findings = []
    data = fixture['response']['body'].get('data', {})
    for pointer, obj in objects_with(data, ['state']):
        state = obj['state']
        if state not in UNKNOWN_STATES:
            continue
        for value_key in ('value', 'position', 'score', 'unit'):
            if value_key in obj and obj[value_key] is not None:
                findings.append(finding('SEM-06', f'null {value_key} for state {state}',
                                        obj[value_key], f'{pointer}/{value_key}'))
        if state != 'NOT_APPLICABLE' and 'reason_code' in obj and obj['reason_code'] is None:
            findings.append(finding('SEM-06', f'a reason_code for state {state}',
                                    None, f'{pointer}/reason_code'))
    for pointer, series in objects_with(data, ['series']):
        for index, item in enumerate(series['series']):
            if item.get('quality') in ('MISSING', 'UNKNOWN') and item.get('value') is not None:
                findings.append(finding('SEM-06', 'a null value for a missing or unknown point',
                                        item['value'], f'{pointer}/series/{index}/value'))
    for pointer, obj in objects_with(data, ['unit_status']):
        if obj['unit_status'] != 'DOCUMENTED' and 'unit' in obj and obj['unit'] is not None:
            if obj['unit_status'] in ('UNKNOWN', 'UNAVAILABLE', 'NOT_APPLICABLE'):
                findings.append(finding('SEM-06', 'a null unit when the unit is not documented',
                                        obj['unit'], f'{pointer}/unit'))
    return findings


def audit_confirmation(fixture, contract, ctx, record):
    findings = []
    data = fixture['response']['body'].get('data', {})
    for pointer, position in objects_with(data, ['state', 'evidence_source']):
        state, evidence = position['state'], position['evidence_source']
        if state == 'KNOWN' and evidence == 'NONE':
            findings.append(finding('SEM-07', 'evidence when a position is known',
                                    evidence, f'{pointer}/evidence_source'))
        if state != 'KNOWN' and position.get('position') is not None:
            findings.append(finding('SEM-07', f'a null position for state {state}',
                                    position['position'], f'{pointer}/position'))
        if state == 'KNOWN' and position.get('position') is not None and position.get('confirmed_at_utc') is None:
            findings.append(finding('SEM-07', 'confirmed_at_utc for a known position',
                                    None, f'{pointer}/confirmed_at_utc'))
    for pointer, window in objects_with(data, ['requested_target', 'confirmed_position']):
        target, confirmed = window['requested_target'], window['confirmed_position']
        if (confirmed.get('state') == 'KNOWN' and confirmed.get('position') is not None
                and confirmed.get('evidence_source') in (None, 'NONE')):
            findings.append(finding('SEM-07', 'independent evidence for a confirmed position',
                                    confirmed.get('evidence_source'),
                                    f'{pointer}/confirmed_position/evidence_source'))
        if confirmed.get('state') == 'KNOWN' and target is not None and confirmed.get('position') is not None:
            if confirmed['position'] != target and not confirmed.get('evidence_source'):
                findings.append(finding('SEM-07', 'reported evidence when position differs from target',
                                        confirmed, pointer))
    return findings


def audit_separation(fixture, contract, ctx, record):
    findings = []
    cid, data = contract['contract_id'], fixture['response']['body'].get('data', {})
    if cid == 'G03-IMAGE-UPLOAD-V1':
        upload = data.get('upload', {})
        if upload.get('diagnosis_status') != 'NOT_DIAGNOSED_RECEIPT_ONLY':
            findings.append(finding('SEM-08', 'NOT_DIAGNOSED_RECEIPT_ONLY',
                                    upload.get('diagnosis_status'), '/data/upload/diagnosis_status'))
        if upload.get('inference_job_id') is not None:
            findings.append(finding('SEM-08', None, upload.get('inference_job_id'),
                                    '/data/upload/inference_job_id'))
    if cid == 'G03-DISEASE-JOB-V1':
        advisory = data.get('rule5', {}).get('advisory', {})
        for key in ('automatic_treatment', 'diagnosis_confirmed', 'prescription_generated'):
            if advisory.get(key) not in (False, None):
                findings.append(finding('SEM-08', False, advisory.get(key),
                                        f'/data/rule5/advisory/{key}'))
    return findings


def audit_error(fixture, contract, ctx, record):
    findings = []
    body = fixture['response']['body']
    cid = contract['contract_id']
    error = body.get('error')
    if error is None:
        return findings
    code = error['code']
    declared = contract['unavailable_codes'] if fixture['variant'] == 'unavailable' else contract['failure_codes']
    if code not in declared:
        findings.append(finding('SEM-09', declared, code, 'response/body/error/code'))
    expected = ERROR_CODES.get(code)
    if expected is None:
        findings.append(finding('SEM-09', 'a declared error code', code, 'response/body/error/code'))
    elif (error.get('category'), error.get('http_status')) != expected:
        findings.append(finding('SEM-09', expected, [error.get('category'), error.get('http_status')],
                                'response/body/error'))
    if error.get('http_status') != fixture['expected_status']:
        findings.append(finding('SEM-09', fixture['expected_status'], error.get('http_status'),
                                'response/body/error/http_status'))
    if body.get('contract', {}).get('contract_id') != cid:
        findings.append(finding('SEM-09', cid, body.get('contract', {}).get('contract_id'),
                                'response/body/contract/contract_id'))
    if fixture['variant'] == 'unavailable' and code not in UNAVAILABLE_CODES:
        findings.append(finding('SEM-09', list(UNAVAILABLE_CODES), code, 'response/body/error/code'))
    details = error.get('details') or []
    if fixture['scenario'] == 'INVALID_INPUT':
        if not details or not details[0].get('pointer'):
            findings.append(finding('SEM-09', 'a detail pointer for an invalid-input failure',
                                    details, 'response/body/error/details'))
        else:
            path, message = first_error_path(ctx, fixture['schema_refs']['request'], fixture['request'])
            if path is None:
                findings.append(finding('SEM-10', 'an invalid request',
                                        'request validates', details[0]['pointer']))
            elif not (path == details[0]['pointer'] or path.startswith(details[0]['pointer'] + '/')):
                findings.append(finding('SEM-10', path, details[0]['pointer'],
                                        'response/body/error/details/0/pointer'))
    elif error.get('http_status') == 200:
        findings.append(finding('SEM-09', 'a non-200 status for a failure response', 200,
                                'response/body/error'))
    serialized = json.dumps(body, ensure_ascii=False)
    for marker in ('Traceback', '/home/', 'C:\\\\', 'password', 'secret'):
        if marker in serialized:
            findings.append(finding('SEM-09', 'no exception detail, path or secret in an error body',
                                    marker, 'response/body'))
    return findings


def collect_resources(fixtures):
    """Return {(kind, id): {'attributes': {...}, 'fixtures': [...]}} across all fixtures."""
    registry = defaultdict(lambda: {'attributes': {}, 'fixtures': []})
    for fixture in fixtures:
        data = fixture['response']['body'].get('data', {})
        for kind, (id_key, attribute_keys) in RESOURCE_SPECS.items():
            candidates = []
            if kind in data and isinstance(data[kind], dict) and id_key in data[kind]:
                candidates.append(data[kind])
            for key, value in data.items():
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict) and id_key in item and kind in ('alert',):
                            candidates.append(item)
            for item in candidates:
                identity = item.get(id_key)
                if identity is None:
                    continue
                entry = registry[(kind, identity)]
                entry['fixtures'].append(fixture['fixture_id'])
                for attribute in attribute_keys:
                    found, value = resolve(item, attribute)
                    if not found or value is None:
                        continue
                    entry['attributes'].setdefault(attribute, {})
                    entry['attributes'][attribute].setdefault(json.dumps(value), []).append(
                        fixture['fixture_id'])
    conflicts = []
    for (kind, identity), entry in sorted(registry.items()):
        for attribute, values in sorted(entry['attributes'].items()):
            if len(values) > 1:
                conflicts.append({
                    'resource': kind,
                    'id': identity,
                    'attribute': attribute,
                    'values': {value: fixtures for value, fixtures in values.items()},
                    'fixtures': sorted(set(sum(values.values(), []))),
                })
    return registry, conflicts


def collect_identifiers(fixtures):
    """Identifiers the synthetic catalogue defines, for resource-not-found auditing.

    Only positive fixtures and response resources define a resource; a negative fixture that
    addresses a deliberately absent identifier does not bring that identifier into the catalogue.
    """
    known = set(AUTHORIZED_FARMS) | set(AUTHORIZED_UNITS) | set(OTHER_FARMS) | set(OTHER_UNITS)
    for fixture in fixtures:
        if fixture['variant'] in ('success', 'pending'):
            known.update(value for value in fixture['request']['path_params'].values()
                         if isinstance(value, str))
            body = fixture['request'].get('body')
            if isinstance(body, dict):
                known.update(value for value in body.values() if isinstance(value, str))
        for value in (fixture['scope'] or {}).values():
            if isinstance(value, str):
                known.add(value)
        for pointer, value in walk(fixture['response']['body'].get('data', {})):
            if pointer.split('/')[-1].endswith('_id') and isinstance(value, str):
                known.add(value)
        for value in fixture['request']['headers'].values():
            if isinstance(value, str) and value.startswith('Bearer '):
                known.add(value)
    known.update({'farm-fayoum-02', 'sen-bme280-01', 'sen-soil-01', 'dev-esp32-01',
                  'plot-north-01', 'plot-east-02', 'usr-farmer-01', 'tomato', 'cucumber', 'pepper'})
    return known


def entry_fixture_bytes(root):
    """Fixture bytes as published at the R2A entry commit, read from the local Git object database."""
    import validate_cp02b_r1b as r1b
    prefix = r1b.OWNED_PREFIX + FIXTURE_DIR + '/'
    out = {}
    for line in r1b._git('ls-tree', '-r', R2A_ENTRY, '--', prefix).decode('utf-8').splitlines():
        meta, path = line.split('\t', 1)
        out[path[len(prefix):]] = meta.split()[2]
    blobs = r1b.git_blobs(sorted(out.values()))
    return {name: blobs[sha] for name, sha in out.items()}


def audit(root=ROOT, source='worktree'):
    root = Path(root)
    ctx = Context(root)
    contracts = {c['contract_id']: c for c in ctx.read(INDEX_PATH)['contracts']}
    if source == 'entry':
        snapshot = entry_fixture_bytes(root)
        manifest = json.loads(snapshot['fixture-manifest.json'])
        pairs = [(name, data) for name, data in sorted(snapshot.items())
                 if name != 'fixture-manifest.json' and name.endswith('.json')]
        fixtures = [(Path(FIXTURE_DIR) / name, json.loads(data)) for name, data in pairs]
        raw = {name: data for name, data in pairs}
    else:
        manifest = ctx.read(FIXTURE_MANIFEST)
        paths = sorted(path for path in (root / FIXTURE_DIR).glob('*.json')
                       if path.name != 'fixture-manifest.json')
        fixtures = [(path, json.loads(path.read_text(encoding='utf-8'))) for path in paths]
        raw = {path.name: path.read_bytes() for path in paths}
    listed = {entry['fixture_id']: entry for entry in manifest['fixtures']}
    registry, cross_conflicts = collect_resources([fixture for _, fixture in fixtures])
    known_ids = collect_identifiers([fixture for _, fixture in fixtures])

    records = []
    for path, fixture in fixtures:
        data = raw[path.name]
        contract = contracts.get(fixture['contract_id'])
        record = {
            'fixture_id': fixture['fixture_id'],
            'contract_id': fixture['contract_id'],
            'variant': fixture['variant'],
            'scenario': fixture['scenario'],
            'path': (path.relative_to(root).as_posix() if path.is_absolute()
                     else path.as_posix()),
            'sha256': sha256_bytes(data),
            'unresolved_pointers': [],
            'findings': [],
            'known_identifiers': known_ids,
            'scope_state': None,
            'precondition': None,
        }
        record['schema_result'] = None
        if contract is None:
            record['findings'].append(finding('ENV-01', 'a registered proposed contract',
                                             fixture['contract_id']))
        else:
            record['findings'] += audit_envelope(fixture, contract, ctx, record)
            record['findings'] += audit_scope(fixture, contract, ctx, record)
            record['findings'] += audit_correlation(fixture, contract, ctx, record)
            if fixture['variant'] in ('success', 'pending'):
                record['findings'] += audit_echo(fixture, contract, ctx, record)
                record['findings'] += audit_lists(fixture, contract, ctx, record)
                record['findings'] += audit_lifecycle(fixture, contract, ctx, record)
                record['findings'] += audit_unknown_state(fixture, contract, ctx, record)
                record['findings'] += audit_confirmation(fixture, contract, ctx, record)
                record['findings'] += audit_separation(fixture, contract, ctx, record)
            request_error = ctx.first_error(fixture['schema_refs']['request'], fixture['request'])
            if fixture['request_validation'] == 'VALID' and request_error is not None:
                record['findings'].append(finding('SEM-10', 'a valid declared request',
                                                  request_error, 'request'))
            if fixture['request_validation'] == 'INTENTIONALLY_INVALID' and request_error is None:
                record['findings'].append(finding('SEM-10', 'an invalid declared request',
                                                  'request validates', 'request'))
            if fixture['variant'] in ('failure', 'unavailable'):
                record['findings'] += audit_error(fixture, contract, ctx, record)
                record['findings'] += audit_negative_precondition(fixture, contract, ctx, record)
        response_error = ctx.first_error(fixture['schema_refs']['response'],
                                         fixture['response']['body'])
        record['schema_result'] = 'PASS' if response_error is None else f'FAIL: {response_error}'
        if response_error is not None:
            record['findings'].append(finding('ENV-02', 'a schema-valid response body',
                                              response_error, 'response/body'))
        entry = listed.get(fixture['fixture_id'])
        if entry is None:
            record['findings'].append(finding('ENV-01', 'a fixture-manifest entry', None))
        else:
            if entry['path'] != record['path']:
                record['findings'].append(finding('ENV-01', record['path'], entry['path']))
            if entry['sha256'] != record['sha256']:
                record['findings'].append(finding('ENV-01', record['sha256'], entry['sha256'],
                                                  'manifest/sha256'))
            if entry['bytes'] != len(data):
                record['findings'].append(finding('ENV-01', len(data), entry['bytes'],
                                                  'manifest/bytes'))
        record['verdict'] = 'CONSISTENT' if not record['findings'] else 'INCONSISTENT'
        records.append(record)

    for conflict in cross_conflicts:
        pointer = f'{conflict["resource"]}:{conflict["id"]}/{conflict["attribute"]}'
        for fixture_id in conflict['fixtures']:
            record = next(r for r in records if r['fixture_id'] == fixture_id)
            record['findings'].append(finding(
                'SEM-11',
                'one immutable value for ' + pointer,
                conflict['values'],
                pointer))
    for record in records:
        record['verdict'] = 'CONSISTENT' if not record['findings'] else 'INCONSISTENT'
        record['known_identifiers'] = len(record['known_identifiers'])

    defects = [dict(defect, fixture_id=record['fixture_id'], contract_id=record['contract_id'],
                    variant=record['variant'], scenario=record['scenario'],
                    fixture_path=record['path'], fixture_sha256=record['sha256'])
               for record in records for defect in record['findings']]
    by_rule = Counter(defect['rule'] for defect in defects)
    by_classification = Counter(defect['classification'] for defect in defects)
    report = {
        'checkpoint': CHECKPOINT,
        'audit': 'synthetic fixture request/response semantic conformance',
        'read_only': True,
        'root': root.name,
        'source': source,
        'rules': [{'rule': identifier, 'description': description} for identifier, description in RULES],
        'fixture_count': len(records),
        'contract_count': len(contracts),
        'manifest_fixture_count': manifest['fixture_count'],
        'schema_valid_count': sum(1 for record in records if record['schema_result'] == 'PASS'),
        'semantically_consistent_count': sum(1 for record in records if record['verdict'] == 'CONSISTENT'),
        'inconsistent_fixture_count': sum(1 for record in records if record['verdict'] == 'INCONSISTENT'),
        'defect_count': len(defects),
        'defects_by_rule': dict(sorted(by_rule.items())),
        'defects_by_classification': dict(sorted(by_classification.items())),
        'scenario_preconditions': [{'fixture_id': record['fixture_id'],
                                    'contract_id': record['contract_id'],
                                    'scenario': record['scenario'],
                                    'disposition': record['precondition']}
                                   for record in records if record['precondition']],
        'cross_fixture_conflicts': cross_conflicts,
        'resources_tracked': len(registry),
        'defects': defects,
        'fixtures': records,
        'verdict': 'CONSISTENT' if not defects else 'SEMANTIC_DEFECTS_FOUND',
    }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default=str(ROOT))
    parser.add_argument('--output', default=None)
    parser.add_argument('--source', choices=('worktree', 'entry'), default='worktree')
    args = parser.parse_args(argv)
    report = audit(args.root, args.source)
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.output:
        output = Path(args.output)
        if not output.is_absolute():
            output = Path(args.root) / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding='utf-8')
    print(json.dumps({key: report[key] for key in
                      ('fixture_count', 'schema_valid_count', 'semantically_consistent_count',
                       'inconsistent_fixture_count', 'defect_count', 'defects_by_rule',
                       'defects_by_classification', 'verdict')},
                     ensure_ascii=False, indent=2))
    return 0 if report['verdict'] == 'CONSISTENT' else 1


if __name__ == '__main__':
    sys.exit(main())
