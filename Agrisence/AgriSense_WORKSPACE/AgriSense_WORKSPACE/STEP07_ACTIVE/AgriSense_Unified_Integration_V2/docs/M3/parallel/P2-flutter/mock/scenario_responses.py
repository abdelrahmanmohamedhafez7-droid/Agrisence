"""State-derived scenario responses for the CP02B-R2B mock (mock-only).

Each response is derived from the recorded synthetic template of the same contract (structure only)
and overlaid with values from `mock/scenario_state.py`. Nothing is inferred from a real backend and
no scientific quantity is computed. The caller validates every response against the contract schema
before it is sent, so an overlay mistake becomes a refused response rather than an invalid one.
"""
from __future__ import annotations

import copy

from scenario_state import (
    CLOCK_BASE, CROP_SESSION_CROP, CROP_SESSION_UNIT, DEFAULT_SESSION_ID, FIXED_ACTOR_TOKEN,
    ScenarioState, stamp, UNIT_ENVIRONMENT, UNIT_FARM,
)


def template(fixtures, contract_id, variant='success__happy_path'):
    fixture = fixtures.get(f'{contract_id}__{variant}')
    if fixture is None:
        return None
    return copy.deepcopy(fixture['response']['body'])


def setp(document, pointer, value):
    node = document
    parts = [part for part in pointer.split('/') if part]
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


def addressed_unit(state, path):
    """Unit identity of the resource the request addresses, when the path names a record id."""
    for key, table, field in (('capture_id', state.captures, 'unit_id'),
                              ('job_id', state.jobs, 'unit_id'),
                              ('intent_id', state.operations, 'unit_id'),
                              ('operation_id', state.operations, 'unit_id'),
                              ('alert_id', state.alerts, 'unit')):
        identifier = (path or {}).get(key)
        record = table.get(identifier) if identifier else None
        if isinstance(record, dict) and record.get(field):
            return record[field]
    return None


def addressed_scope(state, request, body):
    """Recompute the envelope scope from the addressed resource instead of the template.

    Scenario responses are built from a recorded template of the same contract, and the template's
    envelope describes whichever synthetic unit that recording modelled. Leaving it in place would
    claim a scope the request never addressed, so the block is recomputed from the path parameters
    (or from the addressed synthetic record) before the response schema is validated.
    """
    if not isinstance(body, dict) or not isinstance(body.get('scope'), dict):
        return body
    scope = body['scope']
    path = request.get('path_params') or {}
    unit = path.get('unit_id') or addressed_unit(state, path)
    farm = path.get('farm_id') or UNIT_FARM.get(unit) or scope.get('farm_id')
    if unit:
        scope['unit_id'] = unit
        scope['environment'] = UNIT_ENVIRONMENT.get(unit, scope.get('environment'))
    if farm:
        scope['farm_id'] = farm
    if path.get('window_id'):
        scope['window_id'] = path['window_id']
    return body


def echo(document, request):
    """Correlation echo: the mock always answers the request it received."""
    if isinstance(document, dict):
        if 'request_id' in document:
            document['request_id'] = request['headers'].get('x-request-id', document['request_id'])
        if 'correlation_id' in document:
            document['correlation_id'] = request['headers'].get('x-correlation-id',
                                                                document.get('correlation_id'))
    return document


def profile(state, actor):
    account = actor['account']
    return {'user_id': actor['account_id'], 'role': account['role'],
            'membership': account['membership'], 'farms': list(account['farms']),
            'units': list(account['units']), 'display_name': account['display_name']}


# --------------------------------------------------------------------------- auth responses
def login_response(fixtures, state, actor, request):
    body = template(fixtures, 'G01-AUTH-LOGIN-V1')
    session_id = actor['session_id']
    setp(body, '/data/session/auth_session_id', session_id)
    setp(body, '/data/session/status', 'ACTIVE')
    setp(body, '/data/session/issued_at_utc', stamp(0))
    setp(body, '/data/session/expires_at_utc', stamp(60))
    setp(body, '/data/session/signed_out_at_utc', None)
    setp(body, '/data/tokens/access_token', FIXED_ACTOR_TOKEN
         if session_id == DEFAULT_SESSION_ID else 'mock-access-token-0002')
    setp(body, '/data/user/user_id', actor['account_id'])
    setp(body, '/data/user/display_name', state.accounts[actor['account_id']]['display_name'])
    return 200, body


def logout_response(fixtures, state, result, request):
    body = template(fixtures, 'G01-AUTH-LOGOUT-V1')
    setp(body, '/data/session/auth_session_id', result['session_id'])
    setp(body, '/data/session/status', 'SIGNED_OUT')
    setp(body, '/data/session/expires_at_utc', None)
    setp(body, '/data/session/signed_out_at_utc', stamp(0))
    setp(body, '/data/other_sessions_revoked/count', result['revoked_others'])
    setp(body, '/data/other_sessions_revoked/state', 'KNOWN')
    return 200, body


def refresh_response(fixtures, state, result, request):
    body = template(fixtures, 'G01-AUTH-REFRESH-V1')
    setp(body, '/data/session/auth_session_id', result['session_id'])
    setp(body, '/data/session/status', 'ACTIVE')
    setp(body, '/data/session/issued_at_utc', stamp(0))
    setp(body, '/data/session/expires_at_utc', stamp(24 * 60))
    setp(body, '/data/session/signed_out_at_utc', None)
    setp(body, '/data/user/user_id', result['account_id'])
    body['data']['user']['display_name'] = state.accounts[result['account_id']]['display_name']
    return 200, body


# --------------------------------------------------------------------------- read responses
def read_response(fixtures, contract_id, request, actor, state):
    unit = request['path_params'].get('unit_id')
    environment = None
    if unit:
        environment = 'greenhouse' if unit == 'unit-greenhouse-01' else 'open_field'
    if contract_id == 'G01-SESSIONS-LIST-V1' and environment == 'open_field':
        # the recorded outdoor template already states every indoor-only quantity as not applicable
        body = template(fixtures, contract_id, 'success__unknown_or_unavailable_value')
    else:
        body = template(fixtures, contract_id)
    if body is None:
        return None
    data = body['data']
    farm = request['path_params'].get('farm_id')
    if 'unit_id' in data and unit:
        data['unit_id'] = unit
    if 'farm_id' in data and farm:
        data['farm_id'] = farm
    if contract_id == 'G01-MEMBERSHIPS-V1':
        for membership in data.get('memberships', []):
            membership['status'] = actor['account']['membership']
            if membership['role'] != 'OWNER':
                membership['role'] = 'OPERATOR'
    if contract_id == 'G01-SESSIONS-LIST-V1' and unit:
        data['environment'] = environment
        journey = (state.journey or ('J6' if environment == 'greenhouse' else 'J3'))
        for session in data.get('sessions', []):
            session['journey'] = journey
            if environment == 'open_field':
                session['crop_session_id'] = 'cs-lettuce-2026a'
                session['crop'] = {'crop_id': 'lettuce',
                                   'display_name': {'en': 'Lettuce', 'ar': 'خس'}}
    if contract_id == 'G02-AUTOMATION-STATUS-V1':
        setp(body, '/data/scheduler/state', state.scheduler['state'])
        # reason_code describes unknown/unavailable reasons, never the operator's pause reason
        setp(body, '/data/scheduler/reason_code', None)
        setp(body, '/data/scheduler/paused_until_utc', state.scheduler.get('paused_until_utc')
             if state.scheduler['state'] == 'PAUSED' else None)
        setp(body, '/data/scheduler/updated_at_utc', stamp(0))
    if contract_id == 'G02-SCHEDULER-JOBS-V1':
        for job in data.get('jobs', []):
            job['state'] = state.scheduler['jobs']
            if state.scheduler['jobs'] in ('SCHEDULED', 'QUEUED'):
                job['started_at_utc'] = None
                job['finished_at_utc'] = None
            elif state.scheduler['jobs'] in ('RUNNING', 'PAUSED'):
                job['finished_at_utc'] = None
    if contract_id == 'G04-ALERTS-LIST-V1':
        alerts = data.get('alerts') or data.get('items') or []
        for alert in alerts:
            stored = state.alerts.get(alert.get('alert_id'))
            if not stored:
                continue
            alert['status'] = stored['status']
            if stored['status'] == 'OPEN':
                alert['acknowledged_at_utc'] = None
                alert['resolved_at_utc'] = None
                alert['resolution_code'] = None
            elif stored['status'] == 'ACKNOWLEDGED':
                alert['acknowledged_at_utc'] = stamp(2)
                alert['resolved_at_utc'] = None
                alert['resolution_code'] = None
            else:
                alert['acknowledged_at_utc'] = alert.get('acknowledged_at_utc') or stamp(2)
                alert['resolved_at_utc'] = stamp(3)
                alert['resolution_code'] = 'FIXED'
    if contract_id == 'G04-NOTIF-PREFS-V1':
        for channel in data.get('channels', []):
            if channel['channel'] == state.notifications['channel']:
                channel['provider_status'] = state.notifications['provider_status']
                if state.notifications['provider_status'] == 'DELIVERY_FAILED':
                    channel['failure_code'] = 'PROVIDER_REJECTED'
    if contract_id == 'G01-REPORTS-EXPORT-V1':
        setp(body, '/data/report/status', 'READY')
    return 200, body


# --------------------------------------------------------------------------- irrigation
def irrigation_intent_response(fixtures, state, record, request):
    body = template(fixtures, 'G02-PUMP-INTENT-V1')
    setp(body, '/data/intent/intent_id', record['operation_id'])
    setp(body, '/data/intent/crop_session_id', record['crop_session_id'])
    setp(body, '/data/intent/lifecycle/stage', record['stage'])
    setp(body, '/data/intent/lifecycle/timestamps', state.stage_timestamps(record['stage']))
    setp(body, '/data/intent/expires_at_utc',
         stamp(15) if record['stage'] in ('AUTHORIZED', 'REQUESTED', 'DISPATCHED',
                                          'ACKNOWLEDGED') else None)
    setp(body, '/data/intent/authorized_volume/value',
         float(record['authorized_volume_ml']) if record['authorized_volume_ml'] is not None else None)
    setp(body, '/data/intent/authorized_volume/observed_at_utc', stamp(1))
    setp(body, '/data/intent/failure_code', record['reason_code'])
    # 202 while the intent is pending; a lifecycle stage beyond REQUESTED is a 200 success.
    status = 202 if record['stage'] == 'REQUESTED' else 200
    return status, body


def irrigation_stop_response(fixtures, state, record, request):
    body = template(fixtures, 'G02-PUMP-STOP-V1')
    setp(body, '/data/intent/intent_id', record['operation_id'])
    setp(body, '/data/intent/crop_session_id', record['crop_session_id'])
    setp(body, '/data/intent/lifecycle/stage', record['stage'])
    setp(body, '/data/intent/lifecycle/timestamps', state.stage_timestamps(record['stage']))
    setp(body, '/data/intent/expires_at_utc', None)
    setp(body, '/data/intent/failure_code', record['reason_code'])
    setp(body, '/data/intent/authorized_volume/value',
         float(record['authorized_volume_ml']) if record['authorized_volume_ml'] is not None else None)
    setp(body, '/data/intent/authorized_volume/observed_at_utc', stamp(1))
    setp(body, '/data/stop/requested_at_utc', stamp(3))
    setp(body, '/data/stop/acknowledged_at_utc', stamp(3))
    setp(body, '/data/stop/stop_acknowledged', True)
    return 200, body


# --------------------------------------------------------------------------- windows
def window_intent_response(fixtures, state, record, request):
    body = template(fixtures, 'G02-VENT-INTENT-V1')
    window_id = record['window_id']
    setp(body, '/data/window/window_id', window_id)
    setp(body, '/data/window/requested_target', record['target'])
    setp(body, '/data/window/lifecycle/stage', record['stage'])
    setp(body, '/data/window/lifecycle/timestamps', state.stage_timestamps(record['stage']))
    setp(body, '/data/window/expires_at_utc',
         stamp(15) if record['stage'] in ('REQUESTED', 'AUTHORIZED', 'DISPATCHED',
                                          'ACKNOWLEDGED') else None)
    confirmed = record['stage'] == 'CONFIRMED'
    setp(body, '/data/window/confirmed_position/state', 'KNOWN' if confirmed else 'UNKNOWN')
    setp(body, '/data/window/confirmed_position/reason_code',
         None if confirmed else 'AWAITING_EVIDENCE')
    setp(body, '/data/window/confirmed_position/position', record['target'] if confirmed else None)
    setp(body, '/data/window/confirmed_position/evidence_source',
         'INDEPENDENT_POSITION_EVIDENCE' if confirmed else 'NONE')
    setp(body, '/data/window/confirmed_position/confirmed_at_utc', stamp(4) if confirmed else None)
    history = []
    for index, step in enumerate(record['history']):
        history.append({'event_id': f'evt-{index + 1:04d}', 'occurred_at_utc': step['at_utc'],
                        'stage': step['stage'], 'detail_code': None})
    setp(body, '/data/window/history', history)
    return 200, body


# --------------------------------------------------------------------------- camera & disease
def capture_response(fixtures, state, record, request):
    body = template(fixtures, 'G03-CAMERA-CAPTURE-V1')
    setp(body, '/data/capture/capture_id', record['capture_id'])
    setp(body, '/data/capture/crop_session_id', record['crop_session_id'])
    setp(body, '/data/capture/crop_id', record['crop_id'])
    setp(body, '/data/capture/status', record['status'])
    setp(body, '/data/capture/requested_at_utc', stamp(0))
    setp(body, '/data/capture/updated_at_utc', stamp(0))
    setp(body, '/data/capture/captured_at_utc', None)
    setp(body, '/data/capture/expires_at_utc', stamp(15))
    setp(body, '/data/capture/failure_code', None)
    setp(body, '/data/capture/blocked_reason_code', None)
    setp(body, '/data/capture/receipt_id', None)
    return 200, body


def capture_status_response(fixtures, state, record, request):
    body = template(fixtures, 'G03-CAMERA-CAPTURE-STATUS-V1')
    status_names = {'REQUESTED': 'REQUESTED', 'PENDING': 'PENDING', 'CAPTURED': 'CAPTURED',
                    'FAILED': 'FAILED', 'BLOCKED': 'BLOCKED'}
    setp(body, '/data/capture/capture_id', record['capture_id'])
    setp(body, '/data/capture/crop_session_id', record['crop_session_id'])
    setp(body, '/data/capture/crop_id', record['crop_id'])
    setp(body, '/data/capture/status', status_names.get(record['status'], 'PENDING'))
    setp(body, '/data/capture/requested_at_utc', stamp(0))
    setp(body, '/data/capture/updated_at_utc', stamp(2))
    setp(body, '/data/capture/captured_at_utc',
         stamp(2) if record['status'] == 'CAPTURED' else None)
    setp(body, '/data/capture/expires_at_utc', stamp(15))
    setp(body, '/data/capture/failure_code',
         'CAMERA_UNAVAILABLE' if record['status'] == 'FAILED' else None)
    setp(body, '/data/capture/blocked_reason_code',
         'CAMERA_PERMISSION_DENIED' if record['status'] == 'BLOCKED' else None)
    setp(body, '/data/capture/receipt_id', record['receipt_id'])
    return 200, body


def upload_response(fixtures, state, record, request):
    body = template(fixtures, 'G03-IMAGE-UPLOAD-V1')
    submitted = request.get('body') or {}
    setp(body, '/data/upload/receipt_id', record['receipt_id'])
    setp(body, '/data/upload/capture_id', record['capture_id'])
    setp(body, '/data/upload/crop_session_id', record['crop_session_id'])
    setp(body, '/data/upload/crop_id', record['crop_id'])
    setp(body, '/data/upload/received_at_utc', stamp(0))
    setp(body, '/data/upload/content_type', submitted.get('content_type'))
    setp(body, '/data/upload/content_length_bytes', submitted.get('content_length_bytes'))
    setp(body, '/data/upload/sha256', submitted.get('sha256'))
    setp(body, '/data/upload/diagnosis_status', 'NOT_DIAGNOSED_RECEIPT_ONLY')
    # The receipt surface is receipt-only: no inference identity and no classification is present.
    setp(body, '/data/upload/inference_job_id', None)
    return 201, body


def job_response(fixtures, state, record, request):
    state_name = record['state']
    if state_name == 'SUCCEEDED' and record.get('outcome') == 'INCONCLUSIVE':
        body = template(fixtures, 'G03-DISEASE-JOB-V1', 'success__unknown_or_unavailable_value')
        setp(body, '/data/prediction/status', 'INCONCLUSIVE')
    elif state_name == 'SUCCEEDED':
        body = template(fixtures, 'G03-DISEASE-JOB-V1')
        setp(body, '/data/job/state', 'SUCCEEDED')
        setp(body, '/data/job/failure_code', None)
    else:
        body = template(fixtures, 'G03-DISEASE-JOB-V1', 'pending__pending_operation')
        setp(body, '/data/job/state', state_name)
        setp(body, '/data/job/failure_code',
             'INFERENCE_FAILED' if state_name == 'FAILED' else None)
    setp(body, '/data/job/job_id', record['job_id'])
    setp(body, '/data/job/receipt_id', record['receipt_id'])
    setp(body, '/data/job/capture_id', record['capture_id'])
    setp(body, '/data/job/crop/crop_id', record['crop_id'])
    setp(body, '/data/job/created_at_utc', stamp(0))
    setp(body, '/data/job/updated_at_utc', stamp(2))
    return 200, body


# --------------------------------------------------------------------------- alerts & scheduler
def alert_response(fixtures, contract_id, alert, request, action):
    body = template(fixtures, contract_id)
    setp(body, '/data/alert/alert_id', request['path_params']['alert_id'])
    setp(body, '/data/alert/status', 'ACKNOWLEDGED' if action == 'acknowledge' else 'RESOLVED')
    setp(body, '/data/alert/updated_at_utc', stamp(0))
    setp(body, '/data/alert/acknowledged_at_utc', stamp(0))
    setp(body, '/data/alert/resolved_at_utc', stamp(0) if action == 'resolve' else None)
    setp(body, '/data/alert/resolution_code', 'FIXED' if action == 'resolve' else None)
    setp(body, '/data/alert/unit_id', alert['unit'])
    return 200, body


def pause_response(fixtures, state, record, request):
    body = template(fixtures, 'G02-AUTOMATION-PAUSE-V1')
    setp(body, '/data/scheduler/state', 'PAUSED')
    setp(body, '/data/scheduler/reason_code', None)
    setp(body, '/data/scheduler/updated_at_utc', stamp(0))
    setp(body, '/data/scheduler/paused_until_utc', record['expires_at_utc'])
    setp(body, '/data/pause/intent_id', record['identifier'])
    setp(body, '/data/pause/requested_at_utc', stamp(0))
    setp(body, '/data/pause/effective_at_utc', stamp(0))
    setp(body, '/data/pause/expires_at_utc', record['expires_at_utc'])
    return 200, body


def preplant_response(fixtures, contract_id, request, state):
    body = template(fixtures, contract_id)
    if body is None:
        return None
    submitted = request.get('body') or {}
    data = body['data']
    if 'record' in data:
        data['record']['persisted_at_utc'] = stamp(0)
        data['record']['crop_session_id'] = submitted.get('crop_session_id')
        data['record']['selected_crop_id'] = submitted.get('selected_crop_id')
    return 201, body
