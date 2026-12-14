"""CP02 trusted server-side principal resolution seam (FIXTURE ONLY).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` — ``NOT_PRODUCTION_AUTHENTICATION``.

This module fills ONLY the missing human-auth seam that does not exist in the
accepted backend (A6-G01/G08; A6-D03/D04 owner-pending). It is deliberately
non-confusable with real authentication:

  * The only provider implemented is ``FixturePrincipalProvider``, whose
    ``provider_kind`` is ``fixture_only`` and whose
    ``is_production_authentication`` is ``False``.
  * A resolved fixture principal carries
    ``provenance='cp02_fixture_auth_session'`` and
    ``is_production_authentication=False``. No secret, password, token,
    signature or credential lifetime is issued, hashed, verified or stored.
  * Expiry uses a POSITIVE INTEGER FIXTURE TICK space (``issued_tick`` /
    ``expires_tick`` / caller-supplied ``now_tick``); it is a fixture state
    check, not a token lifetime. No wall clock is read.
  * A request for an unimplemented provider kind (e.g. an owner-approved
    trusted provider that does not exist yet) is REFUSED with
    ``DENY_PRINCIPAL_PROVIDER_UNSUPPORTED`` — the candidate cannot silently
    activate production authentication.

The seam is the same one a future approved trusted principal provider will
implement (``TrustedPrincipalProvider`` Protocol, ``cp02_interface``): replacing
the provider does not change the authorization core.

Trust assumption (documented, not a security boundary): inside one Python
process a caller can construct any object. Caller-supplied identifiers are
``RequestClaims`` (claims only). The principal is resolved here from STORED
fixture state by ``auth_session_ref``; the user_id in the returned principal
comes from the stored row, never from the request.
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth.cp02_interface import (
    DENY_ACCOUNT_INACTIVE,
    DENY_AUTHORITY_UNAVAILABLE,
    DENY_CONTEXT_EXPIRED_FIXTURE,
    DENY_CONTEXT_INACTIVE,
    DENY_CONTEXT_MALFORMED,
    DENY_CONTEXT_MISSING,
    DENY_CONTEXT_REVOKED,
    DENY_CONTEXT_UNKNOWN,
    DENY_CONTEXT_WRONG_TYPE,
    DENY_PRINCIPAL_DOMAIN_WRONG,
    DENY_PRINCIPAL_PROVIDER_UNSUPPORTED,
    DEVICE_PRINCIPAL_DOMAIN,
    HUMAN_PRINCIPAL_DOMAIN,
    PROVIDER_KIND_APPROVED_TRUSTED,
    PROVIDER_KIND_FIXTURE,
    PROVIDER_KINDS_IMPLEMENTED_IN_CP02,
    PrincipalResolutionRefused,
    ResolvedPrincipal,
)

FIXTURE_PROVIDER_KIND = PROVIDER_KIND_FIXTURE
PROVENANCE_FIXTURE = 'cp02_fixture_auth_session'

PROVENANCE_FIXTURE = 'cp02_fixture_auth_session'


class FixturePrincipalProvider:
    """Resolve a synthetic human fixture auth-session reference from stored state.

    This is a FIXTURE ONLY. It performs NO credential verification. It exists so
    the authorization core can be exercised end-to-end against a trusted,
    server-side principal that is NOT taken from the request.
    """

    provider_kind = FIXTURE_PROVIDER_KIND
    is_production_authentication = False

    def resolve(self, conn, *, context_ref, now_tick) -> ResolvedPrincipal:
        if not isinstance(context_ref, str) or not context_ref.strip():
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_MISSING, 'no auth-session reference supplied')
        if '\x00' in context_ref or len(context_ref) > 128:
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_MALFORMED, 'malformed auth-session reference')
        if type(now_tick) is not int or now_tick < 0:
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_MALFORMED, 'fixture clock tick must be a non-negative integer')
        row = conn.execute(
            'SELECT auth_session_ref, user_id, principal_domain, issued_tick, expires_tick, status '
            'FROM c02_auth_session WHERE auth_session_ref=?', (context_ref,)
        ).fetchone()
        if row is None:
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_UNKNOWN, 'unknown auth-session reference')
        ref, user_id, domain, issued_tick, expires_tick, status = (
            row['auth_session_ref'], row['user_id'], row['principal_domain'],
            row['issued_tick'], row['expires_tick'], row['status'])
        if not isinstance(ref, str) or not isinstance(user_id, str) or not user_id:
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_MALFORMED, 'malformed stored auth-session row')
        if domain == DEVICE_PRINCIPAL_DOMAIN:
            # A device-domain credential MUST NOT be accepted as a human
            # principal, even if its stored user_id names a human user.
            raise PrincipalResolutionRefused(
                DENY_PRINCIPAL_DOMAIN_WRONG,
                'device-domain auth session refused at the human principal seam')
        if domain != HUMAN_PRINCIPAL_DOMAIN:
            raise PrincipalResolutionRefused(
                DENY_PRINCIPAL_DOMAIN_WRONG, f'unexpected principal domain {domain!r}')
        if status == 'revoked':
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_REVOKED, 'auth session revoked')
        if status == 'inactive':
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_INACTIVE, 'auth session inactive')
        if status != 'active':
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_INACTIVE, f'auth session status {status!r}')
        if not (isinstance(issued_tick, int) and isinstance(expires_tick, int)
                and issued_tick <= now_tick <= expires_tick):
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_EXPIRED_FIXTURE,
                'fixture auth session is outside its fixture validity ticks')
        user = conn.execute(
            'SELECT status FROM c02_user WHERE user_id=?', (user_id,)
        ).fetchone()
        if user is None:
            raise PrincipalResolutionRefused(
                DENY_CONTEXT_UNKNOWN, 'auth session names an unknown user')
        if user['status'] != 'active':
            raise PrincipalResolutionRefused(
                DENY_ACCOUNT_INACTIVE, 'user account is not active')
        return ResolvedPrincipal(
            user_id=user_id,
            principal_domain=HUMAN_PRINCIPAL_DOMAIN,
            provenance=PROVENANCE_FIXTURE,
            auth_session_ref=ref,
            is_production_authentication=False,
        )


class UnsupportedTrustedProvider:
    """Placeholder for a future owner-approved trusted principal provider.

    Constructing it is allowed so the seam can be exercised, but ``resolve``
    always refuses: CP02 cannot activate production authentication, and no
    approved provider exists. A future checkpoint replaces this implementation
    at the SAME seam.
    """

    provider_kind = PROVIDER_KIND_APPROVED_TRUSTED
    is_production_authentication = True

    def resolve(self, conn, *, context_ref, now_tick) -> ResolvedPrincipal:
        raise PrincipalResolutionRefused(
            DENY_PRINCIPAL_PROVIDER_UNSUPPORTED,
            'approved trusted principal provider is not implemented in CP02')


def resolve_principal(conn, *, provider, context_ref, now_tick) -> ResolvedPrincipal:
    """Resolve a principal through the provided seam, refusing unknown seams."""
    if provider is None:
        raise PrincipalResolutionRefused(DENY_AUTHORITY_UNAVAILABLE, 'no principal provider configured')
    kind = getattr(provider, 'provider_kind', None)
    if kind not in PROVIDER_KINDS_IMPLEMENTED_IN_CP02:
        raise PrincipalResolutionRefused(
            DENY_PRINCIPAL_PROVIDER_UNSUPPORTED,
            f'provider kind {kind!r} is not implemented in CP02')
    if getattr(provider, 'is_production_authentication', True):
        raise PrincipalResolutionRefused(
            DENY_PRINCIPAL_PROVIDER_UNSUPPORTED,
            'production authentication provider is not authorised in CP02')
    resolved = provider.resolve(conn, context_ref=context_ref, now_tick=now_tick)
    if not isinstance(resolved, ResolvedPrincipal):
        raise PrincipalResolutionRefused(
            DENY_CONTEXT_WRONG_TYPE, 'provider returned a non-principal value')
    if resolved.principal_domain != HUMAN_PRINCIPAL_DOMAIN:
        raise PrincipalResolutionRefused(
            DENY_PRINCIPAL_DOMAIN_WRONG, 'resolved principal is not a human principal')
    if resolved.is_production_authentication:
        raise PrincipalResolutionRefused(
            DENY_PRINCIPAL_PROVIDER_UNSUPPORTED,
            'resolved principal claims production authentication in CP02')
    return resolved


__all__ = [
    'FixturePrincipalProvider', 'UnsupportedTrustedProvider', 'resolve_principal',
    'FIXTURE_PROVIDER_KIND', 'PROVENANCE_FIXTURE',
]
