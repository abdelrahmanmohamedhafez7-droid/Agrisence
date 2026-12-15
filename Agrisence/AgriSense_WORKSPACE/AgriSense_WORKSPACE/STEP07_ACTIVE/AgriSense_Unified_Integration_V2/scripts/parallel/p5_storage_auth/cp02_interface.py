"""CP02 consumer-facing interface — PROPOSED_BOUNDED_CANDIDATE.

Classification (must never be dropped by a consumer):

  * ``PROPOSED_BOUNDED_CANDIDATE`` — a bounded, isolated candidate interface.
  * ``NOT_PRODUCTION_AUTHENTICATION`` — no password, token, session protocol,
    credential lifetime or production role policy is implemented or approved.
  * ``NOT_SHARED_API_IMPLEMENTATION`` — nothing here is wired into the shared
    ``api/`` or ``services/`` trees; it is lane-owned and importable for review.

This module is the *leaf* interface module: it imports only the standard
library. It defines the types and taxonomy shared by the CP02 principal
resolution seam (``cp02_principal``) and the CP02 authorization core
(``cp02_authorization``) so a future consumer (P6/P7/G02) or an approved
trusted principal provider can depend on a small, stable vocabulary.

Trust assumptions (same-process, documented, not a security boundary):

  * A Python dataclass constructor is NOT a security boundary. ``RequestClaims``
    can be constructed with any values; every value is validated inside the
    authorization core and is treated as a CLAIM, never as evidence.
  * The trusted principal is resolved server-side by a provider supplied by the
    embedding process. In CP02 the only provider is
    ``cp02_principal.FixturePrincipalProvider`` which resolves a pre-seeded
    fixture auth-session reference against stored fixture state. It performs no
    secret verification and must not be mistaken for real authentication.
  * ``user_id``, ``tenant_id``, ``farm_id``, ``plot_id``, ``crop_session_id``,
    ``device_id``, ``role``, ``permission``, ``actor`` and ``scope`` supplied by
    a caller are CLAIMS. Authoritative membership, role and resource ancestry
    are re-read from stored state on every decision.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

# --------------------------------------------------------------------------- #
# Classification constants
# --------------------------------------------------------------------------- #

CLASSIFICATION = 'PROPOSED_BOUNDED_CANDIDATE'
NOT_PRODUCTION_AUTHENTICATION = True
NOT_SHARED_API_IMPLEMENTATION = True
INTERFACE_VERSION = 'p5-cp02-interface/0.1.2'

#: Directive 03 correction semantics (documented policy markers).
#: A denied operation never carries an ALLOW final audit; the returned decision
#: equals the persisted audit row; request shape is validated before the
#: principal is resolved and operation input is validated after authorization
#: (unauthorized callers cannot use input validation as an oracle).
DECISION_AUDIT_POLICY = 'one_truthful_final_decision_audit_per_completed_request'
#: Protected reads: coherent read-snapshot pre-check followed by a finalizing
#: BEGIN IMMEDIATE transaction (the read linearization point) in which the
#: decision is re-verified, data selected and the audit appended before COMMIT.
READ_LINEARIZATION_POLICY = 'finalize_write_lock_read_linearization'
#: Effective ancestry comes from the actual stored record row; a CLOSED crop
#: session remains readable ONLY for the documented immutable-history read
#: (current membership still required; tenant/farm/plot must stay active).
HISTORY_CLOSED_CROP_POLICY = 'closed_crop_history_readable_current_membership'
#: Protected mutations and their mandatory success audit commit atomically in
#: one BEGIN IMMEDIATE transaction.
MUTATION_AUDIT_ATOMICITY_POLICY = 'mutation_and_success_audit_single_transaction'
#: Directive 05 correction: a RESTORED subject carries a durable lane-local
#: activation marker (see ``cp04_restore_gate``). At the common CP02
#: enforcement boundary a pending / structural-only / ambiguous marker denies
#: every protected operation (never cached, never caller-settable); a subject
#: with no marker (0) keeps ordinary non-restored CP02 behavior.
RESTORED_AUTHORITY_GATE_POLICY = 'durable_lane_local_marker_fail_closed_at_common_cp02_authorization_boundary'

#: The only principal domain accepted by the CP02 candidate. A device-domain
#: or unknown-domain principal is NOT a human principal.
HUMAN_PRINCIPAL_DOMAIN = 'human_fixture'
DEVICE_PRINCIPAL_DOMAIN = 'device_fixture'

#: Recognized provider kinds. ``fixture_only`` is the only kind implemented in
#: CP02; a future approved trusted provider would be integrated at this seam.
PROVIDER_KIND_FIXTURE = 'fixture_only'
PROVIDER_KIND_APPROVED_TRUSTED = 'approved_trusted'
PROVIDER_KINDS_IMPLEMENTED_IN_CP02 = frozenset({PROVIDER_KIND_FIXTURE})

# --------------------------------------------------------------------------- #
# Roles and action -> permission map (PROVISIONAL; not an approved policy)
# --------------------------------------------------------------------------- #

#: PROVISIONAL candidate role vocabulary aligned to the A6 isolated model
#: (owner/operator/viewer with read/write/admin). NOT an approved production
#: role policy; P2 wire roles (OWNER/MANAGER/OPERATOR/VIEWER) are not adopted.
ROLE_POLICY_CLASSIFICATION = 'PROPOSED_BOUNDED_CANDIDATE_NOT_APPROVED_PRODUCTION_POLICY'
ROLE_PERMISSIONS = {
    'owner': frozenset({'read', 'write', 'admin'}),
    'operator': frozenset({'read', 'write'}),
    'viewer': frozenset({'read'}),
}
KNOWN_PERMISSIONS = frozenset({'read', 'write', 'admin'})

#: Explicit, closed requested-action -> required-permission map.
ACTION_PERMISSION = {
    'list': 'read',
    'detail': 'read',
    'nested_lookup': 'read',
    'history': 'read',
    'paginate': 'read',
    'download': 'read',
    'export': 'read',
    'update': 'write',
    'delete': 'admin',
}

#: Actions a human principal may NOT request in this candidate: device
#: authority stays with F02/F03 device principals and command admission.
DISALLOWED_HUMAN_ACTIONS = frozenset({
    'device_command', 'device_operation', 'device_authority', 'pump_run', 'window_state',
})

#: Requested actions are one of the closed map keys.
SUPPORTED_ACTIONS = frozenset(ACTION_PERMISSION)

# --------------------------------------------------------------------------- #
# Denial taxonomy: internal diagnostic reason class -> non-disclosing public
# --------------------------------------------------------------------------- #

PUBLIC_UNAUTHENTICATED = 'unauthenticated'
PUBLIC_FORBIDDEN = 'forbidden'
PUBLIC_INVALID_REQUEST = 'invalid_request'

#: Internal reason classes (stable strings). These are recorded in the internal
#: audit/diagnostic channel ONLY; the public denial never carries them.
DENY_CONTEXT_MISSING = 'DENY_CONTEXT_MISSING'
DENY_CONTEXT_UNKNOWN = 'DENY_CONTEXT_UNKNOWN'
DENY_CONTEXT_WRONG_TYPE = 'DENY_CONTEXT_WRONG_TYPE'
DENY_CONTEXT_MALFORMED = 'DENY_CONTEXT_MALFORMED'
DENY_CONTEXT_EXPIRED_FIXTURE = 'DENY_CONTEXT_EXPIRED_FIXTURE'
DENY_CONTEXT_REVOKED = 'DENY_CONTEXT_REVOKED'
DENY_CONTEXT_INACTIVE = 'DENY_CONTEXT_INACTIVE'
DENY_PRINCIPAL_DOMAIN_WRONG = 'DENY_PRINCIPAL_DOMAIN_WRONG'
DENY_ACCOUNT_INACTIVE = 'DENY_ACCOUNT_INACTIVE'
DENY_PRINCIPAL_PROVIDER_UNSUPPORTED = 'DENY_PRINCIPAL_PROVIDER_UNSUPPORTED'
DENY_AUTHORITY_UNAVAILABLE = 'DENY_AUTHORITY_UNAVAILABLE'
DENY_UNKNOWN_ACTION = 'DENY_UNKNOWN_ACTION'
DENY_UNSUPPORTED_ACTION = 'DENY_UNSUPPORTED_ACTION'
DENY_UNKNOWN_PERMISSION = 'DENY_UNKNOWN_PERMISSION'
DENY_MALFORMED_REQUEST = 'DENY_MALFORMED_REQUEST'
DENY_MALFORMED_CLAIM = 'DENY_MALFORMED_CLAIM'
DENY_REQUEST_AUTHORITY_FIELD = 'DENY_REQUEST_AUTHORITY_FIELD'
DENY_FORGED_ACTOR = 'DENY_FORGED_ACTOR'
DENY_AMBIGUOUS_SCOPE = 'DENY_AMBIGUOUS_SCOPE'
DENY_UNRESOLVED_RESOURCE = 'DENY_UNRESOLVED_RESOURCE'
DENY_RESOURCE_INACTIVE = 'DENY_RESOURCE_INACTIVE'
DENY_SCOPE_SUBSTITUTION = 'DENY_SCOPE_SUBSTITUTION'
DENY_NESTED_MISMATCH = 'DENY_NESTED_MISMATCH'
DENY_MEMBERSHIP_ABSENT = 'DENY_MEMBERSHIP_ABSENT'
DENY_MEMBERSHIP_REVOKED = 'DENY_MEMBERSHIP_REVOKED'
DENY_MEMBERSHIP_INACTIVE = 'DENY_MEMBERSHIP_INACTIVE'
DENY_ROLE_UNKNOWN = 'DENY_ROLE_UNKNOWN'
DENY_ROLE_LACKS_PERMISSION = 'DENY_ROLE_LACKS_PERMISSION'
DENY_DEVICE_GRANT_ABSENT = 'DENY_DEVICE_GRANT_ABSENT'
DENY_DEVICE_GRANT_REVOKED = 'DENY_DEVICE_GRANT_REVOKED'
DENY_PAGINATION_SCOPE = 'DENY_PAGINATION_SCOPE'
DENY_RESTORED_AUTHORITY_NOT_ACTIVATED = 'DENY_RESTORED_AUTHORITY_NOT_ACTIVATED'
ALLOW = 'ALLOW'

DENIAL_TAXONOMY = {
    DENY_CONTEXT_MISSING: PUBLIC_UNAUTHENTICATED,
    DENY_CONTEXT_UNKNOWN: PUBLIC_UNAUTHENTICATED,
    DENY_CONTEXT_WRONG_TYPE: PUBLIC_UNAUTHENTICATED,
    DENY_CONTEXT_MALFORMED: PUBLIC_UNAUTHENTICATED,
    DENY_CONTEXT_EXPIRED_FIXTURE: PUBLIC_UNAUTHENTICATED,
    DENY_CONTEXT_REVOKED: PUBLIC_UNAUTHENTICATED,
    DENY_CONTEXT_INACTIVE: PUBLIC_UNAUTHENTICATED,
    DENY_PRINCIPAL_DOMAIN_WRONG: PUBLIC_UNAUTHENTICATED,
    DENY_ACCOUNT_INACTIVE: PUBLIC_UNAUTHENTICATED,
    DENY_PRINCIPAL_PROVIDER_UNSUPPORTED: PUBLIC_UNAUTHENTICATED,
    DENY_AUTHORITY_UNAVAILABLE: PUBLIC_UNAUTHENTICATED,
    DENY_UNKNOWN_ACTION: PUBLIC_INVALID_REQUEST,
    DENY_UNSUPPORTED_ACTION: PUBLIC_INVALID_REQUEST,
    DENY_UNKNOWN_PERMISSION: PUBLIC_INVALID_REQUEST,
    DENY_MALFORMED_REQUEST: PUBLIC_INVALID_REQUEST,
    DENY_MALFORMED_CLAIM: PUBLIC_INVALID_REQUEST,
    DENY_AMBIGUOUS_SCOPE: PUBLIC_INVALID_REQUEST,
    DENY_REQUEST_AUTHORITY_FIELD: PUBLIC_FORBIDDEN,
    DENY_FORGED_ACTOR: PUBLIC_FORBIDDEN,
    DENY_UNRESOLVED_RESOURCE: PUBLIC_FORBIDDEN,
    DENY_RESOURCE_INACTIVE: PUBLIC_FORBIDDEN,
    DENY_SCOPE_SUBSTITUTION: PUBLIC_FORBIDDEN,
    DENY_NESTED_MISMATCH: PUBLIC_FORBIDDEN,
    DENY_MEMBERSHIP_ABSENT: PUBLIC_FORBIDDEN,
    DENY_MEMBERSHIP_REVOKED: PUBLIC_FORBIDDEN,
    DENY_MEMBERSHIP_INACTIVE: PUBLIC_FORBIDDEN,
    DENY_ROLE_UNKNOWN: PUBLIC_FORBIDDEN,
    DENY_ROLE_LACKS_PERMISSION: PUBLIC_FORBIDDEN,
    DENY_DEVICE_GRANT_ABSENT: PUBLIC_FORBIDDEN,
    DENY_DEVICE_GRANT_REVOKED: PUBLIC_FORBIDDEN,
    DENY_PAGINATION_SCOPE: PUBLIC_FORBIDDEN,
    DENY_RESTORED_AUTHORITY_NOT_ACTIVATED: PUBLIC_FORBIDDEN,
    ALLOW: 'allowed',
}


def public_denial(reason_class: str) -> dict:
    """Non-disclosing public denial payload for an internal reason class.

    The payload never names the resource, tenant, membership or rule; a
    cross-tenant object that exists and a nonexistent object produce the same
    bytes for every resource-scope denial.
    """
    public = DENIAL_TAXONOMY.get(reason_class, PUBLIC_FORBIDDEN)
    return {'allowed': False, 'error': public}


# --------------------------------------------------------------------------- #
# Principal, claims, decision and audit types
# --------------------------------------------------------------------------- #


class PrincipalResolutionRefused(Exception):
    """Typed refusal raised by a trusted principal provider.

    ``reason_class`` is one of the stable DENY_CONTEXT_* / DENY_PRINCIPAL_* /
    DENY_ACCOUNT_* codes. ``detail`` is an internal diagnostic that must never
    be shown to the caller.
    """

    def __init__(self, reason_class: str, detail: str = ''):
        if reason_class not in DENIAL_TAXONOMY:
            reason_class = DENY_AUTHORITY_UNAVAILABLE
        super().__init__(reason_class)
        self.reason_class = reason_class
        self.detail = detail


@dataclass(frozen=True)
class ResolvedPrincipal:
    """A server-side resolved principal with explicit provenance.

    A value of this type is produced ONLY by a trusted principal provider. It
    is not constructible from caller claims by the authorization core.
    """
    user_id: str
    principal_domain: str
    provenance: str
    auth_session_ref: str | None
    is_production_authentication: bool = False


@runtime_checkable
class TrustedPrincipalProvider(Protocol):
    """The seam an approved trusted principal provider implements later.

    CP02 ships only the fixture implementation. When an owner-approved human
    authentication strategy (A6-D03/D04) exists, its provider implements this
    same Protocol and is injected at the same seam; the authorization core does
    not change.
    """
    provider_kind: str
    is_production_authentication: bool

    def resolve(self, conn, *, context_ref, now_tick) -> ResolvedPrincipal:
        ...


@dataclass(frozen=True)
class ScopeIds:
    """Concrete scope identity (tenant/farm/plot + optional nested entity)."""
    tenant_id: str
    farm_id: str
    plot_id: str
    crop_session_id: str | None = None
    device_id: str | None = None

    def canonical(self) -> str:
        base = f'{self.tenant_id}/{self.farm_id}/{self.plot_id}'
        if self.crop_session_id:
            base += f'/crop:{self.crop_session_id}'
        if self.device_id:
            base += f'/device:{self.device_id}'
        return base


@dataclass(frozen=True)
class RequestClaims:
    """Caller-supplied identifiers and authority-ish fields. CLAIMS ONLY.

    Every field is validated inside the authorization core. ``role``,
    ``permission`` and ``actor`` are deliberately modelled so the core can
    REFUSE them: a request field must never grant authority.
    """
    tenant_id: Any = None
    farm_id: Any = None
    plot_id: Any = None
    crop_session_id: Any = None
    device_id: Any = None
    record_id: Any = None
    user_id: Any = None
    actor: Any = None
    role: Any = None
    permission: Any = None
    scope: Any = None


@dataclass(frozen=True)
class Decision:
    """Authorization decision: internal diagnostic class + public view."""
    allowed: bool
    reason_class: str

    @property
    def public_reason(self) -> str:
        return DENIAL_TAXONOMY.get(self.reason_class, PUBLIC_FORBIDDEN)

    def public_view(self) -> dict:
        if self.allowed:
            return {'allowed': True}
        return public_denial(self.reason_class)


@dataclass(frozen=True)
class AuditContext:
    """Immutable authorization audit record (one per decision).

    Internal diagnostic fields (``reason_class``, ``requested_scope``,
    ``resolved_scope``, membership/grant state) stay in the internal audit
    channel; the public denial is a separate, non-disclosing payload.
    """
    audit_id: str
    clock_source: str
    clock_value: str
    correlation_id: str
    actor: str
    actor_domain: str
    requested_scope: str
    resolved_scope: str
    action: str
    outcome: str
    reason_class: str
    public_reason: str
    membership_state: str
    grant_state: str
    auth_session_ref: str
    principal_provenance: str
    extra: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Fixture-only examples (documentation, no state, never production)
# --------------------------------------------------------------------------- #

EXAMPLES = {
    'classification': {
        'classification': CLASSIFICATION,
        'not_production_authentication': NOT_PRODUCTION_AUTHENTICATION,
        'not_shared_api_implementation': NOT_SHARED_API_IMPLEMENTATION,
        'interface_version': INTERFACE_VERSION,
    },
    'fixture_only_usage': (
        "provider = FixturePrincipalProvider()  # fixture seam only\n"
        "result = op_detail(conn, provider=provider, context_ref='p5-fsess-a-alice',\n"
        "                   claims=RequestClaims(tenant_id='p5-ta', farm_id='farm-1',\n"
        "                                        plot_id='plot-1', crop_session_id='crop-1',\n"
        "                                        record_id='rec-1'),\n"
        "                   now_tick=50, correlation_id='corr-1')\n"
        "# result.decision.allowed -> bool; result.decision.public_view() is non-disclosing;\n"
        "# internal reason_class is available only in result.audit / result.decision.reason_class."
    ),
}

__all__ = [name for name in dir() if not name.startswith('_')]
