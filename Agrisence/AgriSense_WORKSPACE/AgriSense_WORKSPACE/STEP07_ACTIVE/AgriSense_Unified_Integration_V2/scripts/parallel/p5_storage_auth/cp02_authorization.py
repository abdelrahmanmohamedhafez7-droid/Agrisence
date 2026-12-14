"""CP02 authorization + membership core — PROPOSED_BOUNDED_CANDIDATE.

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` /
``NOT_PRODUCTION_AUTHENTICATION`` / ``NOT_SHARED_API_IMPLEMENTATION``.

A reusable, namespaced candidate that composes the accepted F02/F03 primitives'
scope grammar with an isolated human principal/membership/role candidate. It is
NOT a competing production auth engine: it is lane-owned, is wired to nothing
in ``api/`` or ``services/``, and no production role policy is approved.

Core invariants:
  * A trusted principal is resolved server-side through the ``provider`` seam
    (``cp02_principal``); caller-supplied identifiers are CLAIMS only.
  * Every decision re-reads authoritative stored state (tenant/farm/plot/crop/
    device ancestry, membership status/role, device grant) on the current
    connection inside the operation; there is no cached permission.
  * Default deny: missing principal, unknown action, malformed claim, ambiguity,
    revoked membership/grant, missing membership/grant, inactive resource and
    unavailable authority all deny.
  * Refused requests never mutate protected domain state; every decision
    (allowed or refused) appends one immutable internal audit row.
  * Public denial is non-disclosing (one of three error strings); the internal
    diagnostic reason class lives only in the internal audit/decision record.
"""
from __future__ import annotations

import re
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Any, Callable

from scripts.parallel.p5_storage_auth.cp02_interface import (
    ACTION_PERMISSION,
    ALLOW,
    AuditContext,
    DENY_ACCOUNT_INACTIVE,
    DENY_AMBIGUOUS_SCOPE,
    DENY_AUTHORITY_UNAVAILABLE,
    DENY_CONTEXT_MALFORMED,
    DENY_CONTEXT_MISSING,
    DENY_DEVICE_GRANT_ABSENT,
    DENY_DEVICE_GRANT_REVOKED,
    DENY_MALFORMED_CLAIM,
    DENY_MALFORMED_REQUEST,
    DENY_MEMBERSHIP_ABSENT,
    DENY_MEMBERSHIP_INACTIVE,
    DENY_MEMBERSHIP_REVOKED,
    DENY_NESTED_MISMATCH,
    DENY_PAGINATION_SCOPE,
    DENY_PRINCIPAL_DOMAIN_WRONG,
    DENY_REQUEST_AUTHORITY_FIELD,
    DENY_RESOURCE_INACTIVE,
    DENY_ROLE_LACKS_PERMISSION,
    DENY_ROLE_UNKNOWN,
    DENY_SCOPE_SUBSTITUTION,
    DENY_UNKNOWN_ACTION,
    DENY_UNRESOLVED_RESOURCE,
    DENY_UNSUPPORTED_ACTION,
    DISALLOWED_HUMAN_ACTIONS,
    Decision,
    PrincipalResolutionRefused,
    RequestClaims,
    ResolvedPrincipal,
    ROLE_PERMISSIONS,
    SUPPORTED_ACTIONS,
    public_denial,
)
from scripts.parallel.p5_storage_auth.cp02_principal import resolve_principal

_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_AUTHORITY_CLAIM_FIELDS = ('user_id', 'actor', 'role', 'permission', 'scope')
_REQUIRED_SCOPE_FIELDS = ('tenant_id', 'farm_id', 'plot_id')
_OPTIONAL_SCOPE_FIELDS = ('crop_session_id', 'device_id', 'record_id')
_PAGINATION_KEYS = frozenset({'limit', 'offset'})


@dataclass(frozen=True)
class AuthzResult:
    """Result of an authorization decision + its internal audit context."""
    decision: Decision
    audit: AuditContext

    @property
    def allowed(self) -> bool:
        return self.decision.allowed

    def public_view(self) -> dict:
        return self.decision.public_view()


@dataclass(frozen=True)
class OpResult:
    """Result of a protected operation: decision/audit plus optional value."""
    decision: Decision
    audit: AuditContext
    value: Any = None

    @property
    def allowed(self) -> bool:
        return self.decision.allowed

    def public_view(self) -> dict:
        view = self.decision.public_view()
        if self.allowed:
            view['value'] = self.value
        return view


def _tick_iso(now_tick: int) -> str:
    return f'fixture-tick:{now_tick}'


def _is_valid_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_ID_RE.fullmatch(value))


def _requested_scope_str(claims: Any) -> str:
    if not isinstance(claims, RequestClaims):
        return 'malformed'
    parts = [str(getattr(claims, name)) for name in
             ('tenant_id', 'farm_id', 'plot_id', 'crop_session_id', 'device_id', 'record_id')]
    return '/'.join(parts)


def _resolved_scope_str(scope: dict) -> str:
    if not scope:
        return 'unresolved'
    base = f"{scope.get('tenant_id')}/{scope.get('farm_id')}/{scope.get('plot_id')}"
    if scope.get('crop_session_id'):
        base += f"/crop:{scope['crop_session_id']}"
    if scope.get('device_id'):
        base += f"/device:{scope['device_id']}"
    if scope.get('record_id'):
        base += f"/record:{scope['record_id']}"
    return base


def _append_audit(conn, audit: AuditContext) -> None:
    conn.execute(
        'INSERT INTO c02_auth_audit (audit_id, clock_source, clock_value, correlation_id, '
        'actor, actor_domain, requested_scope, resolved_scope, action, outcome, '
        'reason_class, public_reason, membership_state, grant_state, auth_session_ref, '
        'principal_provenance, extra_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (audit.audit_id, audit.clock_source, audit.clock_value, audit.correlation_id,
         audit.actor, audit.actor_domain, audit.requested_scope, audit.resolved_scope,
         audit.action, audit.outcome, audit.reason_class, audit.public_reason,
         audit.membership_state, audit.grant_state, audit.auth_session_ref,
         audit.principal_provenance, '{}'))


def _audit(now_tick, correlation_id, *, action, actor='<unresolved>', actor_domain='unknown',
           requested_scope='', resolved_scope='unresolved', outcome='denied',
           reason_class=DENY_AUTHORITY_UNAVAILABLE, membership_state='not_evaluated',
           grant_state='not_evaluated', auth_session_ref='', provenance='none',
           audit_id=None) -> AuditContext:
    return AuditContext(
        audit_id=audit_id or uuid.uuid4().hex,
        clock_source='fixture_tick',
        clock_value=_tick_iso(now_tick) if isinstance(now_tick, int) else 'invalid-tick',
        correlation_id=str(correlation_id) if isinstance(correlation_id, str) and correlation_id else 'missing',
        actor=actor, actor_domain=actor_domain,
        requested_scope=requested_scope, resolved_scope=resolved_scope,
        action=str(action) if isinstance(action, str) else 'invalid',
        outcome=outcome, reason_class=reason_class,
        public_reason=public_denial(reason_class)['error'],
        membership_state=membership_state, grant_state=grant_state,
        auth_session_ref=str(auth_session_ref or ''),
        principal_provenance=provenance,
    )


def _decision(reason_class: str) -> Decision:
    if reason_class == ALLOW:
        return Decision(True, ALLOW)
    return Decision(False, reason_class)


class _Evaluation:
    """Mutable internal evaluation state for one decision."""

    def __init__(self, *, action, claims, now_tick, correlation_id):
        self.action = action
        self.claims = claims
        self.now_tick = now_tick
        self.correlation_id = correlation_id
        self.requested_scope = _requested_scope_str(claims)
        self.resolved_scope = 'unresolved'
        self.actor = '<unresolved>'
        self.actor_domain = 'unknown'
        self.auth_session_ref = ''
        self.provenance = 'none'
        self.membership_state = 'not_evaluated'
        self.grant_state = 'not_evaluated'
        self.scope: dict = {}

    def audit(self, reason_class: str, *, outcome: str) -> AuditContext:
        return _audit(
            self.now_tick, self.correlation_id, action=self.action, actor=self.actor,
            actor_domain=self.actor_domain, requested_scope=self.requested_scope,
            resolved_scope=self.resolved_scope, outcome=outcome, reason_class=reason_class,
            membership_state=self.membership_state, grant_state=self.grant_state,
            auth_session_ref=self.auth_session_ref, provenance=self.provenance)


def _validate_request(ev: _Evaluation) -> str | None:
    """Validate action/claims/pagination shape. Returns a denial class or None."""
    action = ev.action
    if isinstance(action, str) and action in DISALLOWED_HUMAN_ACTIONS:
        return DENY_UNSUPPORTED_ACTION
    if not isinstance(action, str) or action not in SUPPORTED_ACTIONS:
        return DENY_UNKNOWN_ACTION
    if not isinstance(ev.correlation_id, str) or not ev.correlation_id.strip():
        return DENY_MALFORMED_REQUEST
    if type(ev.now_tick) is not int or ev.now_tick < 0:
        return DENY_MALFORMED_REQUEST
    claims = ev.claims
    if not isinstance(claims, RequestClaims):
        return DENY_MALFORMED_REQUEST
    for field_name in _AUTHORITY_CLAIM_FIELDS:
        if getattr(claims, field_name, None) is not None:
            return DENY_REQUEST_AUTHORITY_FIELD
    for field_name in _REQUIRED_SCOPE_FIELDS:
        if not _is_valid_id(getattr(claims, field_name, None)):
            return DENY_MALFORMED_CLAIM
    for field_name in _OPTIONAL_SCOPE_FIELDS:
        value = getattr(claims, field_name, None)
        if value is not None and not _is_valid_id(value):
            return DENY_MALFORMED_CLAIM
    if action in ('detail', 'update', 'delete', 'download') and claims.record_id is None:
        return DENY_MALFORMED_REQUEST
    if action in ('nested_lookup',) and claims.crop_session_id is None and claims.device_id is None:
        return DENY_MALFORMED_REQUEST
    return None


def _validate_pagination(pagination: Any) -> tuple[str | None, dict]:
    if pagination is None:
        return None, {'limit': 100, 'offset': 0}
    if not isinstance(pagination, dict):
        return DENY_MALFORMED_REQUEST, {}
    extra = {k for k in pagination if k not in _PAGINATION_KEYS}
    if extra:
        # A scope/tenant key smuggled into pagination is a widening attempt.
        return DENY_PAGINATION_SCOPE, {}
    limit = pagination.get('limit', 100)
    offset = pagination.get('offset', 0)
    if type(limit) is not int or type(offset) is not int:
        return DENY_MALFORMED_REQUEST, {}
    if not (1 <= limit <= 100) or offset < 0:
        return DENY_MALFORMED_REQUEST, {}
    return None, {'limit': limit, 'offset': offset}


def _resolve_hierarchy(conn, claims: RequestClaims) -> tuple[str | None, dict]:
    """Resolve tenant -> farm -> plot -> crop/device/record ancestry from stored state."""
    tenant_id, farm_id, plot_id = claims.tenant_id, claims.farm_id, claims.plot_id
    scope = {'tenant_id': tenant_id, 'farm_id': farm_id, 'plot_id': plot_id,
             'crop_session_id': claims.crop_session_id, 'device_id': claims.device_id,
             'record_id': claims.record_id}
    tenant = conn.execute(
        'SELECT status FROM c02_tenant WHERE tenant_id=?', (tenant_id,)).fetchone()
    if tenant is None:
        return DENY_UNRESOLVED_RESOURCE, scope
    if tenant['status'] != 'active':
        return DENY_RESOURCE_INACTIVE, scope
    farm = conn.execute(
        'SELECT status FROM c02_farm WHERE tenant_id=? AND farm_id=?',
        (tenant_id, farm_id)).fetchone()
    if farm is None:
        elsewhere = conn.execute(
            'SELECT 1 FROM c02_farm WHERE farm_id=? AND tenant_id<>? LIMIT 1',
            (farm_id, tenant_id)).fetchone()
        return (DENY_SCOPE_SUBSTITUTION if elsewhere else DENY_UNRESOLVED_RESOURCE), scope
    if farm['status'] != 'active':
        return DENY_RESOURCE_INACTIVE, scope
    plot = conn.execute(
        'SELECT status FROM c02_plot WHERE tenant_id=? AND farm_id=? AND plot_id=?',
        (tenant_id, farm_id, plot_id)).fetchone()
    if plot is None:
        elsewhere = conn.execute(
            'SELECT 1 FROM c02_plot WHERE farm_id=? AND plot_id=? AND tenant_id<>? LIMIT 1',
            (farm_id, plot_id, tenant_id)).fetchone()
        return (DENY_SCOPE_SUBSTITUTION if elsewhere else DENY_UNRESOLVED_RESOURCE), scope
    if plot['status'] != 'active':
        return DENY_RESOURCE_INACTIVE, scope
    if claims.crop_session_id is not None:
        crop = conn.execute(
            'SELECT status FROM c02_crop_session WHERE tenant_id=? AND farm_id=? '
            'AND plot_id=? AND crop_session_id=?',
            (tenant_id, farm_id, plot_id, claims.crop_session_id)).fetchone()
        if crop is None:
            elsewhere = conn.execute(
                'SELECT 1 FROM c02_crop_session WHERE crop_session_id=? LIMIT 1',
                (claims.crop_session_id,)).fetchone()
            return (DENY_NESTED_MISMATCH if elsewhere else DENY_UNRESOLVED_RESOURCE), scope
        if crop['status'] != 'active':
            return DENY_RESOURCE_INACTIVE, scope
    if claims.device_id is not None:
        device = conn.execute(
            'SELECT status FROM c02_device WHERE tenant_id=? AND farm_id=? AND plot_id=? '
            'AND device_id=?',
            (tenant_id, farm_id, plot_id, claims.device_id)).fetchone()
        if device is None:
            elsewhere = conn.execute(
                'SELECT 1 FROM c02_device WHERE device_id=? LIMIT 1',
                (claims.device_id,)).fetchone()
            return (DENY_NESTED_MISMATCH if elsewhere else DENY_UNRESOLVED_RESOURCE), scope
        if device['status'] != 'active':
            return DENY_RESOURCE_INACTIVE, scope
    if claims.record_id is not None:
        record = conn.execute(
            'SELECT tenant_id, farm_id, plot_id, crop_session_id, status FROM c02_record '
            'WHERE record_id=?', (claims.record_id,)).fetchone()
        if record is None:
            return DENY_UNRESOLVED_RESOURCE, scope
        if (record['tenant_id'], record['farm_id'], record['plot_id']) != (
                tenant_id, farm_id, plot_id):
            return DENY_NESTED_MISMATCH, scope
        if (claims.crop_session_id is not None
                and record['crop_session_id'] != claims.crop_session_id):
            return DENY_NESTED_MISMATCH, scope
        scope['record_status'] = record['status']
        scope['record_crop_session_id'] = record['crop_session_id']
    return None, scope


def _resolve_membership(conn, ev: _Evaluation, user_id: str) -> tuple[str | None, str | None, dict]:
    """Resolve the single authoritative active membership for the scope.

    Returns ``(denial_class_or_None, role_or_None, membership_state)``.
    """
    claims = ev.claims
    rows = conn.execute(
        'SELECT membership_id, role, status, crop_session_id FROM c02_membership '
        'WHERE user_id=? AND tenant_id=? AND farm_id=? AND plot_id=?',
        (user_id, claims.tenant_id, claims.farm_id, claims.plot_id)).fetchall()
    if claims.crop_session_id is not None:
        relevant = [r for r in rows
                    if r['crop_session_id'] is None or r['crop_session_id'] == claims.crop_session_id]
    else:
        relevant = [r for r in rows if r['crop_session_id'] is None]
    active = [r for r in relevant if r['status'] == 'active']
    if len(active) > 1:
        return DENY_AMBIGUOUS_SCOPE, None, 'ambiguous'
    if len(active) == 1:
        role = active[0]['role']
        return None, role, f'active:{role}'
    if relevant:
        if any(r['status'] == 'revoked' for r in relevant):
            return DENY_MEMBERSHIP_REVOKED, None, 'revoked'
        return DENY_MEMBERSHIP_INACTIVE, None, 'inactive'
    # No membership row covering the claimed scope. Distinguish "has membership
    # elsewhere in this tenant" (scope substitution) from no relationship at all.
    elsewhere = conn.execute(
        'SELECT 1 FROM c02_membership WHERE user_id=? AND tenant_id=? LIMIT 1',
        (user_id, claims.tenant_id)).fetchone()
    if elsewhere:
        return DENY_SCOPE_SUBSTITUTION, None, 'scope_not_covered'
    return DENY_MEMBERSHIP_ABSENT, None, 'absent'


def _resolve_device_grant(conn, ev: _Evaluation, user_id: str) -> tuple[str | None, str]:
    claims = ev.claims
    if claims.device_id is None:
        return None, 'none'
    row = conn.execute(
        'SELECT status FROM c02_device_grant WHERE user_id=? AND tenant_id=? AND farm_id=? '
        'AND plot_id=? AND device_id=?',
        (user_id, claims.tenant_id, claims.farm_id, claims.plot_id, claims.device_id)).fetchone()
    if row is None:
        return DENY_DEVICE_GRANT_ABSENT, 'absent'
    if row['status'] != 'active':
        return DENY_DEVICE_GRANT_REVOKED, 'revoked'
    return None, 'active'


def evaluate_decision(conn, *, provider, context_ref, claims, action, now_tick,
                      correlation_id) -> AuthzResult:
    """Pure authorization decision (no domain read/write). Records one audit row."""
    ev = _Evaluation(action=action, claims=claims, now_tick=now_tick,
                     correlation_id=correlation_id)

    def deny(reason_class: str) -> AuthzResult:
        audit = ev.audit(reason_class, outcome='denied')
        _append_audit(conn, audit)
        return AuthzResult(_decision(reason_class), audit)

    shape_error = _validate_request(ev)
    if shape_error is not None:
        return deny(shape_error)

    # Resolve the trusted server-side principal through the seam.
    try:
        principal: ResolvedPrincipal = resolve_principal(
            conn, provider=provider, context_ref=context_ref, now_tick=now_tick)
    except PrincipalResolutionRefused as exc:
        return deny(exc.reason_class)
    except Exception:  # fail-closed on any unexpected/unavailable authority
        return deny(DENY_AUTHORITY_UNAVAILABLE)
    if not isinstance(principal, ResolvedPrincipal):
        return deny(DENY_CONTEXT_MALFORMED)
    ev.actor = principal.user_id
    ev.actor_domain = principal.principal_domain
    ev.auth_session_ref = principal.auth_session_ref or ''
    ev.provenance = principal.provenance
    if principal.principal_domain != 'human_fixture' or principal.is_production_authentication:
        return deny(DENY_PRINCIPAL_DOMAIN_WRONG)

    hierarchy_error, scope = _resolve_hierarchy(conn, claims)
    ev.scope = scope
    ev.resolved_scope = _resolved_scope_str(scope)
    if hierarchy_error is not None:
        return deny(hierarchy_error)

    membership_error, role, membership_state = _resolve_membership(conn, ev, principal.user_id)
    ev.membership_state = membership_state
    if membership_error is not None:
        return deny(membership_error)

    if role not in ROLE_PERMISSIONS:
        ev.membership_state = f'unknown_role:{role}'
        return deny(DENY_ROLE_UNKNOWN)
    required_permission = ACTION_PERMISSION[action]
    if required_permission not in ROLE_PERMISSIONS[role]:
        return deny(DENY_ROLE_LACKS_PERMISSION)

    grant_error, grant_state = _resolve_device_grant(conn, ev, principal.user_id)
    ev.grant_state = grant_state
    if grant_error is not None:
        return deny(grant_error)

    audit = ev.audit(ALLOW, outcome='allowed')
    _append_audit(conn, audit)
    return AuthzResult(_decision(ALLOW), audit)


# --------------------------------------------------------------------------- #
# Protected read operations (authorize, then read only in-scope data)
# --------------------------------------------------------------------------- #


def _scoped_records(conn, scope: dict, *, include_archived: bool = False) -> list[dict]:
    sql = ('SELECT record_id, tenant_id, farm_id, plot_id, crop_session_id, kind, value, '
           'status, created_tick, updated_tick FROM c02_record '
           'WHERE tenant_id=? AND farm_id=? AND plot_id=?')
    params: list[Any] = [scope['tenant_id'], scope['farm_id'], scope['plot_id']]
    if scope.get('crop_session_id'):
        sql += ' AND crop_session_id=?'
        params.append(scope['crop_session_id'])
    if not include_archived:
        sql += " AND status='active'"
    sql += ' ORDER BY record_id'
    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def op_list(conn, *, provider, context_ref, claims, now_tick, correlation_id,
            pagination=None) -> OpResult:
    """List in-scope records (read). Requires a plot/crop claim; never unscoped."""
    shape = _validate_request(_Evaluation(action='list', claims=claims,
                                          now_tick=now_tick, correlation_id=correlation_id))
    if shape is not None:
        res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                                claims=claims, action='list', now_tick=now_tick,
                                correlation_id=correlation_id)
        return OpResult(res.decision, res.audit)
    page_err, page = _validate_pagination(pagination)
    if page_err is not None:
        res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                                claims=claims, action='list', now_tick=now_tick,
                                correlation_id=correlation_id)
        return OpResult(Decision(False, page_err), res.audit)
    res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                            claims=claims, action='list', now_tick=now_tick,
                            correlation_id=correlation_id)
    if not res.allowed:
        return OpResult(res.decision, res.audit)
    scope = {'tenant_id': claims.tenant_id, 'farm_id': claims.farm_id,
             'plot_id': claims.plot_id, 'crop_session_id': claims.crop_session_id}
    rows = _scoped_records(conn, scope)
    return OpResult(res.decision, res.audit, {'records': rows, 'count': len(rows)})


def op_detail(conn, *, provider, context_ref, claims, now_tick, correlation_id) -> OpResult:
    """Read one in-scope record by its direct identifier (detail)."""
    res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                            claims=claims, action='detail', now_tick=now_tick,
                            correlation_id=correlation_id)
    if not res.allowed:
        return OpResult(res.decision, res.audit)
    row = conn.execute(
        'SELECT record_id, tenant_id, farm_id, plot_id, crop_session_id, kind, value, status, '
        'created_tick, updated_tick FROM c02_record WHERE record_id=?', (claims.record_id,)
    ).fetchone()
    return OpResult(res.decision, res.audit, dict(row) if row else None)


def op_nested_lookup(conn, *, provider, context_ref, claims, now_tick, correlation_id) -> OpResult:
    """Resolve a nested crop-session or device inside the claimed ancestry."""
    res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                            claims=claims, action='nested_lookup', now_tick=now_tick,
                            correlation_id=correlation_id)
    if not res.allowed:
        return OpResult(res.decision, res.audit)
    value: dict = {}
    if claims.crop_session_id is not None:
        row = conn.execute(
            'SELECT * FROM c02_crop_session WHERE tenant_id=? AND farm_id=? AND plot_id=? '
            'AND crop_session_id=?',
            (claims.tenant_id, claims.farm_id, claims.plot_id, claims.crop_session_id)).fetchone()
        value['crop_session'] = dict(row) if row else None
    if claims.device_id is not None:
        row = conn.execute(
            'SELECT * FROM c02_device WHERE tenant_id=? AND farm_id=? AND plot_id=? '
            'AND device_id=?',
            (claims.tenant_id, claims.farm_id, claims.plot_id, claims.device_id)).fetchone()
        value['device'] = dict(row) if row else None
    return OpResult(res.decision, res.audit, value)


def op_download(conn, *, provider, context_ref, claims, now_tick, correlation_id) -> OpResult:
    """Download one in-scope record's content (download)."""
    res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                            claims=claims, action='download', now_tick=now_tick,
                            correlation_id=correlation_id)
    if not res.allowed:
        return OpResult(res.decision, res.audit)
    row = conn.execute('SELECT record_id, value FROM c02_record WHERE record_id=?',
                       (claims.record_id,)).fetchone()
    content = f"record={row['record_id']}\nvalue={row['value']}\n" if row else ''
    return OpResult(res.decision, res.audit, {'record_id': claims.record_id, 'content': content})


def op_export(conn, *, provider, context_ref, claims, now_tick, correlation_id) -> OpResult:
    """Export all in-scope records as a bounded payload (export)."""
    res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                            claims=claims, action='export', now_tick=now_tick,
                            correlation_id=correlation_id)
    if not res.allowed:
        return OpResult(res.decision, res.audit)
    scope = {'tenant_id': claims.tenant_id, 'farm_id': claims.farm_id,
             'plot_id': claims.plot_id, 'crop_session_id': claims.crop_session_id}
    rows = _scoped_records(conn, scope)
    return OpResult(res.decision, res.audit, {'export': rows, 'count': len(rows)})


def op_history(conn, *, provider, context_ref, claims, now_tick, correlation_id,
               pagination=None) -> OpResult:
    """Read immutable history for one in-scope record, paginated (history)."""
    if pagination is not None:
        page_err, page = _validate_pagination(pagination)
        if page_err is not None:
            res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                                    claims=claims, action='history', now_tick=now_tick,
                                    correlation_id=correlation_id)
            return OpResult(Decision(False, page_err), res.audit)
    else:
        page = {'limit': 100, 'offset': 0}
    res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                            claims=claims, action='history', now_tick=now_tick,
                            correlation_id=correlation_id)
    if not res.allowed:
        return OpResult(res.decision, res.audit)
    total = conn.execute('SELECT COUNT(*) FROM c02_record_history WHERE record_id=?',
                         (claims.record_id,)).fetchone()[0]
    rows = conn.execute(
        'SELECT history_id, record_id, event, value, tick, actor FROM c02_record_history '
        'WHERE record_id=? ORDER BY history_id LIMIT ? OFFSET ?',
        (claims.record_id, page['limit'], page['offset'])).fetchall()
    return OpResult(res.decision, res.audit, {
        'items': [dict(r) for r in rows], 'total': total,
        'limit': page['limit'], 'offset': page['offset']})


def op_paginate(conn, *, provider, context_ref, claims, now_tick, correlation_id,
                pagination=None) -> OpResult:
    """Paginated in-scope record listing (paginate)."""
    page_err, page = _validate_pagination(pagination)
    res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                            claims=claims, action='paginate', now_tick=now_tick,
                            correlation_id=correlation_id)
    if page_err is not None:
        return OpResult(Decision(False, page_err), res.audit)
    if not res.allowed:
        return OpResult(res.decision, res.audit)
    scope = {'tenant_id': claims.tenant_id, 'farm_id': claims.farm_id,
             'plot_id': claims.plot_id, 'crop_session_id': claims.crop_session_id}
    rows = _scoped_records(conn, scope)
    offset, limit = page['offset'], page['limit']
    return OpResult(res.decision, res.audit, {
        'items': rows[offset:offset + limit], 'total': len(rows),
        'limit': limit, 'offset': offset})


# --------------------------------------------------------------------------- #
# Protected mutations: decision and write share one write transaction.
# --------------------------------------------------------------------------- #


def _run_mutation(conn, *, action: str, provider, context_ref, claims, now_tick,
                  correlation_id, mutation: Callable[[], Any],
                  after_authorize_hook: Callable[[], None] | None = None) -> OpResult:
    """Decision + mutation in one BEGIN IMMEDIATE transaction; audit after."""
    if conn.in_transaction:
        raise sqlite3.OperationalError('transaction ownership required')
    ev = _Evaluation(action=action, claims=claims, now_tick=now_tick,
                     correlation_id=correlation_id)

    def _deny(reason_class: str) -> OpResult:
        audit = ev.audit(reason_class, outcome='denied')
        _append_audit(conn, audit)
        return OpResult(Decision(False, reason_class), audit)

    shape_error = _validate_request(ev)
    if shape_error is not None:
        return _deny(shape_error)

    conn.execute('BEGIN IMMEDIATE')
    try:
        # Inline decision evaluation inside the write transaction so the
        # authorization re-read and the mutation share one serialized snapshot.
        try:
            principal = resolve_principal(conn, provider=provider,
                                          context_ref=context_ref, now_tick=now_tick)
        except PrincipalResolutionRefused as exc:
            conn.execute('ROLLBACK')
            return _deny(exc.reason_class)
        except Exception:
            conn.execute('ROLLBACK')
            return _deny(DENY_AUTHORITY_UNAVAILABLE)
        if not isinstance(principal, ResolvedPrincipal):
            conn.execute('ROLLBACK')
            return _deny(DENY_CONTEXT_MALFORMED)
        ev.actor = principal.user_id
        ev.actor_domain = principal.principal_domain
        ev.auth_session_ref = principal.auth_session_ref or ''
        ev.provenance = principal.provenance
        if principal.principal_domain != 'human_fixture' or principal.is_production_authentication:
            conn.execute('ROLLBACK')
            return _deny(DENY_PRINCIPAL_DOMAIN_WRONG)

        hierarchy_error, scope = _resolve_hierarchy(conn, claims)
        ev.scope = scope
        ev.resolved_scope = _resolved_scope_str(scope)
        if hierarchy_error is not None:
            conn.execute('ROLLBACK')
            return _deny(hierarchy_error)
        if action in ('update', 'delete') and scope.get('record_status') != 'active':
            conn.execute('ROLLBACK')
            return _deny(DENY_RESOURCE_INACTIVE)

        membership_error, role, membership_state = _resolve_membership(conn, ev, principal.user_id)
        ev.membership_state = membership_state
        if membership_error is not None:
            conn.execute('ROLLBACK')
            return _deny(membership_error)
        if role not in ROLE_PERMISSIONS:
            ev.membership_state = f'unknown_role:{role}'
            conn.execute('ROLLBACK')
            return _deny(DENY_ROLE_UNKNOWN)
        if ACTION_PERMISSION[action] not in ROLE_PERMISSIONS[role]:
            conn.execute('ROLLBACK')
            return _deny(DENY_ROLE_LACKS_PERMISSION)
        grant_error, grant_state = _resolve_device_grant(conn, ev, principal.user_id)
        ev.grant_state = grant_state
        if grant_error is not None:
            conn.execute('ROLLBACK')
            return _deny(grant_error)

        if after_authorize_hook is not None:
            # Deterministic concurrency hook (used by the in-flight revocation
            # control). Runs inside the transaction, before the mutation.
            after_authorize_hook()
        value = mutation()
        conn.execute('COMMIT')
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise
    audit = ev.audit(ALLOW, outcome='allowed')
    _append_audit(conn, audit)
    return OpResult(Decision(True, ALLOW), audit, value)


def op_update(conn, *, provider, context_ref, claims, now_tick, correlation_id,
              new_value: str, after_authorize_hook=None) -> OpResult:
    """Update one in-scope disposable-fixture record (update; requires write)."""
    if not isinstance(new_value, str) or not new_value.strip() or len(new_value) > 256:
        res = evaluate_decision(conn, provider=provider, context_ref=context_ref,
                                claims=claims, action='update', now_tick=now_tick,
                                correlation_id=correlation_id)
        return OpResult(Decision(False, DENY_MALFORMED_REQUEST), res.audit)

    def mutation():
        cur = conn.execute(
            'UPDATE c02_record SET value=?, updated_tick=? WHERE record_id=? AND status=?',
            (new_value, now_tick, claims.record_id, 'active'))
        if cur.rowcount != 1:
            raise RuntimeError('record update did not affect exactly one row')
        conn.execute(
            'INSERT INTO c02_record_history (record_id, event, value, tick, actor) '
            'VALUES (?,?,?,?,?)', (claims.record_id, 'updated', new_value, now_tick,
                                   'human_fixture:authorized'))
        row = conn.execute('SELECT * FROM c02_record WHERE record_id=?',
                           (claims.record_id,)).fetchone()
        return dict(row)

    return _run_mutation(conn, action='update', provider=provider, context_ref=context_ref,
                         claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                         mutation=mutation, after_authorize_hook=after_authorize_hook)


def op_delete(conn, *, provider, context_ref, claims, now_tick, correlation_id,
              after_authorize_hook=None) -> OpResult:
    """Delete one in-scope disposable-fixture record (delete; requires admin)."""

    def mutation():
        conn.execute(
            'INSERT INTO c02_record_history (record_id, event, value, tick, actor) '
            'VALUES (?,?,?,?,?)', (claims.record_id, 'deleted', None, now_tick,
                                   'human_fixture:authorized'))
        cur = conn.execute('DELETE FROM c02_record WHERE record_id=? AND status=?',
                           (claims.record_id, 'active'))
        if cur.rowcount != 1:
            raise RuntimeError('record delete did not affect exactly one row')
        return {'record_id': claims.record_id, 'deleted': True}

    return _run_mutation(conn, action='delete', provider=provider, context_ref=context_ref,
                         claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                         mutation=mutation, after_authorize_hook=after_authorize_hook)


__all__ = [
    'AuthzResult', 'OpResult', 'evaluate_decision', 'op_list', 'op_detail',
    'op_nested_lookup', 'op_download', 'op_export', 'op_history', 'op_paginate',
    'op_update', 'op_delete',
]
