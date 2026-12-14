"""Bounded simulation device MQTT receiver, not host dispatch authorization.

The broker must enforce mutual TLS, write denial to the trusted namespace, and
forward downlinks through the F04 broker-origin identity plugin. The subscriber's
TLS connection alone is not publisher authentication. No hardware is accessed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from queue import Empty, Queue
from threading import Event, RLock
from types import SimpleNamespace

from iot.f04_mqtt_adapter import MqttTransport, MqttTransportRefused, ReceivedMessage


class DeviceMqttRefused(ValueError):
    pass


class DeviceMqttReceiver:
    """Consume broker-forwarded exact bytes and publish only receiver-generated evidence.

    The caller owns process supervision, trusted configuration, time and credentials.
    ``process_one`` is deliberately explicit so a supervisor can capture refusals;
    neither this class nor the plugin grants host-side stop authorization.
    """
    def __init__(self, *, node, receiver, host, port, ca_cert, certfile, keyfile,
                 gateway_principal, trusted_prefix='f04/trusted/', clock=None, supervisor=None):
        if (node.mode != 'simulation' or not gateway_principal or not trusted_prefix or
                not trusted_prefix.endswith('/') or '+' in trusted_prefix or '#' in trusted_prefix or
                any(c in node.node_id for c in '/+#\x00')):
            raise DeviceMqttRefused('invalid simulation receiver configuration')
        self.node, self.receiver = node, receiver
        self.supervisor = supervisor
        self.gateway_principal = gateway_principal
        self.down = 'agrisense/down/' + node.node_id
        self.up = 'agrisense/up/' + node.node_id
        self.trusted_prefix = trusted_prefix
        self.trusted_topic = trusted_prefix + self.down
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.queue = Queue()
        self._connected, self._subscribed = Event(), Event()
        self._connect_done, self._subscribe_done = Event(), Event()
        self._state_lock = RLock()
        self._generation = 0
        self._sub_mid = None
        self._closed = False
        self._conn_error = self._sub_error = None
        import ssl
        import paho.mqtt.client as mqtt
        self._mqtt = mqtt
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_verify_locations(cafile=ca_cert)
        context.load_cert_chain(certfile=certfile, keyfile=keyfile)
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id='f04-device-'+node.node_id, protocol=mqtt.MQTTv5)
        self.client.tls_set_context(context)
        self.host, self.port = host, port
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_subscribe = self._on_subscribe
        self.client.on_message = self._on_message
        self._decoder = SimpleNamespace(_config=SimpleNamespace(trusted_prefix=trusted_prefix))

    def _on_connect(self, client, userdata, flags, reason, properties):
        # Each connection needs a fresh, exact trusted subscription. Never let
        # an earlier connection's SUBACK or queued delivery establish readiness.
        with self._state_lock:
            self._generation += 1
            self._connected.clear()
            self._subscribed.clear()
            self._subscribe_done.clear()
            self._sub_mid = None
            self._conn_error = str(reason) if reason.is_failure else None
            self._sub_error = None
            if self._closed:
                self._conn_error = 'receiver closed'
            if self._conn_error is None:
                self._connected.set()
                code, mid = client.subscribe(self.trusted_topic, qos=1)
                if code == self._mqtt.MQTT_ERR_SUCCESS:
                    self._sub_mid = mid
                else:
                    self._sub_error = 'subscription request refused'
                    self._subscribe_done.set()
            self._connect_done.set()

    def _on_disconnect(self, client, userdata, *args):
        with self._state_lock:
            self._generation += 1
            self._connected.clear()
            self._subscribed.clear()
            self._sub_mid = None

    def _on_subscribe(self, client, userdata, mid, reasons, properties):
        with self._state_lock:
            if self._closed or not self._connected.is_set() or mid != self._sub_mid:
                return
            if not reasons or any(reason.is_failure for reason in reasons):
                self._sub_error = str(reasons)
            else:
                self._subscribed.set()
            self._subscribe_done.set()

    def _on_message(self, client, userdata, message):
        with self._state_lock:
            if self._closed or not self._connected.is_set() or not self._subscribed.is_set():
                return
            self.queue.put((self._generation, message.topic, bytes(message.payload), bool(message.retain)))

    def start(self, *, timeout=10):
        try:
            if self._closed:
                raise DeviceMqttRefused('receiver is closed')
            self.client.connect(self.host, self.port, keepalive=30)
            self.client.loop_start()
            if not self._connect_done.wait(timeout) or self._conn_error or not self._connected.is_set():
                raise DeviceMqttRefused('broker connection refused or timed out')
            if not self._subscribe_done.wait(timeout) or self._sub_error or not self._subscribed.is_set():
                raise DeviceMqttRefused('trusted downlink subscription refused or timed out')
        except Exception:
            self.close()
            raise

    def close(self):
        with self._state_lock:
            self._closed = True
            self._generation += 1
            self._connected.clear()
            self._subscribed.clear()
            self._sub_mid = None
        self.client.disconnect()
        self.client.loop_stop()

    def process_one(self, *, timeout=1, publish_timeout=10):
        try:
            item = self.queue.get(timeout=timeout)
        except Empty:
            return None
        if not isinstance(item, tuple) or len(item) != 4:
            raise DeviceMqttRefused('unattributed queued downlink')
        generation, topic, payload, retain = item
        if topic != self.trusted_topic or retain:
            raise DeviceMqttRefused('wrong or retained trusted downlink')
        try:
            # Reuse the gateway's accepted broker forwarding parser, not a payload
            # identity claim. ACL isolation of this namespace is indispensable.
            message = ReceivedMessage(topic=topic, payload=payload, qos=1, retain=retain)
            envelope = MqttTransport._read_trusted_envelope(self._decoder, message)
        except (MqttTransportRefused, TypeError) as exc:
            raise DeviceMqttRefused('invalid trusted forwarding envelope') from exc
        if (envelope['source_topic'] != self.down or envelope['publisher'] != self.gateway_principal
                or envelope['retain'] is not False):
            raise DeviceMqttRefused('downlink publisher, topic, or retain flag refused')
        # Connection callbacks serialize with the local SQLite receiver effect;
        # no lock is held for MQTT publication. A disconnect already observed by
        # the client, or an item from an older connection, refuses before effect.
        with self._state_lock:
            if (self._closed or not self._connected.is_set() or not self._subscribed.is_set()
                    or generation != self._generation):
                raise DeviceMqttRefused('stale or unready trusted downlink')
            from iot.f04_device_protection import SimulationProtectionLoop
            if type(self.supervisor) is not SimulationProtectionLoop:
                raise DeviceMqttRefused('required simulation supervision unavailable')
            try:
                result = self.supervisor.consume_if_healthy(
                    receiver=self.receiver, node=self.node,
                    effect=lambda: self.node.receive_pump_command(
                        self.receiver, envelope['payload'], now=self.clock()))
            except RuntimeError as exc:
                raise DeviceMqttRefused('required simulation supervision unavailable or failed') from exc
        for kind in ('ack', 'result'):
            info = self.client.publish(self.up, result[kind], qos=1, retain=False)
            if info.rc != self._mqtt.MQTT_ERR_SUCCESS:
                raise DeviceMqttRefused('evidence publication unavailable after execution')
            info.wait_for_publish(timeout=publish_timeout)
            if not info.is_published():
                raise DeviceMqttRefused('evidence publication uncertain after execution')
        return result
