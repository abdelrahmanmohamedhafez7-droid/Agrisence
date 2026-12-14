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

#: CP02: the environment in which a VERIFIED broker context may be converted. It is
#: distinct from ``ISOLATED_ENVIRONMENT`` on purpose. The simulation and the broker
#: contexts must never be interchangeable: a context built by the harness and one
#: attested by a real broker are different facts, and making them share a name is
#: how a test double quietly becomes production evidence.
BROKER_ENVIRONMENT = 'broker'

#: Sources this module will convert. Anything else is not a context this codebase
#: is able to validate, and pretending otherwise would be the bypass.
_ACCEPTED_SOURCES = frozenset({
    'server_owned_isolated_simulation',   # the CP01 test double
    'broker_authenticated_channel',       # CP02: only from an attested verifier
})

#: CP02: the provenance key the verifier stamps on a context IT produced. Its
#: presence is not trusted by itself -- the verifier records each issued attestation
#: and ``consume_attestation`` will redeem a given one exactly once. This is a
#: defence against the specific failure mode Central named: an in-process caller
#: constructing a context whose ``assertion_source`` merely says it was verified.
ATTESTATION_KEY = 'broker_attestation_id'

#: The verifier attestation this module is willing to honour. Set by
#: ``iot.f04_broker_verifier`` at import time. It is ``None`` until a verifier has
#: actually been installed in this process, so a context can never be accepted
#: merely because a module was importable.
_ATTESTATION_VERIFIER = None


def install_attestation_verifier(verifier) -> None:
    """Register the ONE verifier whose attestations this boundary will honour.

    Called by ``iot.f04_broker_verifier`` when its module is initialised. There is
    deliberately no way to pass a different verifier per call: two verifiers would
    mean two definitions of "authenticated", and the weaker one would be the real
    boundary.
    """
    global _ATTESTATION_VERIFIER
    if _ATTESTATION_VERIFIER is not None and _ATTESTATION_VERIFIER is not verifier:
        raise PrincipalRefused(
            'a different attestation verifier is already installed; replacing it '
            'would silently change what this process accepts as authenticated')
    _ATTESTATION_VERIFIER = verifier


def _attestation_verifier():
    return _ATTESTATION_VERIFIER


def _reset_attestation_verifier_for_tests() -> None:
    """TEST-ONLY: forget the installed verifier so each control starts clean.

    Deliberately named ``for_tests`` and deliberately underscore-private: production
    code has no legitimate reason to swap the verifier mid-process, and a public
    reset would be the seam an attacker uses to install a permissive one. The
    ``install_attestation_verifier`` guard remains the real invariant.
    """
    global _ATTESTATION_VERIFIER
    _ATTESTATION_VERIFIER = None


@dataclass(frozen=True)
class DerivedPrincipal:
    """The F02 principal plus the provenance needed to attribute a decision."""

    principal: SyntheticPrincipal
    context: AuthenticatedPrincipalContext
    verified_enrollment: object = None

    def as_evidence(self) -> dict:
        return {
            **self.context.as_evidence(),
            'converted_to_f02_principal': True,
            'network_authenticated': self.context.is_network_authenticated(),
        }


def derive_f02_principal(context: AuthenticatedPrincipalContext, *,
                         environment: str,
                         delivery=None) -> DerivedPrincipal:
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

    if context.is_network_authenticated():
        # CP02 bounded relaxation. Still refused unless every one of the following
        # is true, and each one closes a distinct way of faking it:
        #
        #   1. a verifier is installed in this process (not merely importable);
        #   2. the context carries an attestation id that verifier issued;
        #   3. the verifier has not already redeemed that attestation (one use);
        #   4. the context's environment is the BROKER environment, never 'sim'.
        #
        # Absent all four this is the CP01 refusal, unchanged: an unverifiable
        # network-authenticated claim is refused rather than trusted.
        verifier = _attestation_verifier()
        if verifier is None:
            raise PrincipalRefused(
                'a broker-authenticated principal cannot be accepted here: no '
                'attestation verifier is installed in this process, so the claim is '
                'unverifiable and is refused rather than trusted')
        attestation_id = context.provenance.get(ATTESTATION_KEY)
        if not isinstance(attestation_id, str) or not attestation_id:
            raise PrincipalRefused(
                'a broker-authenticated context carries no verifier attestation; a '
                'label is not an authentication and is refused')
        if environment != BROKER_ENVIRONMENT:
            raise PrincipalRefused(
                f'a broker-authenticated context is only admissible in the '
                f'{BROKER_ENVIRONMENT!r} environment, not {environment!r}; the '
                f'isolated simulation environment cannot accept network identity')
        if context.environment != environment:
            raise PrincipalRefused(
                f'principal environment {context.environment!r} does not match the '
                f'ingress environment {environment!r}')
        # Single-use redemption. Raises if the attestation is unknown, expired,
        # already redeemed, or bound to a different principal/environment than this
        # context claims -- the verifier owns those rules and this boundary does not
        # re-implement them.
        enrollment = verifier.consume_attestation(attestation_id, context=context,
                                                  delivery=delivery)

        principal = SyntheticPrincipal(
            environment=context.environment,
            principal_ref=context.principal_ref,
            credential_version=context.credential_version,
        )
        return DerivedPrincipal(principal=principal, context=context,
                                verified_enrollment=enrollment)

    if environment != ISOLATED_ENVIRONMENT:
        raise PrincipalRefused(
            'CP01 has no network authenticator; only the isolated simulation '
            'environment is supported. Refusing rather than inventing identity.')
    if context.environment != environment:
        raise PrincipalRefused(
            f'principal environment {context.environment!r} does not match the '
            f'ingress environment {environment!r}')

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
