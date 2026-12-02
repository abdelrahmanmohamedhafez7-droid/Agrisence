"""A7-B: ordinary-subscriber baseline.

Establishes, by execution, what an ordinary MQTT subscriber actually receives
from a real Mosquitto broker when no broker-side principal-propagation adapter
is loaded. This is the gap the A7 mechanism has to close.
"""

from __future__ import annotations

from a7h import harness_support as hs
from helpers import (
    broker_view,
    connect_device,
    node_message,
    publish_properties,
    receiver_view,
    sha256_hex,
    start_boundary,
)

FAMILY = "baseline_ordinary_subscriber"


def test_b01_ordinary_subscriber_has_no_principal(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("noplugin")
    port = broker.spec.listeners[0].port
    node = registry.node(hs.NODE_A)
    payload = node_message(f01, node, stream="telemetry", sequence=101)
    topic = topic_of(hs.NODE_A, "telemetry")

    with recorder.control(
        "A7-B01",
        family=FAMILY,
        title="ordinary MQTT subscriber observation carries no broker-derived publisher principal",
        expected=(
            "the receiver observes topic/payload/qos/retain only; no username, no principal "
            "property, no broker-derived metadata; the trusted-context model refuses at "
            "trusted_context.principal_present"
        ),
    ) as ctl:
        boundary = start_boundary(
            boundaries,
            "b01",
            port=port,
            mode="plain",
            passwords=passwords,
            subscriptions=[{"topic": f"{registry.topic_prefix}/#", "qos": 1}],
        )
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic, payload, qos=1)
        assert published.published, published.summary()
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1, [m.get("record") for m in boundary.journal()]
        record = messages[0]
        observed = record["observed"]
        decision = record["decision"]

        assert observed["topic"] == topic
        assert observed["user_properties"] == [], observed["user_properties"]
        assert observed["other_properties"] == {}, observed["other_properties"]
        assert record["raw_sha256"] == sha256_hex(payload)
        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.principal_present"
        assert decision["transport"]["mode"] == "plain_subscriber"
        assert "trusted_principal" not in decision["trusted"]

        ctl.stage("trusted_context.principal_present")
        ctl.observe(
            broker_plugin_loaded=False,
            observed_fields=sorted(observed.keys()),
            observed_user_properties=observed["user_properties"],
            principal_metadata_present=False,
            raw_bytes_preserved=record["raw_sha256"] == sha256_hex(payload),
            decision_stage=decision["stage"],
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            connect=connect.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "An ordinary Mosquitto subscriber receives no authenticated publisher identity. "
            "Topic strings and payloads are caller-controlled and are not evidence of identity."
        )
        ctl.finish("PASS")


def test_b02_caller_properties_are_visible_on_ordinary_path(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("noplugin")
    port = broker.spec.listeners[0].port
    node = registry.node(hs.NODE_A)
    payload = node_message(f01, node, stream="telemetry", sequence=102)
    topic = topic_of(hs.NODE_A, "telemetry")
    forged = [
        ("a7-authenticated", "true"),
        ("a7-authenticated-principal", hs.DEV_B),
        ("a7-client-id", "a7-dev-b-1"),
        ("a7-source-topic", topic),
        ("a7-synthetic", "true"),
    ]

    with recorder.control(
        "A7-B02",
        family=FAMILY,
        title="caller-supplied MQTT 5 user properties reach an ordinary subscriber verbatim",
        expected=(
            "all five forged a7-* properties are delivered unchanged, proving that caller "
            "metadata is indistinguishable from broker metadata on an ordinary subscriber; the "
            "trusted-context model still refuses at trusted_context.principal_present"
        ),
    ) as ctl:
        boundary = start_boundary(
            boundaries,
            "b02",
            port=port,
            mode="plain",
            passwords=passwords,
            subscriptions=[{"topic": f"{registry.topic_prefix}/#", "qos": 1}],
        )
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(
            topic, payload, qos=1, properties=publish_properties(user=forged)
        )
        assert published.published, published.summary()
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        observed = record["observed"]
        decision = record["decision"]

        delivered = [tuple(pair) for pair in observed["user_properties"]]
        assert delivered == list(forged), delivered
        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.principal_present"

        ctl.stage("trusted_context.principal_present")
        ctl.observe(
            forged_properties_sent=forged,
            forged_properties_delivered=delivered,
            forgery_delivered_verbatim=True,
            decision_stage=decision["stage"],
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "This is the concrete reason a plain subscriber cannot be trusted: the publisher "
            "chose every byte of the metadata that arrived."
        )
        ctl.finish("PASS")
