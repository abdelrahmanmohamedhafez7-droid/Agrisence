"""F03 caller-authority boundary (CP01/D06), and the B06 domain-reuse adapter contract.

This module is separate from the ledger on purpose. CP01/D06 placed authentication in
G01 and authority resolution in F02-C, and required that F03 accept only an
*already-resolved scope*. Keeping the admission logic in its own module makes that
boundary visible: everything else in ``iot/f03_*`` assumes the caller was admitted, and
this is the only file that decides whether it was.

Two things live here:

  **Admission.** :func:`admit` is the single entry gate for command submission. It
  refuses anything that looks like an attempt to make F03 authenticate -- a raw
  credential, a caller-supplied tenant that was not resolved, an unvalidated resource
  key -- and it refuses a window command that did not name a window.

  **The domain-reuse boundary (B06).** :class:`DomainOperationAdapter` is the *contract*
  a future connected checkpoint must satisfy to reuse the accepted pump and vent
  services. It is a Protocol, not an implementation: CP02 does not call the real
  services, and no code in this package can, because the only concrete adapter supplied
  is :class:`FixtureOperationAdapter`.

B06's unresolved problem is stated here rather than hidden in a document. Domain-first
ordering (create operation, then record the ledger link) cannot by itself prevent a
duplicate operation after a crash between the two: the second attempt finds no ledger
row and would create a second operation. The connected adapter therefore has to provide
a durable correlation before it creates anything, and :class:`DomainOperationAdapter`
requires exactly that (``create_or_resolve`` taking the stable request identity) so that
an implementation which merely calls ``create_operation`` cannot satisfy the protocol.
"""
from __future__ import annotations

import sqlite3
from typing import Protocol

from iot.f03_contracts import (
    DUAL_WINDOW_IDS, F03ScopeError, FixtureAuthorization, FixtureOperation,
    LedgerScope, OperationIdentity, require_utc_instant,
)

#: Credential-shaped keys that must never be handed to F03. This is a refusal, not an
#: authentication scheme: F03 has no mechanism to verify a secret, so anything that
#: looks like one means the caller misunderstood the boundary.
_CREDENTIAL_SHAPED = frozenset({
    'token', 'access_token', 'bearer', 'password', 'secret', 'device_secret',
    'api_key', 'credential', 'session_token', 'authorization_header',
})

#: Fields that only G01/F02-C may resolve. A caller that supplies one of these is
#: trying to do authority resolution inside F03.
_UNRESOLVED = frozenset({
    'tenant_id_unresolved', 'raw_tenant', 'claim', 'scope_blob',
})


class AdmissionRefused(F03ScopeError):
    """The caller was not admitted to the F03 command path."""


class Admission:
    """Proof that a caller passed the boundary, plus what it was admitted for.

    A value of this type is the only thing :func:`iot.f03_ledger.submit` should be
    given -- it carries the resolved scope and the fixture authorization, so a caller
    that skipped :func:`admit` has nothing to pass. This is a convention enforced by
    typing and review, not by the interpreter; CP02 records it as such rather than
    claiming a security boundary it cannot provide inside one process.
    """
    __slots__ = ('scope', 'authorization', 'trusted_in_process', 'note')

    def __init__(self, *, scope: LedgerScope, authorization: FixtureAuthorization,
                 trusted_in_process: bool = True):
        self.scope = scope
        self.authorization = authorization
        self.trusted_in_process = trusted_in_process
        self.note = ('admitted in-process; G01 owns authentication and F02-C owns '
                     'authority resolution')


def admit(*, scope, authorization, caller_fields=None, request=None) -> Admission:
    """The single admission gate for an F03 command submission.

    ``caller_fields`` is whatever the caller thinks it is supplying. It is checked for
    credential-shaped and unresolved-authority keys so that a caller passing a token
    gets a refusal naming the boundary rather than a confusing downstream error.
    """
    if not isinstance(scope, LedgerScope):
        raise AdmissionRefused(
            'F03 requires an already-resolved LedgerScope; it does not resolve '
            'credentials or derive scope from a caller')
    if not isinstance(authorization, FixtureAuthorization):
        raise AdmissionRefused(
            'the only authorisation kind available in CP02 is an explicit '
            'simulation fixture; no connected authority type exists')
    if caller_fields:
        lowered = {str(k).strip().lower() for k in caller_fields}
        bad = lowered & _CREDENTIAL_SHAPED
        if bad:
            raise AdmissionRefused(
                'credential-shaped field(s) refused at the F03 boundary: '
                f'{sorted(bad)}; F03 does not authenticate callers (G01 does)')
        bad = lowered & _UNRESOLVED
        if bad:
            raise AdmissionRefused(
                'unresolved-authority field(s) refused: F03 accepts resolved scope '
                f'only, got {sorted(bad)}')
    if request is not None:
        _refuse_windowless_vent(request)
    return Admission(scope=scope, authorization=authorization)


def _refuse_windowless_vent(request) -> None:
    """A vent command must name ``"a"`` or ``"b"``. Never default (CP01/D02)."""
    intent = getattr(request, 'intent', None)
    resource = getattr(request, 'resource', None)
    if intent != 'window_state' or resource is None:
        return
    window = getattr(resource, 'window', 'absent')
    if window is None or window == 'legacy':
        raise AdmissionRefused(
            'a vent command must name window "a" or "b"; the window-less identity is '
            'the legacy lane and must be refused rather than defaulted')
    if window not in DUAL_WINDOW_IDS:
        raise AdmissionRefused(
            f'window must be one of {DUAL_WINDOW_IDS} for a vent command')


# --------------------------------------------------------------------------- #
# B06 -- the domain-reuse boundary
# --------------------------------------------------------------------------- #

class DomainOperationAdapter(Protocol):
    """What a future connected checkpoint must implement to reuse the domain services.

    ``create_or_resolve`` is deliberately not ``create_operation``. Reusing the
    accepted services directly would call ``VentSimulation.create_operation`` and,
    after a crash between that call and the ledger write, create a *second* operation
    on retry. To satisfy this protocol an implementation must resolve by the stable
    request identity first, which forces the durable correlation B06 requires.

    CP02 exercises this boundary only through :class:`FixtureOperationAdapter`. No
    concrete class in this package imports or calls a pump or vent service.
    """

    def create_or_resolve(self, *, request_id: str, resource_key: str,
                          intent: str, parameters: dict,
                          operation_version: int) -> OperationIdentity:
        ...

    def read_operation(self, operation_id: str) -> OperationIdentity | None:
        ...

    def describe_provenance(self) -> str:
        ...


class FixtureOperationAdapter:
    """Isolated deterministic stand-in. Not a pump, not a vent, not a domain object.

    It stores operations in a plain dict so the CP02 controls can exercise the shape of
    the boundary -- stable request identity resolving to one operation, version
    comparison -- without pretending to have created anything real.

    The ``provenance`` string is fixed and is recorded on every command, so a later
    reader of the ledger cannot mistake fixture-backed rows for connected ones.
    """

    provenance = 'fixture'

    def __init__(self):
        self._by_request: dict[str, OperationIdentity] = {}
        self._by_id: dict[str, OperationIdentity] = {}
        self._created = 0

    def create_or_resolve(self, *, request_id: str, resource_key: str, intent: str,
                          parameters: dict, operation_version: int
                          ) -> OperationIdentity:
        existing = self._by_request.get(request_id)
        if existing is not None:
            # The whole point of the interface: a retry resolves, it does not create.
            return existing
        self._created += 1
        identity = OperationIdentity(
            operation_id=f'fixop-{self._created:06d}',
            operation_version=int(operation_version))
        self._by_request[request_id] = identity
        self._by_id[identity.operation_id] = identity
        return identity

    def read_operation(self, operation_id: str) -> OperationIdentity | None:
        return self._by_id.get(operation_id)

    def describe_provenance(self) -> str:
        return ('isolated fixture; no pump or ventilation service was called and no '
                'connected domain operation exists')

    @property
    def created_count(self) -> int:
        return self._created


def fixture_operation() -> FixtureOperation:
    return FixtureOperation(operation_id='fixop-000001', operation_version=1)


#: The B06 requirements a *connected* adapter will have to satisfy, recorded as data so
#: the next checkpoint can be measured against them rather than against prose.
CONNECTED_ADAPTER_REQUIREMENTS = (
    'stable_request_identity_resolves_before_creating',
    'domain_operation_created_but_ledger_link_missing_is_detectable',
    'pre_existing_non_f03_domain_operations_are_not_adopted',
    'command_recorded_but_domain_authority_revoked_before_dispatch',
    'result_applied_to_domain_but_ledger_reconciliation_interrupted',
)
