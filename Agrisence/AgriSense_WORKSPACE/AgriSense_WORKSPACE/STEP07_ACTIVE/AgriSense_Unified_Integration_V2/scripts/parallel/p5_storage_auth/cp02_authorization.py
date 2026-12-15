"""CP02 authorization + membership core — PROPOSED_BOUNDED_CANDIDATE.

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` /
``NOT_PRODUCTION_AUTHENTICATION`` / ``NOT_SHARED_API_IMPLEMENTATION``.

A reusable, namespaced candidate that composes the accepted F02/F03 primitives'
scope grammar with an isolated human principal/membership/role candidate. It is
NOT a competing production auth engine: it is lane-owned, is wired to nothing
in ``api/`` or ``services/``, and no production role policy is approved.

Core invariants (Directive 03 correction increment):
  * A trusted principal is resolved server-side through the ``provider`` seam
    (``cp02_principal``); caller-supplied identifiers are CLAIMS only.
  * Every decision re-reads authoritative stored state (tenant/farm/plot/crop/
    device ancestry, membership status/role, device grant) on the current
    connection inside the operation; there is no cached permission.
  * Effective ancestry is derived from the ACTUAL authoritative target (the
    stored record row), never from optional caller claims. A caller claim may
    narrow the requested scope or must match; omitting an optional claim never
    weakens enforcement.
  * Default deny: missing principal, unknown action, malformed claim, ambiguity,
    revoked membership/grant, missing membership/grant, inactive resource and
    unavailable authority all deny.
  * ONE truthful final decision audit per completed request. The entire
    operation (request shape, authorization, operation input) is validated
    BEFORE the final outcome is recorded; a denied operation never carries an
    ALLOW audit and the returned decision always equals the persisted audit.
  * Refused requests never mutate protected domain state.
  * Protected mutations and their mandatory success audit commit atomically in
    ONE ``BEGIN IMMEDIATE`` transaction (no committed mutation without its
    provenance audit). Historical rows carry the actual trusted synthetic actor
    and the operation correlation id.
  * Read linearization policy: a protected read runs a coherent read-snapshot
    pre-check, then a finalizing ``BEGIN IMMEDIATE`` transaction in which the
    authorization decision is re-verified against current stored state, the
    protected data is selected inside the same transaction, and the single
    final audit is appended before COMMIT. The linearization point of a read is
    the acquisition of the finalizing write lock: a revocation committed before
    it is respected (DENY, no data returned); a revocation attempted during it
    cannot commit until the operation commits (ordered after). A decision is
    never reused as a permit: every operation re-verifies from stored state.
  * Public denial is non-disclosing (one of three error strings); the internal
    diagnostic reason class lives only in the internal audit/decision record.
  * Directive 05 correction — restored-authority gate: a RESTORED subject
    carries a durable lane-local activation marker in the SQLite database
    header (``PRAGMA application_id``; see ``cp04_restore_gate``). At this
    common enforcement boundary a pending / structural-only / absent /
    ambiguous marker denies every protected operation with
    ``DENY_RESTORED_AUTHORITY_NOT_ACTIVATED`` (fail-closed; read from the
    actual subject on every decision, never cached, never settable from
    caller claims). A marker asserting verified restored-equals-current
    authority does NOT grant anything: the ordinary membership/grant/hierarchy
    pipeline still decides. Ordinary non-restored subjects (marker 0) keep
    their supported behavior unchanged.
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
    DENY_RESTORED_AUTHORITY_NOT_ACTIVATED,
    DENY_RESOURCE_INACTIVE,
    DENY_ROLE_LACKS_PERMISSION,
    DENY_ROLE_UNKNOWN,
    DENY_SCOPE_SUBSTITUTION,
    DENY_UNKNOWN_ACTION,
    DENY_UNRESOLVED_RESOURCE,
    DENY_UNSUPPORTED_ACTION,
    DISALLOWED_HUMAN_ACTIONS,
    Decision,
    HUMAN_PRINCIPAL_DOMAIN,
    PrincipalResolutionRefused,
    RequestClaims,
    ResolvedPrincipal,
    ROLE_PERMISSIONS,
    SUPPORTED_ACTIONS,
    public_denial,
)
from scripts.parallel.p5_storage_auth.cp02_principal import resolve_principal
from scripts.parallel.p5_storage_auth import cp04_restore_gate as restore_gate

_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_AUTHORITY_CLAIM_FIELDS = ('user_id', 'actor', 'role', 'permission', 'scope')
_REQUIRED_SCOPE_FIELDS = ('tenant_id', 'farm_id', 'plot_id')
_OPTIONAL_SCOPE_FIELDS = ('crop_session_id', 'device_id', 'record_id')
_PAGINATION_KEYS = frozenset({'limit', 'offset'})
#: Actions that target an actual stored record (the record row defines effective ancestry).
_RECORD_ACTIONS = frozenset({'detail', 'update', 'delete', 'download', 'history'})
#: Mutations require the record itself to be active.
_MUTATION_ACTIONS = frozenset({'update', 'delete'})
#: Historical reads may read immutable history of a record whose crop session is
#: closed (documented historical-read policy; membership must still be current).
_HISTORY_ACTIONS = frozenset({'history'})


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


def _require_clean_connection(conn) -> None:
    """Every protected operation owns its transaction; no nested ownership."""
    if conn.in_transaction:
        raise sqlite3.OperationalError('transaction ownership required')


def _validate_request(ev: _Evaluation) -> str | None:
    """Validate action/claims shape. Returns a denial class or None."""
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
    if action in _RECORD_ACTIONS and claims.record_id is None:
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


def _resolve_hierarchy(conn, claims: RequestClaims, *, action: str) -> tuple[str | None, dict]:
    """Resolve tenant -> farm -> plot -> crop/device/record ancestry from stored state.

    The EFFECTIVE ancestry of a record-targeted action is derived from the actual
    stored record row (tenant/farm/plot/crop): optional caller claims can only
    narrow or must match; omitting ``crop_session_id`` never skips the governing
    crop-session lifecycle check. ``history`` is a documented historical read: a
    CLOSED crop session remains readable for immutable history when the caller's
    membership is current (tenant/farm/plot must still be active).
    """
    historical_read = action in _HISTORY_ACTIONS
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
        if crop['status'] != 'active' and not (
                historical_read and crop['status'] == 'closed'):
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
            'SELECT record_uid, tenant_id, farm_id, plot_id, crop_session_id, status '
            'FROM c02_record WHERE record_id=?', (claims.record_id,)).fetchone()
        if record is None:
            return DENY_UNRESOLVED_RESOURCE, scope
        if (record['tenant_id'], record['farm_id'], record['plot_id']) != (
                tenant_id, farm_id, plot_id):
            return DENY_NESTED_MISMATCH, scope
        if (claims.crop_session_id is not None
                and record['crop_session_id'] != claims.crop_session_id):
            return DENY_NESTED_MISMATCH, scope
        # Effective ancestry comes from the actual stored record row.
        effective_crop = record['crop_session_id']
        if claims.crop_session_id is None:
            crop = conn.execute(
                'SELECT status FROM c02_crop_session WHERE tenant_id=? AND farm_id=? '
                'AND plot_id=? AND crop_session_id=?',
                (tenant_id, farm_id, plot_id, effective_crop)).fetchone()
            if crop is None:
                return DENY_UNRESOLVED_RESOURCE, scope
            if crop['status'] != 'active' and not (
                    historical_read and crop['status'] == 'closed'):
                return DENY_RESOURCE_INACTIVE, scope
            scope['crop_session_id'] = effective_crop
        scope['record_uid'] = record['record_uid']
        scope['record_status'] = record['status']
        scope['record_crop_session_id'] = effective_crop
    return None, scope


def _resolve_membership(conn, ev: _Evaluation, user_id: str,
                        scope: dict) -> tuple[str | None, str | None, str]:
    """Resolve the single authoritative active membership for the EFFECTIVE scope.

    Returns ``(denial_class_or_None, role_or_None, membership_state)``.
    """
    claims = ev.claims
    effective_crop = scope.get('crop_session_id')
    rows = conn.execute(
        'SELECT membership_id, role, status, crop_session_id FROM c02_membership '
        'WHERE user_id=? AND tenant_id=? AND farm_id=? AND plot_id=?',
        (user_id, claims.tenant_id, claims.farm_id, claims.plot_id)).fetchall()
    if effective_crop is not None:
        relevant = [r for r in rows
                    if r['crop_session_id'] is None or r['crop_session_id'] == effective_crop]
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


def _authorize(conn, ev: _Evaluation, *, provider, context_ref, now_tick,
               operation_check: Callable[[dict], str | None] | None = None,
               expected_record_uid: str | None = None) -> tuple[str, dict]:
    """Run the full decision pipeline WITHOUT recording any audit row.

    Returns ``(reason_class, scope)``. The pipeline validates the request shape,
    resolves the trusted principal, resolves the effective stored ancestry,
    resolves the authoritative current membership/role, checks the device grant
    and finally runs the operation-specific input check -- all before a final
    outcome may be recorded.
    """
    shape_error = _validate_request(ev)
    if shape_error is not None:
        return shape_error, {}

    # Directive 05 correction — common restored-authority gate. The marker is
    # read from the ACTUAL subject database attached to this connection on
    # every decision (no cached decision, no caller-supplied activation field).
    # A pending / structural-only / absent / ambiguous marker denies every
    # protected operation; a marker asserting restored-equals-current defers
    # to the ordinary pipeline below (the marker itself never grants).
    gate_disposition = restore_gate.marker_gate_disposition(conn)
    if gate_disposition in restore_gate.BLOCKED_DISPOSITIONS:
        return DENY_RESTORED_AUTHORITY_NOT_ACTIVATED, {}
    if gate_disposition == 'ACTIVE_EQUALS_CURRENT' and not restore_gate.freshness_verified(conn):
        return DENY_RESTORED_AUTHORITY_NOT_ACTIVATED, {}

    try:
        principal: ResolvedPrincipal = resolve_principal(
            conn, provider=provider, context_ref=context_ref, now_tick=now_tick)
    except PrincipalResolutionRefused as exc:
        return exc.reason_class, {}
    except Exception:  # fail-closed on any unexpected/unavailable authority
        return DENY_AUTHORITY_UNAVAILABLE, {}
    if not isinstance(principal, ResolvedPrincipal):
        return DENY_CONTEXT_MALFORMED, {}
    ev.actor = principal.user_id
    ev.actor_domain = principal.principal_domain
    ev.auth_session_ref = principal.auth_session_ref or ''
    ev.provenance = principal.provenance
    if principal.principal_domain != HUMAN_PRINCIPAL_DOMAIN or principal.is_production_authentication:
        return DENY_PRINCIPAL_DOMAIN_WRONG, {}

    hierarchy_error, scope = _resolve_hierarchy(conn, ev.claims, action=ev.action)
    ev.scope = scope
    ev.resolved_scope = _resolved_scope_str(scope)
    if hierarchy_error is not None:
        return hierarchy_error, scope
    if expected_record_uid is not None and scope.get('record_uid') != expected_record_uid:
        # Target replacement between the pre-check and finalization: fail closed.
        return DENY_UNRESOLVED_RESOURCE, scope
    if ev.action in _MUTATION_ACTIONS and scope.get('record_status') != 'active':
        return DENY_RESOURCE_INACTIVE, scope

    membership_error, role, membership_state = _resolve_membership(conn, ev, principal.user_id, scope)
    ev.membership_state = membership_state
    if membership_error is not None:
        return membership_error, scope

    if role not in ROLE_PERMISSIONS:
        ev.membership_state = f'unknown_role:{role}'
        return DENY_ROLE_UNKNOWN, scope
    required_permission = ACTION_PERMISSION[ev.action]
    if required_permission not in ROLE_PERMISSIONS[role]:
        return DENY_ROLE_LACKS_PERMISSION, scope

    grant_error, grant_state = _resolve_device_grant(conn, ev, principal.user_id)
    ev.grant_state = grant_state
    if grant_error is not None:
        return grant_error, scope

    if operation_check is not None:
        op_error = operation_check(scope)
        if op_error is not None:
            return op_error, scope

    return ALLOW, scope


def evaluate_decision(conn, *, provider, context_ref, claims, action, now_tick,
                      correlation_id) -> AuthzResult:
    """Pure authorization decision (no domain read/write). Records one audit row.

    The decision is re-verified under the connection's write lock and the audit
    row is appended in the same transaction as that final verification, so a
    decision is never a reusable permit and the audit always matches the
    returned decision.
    """
    _require_clean_connection(conn)
    ev = _Evaluation(action=action, claims=claims, now_tick=now_tick,
                     correlation_id=correlation_id)
    conn.execute('BEGIN')
    try:
        pre_reason, _ = _authorize(conn, ev, provider=provider, context_ref=context_ref,
                                   now_tick=now_tick)
        conn.execute('COMMIT')
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise
    if pre_reason != ALLOW:
        audit = ev.audit(pre_reason, outcome='denied')
        _append_audit(conn, audit)
        return AuthzResult(_decision(pre_reason), audit)

    ev_final = _Evaluation(action=action, claims=claims, now_tick=now_tick,
                           correlation_id=correlation_id)
    conn.execute('BEGIN IMMEDIATE')
    try:
        reason, _ = _authorize(conn, ev_final, provider=provider, context_ref=context_ref,
                               now_tick=now_tick)
        audit = ev_final.audit(reason, outcome='allowed' if reason == ALLOW else 'denied')
        _append_audit(conn, audit)
        conn.execute('COMMIT')
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise
    return AuthzResult(_decision(reason), audit)


# --------------------------------------------------------------------------- #
# Protected read operations (shared consistency boundary, one audit row)
# --------------------------------------------------------------------------- #


def _scoped_records(conn, scope: dict, *, include_archived: bool = False) -> list[dict]:
    """Read records inside the resolved scope, lifecycle-consistent.

    Only records whose ancestry is fully active (record status active unless
    include_archived, and the governing crop session active) are returned, and
    every returned row is verified against the resolved scope.
    """
    sql = ('SELECT r.record_id, r.record_uid, r.tenant_id, r.farm_id, r.plot_id, '
           'r.crop_session_id, r.kind, r.value, r.status, r.created_tick, r.updated_tick '
           'FROM c02_record r JOIN c02_crop_session cs '
           'ON cs.tenant_id=r.tenant_id AND cs.farm_id=r.farm_id '
           'AND cs.plot_id=r.plot_id AND cs.crop_session_id=r.crop_session_id '
           'WHERE r.tenant_id=? AND r.farm_id=? AND r.plot_id=? AND cs.status=?')
    params: list[Any] = [scope['tenant_id'], scope['farm_id'], scope['plot_id'], 'active']
    if scope.get('crop_session_id'):
        sql += ' AND r.crop_session_id=?'
        params.append(scope['crop_session_id'])
    if not include_archived:
        sql += " AND r.status='active'"
    sql += ' ORDER BY r.record_id'
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    for row in rows:
        if (row['tenant_id'], row['farm_id'], row['plot_id']) != (
                scope['tenant_id'], scope['farm_id'], scope['plot_id']):
            raise RuntimeError('scoped read returned an out-of-scope record')
        if scope.get('crop_session_id') and row['crop_session_id'] != scope['crop_session_id']:
            raise RuntimeError('scoped read returned an out-of-scope crop record')
    return rows


@restore_gate.protected_operation
def _run_read(conn, *, action: str, provider, context_ref, claims, now_tick,
              correlation_id, reader: Callable[[dict], Any],
              operation_check: Callable[[dict], str | None] | None = None,
              after_authorize_hook: Callable[[], None] | None = None,
              in_finalize_hook: Callable[[], None] | None = None) -> OpResult:
    """Run a protected read inside the shared consistency boundary.

    Phase A opens a coherent read snapshot, runs the whole decision pipeline and
    closes the snapshot (no audit yet). If the pre-check denies, that is the
    final decision: one denied audit row is appended and no data is read.
    Phase B opens ``BEGIN IMMEDIATE`` (the read's linearization point), re-runs
    the decision pipeline against current stored state, reads the protected data
    inside the same transaction, appends the single final audit row and commits.
    """
    _require_clean_connection(conn)
    ev = _Evaluation(action=action, claims=claims, now_tick=now_tick,
                     correlation_id=correlation_id)
    conn.execute('BEGIN')
    try:
        pre_reason, pre_scope = _authorize(conn, ev, provider=provider,
                                           context_ref=context_ref, now_tick=now_tick,
                                           operation_check=operation_check)
        conn.execute('COMMIT')
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise
    if pre_reason != ALLOW:
        audit = ev.audit(pre_reason, outcome='denied')
        _append_audit(conn, audit)
        return OpResult(_decision(pre_reason), audit)
    expected_record_uid = pre_scope.get('record_uid')
    if after_authorize_hook is not None:
        after_authorize_hook()

    ev_final = _Evaluation(action=action, claims=claims, now_tick=now_tick,
                           correlation_id=correlation_id)
    conn.execute('BEGIN IMMEDIATE')
    try:
        reason, scope = _authorize(conn, ev_final, provider=provider,
                                   context_ref=context_ref, now_tick=now_tick,
                                   operation_check=operation_check,
                                   expected_record_uid=expected_record_uid)
        if reason != ALLOW:
            audit = ev_final.audit(reason, outcome='denied')
            _append_audit(conn, audit)
            conn.execute('COMMIT')
            return OpResult(_decision(reason), audit)
        if in_finalize_hook is not None:
            in_finalize_hook()
        value = reader(scope)
        audit = ev_final.audit(ALLOW, outcome='allowed')
        _append_audit(conn, audit)
        conn.execute('COMMIT')
        return OpResult(Decision(True, ALLOW), audit, value)
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise


def op_list(conn, *, provider, context_ref, claims, now_tick, correlation_id,
            pagination=None, after_authorize_hook=None, in_finalize_hook=None) -> OpResult:
    """List in-scope records (read). Requires a plot/crop claim; never unscoped."""
    page_err, page = _validate_pagination(pagination)

    def operation_check(scope):
        return page_err

    def reader(scope):
        rows = _scoped_records(conn, scope)
        return {'records': rows, 'count': len(rows)}

    return _run_read(conn, action='list', provider=provider, context_ref=context_ref,
                     claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                     reader=reader, operation_check=operation_check,
                     after_authorize_hook=after_authorize_hook,
                     in_finalize_hook=in_finalize_hook)


def op_detail(conn, *, provider, context_ref, claims, now_tick, correlation_id,
              after_authorize_hook=None, in_finalize_hook=None) -> OpResult:
    """Read one in-scope record by its direct identifier (detail)."""

    def reader(scope):
        row = conn.execute(
            'SELECT record_id, record_uid, tenant_id, farm_id, plot_id, crop_session_id, kind, '
            'value, status, created_tick, updated_tick FROM c02_record '
            'WHERE record_id=? AND record_uid=? AND tenant_id=? AND farm_id=? AND plot_id=?',
            (claims.record_id, scope['record_uid'], scope['tenant_id'], scope['farm_id'],
             scope['plot_id'])).fetchone()
        return dict(row) if row else None

    return _run_read(conn, action='detail', provider=provider, context_ref=context_ref,
                     claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                     reader=reader, after_authorize_hook=after_authorize_hook,
                     in_finalize_hook=in_finalize_hook)


def op_nested_lookup(conn, *, provider, context_ref, claims, now_tick, correlation_id,
                     after_authorize_hook=None, in_finalize_hook=None) -> OpResult:
    """Resolve a nested crop-session or device inside the claimed ancestry."""

    def reader(scope):
        value: dict = {}
        if claims.crop_session_id is not None:
            row = conn.execute(
                'SELECT * FROM c02_crop_session WHERE tenant_id=? AND farm_id=? AND plot_id=? '
                'AND crop_session_id=?',
                (claims.tenant_id, claims.farm_id, claims.plot_id,
                 claims.crop_session_id)).fetchone()
            value['crop_session'] = dict(row) if row else None
        if claims.device_id is not None:
            row = conn.execute(
                'SELECT * FROM c02_device WHERE tenant_id=? AND farm_id=? AND plot_id=? '
                'AND device_id=?',
                (claims.tenant_id, claims.farm_id, claims.plot_id, claims.device_id)).fetchone()
            value['device'] = dict(row) if row else None
        return value

    return _run_read(conn, action='nested_lookup', provider=provider, context_ref=context_ref,
                     claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                     reader=reader, after_authorize_hook=after_authorize_hook,
                     in_finalize_hook=in_finalize_hook)


def op_download(conn, *, provider, context_ref, claims, now_tick, correlation_id,
                after_authorize_hook=None, in_finalize_hook=None) -> OpResult:
    """Download one in-scope record's content (download)."""

    def reader(scope):
        row = conn.execute(
            'SELECT record_id, value FROM c02_record WHERE record_id=? AND record_uid=? '
            'AND tenant_id=? AND farm_id=? AND plot_id=?',
            (claims.record_id, scope['record_uid'], scope['tenant_id'], scope['farm_id'],
             scope['plot_id'])).fetchone()
        content = f"record={row['record_id']}\nvalue={row['value']}\n" if row else ''
        return {'record_id': claims.record_id, 'content': content}

    return _run_read(conn, action='download', provider=provider, context_ref=context_ref,
                     claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                     reader=reader, after_authorize_hook=after_authorize_hook,
                     in_finalize_hook=in_finalize_hook)


def op_export(conn, *, provider, context_ref, claims, now_tick, correlation_id,
              after_authorize_hook=None, in_finalize_hook=None) -> OpResult:
    """Export all in-scope records as a bounded payload (export)."""

    def reader(scope):
        rows = _scoped_records(conn, scope)
        return {'export': rows, 'count': len(rows)}

    return _run_read(conn, action='export', provider=provider, context_ref=context_ref,
                     claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                     reader=reader, after_authorize_hook=after_authorize_hook,
                     in_finalize_hook=in_finalize_hook)


def op_history(conn, *, provider, context_ref, claims, now_tick, correlation_id,
               pagination=None, after_authorize_hook=None, in_finalize_hook=None) -> OpResult:
    """Read immutable history for one in-scope record, paginated (history).

    History rows are keyed by the immutable ``record_uid`` and stamped with the
    original scope at event time; a reused ``record_id`` can never expose the
    history of a previous record instance, and pagination is applied inside the
    scope-filtered query.
    """
    page_err, page = _validate_pagination(pagination)

    def operation_check(scope):
        return page_err

    def reader(scope):
        scope_params = (scope['record_uid'], scope['tenant_id'], scope['farm_id'],
                        scope['plot_id'], scope['crop_session_id'])
        base = ('FROM c02_record_history WHERE record_uid=? AND tenant_id=? AND farm_id=? '
                'AND plot_id=? AND crop_session_id=?')
        total = conn.execute('SELECT COUNT(*) ' + base, scope_params).fetchone()[0]
        rows = conn.execute(
            'SELECT history_id, record_uid, record_id, event, value, tick, actor, actor_domain, '
            'correlation_id ' + base + ' ORDER BY history_id LIMIT ? OFFSET ?',
            scope_params + (page['limit'], page['offset'])).fetchall()
        return {'items': [dict(r) for r in rows], 'total': total,
                'limit': page['limit'], 'offset': page['offset']}

    return _run_read(conn, action='history', provider=provider, context_ref=context_ref,
                     claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                     reader=reader, operation_check=operation_check,
                     after_authorize_hook=after_authorize_hook,
                     in_finalize_hook=in_finalize_hook)


def op_paginate(conn, *, provider, context_ref, claims, now_tick, correlation_id,
                pagination=None, after_authorize_hook=None, in_finalize_hook=None) -> OpResult:
    """Paginated in-scope record listing (paginate)."""
    page_err, page = _validate_pagination(pagination)

    def operation_check(scope):
        return page_err

    def reader(scope):
        rows = _scoped_records(conn, scope)
        offset, limit = page['offset'], page['limit']
        return {'items': rows[offset:offset + limit], 'total': len(rows),
                'limit': limit, 'offset': offset}

    return _run_read(conn, action='paginate', provider=provider, context_ref=context_ref,
                     claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                     reader=reader, operation_check=operation_check,
                     after_authorize_hook=after_authorize_hook,
                     in_finalize_hook=in_finalize_hook)


# --------------------------------------------------------------------------- #
# Protected mutations: decision, mutation and success audit share one txn.
# --------------------------------------------------------------------------- #


@restore_gate.protected_operation
def _run_mutation(conn, *, action: str, provider, context_ref, claims, now_tick,
                  correlation_id, mutation: Callable[[_Evaluation, dict], Any],
                  operation_check: Callable[[dict], str | None] | None = None,
                  after_authorize_hook: Callable[[], None] | None = None) -> OpResult:
    """Decision + mutation + mandatory success audit in ONE BEGIN IMMEDIATE txn.

    A malformed request shape is refused before the write lock is taken. Any
    other denial (authorization or operation input) rolls back and appends its
    one denied audit row. The success audit is appended INSIDE the transaction
    before COMMIT, so an audit-write failure rolls back the mutation too: there
    is never a committed mutation without its provenance audit.
    """
    _require_clean_connection(conn)
    ev = _Evaluation(action=action, claims=claims, now_tick=now_tick,
                     correlation_id=correlation_id)
    shape_error = _validate_request(ev)
    if shape_error is not None:
        audit = ev.audit(shape_error, outcome='denied')
        _append_audit(conn, audit)
        return OpResult(Decision(False, shape_error), audit)

    conn.execute('BEGIN IMMEDIATE')
    try:
        reason, scope = _authorize(conn, ev, provider=provider, context_ref=context_ref,
                                   now_tick=now_tick, operation_check=operation_check)
        if reason != ALLOW:
            conn.execute('ROLLBACK')
            audit = ev.audit(reason, outcome='denied')
            _append_audit(conn, audit)
            return OpResult(Decision(False, reason), audit)
        if after_authorize_hook is not None:
            # Deterministic concurrency hook (used by the in-flight revocation
            # control). Runs inside the transaction, before the mutation.
            after_authorize_hook()
        value = mutation(ev, scope)
        audit = ev.audit(ALLOW, outcome='allowed')
        _append_audit(conn, audit)
        conn.execute('COMMIT')
        return OpResult(Decision(True, ALLOW), audit, value)
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise


def _history_insert(conn, scope: dict, *, event: str, value, now_tick: int,
                    ev: _Evaluation, record_uid: str) -> None:
    conn.execute(
        'INSERT INTO c02_record_history (record_uid, record_id, tenant_id, farm_id, plot_id, '
        'crop_session_id, event, value, tick, actor, actor_domain, correlation_id) '
        'VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
        (record_uid, scope['record_id'], scope['tenant_id'], scope['farm_id'], scope['plot_id'],
         scope['crop_session_id'], event, value, now_tick, ev.actor, ev.actor_domain,
         ev.correlation_id))


def op_update(conn, *, provider, context_ref, claims, now_tick, correlation_id,
              new_value: str, after_authorize_hook=None) -> OpResult:
    """Update one in-scope disposable-fixture record (update; requires write).

    Malformed ``new_value`` is an operation-input defect validated BEFORE any
    final outcome: an authorized caller receives one DENY_MALFORMED_REQUEST
    decision with one truthful denied audit row and no state change; an
    unauthorized caller is denied by authorization first (documented ordering).
    """

    def operation_check(scope):
        if not isinstance(new_value, str) or not new_value.strip() or len(new_value) > 256:
            return DENY_MALFORMED_REQUEST
        return None

    def mutation(ev, scope):
        cur = conn.execute(
            'UPDATE c02_record SET value=?, updated_tick=? WHERE record_id=? AND record_uid=? '
            'AND tenant_id=? AND farm_id=? AND plot_id=? AND crop_session_id=? AND status=?',
            (new_value, now_tick, claims.record_id, scope['record_uid'], scope['tenant_id'],
             scope['farm_id'], scope['plot_id'], scope['crop_session_id'], 'active'))
        if cur.rowcount != 1:
            raise RuntimeError('record update did not affect exactly one row')
        _history_insert(conn, scope, event='updated', value=new_value, now_tick=now_tick,
                        ev=ev, record_uid=scope['record_uid'])
        row = conn.execute('SELECT * FROM c02_record WHERE record_uid=?',
                           (scope['record_uid'],)).fetchone()
        return dict(row)

    return _run_mutation(conn, action='update', provider=provider, context_ref=context_ref,
                         claims=claims, now_tick=now_tick, correlation_id=correlation_id,
                         mutation=mutation, operation_check=operation_check,
                         after_authorize_hook=after_authorize_hook)


def op_delete(conn, *, provider, context_ref, claims, now_tick, correlation_id,
              after_authorize_hook=None) -> OpResult:
    """Delete one in-scope disposable-fixture record (delete; requires admin)."""

    def mutation(ev, scope):
        _history_insert(conn, scope, event='deleted', value=None, now_tick=now_tick,
                        ev=ev, record_uid=scope['record_uid'])
        cur = conn.execute(
            'DELETE FROM c02_record WHERE record_id=? AND record_uid=? AND tenant_id=? '
            'AND farm_id=? AND plot_id=? AND crop_session_id=? AND status=?',
            (claims.record_id, scope['record_uid'], scope['tenant_id'], scope['farm_id'],
             scope['plot_id'], scope['crop_session_id'], 'active'))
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
