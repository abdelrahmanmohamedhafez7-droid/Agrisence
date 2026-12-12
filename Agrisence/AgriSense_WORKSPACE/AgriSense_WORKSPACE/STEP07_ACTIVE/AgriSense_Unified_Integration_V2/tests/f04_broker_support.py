"""F04 CP02 broker test support.

Everything here drives a REAL Mosquitto process. Nothing is mocked: the whole point
of CP02 Stage C is that a simulated client is not evidence of broker behaviour, so
the fixtures start the broker harness from ``scripts/f04_broker`` and talk to it over
a real TLS socket.

SKIPPING POLICY, STATED SO IT CANNOT BE ABUSED
----------------------------------------------
Broker-dependent tests skip when the broker binary is genuinely absent. A skip is
recorded in the JUnit output and counted in the evidence; it is never reported as a
pass. The isolated-transport population must run with ZERO skips, and the evidence
separates the two populations for exactly that reason.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping  # noqa: E402
from iot.f04_mqtt_principal import BrokerJournal, JournalEvidenceSource  # noqa: E402
from iot.f04_tls import generate_deployment_material  # noqa: E402
from scripts.f04_broker.broker_harness import (  # noqa: E402
    BrokerHarness,
    BrokerStartFailed,
    find_mosquitto,
)

ENVIRONMENT = 'broker'
GATEWAY_CN = 'f04-gateway'


def broker_available() -> bool:
    try:
        find_mosquitto(os.environ.get('F04_MOSQUITTO'))
        return True
    except BrokerStartFailed:
        return False


requires_broker = pytest.mark.skipif(
    not broker_available(),
    reason='no mosquitto binary available; broker-dependent control not executed '
           '(recorded as a skip, never as a pass)')


class BrokerClock:
    """A movable clock. Time only moves when a control moves it."""

    def __init__(self, start: datetime | None = None):
        self._now = start or datetime(2026, 12, 6, 0, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self._now

    @property
    def now_utc(self) -> str:
        return self._now.isoformat().replace('+00:00', 'Z')

    def advance(self, seconds: int) -> None:
        self._now = self._now + timedelta(seconds=seconds)


def journal_for(run) -> BrokerJournal:
    return BrokerJournal(path=run.log_path)


def evidence_source(run, *, broker_instance='mosquitto-2.0.23') -> JournalEvidenceSource:
    return JournalEvidenceSource(journal=journal_for(run),
                                 broker_instance=broker_instance)


def client_connect(run, *, device_cert, device_key, client_id, protocol='mqtt5',
                   clean_start=True, session_expiry_s=None, timeout_s=10.0):
    """Connect a real paho client over mutual TLS. Returns the live client."""
    import ssl

    import paho.mqtt.client as mqtt
    from paho.mqtt.properties import Properties
    from paho.mqtt.packettypes import PacketTypes

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile=run.ca_cert)
    context.load_cert_chain(certfile=device_cert, keyfile=device_key)
    if protocol == 'mqtt5':
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id,
                             protocol=mqtt.MQTTv5)
        props = Properties(PacketTypes.CONNECT)
        props.SessionExpiryInterval = (session_expiry_s
                                       if session_expiry_s is not None else 300)
        connect_props = props
    else:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id,
                             protocol=mqtt.MQTTv311)
        connect_props = None
    client.tls_set_context(context)
    code = client.connect(run.host, run.port, keepalive=30,
                          clean_start=clean_start, properties=connect_props)
    if code != 0:
        raise AssertionError(f'connect returned {code}')
    client.loop_start()
    return client


def connect_expect_refusal(run, *, device_cert, device_key, client_id,
                           timeout_s=6.0):
    """Attempt a connection that must FAIL, and report how it failed."""
    import ssl

    import paho.mqtt.client as mqtt

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cafile=run.ca_cert)
    if device_cert and device_key:
        context.load_cert_chain(certfile=device_cert, keyfile=device_key)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id,
                         protocol=mqtt.MQTTv5)
    client.tls_set_context(context)
    result = {'connected': False, 'error': None}
    try:
        rc = client.connect(run.host, run.port, keepalive=10)
        if rc != 0:
            result['error'] = f'connect rc={rc}'
            return result
        client.loop_start()
    except Exception as exc:                          # noqa: BLE001
        result['error'] = f'{type(exc).__name__}: {exc}'
        return result
    import time
    deadline = time.monotonic() + timeout_s
    connected = {'v': False}

    def _on_connect(c, u, flags, reason, props=None):
        code = int(getattr(reason, 'value', reason) or 0)
        if code == 0:
            connected['v'] = True
        else:
            result['error'] = f'CONNACK {code}'

    client.on_connect = _on_connect
    while time.monotonic() < deadline and not connected['v'] and not result['error']:
        time.sleep(0.02)
    try:
        client.loop_stop()
        client.disconnect()
    except Exception:                                 # noqa: BLE001
        pass
    result['connected'] = connected['v']
    if not connected['v'] and result['error'] is None:
        result['error'] = 'no CONNACK within timeout'
    return result
