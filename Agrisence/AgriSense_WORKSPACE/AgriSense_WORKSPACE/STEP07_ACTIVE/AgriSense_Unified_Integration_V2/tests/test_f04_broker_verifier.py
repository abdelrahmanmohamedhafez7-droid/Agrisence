"""F04 CP02 Stage D: the verifier is the only producer of a broker principal.

The predicate these controls establish is narrow and specific: an
``AuthenticatedPrincipalContext`` claiming a broker authenticated it is accepted
ONLY when a verifier in this process attests to it, and every way of faking that
attestation is refused.

No mock is used as a stand-in for the broker. These are verifier-unit controls; the
network-authenticated end-to-end property is proven separately against the real
broker in ``test_f04_broker_integration.py`` and is NOT claimed here.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from iot.f04_broker_verifier import (
    BrokerVerifier,
    ChallengeRefused,
    EnrollmentMapping,
    EvidenceRefused,
    TransportEvidence,
    install,
)
from iot.f04_principal import (
    ATTESTATION_KEY,
    BROKER_ENVIRONMENT,
    PrincipalRefused,
    broker_context,
    derive_f02_principal,
)
from iot.f04_transport import TransportRefused

ENV = BROKER_ENVIRONMENT


@pytest.fixture(autouse=True)
def _isolated_verifier():
    """Each control installs its own verifier; the process-level guard stays intact."""
    from iot.f04_principal import _reset_attestation_verifier_for_tests
    _reset_attestation_verifier_for_tests()
    yield
    _reset_attestation_verifier_for_tests()


class Clock:
    def __init__(self, start=None):
        self._now = start or datetime(2026, 12, 6, 0, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self._now

    @property
    def iso(self):
        return self._now.isoformat().replace('+00:00', 'Z')

    def advance(self, seconds):
        self._now += timedelta(seconds=seconds)


def _mapping(**kw):
    base = dict(tls_subject='device-one', principal_ref='principal',
                credential_version=1, environment=ENV, node_id='n', device_id='d1')
    base.update(kw)
    return EnrollmentMapping(**base)


def _verifier(clock=None, mappings=None):
    clock = clock or Clock()
    return BrokerVerifier(enrollments=mappings or [_mapping()], clock=clock), clock


def _evidence(clock, *, connection_id='conn-1', subject='device-one',
              authenticated=True, mutual=True, challenge_id=None):
    return TransportEvidence(
        broker_authenticated=authenticated, tls_peer_subject=subject,
        connection_id=connection_id, broker_instance='mosquitto-2.0.23',
        tls_protocol='TLSv1.3', tls_cipher='TLS_AES_256_GCM_SHA384',
        mutual_tls=mutual, challenge_id=challenge_id,
        decided_at_utc=clock.iso)


def _attested(verifier, clock, **kw):
    challenge = verifier.issue_challenge(connection_id=kw.get('connection_id',
                                                              'conn-1'))
    evidence = _evidence(clock, challenge_id=challenge['challenge_id'], **kw)
    return verifier.verify(evidence, nonce=challenge['nonce'],
                           presented_connection_id=evidence.connection_id)


# =========================================================================== #
# Refusals: every way of not being authenticated
# =========================================================================== #
def test_no_broker_decision_is_not_a_decision():
    """Absence of evidence must never default to trust."""
    verifier, clock = _verifier()
    challenge = verifier.issue_challenge(connection_id='c')
    with pytest.raises(EvidenceRefused) as exc:
        verifier.verify(_evidence(clock, connection_id='c', authenticated=None),
                        nonce=challenge['nonce'], presented_connection_id='c')
    assert 'absence of evidence' in str(exc.value)


def test_one_way_tls_does_not_identify_a_publisher():
    """A server proves itself to the client; it never proves the client."""
    verifier, clock = _verifier()
    challenge = verifier.issue_challenge(connection_id='c')
    with pytest.raises(EvidenceRefused) as exc:
        verifier.verify(_evidence(clock, connection_id='c', mutual=False),
                        nonce=challenge['nonce'], presented_connection_id='c')
    assert 'mutually authenticated' in str(exc.value)


def test_an_unenrolled_subject_is_refused():
    """A verified certificate subject with no server-owned mapping is not identity."""
    verifier, clock = _verifier()
    challenge = verifier.issue_challenge(connection_id='c')
    with pytest.raises(EvidenceRefused) as exc:
        verifier.verify(_evidence(clock, connection_id='c', subject='device-nine'),
                        nonce=challenge['nonce'], presented_connection_id='c')
    assert 'no server-owned enrollment' in str(exc.value)


def test_a_nonce_is_bound_to_its_connection():
    """A nonce lifted from another connection is a replay and authenticates nothing."""
    verifier, clock = _verifier()
    challenge = verifier.issue_challenge(connection_id='conn-A')
    other = _evidence(clock, connection_id='conn-B')
    with pytest.raises(ChallengeRefused):
        verifier.verify(other, nonce=challenge['nonce'],
                        presented_connection_id='conn-B')


def test_evidence_naming_a_different_connection_than_the_presenter_is_refused():
    verifier, clock = _verifier()
    challenge = verifier.issue_challenge(connection_id='conn-A')
    evidence = _evidence(clock, connection_id='conn-A')
    with pytest.raises(EvidenceRefused) as exc:
        verifier.verify(evidence, nonce=challenge['nonce'],
                        presented_connection_id='conn-OTHER')
    assert 'different connection' in str(exc.value)


def test_an_expired_challenge_cannot_be_redeemed():
    """A challenge lifetime is real; using it late is a refusal, not a warning."""
    verifier, clock = _verifier()
    challenge = verifier.issue_challenge(connection_id='c')
    clock.advance(verifier._ttl_s + 5)
    with pytest.raises(ChallengeRefused) as exc:
        verifier.verify(_evidence(clock, connection_id='c'),
                        nonce=challenge['nonce'], presented_connection_id='c')
    assert 'unknown, expired' in str(exc.value)


def test_a_stale_broker_decision_is_refused():
    """A decision that predates the challenge is not a decision about this exchange.

    A long challenge lifetime is used so the challenge is still live when the stale
    decision is presented: otherwise the test would pass because the CHALLENGE
    expired, which is a different refusal and would not prove this one.
    """
    clock = Clock()
    verifier = BrokerVerifier(enrollments=[_mapping()], clock=clock,
                              challenge_ttl_s=3600)
    challenge = verifier.issue_challenge(connection_id='c')
    clock.advance(600)
    stale = TransportEvidence(
        broker_authenticated=True, tls_peer_subject='device-one',
        connection_id='c', broker_instance='b', mutual_tls=True,
        challenge_id=challenge['challenge_id'],
        decided_at_utc=(clock() - timedelta(seconds=900)).isoformat())
    with pytest.raises(EvidenceRefused) as exc:
        verifier.verify(stale, nonce=challenge['nonce'],
                        presented_connection_id='c')
    assert 'predates the challenge' in str(exc.value)


def test_a_future_broker_decision_is_refused():
    verifier, clock = _verifier()
    challenge = verifier.issue_challenge(connection_id='c')
    future = TransportEvidence(
        broker_authenticated=True, tls_peer_subject='device-one',
        connection_id='c', broker_instance='b', mutual_tls=True,
        challenge_id=challenge['challenge_id'],
        decided_at_utc=(clock() + timedelta(seconds=600)).isoformat())
    with pytest.raises(EvidenceRefused) as exc:
        verifier.verify(future, nonce=challenge['nonce'],
                        presented_connection_id='c')
    assert 'future' in str(exc.value)


# =========================================================================== #
# Derivation: the attestation is what makes the label admissible
# =========================================================================== #
def test_a_verified_context_is_derivable():
    verifier, clock = _verifier()
    install(verifier)
    identity = _attested(verifier, clock)
    derived = derive_f02_principal(identity.context, environment=ENV)
    assert derived.principal.principal_ref == 'principal'
    assert derived.context.is_network_authenticated() is True
    assert derived.as_evidence()['network_authenticated'] is True


def test_the_same_attestation_cannot_be_used_twice():
    """Single use: replaying a context is refused, which a label alone cannot give."""
    verifier, clock = _verifier()
    install(verifier)
    identity = _attested(verifier, clock)
    derive_f02_principal(identity.context, environment=ENV)
    with pytest.raises(TransportRefused) as exc:
        derive_f02_principal(identity.context, environment=ENV)
    assert 'already been redeemed' in str(exc.value)


def test_a_self_declared_label_without_an_attestation_is_refused():
    """The CP01 refusal is preserved for anything that merely says it was verified."""
    verifier, clock = _verifier()
    install(verifier)
    forged = broker_context(principal_ref='principal', credential_version=1,
                            environment=ENV,
                            provenance={'tls_peer_subject': 'device-one'})
    with pytest.raises(PrincipalRefused) as exc:
        derive_f02_principal(forged, environment=ENV)
    assert 'label is not an authentication' in str(exc.value)


def test_a_guessed_attestation_id_is_refused():
    """An id this verifier never issued authenticates nothing."""
    verifier, clock = _verifier()
    install(verifier)
    forged = broker_context(principal_ref='principal', credential_version=1,
                            environment=ENV,
                            provenance={ATTESTATION_KEY: 'att-deadbeef'})
    with pytest.raises(TransportRefused) as exc:
        derive_f02_principal(forged, environment=ENV)
    assert 'never issued' in str(exc.value)


def test_an_attestation_is_bound_to_its_principal_and_credential_version():
    """A valid attestation cannot be reused to authenticate a different claim."""
    verifier, clock = _verifier()
    install(verifier)
    identity = _attested(verifier, clock)
    swapped = broker_context(principal_ref='impostor', credential_version=1,
                             environment=ENV,
                             provenance={ATTESTATION_KEY: identity.attestation_id})
    with pytest.raises(TransportRefused) as exc:
        derive_f02_principal(swapped, environment=ENV)
    assert 'different principal' in str(exc.value)

    from iot.f04_principal import _reset_attestation_verifier_for_tests
    _reset_attestation_verifier_for_tests()
    verifier2, clock2 = _verifier()
    install(verifier2)
    identity2 = _attested(verifier2, clock2)
    wrong_version = broker_context(principal_ref='principal', credential_version=9,
                                   environment=ENV,
                                   provenance={ATTESTATION_KEY:
                                               identity2.attestation_id})
    with pytest.raises(TransportRefused) as exc:
        derive_f02_principal(wrong_version, environment=ENV)
    # Either mismatch is acceptable; both prove the attestation is not a bearer token.
    assert 'different' in str(exc.value)


def test_a_broker_context_is_not_admissible_in_the_simulation_environment():
    """Simulation and broker contexts are distinct; neither substitutes for the other."""
    verifier, clock = _verifier()
    install(verifier)
    identity = _attested(verifier, clock)
    with pytest.raises(PrincipalRefused) as exc:
        derive_f02_principal(identity.context, environment='sim')
    assert 'only admissible in the' in str(exc.value)


def test_an_enrollment_mapping_may_not_target_the_simulation_environment():
    """A broker mapping for 'sim' would let a simulation identity be reached by broker."""
    with pytest.raises(EvidenceRefused) as exc:
        EnrollmentMapping(tls_subject='x', principal_ref='p', credential_version=1,
                          environment='sim', node_id='n', device_id='d')
    assert 'must be for the' in str(exc.value)


def test_a_verifier_with_no_enrollments_is_a_configuration_error():
    with pytest.raises(EvidenceRefused) as exc:
        BrokerVerifier(enrollments=[], clock=Clock())
    assert 'authenticate nobody' in str(exc.value)


def test_duplicate_enrollment_for_one_subject_is_refused():
    with pytest.raises(EvidenceRefused) as exc:
        BrokerVerifier(enrollments=[_mapping(), _mapping(principal_ref='other')],
                       clock=Clock())
    assert 'duplicate enrollment' in str(exc.value)


def test_transport_revocation_is_not_an_f02_revocation():
    """Withdrawing the transport credential must not be reported as an F02 revocation."""
    verifier, clock = _verifier()
    result = verifier.revoke_transport_identity(tls_subject='device-one')
    assert result['transport_identity_revoked'] is True
    assert result['f02_enrollment_affected'] is False
    # And it really does stop new attestations.
    challenge = verifier.issue_challenge(connection_id='c')
    with pytest.raises(EvidenceRefused):
        verifier.verify(_evidence(clock, connection_id='c'),
                        nonce=challenge['nonce'], presented_connection_id='c')
