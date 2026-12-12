"""Synthetic stateful scenario engine for the CP02B-R2B mock.

This module is the mock-only state layer behind `mock/server.py` scenario mode. It is not a backend,
not an identity provider and not a claim about real authentication, tenancy or hardware. It keeps
deterministic in-memory state for synthetic accounts, sessions, roles, scope, operations (irrigation
and windows), captures, inference jobs, alerts and the scheduler, so that refusals can be produced by
actual synthetic state instead of by replaying a recorded failure.

Every response produced here is validated against the contract's own proposed schema before it is
sent. No scientific value is computed: values come from recorded synthetic fixtures and from the
documented state machine only.
"""
from __future__ import annotations

import copy
from collections import OrderedDict

MOCK_NAMESPACE = 'urn:agrisense:p2:mock:scenario'
SCENARIO_SCHEMA_VERSION = '1.0.0'
FIXED_ACTOR_TOKEN = 'mock-access-token-0001'
DEFAULT_SESSION_ID = 'ses-0001'
OTHER_SESSION_ID = 'ses-0002'
OTHER_TOKEN = 'mock-access-token-0002'
DEFAULT_REFRESH_TOKEN = 'mock-refresh-token-0001'
CLOCK_BASE = '2026-12-12T09:00:00Z'
CLOCK_MINUTE = 60  # every synthetic stage boundary advances exactly one deterministic minute

STAGE_ORDER = ('REQUESTED', 'AUTHORIZED', 'DISPATCHED', 'ACKNOWLEDGED', 'CONFIRMED')
STAGE_TIMESTAMPS = {
    'REQUESTED': ('requested_at_utc',),
    'AUTHORIZED': ('requested_at_utc', 'authorized_at_utc'),
    'DISPATCHED': ('requested_at_utc', 'authorized_at_utc', 'dispatched_at_utc'),
    'ACKNOWLEDGED': ('requested_at_utc', 'authorized_at_utc', 'dispatched_at_utc',
                     'acknowledged_at_utc'),
    'CONFIRMED': ('requested_at_utc', 'authorized_at_utc', 'dispatched_at_utc',
                  'acknowledged_at_utc', 'confirmed_at_utc'),
    'FAILED': ('requested_at_utc', 'authorized_at_utc', 'failed_at_utc'),
    'UNKNOWN': ('requested_at_utc', 'authorized_at_utc', 'dispatched_at_utc'),
    'CANCELLED': ('requested_at_utc', 'authorized_at_utc', 'dispatched_at_utc', 'cancelled_at_utc'),
}

PRECONDITIONS = OrderedDict((
    ('default', 'a signed-in synthetic operator owns the default farm and unit scope'),
    ('membership-suspended', 'the synthetic membership is SUSPENDED, so scoped reads are refused'),
    ('credential-rotated', 'the stored synthetic credential was rotated, so the recorded login fails'),
    ('session-expired', 'the synthetic session has expired, so refresh and reuse are refused'),
    ('session-revoked', 'the synthetic session was signed out, so reuse of its token is refused'),
    ('session-other-owner', 'the acting token belongs to a different synthetic account than the '
                            'target session'),
    ('alert-foreign-owner', 'the addressed alert belongs to another synthetic farm'),
    ('farmer-role', 'the acting synthetic session has the FARMER role, so operator surfaces refuse'),
))

ACCOUNTS = {
    'usr-farmer-01': {
        'identifier': 'farmer@example.invalid',
        'credential': 'synthetic-not-a-secret',
        'display_name': {'en': 'Synthetic Farmer', 'ar': 'مزارع افتراضي'},
        'role': 'OPERATOR',
        'membership': 'ACTIVE',
        'farms': ('farm-nile-delta-01',),
        'units': ('unit-greenhouse-01', 'unit-open-field-01'),
    },
    'usr-other-03': {
        'identifier': 'other@example.invalid',
        'credential': 'synthetic-other-not-a-secret',
        'display_name': {'en': 'Synthetic Other Farm Operator', 'ar': 'مشغل مزرعة افتراضي آخر'},
        'role': 'FARMER',
        'membership': 'ACTIVE',
        'farms': ('farm-fayoum-02',),
        'units': (),
    },
}

UNIT_FARM = {'unit-greenhouse-01': 'farm-nile-delta-01', 'unit-open-field-01': 'farm-nile-delta-01'}
UNIT_ENVIRONMENT = {'unit-greenhouse-01': 'greenhouse', 'unit-open-field-01': 'open_field'}
CROP_SESSION_UNIT = {'cs-tomato-2026a': 'unit-greenhouse-01', 'cs-lettuce-2026a': 'unit-open-field-01'}
CROP_SESSION_CROP = {'cs-tomato-2026a': 'tomato', 'cs-lettuce-2026a': 'lettuce'}
PREPLANT_JOURNEYS = ('J1', 'J2', 'J4', 'J5')
ACTUATION_CONTRACTS = ('G02-PUMP-INTENT-V1', 'G02-PUMP-STOP-V1', 'G02-VENT-INTENT-V1')
ADMIN_SURFACES = ('G05-COMPONENTS-ROLLOUT-V1',)
SCOPED_READS = ('G01-FARMS-LIST-V1', 'G01-UNITS-LIST-V1', 'G01-MEMBERSHIPS-V1',
                'G01-SESSIONS-LIST-V1', 'G01-DEVICES-LIST-V1', 'G01-IMAGE-HISTORY-V1',
                'G01-REPORTS-EXPORT-V1', 'G02-TELEMETRY-HISTORY-V1', 'G02-AUTOMATION-STATUS-V1',
                'G02-SCHEDULER-JOBS-V1', 'G04-ALERTS-LIST-V1')


def stamp(minutes):
    """Deterministic synthetic clock: 2026-12-12T09:00:00Z plus whole minutes."""
    day_offset, minute_of_day = divmod(9 * 60 + int(minutes), 24 * 60)
    hour, minute = divmod(minute_of_day, 60)
    return f'2026-12-{12 + day_offset:02d}T{hour:02d}:{minute:02d}:00Z'


def setp(document, pointer, value):
    """Set a JSON pointer on a copied document; a missing parent is a programming error."""
    node = document
    parts = [part for part in pointer.split('/') if part]
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


def getp(document, pointer, default=None):
    node = document
    for part in [part for part in pointer.split('/') if part]:
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return default
    return node


class ScenarioState:
    """Deterministic mock-local state. Nothing leaves the process."""

    def __init__(self, fixtures):
        self.fixtures = fixtures
        self.reset()

    # ------------------------------------------------------------------ lifecycle
    def reset(self):
        self.precondition = 'default'
        self.accounts = copy.deepcopy(ACCOUNTS)
        self.sessions = {
            DEFAULT_SESSION_ID: {'account': 'usr-farmer-01', 'status': 'ACTIVE',
                                 'issued_minutes': 0, 'expires_minutes': 60},
            OTHER_SESSION_ID: {'account': 'usr-other-03', 'status': 'ACTIVE',
                               'issued_minutes': 0, 'expires_minutes': 60},
        }
        self.tokens = {FIXED_ACTOR_TOKEN: DEFAULT_SESSION_ID, OTHER_TOKEN: OTHER_SESSION_ID}
        self.refresh_tokens = {DEFAULT_REFRESH_TOKEN: DEFAULT_SESSION_ID}
        self.operations = OrderedDict()
        self.windows = {'a': self._blank_window('a'), 'b': self._blank_window('b')}
        self.captures = OrderedDict()
        self.uploads = OrderedDict()
        self.jobs = OrderedDict()
        self.pauses = OrderedDict()
        self.alerts = {
            'alt-0002': {'owner': 'usr-farmer-01', 'status': 'OPEN', 'unit': 'unit-greenhouse-01',
                         'severity': 'HIGH'},
            'alt-0004': {'owner': 'usr-farmer-01', 'status': 'OPEN', 'unit': 'unit-greenhouse-01',
                         'severity': 'MEDIUM'},
            'alt-0005': {'owner': 'usr-farmer-01', 'status': 'ACKNOWLEDGED',
                         'unit': 'unit-greenhouse-01', 'severity': 'LOW'},
        }
        self.scheduler = {'state': 'RUNNING', 'paused_reason_code': None, 'jobs': 'SCHEDULED',
                          'paused_until_utc': None}
        self.notifications = {'channel': 'PUSH', 'provider_status': 'AVAILABLE'}
        self.counters = {'intent': 0, 'capture': 0, 'upload': 0, 'job': 0, 'pause': 0}
        self.timeline = []
        self.journey = None

    @staticmethod
    def _blank_window(window_id):
        return {'window_id': window_id, 'target': None, 'stage': None, 'events': 0}

    def apply_precondition(self, name):
        if name not in PRECONDITIONS:
            return False
        self.reset()
        self.precondition = name
        if name == 'membership-suspended':
            self.accounts['usr-farmer-01']['membership'] = 'SUSPENDED'
        elif name == 'credential-rotated':
            self.accounts['usr-farmer-01']['credential'] = 'synthetic-rotated-not-a-secret'
        elif name == 'session-expired':
            self.sessions[DEFAULT_SESSION_ID]['status'] = 'EXPIRED'
        elif name == 'session-revoked':
            self.sessions[DEFAULT_SESSION_ID]['status'] = 'SIGNED_OUT'
        elif name == 'session-other-owner':
            # The acting token is delegated to another synthetic account; ses-0001 stays with its
            # real owner, so a logout addressing ses-0001 is a cross-account attempt.
            self.tokens[FIXED_ACTOR_TOKEN] = OTHER_SESSION_ID
            self.sessions[DEFAULT_SESSION_ID]['account'] = 'usr-farmer-01'
        elif name == 'alert-foreign-owner':
            self.alerts['alt-0002']['owner'] = 'usr-other-03'
        elif name == 'farmer-role':
            self.accounts['usr-farmer-01']['role'] = 'FARMER'
        self.timeline.append({'event': 'PRECONDITION', 'precondition': name})
        return True

    # ------------------------------------------------------------------ sessions
    def authenticate(self, headers):
        """Resolve the bearer token to (session_id, account) or a refusal tuple."""
        header = headers.get('authorization')
        if not header:
            return None, ('UNAUTHENTICATED', 'the synthetic mock token is required for this contract',
                          '/headers/authorization', 'missing synthetic token')
        raw = header.split(' ', 1)[-1].strip()
        session_id = self.tokens.get(raw)
        if session_id is None:
            return None, ('UNAUTHENTICATED', 'the synthetic token is not recognized',
                          '/headers/authorization', 'unrecognized synthetic token')
        session = self.sessions.get(session_id)
        if session is None:
            return None, ('UNAUTHENTICATED', 'the synthetic session no longer exists',
                          '/headers/authorization', 'unknown synthetic session')
        if session['status'] == 'EXPIRED':
            return None, ('SESSION_EXPIRED', 'the synthetic session has expired; sign in again',
                          '/headers/authorization', 'expired synthetic session')
        if session['status'] != 'ACTIVE':
            return None, ('SESSION_EXPIRED', 'the synthetic session was signed out or revoked',
                          '/headers/authorization', 'revoked synthetic session')
        account = self.accounts.get(session['account'])
        return {'session_id': session_id, 'session': session, 'account_id': session['account'],
                'account': account, 'token': raw}, None

    def login(self, body):
        identifier = body.get('identifier')
        credential = body.get('credential')
        for account_id, account in self.accounts.items():
            if account['identifier'] == identifier:
                if account['credential'] != credential:
                    return None, ('INVALID_CREDENTIALS',
                                  'the synthetic identifier and credential do not match a mock account',
                                  '/body/credential', 'credential does not match the stored synthetic value')
                session_id = DEFAULT_SESSION_ID if account_id == 'usr-farmer-01' else OTHER_SESSION_ID
                session = self.sessions[session_id]
                if session['status'] != 'ACTIVE':
                    session['status'] = 'ACTIVE'
                self.timeline.append({'event': 'LOGIN', 'account': account_id,
                                      'session': session_id})
                return {'session_id': session_id, 'account_id': account_id}, None
        return None, ('INVALID_CREDENTIALS',
                      'the synthetic identifier and credential do not match a mock account',
                      '/body/identifier', 'unknown synthetic identifier')

    def logout(self, body, actor):
        target = body.get('auth_session_id')
        session = self.sessions.get(target)
        if session is None:
            return None, ('RESOURCE_NOT_FOUND', 'the addressed synthetic session does not exist',
                          '/body/auth_session_id', 'unknown synthetic session')
        if session['account'] != actor['account_id']:
            return None, ('UNAUTHORIZED_SCOPE',
                          'the synthetic session is not authorized for this scope',
                          '/body/auth_session_id', 'session belongs to another synthetic account')
        session['status'] = 'SIGNED_OUT'
        revoked = 0
        if body.get('revoke_all_sessions'):
            for other_id, other in self.sessions.items():
                if other_id != target and other['status'] == 'ACTIVE' and \
                        other['account'] == actor['account_id']:
                    other['status'] = 'SIGNED_OUT'
                    revoked += 1
        for token, bound in list(self.tokens.items()):
            if bound == target and token != FIXED_ACTOR_TOKEN:
                self.tokens.pop(token)
        self.timeline.append({'event': 'LOGOUT', 'session': target, 'revoked_others': revoked})
        return {'session_id': target, 'revoked_others': revoked,
                'signed_out_minutes': 0}, None

    def refresh(self, body):
        token = body.get('refresh_token')
        session_id = self.refresh_tokens.get(token)
        if session_id is None:
            return None, ('UNAUTHENTICATED', 'the synthetic refresh token is not recognized',
                          '/body/refresh_token', 'unknown synthetic refresh token')
        session = self.sessions.get(session_id)
        if session is None:
            return None, ('UNAUTHENTICATED', 'the synthetic session no longer exists',
                          '/body/refresh_token', 'unknown synthetic session')
        if session['status'] == 'EXPIRED':
            return None, ('SESSION_EXPIRED', 'the synthetic session has expired; sign in again',
                          '/body/refresh_token', 'expired synthetic session')
        if session['status'] != 'ACTIVE':
            return None, ('SESSION_EXPIRED',
                          'the synthetic session was signed out; refresh is refused',
                          '/body/refresh_token', 'signed-out synthetic session')
        self.timeline.append({'event': 'REFRESH', 'session': session_id})
        return {'session_id': session_id, 'account_id': session['account']}, None

    # ------------------------------------------------------------------ authorization
    def authorize(self, contract_id, request, actor):
        """Synthetic role, membership and scope checks in a documented order."""
        account = actor['account']
        if contract_id in ADMIN_SURFACES and account['role'] not in ('OPERATOR', 'ADMIN'):
            return ('UNAUTHORIZED_SCOPE',
                    'the synthetic session does not hold the operator role this surface requires',
                    '/headers/authorization', 'role FARMER cannot access an operator surface')
        if contract_id == 'G01-MEMBERSHIPS-V1' and account['membership'] != 'ACTIVE':
            return ('UNAUTHORIZED_SCOPE',
                    'the synthetic membership is not active, so membership data is refused',
                    '/headers/authorization', 'membership SUSPENDED')
        if contract_id in SCOPED_READS and account['membership'] != 'ACTIVE':
            return ('UNAUTHORIZED_SCOPE',
                    'the synthetic membership is not active, so scoped reads are refused',
                    '/headers/authorization', 'membership SUSPENDED')
        if contract_id in ACTUATION_CONTRACTS and account['role'] not in ('OPERATOR', 'ADMIN'):
            return ('UNAUTHORIZED_SCOPE',
                    'the synthetic session does not hold the operator role actuation requires',
                    '/headers/authorization', 'role FARMER cannot act on equipment')
        path = request['path_params']
        farm, unit = path.get('farm_id'), path.get('unit_id')
        if farm is not None and farm not in account['farms'] and \
                farm not in ('farm-nile-delta-01', 'farm-fayoum-02'):
            return ('RESOURCE_NOT_FOUND', 'the addressed farm does not exist in the synthetic catalogue',
                    '/path_params/farm_id', 'unknown synthetic farm')
        if farm is not None and farm not in account['farms']:
            return ('UNAUTHORIZED_SCOPE', 'the synthetic session is not authorized for this farm',
                    '/path_params/farm_id', 'farm outside the synthetic session scope')
        if unit is not None and unit not in UNIT_FARM:
            return ('RESOURCE_NOT_FOUND', 'the addressed unit does not exist in the synthetic catalogue',
                    '/path_params/unit_id', 'unknown synthetic unit')
        if unit is not None and unit not in account['units']:
            return ('UNAUTHORIZED_SCOPE', 'the synthetic session is not authorized for this unit',
                    '/path_params/unit_id', 'unit outside the synthetic session scope')
        return None

    def authorize_alert(self, alert_id, actor):
        alert = self.alerts.get(alert_id)
        if alert is None:
            return None, ('RESOURCE_NOT_FOUND', 'the addressed alert does not exist in the synthetic catalogue',
                          '/path_params/alert_id', 'unknown synthetic alert')
        if alert['owner'] != actor['account_id']:
            return None, ('UNAUTHORIZED_SCOPE', 'the synthetic session is not authorized for this scope',
                          '/path_params/alert_id', 'alert owned by another synthetic account')
        return alert, None

    def journey_refusal(self, contract_id, request, journey):
        """Safety gates: pre-plant never actuates, open field has no window ventilation."""
        if contract_id in ACTUATION_CONTRACTS:
            if journey is None:
                return ('UNAUTHORIZED_SCOPE',
                        'actuation requires an explicit synthetic journey context',
                        '/headers/x-mock-journey', 'no synthetic journey context declared')
            if journey in PREPLANT_JOURNEYS:
                return ('UNAUTHORIZED_SCOPE', 'a pre-planting journey exposes no actuation scope',
                        '/headers/x-mock-journey', 'pre-planting actuation refused')
            unit = request['path_params'].get('unit_id')
            if contract_id == 'G02-VENT-INTENT-V1' and unit and \
                    UNIT_ENVIRONMENT.get(unit) == 'open_field':
                return ('UNAUTHORIZED_SCOPE', 'an open-field unit exposes no greenhouse ventilation',
                        '/path_params/unit_id', 'open-field ventilation refused')
            if journey == 'J3' and UNIT_ENVIRONMENT.get(unit) == 'greenhouse':
                return ('UNAUTHORIZED_SCOPE', 'an open-field journey cannot act on a greenhouse unit',
                        '/headers/x-mock-journey', 'journey and unit environment disagree')
            if journey == 'J6' and UNIT_ENVIRONMENT.get(unit) == 'open_field':
                return ('UNAUTHORIZED_SCOPE', 'a greenhouse journey cannot act on an open-field unit',
                        '/headers/x-mock-journey', 'journey and unit environment disagree')
        return None

    # ------------------------------------------------------------------ operations
    def _next(self, kind, prefix):
        self.counters[kind] += 1
        return f'{prefix}-{self.counters[kind]:04d}'

    def stage_timestamps(self, stage, base_minutes=0):
        present = STAGE_TIMESTAMPS.get(stage, ('requested_at_utc',))
        return {name: (stamp(base_minutes + index * 1) if name in present else None)
                for index, name in enumerate(('requested_at_utc', 'authorized_at_utc',
                                              'dispatched_at_utc', 'acknowledged_at_utc',
                                              'confirmed_at_utc', 'failed_at_utc',
                                              'cancelled_at_utc'))}

    def create_irrigation(self, request, actor):
        body = request.get('body') or {}
        intent_id = self._next('intent', 'int')
        unit = request['path_params'].get('unit_id')
        record = {
            'operation_id': intent_id,
            'kind': 'IRRIGATION',
            'unit_id': unit,
            'account': actor['account_id'],
            'crop_session_id': body.get('crop_session_id'),
            'requested_volume_ml': body.get('requested_volume_ml'),
            'authorized_volume_ml': body.get('requested_volume_ml'),
            'stage': 'REQUESTED',
            'reason_code': None,
            'water': {'reserved_ml': body.get('requested_volume_ml'), 'delivered_ml': None,
                      'uncertain_ml': None},
            'history': [{'stage': 'REQUESTED', 'at_utc': stamp(0)}],
        }
        self.operations[intent_id] = record
        self.timeline.append({'event': 'IRRIGATION_REQUESTED', 'operation': intent_id})
        return record

    def create_window(self, request, actor):
        window_id = request['path_params'].get('window_id')
        unit = request['path_params'].get('unit_id')
        body = request.get('body') or {}
        for existing in self.operations.values():
            if existing['kind'] == 'WINDOW' and existing['unit_id'] == unit and \
                    existing['window_id'] == window_id and existing['stage'] not in \
                    ('CONFIRMED', 'FAILED', 'CANCELLED', 'UNKNOWN'):
                return None, ('CONFLICT', 'the synthetic window already has an open intent',
                              '/body/target', 'concurrent synthetic window intent')
        record = {
            'operation_id': f'int-win-{window_id}',
            'kind': 'WINDOW',
            'window_id': window_id,
            'unit_id': request['path_params'].get('unit_id'),
            'account': actor['account_id'],
            'target': body.get('target'),
            'stage': 'REQUESTED',
            'history': [{'stage': 'REQUESTED', 'at_utc': stamp(0)}],
        }
        self.operations[record['operation_id']] = record
        self.windows[window_id] = {'window_id': window_id, 'target': body.get('target'),
                                   'stage': 'REQUESTED', 'events': 0}
        self.timeline.append({'event': 'WINDOW_REQUESTED', 'window': window_id,
                              'target': body.get('target')})
        return record, None

    def advance(self, operation_id, event, options=None):
        """Deterministic progression. Only one explicit event advances one stage."""
        if operation_id in self.operations:
            return self._advance_operation(operation_id, event)
        if operation_id in self.captures:
            return self._advance_capture(operation_id, event)
        if operation_id in self.jobs:
            return self._advance_job(operation_id, event, options or {})
        if operation_id in self.pauses:
            return self._advance_pause(operation_id, event)
        return {'error': 'unknown synthetic operation identifier'}

    def pause_scheduler(self, request, actor):
        """Record a synthetic automation pause. The contract's scheduler state has no RUNNING
        outcome on this surface, so recovery is modelled as an explicit lifecycle event."""
        body = request.get('body') or {}
        pause_id = self._next('pause', 'int-pause')
        seconds = body.get('duration_seconds') or 0
        minutes = max(1, int(seconds) // 60) if seconds else 15
        record = {'identifier': pause_id, 'kind': 'PAUSE', 'state': 'PAUSED',
                  'reason_code': body.get('reason_code'),
                  'duration_seconds': seconds, 'expires_at_utc': stamp(minutes),
                  'account': actor['account_id']}
        self.pauses[pause_id] = record
        self.scheduler['state'] = 'PAUSED'
        self.scheduler['paused_reason_code'] = body.get('reason_code')
        self.scheduler['paused_until_utc'] = stamp(minutes)
        self.timeline.append({'event': 'AUTOMATION_PAUSED', 'pause': pause_id,
                              'reason_code': body.get('reason_code')})
        return record

    def _advance_pause(self, pause_id, event):
        record = self.pauses[pause_id]
        transitions = {'RESUME': 'RUNNING', 'EXPIRE': 'EXPIRED'}
        target = transitions.get(event)
        if target is None:
            return {'error': 'unknown deterministic event for a synthetic automation pause',
                    'event': event}
        if record['state'] != 'PAUSED':
            return {'error': 'the synthetic automation pause is already resolved',
                    'state': record['state']}
        record['state'] = target
        record['resolved_at_utc'] = stamp(len(self.timeline))
        if target == 'RUNNING':
            self.scheduler['state'] = 'RUNNING'
            self.scheduler['paused_reason_code'] = None
            self.scheduler['paused_until_utc'] = None
        else:
            self.scheduler['state'] = 'PAUSED'
        self.timeline.append({'event': 'AUTOMATION_' + target, 'pause': pause_id})
        return record

    def _advance_operation(self, operation_id, event):
        record = self.operations[operation_id]
        transitions = {'AUTHORIZE': 'AUTHORIZED', 'DISPATCH': 'DISPATCHED',
                       'ACKNOWLEDGE': 'ACKNOWLEDGED', 'CONFIRM': 'CONFIRMED',
                       'FAIL': 'FAILED', 'EXPIRE': 'UNKNOWN', 'STOP': 'CANCELLED'}
        target = transitions.get(event)
        if target is None:
            return {'error': 'unknown deterministic event', 'event': event}
        if record['stage'] in ('CONFIRMED', 'FAILED', 'CANCELLED', 'UNKNOWN'):
            return {'error': 'the operation is already terminal', 'stage': record['stage']}
        order = {'REQUESTED': 0, 'AUTHORIZED': 1, 'DISPATCHED': 2, 'ACKNOWLEDGED': 3,
                 'CONFIRMED': 4, 'FAILED': 4, 'CANCELLED': 4, 'UNKNOWN': 4}
        terminal_events = ('FAILED', 'CANCELLED', 'UNKNOWN')
        if target not in terminal_events and order[target] != order[record['stage']] + 1:
            return {'error': 'the requested transition does not advance exactly one stage',
                    'stage': record['stage'], 'event': event}
        record['stage'] = target
        record['history'].append({'stage': target, 'at_utc': stamp(len(record['history']))})
        if record['kind'] == 'WINDOW':
            self.windows[record['window_id']]['stage'] = target
            self.windows[record['window_id']]['events'] += 1
        if record['kind'] == 'IRRIGATION':
            water = record['water']
            if target == 'CONFIRMED':
                water['delivered_ml'] = record['authorized_volume_ml']
                water['uncertain_ml'] = 0
            elif target in ('FAILED', 'UNKNOWN'):
                water['delivered_ml'] = None
                water['uncertain_ml'] = water['reserved_ml']
                if target == 'FAILED':
                    record['reason_code'] = 'CONTROLLER_FAULT'
            elif target == 'CANCELLED':
                water['delivered_ml'] = None
                water['uncertain_ml'] = water['reserved_ml']
        self.timeline.append({'event': 'ADVANCE', 'operation': operation_id, 'stage': target})
        return record

    def _advance_capture(self, capture_id, event):
        record = self.captures[capture_id]
        transitions = {'CAPTURE': 'CAPTURED', 'FAIL': 'FAILED', 'BLOCK': 'BLOCKED'}
        target = transitions.get(event)
        if target is None:
            return {'error': 'unknown deterministic event for a synthetic capture',
                    'event': event}
        if record['status'] in ('CAPTURED', 'FAILED', 'BLOCKED'):
            return {'error': 'the synthetic capture is already terminal', 'status': record['status']}
        if target == 'CAPTURED' and record['status'] == 'REQUESTED':
            record['status'] = 'CAPTURED'
        else:
            record['status'] = target
        record['captured_at_utc'] = stamp(len(self.timeline))
        self.timeline.append({'event': 'CAPTURE_ADVANCE', 'capture': capture_id,
                              'status': record['status']})
        return record

    def _advance_job(self, job_id, event, options):
        record = self.jobs[job_id]
        transitions = {'RUN': 'RUNNING', 'SUCCEED': 'SUCCEEDED', 'FAIL': 'FAILED',
                       'EXPIRE': 'UNKNOWN'}
        target = transitions.get(event)
        if target is None:
            return {'error': 'unknown deterministic event for a synthetic inference job',
                    'event': event}
        if record['state'] in ('SUCCEEDED', 'FAILED', 'UNKNOWN'):
            return {'error': 'the synthetic inference job is already terminal',
                    'state': record['state']}
        if target == 'RUNNING' and record['state'] != 'QUEUED':
            return {'error': 'only a queued synthetic job can start running'}
        record['state'] = target
        if target == 'SUCCEEDED':
            outcome = (options or {}).get('outcome', 'CLASSIFIED')
            if outcome not in ('CLASSIFIED', 'INCONCLUSIVE'):
                return {'error': 'unknown synthetic inference outcome', 'outcome': outcome}
            record['outcome'] = outcome
        if target == 'FAILED':
            record['reason_code'] = 'INFERENCE_FAILED'
        self.timeline.append({'event': 'JOB_ADVANCE', 'job': job_id, 'state': target})
        return record

    def stop_irrigation(self, request, actor):
        body = request.get('body') or {}
        operation_id = body.get('intent_id')
        record = self.operations.get(operation_id)
        if record is None:
            return None, ('RESOURCE_NOT_FOUND', 'the addressed synthetic intent does not exist',
                          '/body/intent_id', 'unknown synthetic intent')
        if record['kind'] != 'IRRIGATION':
            return None, ('RESOURCE_NOT_FOUND', 'the addressed synthetic intent is not an irrigation intent',
                          '/body/intent_id', 'intent is not an irrigation operation')
        if record['account'] != actor['account_id']:
            return None, ('UNAUTHORIZED_SCOPE', 'the synthetic session is not authorized for this scope',
                          '/body/intent_id', 'intent owned by another synthetic account')
        if record['stage'] in ('CONFIRMED', 'FAILED', 'CANCELLED'):
            return None, ('CONFLICT', 'the synthetic intent is already terminal and cannot be stopped',
                          '/body/intent_id', 'terminal synthetic intent')
        record['stage'] = 'CANCELLED'
        record['history'].append({'stage': 'CANCELLED', 'at_utc': stamp(len(record['history']))})
        # A stop removes future delivery; it does not assert a measured delivered volume.
        record['water']['delivered_ml'] = None
        record['water']['uncertain_ml'] = record['water']['reserved_ml']
        self.timeline.append({'event': 'STOP', 'operation': operation_id})
        return record, None

    def create_capture(self, request, actor):
        body = request.get('body') or {}
        capture_id = self._next('capture', 'cap')
        record = {'capture_id': capture_id,
                  'unit_id': request['path_params'].get('unit_id'),
                  'crop_session_id': body.get('crop_session_id'),
                  'crop_id': body.get('crop_id'), 'status': 'REQUESTED',
                  'account': actor['account_id'], 'receipt_id': None, 'job_id': None}
        self.captures[capture_id] = record
        self.timeline.append({'event': 'CAPTURE_REQUESTED', 'capture': capture_id})
        return record

    def register_upload(self, request, actor):
        body = request.get('body') or {}
        upload_id = self._next('upload', 'rcp')
        capture_id = body.get('capture_id')
        capture = self.captures.get(capture_id)
        if capture is None:
            return None, ('RESOURCE_NOT_FOUND', 'the addressed synthetic capture does not exist',
                          '/body/capture_id', 'unknown synthetic capture')
        if capture['account'] != actor['account_id']:
            return None, ('UNAUTHORIZED_SCOPE', 'the synthetic session is not authorized for this scope',
                          '/body/capture_id', 'capture owned by another synthetic account')
        if body.get('crop_session_id') != capture['crop_session_id']:
            return None, ('INVALID_INPUT',
                          'the upload crop session does not match the recorded capture',
                          '/body/crop_session_id', 'crop session does not match the capture')
        record = {'receipt_id': upload_id, 'capture_id': capture_id,
                  'crop_session_id': capture['crop_session_id'], 'crop_id': capture['crop_id'],
                  'diagnosis_status': 'NOT_DIAGNOSED_RECEIPT_ONLY', 'job_id': None,
                  'account': actor['account_id']}
        self.uploads[upload_id] = record
        capture['receipt_id'] = upload_id
        self.timeline.append({'event': 'UPLOAD_RECEIVED', 'receipt': upload_id,
                              'capture': capture_id})
        return record, None

    def create_job(self, request, actor):
        body = request.get('body') or {}
        receipt_id = body.get('receipt_id')
        upload = self.uploads.get(receipt_id)
        if upload is None:
            return None, ('RESOURCE_NOT_FOUND', 'the addressed synthetic receipt does not exist',
                          '/body/receipt_id', 'unknown synthetic receipt')
        if upload['account'] != actor['account_id']:
            return None, ('UNAUTHORIZED_SCOPE', 'the synthetic session is not authorized for this scope',
                          '/body/receipt_id', 'receipt owned by another synthetic account')
        job_id = self._next('job', 'job')
        record = {'job_id': job_id, 'receipt_id': receipt_id, 'capture_id': upload['capture_id'],
                  'crop_id': upload['crop_id'], 'state': 'QUEUED', 'account': actor['account_id'],
                  'prediction': None}
        self.jobs[job_id] = record
        upload['job_id'] = job_id
        self.timeline.append({'event': 'JOB_CREATED', 'job': job_id})
        return record, None
