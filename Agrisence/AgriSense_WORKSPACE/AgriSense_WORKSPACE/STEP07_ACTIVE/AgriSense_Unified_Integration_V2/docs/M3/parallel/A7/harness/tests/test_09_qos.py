"""Real QoS1 retransmission versus application republication development probes."""
from __future__ import annotations

from a7h import harness_support as hs
from helpers import connect_device, node_message, receiver_view, sha256_hex, start_boundary, tap_view


def test_qos1_retransmission_after_lost_puback(brokers, boundaries, devices, passwords, f01, registry, topic_of, taps, recorder):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    tap = taps.start("q01", port)
    payload = node_message(f01, registry.node(hs.NODE_A), stream="telemetry", sequence=450)
    topic = topic_of(hs.NODE_A, "telemetry")
    with recorder.control("A7-Q01", family="qos", title="retransmit QoS1 after a dropped PUBACK and reconnect",
                          expected="same client inflight message retransmitted with DUP and same packet id",
                          causal_stage="mqtt_protocol") as ctl:
        boundary = start_boundary(boundaries, "q01", port=port, mode="envelope", passwords=passwords)
        device, connected = connect_device(devices, client_id="a7-qos-retransmit", port=tap.listen_port,
                                            principal=hs.DEV_A, passwords=passwords,
                                            clean_start=False, session_expiry_interval=60)
        assert connected.connected, connected.summary()
        tap.add_drop_rule(direction="s2c", packet_type="PUBACK", count=1)
        first = device.publish(topic, payload, qos=1, timeout=1.0)
        assert first.timed_out and not first.published, first.summary()
        first_delivery = boundary.wait_messages(1, timeout=5)
        assert first_delivery and first_delivery[0]["raw_sha256"] == sha256_hex(payload)
        lost = tap.wait_event(lambda e: e.get("dir") == "s2c" and e.get("type") == "PUBACK" and e.get("dropped"), timeout=3)
        assert lost, tap.events()
        assert tap.cut_client_connections() >= 1
        assert device.wait_disconnected(timeout=3)
        reconnected = device.reconnect(timeout=5)
        assert reconnected.connected, reconnected.summary()
        # Pump Paho after reconnect so that its existing unacknowledged outbox is sent.
        for _ in range(100):
            device._client.loop(timeout=0.03)
            if tap.find(lambda e: e.get("dir") == "c2s" and e.get("type") == "PUBLISH" and e.get("dup")):
                break
        sent = tap.find(lambda e: e.get("dir") == "c2s" and e.get("type") == "PUBLISH")
        assert len(sent) >= 2 and sent[0]["dup"] is False and sent[1]["dup"] is True, sent
        assert sent[0]["mid"] == sent[1]["mid"] == first.mid == lost["mid"], sent
        assert all(x["payload_sha256"] == sha256_hex(payload) for x in sent[:2])
        assert tap.find(lambda e: e.get("type") == "CONNACK" and e.get("session_present") is True)
        delivered_ack = tap.wait_event(lambda e: e.get("dir") == "s2c" and e.get("type") == "PUBACK"
                                       and not e.get("dropped") and e.get("mid") == first.mid, timeout=3)
        assert delivered_ack, tap.events()
        deliveries = boundary.wait_messages(2, timeout=5)
        assert len(deliveries) >= 2 and all(x["raw_sha256"] == sha256_hex(payload) for x in deliveries[:2])
        assert [x["repeat_observation"] for x in deliveries[:2]] == ["first_observation", "identical_repeat"]
        ctl.observe(packet_mid=first.mid, dropped_puback=True, actual_protocol_retransmission=True,
                    received_repeat=deliveries[1]["repeat_observation"])
        ctl.evidence(publisher=first.summary(), reconnect=reconnected.summary(), wiretap=tap_view(tap, limit=30),
                     receiver=[receiver_view(x) for x in deliveries[:2]])
        ctl.note("A dropped PUBACK and reconnect caused Paho to resend an existing inflight message. Repeat labelling is observational, not a durable replay ledger or exactly-once guarantee.")
        ctl.finish("PASS")


def test_qos1_deliberate_republication_is_not_retransmission(brokers, boundaries, devices, passwords, f01, registry, topic_of, taps, recorder):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    tap = taps.start("q02", port)
    payload = node_message(f01, registry.node(hs.NODE_A), stream="telemetry", sequence=451)
    topic = topic_of(hs.NODE_A, "telemetry")
    with recorder.control("A7-Q02", family="qos", title="intentional republication is a separate MQTT publication",
                          expected="two explicit calls use distinct packet ids and DUP=false",
                          causal_stage="mqtt_protocol") as ctl:
        boundary = start_boundary(boundaries, "q02", port=port, mode="envelope", passwords=passwords)
        device, connected = connect_device(devices, client_id="a7-qos-republication", port=tap.listen_port,
                                            principal=hs.DEV_A, passwords=passwords)
        assert connected.connected, connected.summary()
        one = device.publish(topic, payload, qos=1)
        two = device.publish(topic, payload, qos=1)
        assert one.published and two.published and one.reason_code == two.reason_code == 0
        assert one.mid != two.mid
        sent = tap.find(lambda e: e.get("dir") == "c2s" and e.get("type") == "PUBLISH")
        assert len(sent) == 2 and all(x["dup"] is False for x in sent), sent
        assert [x["mid"] for x in sent] == [one.mid, two.mid]
        deliveries = boundary.wait_messages(2, timeout=5)
        assert len(deliveries) == 2 and all(x["raw_sha256"] == sha256_hex(payload) for x in deliveries)
        assert [x["repeat_observation"] for x in deliveries] == ["first_observation", "identical_repeat"]
        ctl.observe(actual_protocol_retransmission=False, intentional_republication=True,
                    mids=[one.mid, two.mid], duplicate_flags=[x["dup"] for x in sent])
        ctl.evidence(wiretap=tap_view(tap, limit=25), receiver=[receiver_view(x) for x in deliveries])
        ctl.note("Same application bytes were sent by two explicit publish calls; this is not a retransmission or a replay authority.")
        ctl.finish("PASS")
