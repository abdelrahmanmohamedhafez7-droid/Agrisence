"""A7-P: principal propagation across the transport boundary.

Positive controls for the two adapter mechanisms (envelope and property) using
three independently authenticated synthetic device principals: two devices in one
synthetic tenant and one device in a second synthetic tenant.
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

FAMILY = "principal_propagation"


def _propagate(
    *,
    ctl,
    brokers,
    boundaries,
    devices,
    passwords,
    f01,
    registry,
    topic_of,
    broker_name: str,
    mode: str,
    boundary_name: str,
    node_id: str,
    principal: str,
    client_id: str,
    sequence: int,
    subscriptions=None,
    expect_stream: str = "telemetry",
):
    broker = brokers.get(broker_name)
    port = broker.spec.listeners[0].port
    node = registry.node(node_id)
    payload = node_message(f01, node, stream=expect_stream, sequence=sequence)
    topic = topic_of(node_id, expect_stream)

    boundary = start_boundary(
        boundaries,
        boundary_name,
        port=port,
        mode=mode,
        passwords=passwords,
        subscriptions=subscriptions,
    )
    device, connect = connect_device(
        devices, client_id=client_id, port=port, principal=principal, passwords=passwords
    )
    assert connect.connected, connect.summary()
    mark = broker.mark()
    published = device.publish(topic, payload, qos=1)
    assert published.published, published.summary()
    messages = boundary.wait_messages(1, timeout=5.0)
    assert len(messages) == 1, [m.get("record") for m in boundary.journal()]
    record = messages[0]
    decision = record["decision"]
    return {
        "broker": broker,
        "boundary": boundary,
        "device": device,
        "connect": connect,
        "published": published,
        "record": record,
        "decision": decision,
        "payload": payload,
        "topic": topic,
        "mark": mark,
        "node": node,
    }


def test_p01_envelope_dev_a(brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of):
    with recorder.control(
        "A7-P01",
        family=FAMILY,
        title="envelope mode: authenticated principal of device A (tenant alpha) reaches the boundary",
        expected=(
            "the broker-derived principal is synth-principal-dev-a, mapped to synth-node-a in "
            "synth-tenant-alpha; raw application bytes are preserved exactly; the trusted context "
            "is admitted"
        ),
    ) as ctl:
        run = _propagate(
            ctl=ctl, brokers=brokers, boundaries=boundaries, devices=devices, passwords=passwords,
            f01=f01, registry=registry, topic_of=topic_of, broker_name="envelope", mode="envelope",
            boundary_name="p01", node_id=hs.NODE_A, principal=hs.DEV_A, client_id="a7-dev-a-1",
            sequence=201,
        )
        decision = run["decision"]
        trusted = decision["trusted"]
        assert decision["admitted"] is True, decision
        assert trusted["trusted_principal"] == hs.DEV_A
        assert trusted["trusted_node_id"] == hs.NODE_A
        assert trusted["trusted_tenant_id"] == hs.TENANT_ALPHA
        assert trusted["trusted_source_topic"] == run["topic"]
        assert trusted["trusted_transport_metadata_source"] == "envelope"
        assert decision["transport"]["broker_source_topic"] == run["topic"]
        assert decision["transport"]["broker_client_id"] == "a7-dev-a-1"
        assert run["record"]["raw_sha256"] == sha256_hex(run["payload"])
        assert run["record"]["observed"]["topic"] == f"a7/trusted/{run['topic']}"
        assert decision["claims"]["claimed_node_id"] == hs.NODE_A
        assert decision["claims"]["f01_protocol_version"] == "f01-msg/3.0"

        ctl.stage("trusted_context.accepted")
        ctl.observe(
            trusted_principal=trusted["trusted_principal"],
            trusted_node_id=trusted["trusted_node_id"],
            trusted_tenant_id=trusted["trusted_tenant_id"],
            raw_bytes_sha256=run["record"]["raw_sha256"],
            raw_bytes_match_publisher=True,
            envelope_topic=run["record"]["observed"]["topic"],
            admitted=True,
        )
        ctl.evidence(
            broker_lines=broker_view(run["broker"], run["mark"]),
            receiver=receiver_view(run["record"]),
            publisher=run["published"].summary(),
            connect=run["connect"].summary(),
            boundary=run["boundary"].describe(),
        )
        ctl.finish("PASS")


def test_p02_envelope_dev_b_same_tenant(brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of):
    with recorder.control(
        "A7-P02",
        family=FAMILY,
        title="envelope mode: second device in the same tenant carries a distinct principal",
        expected=(
            "the broker-derived principal is synth-principal-dev-b, mapped to synth-node-b in "
            "synth-tenant-alpha; it is distinct from device A"
        ),
    ) as ctl:
        run = _propagate(
            ctl=ctl, brokers=brokers, boundaries=boundaries, devices=devices, passwords=passwords,
            f01=f01, registry=registry, topic_of=topic_of, broker_name="envelope", mode="envelope",
            boundary_name="p02", node_id=hs.NODE_B, principal=hs.DEV_B, client_id="a7-dev-b-1",
            sequence=202,
        )
        decision = run["decision"]
        trusted = decision["trusted"]
        assert decision["admitted"] is True, decision
        assert trusted["trusted_principal"] == hs.DEV_B
        assert trusted["trusted_node_id"] == hs.NODE_B
        assert trusted["trusted_tenant_id"] == hs.TENANT_ALPHA
        assert trusted["trusted_principal"] != hs.DEV_A
        assert run["record"]["raw_sha256"] == sha256_hex(run["payload"])

        ctl.stage("trusted_context.accepted")
        ctl.observe(
            trusted_principal=trusted["trusted_principal"],
            trusted_node_id=trusted["trusted_node_id"],
            trusted_tenant_id=trusted["trusted_tenant_id"],
            distinct_from_device_a=True,
            admitted=True,
        )
        ctl.evidence(
            broker_lines=broker_view(run["broker"], run["mark"]),
            receiver=receiver_view(run["record"]),
            publisher=run["published"].summary(),
            boundary=run["boundary"].describe(),
        )
        ctl.finish("PASS")


def test_p03_envelope_dev_c_other_tenant(brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of):
    with recorder.control(
        "A7-P03",
        family=FAMILY,
        title="envelope mode: device in a second tenant carries its own principal and tenant scope",
        expected=(
            "the broker-derived principal is synth-principal-dev-c, mapped to synth-node-c in "
            "synth-tenant-beta"
        ),
    ) as ctl:
        run = _propagate(
            ctl=ctl, brokers=brokers, boundaries=boundaries, devices=devices, passwords=passwords,
            f01=f01, registry=registry, topic_of=topic_of, broker_name="envelope", mode="envelope",
            boundary_name="p03", node_id=hs.NODE_C, principal=hs.DEV_C, client_id="a7-dev-c-1",
            sequence=203,
        )
        decision = run["decision"]
        trusted = decision["trusted"]
        assert decision["admitted"] is True, decision
        assert trusted["trusted_principal"] == hs.DEV_C
        assert trusted["trusted_node_id"] == hs.NODE_C
        assert trusted["trusted_tenant_id"] == hs.TENANT_BETA
        assert trusted["trusted_tenant_id"] != hs.TENANT_ALPHA
        assert run["record"]["raw_sha256"] == sha256_hex(run["payload"])

        ctl.stage("trusted_context.accepted")
        ctl.observe(
            trusted_principal=trusted["trusted_principal"],
            trusted_node_id=trusted["trusted_node_id"],
            trusted_tenant_id=trusted["trusted_tenant_id"],
            cross_tenant_distinct=True,
            admitted=True,
        )
        ctl.evidence(
            broker_lines=broker_view(run["broker"], run["mark"]),
            receiver=receiver_view(run["record"]),
            publisher=run["published"].summary(),
            boundary=run["boundary"].describe(),
        )
        ctl.finish("PASS")


def test_p04_two_principals_are_independent(brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of):
    """One boundary, two publishers, two independent trusted contexts."""
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    node_c = registry.node(hs.NODE_C)
    payload_a = node_message(f01, node_a, stream="telemetry", sequence=204)
    payload_c = node_message(f01, node_c, stream="telemetry", sequence=205)

    with recorder.control(
        "A7-P04",
        family=FAMILY,
        title="two independently authenticated principals produce two independent trusted contexts",
        expected=(
            "one boundary receives two envelopes; each maps to its own server-owned node and "
            "tenant; neither principal leaks into the other"
        ),
    ) as ctl:
        boundary = start_boundary(
            boundaries, "p04", port=port, mode="envelope", passwords=passwords
        )
        dev_a, conn_a = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        dev_c, conn_c = connect_device(
            devices, client_id="a7-dev-c-1", port=port, principal=hs.DEV_C, passwords=passwords
        )
        assert conn_a.connected and conn_c.connected
        mark = broker.mark()
        pub_a = dev_a.publish(topic_of(hs.NODE_A, "telemetry"), payload_a, qos=1)
        pub_c = dev_c.publish(topic_of(hs.NODE_C, "telemetry"), payload_c, qos=1)
        assert pub_a.published and pub_c.published
        messages = boundary.wait_messages(2, timeout=5.0)
        assert len(messages) == 2, [m.get("record") for m in boundary.journal()]

        by_principal = {}
        for record in messages:
            trusted = record["decision"]["trusted"]
            by_principal[trusted["trusted_principal"]] = record
        assert set(by_principal) == {hs.DEV_A, hs.DEV_C}, sorted(by_principal)
        assert by_principal[hs.DEV_A]["decision"]["trusted"]["trusted_node_id"] == hs.NODE_A
        assert by_principal[hs.DEV_C]["decision"]["trusted"]["trusted_node_id"] == hs.NODE_C
        assert by_principal[hs.DEV_A]["raw_sha256"] == sha256_hex(payload_a)
        assert by_principal[hs.DEV_C]["raw_sha256"] == sha256_hex(payload_c)
        assert all(r["decision"]["admitted"] for r in messages)

        ctl.stage("trusted_context.accepted")
        ctl.observe(
            principals=sorted(by_principal),
            node_mapping={
                p: by_principal[p]["decision"]["trusted"]["trusted_node_id"] for p in sorted(by_principal)
            },
            tenant_mapping={
                p: by_principal[p]["decision"]["trusted"]["trusted_tenant_id"] for p in sorted(by_principal)
            },
            cross_contamination=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=[receiver_view(r) for r in messages],
            publisher=[pub_a.summary(), pub_c.summary()],
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_p05_property_mode_principal(brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of):
    with recorder.control(
        "A7-P05",
        family=FAMILY,
        title="property mode: broker-injected MQTT 5 user properties carry the authenticated principal",
        expected=(
            "an MQTT 5 boundary receives exactly the five broker-derived a7-* properties on the "
            "unchanged device topic; the raw payload is delivered byte-identical; the trusted "
            "context is admitted"
        ),
    ) as ctl:
        run = _propagate(
            ctl=ctl, brokers=brokers, boundaries=boundaries, devices=devices, passwords=passwords,
            f01=f01, registry=registry, topic_of=topic_of, broker_name="property", mode="property",
            boundary_name="p05", node_id=hs.NODE_A, principal=hs.DEV_A, client_id="a7-dev-a-1",
            sequence=206,
            subscriptions=[{"topic": f"{registry.topic_prefix}/#", "qos": 1}],
        )
        record = run["record"]
        decision = run["decision"]
        observed = record["observed"]
        props = dict(tuple(pair) for pair in observed["user_properties"])

        assert decision["admitted"] is True, decision
        assert observed["topic"] == run["topic"], observed["topic"]
        assert props["a7-authenticated"] == "true"
        assert props["a7-authenticated-principal"] == hs.DEV_A
        assert props["a7-client-id"] == "a7-dev-a-1"
        assert props["a7-source-topic"] == run["topic"]
        assert props["a7-synthetic"] == "true"
        assert sorted(props) == sorted(
            [
                "a7-authenticated",
                "a7-authenticated-principal",
                "a7-client-id",
                "a7-source-topic",
                "a7-synthetic",
            ]
        )
        assert record["raw_sha256"] == sha256_hex(run["payload"])
        assert record["observed"]["payload_sha256"] == sha256_hex(run["payload"])
        assert decision["trusted"]["trusted_transport_metadata_source"] == "property"

        ctl.stage("trusted_context.accepted")
        ctl.observe(
            delivered_user_properties=observed["user_properties"],
            topic_relocated=False,
            raw_payload_delivered_untouched=True,
            trusted_principal=decision["trusted"]["trusted_principal"],
            admitted=True,
        )
        ctl.evidence(
            broker_lines=broker_view(run["broker"], run["mark"]),
            receiver=receiver_view(record),
            publisher=run["published"].summary(),
            boundary=run["boundary"].describe(),
        )
        ctl.note(
            "Property mode delivers the application payload untouched and injects identity as "
            "MQTT 5 user properties; the message stays on the device topic."
        )
        ctl.finish("PASS")


def test_p06_property_mode_requires_mqtt5_receiver(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    """An MQTT 3.1.1 receiver gets no injected properties at all."""
    broker = brokers.get("property")
    port = broker.spec.listeners[0].port
    node = registry.node(hs.NODE_A)
    payload = node_message(f01, node, stream="telemetry", sequence=207)
    topic = topic_of(hs.NODE_A, "telemetry")

    with recorder.control(
        "A7-P06",
        family=FAMILY,
        title="property mode cannot serve an MQTT 3.1.1 receiver",
        expected=(
            "the broker log shows the adapter injecting properties, but the 3.1.1 receiver "
            "observes no user properties and no principal; the trusted context is refused at "
            "trusted_context.envelope_structure (missing broker user properties)"
        ),
    ) as ctl:
        boundary = start_boundary(
            boundaries,
            "p06",
            port=port,
            mode="property",
            passwords=passwords,
            protocol="v311",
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
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert record["observed"]["user_properties"] == []
        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.envelope_structure"
        assert "missing broker user properties" in decision["reason"]
        assert record["raw_sha256"] == sha256_hex(payload)
        injected = broker.log_lines(r"A7-PLUGIN property", since_offset=mark)
        assert injected, "broker log must show the adapter injecting properties"

        ctl.stage("trusted_context.envelope_structure")
        ctl.observe(
            receiver_protocol="v311",
            observed_user_properties=record["observed"]["user_properties"],
            broker_injected_properties=len(injected),
            principal_reached_receiver=False,
            decision_stage=decision["stage"],
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "Verified against Mosquitto 2.0.23 lib/send_publish.c: MQTT 5 properties are "
            "serialised only when the receiving client negotiated MQTT 5. Property mode therefore "
            "requires an MQTT 5 boundary."
        )
        ctl.finish("PASS")


def test_p07_envelope_ignores_caller_properties(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node = registry.node(hs.NODE_A)
    payload = node_message(f01, node, stream="telemetry", sequence=208)
    topic = topic_of(hs.NODE_A, "telemetry")
    forged = [
        ("a7-authenticated", "true"),
        ("a7-authenticated-principal", hs.DEV_B),
        ("a7-client-id", "a7-dev-b-1"),
        ("a7-source-topic", "a7/v1/synth-tenant-alpha/synth-node-b/telemetry"),
        ("a7-synthetic", "true"),
        ("x-caller-note", "synthetic"),
    ]

    with recorder.control(
        "A7-P07",
        family=FAMILY,
        title="envelope mode: caller-supplied MQTT 5 properties do not reach the boundary",
        expected=(
            "the boundary observes no caller user properties on the forwarded envelope and the "
            "trusted principal remains the broker-authenticated one"
        ),
    ) as ctl:
        boundary = start_boundary(
            boundaries, "p07", port=port, mode="envelope", passwords=passwords
        )
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic, payload, qos=1, properties=publish_properties(user=forged))
        assert published.published, published.summary()
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert record["observed"]["user_properties"] == [], record["observed"]["user_properties"]
        assert decision["admitted"] is True, decision
        assert decision["trusted"]["trusted_principal"] == hs.DEV_A
        assert decision["trusted"]["trusted_node_id"] == hs.NODE_A
        assert decision["transport"]["broker_source_topic"] == topic
        assert record["raw_sha256"] == sha256_hex(payload)

        ctl.stage("trusted_context.accepted")
        ctl.observe(
            caller_properties_sent=forged,
            caller_properties_delivered=record["observed"]["user_properties"],
            trusted_principal=decision["trusted"]["trusted_principal"],
            forged_principal_effective=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "Envelope mode replaces the payload with a broker-built JSON envelope, so caller "
            "properties are not forwarded at all."
        )
        ctl.finish("PASS")


def test_p08_spoofed_client_id_does_not_change_principal(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node = registry.node(hs.NODE_A)
    payload = node_message(f01, node, stream="telemetry", sequence=209)
    topic = topic_of(hs.NODE_A, "telemetry")

    with recorder.control(
        "A7-P08",
        family=FAMILY,
        title="a caller-selected client identifier cannot override the authenticated principal",
        expected=(
            "the device authenticates as synth-principal-dev-a while presenting the client id of "
            "device B; the trusted principal stays dev-a and the context is admitted for node A"
        ),
    ) as ctl:
        boundary = start_boundary(
            boundaries, "p08", port=port, mode="envelope", passwords=passwords
        )
        device, connect = connect_device(
            devices,
            client_id="a7-dev-b-1",  # deliberately the other device's identifier
            port=port,
            principal=hs.DEV_A,
            passwords=passwords,
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic, payload, qos=1)
        assert published.published, published.summary()
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is True, decision
        assert decision["trusted"]["trusted_principal"] == hs.DEV_A
        assert decision["trusted"]["trusted_node_id"] == hs.NODE_A
        assert decision["transport"]["broker_client_id"] == "a7-dev-b-1"
        assert decision["transport"]["broker_authenticated_flag"] is True

        ctl.stage("trusted_context.accepted")
        ctl.observe(
            presented_client_id="a7-dev-b-1",
            authenticated_principal=hs.DEV_A,
            trusted_principal=decision["trusted"]["trusted_principal"],
            client_id_used_for_authorization=False,
            admitted=True,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            connect=connect.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "The client identifier is recorded as caller-selected metadata only. Authorization "
            "uses the broker-authenticated username."
        )
        ctl.finish("PASS")


def test_p09_raw_bytes_preserved_for_all_accepted_v3_shapes(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    """Raw application bytes survive the envelope for several accepted v3 shapes."""
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node = registry.node(hs.NODE_A)

    cases = [
        ("telemetry", node_message(f01, node, stream="telemetry", sequence=210)),
        ("heartbeat", node_message(f01, node, stream="heartbeat", sequence=211)),
        ("ack", node_message(f01, node, stream="ack", sequence=212)),
    ]

    with recorder.control(
        "A7-P09",
        family=FAMILY,
        title="raw application bytes are preserved separately from trusted transport metadata",
        expected=(
            "for telemetry, heartbeat and ack the receiver recovers byte-identical application "
            "payloads (matching SHA-256 and length) while the trusted metadata is carried in the "
            "envelope"
        ),
    ) as ctl:
        boundary = start_boundary(
            boundaries, "p09", port=port, mode="envelope", passwords=passwords
        )
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = []
        for stream, payload in cases:
            observation = device.publish(topic_of(hs.NODE_A, stream), payload, qos=1)
            assert observation.published, observation.summary()
            published.append(observation.summary())
        messages = boundary.wait_messages(len(cases), timeout=8.0)
        assert len(messages) == len(cases), [m.get("record") for m in boundary.journal()]

        results = []
        for (stream, payload), record in zip(cases, messages):
            assert record["raw_sha256"] == sha256_hex(payload), stream
            assert record["raw_len"] == len(payload), stream
            assert record["decision"]["admitted"] is True, record["decision"]
            assert record["decision"]["claims"]["claimed_stream"] == stream
            results.append(
                {
                    "stream": stream,
                    "raw_len": record["raw_len"],
                    "raw_sha256": record["raw_sha256"],
                    "envelope_len": record["observed"]["payload_len"],
                    "envelope_sha256": record["observed"]["payload_sha256"],
                }
            )
        assert all(r["envelope_len"] > r["raw_len"] for r in results)

        ctl.stage("trusted_context.accepted")
        ctl.observe(cases=results, raw_bytes_preserved=True)
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=[receiver_view(r) for r in messages],
            publisher=published,
            boundary=boundary.describe(),
        )
        ctl.note(
            "The envelope adds transport metadata around the payload; the application bytes "
            "themselves are recovered exactly and are never parsed or rewritten by the adapter."
        )
        ctl.finish("PASS")
