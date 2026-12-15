"""F04 MQTT adapter: a real Mosquitto transport that implements ``TransportPort``.

WHAT THIS IS
------------
The network-facing transport the gateway never knew it needed. It speaks MQTT to a
real broker, carries the gateway's exact bytes, and produces an
``AuthenticatedPrincipalContext`` *only* by asking the verifier to authenticate
evidence the broker produced.

WHAT IT REFUSES TO DO
---------------------
* It does not build a principal from the payload, the topic, a user property, the
  client id, or a label the caller chose. All of those are device-controlled; a
  device that can name itself in a field has not authenticated.
* It does not treat *its own* TLS identity as evidence of the publisher's. The
  adapter's certificate authenticates the adapter to the broker. What arrives on a
  subscription was published by somebody else, and the identity of that somebody is
  established by the broker's decision about *their* connection.
* It does not mark an outcome ``dispatched`` unless the broker acknowledged the
  PUBLISH at the requested QoS.
* It does not equate MQTT 3.1.1 and MQTT 5 semantics. Message expiry and session
  expiry exist only in MQTT 5; on 3.1.1 there is no wire field for them, so the
  adapter refuses to *claim* them and records the protocol it actually negotiated.

THE PAHO DEPENDENCY IS OPTIONAL AT IMPORT
-----------------------------------------
The adapter is importable without ``paho-mqtt`` so that the isolated simulation and
the gateway's unit tests do not need a broker client installed. Constructing a
``MqttTransport`` without paho raises a named, attributable refusal rather than an
ImportError from deep inside a call.
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from iot.f01_contracts import (
    ContractRejected,
    Deployment,
    PROTOCOL_VERSION_V3,
    validate_message,
)
from iot.f04_broker_verifier import (
    BrokerVerifier,
    EvidenceRefused,
    TransportEvidence,
)
from iot.f04_transport import (
    DispatchResult,
    OutboundFrame,
    TransportDelivery,
    TransportPort,
    TransportRefused,
    TransportUnavailable,
)

#: The server-owned uplink for a node. A forwarded frame must have arrived on this
#: exact topic for the node the broker attributes it to; otherwise the topic/key
#: binding is not established and the frame is refused rather than routed.
_UP_TOPIC_TEMPLATE = 'agrisense/up/{node_id}'

__all__ = [
    'BrokerConfig',
    'MqttTransport',
    'MqttTransportRefused',
    'ReceivedMessage',
    'MQTT_VERSION_5',
    'MQTT_VERSION_3_1_1',
    'PROTOCOL_SEMANTICS',
]

MQTT_VERSION_5 = 'mqtt5'
MQTT_VERSION_3_1_1 = 'mqtt311'

#: What each protocol can and cannot express. Recorded in evidence so a reader never
#: has to infer whether "expiry" meant anything on the negotiated version.
PROTOCOL_SEMANTICS = {
    MQTT_VERSION_5: {
        'message_expiry': True,
        'session_expiry': True,
        'publish_expiry_property': 'Message Expiry Interval',
        'receipt_of_expiry': 'broker discards; client never sees the message',
    },
    MQTT_VERSION_3_1_1: {
        'message_expiry': False,
        'session_expiry': False,
        'publish_expiry_property': None,
        'receipt_of_expiry': 'no wire mechanism; an expired command is only '
                             'distinguishable by its own F01 expires_at field',
    },
}


class MqttTransportRefused(TransportRefused):
    """The adapter declined before or instead of carrying a message."""


class MqttPrePublishRefused(MqttTransportRefused):
    """A definite refusal before any publish call was attempted."""


@dataclass(frozen=True)
class BrokerConfig:
    """Everything needed to reach a broker, and nothing device-supplied."""

    host: str = '127.0.0.1'
    port: int = 8883
    ca_cert: str = ''
    certfile: str = ''
    keyfile: str = ''
    protocol: str = MQTT_VERSION_5
    client_id: str = ''            # the GATEWAY's own id, never a device's
    tls_minimum: str = 'TLSv1.2'
    username: str | None = None    # gateway's own broker credential
    password: str | None = None
    #: MQTT 5 Session Expiry Interval, in seconds. WITHOUT this the broker discards
    #: the session at disconnect and a "reconnect" is really a fresh session -- which
    #: is why ``session_present`` came back False in the first CP02 attempt. Its
    #: absence is a fact about the session, not a detail: a resumed session and a
    #: lost one are different states and R2/R3 must be able to tell them apart.
    session_expiry_s: int = 300
    #: CP02-R2: the server-owned namespace the broker plugin forwards into. When
    #: set, deliveries are expected to arrive there rather than on the device topic,
    #: and the publisher identity is read from the broker-produced envelope instead
    #: of being reconstructed from this subscriber's TLS session. Empty means the
    #: legacy reconstructed path, which is weaker and is refused for admission.
    trusted_prefix: str = ''
    #: CP03 A2. When true this transport will ONLY accept broker-forwarded envelopes;
    #: the legacy direct-topic path becomes a refusal rather than a fallback. The
    #: integrated runtime sets this. Historical diagnostic lanes leave it false so
    #: their established behaviour is unchanged.
    require_trusted_forwarding: bool = False
    #: Opt-in diagnostics use only a distinct broker-isolated namespace; a
    #: diagnostic transport never carries an effecting gateway command.
    diagnostic_only: bool = False

    #: ``clean_start`` (MQTT 5 ``Clean Start``). False asks to resume; the BROKER
    #: decides, and ``session_present`` reports its decision.
    clean_start: bool = False

    def __post_init__(self):
        if self.protocol not in PROTOCOL_SEMANTICS:
            raise MqttTransportRefused(
                f'protocol {self.protocol!r} is not one this adapter can reason '
                f'about; MQTT 3.1.1 and 5 have different expiry and session '
                f'semantics and the adapter will not conflate them')
        if not self.ca_cert:
            raise MqttTransportRefused(
                'a pinned CA bundle is required; validating against the system '
                'trust store lets any public CA mint a server identity')
        if self.host not in ('127.0.0.1', 'localhost', '::1'):
            raise MqttTransportRefused(
                f'the CP02 broker is loopback-only; refusing host {self.host!r}. A '
                f'non-loopback listener is a deployment decision this checkpoint '
                f'has not made')
        if type(self.diagnostic_only) is not bool:
            raise MqttTransportRefused('diagnostic_only must be a boolean')
        if not (1 <= int(self.port) <= 65535):
            raise MqttTransportRefused('port out of range')


@dataclass(frozen=True)
class ReceivedMessage:
    """One message as paho handed it over, before any gateway interpretation."""

    topic: str
    payload: bytes
    qos: int
    retain: bool
    properties: Optional[object] = None
    received_at_utc: str = ''
    dup: bool = False
    mid: Optional[int] = None

    def expiry_s_remaining(self) -> Optional[int]:
        """MQTT 5 Message Expiry Interval, if present. None on 3.1.1 by definition."""
        props = self.properties
        if props is None:
            return None
        value = getattr(props, 'MessageExpiryInterval', None)
        return None if value is None else int(value)


class MqttTransport(TransportPort):
    """A real MQTT transport over TLS. Implements the same two-method port.

    ``receive`` drains a queue filled by paho's callback thread. ``dispatch``
    publishes and waits for the broker's acknowledgement, mapping the outcome onto
    the transport vocabulary honestly: an accepted PUBLISH is ``dispatched`` (the
    BROKER has the bytes), never a device delivery and never a domain result.
    """

    name = 'mqtt'

    def __init__(self, *, config: BrokerConfig, verifier: BrokerVerifier,
                 clock, environment: str = 'broker',
                 expect_publisher_evidence: bool = True):
        self._config = config
        self._verifier = verifier
        self._clock = clock
        self._environment = environment
        self._expect_evidence = expect_publisher_evidence
        self._queue: list[tuple[ReceivedMessage, TransportEvidence, str]] = []
        self._lock = threading.Lock()
        self._sent: list[dict] = []
        self._closed = False
        self._callbacks_retired = False
        self._client_instance_id = uuid.uuid4().hex
        self._connect_count = 0
        self._session_continuity_lost = False
        self._connect_guard = threading.Lock()
        self._connect_started = False
        self._connect_finished = threading.Event()
        self._connected = False
        self._client = None
        self._network_owner = None
        self._protocol = None
        self._session_present = None
        self._connect_error: str | None = None
        # Publish registration and callbacks share a lock: a fast PUBACK must
        # not arrive between publish() and installation of its waiter.
        self._publish_ack_lock = threading.Lock()
        self._ack_events: dict[int, threading.Event] = {}
        self._ack_results: dict[int, object] = {}
        self._ack_errors: dict[int, str] = {}
        self._ack_retired: set[int] = set()
        # One lifetime budget for Paho's shared packet-id generator. Reserve
        # before every supported publish or subscribe invocation, including
        # those that fail. Never reset it on a reconnect of the same client.
        self._mid_budget_lock = threading.Lock()
        self._mid_issuances = 0
        self._suback_lock = threading.Lock()
        self._suback_waiters = {}
        self._suback_retired = set()
        self._subscribed_topics: list[str] = []
        self._suback_rejections: list[tuple[str, int]] = []
        self._negotiated = {}

    def _reserve_mid_issuance(self, *, publication):
        """Conservatively bound calls that can allocate a Paho packet id.

        On the pinned client, publish, subscribe and unsubscribe share the
        1..65535 counter; this adapter does not expose unsubscribe. Count
        invocations, not successes: a local error may occur after allocation.
        Reconnect retains the same client and its existing QoS1 state. This
        does not replace or cancel that client or any in-flight publication.
        """
        with self._mid_budget_lock:
            if self._mid_issuances >= 65535:
                if publication:
                    raise MqttPrePublishRefused('shared MID issuance budget exhausted before publish')
                raise MqttTransportUnavailable('shared MID issuance budget exhausted before subscribe')
            self._mid_issuances += 1

    # -- introspection ------------------------------------------------------ #
    @property
    def is_network_facing(self) -> bool:
        return True

    @property
    def client_instance_id(self) -> str:
        return self._client_instance_id

    @property
    def connect_count(self) -> int:
        return self._connect_count

    @property
    def session_continuity_lost(self) -> bool:
        return self._session_continuity_lost

    @property
    def callbacks_retired(self) -> bool:
        return self._callbacks_retired

    @property
    def mid_issuances(self) -> int:
        with self._mid_budget_lock:
            return self._mid_issuances

    @property
    def mid_budget_remaining(self) -> int:
        with self._mid_budget_lock:
            return max(0, 65535 - self._mid_issuances)

    @property
    def protocol_semantics(self) -> dict:
        return dict(PROTOCOL_SEMANTICS[self._config.protocol])

    @property
    def session_present(self):
        return self._session_present

    @property
    def subscribed_topics(self) -> tuple[str, ...]:
        return tuple(self._subscribed_topics)

    @property
    def suback_rejections(self) -> tuple[tuple[str, int], ...]:
        return tuple(self._suback_rejections)

    @property
    def sent(self) -> tuple[dict, ...]:
        return tuple(self._sent)

    # ------------------------------------------------------------------ #
    # Connection
    # ------------------------------------------------------------------ #
    def _refuse_unsatisfiable_forwarding(self, operation: str) -> None:
        """CP03 A2: fail at the boundary, not per-message.

        A transport told to require broker-origin forwarding but configured with no
        forwarding namespace cannot receive anything at all: the plugin moves
        matching publishes OUT of the upstream topics, so subscribing to them yields
        silence rather than a refusal. Failing here makes the misconfiguration a
        startup error with a cause, instead of an idle consumer that looks healthy.
        """
        if self._config.require_trusted_forwarding and not self._config.trusted_prefix:
            raise MqttTransportRefused(
                f'refusing to {operation}: this transport requires broker-origin '
                f'publisher identity (require_trusted_forwarding=True) but no '
                f'trusted forwarding namespace is configured. Subscriber-side '
                f'reconstruction is not an acceptable substitute, and the upstream '
                f'path cannot be used because the forwarder moves those publishes '
                f'out of it')

    def connect(self, *, timeout_s: float = 15.0) -> dict:
        """One connection lifecycle per instance; never replace a live owner."""
        with self._connect_guard:
            if self._closed or self._connect_started:
                raise MqttTransportUnavailable('transport connection already started or closed')
            self._connect_started = True
        try:
            result = self._connect_once(timeout_s=timeout_s)
            with self._connect_guard:
                closed = self._closed
            if closed:
                # A concurrent close may have timed out; do not leave a new
                # owner alive after this connection attempt eventually returns.
                if self._network_owner is not None:
                    self._network_owner.close()
                raise MqttTransportUnavailable('transport closed during connection')
            return result
        finally:
            self._connect_finished.set()

    def _connect_once(self, *, timeout_s: float) -> dict:
        """Connect over TLS. Refuses to proceed without a usable TLS handshake."""
        self._refuse_unsatisfiable_forwarding('connect')
        try:
            import paho.mqtt.client as mqtt
        except ImportError as exc:                    # pragma: no cover - env specific
            raise MqttTransportUnavailable(
                'paho-mqtt is not installed in this environment; the adapter cannot '
                'reach a broker and will not pretend to') from exc

        # The lifetime MID bound below relies on this exact, reviewed public
        # Paho allocation lifecycle. Do not silently apply it to another client
        # implementation or version with different allocation/reconnect rules.
        from pathlib import Path
        try:
            source_hash = _sha256(Path(mqtt.__file__).read_bytes())
        except (OSError, TypeError, AttributeError) as exc:
            raise MqttTransportRefused('cannot verify pinned Paho MID lifecycle') from exc
        if source_hash != '5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a':
            raise MqttTransportRefused('unsupported Paho MID lifecycle source identity')

        import ssl

        api = mqtt.Client
        if self._config.protocol == MQTT_VERSION_5:
            try:
                client = api(mqtt.CallbackAPIVersion.VERSION2,
                             client_id=self._config.client_id,
                             protocol=mqtt.MQTTv5)
            except (AttributeError, TypeError):
                client = api(client_id=self._config.client_id, protocol=mqtt.MQTTv5)
        else:
            try:
                client = api(mqtt.CallbackAPIVersion.VERSION2,
                             client_id=self._config.client_id,
                             protocol=mqtt.MQTTv311)
            except (AttributeError, TypeError):
                client = api(client_id=self._config.client_id, protocol=mqtt.MQTTv311)

        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        # The pinned CA, and ONLY the pinned CA. Loading the system store here would
        # reintroduce the trust this bundle exists to replace.
        context.load_verify_locations(cafile=self._config.ca_cert)
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        if self._config.certfile and self._config.keyfile:
            context.load_cert_chain(certfile=self._config.certfile,
                                    keyfile=self._config.keyfile)
        client.tls_set_context(context)
        if self._config.username is not None:
            client.username_pw_set(self._config.username, self._config.password)

        connect_properties = None
        if self._config.protocol == MQTT_VERSION_5:
            try:
                from paho.mqtt.packettypes import PacketTypes
                from paho.mqtt.properties import Properties
                connect_properties = Properties(PacketTypes.CONNECT)
                connect_properties.SessionExpiryInterval = \
                    int(self._config.session_expiry_s)
            except Exception:                         # noqa: BLE001
                connect_properties = None

        # Bound reconnect socket establishment; the network owner is the only
        # thread that drives the Paho public network loop after connect.
        client.connect_timeout = 5.0
        client.on_connect = self._on_connect
        client.on_message = self._on_message
        client.on_publish = self._on_publish
        client.on_subscribe = self._on_subscribe
        client.on_disconnect = self._on_disconnect

        self._client = client
        try:
            if self._config.protocol == MQTT_VERSION_5:
                client.connect(self._config.host, int(self._config.port),
                               keepalive=30,
                               clean_start=self._config.clean_start,
                               properties=connect_properties)
            else:
                # ``clean_start`` is an MQTT 5 CONNECT property and paho REJECTS it
                # outright for a 3.1.1 client ("Clean start only applies to MQTT
                # V5"), regardless of value. Forwarding it made every 3.1.1
                # connection fail for a reason unrelated to the semantics under
                # test. On 3.1.1 the equivalent is ``clean_session``, whose paho
                # default (True) is what a fresh gateway connection wants and whose
                # session behaviour this adapter does not claim for 3.1.1 anyway.
                client.connect(self._config.host, int(self._config.port),
                               keepalive=30)
        except Exception as exc:                      # noqa: BLE001
            self._connect_error = f'{type(exc).__name__}: {exc}'
            raise MqttTransportUnavailable(
                f'the broker at {self._config.host}:{self._config.port} could not be '
                f'reached: {self._connect_error}') from exc
        from iot.f04_mqtt_lifecycle import MqttNetworkOwner
        self._network_owner = MqttNetworkOwner(client)
        self._network_owner.start()

        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if self._connected or self._connect_error:
                break
            time.sleep(0.02)
        if self._connect_error:
            self._network_owner.close()
            raise MqttTransportRefused(
                f'the broker refused the connection: {self._connect_error}')
        if not self._connected:
            self._network_owner.close()
            raise MqttTransportUnavailable(
                'the broker did not complete a connection within the timeout')
        return {
            'connected': True,
            'host': self._config.host,
            'port': self._config.port,
            'protocol': self._config.protocol,
            'protocol_semantics': self.protocol_semantics,
            'session_present': self._session_present,
            'clean_start_requested': self._config.clean_start,
            'session_expiry_s': self._config.session_expiry_s,
            'session_semantics_note': (
                'MQTT 5: session_present is the broker\'s decision; a False value '
                'means the session was NOT resumed and a reconnect must not be '
                'reported as one. MQTT 3.1.1 has no Session Expiry Interval, so on '
                '3.1.1 this adapter does not claim session persistence at all'),
            'negotiated': dict(self._negotiated),
            'network_facing': True,
            'client_instance_id': self._client_instance_id,
        }

    def _fail_pending_pubacks(self, reason: str) -> None:
        with self._publish_ack_lock:
            for mid, ev in list(self._ack_events.items()):
                self._ack_retired.add(mid)
                self._ack_errors.setdefault(mid, reason)
                ev.set()

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if self._closed or self._callbacks_retired:
            return
        if self._connect_started and client is not self._client:
            return
        code = int(getattr(reason_code, 'value', reason_code) or 0)
        if code != 0:
            self._connect_error = f'CONNACK reason code {code}'
            return
        self._connect_count += 1
        self._connected = True
        session_present = getattr(flags, 'session_present', None)
        if session_present is None and isinstance(flags, dict):
            session_present = flags.get('session present')
        self._session_present = bool(session_present)
        self._protocol = self._config.protocol
        if self._connect_count > 1 and not self._session_present:
            # On a live reconnect, session_present=False means the broker did
            # not resume the prior session. Retire and fail closed any pending
            # in-flight PUBACK/SUBACK waiters, pause further reconnect loops,
            # and disconnect immediately via Paho's public API so Paho does not
            # retransmit stale unacknowledged QoS 1 messages onto a brand-new
            # empty broker session and unsafe continuation is refused.
            self._session_continuity_lost = True
            self._connected = False
            self._fail_pending_pubacks('broker did not resume session on reconnect')
            self._cancel_suback_waiters('broker did not resume session on reconnect')
            owner = self._network_owner
            if owner is not None:
                owner.pause_reconnect()
            if client is not None:
                try:
                    client.disconnect()
                except Exception:                     # noqa: BLE001 - best-effort fail-closed disconnect
                    pass
        # Record what the TLS session actually negotiated, not what was requested.
        try:
            sock = client.socket()
            if sock is not None:
                self._negotiated = {
                    'tls_version': sock.version(),
                    'cipher': (sock.cipher() or [None])[0],
                    'has_peer_certificate': bool(sock.getpeercert()),
                }
        except Exception:                             # noqa: BLE001 - evidence only
            self._negotiated = {}

    def _on_disconnect(self, client, userdata, *args):
        if self._callbacks_retired:
            return
        if self._connect_started and client is not self._client:
            return
        self._connected = False
        if client is self._client:
            self._cancel_suback_waiters('connection closed before SUBACK')

    def _cancel_suback_waiters(self, reason: str = 'connection closed before SUBACK'):
        with self._suback_lock:
            for mid, waiter in self._suback_waiters.items():
                self._suback_retired.add(mid)
                waiter['error'] = reason
                waiter['event'].set()
            self._suback_waiters.clear()

    def subscribe(self, topic: str, *, qos: int = 1, timeout_s: float = 10.0) -> dict:
        """Subscribe and report the ACTUAL SUBACK outcome.

        A granted QoS is not proof that the subscription can see what it should: ACLs
        can drop messages the broker still sets a SUBACK for. Callers must therefore
        prove reachability with a real publish (see the integration evidence), never
        with the SUBACK alone.
        """
        self._refuse_unsatisfiable_forwarding(f'subscribe {topic!r}')
        if self._client is None:
            raise MqttTransportUnavailable('not connected')
        if self._closed:
            raise MqttTransportUnavailable('the MQTT transport is closed')
        if self._session_continuity_lost:
            raise MqttTransportUnavailable(
                'broker session continuity lost on reconnect; unsafe continuation refused')
        if self._connect_started and not self._connect_finished.is_set():
            raise MqttTransportUnavailable('connection is still being established')
        waiter = {'event': threading.Event(), 'result': None, 'error': None}

        def subscribe_and_register():
            if self._closed:
                raise MqttTransportUnavailable('the MQTT transport is closed')
            if self._session_continuity_lost:
                raise MqttTransportUnavailable(
                    'broker session continuity lost on reconnect; unsafe continuation refused')
            # The owner serializes subscription issuance. Pending waiters may
            # concurrently time out and move into retired, but their combined
            # count cannot grow before this call allocates a new MID. A full
            # ambiguous/in-flight space must not issue another SUBSCRIBE.
            with self._suback_lock:
                if len(self._suback_retired) + len(self._suback_waiters) >= 65535:
                    raise MqttTransportUnavailable('subscription MID space exhausted before subscribe')
            self._reserve_mid_issuance(publication=False)
            result, mid = self._client.subscribe(topic, qos=qos)
            if result != 0:
                if mid is not None:
                    with self._suback_lock:
                        self._suback_retired.add(mid)
                raise MqttTransportRefused(f'subscribe failed with code {result}')
            if mid is None:
                raise MqttTransportUnavailable('subscribe returned no packet id')
            # No network loop can process SUBACK until this owner call returns.
            with self._suback_lock:
                if self._closed:
                    self._suback_retired.add(mid)
                    raise MqttTransportUnavailable('transport closed during subscribe')
                if mid in self._suback_retired or mid in self._suback_waiters:
                    self._suback_retired.add(mid)
                    previous = self._suback_waiters.pop(mid, None)
                    if previous is not None:
                        previous['error'] = 'ambiguous reused subscription MID'
                        previous['event'].set()
                    raise MqttTransportUnavailable('ambiguous reused subscription MID')
                self._suback_waiters[mid] = waiter
            return mid

        from iot.f04_mqtt_lifecycle import LifecycleStopped
        try:
            mid = self._network_owner.call(subscribe_and_register)
        except LifecycleStopped as exc:
            raise MqttTransportUnavailable('network owner stopped before subscribe') from exc
        received = waiter['event'].wait(timeout_s)
        with self._suback_lock:
            if self._suback_waiters.get(mid) is waiter:
                self._suback_waiters.pop(mid)
                if not received:
                    # A future late ACK must never satisfy a reused MID.
                    self._suback_retired.add(mid)
            granted = waiter['result']
            error = waiter['error']
        if error:
            raise MqttTransportUnavailable(error)
        if not received or granted is None:
            raise MqttTransportUnavailable('no SUBACK arrived within the timeout')
        if granted < 0:
            raise MqttTransportUnavailable('invalid SUBACK reason')
        if granted >= 0x80:
            self._suback_rejections.append((topic, granted))
            raise MqttTransportRefused(
                f'the broker rejected the subscription to {topic!r} with SUBACK '
                f'code {granted}')
        self._subscribed_topics.append(topic)
        return {'topic': topic, 'granted_qos': granted, 'mid': mid,
                'suback_is_not_reachability': True}

    def _on_subscribe(self, client, userdata, mid, reason_codes, properties=None):
        if self._closed or self._callbacks_retired or client is not self._client:
            return
        try:
            codes = list(reason_codes)
            granted = int(getattr(codes[0], 'value', codes[0]))
        except Exception:                             # noqa: BLE001
            granted = -1
        with self._suback_lock:
            waiter = self._suback_waiters.get(mid)
            if waiter is not None and mid not in self._suback_retired:
                waiter['result'] = granted
                waiter['event'].set()

    # ------------------------------------------------------------------ #
    # Inbound
    # ------------------------------------------------------------------ #
    def _on_message(self, client, userdata, msg):
        if self._closed or self._callbacks_retired:
            return
        if self._connect_started and client is not self._client:
            return
        message = ReceivedMessage(
            topic=msg.topic,
            payload=bytes(msg.payload),
            qos=msg.qos,
            retain=bool(msg.retain),
            properties=getattr(msg, 'properties', None),
            received_at_utc=self._now_iso(),
            dup=bool(getattr(msg, 'dup', False)),
            mid=getattr(msg, 'mid', None),
        )
        # Evidence is assembled from the CONNECTION that published, not from this
        # message's content. The adapter cannot know the publisher's TLS subject by
        # inspecting a packet; it is reported by the broker out-of-band and consumed
        # here. When it is unavailable the message is still queued -- but it will be
        # refused at principal derivation, because no attested context exists.
        evidence, connection_id = self._publisher_evidence(message)
        with self._lock:
            self._queue.append((message, evidence, connection_id))

    def _publisher_evidence(self, message):
        """Publisher evidence supplied by the broker, or evidence-of-nothing.

        The broker's authentication report is not carried in the MQTT packet. In this
        deployment it is delivered by the verifier bridge out-of-band (see
        ``scripts/f04_broker``); when it is absent we hand over evidence that says
        so, and ``BrokerVerifier.verify`` refuses it. We never synthesize ``True``.
        """
        bridge = getattr(self._verifier, 'publisher_decision', None)
        if bridge is None:
            return (TransportEvidence(broker_authenticated=None, tls_peer_subject=None,
                                      connection_id='', broker_instance='',
                                      mutual_tls=False), '')
        return bridge(message)

    def _now_iso(self) -> str:
        value = self._clock()
        if isinstance(value, str):
            return value
        if isinstance(value, datetime):
            return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
        raise MqttTransportRefused('the adapter clock returned an unusable instant')

    def receive(self, *, timeout_s: float | None = None,
                deliver_on=None) -> Optional[TransportDelivery]:
        """Return at most one delivery, converting evidence into a principal.

        Conversion goes through ``BrokerVerifier.verify`` -- the adapter cannot
        produce an ``AuthenticatedPrincipalContext`` any other way, which is what
        keeps the adapter from being an authenticator.
        """
        deadline = None if timeout_s is None else time.monotonic() + timeout_s
        while True:
            with self._lock:
                item = self._queue.pop(0) if self._queue else None
            if item is not None:
                return self._convert(*item, deliver_on=deliver_on)
            if deadline is not None and time.monotonic() >= deadline:
                return None
            if self._closed:
                raise TransportUnavailable('the MQTT transport is closed')
            time.sleep(0.02)

    # ------------------------------------------------------------------ #
    # CP02-R2: broker-origin forwarding envelope
    # ------------------------------------------------------------------ #
    def _read_trusted_envelope(self, message: ReceivedMessage) -> dict:
        """Decode a broker-produced forwarding envelope, or refuse it.

        A subscriber's TLS session identifies the SUBSCRIBER. It says nothing about
        who published the message it received, so no amount of local TLS observation
        can establish publisher identity. The broker plugin closes that gap: it moves
        every matching publish into a server-owned namespace and wraps it in an
        envelope whose publisher field is read from the broker's own authenticated
        connection context. This method is the receiving half of that hop.

        Refusals are deliberate and named, because "cannot tell who published" must
        never degrade into "assume the subscriber":
        """
        import base64
        import json

        topic = message.topic
        if not topic.startswith(self._config.trusted_prefix):
            raise MqttTransportRefused(
                f'the delivery on {topic!r} is outside the trusted forwarding '
                f'namespace {self._config.trusted_prefix!r}; a message that did not '
                f'pass the broker forwarding hop has no broker-attested publisher')
        try:
            envelope = json.loads(message.payload.decode('utf-8'))
        except (UnicodeDecodeError, ValueError) as exc:
            raise MqttTransportRefused(
                f'the trusted envelope on {topic!r} is not valid JSON: {exc}') from exc
        if not isinstance(envelope, dict):
            raise MqttTransportRefused(
                f'the trusted envelope on {topic!r} is not an object')

        publisher = envelope.get('f04_publisher')
        if envelope.get('f04_authenticated') is not True or not isinstance(publisher, str) \
                or not publisher:
            # Fail closed: an envelope the broker did not authenticate carries no
            # publisher, and inventing one would be exactly the reconstruction this
            # mechanism exists to replace.
            raise MqttTransportRefused(
                f'the trusted envelope on {topic!r} carries no broker-authenticated '
                f'publisher; an unauthenticated forward is not an observation')
        source_topic = envelope.get('f04_source_topic')
        if not isinstance(source_topic, str) or not source_topic:
            raise MqttTransportRefused(
                f'the trusted envelope on {topic!r} names no original source topic, '
                f'so the bytes cannot be bound to the topic the publisher used')
        if topic != self._config.trusted_prefix + source_topic:
            raise MqttTransportRefused(
                f'the trusted envelope on {topic!r} claims source topic '
                f'{source_topic!r}, which does not correspond to the forwarded '
                f'topic; a mismatched envelope is treated as forged')
        try:
            raw = base64.b64decode(envelope['f04_payload_b64'], validate=True)
        except (KeyError, ValueError, TypeError) as exc:
            raise MqttTransportRefused(
                f'the trusted envelope on {topic!r} carries no decodable payload: '
                f'{exc}') from exc
        declared = envelope.get('f04_payload_len')
        if declared is not None and declared != len(raw):
            raise MqttTransportRefused(
                f'the trusted envelope on {topic!r} declares {declared} payload bytes '
                f'but carries {len(raw)}; a length mismatch means the bytes were '
                f'altered after forwarding')
        return {'publisher': publisher, 'source_topic': source_topic,
                'payload': raw,
                'client_id_caller_selected':
                    envelope.get('f04_client_id_caller_selected'),
                'qos': envelope.get('f04_qos'), 'retain': envelope.get('f04_retain')}

    # ------------------------------------------------------------------ #
    # Transport-layer RAW evidence
    # ------------------------------------------------------------------ #
    def receive_authenticated_raw(self, *, timeout_s: float | None = None
                                  ) -> Optional[dict]:
        """Return the exact authenticated bytes and topic, WITHOUT classifying them.

        **This is a transport-layer observation bound, not a delivery.**

        Why it has to exist. Three historical trust controls exercise properties that
        are established strictly *before* application classification:

        * A3 / A3b — an attestation is bound to one message: these exact bytes and this
          exact source topic. The property is about the ATTESTATION, not about whether
          the bytes happen to be valid F01.
        * T5 — the carrier must preserve bytes a text pipeline would mangle (NUL, high
          bytes, CRLF).

        Those controls published non-F01 payloads, so the C01 classifier refused them
        inside ``receive`` before the property under test could be exercised at all.
        Central's ruling is that separation of concerns must be preserved, not that
        validation should be relaxed.

        What this returns, and what it therefore cannot do:

        * it performs the SAME broker-path refusals as ``receive``: trusted namespace,
          authenticated publisher in the envelope, source-topic correspondence, payload
          length, decodable payload, and the verifier's publisher decision. None of
          those are skipped;
        * it performs NO application classification and returns no ``delivery_kind``;
        * it returns a plain mapping, not a :class:`TransportDelivery`. There is
          therefore no ``delivery_kind`` for a caller to supply, and no object the
          runtime or gateway will accept — :class:`Gateway` requires a real
          ``TransportDelivery``. Evidence obtained here is inert until a conforming
          delivery exists, which only ``receive`` can produce, which always classifies.

        A malformed or unauthenticated message is refused here exactly as before, so
        nothing about this path can widen what is admissible.
        """
        if self._config.trusted_prefix:
            deadline = None if timeout_s is None else time.monotonic() + timeout_s
            while True:
                with self._lock:
                    item = self._queue.pop(0) if self._queue else None
                if item is not None:
                    message, evidence, _connection_id = item
                    envelope = self._read_trusted_envelope(message)
                    decision = self._verifier.publisher_decision_for(
                        publisher=envelope['publisher'],
                        source_topic=envelope['source_topic'],
                        retain=envelope['retain'],
                        received_at_utc=message.received_at_utc)
                    # The verifier still decides whether this publisher may appear on
                    # this topic in this environment. ``publisher_decision_for`` RAISES
                    # ``EvidenceRefused`` for an unenrolled publisher or a retained
                    # replay -- it does not return a verdict flag -- so reaching the
                    # next line is itself the acceptance. Reading a non-existent
                    # ``accepted`` key would have refused every message.
                    return {
                        'raw_payload': envelope['payload'],
                        'observed_topic': envelope['source_topic'],
                        'publisher': envelope['publisher'],
                        'broker_authenticated': True,
                        'delivered_at_utc': message.received_at_utc,
                        # The verifier's own publisher decision, so a caller can obtain
                        # an attested context for these exact bytes WITHOUT this method
                        # issuing one. Issuing is deliberately left to the caller's
                        # explicit call, so this boundary cannot mint authority as a
                        # side effect of being read.
                        'decision': decision,
                    }
                if deadline is not None and time.monotonic() >= deadline:
                    return None
                if self._closed:
                    raise TransportUnavailable('the MQTT transport is closed')
                time.sleep(0.02)
        raise MqttTransportRefused(
            'raw authenticated evidence requires the broker-forwarded trusted path; '
            'the subscriber-side path cannot name a publisher and has no raw-evidence '
            'boundary to offer')

    def _convert(self, message: ReceivedMessage, evidence: TransportEvidence,
                 connection_id: str, *, deliver_on=None) -> Optional[TransportDelivery]:
        """Turn one broker message into a gateway delivery, or refuse it.

        The nonce is NOT supplied by the device. It is requested from the verifier for
        this connection and presented alongside the broker's decision; a device that
        does not hold a live challenge cannot have its message converted, because the
        verifier will refuse the evidence.
        """
        if self._config.trusted_prefix:
            # CP02-R2: the broker-origin path. Publisher identity comes from the
            # envelope the BROKER produced, not from anything this subscriber can
            # observe. The evidence is then built from that broker-derived
            # publisher rather than from this connection's TLS peer subject, which
            # would name the subscriber -- a different entity entirely.
            return self._convert_trusted(message, evidence, deliver_on=deliver_on)
        if self._config.require_trusted_forwarding:
            # CP03 A2. The integrated runtime must never fall back to reconstructing
            # the publisher from the subscriber's own session: that reconstruction
            # cannot distinguish "device-one published this" from "we connected on
            # behalf of device-one", which is exactly the CP02-R1 defect. A missing
            # forwarding configuration is a refusal, not a degradation.
            raise MqttTransportRefused(
                f'refusing to receive {message.topic!r}: no trusted forwarding '
                f'namespace is configured on this transport and the integrated '
                f'runtime requires broker-origin publisher identity. Subscriber-side '
                f'reconstruction is not an acceptable substitute')
        if not connection_id:
            # No broker-attributable publisher for this delivery. Most commonly a
            # RETAINED message replayed to a fresh subscriber: nothing published it
            # in this connection's lifetime, so the broker has no authenticated
            # subject to name. Refusing is the only honest outcome -- a retained
            # device message is not a live observation.
            raise MqttTransportRefused(
                f'the broker could not attest a publisher for {message.topic!r}: '
                f'the delivery has no live authenticated connection '
                f'(retain={message.retain}); a retained or unattributable message '
                f'is not a live observation')
        challenge = self._verifier.issue_challenge(connection_id=connection_id)
        try:
            verified = self._verifier.verify(
                evidence, nonce=challenge['nonce'],
                presented_connection_id=evidence.connection_id)
        except EvidenceRefused as exc:
            raise MqttTransportRefused(
                f'the broker could not attest a publisher for {message.topic!r}: '
                f'{exc}') from exc
        delivery_kind = deliver_on or 'telemetry'
        return TransportDelivery(
            raw_payload=message.payload,
            principal_context=verified.context,
            observed_topic=message.topic,
            delivered_at_utc=message.received_at_utc,
            delivery_kind=delivery_kind,
            client_id=None,
            user_properties={},
            message_expiry_s=message.expiry_s_remaining(),
        )

    def _classify_forwarded(self, *, payload: bytes, source_topic: str,
                            node_id: str) -> str:
        """Name the application kind of one broker-forwarded payload.

        C01: without this the transport labelled *every* forwarded uplink
        ``'telemetry'``, so an ACK or a result was structurally misclassified before
        the runtime ever saw it. The runtime's routing is correct; the kind it routes
        on was not.

        The kind is taken from :func:`iot.f01_contracts.validate_message` -- the same
        accepted v3 structural validator the gateway uses -- and requires that the
        payload be *structurally valid* under the accepted F01 v3 contract and be an
        up-direction frame whose ``stream`` is its ``kind``.

        This function deliberately does NOT decide node identity. Identity is enforced
        by the gateway, which returns a *recorded* refusal and leaves the durable
        ingress untouched when a frame speaks for a node its publisher is not enrolled
        as. An exception raised here is not a refusal: the runtime treats it as a
        failed ingress worker and stops the whole loop. Duplicating the identity rule
        here would therefore turn one impostor frame into a denial of service for
        every honest node -- which is exactly what the G3 identity control caught
        when this function tried it.

        A payload that cannot be validated keeps no fabricated kind: this raises, and
        the receive path refuses the delivery. Absence of a valid classification is
        not ``'telemetry'``.
        """
        try:
            validated = validate_message(
                payload, expected_deployment=Deployment('simulation', self._environment),
                expected_protocol_version=PROTOCOL_VERSION_V3)
        except ContractRejected as exc:
            raise MqttTransportRefused(
                f'a forwarded payload on {source_topic!r} is not a structurally valid '
                f'F01 v3 message, so its application kind cannot be established and '
                f'will not be guessed: {exc}') from exc

        # An uplink must be an up-direction frame whose stream is its kind.
        if validated.direction != 'up' or validated.stream != validated.kind:
            raise MqttTransportRefused(
                f'a forwarded frame on {source_topic!r} is direction '
                f'{validated.direction!r} / stream {validated.stream!r}; the uplink '
                f'carries up-direction frames whose stream is their kind')

        # Node identity is the gateway's rule, not the classifier's (see docstring).
        expected_topic = _UP_TOPIC_TEMPLATE.format(node_id=node_id)
        if source_topic != expected_topic:
            raise MqttTransportRefused(
                f'a frame for node {node_id!r} arrived on {source_topic!r}; the '
                f'server-owned uplink for that node is {expected_topic!r}')
        return validated.kind

    def _convert_trusted(self, message: ReceivedMessage, evidence: TransportEvidence,
                         *, deliver_on=None) -> Optional[TransportDelivery]:
        """Convert a broker-forwarded envelope into a delivery.

        ``evidence`` here describes THIS SUBSCRIBER's connection and is deliberately
        not used to name the publisher. The publisher named below came from the
        broker's own authenticated connection context for the publishing client.
        """
        envelope = self._read_trusted_envelope(message)
        # The verifier is still consulted, but on the broker-derived publisher, so a
        # principal that is not enrolled server-side is refused exactly as before.
        decision = self._verifier.publisher_decision_for(
            publisher=envelope['publisher'],
            source_topic=envelope['source_topic'],
            retain=envelope['retain'],
            received_at_utc=message.received_at_utc)
        try:
            verified = self._verifier.verify_broker_forward(
                decision, payload=envelope['payload'])
        except EvidenceRefused as exc:
            raise MqttTransportRefused(
                f'the broker forwarded a publisher for {envelope["source_topic"]!r} '
                f'that this boundary will not accept: {exc}') from exc
        delivery = TransportDelivery(
            raw_payload=envelope['payload'],
            principal_context=verified.context,
            observed_topic=envelope['source_topic'],
            delivered_at_utc=message.received_at_utc,
            # C01: the kind comes from the validated F01 message plus the node the
            # broker's own envelope attributes, never from a default. ``verified.mapping``
            # is the enrollment the verifier resolved for this broker-named publisher,
            # so its node_id is server-owned, not device-supplied.
            # CP03 CP03: ``deliver_on`` is a TEST-BOUNDARY selector for the
            # subscriber-side path only. It must never be able to stand in for
            # classification on the broker-forwarded path, because that would let a
            # caller choose the application kind of a message it did not validate and
            # bypass F01 structural validation entirely. Classification is always
            # performed here.
            delivery_kind=self._classify_forwarded(
                payload=envelope['payload'],
                source_topic=envelope['source_topic'],
                node_id=verified.mapping.node_id),
            client_id=None,
            user_properties={},
            message_expiry_s=message.expiry_s_remaining(),
        )
        # CP03 A3: the attestation was issued for these exact application bytes and
        # this exact source topic. The delivery is what the gateway must present at
        # redemption; it is returned here rather than stashed on the (frozen)
        # context, so the binding is checked against the message actually consumed.
        return delivery

    # ------------------------------------------------------------------ #
    # Outbound
    # ------------------------------------------------------------------ #
    def dispatch(self, frame: OutboundFrame, *,
                 timeout_s: float | None = None, handoff_context=None,
                 _sender_adapter=None) -> DispatchResult:
        """Publish one frame and report what the BROKER did with it."""
        if self._closed:
            raise TransportUnavailable('the MQTT transport is closed')
        if self._session_continuity_lost:
            raise MqttPrePublishRefused(
                'broker session continuity lost on reconnect; unsafe continuation refused')
        if self._client is None:
            raise TransportUnavailable('the MQTT transport is not connected')
        if self._connect_started and not self._connect_finished.is_set():
            raise TransportUnavailable('connection is still being established')
        if not isinstance(frame, OutboundFrame):
            raise MqttTransportRefused('dispatch requires an OutboundFrame')

        # Direct low-level clients may not publish to the effecting namespace
        # under a non-command label or publish a command without the gateway.
        effecting = frame.delivery_kind == 'command' or frame.topic.startswith('agrisense/down/')
        if effecting:
            if self._config.diagnostic_only:
                raise MqttTransportRefused('diagnostic transport cannot publish an effecting frame')
        elif self._network_owner is not None:
            if not self._config.diagnostic_only or not frame.topic.startswith('f04/diagnostic/'):
                raise MqttTransportRefused('non-command publication requires isolated diagnostic namespace')

        properties = None
        expiry = frame.message_expiry_s
        if frame.delivery_kind == 'command' and (expiry is None or not frame.expires_at_utc):
            raise MqttPrePublishRefused('command requires relative and absolute expiry')
        if expiry is not None:
            if self._config.protocol != MQTT_VERSION_5:
                raise MqttPrePublishRefused(
                    'this adapter is speaking MQTT 3.1.1, which has no message '
                    'expiry property; the frame will not be sent without it')
            if frame.expires_at_utc is not None:
                # Recompute at the last pre-publication boundary and never increase
                # the lifetime originally supplied by the issuing gateway.
                try:
                    refreshed = OutboundFrame.for_command(
                        raw_payload=frame.raw_payload, topic=frame.topic,
                        expires_at_utc=frame.expires_at_utc, now_utc=self._now_iso())
                    expiry = min(expiry, refreshed.message_expiry_s)
                except Exception as exc:
                    raise MqttPrePublishRefused('absolute expiry is invalid or expired') from exc
            if type(expiry) is not int or not 1 <= expiry <= 0xffffffff:
                raise MqttPrePublishRefused('MQTT5 expiry must fit a positive four-byte integer')
            try:
                from paho.mqtt.properties import Properties
                from paho.mqtt.packettypes import PacketTypes
                properties = Properties(PacketTypes.PUBLISH)
                properties.MessageExpiryInterval = expiry
                if properties.MessageExpiryInterval != expiry:
                    raise ValueError('expiry property did not retain its value')
                # Exercise the same encoder before publish, so property encoding
                # failures are provably before the network invocation.
                properties.pack()
            except Exception as exc:
                raise MqttPrePublishRefused('MQTT5 expiry property unavailable') from exc

        if effecting:
            from iot.f04_sender_fence import authorize
            authorize(self, _sender_adapter, frame)

        event = threading.Event()
        from contextlib import nullcontext
        # The optional gateway-owned boundary orders authority changes through
        # the actual publish invocation, not through the potentially long PUBACK wait.
        def refresh_expiry_at_publish():
            nonlocal expiry
            # Queueing behind the public network loop can take arbitrarily long.
            # Never use an expiry computed before that wait at the wire boundary.
            if properties is not None and frame.expires_at_utc is not None:
                try:
                    refreshed = OutboundFrame.for_command(
                        raw_payload=frame.raw_payload, topic=frame.topic,
                        expires_at_utc=frame.expires_at_utc, now_utc=self._now_iso())
                    expiry = min(expiry, refreshed.message_expiry_s)
                    properties.MessageExpiryInterval = expiry
                    properties.pack()
                except Exception as exc:
                    raise MqttPrePublishRefused('absolute expiry is invalid or expired') from exc

        publish_invoked = False

        def publish_and_register():
            nonlocal publish_invoked
            if self._session_continuity_lost:
                raise MqttPrePublishRefused(
                    'broker session continuity lost on reconnect; unsafe continuation refused')
            # Exclusive caller handoff: the network worker is parked until
            # publication and ACK registration both complete. No incoming
            # packet processing can overtake waiter registration.
            if effecting:
                authorize(self, _sender_adapter, frame)
            refresh_expiry_at_publish()
            # The network owner serializes issuance; a previous waiter may move
            # from active to retired concurrently but cannot increase their sum.
            # Do not invoke Paho when no MID can be correlated safely.
            with self._publish_ack_lock:
                if len(self._ack_retired) + len(self._ack_events) >= 65535:
                    raise MqttPrePublishRefused('publication MID space exhausted before publish')
            self._reserve_mid_issuance(publication=True)
            publish_invoked = True
            info = self._client.publish(frame.topic, payload=frame.raw_payload,
                                        qos=1, retain=False, properties=properties)
            with self._publish_ack_lock:
                register_puback(info)
            return info

        def register_puback(info):
            # Called under the publish ACK lock before network processing resumes.
            # A timed-out MID is retired for this client: a late PUBACK must not
            # complete another dispatch after Paho eventually wraps its MID space.
            mid = info.mid
            if info.rc != 0:
                self._ack_retired.add(mid)
                raise MqttTransportUnavailable(f'publish returned rc={info.rc}; transmission may be indeterminate')
            if mid in self._ack_retired or mid in self._ack_events:
                self._ack_retired.add(mid)
                previous = self._ack_events.get(mid)
                if previous is not None:
                    self._ack_errors[mid] = 'ambiguous reused publication MID'
                    previous.set()
                raise MqttTransportUnavailable('ambiguous reused publication MID; transmission may be indeterminate')
            self._ack_events[mid] = event

        if self._network_owner is None:
            # Isolated test doubles never call connect().
            with handoff_context if handoff_context is not None else nullcontext():
                with self._publish_ack_lock:
                    if self._session_continuity_lost:
                        raise MqttPrePublishRefused(
                            'broker session continuity lost on reconnect; unsafe continuation refused')
                    if effecting:
                        authorize(self, _sender_adapter, frame)
                    refresh_expiry_at_publish()
                    if len(self._ack_retired) + len(self._ack_events) >= 65535:
                        raise MqttPrePublishRefused('publication MID space exhausted before publish')
                    self._reserve_mid_issuance(publication=True)
                    publish_invoked = True
                    info = self._client.publish(frame.topic, payload=frame.raw_payload,
                                                qos=1, retain=False, properties=properties)
                    register_puback(info)
        else:
            # Network ownership is ready before the caller reads authority. The
            # caller publishes exclusively while the network worker is parked.
            from iot.f04_mqtt_lifecycle import LifecycleStopped
            try:
                with self._network_owner.reserve_publication() as reservation:
                    with handoff_context if handoff_context is not None else nullcontext():
                        info = reservation.call(publish_and_register)
            except LifecycleStopped as exc:
                if not publish_invoked:
                    raise MqttPrePublishRefused(str(exc)) from exc
                raise

        wait_for = 10.0 if timeout_s is None else timeout_s
        received = event.wait(wait_for)
        with self._publish_ack_lock:
            reason = self._ack_results.pop(info.mid, None)
            error = self._ack_errors.pop(info.mid, None)
            self._ack_events.pop(info.mid, None)
            if not received:
                self._ack_retired.add(info.mid)
        if error:
            raise MqttTransportUnavailable(error + '; transmission may be indeterminate')
        if not received:
            # The broker never acknowledged. Whether the bytes left is UNKNOWN; the
            # caller must treat this as interrupted, not as a clean refusal.
            raise MqttTransportUnavailable(
                'no PUBACK arrived before the timeout; transmission is indeterminate')
        if self._config.protocol == MQTT_VERSION_5:
            # VERSION2 callback supplies the PUBACK reason. Absence (including a
            # legacy callback) cannot prove broker acceptance; negative PUBACK is
            # also never a pre-publish refusal or permission to retry.
            code = getattr(reason, 'value', None)
            if not isinstance(code, int) or code >= 128:
                raise MqttTransportUnavailable(
                    'PUBACK missing or reports rejection; publication is not accepted')

        self._sent.append({'topic': frame.topic, 'delivery_kind': frame.delivery_kind,
                           'message_expiry_s': expiry,
                           'wire_sha256': _sha256(frame.raw_payload),
                           'mid': info.mid,
                           'protocol': self._config.protocol})
        return DispatchResult(outcome='dispatched', reason='',
                              transport_reference=str(info.mid),
                              delivered_at_utc=self._now_iso())

    def _on_publish(self, client, userdata, mid, *args):
        # Live callbacks must belong to this exact Paho client; test doubles
        # that never connect retain their existing synthetic callback path.
        if self._closed or self._callbacks_retired:
            return
        if self._connect_started and client is not self._client:
            return
        with self._publish_ack_lock:
            event = self._ack_events.get(mid)
            if event is not None and mid not in self._ack_retired:
                self._ack_results[mid] = args[0] if args else None
                event.set()

    # ------------------------------------------------------------------ #
    def close(self) -> None:
        with self._connect_guard:
            self._closed = True
            started = self._connect_started
        self._cancel_suback_waiters()
        self._fail_pending_pubacks('transport closed before PUBACK')
        deadline = time.monotonic() + 6.0
        if started and not self._connect_finished.wait(6.0):
            # The connect attempt may still finish later, where it must see
            # _closed and close its owner. No replacement safety is inferred.
            raise MqttTransportUnavailable('connection did not stop within close deadline')
        if self._network_owner is not None:
            self._network_owner.close(timeout=max(0.0, deadline - time.monotonic()))
        elif self._client is not None:
            try:
                self._client.disconnect()
                self._client.loop_stop()
            except Exception:                         # noqa: BLE001
                pass
        # Retire all callbacks on this client instance once the network owner
        # has terminated so no stale callback can fire into this or a later owner.
        self._callbacks_retired = True
        if self._client is not None:
            for attr in ('on_connect', 'on_disconnect', 'on_message',
                         'on_publish', 'on_subscribe'):
                try:
                    setattr(self._client, attr, None)
                except Exception:                     # noqa: BLE001
                    pass
        with self._lock:
            self._queue.clear()
        from iot.f04_sender_fence import is_bound, release_after_closed
        if is_bound(self):
            # The public Paho socket accessor lets us close an outstanding
            # connected socket after the exclusive network owner has stopped.
            # This cannot retract bytes already accepted by the broker/kernel.
            import socket
            sock = self._client.socket()
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                sock.close()
                if sock.fileno() != -1:
                    raise MqttTransportUnavailable('sender socket did not close')
        release_after_closed(self)


class MqttTransportUnavailable(TransportUnavailable):
    """The broker could not be reached or did not acknowledge in time."""


def _sha256(payload: bytes) -> str:
    import hashlib
    return hashlib.sha256(payload).hexdigest()
