"""Bounded simulation device MQTT receiver, not host dispatch authorization.

The broker must enforce mutual TLS, write denial to the trusted namespace, and
forward downlinks through the F04 broker-origin identity plugin. The subscriber's
TLS connection alone is not publisher authentication. No hardware is accessed.
"""
from __future__ import annotations

from datetime import datetime, timezone
from queue import Empty, Queue
from threading import Event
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
                 gateway_principal, trusted_prefix='f04/trusted/', clock=None):
        if (node.mode != 'simulation' or not gateway_principal or not trusted_prefix or
                not trusted_prefix.endswith('/') or '+' in trusted_prefix or '#' in trusted_prefix or
                any(c in node.node_id for c in '/+#\x00')):
            raise DeviceMqttRefused('invalid simulation receiver configuration')
        self.node, self.receiver = node, receiver
        self.gateway_principal = gateway_principal
        self.down = 'agrisense/down/' + node.node_id
        self.up = 'agrisense/up/' + node.node_id
        self.trusted_prefix = trusted_prefix
        self.trusted_topic = trusted_prefix + self.down
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.queue = Queue()
        self._connected, self._subscribed = Event(), Event()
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
        self.client.on_subscribe = self._on_subscribe
        self.client.on_message = self._on_message
        self._decoder = SimpleNamespace(_config=SimpleNamespace(trusted_prefix=trusted_prefix))

    def _on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            self._conn_error = str(reason)
        self._connected.set()

    def _on_subscribe(self, client, userdata, mid, reasons, properties):
        if not reasons or any(reason.is_failure for reason in reasons):
            self._sub_error = str(reasons)
        self._subscribed.set()

    def _on_message(self, client, userdata, message):
        self.queue.put((message.topic, bytes(message.payload), bool(message.retain)))

    def start(self, *, timeout=10):
        try:
            self.client.connect(self.host, self.port, keepalive=30)
            self.client.loop_start()
            if not self._connected.wait(timeout) or self._conn_error:
                raise DeviceMqttRefused('broker connection refused or timed out')
            code, _ = self.client.subscribe(self.trusted_topic, qos=1)
            if code != self._mqtt.MQTT_ERR_SUCCESS or not self._subscribed.wait(timeout) or self._sub_error:
                raise DeviceMqttRefused('trusted downlink subscription refused or timed out')
        except Exception:
            self.close()
            raise

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()

    def process_one(self, *, timeout=1, publish_timeout=10):
        try:
            topic, payload, retain = self.queue.get(timeout=timeout)
        except Empty:
            return None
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
        result = self.node.receive_pump_command(self.receiver, envelope['payload'], now=self.clock())
        for kind in ('ack', 'result'):
            info = self.client.publish(self.up, result[kind], qos=1, retain=False)
            if info.rc != self._mqtt.MQTT_ERR_SUCCESS:
                raise DeviceMqttRefused('evidence publication unavailable after execution')
            info.wait_for_publish(timeout=publish_timeout)
            if not info.is_published():
                raise DeviceMqttRefused('evidence publication uncertain after execution')
        return result
