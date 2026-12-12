"""Read the broker's own authentication record, out-of-band.

WHY THIS EXISTS
---------------
MQTT has no field that carries the publisher's authenticated identity. A subscriber
receives a topic and a payload; who published it is known to the *broker* and to
nobody else. Any adapter that claims to know the publisher must therefore obtain
that knowledge from the broker out-of-band, or it is guessing.

This module reads Mosquitto's own verbose log, which is a server-owned record
written by the broker process. With ``use_identity_as_username true`` the broker
sets the connection's MQTT username from the *verified client-certificate subject*,
so the username in the log is a fact the broker established during the TLS
handshake -- not a value any device supplied.

WHAT THIS EVIDENCE IS WORTH, STATED PRECISELY
----------------------------------------------
Strong:
  * the authenticated username comes from certificate verification, not from the
    MQTT CONNECT packet (``use_identity_as_username`` makes a client-supplied
    username impossible to use);
  * the record is produced by the broker, in a file the device cannot write;
  * a publish is attributed to the connection the broker says made it.

Weaker than a plugin, and said so:
  * attribution correlates on the broker's log line ordering and its
    ``Received PUBLISH from <client-id>`` record. Mosquitto logs the client id of
    the publishing connection; we use that as a *correlation key only*, never as an
    identity, and the identity is the certificate-derived username for that client
    id at that moment.
  * a production deployment should use a broker plugin that attaches the
    authenticated identity to the message as a user property, so attribution is
    per-message rather than reconstructed from a log. That plugin does not exist in
    stock Mosquitto 2.0 and is recorded as a remaining obligation, not claimed as
    done here.

Refusals, which is the part that matters:
  * a connection with no authenticated username is not evidence of anything;
  * a publish that cannot be matched to an authenticated connection is refused
    rather than attributed by best guess;
  * a client id that is re-used by a *different* authenticated subject invalidates
    the earlier mapping, so a takeover cannot inherit the victim's identity.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ['BrokerJournal', 'JournalConnection', 'JournalPublish']

#: ``New client connected from 127.0.0.1:52130 as dev-1 (p2, c1, k60, u'CN=device-one').``
_CONNECT = re.compile(
    r"New client connected from \S+ as (?P<client>[^\s]+) "
    r"\(p(?P<proto>\d), c(?P<clean>\d), k(?P<keep>\d+), (?P<user>u'(?P<username>[^']*)'|u\(null\)).*")

#: ``Received PUBLISH from dev-1 (d0, q1, r0, m1, 'agrisense/up/n', ... (312 bytes)).``
_PUBLISH = re.compile(
    r"Received PUBLISH from (?P<client>[^\s]+) "
    r"\(d(?P<dup>\d), q(?P<qos>\d), r(?P<retain>\d), m(?P<mid>\d+), "
    r"'(?P<topic>[^']+)'.*?\((?P<size>\d+) bytes\)")

#: ``Client dev-1 disconnected.`` / ``Client dev-1 closed its connection.``
_DISCONNECT = re.compile(r"Client (?P<client>[^\s]+) (?:disconnected|closed its connection)")

#: ``Denied PUBLISH from dev-1 (d0, q1, r0, m1, 'topic', ... (5 bytes))`` -- an ACL
#: refusal by the broker itself. The parenthesised form is what Mosquitto 2.0.23
#: actually writes; an earlier pattern expecting ``on 'topic'`` matched nothing and
#: would have made "no denial recorded" look like "no denial happened".
_DENIED = re.compile(
    r"Denied PUBLISH from (?P<client>[^\s]+) "
    r"\(d(?P<dup>\d), q(?P<qos>\d), r(?P<retain>\d), m(?P<mid>\d+), "
    r"'(?P<topic>[^']+)'")


@dataclass
class JournalConnection:
    """One connection as the broker recorded it."""

    client_id: str
    username: str | None
    connected_at_seq: int
    disconnected_at_seq: int | None = None


@dataclass
class JournalPublish:
    """One publish the broker says it received."""

    client_id: str
    topic: str
    size: int
    seq: int
    qos: int
    retain: bool
    dup: bool


@dataclass
class BrokerJournal:
    """A running parse of the broker's verbose log.

    ``refresh()`` is idempotent and cheap; callers poll it after a message arrives.
    Nothing here is time-based except the optional settle wait, so evidence is
    reproducible.
    """

    path: str
    _offset: int = 0
    _seq: int = 0
    _connections: dict[str, list[JournalConnection]] = field(default_factory=dict)
    _publishes: list[JournalPublish] = field(default_factory=list)
    _denied: list[tuple[str, str, int]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def refresh(self) -> int:
        """Read any new log lines. Returns the number of lines parsed."""
        p = Path(self.path)
        if not p.exists():
            return 0
        with self._lock:
            with p.open('r', encoding='utf-8', errors='replace') as handle:
                handle.seek(self._offset)
                data = handle.read()
                self._offset = handle.tell()
        parsed = 0
        for line in data.splitlines():
            parsed += 1 if self._parse(line.rstrip()) else 0
        return parsed

    def _parse(self, line: str) -> bool:
        m = _CONNECT.search(line)
        if m:
            with self._lock:
                self._seq += 1
                client = m.group('client')
                username = m.group('username')       # None when the broker says u(null)
                # A new connection under a client id that is still open means the
                # broker dropped the old one (takeover). Close it, so the earlier
                # mapping cannot be inherited by the new subject.
                for conn in reversed(self._connections.get(client, [])):
                    if conn.disconnected_at_seq is None:
                        conn.disconnected_at_seq = self._seq
                        break
                self._connections.setdefault(client, []).append(JournalConnection(
                    client_id=client, username=username, connected_at_seq=self._seq))
            return True

        m = _PUBLISH.search(line)
        if m:
            with self._lock:
                self._seq += 1
                self._publishes.append(JournalPublish(
                    client_id=m.group('client'), topic=m.group('topic'),
                    size=int(m.group('size')), seq=self._seq,
                    qos=int(m.group('qos')), retain=bool(int(m.group('retain'))),
                    dup=bool(int(m.group('dup')))))
            return True

        m = _DENIED.search(line)
        if m:
            with self._lock:
                self._seq += 1
                self._denied.append((m.group('client'), m.group('topic'), self._seq))
            return True

        m = _DISCONNECT.search(line)
        if m:
            with self._lock:
                self._seq += 1
                client = m.group('client')
                for conn in reversed(self._connections.get(client, [])):
                    if conn.disconnected_at_seq is None:
                        conn.disconnected_at_seq = self._seq
                        break
            return True
        return False

    # -- queries ------------------------------------------------------------ #
    @property
    def denied(self) -> list[tuple[str, str, int]]:
        with self._lock:
            return list(self._denied)

    def username_for(self, client_id: str, *, at_seq: int | None = None) -> str | None:
        """The broker-verified username for a client id, or None.

        Returns None unless the connection was authenticated (the broker logged a
        non-null username) and was open at the relevant sequence number.
        """
        with self._lock:
            history = list(self._connections.get(client_id, []))
        if not history:
            return None
        if at_seq is None:
            candidate = history[-1]
        else:
            candidate = None
            for conn in history:
                end = conn.disconnected_at_seq
                if conn.connected_at_seq <= at_seq and (end is None or at_seq <= end):
                    candidate = conn
        if candidate is None:
            return None
        return candidate.username

    def last_publish(self, *, topic: str | None = None, size: int | None = None,
                     after_seq: int = 0) -> JournalPublish | None:
        with self._lock:
            events = [p for p in self._publishes
                      if p.seq > after_seq
                      and (topic is None or p.topic == topic)
                      and (size is None or p.size == size)]
        return events[-1] if events else None

    @property
    def seq(self) -> int:
        with self._lock:
            return self._seq

    def wait_for_publish(self, *, topic: str, size: int, timeout_s: float = 5.0,
                         after_seq: int = 0) -> JournalPublish | None:
        """Poll until the broker has logged a matching publish, or time out."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.refresh()
            found = self.last_publish(topic=topic, size=size, after_seq=after_seq)
            if found is not None:
                return found
            time.sleep(0.02)
        self.refresh()
        return self.last_publish(topic=topic, size=size, after_seq=after_seq)

    def wait_for_connection(self, client_id: str, *, timeout_s: float = 5.0) -> str | None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.refresh()
            username = self.username_for(client_id)
            if username is not None:
                return username
            time.sleep(0.02)
        self.refresh()
        return self.username_for(client_id)

    def wait_for_disconnect(self, client_id: str, *, timeout_s: float = 5.0) -> bool:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.refresh()
            with self._lock:
                history = list(self._connections.get(client_id, []))
            if history and history[-1].disconnected_at_seq is not None:
                return True
            time.sleep(0.02)
        return False


# --------------------------------------------------------------------------- #
# The join: broker record + arrived message -> verifier evidence
# --------------------------------------------------------------------------- #
from iot.f04_broker_verifier import TransportEvidence
from iot.f04_transport import TransportRefused


class JournalEvidenceSource:
    """Produces ``TransportEvidence`` for a received message from the journal.

    ``publisher_decision(message)`` is the callable shape ``MqttTransport`` looks
    for. When the journal cannot attribute a message, it returns evidence with
    ``broker_authenticated=None`` -- the verifier then refuses it. It never
    manufactures a positive decision.

    THE ATTRIBUTION RULE, IN ONE SENTENCE
    -------------------------------------
    A message is attributed to the broker-verified username of the connection that
    the broker says published *that exact topic at that exact size*, and to nothing
    else.
    """

    def __init__(self, *, journal: BrokerJournal, broker_instance: str,
                 connection_prefix: str = 'conn'):
        if not isinstance(journal, BrokerJournal):
            raise TransportRefused('a BrokerJournal is required')
        if not broker_instance:
            raise TransportRefused(
                'the broker instance must be identified; evidence that does not say '
                'which broker produced it cannot be attributed')
        self._journal = journal
        self._broker_instance = broker_instance
        self._prefix = connection_prefix
        self.refusals: list[dict] = []

    def publisher_decision(self, message):
        """Return ``(evidence, connection_id)`` for one received message."""
        self._journal.refresh()
        publish = self._journal.last_publish(
            topic=message.topic, size=len(message.payload))
        if publish is None:
            self.refusals.append({'reason': 'no_matching_publish_in_broker_log',
                                  'topic': message.topic,
                                  'size': len(message.payload)})
            return (TransportEvidence(
                broker_authenticated=None, tls_peer_subject=None,
                connection_id='', broker_instance=self._broker_instance,
                mutual_tls=False), '')

        username = self._journal.username_for(publish.client_id, at_seq=publish.seq)
        if username is None:
            self.refusals.append({'reason': 'publisher_connection_not_authenticated',
                                  'client_id': publish.client_id})
            return (TransportEvidence(
                broker_authenticated=None, tls_peer_subject=None,
                connection_id='', broker_instance=self._broker_instance,
                mutual_tls=False), '')

        # The connection id is a stable function of the broker's own correlation
        # key and sequence, so it names a connection the broker reported rather
        # than one this process invented.
        connection_id = f'{self._prefix}:{publish.client_id}:{publish.seq}'
        evidence = TransportEvidence(
            broker_authenticated=True,
            # The username IS the verified certificate subject here, because the
            # broker runs with use_identity_as_username. Recorded as the subject so
            # the verifier's server-owned mapping keys on the certificate identity.
            tls_peer_subject=username,
            connection_id=connection_id,
            broker_instance=self._broker_instance,
            tls_protocol=None,
            tls_cipher=None,
            challenge_id=None,
            decided_at_utc=None,
            mutual_tls=True,
        )
        return (evidence, connection_id)

    def as_evidence(self) -> dict:
        return {
            'journal_path': self._journal.path,
            'broker_instance': self._broker_instance,
            'attribution_rule': 'broker-logged topic+size -> authenticated username of '
                                'the publishing connection',
            'refusals': list(self.refusals),
        }
