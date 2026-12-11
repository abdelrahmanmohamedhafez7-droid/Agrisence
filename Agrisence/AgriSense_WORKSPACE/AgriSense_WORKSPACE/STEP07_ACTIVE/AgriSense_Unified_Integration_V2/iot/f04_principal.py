"""F04 principal derivation: turning a transport claim into an F02 principal.

THE ONE RULE
------------
A principal is never read from the message. The transport owner establishes *who
published this* on its authenticated channel and hands it over as an
``AuthenticatedPrincipalContext``. This module's only job is to convert that
context into the exact F02 type the managed ingress boundary accepts
(``SyntheticPrincipal``), and to refuse to do so outside the isolated simulation
context.

WHY THIS IS NOT AN AUTHORIZATION MODULE
---------------------------------------
It contains no authority lookup and no scope resolution. It cannot say "yes". It
produces a *candidate identity*; the durable F02 authority decides inside
``iot.f02_ingest._consume``'s transaction, exactly as it does for every other
submission. Adding a second authorization query here would create the parallel
authority path Central explicitly prohibited.

WHAT A PRINCIPAL DOES NOT GRANT
-------------------------------
A ``SyntheticPrincipal`` that names an enrolled device with an active credential
still gets refused for a stale binding revision, an inactive session, a revoked
credential, a foreign tenant or an ungranted channel — because every one of those
dimensions is re-read inside the ingress transaction against durable state, not
against anything this module returned.
"""
from __future__ import annotations

from dataclasses import dataclass

from iot.f02_sessions import SyntheticPrincipal
from iot.f04_transport import AuthenticatedPrincipalContext, TransportRefused


class PrincipalRefused(TransportRefused):
    """The transport's principal claim cannot be expressed as an F02 principal."""


#: The only environment in which the isolated transport double exists. Named
#: explicitly so a production environment cannot be selected by a caller.
ISOLATED_ENVIRONMENT = 'sim'

#: Sources this module will convert. Anything else is not a context this codebase
#: is able to validate, and pretending otherwise would be the bypass.
_ACCEPTED_SOURCES = frozenset({
    'server_owned_isolated_simulation',   # the CP01 test double
    'broker_authenticated_channel',       # a future independently-verified adapter
})


@dataclass(frozen=True)
class DerivedPrincipal:
    """The F02 principal plus the provenance needed to attribute a decision."""

    principal: SyntheticPrincipal
    context: AuthenticatedPrincipalContext

    def as_evidence(self) -> dict:
        return {
            **self.context.as_evidence(),
            'converted_to_f02_principal': True,
            'network_authenticated': self.context.is_network_authenticated(),
        }


def derive_f02_principal(context: AuthenticatedPrincipalContext, *,
                         environment: str) -> DerivedPrincipal:
    """Convert a trusted transport context into the exact F02 principal type.

    Refusals, each for its own reason:

    * a context whose source this codebase cannot validate;
    * a context whose environment is not the environment the ingress is running in
      (the ingress re-checks this too — that is deliberate duplication of a cheap
      invariant at a trust boundary, not a second authority);
    * a non-simulation environment, because CP01 ships no network authenticator
      and the only context it can produce is the isolated double.
    """
    if not isinstance(context, AuthenticatedPrincipalContext):
        raise PrincipalRefused(
            'principal derivation requires an AuthenticatedPrincipalContext; a bare '
            'string, a dataclass duck-type or a payload field is not one')
    if context.assertion_source not in _ACCEPTED_SOURCES:
        raise PrincipalRefused(
            f'assertion source {context.assertion_source!r} is not one this boundary '
            f'can validate')
    if environment != ISOLATED_ENVIRONMENT:
        raise PrincipalRefused(
            'CP01 has no network authenticator; only the isolated simulation '
            'environment is supported. Refusing rather than inventing identity.')
    if context.environment != environment:
        raise PrincipalRefused(
            f'principal environment {context.environment!r} does not match the '
            f'ingress environment {environment!r}')
    # A context that *claims* a broker authenticated it cannot be accepted in CP01,
    # because CP01 ships no broker and therefore no code that could have verified
    # such a claim. Accepting the label would be trusting an assertion rather than
    # a mechanism: any in-process caller could construct it. The type exists for
    # CP02, where a real adapter will produce it and a real verifier will check it.
    if context.is_network_authenticated():
        raise PrincipalRefused(
            'a broker-authenticated principal cannot be accepted in CP01: no '
            'verified broker adapter exists, so the claim is unverifiable and is '
            'refused rather than trusted')

    principal = SyntheticPrincipal(
        environment=context.environment,
        principal_ref=context.principal_ref,
        credential_version=context.credential_version,
    )
    return DerivedPrincipal(principal=principal, context=context)


# --------------------------------------------------------------------------- #
# The server-owned context factory (harness-side only)
# --------------------------------------------------------------------------- #
def simulated_context(*, principal_ref: str, credential_version: int,
                      environment: str = ISOLATED_ENVIRONMENT) -> AuthenticatedPrincipalContext:
    """Build a principal context that is explicitly *not* network-authenticated.

    Every value here is supplied by the harness from server-owned fixture state.
    The result reports ``is_network_authenticated() == False``, so no downstream
    evidence can present it as broker delivery.
    """
    return AuthenticatedPrincipalContext(
        principal_ref=principal_ref,
        credential_version=credential_version,
        environment=environment,
        assertion_source='server_owned_isolated_simulation',
        provenance={'constructed_by': 'iot.f04_principal.simulated_context',
                    'network': False},
    )


def broker_context(*, principal_ref: str, credential_version: int, environment: str,
                   provenance: dict) -> AuthenticatedPrincipalContext:
    """Build a context marked as broker-authenticated.

    There is no transport in CP01 that produces this. It exists so the *type* is
    complete for CP02, and so that a test can prove the gateway still refuses to
    accept a network-sourced principal in the simulation environment rather than
    silently trusting the label.
    """
    return AuthenticatedPrincipalContext(
        principal_ref=principal_ref,
        credential_version=credential_version,
        environment=environment,
        assertion_source='broker_authenticated_channel',
        provenance=provenance,
    )
