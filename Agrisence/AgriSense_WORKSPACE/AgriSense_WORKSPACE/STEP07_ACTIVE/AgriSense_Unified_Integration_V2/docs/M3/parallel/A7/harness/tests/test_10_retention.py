"""Retained delivery and broker expiry development probes, no actuation."""
from __future__ import annotations

import time
from a7h import harness_support as hs
from helpers import connect_device, node_message, publish_properties, receiver_view, sha256_hex, start_boundary


def test_retained_envelope_delivery(brokers, boundaries, devices, passwords, f01, registry, topic_of, recorder):
    broker = brokers.get("retention")
    port = broker.spec.listeners[0].port
    topic = topic_of(hs.NODE_A, "telemetry")
    payload = node_message(f01, registry.node(hs.NODE_A), stream="telemetry", sequence=460)
    with recorder.control("A7-R01", family="retention", title="retained envelope reaches later subscriber",
                          expected="later subscription receives exact raw payload and retained flag", causal_stage="broker_retention") as ctl:
        client, conn = connect_device(devices, client_id="a7-retain-device-a", port=port, principal=hs.DEV_A, passwords=passwords)
        assert conn.connected
        pub = client.publish(topic, payload, qos=1, retain=True)
        assert pub.published and pub.reason_code in (0, 16), pub.summary()
        boundary = start_boundary(boundaries, "r01", port=port, mode="envelope", passwords=passwords,
                                  subscriptions=[{"topic": registry.trusted_prefix + topic, "qos": 1}])
        record = boundary.wait_record(lambda e: e.get("record") == "message" and e.get("raw_sha256") == sha256_hex(payload), timeout=5)
        assert record and record["observed"]["retain"] is True, record
        assert record["decision"]["transport"]["broker_retain"] is True
        ctl.observe(retained_delivery=True, raw_sha256=sha256_hex(payload))
        ctl.evidence(publisher=pub.summary(), receiver=receiver_view(record))
        ctl.finish("PASS")


def test_broker_expiry_prevents_late_retained_delivery(brokers, boundaries, devices, passwords, f01, registry, topic_of, recorder):
    broker = brokers.get("retention")
    port = broker.spec.listeners[0].port
    topic = topic_of(hs.NODE_B, "heartbeat")
    node = registry.node(hs.NODE_B)
    expired = node_message(f01, node, stream="heartbeat", sequence=461)
    sentinel = node_message(f01, node, stream="heartbeat", sequence=462)
    with recorder.control("A7-R02", family="retention", title="broker expiry prevents late retained delivery",
                          expected="expired retained message absent; later live sentinel proves receiver liveness", causal_stage="broker_expiry") as ctl:
        client, conn = connect_device(devices, client_id="a7-retain-device-b", port=port, principal=hs.DEV_B, passwords=passwords)
        assert conn.connected
        pub = client.publish(topic, expired, qos=1, retain=True, properties=publish_properties(message_expiry_interval=3))
        assert pub.published and pub.reason_code in (0, 16), pub.summary()
        early = start_boundary(boundaries, "r02-early", port=port, mode="envelope", passwords=passwords,
                               subscriptions=[{"topic": registry.trusted_prefix + topic, "qos": 1}])
        early_record = early.wait_record(lambda e: e.get("record") == "message" and e.get("raw_sha256") == sha256_hex(expired), timeout=2)
        assert early_record and early_record["observed"]["retain"], "early subscriber must receive retained message"
        early.stop()
        time.sleep(4.0)  # explicit MQTT expiry interval plus bounded margin
        boundary = start_boundary(boundaries, "r02", port=port, mode="envelope", passwords=passwords,
                                  subscriptions=[{"topic": registry.trusted_prefix + topic, "qos": 1}])
        live = client.publish(topic, sentinel, qos=1)
        assert live.published and live.reason_code == 0, live.summary()
        record = boundary.wait_record(lambda e: e.get("record") == "message" and e.get("raw_sha256") == sha256_hex(sentinel), timeout=5)
        assert record, "live sentinel must reach the newly subscribed receiver"
        time.sleep(0.5)
        assert not any(x.get("raw_sha256") == sha256_hex(expired) for x in boundary.messages())
        ctl.observe(expiry_interval_seconds=3, wait_seconds=4.0, early_retained_received=True,
                    expired_received_by_late_subscriber=False, live_sentinel_received=True)
        ctl.evidence(expired_publisher=pub.summary(), live_publisher=live.summary(),
                     early_receiver=receiver_view(early_record), late_receiver=receiver_view(record))
        ctl.note("Broker Message Expiry Interval is not application freshness or F03 command lifecycle authority.")
        ctl.finish("PASS")


def test_retained_command_is_adverse_without_application_policy(brokers, devices, passwords, f01, registry, topic_of, recorder):
    broker = brokers.get("noplugin")
    port = broker.spec.listeners[0].port
    topic = topic_of(hs.NODE_VEC_MAIN, "command")
    payload = f01.vector("command_window_a").wire_bytes
    with recorder.control("A7-R03", family="retention", title="adverse retained command delivery without application policy",
                          expected="ordinary broker can deliver a retained inert command to a later device subscriber", causal_stage="broker_retention") as ctl:
        publisher, conn = connect_device(devices, client_id="a7-retained-command-publisher", port=port,
                                        principal=hs.BOUNDARY_PRINCIPAL, passwords=passwords)
        assert conn.connected
        pub = publisher.publish(topic, payload, qos=1, retain=True)
        assert pub.published and pub.reason_code in (0, 16), pub.summary()
        subscriber, device_conn = connect_device(devices, client_id="a7-retained-command-device", port=port,
                                                 principal=hs.VEC_MAIN, passwords=passwords)
        assert device_conn.connected
        sub = subscriber.subscribe(topic, qos=1)
        assert sub.granted, sub.summary()
        message = subscriber.wait_message(lambda x: x.payload == payload, timeout=5)
        assert message and message.retain and message.payload_sha256 == sha256_hex(payload)
        ctl.observe(adverse_retained_command_delivered=True, physical_actuation=False)
        ctl.evidence(publisher=pub.summary(), subscriber=sub.summary(), delivery=message.summary())
        ctl.note("This is an adverse finding, not stale-command prevention. The inert payload was only observed; future application/F03 policy must prevent unsafe replay.")
        ctl.finish("PASS")
