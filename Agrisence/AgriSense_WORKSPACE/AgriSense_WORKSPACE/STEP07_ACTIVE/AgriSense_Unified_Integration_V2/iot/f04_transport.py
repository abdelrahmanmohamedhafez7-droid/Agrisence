"""F04 transport boundary: the stable interface a broker adapter must implement.

WHY THIS MODULE EXISTS
----------------------
The gateway must not know what carries its bytes. Everything the gateway needs
from a transport is declared here as an explicit, closed set of values, so that a
future Mosquitto (or any other) adapter can be written against this file without
the gateway being redesigned.

WHAT THIS MODULE IS NOT
-----------------------
Nothing here is cryptography, and nothing here is a security boundary against
privileged in-process code. ``AuthenticatedPrincipalContext`` is a value produced
by whoever owns the transport; a Python dataclass cannot make a forged
construction impossible for code running in the same interpreter, and this module
does not pretend otherwise. What it *does* guarantee is narrower and real:

* the gateway never reads a principal out of the payload, the topic, a user
  property or a client identifier. Those are carried in
  ``TransportDelivery`` fields that are *untrusted by construction* and are never
  consulted for identity;
* the trusted principal arrives through exactly one field, ``principal_context``,
  which the transport owner must populate from its authenticated channel;
* the raw application bytes are carried exactly, never re-encoded or re-serialised,
  so the F01 validator sees the bytes the device actually signed.

TRUST OWNERSHIP
---------------
    untrusted, device-controlled            trusted, transport-server-owned
    ----------------------------            --------------------------------
    raw_payload                             principal_context
    observed_topic                          delivered_at_utc
    client_id                               delivery_kind
    user_properties                         message_expiry_s
    correlation_data

``observed_topic`` is *observed*, not *trusted*: the gateway uses it only to
compare against a server-owned expectation. A device that publishes to a topic it
should not use has produced a topic, not an identity.

A principal alone grants nothing. ``principal_context`` names the *candidate*
identity; whether that identity is enrolled, current and scoped is decided by the
actual durable F02 authority inside the managed ingress transaction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


class TransportError(ValueError):
    """A transport-level failure: the carrier could not deliver or refused."""


class TransportRefused(TransportError):
    """The transport declined the message before any authority was consulted."""


class TransportUnavailable(TransportError):
    """The transport is not currently able to carry messages."""


# --------------------------------------------------------------------------- #
# The closed delivery vocabulary
# --------------------------------------------------------------------------- #
#: The only delivery kinds a transport may report. A transport that delivers
#: something else is not expressing a new capability; it is expressing a bug.
#:
#: CP02 adds ``command`` (additive, and the only CP02 change to this constant).
#: The omission was a real defect rather than a naming preference: a down-channel
#: command was previously framed as ``telemetry`` because that was the closest
#: existing member, which made the transport's own report about *what it was
#: carrying* false. A carrier that cannot say "this is a command" cannot be
#: audited for carrying one, and the F01 validator's own ``kind='command'`` had no
#: transport-level counterpart. The simulation contract is preserved: existing
#: members are unchanged, ``SimulationTransport`` still refuses to claim a
#: network, and nothing here grants authority.


#: The subset of :data:`DELIVERY_KINDS` that is admissible on the INBOUND side.
#: A device never sends a command up, so admitting one would be a channel
#: contradiction rather than a new capability. Kept as a separate, explicit
#: constant so the outbound addition cannot silently widen the ingress boundary.
#: CP03: ``operation_evidence`` joins the inbound set. The kind is NOT invented here --
#: ``iot/f01_contracts.py`` already defines it and already fixes its direction to 'up'
#: (``directions['operation_evidence'] = 'up'``). What was missing is transport-level
#: classification, without which a validated message of this kind could never be
#: delivered at all. Classification is not authority: the connected boundary still
#: resolves the original run from durable state and still re-checks the authenticated
#: principal. ``DELIVERY_KINDS`` gains it too so the outbound/inbound sets stay coherent.
DELIVERY_KINDS = ('telemetry', 'heartbeat', 'ack', 'result', 'command',
                  'operation_evidence')
INBOUND_DELIVERY_KINDS = ('telemetry', 'heartbeat', 'ack', 'result',
                          'operation_evidence')

#: Outcomes a dispatch attempt can produce. Deliberately distinct from a *domain*
#: outcome: ``DISPATCHED`` says the transport accepted the bytes for onward
#: carriage, not that any device moved.
DISPATCH_OUTCOMES = (
    'dispatched',        # the transport accepted the frames
    'refused',           # the transport declined (not an authority verdict)
    'unavailable',       # the transport could not be used at all
)

#: A superset is not permitted: unknown metadata keys are carried but never
#: consulted, so an adapter cannot introduce an authority-bearing field by adding
#: information the gateway does not read.
_TRUSTED_FIELDS = frozenset({'principal_context', 'delivered_at_utc',
                             'delivery_kind', 'message_expiry_s'})


@dataclass(frozen=True)
class AuthenticatedPrincipalContext:
    """The transport owner's claim about *who published this message*.

    Constructed only by a transport implementation from its own authenticated
    channel. In simulation, ``f04_principal.SimulatedTransportContext`` is the
    only legitimate producer, and it refuses to be mistaken for a network
    authenticator.

    ``assertion_source`` is carried so that evidence can state *how* a principal
    was established. It is never used to grant anything, and the gateway records
    it rather than acting on it.
    """

    principal_ref: str
    credential_version: int
    environment: str
    assertion_source: str
    #: Free-form provenance for evidence (plugin name, TLS peer subject, ...).
    #: Never consulted for authority.
    provenance: dict = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.principal_ref, str) or not self.principal_ref:
            raise TransportRefused('principal_ref must be a non-empty string')
        if type(self.credential_version) is not int or self.credential_version < 1:
            raise TransportRefused('credential_version must be a positive integer')
        if not isinstance(self.environment, str) or not self.environment:
            raise TransportRefused('environment must be a non-empty string')
        if not isinstance(self.assertion_source, str) or not self.assertion_source:
            raise TransportRefused('assertion_source must be non-empty')
        if type(self.provenance) is not dict:
            raise TransportRefused('provenance must be a dict')

    def is_network_authenticated(self) -> bool:
        """True only for sources that actually authenticated a publisher.

        The simulation source is explicitly not one of them, so a caller cannot
        quietly present simulated identity as broker-authenticated delivery.
        """
        return self.assertion_source == 'broker_authenticated_channel'

    def as_evidence(self) -> dict:
        return {
            'principal_ref': self.principal_ref,
            'credential_version': self.credential_version,
            'environment': self.environment,
            'assertion_source': self.assertion_source,
            'network_authenticated': self.is_network_authenticated(),
        }


@dataclass(frozen=True)
class TransportDelivery:
    """One inbound message as the transport actually observed it.

    The split between trusted and untrusted fields is the whole point of this
    type. ``raw_payload`` is bytes and stays bytes.
    """

    raw_payload: bytes
    principal_context: AuthenticatedPrincipalContext
    observed_topic: str
    delivered_at_utc: str
    delivery_kind: str
    #: Device-controlled metadata. Retained for evidence and for comparison
    #: against server-owned expectations; NEVER a source of identity.
    client_id: Optional[str] = None
    user_properties: dict = field(default_factory=dict)
    correlation_data: Optional[bytes] = None
    message_expiry_s: Optional[int] = None

    def __post_init__(self):
        # The exact-byte carrier is enforced here rather than three layers down,
        # so a transport cannot hand over a str/bytearray/memoryview and have the
        # gateway's "exact bytes" claim become false somewhere in between.
        if type(self.raw_payload) is not bytes:
            raise TransportRefused(
                'raw_payload must be the exact bytes object; a transport that '
                're-serialises has destroyed the bytes F01 validates')
        if len(self.raw_payload) < 1:
            raise TransportRefused('raw_payload must not be empty')
        if not isinstance(self.principal_context, AuthenticatedPrincipalContext):
            raise TransportRefused(
                'principal_context must be an AuthenticatedPrincipalContext')
        if self.delivery_kind not in DELIVERY_KINDS:
            raise TransportRefused(
                f'delivery_kind {self.delivery_kind!r} is not one of {DELIVERY_KINDS}')
        if not isinstance(self.observed_topic, str):
            raise TransportRefused('observed_topic must be a string')
        if not isinstance(self.delivered_at_utc, str) or not self.delivered_at_utc:
            raise TransportRefused('delivered_at_utc must be a non-empty string')
        if self.user_properties is None:
            object.__setattr__(self, 'user_properties', {})
        if type(self.user_properties) is not dict:
            raise TransportRefused('user_properties must be a dict')
        if self.message_expiry_s is not None:
            if type(self.message_expiry_s) is not int or self.message_expiry_s < 0:
                raise TransportRefused(
                    'message_expiry_s must be a non-negative integer or None')

    def untrusted_identity_claims(self) -> dict:
        """Every device-controlled field that could be mistaken for identity.

        Exposed so tests can prove that a payload field claiming a principal, or a
        user property claiming a session, changes nothing.
        """
        return {
            'observed_topic': self.observed_topic,
            'client_id': self.client_id,
            'user_properties': dict(self.user_properties),
        }


@dataclass(frozen=True)
class OutboundFrame:
    """One frame the gateway asks the transport to carry.

    ``raw_payload`` is the exact encoded F01 message. ``topic`` is what the
    transport should use; the gateway computes it from server-owned state, never
    from anything the device supplied.
    """

    raw_payload: bytes
    topic: str
    delivery_kind: str
    message_expiry_s: Optional[int] = None
    correlation_data: Optional[bytes] = None
    expires_at_utc: Optional[str] = None

    def __post_init__(self):
        if type(self.raw_payload) is not bytes or len(self.raw_payload) < 1:
            raise TransportRefused('outbound raw_payload must be non-empty bytes')
        if self.delivery_kind not in DELIVERY_KINDS:
            raise TransportRefused(
                f'outbound delivery_kind {self.delivery_kind!r} is not accepted')
        if not isinstance(self.topic, str) or not self.topic:
            raise TransportRefused('outbound topic must be a non-empty string')
        if self.message_expiry_s is not None:
            # CP02: an outbound expiry is a *lifetime*, and a zero or negative
            # lifetime would mean "already expired" or "expires before it is sent",
            # which a carrier cannot express honestly. Absent (None) means the
            # carrier applies no expiry, which the broker adapter refuses for
            # commands rather than allowing an unbounded one.
            if type(self.message_expiry_s) is not int or self.message_expiry_s < 1:
                raise TransportRefused(
                    'outbound message_expiry_s must be a positive integer or None')

    @classmethod
    def for_command(cls, *, raw_payload: bytes, topic: str, expires_at_utc: str,
                    now_utc: str, correlation_data: Optional[bytes] = None):
        """Build a command frame whose expiry is the command's REMAINING lifetime.

        The remaining lifetime -- not the original lifetime, not a fixed constant --
        is the only value that is true when a command is dispatched after sitting in
        the outbox. Computing it here, from the command's own durable
        ``expires_at_utc`` and the server clock, keeps the arithmetic in one place
        and makes an already-expired command unexpressible rather than merely
        discouraged: a non-positive remaining lifetime raises instead of becoming a
        frame the carrier would silently drop or, worse, deliver.
        """
        from datetime import datetime, timezone

        def _parse(value: str) -> datetime:
            text = value.replace('Z', '+00:00')
            parsed = datetime.fromisoformat(text)
            if parsed.tzinfo is None:
                raise TransportRefused(
                    f'{value!r} is not a timezone-aware UTC instant')
            return parsed.astimezone(timezone.utc)

        expires = _parse(expires_at_utc)
        now = _parse(now_utc)
        remaining = (expires - now).total_seconds()
        if remaining <= 0:
            raise TransportRefused(
                f'the command expired at {expires_at_utc!r}; no positive remaining '
                f'lifetime exists and an expired command must not be framed for '
                f'carriage')
        # MQTT expiry is whole seconds. Rounding up would let the broker retain
        # a command beyond its absolute authorization expiry. Refuse a remainder
        # shorter than one second rather than emit zero or extend the lifetime.
        expiry_s = int(remaining)
        if expiry_s < 1:
            raise TransportRefused('remaining lifetime is less than one MQTT second')
        return cls(raw_payload=raw_payload, topic=topic, delivery_kind='command',
                   message_expiry_s=expiry_s, correlation_data=correlation_data,
                   expires_at_utc=expires_at_utc)


@dataclass(frozen=True)
class DispatchResult:
    """What the transport did with an outbound frame.

    This is a *transport* verdict. It is deliberately not called a delivery
    confirmation: an ACK from the transport is not a domain result and not
    physical evidence.
    """

    outcome: str
    reason: str = ''
    transport_reference: Optional[str] = None
    delivered_at_utc: Optional[str] = None

    def __post_init__(self):
        if self.outcome not in DISPATCH_OUTCOMES:
            raise TransportRefused(
                f'dispatch outcome {self.outcome!r} is not one of {DISPATCH_OUTCOMES}')

    @property
    def is_dispatched(self) -> bool:
        return self.outcome == 'dispatched'


class TransportPort:
    """The interface a real transport must implement. Deliberately tiny.

    Implementations must not:

    * construct an ``AuthenticatedPrincipalContext`` from payload content, the
      topic string, an MQTT user property or a client id;
    * re-encode, re-serialise or normalise ``raw_payload``;
    * report ``dispatched`` for a message it did not actually hand to its carrier;
    * report any outcome as evidence of physical actuation.

    Two methods only: receive at most one pending delivery, and dispatch one frame.
    A transport that needs more surface than this is a transport that has started
    to own gateway policy.
    """

    #: A short, stable identity for evidence. Must not be an environment path.
    name = 'abstract'

    def receive(self, *, timeout_s: float | None = None) -> Optional[TransportDelivery]:
        raise NotImplementedError

    def dispatch(self, frame: OutboundFrame, *, timeout_s: float | None = None) -> DispatchResult:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


# --------------------------------------------------------------------------- #
# The explicit simulation-only test double
# --------------------------------------------------------------------------- #
SIMULATION_SOURCE = 'server_owned_isolated_simulation'


class SimulationTransport(TransportPort):
    """An in-memory queue. NOT a network endpoint and NOT an authenticator.

    It exists so the gateway's consumption path can be exercised with a principal
    that was *established by the harness* rather than by a device. Its
    ``assertion_source`` says so, and ``AuthenticatedPrincipalContext.
    is_network_authenticated()`` returns False for it, so no evidence produced
    through this class can be presented as broker-authenticated delivery.

    Refuses to be used in a non-simulation environment: an isolated test double
    must not become a production ingress by configuration drift.
    """

    name = 'simulation'

    def __init__(self, *, environment: str):
        if environment != 'sim':
            raise TransportRefused(
                'the simulation transport is only usable in the sim environment; '
                'it is not a production ingress')
        self._environment = environment
        self._queue: list[TransportDelivery] = []
        self._sent: list[OutboundFrame] = []
        self._closed = False
        self._dispatch_failure: str | None = None

    # -- harness controls (not part of TransportPort) ----------------------- #
    def inject(self, delivery: TransportDelivery) -> None:
        """Harness-side injection of one delivery. Not callable from a device."""
        if self._closed:
            raise TransportUnavailable('simulation transport is closed')
        if delivery.principal_context.environment != self._environment:
            raise TransportRefused('delivery environment does not match transport')
        self._queue.append(delivery)

    def fail_next_dispatch(self, reason: str) -> None:
        """Harness-side injection of a transport refusal (not a domain refusal)."""
        self._dispatch_failure = reason

    @property
    def sent(self) -> tuple[OutboundFrame, ...]:
        return tuple(self._sent)

    # -- TransportPort ------------------------------------------------------ #
    def receive(self, *, timeout_s: float | None = None):
        if self._closed:
            raise TransportUnavailable('simulation transport is closed')
        return self._queue.pop(0) if self._queue else None

    def pending(self) -> int:
        return len(self._queue)

    def dispatch(self, frame: OutboundFrame, *, timeout_s: float | None = None):
        if self._closed:
            raise TransportUnavailable('simulation transport is closed')
        if not isinstance(frame, OutboundFrame):
            raise TransportRefused('dispatch requires an OutboundFrame')
        if self._dispatch_failure is not None:
            reason, self._dispatch_failure = self._dispatch_failure, None
            return DispatchResult(outcome='refused', reason=reason)
        self._sent.append(frame)
        return DispatchResult(outcome='dispatched', reason='',
                              transport_reference=f'sim-{len(self._sent)}')

    def close(self) -> None:
        self._closed = True
        self._queue.clear()


# --------------------------------------------------------------------------- #
# A deliberately failing port, for causal controls
# --------------------------------------------------------------------------- #
class UnavailableTransport(TransportPort):
    """A port that can never carry anything. Used to prove the gateway fails closed.

    This is not a fixture that lets a test skip coverage: it exists so the
    "transport unavailable must not authorize anything" control has an actual
    unavailable transport to observe.
    """

    name = 'unavailable'

    def receive(self, *, timeout_s: float | None = None):
        raise TransportUnavailable('no transport is configured')

    def dispatch(self, frame: OutboundFrame, *, timeout_s: float | None = None):
        raise TransportUnavailable('no transport is configured')

    def close(self) -> None:
        return None
