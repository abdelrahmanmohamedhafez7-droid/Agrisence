"""F04 broker principal verifier: the only producer of an attested context.

THE RULE THIS MODULE ENFORCES
-----------------------------
An ``AuthenticatedPrincipalContext`` with ``assertion_source=
'broker_authenticated_channel'`` is a *claim*. Anyone in this process can construct
one. CP01 refused every such claim, correctly, because CP01 shipped no mechanism
that could have established it.

CP02 ships the mechanism. This module is it, and it is the only thing in the
codebase allowed to produce such a context. It does not accept a device's word for
anything:

    what the verifier uses                        what it refuses to use
    ------------------------------------------    ----------------------------------
    the broker's own authentication decision      any MQTT payload field
    the TLS peer subject, from the connection     the MQTT topic string
    the client certificate the broker verified    a client-chosen client id
    a server-issued, single-use nonce             user properties
    the server-owned enrollment mapping           a credential version the caller picks
    the connection's transport/session identity   a subscriber's own TLS identity

WHY A NONCE IS NOT ENOUGH BY ITSELF
-----------------------------------
Central was explicit: "a nonce alone does not authenticate". A nonce only proves
that *something* holding it spoke. It becomes authentication only when it is bound
to a broker-verified subject and exchanged over the authenticated connection it
names. So the challenge is issued to a specific connection, the redemption must
arrive *on that same connection* with the broker's own decision attached, and a
nonce presented on a different connection is a replay and is refused.

FRESHNESS, LIFETIME, OWNERSHIP
------------------------------
* A challenge is owned by the connection that requested it (``connection_id``).
* It has a bounded lifetime; using it after expiry is a refusal, not a warning.
* It is redeemable exactly once. A second redemption is a replay, refused.
* Pending challenges are forgotten on expiry, so the store cannot grow without
  bound and an old identifier cannot be resurrected.

WHAT THIS MODULE DOES NOT ESTABLISH
-----------------------------------
* It does not decide F02 authority. A verified principal is a *candidate*; the
  durable F02 boundary decides enrollment, revocation and scope afterwards, exactly
  as it does for simulated identity.
* It does not make a transport credential into an F02 enrollment. After handoff the
  principal goes through the real F02 managed ingress, and the transport credential
  never overrides F02's enrollment, revocation or scope.
* It does not authenticate a publisher from a subscriber's TLS identity. Those are
  different connections to the broker and this module never conflates them.
"""
from __future__ import annotations

import hashlib
import secrets
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from iot.f04_principal import (
    BROKER_ENVIRONMENT,
    ATTESTATION_KEY,
    install_attestation_verifier,
)
from iot.f04_transport import AuthenticatedPrincipalContext, TransportRefused

__all__ = [
    'Attestation',
    'BrokerVerifier',
    'BrokerVerifierError',
    'ChallengeRefused',
    'EnrollmentMapping',
    'EvidenceRefused',
    'TransportEvidence',
    'VerifiedIdentity',
    'VERIFIER_NAME',
]

VERIFIER_NAME = 'f04_broker_verifier/1'

#: Default challenge lifetime. Short because a challenge is exchanged within one
#: connection round-trip; long enough that a slow but legitimate handshake is not
#: spuriously refused.
DEFAULT_CHALLENGE_TTL_S = 30


class BrokerVerifierError(TransportRefused):
    """Base class for verifier refusals.

    Derives from ``TransportRefused`` deliberately: a verifier refusal is a refusal
    at the *transport* boundary, before any authority is consulted, and the gateway
    already maps that class onto ``principal_not_derivable``. Making it a sibling
    exception would have meant a forged or stale attestation crashed the gateway
    instead of being refused by it -- a fail-open in the error path, which is the
    kind of defect that only shows up when the attack is already happening.
    """


class ChallengeRefused(BrokerVerifierError):
    """A challenge was unknown, expired, already redeemed, or on another link."""


class EvidenceRefused(BrokerVerifierError):
    """Transport evidence was fabricated, incomplete, stale or inconsistent."""


@dataclass(frozen=True)
class TransportEvidence:
    """What the adapter observed at the broker boundary, before any interpretation.

    Every field is either produced by the broker or by the TLS layer underneath it.
    Nothing here may be populated from a payload, a topic, a user property or a
    client-supplied string -- and ``describe_sources`` exists so a control can prove
    which fields came from where rather than asserting it in prose.
    """

    #: The broker's own decision as reported by its authentication plugin/hook.
    #: ``None`` means the plugin reported nothing, which is NOT "authenticated".
    broker_authenticated: bool | None
    #: The subject the broker verified from the client certificate (or None when the
    #: connection was not mutually authenticated).
    tls_peer_subject: str | None
    #: The connection this evidence describes. A challenge is bound to one of these.
    connection_id: str
    #: Identifies the broker process/instance that made the decision.
    broker_instance: str
    #: The negotiated TLS protocol version and cipher, for evidence.
    tls_protocol: str | None = None
    tls_cipher: str | None = None
    #: The challenge this evidence redeems, if any.
    challenge_id: str | None = None
    #: When the broker made the decision.
    decided_at_utc: str | None = None
    #: Whether the broker reports this connection as mutually authenticated.
    mutual_tls: bool = False

    def describe_sources(self) -> dict:
        return {
            'broker_authenticated': 'broker_auth_decision',
            'tls_peer_subject': 'tls_peer_certificate',
            'connection_id': 'transport_connection',
            'broker_instance': 'broker_process_identity',
            'tls_protocol': 'tls_negotiation',
            'tls_cipher': 'tls_negotiation',
            'challenge_id': 'verifier_issued_challenge',
            'decided_at_utc': 'broker_auth_decision',
            'mutual_tls': 'tls_negotiation',
        }


@dataclass(frozen=True)
class EnrollmentMapping:
    """Server-owned mapping from a broker-verified subject to an F02 principal.

    Deliberately a mapping rather than a derivation: the caller never chooses which
    credential version is used, and a subject that is not mapped is refused rather
    than guessed at.
    """

    tls_subject: str
    principal_ref: str
    credential_version: int
    environment: str
    #: The device/node this subject is enrolled for. Used for evidence and to let a
    #: later F02 lookup use the claimed node; it does NOT grant authority.
    node_id: str
    device_id: str
    # Explicit server-owned correspondence for outbound publication; legacy
    # receipt-only enrollments intentionally leave this unset.
    credential_id: str | None = None
    # Optional server-provisioned simulation measurement source, not wire input.
    synthetic_measurement_source: object | None = None

    def __post_init__(self):
        if not self.tls_subject:
            raise EvidenceRefused('an enrollment mapping requires a TLS subject')
        if type(self.credential_version) is not int or self.credential_version < 1:
            raise EvidenceRefused('credential_version must be a positive integer')
        if self.environment != BROKER_ENVIRONMENT:
            raise EvidenceRefused(
                f'a broker enrollment mapping must be for the {BROKER_ENVIRONMENT!r} '
                f'environment; a mapping for {self.environment!r} would let a '
                f'simulation identity be reached over a broker')


@dataclass(frozen=True)
class VerifiedIdentity:
    """The verifier's conclusion: who the broker says this connection is."""

    context: AuthenticatedPrincipalContext
    attestation_id: str
    mapping: EnrollmentMapping
    evidence: dict = field(default_factory=dict)

    def as_evidence(self) -> dict:
        return {
            'attestation_id': self.attestation_id,
            'tls_subject': self.mapping.tls_subject,
            'principal_ref': self.mapping.principal_ref,
            'node_id': self.mapping.node_id,
            'device_id': self.mapping.device_id,
            'broker_authenticated': self.evidence.get('broker_authenticated'),
            'tls_protocol': self.evidence.get('tls_protocol'),
            'mutual_tls': self.evidence.get('mutual_tls'),
            'network_authenticated': self.context.is_network_authenticated(),
        }


@dataclass
class Attestation:
    """One issued attestation, redeemable exactly once."""

    attestation_id: str
    principal_ref: str
    credential_version: int
    environment: str
    connection_id: str
    challenge_id: str
    issued_at_utc: str
    expires_at_utc: str
    redeemed: bool = False
    # Message binding (CP03 A3). Recorded at issue time and ENFORCED at redemption.
    # Before this, the payload digest lived only in ``evidence``, which nothing on the
    # consuming path could enforce -- so a valid attestation for one message could
    # authorize different bytes or a different topic. Empty for the TLS path, which
    # binds through its nonce instead and never carried a payload digest.
    payload_sha256: str = ''
    source_topic: str = ''
    broker_publisher: str = ''
    enrollment: EnrollmentMapping | None = None


@dataclass
class _Challenge:
    challenge_id: str
    connection_id: str
    nonce: str
    issued_at_utc: str
    expires_at_utc: str


class BrokerVerifier:
    """Issues challenges, verifies evidence, and produces attested contexts.

    The verifier is constructed with (a) the set of enrolled subjects and (b) a
    clock. Both are server-owned. There is no path by which a device, a payload or
    a caller supplies either.
    """

    def __init__(self, *, enrollments, clock, challenge_ttl_s: int = DEFAULT_CHALLENGE_TTL_S):
        if not enrollments:
            raise EvidenceRefused(
                'a verifier with no enrolled subjects would authenticate nobody; '
                'constructing one is a configuration error, not a valid state')
        if type(challenge_ttl_s) is not int or challenge_ttl_s < 1:
            raise EvidenceRefused('challenge_ttl_s must be a positive integer')
        self._mappings: dict[str, EnrollmentMapping] = {}
        for mapping in enrollments:
            if not isinstance(mapping, EnrollmentMapping):
                raise EvidenceRefused(
                    'enrollments must be EnrollmentMapping instances; a bare string '
                    'is not an enrollment')
            if mapping.tls_subject in self._mappings:
                raise EvidenceRefused(
                    f'duplicate enrollment for TLS subject {mapping.tls_subject!r}; '
                    f'one subject must not map to two principals')
            self._mappings[mapping.tls_subject] = mapping
        self._clock = clock
        self._ttl_s = challenge_ttl_s
        self._guard = threading.Lock()
        self._challenges: dict[str, _Challenge] = {}
        self._attestations: dict[str, Attestation] = {}
        self._redeemed: set[str] = set()
        self._counters = {'challenges_issued': 0, 'attestations_issued': 0,
                          'attestations_redeemed': 0, 'refusals': 0}

    # -- CP02-R2: broker-origin forwarding ---------------------------------- #
    def publisher_decision_for(self, *, publisher: str, source_topic: str,
                              retain, received_at_utc: str) -> dict:
        """Record a publisher the BROKER named, and decide whether to trust it.

        This is the receiving half of the trusted-forwarding hop. The publisher
        string did not come from the payload, the topic or a client id: the broker
        plugin read it from ``mosquitto_client_username()`` of the authenticated
        PUBLISHING connection. What this method adds is the server-owned half --
        whether that publisher is enrolled here, and what principal it maps to.

        Refusing an unenrolled publisher is the whole point: the broker can tell us
        *who* connected, but only this server-side map can say what that identity is
        allowed to be.
        """
        mapping = self._mappings.get(publisher)
        if mapping is None:
            with self._guard:
                self._counters['refusals'] += 1
            raise EvidenceRefused(
                f'the broker authenticated a publisher {publisher!r} that has no '
                f'server-side enrollment; a broker-authenticated stranger is still '
                f'a stranger')
        if retain:
            with self._guard:
                self._counters['refusals'] += 1
            raise EvidenceRefused(
                f'the broker forwarded a RETAINED message for {source_topic!r}; a '
                f'retained replay has no live publishing connection behind it and '
                f'is not a live observation')
        now = self._now()
        return {
            'publisher': publisher,
            'source_topic': source_topic,
            'mapping': mapping,
            'received_at_utc': received_at_utc,
            'decided_at_utc': self._iso(now),
            'retain': bool(retain),
        }

    def verify_broker_forward(self, decision: dict, *, payload: bytes):
        """Issue an attested context for a broker-named publisher.

        The attestation is stored with a broker-forward provenance marker so that
        evidence can distinguish "the broker named this publisher" from "this
        subscriber's TLS session was to this subject". Those are different claims and
        conflating them is what CP02-R1 did.
        """
        if not isinstance(decision, dict):
            raise EvidenceRefused(
                'a broker forward decision must be a mapping; a bare value is not '
                'evidence of provenance')
        publisher = decision.get('publisher')
        mapping = decision.get('mapping')
        if not isinstance(publisher, str) or not publisher:
            raise EvidenceRefused(
                'the broker forward decision names no publisher; absence of evidence '
                'is not evidence')
        if not isinstance(mapping, EnrollmentMapping):
            raise EvidenceRefused(
                'the broker forward decision carries no enrollment mapping; refusing '
                'rather than inferring one')
        if mapping.tls_subject != publisher:
            raise EvidenceRefused(
                f'the broker-named publisher {publisher!r} is not the enrolled subject '
                f'{mapping.tls_subject!r}; a mismatched forward is refused')
        now = self._now()
        with self._guard:
            attestation_id = f'att-{len(self._attestations) + 1}-{uuid.uuid4().hex[:12]}'
            expires = now + timedelta(seconds=self._ttl_s)
            self._attestations[attestation_id] = Attestation(
                attestation_id=attestation_id,
                principal_ref=mapping.principal_ref,
                credential_version=mapping.credential_version,
                environment=mapping.environment,
                connection_id=f'broker-forward:{publisher}',
                # No challenge was presented: the provenance is the broker's own
                # authenticated connection context, carried by the forward, not a
                # nonce exchange with the publisher. Recorded honestly rather than
                # reusing the TLS path's challenge id, which would imply a handshake
                # that never happened.
                challenge_id='',
                issued_at_utc=self._iso(now),
                expires_at_utc=self._iso(expires),
                payload_sha256=hashlib.sha256(payload).hexdigest(),
                source_topic=str(decision.get('source_topic') or ''),
                broker_publisher=publisher,
                enrollment=mapping,
            )
            self._counters['attestations_issued'] += 1
        context = AuthenticatedPrincipalContext(
            principal_ref=mapping.principal_ref,
            credential_version=mapping.credential_version,
            environment=mapping.environment,
            assertion_source='broker_authenticated_channel',
            provenance={
                ATTESTATION_KEY: attestation_id,
                'verifier': self.name,
                # Provenance distinguishes the two mechanisms. Anything downstream
                # that needs broker-origin rather than reconstruction keys off this.
                'publisher_provenance': 'broker_forwarded_authenticated_publisher',
                'broker_publisher': publisher,
                'source_topic': decision.get('source_topic'),
                'client_id': None,
                'network': True,
            },
        )
        return VerifiedIdentity(
            context=context,
            attestation_id=attestation_id,
            mapping=mapping,
            evidence={
                # Distinguishable from the TLS path on purpose: this says the
                # BROKER named the publisher, not that this subscriber's session
                # was to that subject.
                'publisher_provenance': 'broker_forwarded_authenticated_publisher',
                'broker_publisher': publisher,
                'source_topic': decision.get('source_topic'),
                'payload_sha256': hashlib.sha256(payload).hexdigest(),
                'payload_len': len(payload),
                'network_authenticated': True,
            },
        )

    # -- introspection ------------------------------------------------------ #
    @property
    def name(self) -> str:
        return VERIFIER_NAME

    @property
    def counters(self) -> dict:
        with self._guard:
            return dict(self._counters)

    @property
    def enrolled_subjects(self) -> tuple[str, ...]:
        return tuple(sorted(self._mappings))

    # -- clock --------------------------------------------------------------- #
    def _now(self) -> datetime:
        value = self._clock()
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise EvidenceRefused('the verifier clock must resolve to a UTC instant')
        return value.astimezone(timezone.utc)

    @staticmethod
    def _iso(value: datetime) -> str:
        return value.isoformat().replace('+00:00', 'Z')

    # ------------------------------------------------------------------ #
    # 1. Challenge
    # ------------------------------------------------------------------ #
    def issue_challenge(self, *, connection_id: str) -> dict:
        """Issue one single-use nonce bound to ``connection_id``.

        The nonce is returned to the adapter, which must present it back over the
        *same* authenticated connection. It is not a credential: possessing it
        without the broker's authentication decision establishes nothing.
        """
        if not isinstance(connection_id, str) or not connection_id:
            raise ChallengeRefused(
                'a challenge must be bound to a connection; an unbound nonce '
                'authenticates nothing')
        now = self._now()
        expires = now + timedelta(seconds=self._ttl_s)
        challenge = _Challenge(
            challenge_id=secrets.token_hex(16),
            connection_id=connection_id,
            nonce=secrets.token_hex(32),
            issued_at_utc=self._iso(now),
            expires_at_utc=self._iso(expires),
        )
        with self._guard:
            self._expire_locked(now)
            self._challenges[challenge.challenge_id] = challenge
            self._counters['challenges_issued'] += 1
        return {
            'challenge_id': challenge.challenge_id,
            'nonce': challenge.nonce,
            'issued_at_utc': challenge.issued_at_utc,
            'expires_at_utc': challenge.expires_at_utc,
            'connection_id': challenge.connection_id,
            'verifier': self.name,
        }

    def _expire_locked(self, now: datetime) -> None:
        """Forget expired challenges and attestations. Caller holds the guard."""
        dead = [cid for cid, ch in self._challenges.items()
                if datetime.fromisoformat(ch.expires_at_utc.replace('Z', '+00:00'))
                < now]
        for cid in dead:
            del self._challenges[cid]
        expired = [aid for aid, at in self._attestations.items()
                   if datetime.fromisoformat(at.expires_at_utc.replace('Z', '+00:00'))
                   < now]
        for aid in expired:
            del self._attestations[aid]

    # ------------------------------------------------------------------ #
    # 2. Verification
    # ------------------------------------------------------------------ #
    def verify(self, evidence: TransportEvidence, *, nonce: str,
               presented_connection_id: str) -> VerifiedIdentity:
        """Verify transport evidence and mint an attested broker context.

        Refusal order is deliberate: the cheapest and most fundamental fact -- did
        the broker authenticate this connection at all -- is checked before anything
        is derived from the subject.
        """
        if not isinstance(evidence, TransportEvidence):
            raise EvidenceRefused(
                'verification requires TransportEvidence; a dict, a payload field '
                'or a self-declared assertion_source is not evidence')
        if evidence.broker_authenticated is None:
            raise EvidenceRefused(
                'the broker reported no authentication decision; absence of evidence '
                'must never default to trust')
        if evidence.broker_authenticated is not True:
            raise EvidenceRefused('the broker did not authenticate this connection')
        if not evidence.mutual_tls:
            raise EvidenceRefused(
                'the connection is not mutually authenticated; a one-way TLS session '
                'identifies the server to the client, never the client to the server')
        if not evidence.tls_peer_subject:
            raise EvidenceRefused('no verified TLS peer subject was presented')
        if not isinstance(nonce, str) or not nonce:
            raise EvidenceRefused('a nonce is required; the nonce alone does not '
                                  'authenticate, but its absence proves nothing did')
        if evidence.connection_id != presented_connection_id:
            raise EvidenceRefused(
                'the evidence describes a different connection than the one '
                'presenting the nonce')

        now = self._now()
        with self._guard:
            self._expire_locked(now)
            # Locate the challenge by its nonce AND its connection. A nonce is only
            # meaningful for the link it was issued to.
            challenge = next((ch for ch in self._challenges.values()
                              if secrets.compare_digest(ch.nonce, nonce)
                              and ch.connection_id == evidence.connection_id), None)
            if challenge is None:
                self._counters['refusals'] += 1
                raise ChallengeRefused(
                    'the nonce is unknown, expired, already redeemed, or was issued '
                    'to a different connection; a replayed or transplanted nonce '
                    'authenticates nothing')
            if evidence.challenge_id is not None \
                    and evidence.challenge_id != challenge.challenge_id:
                self._counters['refusals'] += 1
                raise ChallengeRefused(
                    'the evidence names a different challenge than the nonce '
                    'redeems')
            del self._challenges[challenge.challenge_id]

            mapping = self._mappings.get(evidence.tls_peer_subject)
            if mapping is None:
                self._counters['refusals'] += 1
                raise EvidenceRefused(
                    f'the verified TLS subject {evidence.tls_peer_subject!r} has no '
                    f'server-owned enrollment; an unenrolled subject is not an '
                    f'identity this boundary can express')

            if evidence.decided_at_utc is not None:
                # A decision timestamped in the future or older than the challenge is
                # not a decision about this exchange.
                try:
                    decided = datetime.fromisoformat(
                        evidence.decided_at_utc.replace('Z', '+00:00'))
                except ValueError as exc:
                    raise EvidenceRefused(
                        'the broker decision timestamp is not a valid instant') from exc
                if decided.tzinfo is None:
                    raise EvidenceRefused(
                        'the broker decision timestamp is not timezone-aware')
                if decided > now + timedelta(seconds=5):
                    self._counters['refusals'] += 1
                    raise EvidenceRefused(
                        'the broker decision is timestamped in the future; a decision '
                        'that has not happened cannot authenticate a presentation')
                challenge_start = datetime.fromisoformat(
                    challenge.issued_at_utc.replace('Z', '+00:00'))
                if decided < challenge_start - timedelta(seconds=5):
                    self._counters['refusals'] += 1
                    raise EvidenceRefused(
                        'the broker decision predates the challenge it is offered '
                        'against; a stale decision is not a decision about this '
                        'exchange')

            attestation_id = 'att-' + secrets.token_hex(16)
            expires = now + timedelta(seconds=self._ttl_s)
            attestation = Attestation(
                attestation_id=attestation_id,
                principal_ref=mapping.principal_ref,
                credential_version=mapping.credential_version,
                environment=mapping.environment,
                connection_id=evidence.connection_id,
                challenge_id=challenge.challenge_id,
                issued_at_utc=self._iso(now),
                expires_at_utc=self._iso(expires),
            )
            self._attestations[attestation_id] = attestation
            self._counters['attestations_issued'] += 1

        # The context is stamped with the attestation id. ``f04_principal`` will
        # redeem it exactly once; this context is a *return value*, not a claim
        # anybody can mint, because the id must exist in this verifier's store.
        context = AuthenticatedPrincipalContext(
            principal_ref=mapping.principal_ref,
            credential_version=mapping.credential_version,
            environment=mapping.environment,
            assertion_source='broker_authenticated_channel',
            provenance={
                ATTESTATION_KEY: attestation_id,
                'verifier': self.name,
                'tls_peer_subject': evidence.tls_peer_subject,
                'tls_protocol': evidence.tls_protocol,
                'tls_cipher': evidence.tls_cipher,
                'broker_instance': evidence.broker_instance,
                'connection_id': evidence.connection_id,
                'challenge_id': challenge.challenge_id,
                'network': True,
            },
        )
        return VerifiedIdentity(
            context=context,
            attestation_id=attestation_id,
            mapping=mapping,
            evidence={
                'broker_authenticated': True,
                'tls_protocol': evidence.tls_protocol,
                'tls_cipher': evidence.tls_cipher,
                'mutual_tls': True,
                'connection_id': evidence.connection_id,
                'challenge_id': challenge.challenge_id,
                'sources': evidence.describe_sources(),
            },
        )

    # ------------------------------------------------------------------ #
    # 3. Redemption (called by f04_principal, never by a caller directly)
    # ------------------------------------------------------------------ #
    def consume_attestation(self, attestation_id: str, *, context,
                            delivery=None) -> None:
        """Redeem one attestation. Called exactly once per admitted context.

        Raises ``EvidenceRefused`` for an unknown, expired, already-redeemed, or
        mismatched attestation. The mismatch checks are what stop a valid
        attestation being reused to authenticate a *different* principal or
        environment.
        """
        now = self._now()
        with self._guard:
            self._expire_locked(now)
            if attestation_id in self._redeemed:
                self._counters['refusals'] += 1
                raise EvidenceRefused(
                    'this attestation has already been redeemed; an attestation is '
                    'single-use and a replay is refused')
            attestation = self._attestations.get(attestation_id)
            if attestation is None:
                self._counters['refusals'] += 1
                raise EvidenceRefused(
                    'the attestation is unknown or expired; a context carrying an '
                    'attestation this verifier never issued is refused')
            if (attestation.principal_ref != context.principal_ref
                    or attestation.environment != context.environment):
                self._counters['refusals'] += 1
                raise EvidenceRefused(
                    'the attestation was issued for a different principal or '
                    'environment than this context claims')
            if attestation.credential_version != context.credential_version:
                self._counters['refusals'] += 1
                raise EvidenceRefused(
                    'the attestation was issued for a different credential version '
                    'than this context claims')

            # CP03 A3 -- message binding. When the attestation was issued on the
            # broker-forward path it names the exact bytes it authorized. The caller
            # must present the delivery it is about to act on, and a mismatch is a
            # refusal: an attestation for one message must never admit different
            # bytes or a different topic.
            if attestation.payload_sha256:
                # The caller must present the delivery it is about to act on. The
                # context is frozen by design, so the binding cannot ride inside it
                # -- which also means it cannot be rewritten by anyone holding the
                # context. Both facts are wanted.
                presented = delivery
                if presented is None:
                    self._counters['refusals'] += 1
                    raise EvidenceRefused(
                        'this attestation is bound to specific application bytes but '
                        'the context presents no delivery to check them against; '
                        'refusing rather than assuming the binding holds')
                actual = hashlib.sha256(presented.raw_payload).hexdigest()
                if actual != attestation.payload_sha256:
                    self._counters['refusals'] += 1
                    raise EvidenceRefused(
                        'the attestation authorizes different application bytes than '
                        'the delivery now presented; an attestation is bound to one '
                        'message and cannot be moved to another')
                presented_topic = getattr(presented, 'observed_topic', None)
                if attestation.source_topic and presented_topic != attestation.source_topic:
                    self._counters['refusals'] += 1
                    raise EvidenceRefused(
                        f'the attestation authorizes source topic '
                        f'{attestation.source_topic!r} but the delivery is on '
                        f'{presented_topic!r}; a valid attestation for one topic '
                        f'cannot authorize another')
            # Only the exact broker-forward attestation can supply outbound
            # enrollment correspondence; mutable context provenance cannot.
            mapping = attestation.enrollment
            if mapping is not None and self._mappings.get(attestation.broker_publisher) != mapping:
                raise EvidenceRefused('broker enrollment changed before attestation redemption')
            attestation.redeemed = True
            self._redeemed.add(attestation_id)
            self._counters['attestations_redeemed'] += 1
            return mapping

    # ------------------------------------------------------------------ #
    def revoke_transport_identity(self, *, tls_subject: str) -> dict:
        """Remove a subject's enrollment mapping (transport-auth revocation).

        Explicitly NOT an F02 revocation. Withdrawing the transport credential stops
        this verifier issuing new attested contexts for the subject; it does not
        touch F02 enrollment, and the two are tested separately because conflating
        them is how a transport fact becomes an authority fact it never was.
        """
        with self._guard:
            removed = self._mappings.pop(tls_subject, None)
        return {
            'transport_identity_revoked': removed is not None,
            'tls_subject': tls_subject,
            'f02_enrollment_affected': False,
            'note': 'transport credential withdrawal is not an F02 revocation',
        }


def install(verifier: BrokerVerifier) -> None:
    """Install ``verifier`` as the one attestation authority for this process."""
    if not isinstance(verifier, BrokerVerifier):
        raise EvidenceRefused('only a BrokerVerifier may be installed')
    install_attestation_verifier(verifier)
