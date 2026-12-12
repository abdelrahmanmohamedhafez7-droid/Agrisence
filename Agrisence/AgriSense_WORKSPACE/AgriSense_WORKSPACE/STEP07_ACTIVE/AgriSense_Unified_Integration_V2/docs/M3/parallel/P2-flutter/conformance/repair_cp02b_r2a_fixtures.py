"""CP02B-R2A deterministic repair of the inconsistent synthetic fixtures.

Every correction below is derived from exactly one finding of `audit_cp02b_r2a.py`, keeps the
fixture's declared contract, variant, scenario and HTTP status, and never turns a negative fixture
into a success: a negative request keeps failing for the same declared reason. Only the request or
response *value* that contradicted the fixture's own declared semantics is corrected, plus the
fixture envelope integrity hash and the fixture manifest entry of every corrected file.

The repair is offline and idempotent: it rewrites a file only when an operation still applies,
recomputes the envelope integrity hash and the file hash, and reports the original and the new
identity of every corrected fixture.

    python conformance/repair_cp02b_r2a_fixtures.py [--dry-run] [--report evidence/cp02b-r2a/fixture-corrections.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'conformance'))
from validate_cp02b_r1b import Context, canonical  # noqa: E402

FIXTURE_DIR = 'fixtures/proposed'
FIXTURE_MANIFEST = 'fixtures/proposed/fixture-manifest.json'
VALID_SYNTHETIC_TOKEN = 'Bearer mock-access-token-0001'
# Well-formed but unrecognized synthetic token: the request stays schema-valid while the mock has
# no session for it, which is the only way the closed request schema can express 'unauthenticated'.
UNRECOGNIZED_SYNTHETIC_TOKEN = 'Bearer mock-access-token-9999'
MISSING_ID = {
    'farm_id': 'farm-missing-99',
    'unit_id': 'unit-missing-99',
    'capture_id': 'cap-9999',
    'job_id': 'job-9999',
    'alert_id': 'alt-9999',
    'intent_id': 'int-9999',
    'auth_session_id': 'ses-9999',
    'crop_session_id': 'cs-tomato-9999',
}
OUT_OF_SCOPE_ID = {'farm_id': 'farm-other-99', 'unit_id': 'unit-other-99'}
UNKNOWN_UNITS = ('unit-other-99',)

# Explicit corrections of response values that contradict the fixture's own declared request.
# ('set', pointer, value) / ('delete', pointer, None) / ('insert', pointer, (index, value))
EXPLICIT = {
    'G02-VENT-INTENT-V1__pending__pending_operation': {
        'defects': ['SEM-01'],
        'reason': 'The pending intent requested OPEN but its own window block reported a different '
                  'requested_target (CLOSED). The requested target is the intent the client submitted.',
        'ops': [('set', '/response/body/data/window/requested_target', 'OPEN')],
    },
    'G02-PUMP-INTENT-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The intent echoed a SCHEDULED trigger although the submitted trigger was MANUAL.',
        'ops': [('set', '/response/body/data/intent/trigger', 'MANUAL')],
    },
    'G02-PUMP-STOP-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The stop addressed intent int-0001 but the response described int-0002, and the '
                  'intent echo reported a SCHEDULED trigger instead of the recorded MANUAL trigger.',
        'ops': [
            ('set', '/response/body/data/intent/intent_id', 'int-0001'),
            ('set', '/response/body/data/intent/trigger', 'MANUAL'),
        ],
    },
    'G02-TELEMETRY-HISTORY-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The series was requested for feature Tair on sen-bme280-01 but the response '
                  'reported VentLee. The unknown demonstration is the all-UNKNOWN series, not a '
                  'different feature, and the documented unit of Tair is °C.',
        'ops': [
            ('set', '/response/body/data/feature_key', 'Tair'),
            ('set', '/response/body/data/unit', '\u00b0C'),
            ('set', '/response/body/data/unit_status', 'EXPECTED_TRAINING_UNIT'),
        ],
    },
    'G03-IMAGE-UPLOAD-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The upload receipt echoed a different capture, content type, length and digest '
                  'than the metadata the client submitted. The unknown demonstration is the '
                  'integrity state, not a different upload. A new receipt id keeps the receipt '
                  'distinct from the recorded receipt of the same capture.',
        'ops': [
            ('set', '/response/body/data/upload/receipt_id', 'rcp-0003'),
            ('set', '/response/body/data/upload/capture_id', 'cap-0001'),
            ('set', '/response/body/data/upload/content_type', 'image/jpeg'),
            ('set', '/response/body/data/upload/content_length_bytes', 245760),
            ('set', '/response/body/data/upload/sha256',
             '3a7bd3e2360a3d29eea436fcfb7e44c735d117c42d1c1835420b6b9942dd4f1b'),
        ],
    },
    'G04-NOTIF-PREFS-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The stored preferences dropped the SMS preference the client submitted. The '
                  'unknown demonstration is the failed EMAIL delivery reported in channels.',
        'ops': [
            ('insert', '/response/body/data/preferences',
             (1, {'channel': 'SMS', 'enabled': False, 'minimum_severity': 'CRITICAL'})),
            ('insert', '/response/body/data/channels',
             (1, {'channel': 'SMS', 'provider_status': 'UNAVAILABLE', 'last_delivery_at_utc': None,
                  'failure_code': None})),
        ],
    },
    'G06-PREPLANT-PERSIST-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The persisted record dropped the submitted crop session and echoed a different '
                  'selected crop. The unknown demonstration is the unknown suitability evidence.',
        'ops': [
            ('set', '/response/body/data/record/crop_session_id', 'cs-tomato-2026a'),
            ('set', '/response/body/data/record/selected_crop_id', 'tomato'),
        ],
    },
    'G04-ALERTS-LIST-V1__success__happy_path': {
        'defects': ['SEM-03'],
        'reason': 'The request asked for OPEN alerts only while the response returned an '
                  'ACKNOWLEDGED alert. The list is a mixed-status example; the filter, not the '
                  'canonical alert status, is the inconsistent part, so the filter is removed.',
        'ops': [('delete', '/request/query/status', None)],
    },
    'G03-CAMERA-CAPTURE-STATUS-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The status response described capture cap-0002 while the addressed capture was '
                  'cap-0001. The blocked capture is the scenario content, so the request now '
                  'addresses the capture the response describes.',
        'ops': [
            ('set', '/request/path_params/capture_id', 'cap-0002'),
            ('set', '/mock_path', '/api/v2/units/unit-greenhouse-01/camera/captures/cap-0002'),
        ],
    },
    'G03-CAMERA-CAPTURE-STATUS-V1__pending__pending_operation': {
        'defects': ['SEM-01'],
        'reason': 'The pending status described capture cap-0003 while the addressed capture was '
                  'cap-0001.',
        'ops': [
            ('set', '/request/path_params/capture_id', 'cap-0003'),
            ('set', '/mock_path', '/api/v2/units/unit-greenhouse-01/camera/captures/cap-0003'),
        ],
    },
    'G03-DISEASE-JOB-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The job response described job-0002 while the addressed job was job-0001.',
        'ops': [
            ('set', '/request/path_params/job_id', 'job-0002'),
            ('set', '/mock_path', '/api/v2/units/unit-greenhouse-01/disease/jobs/job-0002'),
        ],
    },
    'G03-DISEASE-JOB-V1__pending__pending_operation': {
        'defects': ['SEM-01'],
        'reason': 'The pending job response described job-0003 while the addressed job was job-0001.',
        'ops': [
            ('set', '/request/path_params/job_id', 'job-0003'),
            ('set', '/mock_path', '/api/v2/units/unit-greenhouse-01/disease/jobs/job-0003'),
        ],
    },
    'G04-ALERTS-ACK-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The acknowledgement described alert alt-0004 while the addressed alert was '
                  'alt-0002.',
        'ops': [
            ('set', '/request/path_params/alert_id', 'alt-0004'),
            ('set', '/mock_path', '/api/v2/alerts/alt-0004/acknowledge'),
        ],
    },
    'G04-ALERTS-RESOLVE-V1__success__unknown_or_unavailable_value': {
        'defects': ['SEM-01'],
        'reason': 'The resolution described alert alt-0005 while the addressed alert was alt-0002, '
                  'and it echoed a resolution code the client did not submit.',
        'ops': [
            ('set', '/request/path_params/alert_id', 'alt-0005'),
            ('set', '/mock_path', '/api/v2/alerts/alt-0005/resolve'),
            ('set', '/request/body/resolution_code', 'NOT_ACTIONABLE'),
        ],
    },
}

POLICY_REASON = {
    'UNAUTHENTICATED': 'The negative fixture submitted the valid synthetic token, so it could not '
                       'produce the unauthenticated failure it declares.',
    'INVALID_CREDENTIALS': 'The negative fixture submitted the valid synthetic token, so it could '
                          'not produce the invalid-credential failure it declares.',
    'SESSION_EXPIRED': 'The negative fixture submitted the valid synthetic token, so it could not '
                       'produce the expired-session failure it declares.',
    'UNAUTHORIZED_SCOPE': 'The negative fixture addressed an authorized synthetic unit or farm, so '
                          'it could not produce the scope refusal it declares.',
    'RESOURCE_NOT_FOUND': 'The negative fixture addressed a resource that exists in the synthetic '
                          'catalogue, so it could not produce the not-found failure it declares.',
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def apply_ops(document, ops):
    """Apply pointer operations and return the recorded (pointer, before, after) changes."""
    changes = []
    for op, pointer, value in ops:
        segments = pointer.strip('/').split('/')
        parent = document
        for segment in segments[:-1]:
            parent = parent[int(segment)] if isinstance(parent, list) else parent[segment]
        key = segments[-1]
        if op == 'set':
            if isinstance(parent, list):
                before = parent[int(key)]
            else:
                before = parent.get(key)
            if before != value:
                if isinstance(parent, list):
                    parent[int(key)] = value
                else:
                    parent[key] = value
                changes.append((pointer, before, value))
        elif op == 'delete':
            if isinstance(parent, dict) and key in parent:
                before = parent.pop(key)
                changes.append((pointer, before, None))
        elif op == 'insert':
            index, item = value
            container = parent[int(key)] if isinstance(parent, list) else parent[key]
            if item not in container:
                container.insert(index, item)
                changes.append((pointer, None, item))
        else:  # pragma: no cover - guarded by the table above
            raise ValueError(f'unknown operation {op}')
    return changes


def request_policy_ops(fixture, contract):
    """Derive the request corrections that make a negative fixture exercise its declared failure."""
    scenario = fixture['scenario']
    ops = []
    headers = fixture['request']['headers']
    if scenario in ('UNAUTHENTICATED', 'INVALID_CREDENTIALS', 'SESSION_EXPIRED'):
        if contract['authentication_required']:
            # The closed request schema requires the header, so the failure is expressed with a
            # well-formed token that no synthetic session recognizes.
            if headers.get('authorization') != UNRECOGNIZED_SYNTHETIC_TOKEN:
                ops.append(('set', '/request/headers/authorization', UNRECOGNIZED_SYNTHETIC_TOKEN))
        elif 'authorization' in headers:
            # Unauthenticated contracts (sign-in, refresh) do not accept the header at all.
            ops.append(('delete', '/request/headers/authorization', None))
    elif scenario == 'UNAUTHORIZED_SCOPE':
        addressed = [key for key in ('farm_id', 'unit_id') if key in fixture['request']['path_params']]
        if addressed:
            key = addressed[0]
            ops += scope_ops(fixture, key, OUT_OF_SCOPE_ID[key])
    elif scenario == 'RESOURCE_NOT_FOUND':
        # The addressable resource the contract acts on, preferring the resource path parameter
        # and the request body over the enclosing farm/unit scope.
        path_keys = [key for key in ('capture_id', 'job_id', 'alert_id') if key in fixture['request']['path_params']]
        body = fixture['request'].get('body') if isinstance(fixture['request'].get('body'), dict) else {}
        body_keys = [key for key in ('intent_id', 'auth_session_id', 'capture_id', 'crop_session_id')
                     if key in body]
        if path_keys:
            key = path_keys[0]
            ops.append(('set', f'/request/path_params/{key}', MISSING_ID[key]))
        elif body_keys:
            key = body_keys[0]
            ops.append(('set', f'/request/body/{key}', MISSING_ID[key]))
        else:
            scope_keys = [key for key in ('farm_id', 'unit_id') if key in fixture['request']['path_params']]
            if scope_keys:
                key = scope_keys[0]
                ops += scope_ops(fixture, key, MISSING_ID[key])
    return ops


def scope_ops(fixture, key, value):
    """Address a different farm or unit in the request and in the declared fixture scope."""
    ops = [('set', f'/request/path_params/{key}', value)]
    if fixture['scope'] is None:
        return ops
    ops.append(('set', f'/scope/{key}', value))
    if key == 'unit_id':
        ops.append(('set', '/scope/farm_id', 'farm-other-99' if value == 'unit-other-99' else 'farm-missing-99'))
        ops.append(('set', '/scope/environment', None))
    return ops


def rebuild_mock_path(fixture, contract):
    path = contract['path']
    for key, value in fixture['request']['path_params'].items():
        path = path.replace('{' + key + '}', value)
    return path


def repair(root=ROOT, dry_run=False):
    root = Path(root)
    ctx = Context(root)
    contracts = {c['contract_id']: c for c in ctx.read('contracts/proposed/contract-index.json')['contracts']}
    manifest = ctx.read(FIXTURE_MANIFEST)
    entries = {entry['fixture_id']: entry for entry in manifest['fixtures']}
    corrected, skipped = [], []
    for path in sorted((root / FIXTURE_DIR).glob('*.json')):
        if path.name == 'fixture-manifest.json':
            continue
        original_bytes = path.read_bytes()
        fixture = json.loads(original_bytes)
        contract = contracts[fixture['contract_id']]
        explicit = EXPLICIT.get(fixture['fixture_id'])
        ops = list(explicit['ops']) if explicit else []
        ops += request_policy_ops(fixture, contract)
        if not ops:
            continue
        document = json.loads(original_bytes)
        changes = apply_ops(document, ops)
        if any(operation[1].startswith('/request/path_params/') for operation in ops):
            before = document['mock_path']
            document['mock_path'] = rebuild_mock_path(document, contract)
            if document['mock_path'] != before:
                changes.append(('/mock_path', before, document['mock_path']))
        if not changes:
            skipped.append(fixture['fixture_id'])
            continue
        document.pop('integrity', None)
        document['integrity'] = {'algorithm': 'sha256', 'canonicalization': 'json-sorted-keys-compact-utf8',
                                 'sha256': sha256_bytes(canonical(document))}
        new_bytes = (json.dumps(document, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        entry = entries[document['fixture_id']]
        record = {
            'fixture_id': document['fixture_id'],
            'contract_id': document['contract_id'],
            'variant': document['variant'],
            'scenario': document['scenario'],
            'fixture_path': path.relative_to(root).as_posix(),
            'defect_rules': (explicit['defects'] if explicit else sorted({
                'SEM-12'})),
            'reason': explicit['reason'] if explicit else POLICY_REASON[document['scenario']],
            'original': {'bytes': len(original_bytes), 'sha256': sha256_bytes(original_bytes),
                         'integrity_sha256': json.loads(original_bytes)['integrity']['sha256']},
            'corrected': {'bytes': len(new_bytes), 'sha256': sha256_bytes(new_bytes),
                          'integrity_sha256': document['integrity']['sha256']},
            'changes': [{'pointer': pointer, 'before': before, 'after': after}
                        for pointer, before, after in changes],
            'scenario_and_status_preserved': {
                'variant': document['variant'], 'scenario': document['scenario'],
                'expected_status': document['expected_status'],
            },
        }
        if not dry_run:
            path.write_bytes(new_bytes)
            entry['bytes'] = len(new_bytes)
            entry['sha256'] = sha256_bytes(new_bytes)
            entry['integrity_sha256'] = document['integrity']['sha256']
        corrected.append(record)
    if not dry_run and corrected:
        manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2) + '\n'
        (root / FIXTURE_MANIFEST).write_text(manifest_text, encoding='utf-8')
    return {
        'checkpoint': 'P2_CP02B_R2A_MOCK_CONTRACT_QUALIFICATION',
        'dry_run': dry_run,
        'corrected_fixture_count': len(corrected),
        'already_corrected_fixture_count': len(skipped),
        'changes_by_class': {
            'response_value': sum(1 for c in corrected if 'SEM-01' in c['defect_rules']
                                  or 'SEM-03' in c['defect_rules']),
            'addressed_resource': sum(1 for c in corrected
                                      if c['fixture_id'] in EXPLICIT and 'SEM-01' in c['defect_rules']
                                      and c['changes'] and c['changes'][0]['pointer'].startswith('/request/')),
            'negative_precondition': sum(1 for c in corrected if 'SEM-12' in c['defect_rules']),
        },
        'corrections': corrected,
        'already_consistent': skipped,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default=str(ROOT))
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--report', default=None)
    args = parser.parse_args(argv)
    result = repair(args.root, args.dry_run)
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.report:
        output = Path(args.report)
        if not output.is_absolute():
            output = Path(args.root) / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding='utf-8')
    print(json.dumps({key: result[key] for key in
                      ('dry_run', 'corrected_fixture_count', 'already_corrected_fixture_count',
                       'changes_by_class')}, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
