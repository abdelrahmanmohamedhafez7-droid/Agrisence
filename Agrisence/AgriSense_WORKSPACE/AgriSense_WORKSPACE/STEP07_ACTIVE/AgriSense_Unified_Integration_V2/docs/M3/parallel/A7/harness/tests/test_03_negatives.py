"""A7-N: negative controls with the actual causal rejection stage.

Every control records:
  * the causal stage (TLS / broker authentication / broker ACL write /
    broker ACL read / trusted context / harness authorization),
  * the publisher-side observation,
  * the broker log observation,
  * the independent receiver observation (including a sentinel that proves the
    receiver and broker were live when the negative was observed).
"""

from __future__ import annotations

import json
import time

from a7h import harness_support as hs
from helpers import (
    broker_view,
    connect_device,
    node_message,
    publish_properties,
    receiver_view,
    sha256_hex,
    start_boundary,
    synth_ack,
    synth_heartbeat,
    synth_telemetry,
    tap_view,
    wait_until,
)

FAMILY = "negative_controls"

NOT_AUTHORIZED = 135  # MQTT_RC_NOT_AUTHORIZED (v5 CONNACK/PUBACK/SUBACK)
BROKER_AUTH_STAGE = "broker_authentication"
BROKER_ACL_WRITE_STAGE = "broker_acl_write"
BROKER_ACL_READ_STAGE = "broker_acl_read"
TRUSTED_CONTEXT = "trusted_context"


def _sentinel(boundary, device, topic, payload, timeout=5.0):
    """Publish a message that must arrive, proving the pipeline was live."""
    observation = device.publish(topic, payload, qos=1)
    assert observation.published, observation.summary()
    assert observation.reason_code == 0, observation.summary()
    record = boundary.wait_record(
        lambda e: e.get("record") == "message" and e.get("raw_sha256") == sha256_hex(payload),
        timeout=timeout,
    )
    assert record is not None, (
        "sentinel was not observed at the boundary; the negative cannot be attributed "
        f"to the intended stage. journal={json.dumps(boundary.journal())[:800]}"
    )
    return observation, record


def _denied_publish(
    *,
    boundary,
    device,
    broker,
    mark,
    denied_topic,
    denied_payload,
    sentinel_topic,
    sentinel_payload,
    device_topic_stream="telemetry",
):
    published = device.publish(denied_topic, denied_payload, qos=1)
    assert published.published, published.summary()
    assert published.reason_code == NOT_AUTHORIZED, published.summary()
    sentinel_obs, sentinel_record = _sentinel(boundary, device, sentinel_topic, sentinel_payload)
    forbidden = sha256_hex(denied_payload)
    assert all(m.get("raw_sha256") != forbidden for m in boundary.messages()), (
        "the denied payload reached the trusted boundary"
    )
    denied_lines = broker.log_lines(r"Denied PUBLISH", since_offset=mark)
    assert denied_lines, "broker log must contain the ACL denial"
    return {
        "published": published,
        "sentinel": sentinel_obs,
        "sentinel_record": sentinel_record,
        "denied_lines": denied_lines,
    }


# ---------------------------------------------------------------------------
# connection-level negatives
# ---------------------------------------------------------------------------
def test_n01_anonymous_connection_refused(brokers, devices, passwords, recorder):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    with recorder.control(
        "A7-N01",
        family=FAMILY,
        title="anonymous connection is refused",
        expected="CONNACK reason 135 (not authorized); no session is established",
        causal_stage=BROKER_AUTH_STAGE,
    ) as ctl:
        mark = broker.mark()
        client, connect = connect_device(
            devices, client_id="a7-anon-1", port=port, principal=None, passwords=passwords
        )
        assert connect.connected is False, connect.summary()
        assert connect.reason_code == NOT_AUTHORIZED, connect.summary()
        assert client.messages == []
        lines = broker.log_lines(r"New client connected|New connection from|not authorised", since_offset=mark)
        assert not broker.log_lines(r"A7-PLUGIN", since_offset=mark), (
            "the adapter must not run for a refused connection"
        )
        ctl.observe(
            connect=connect.summary(),
            conack_reason_code=connect.reason_code,
            session_established=False,
        )
        ctl.evidence(broker_lines=broker_view(broker, mark), broker_lines_all=hs.tail_lines(lines, 8))
        ctl.note(
            "Mosquitto 2.0.23 answers MQTT 5 CONNACK with 0x87 (not authorized) for both "
            "anonymous and bad-credential refusals; the client cannot distinguish them."
        )
        ctl.finish("PASS")


def test_n02_wrong_password_refused(brokers, devices, passwords, recorder):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    with recorder.control(
        "A7-N02",
        family=FAMILY,
        title="wrong password is refused",
        expected="CONNACK reason 135 (not authorized); no session is established",
        causal_stage=BROKER_AUTH_STAGE,
    ) as ctl:
        mark = broker.mark()
        client, connect = connect_device(
            devices,
            client_id="a7-dev-a-1",
            port=port,
            principal=hs.DEV_A,
            passwords=passwords,
            password_override="a7synth-wrong-password",
        )
        assert connect.connected is False, connect.summary()
        assert connect.reason_code == NOT_AUTHORIZED, connect.summary()
        ctl.observe(connect=connect.summary(), conack_reason_code=connect.reason_code)
        ctl.evidence(broker_lines=broker_view(broker, mark))
        ctl.finish("PASS")


def test_n03_unknown_username_refused(brokers, devices, passwords, recorder):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    with recorder.control(
        "A7-N03",
        family=FAMILY,
        title="unknown username is refused",
        expected="CONNACK reason 135 (not authorized); no session is established",
        causal_stage=BROKER_AUTH_STAGE,
    ) as ctl:
        mark = broker.mark()
        client, connect = connect_device(
            devices,
            client_id="a7-dev-a-1",
            port=port,
            principal="synth-principal-not-provisioned",
            passwords=passwords,
            password_override="a7synth-irrelevant",
        )
        assert connect.connected is False, connect.summary()
        assert connect.reason_code == NOT_AUTHORIZED, connect.summary()
        ctl.observe(connect=connect.summary(), conack_reason_code=connect.reason_code)
        ctl.evidence(broker_lines=broker_view(broker, mark))
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# ACL negatives (broker stage)
# ---------------------------------------------------------------------------
def test_n04_cross_device_publish_denied(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    node_b = registry.node(hs.NODE_B)
    denied_payload = node_message(f01, node_b, stream="telemetry", sequence=301)
    sentinel_payload = node_message(f01, node_a, stream="heartbeat", sequence=302)

    with recorder.control(
        "A7-N04",
        family=FAMILY,
        title="device A cannot publish on device B's topic",
        expected=(
            "PUBACK reason 135 from the broker write-ACL stage; the payload never reaches the "
            "trusted boundary; a following sentinel from the same device is delivered"
        ),
        causal_stage=BROKER_ACL_WRITE_STAGE,
    ) as ctl:
        boundary = start_boundary(boundaries, "n04", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        result = _denied_publish(
            boundary=boundary,
            device=device,
            broker=broker,
            mark=mark,
            denied_topic=topic_of(hs.NODE_B, "telemetry"),
            denied_payload=denied_payload,
            sentinel_topic=topic_of(hs.NODE_A, "heartbeat"),
            sentinel_payload=sentinel_payload,
        )
        ctl.observe(
            denied_topic=topic_of(hs.NODE_B, "telemetry"),
            puback_reason_code=result["published"].reason_code,
            denied_payload_reached_boundary=False,
            sentinel_delivered=True,
            broker_denied_lines=result["denied_lines"],
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            publisher=result["published"].summary(),
            sentinel=result["sentinel"].summary(),
            receiver=[receiver_view(result["sentinel_record"])],
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n05_cross_tenant_publish_denied(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    node_c = registry.node(hs.NODE_C)
    denied_payload = node_message(f01, node_c, stream="telemetry", sequence=303)
    sentinel_payload = node_message(f01, node_a, stream="heartbeat", sequence=304)

    with recorder.control(
        "A7-N05",
        family=FAMILY,
        title="a device in tenant alpha cannot publish into tenant beta",
        expected="PUBACK reason 135 at the broker write-ACL stage; nothing reaches the boundary",
        causal_stage=BROKER_ACL_WRITE_STAGE,
    ) as ctl:
        boundary = start_boundary(boundaries, "n05", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        result = _denied_publish(
            boundary=boundary,
            device=device,
            broker=broker,
            mark=mark,
            denied_topic=topic_of(hs.NODE_C, "telemetry"),
            denied_payload=denied_payload,
            sentinel_topic=topic_of(hs.NODE_A, "heartbeat"),
            sentinel_payload=sentinel_payload,
        )
        ctl.observe(
            denied_topic=topic_of(hs.NODE_C, "telemetry"),
            puback_reason_code=result["published"].reason_code,
            denied_payload_reached_boundary=False,
            sentinel_delivered=True,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            publisher=result["published"].summary(),
            receiver=[receiver_view(result["sentinel_record"])],
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n06_cross_tenant_subscribe_denied(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of, taps
):
    # Mosquitto 2.0.23 grants wildcard SUBSCRIBE even when no read access
    # exists; authorization is enforced when each matching message is sent.
    broker = brokers.get("property_read_probe")
    port = broker.spec.listeners[0].port
    tap = taps.start("n06", port)
    a = registry.node(hs.NODE_A)
    c = registry.node(hs.NODE_C)
    sentinel = node_message(f01, a, stream="telemetry", sequence=305)
    forbidden = node_message(f01, c, stream="telemetry", sequence=306)
    with recorder.control(
        "A7-N06", family=FAMILY,
        title="cross-tenant wildcard receives no unauthorized messages",
        expected="wildcard SUBACK granted, but broker read ACL filters beta deliveries; own-topic positive control is delivered",
        causal_stage=BROKER_ACL_READ_STAGE,
    ) as ctl:
        boundary = start_boundary(boundaries, "n06", port=port, mode="property", passwords=passwords,
                                  subscriptions=[{"topic": f"{registry.topic_prefix}/#", "qos": 1}])
        device, connected = connect_device(devices, client_id="a7-dev-a-1", port=tap.listen_port,
                                           principal=hs.DEV_A, passwords=passwords)
        other, connected_c = connect_device(devices, client_id="a7-dev-c-1", port=port,
                                             principal=hs.DEV_C, passwords=passwords)
        assert connected.connected and connected_c.connected
        mark = broker.mark()
        target_filter = f"{registry.topic_prefix}/{hs.TENANT_BETA}/#"
        sub = device.subscribe(target_filter, qos=1)
        own_sub = device.subscribe(topic_of(hs.NODE_A, "telemetry"), qos=1)
        assert sub.granted and own_sub.granted
        pub = other.publish(topic_of(hs.NODE_C, "telemetry"), forbidden, qos=1)
        assert pub.published and pub.reason_code == 0
        beta_record = boundary.wait_record(lambda e: e.get("record") == "message" and
                                            e.get("raw_sha256") == sha256_hex(forbidden), timeout=5)
        assert beta_record is not None, "positive boundary must receive beta publication"
        own_pub = device.publish(topic_of(hs.NODE_A, "telemetry"), sentinel, qos=1)
        assert own_pub.published and own_pub.reason_code == 0
        assert wait_until(lambda: any(m.payload == sentinel for m in device.messages), timeout=5), "own-topic control was not delivered"
        time.sleep(0.5)  # bounded observation window after the positive sentinel
        assert not any(m.payload == forbidden for m in device.messages)
        ctl.observe(filter=target_filter, suback_reason_codes=sub.reason_codes,
                    beta_reached_boundary=True, beta_reached_device=False,
                    own_positive_delivered=True, observation_window_seconds=0.5)
        ctl.evidence(broker_lines=broker_view(broker, mark), wiretap=tap_view(tap, limit=20),
                     receiver=receiver_view(beta_record), subscriber=sub.summary(),
                     own_subscriber=own_sub.summary(), boundary=boundary.describe())
        ctl.note("A granted SUBACK is not evidence of read access; per-message read ACL enforcement was tested. The own-read grant is test-only.")
        ctl.finish("PASS")


def test_n07_publish_into_trusted_namespace_denied(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    denied_payload = node_message(f01, node_a, stream="telemetry", sequence=306)
    sentinel_payload = node_message(f01, node_a, stream="heartbeat", sequence=307)
    denied_topic = f"{registry.trusted_prefix}{topic_of(hs.NODE_A, 'telemetry')}"

    with recorder.control(
        "A7-N07",
        family=FAMILY,
        title="a device cannot publish directly into the trusted forwarding namespace",
        expected=(
            "PUBACK reason 135 at the broker write-ACL stage; the adapter never runs for that "
            "topic; nothing is admitted by the boundary"
        ),
        causal_stage=BROKER_ACL_WRITE_STAGE,
    ) as ctl:
        boundary = start_boundary(boundaries, "n07", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        result = _denied_publish(
            boundary=boundary,
            device=device,
            broker=broker,
            mark=mark,
            denied_topic=denied_topic,
            denied_payload=denied_payload,
            sentinel_topic=topic_of(hs.NODE_A, "heartbeat"),
            sentinel_payload=sentinel_payload,
        )
        assert not [line for line in broker.log_lines(r"A7-PLUGIN", since_offset=mark)
                    if f"src={denied_topic} " in line], (
            "the adapter must not process the denied publish; the sentinel is expected to pass"
        )
        ctl.observe(
            denied_topic=denied_topic,
            puback_reason_code=result["published"].reason_code,
            adapter_ran_for_denied_topic=False,
            denied_payload_reached_boundary=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            publisher=result["published"].summary(),
            receiver=[receiver_view(result["sentinel_record"])],
            boundary=boundary.describe(),
        )
        ctl.note(
            "The trusted namespace is writable only because no client ACL grants it. This "
            "control proves the ACL denies it; A7-N24 shows what happens when that ACL is wrong."
        )
        ctl.finish("PASS")


def test_n08_subscribe_to_trusted_namespace_denied(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of, taps
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    tap = taps.start("n08", port)
    payload = node_message(f01, registry.node(hs.NODE_A), stream="telemetry", sequence=308)
    with recorder.control(
        "A7-N08", family=FAMILY,
        title="device receives no trusted-namespace envelope despite wildcard SUBACK",
        expected="wildcard SUBACK granted, but broker read ACL filters the envelope that reaches the authorized boundary",
        causal_stage=BROKER_ACL_READ_STAGE,
    ) as ctl:
        boundary = start_boundary(boundaries, "n08", port=port, mode="envelope", passwords=passwords)
        device, connected = connect_device(devices, client_id="a7-dev-a-1", port=tap.listen_port,
                                           principal=hs.DEV_A, passwords=passwords)
        assert connected.connected
        mark = broker.mark()
        sub = device.subscribe(f"{registry.trusted_prefix}#", qos=1)
        assert sub.granted, sub.summary()
        pub = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert pub.published and pub.reason_code == 0
        record = boundary.wait_record(lambda e: e.get("record") == "message" and
                                       e.get("raw_sha256") == sha256_hex(payload), timeout=5)
        assert record is not None, "authorized boundary must receive the envelope"
        time.sleep(0.5)
        assert not any(m.topic.startswith(registry.trusted_prefix) for m in device.messages)
        ctl.observe(filter=f"{registry.trusted_prefix}#", suback_reason_codes=sub.reason_codes,
                    boundary_received=True, device_envelopes_received=0, observation_window_seconds=0.5)
        ctl.evidence(broker_lines=broker_view(broker, mark), wiretap=tap_view(tap, limit=20),
                     subscriber=sub.summary(), receiver=receiver_view(record), boundary=boundary.describe())
        ctl.note("Mosquitto grants this wildcard subscription; the read ACL is enforced on delivery, not at SUBACK.")
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# trusted-context negatives (identity conflicts)
# ---------------------------------------------------------------------------
def test_n09_device_a_claiming_device_b(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    node_b = registry.node(hs.NODE_B)
    payload = synth_telemetry(
        f01,
        node_id=node_b.node_id,  # the claim
        boot_id=node_b.boot_id,
        session_id=node_b.session_id,
        binding_revision=node_b.binding_revision,
        environment=node_b.deployment_environment,
        channels=[node_b.channels[0]],
        sequence=309,
    )

    with recorder.control(
        "A7-N09",
        family=FAMILY,
        title="device A publishes a valid message that claims to be device B",
        expected=(
            "the payload is structurally valid F01 v3 and reaches the boundary on device A's own "
            "topic, but the trusted context refuses it at trusted_context.identity_claim because "
            "the broker-authenticated principal maps to node A"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.identity_claim",
    ) as ctl:
        boundary = start_boundary(boundaries, "n09", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0, published.summary()
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False, decision
        assert decision["stage"] == "trusted_context.identity_claim", decision["stage"]
        assert decision["f01_outcome"] == "accepted"
        assert decision["trusted"]["trusted_principal"] == hs.DEV_A
        assert decision["trusted"]["trusted_node_id"] == hs.NODE_A
        assert decision["claims"]["claimed_node_id"] == hs.NODE_B
        assert record["raw_sha256"] == sha256_hex(payload)

        ctl.observe(
            authenticated_principal=hs.DEV_A,
            claimed_node_id=decision["claims"]["claimed_node_id"],
            trusted_node_id=decision["trusted"]["trusted_node_id"],
            f01_outcome=decision["f01_outcome"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "The conflicting payload claim does not override the trusted principal: the request "
            "is refused and no trusted request context is produced."
        )
        ctl.finish("PASS")


def test_n10_cross_tenant_identity_claim(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_c = registry.node(hs.NODE_C)
    payload = synth_telemetry(
        f01,
        node_id=node_c.node_id,
        boot_id=node_c.boot_id,
        session_id=node_c.session_id,
        binding_revision=node_c.binding_revision,
        environment=node_c.deployment_environment,
        channels=[node_c.channels[0]],
        sequence=310,
    )

    with recorder.control(
        "A7-N10",
        family=FAMILY,
        title="a tenant-alpha device claims a tenant-beta node in its payload",
        expected="refused at trusted_context.identity_claim; the trusted tenant stays alpha",
        causal_stage=f"{TRUSTED_CONTEXT}.identity_claim",
    ) as ctl:
        boundary = start_boundary(boundaries, "n10", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.identity_claim"
        assert decision["trusted"]["trusted_tenant_id"] == hs.TENANT_ALPHA
        assert decision["claims"]["claimed_node_id"] == hs.NODE_C

        ctl.observe(
            authenticated_principal=hs.DEV_A,
            trusted_tenant_id=decision["trusted"]["trusted_tenant_id"],
            claimed_node_id=decision["claims"]["claimed_node_id"],
            claimed_tenant_id=hs.TENANT_BETA,
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n11_topic_payload_stream_mismatch(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    payload = synth_heartbeat(
        f01,
        node_id=node_a.node_id,
        boot_id=node_a.boot_id,
        session_id=node_a.session_id,
        binding_revision=node_a.binding_revision,
        environment=node_a.deployment_environment,
        sequence=311,
    )

    with recorder.control(
        "A7-N11",
        family=FAMILY,
        title="a heartbeat payload published on the telemetry topic",
        expected=(
            "the broker-derived source topic says telemetry while the payload says heartbeat; "
            "refused at trusted_context.stream_capability"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.stream_capability",
    ) as ctl:
        boundary = start_boundary(boundaries, "n11", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.stream_capability", decision["stage"]
        assert decision["f01_outcome"] == "accepted"
        assert decision["claims"]["claimed_stream"] == "heartbeat"
        assert decision["transport"]["broker_source_topic"] == topic_of(hs.NODE_A, "telemetry")

        ctl.observe(
            broker_source_topic=decision["transport"]["broker_source_topic"],
            claimed_stream=decision["claims"]["claimed_stream"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n12_spoofed_client_id_with_conflicting_claim(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_b = registry.node(hs.NODE_B)
    payload = synth_telemetry(
        f01,
        node_id=node_b.node_id,
        boot_id=node_b.boot_id,
        session_id=node_b.session_id,
        binding_revision=node_b.binding_revision,
        environment=node_b.deployment_environment,
        channels=[node_b.channels[0]],
        sequence=312,
    )

    with recorder.control(
        "A7-N12",
        family=FAMILY,
        title="device A presents device B's client id and claims device B in the payload",
        expected=(
            "refused at trusted_context.identity_claim: the presented client id is recorded but "
            "never used for authorization"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.identity_claim",
    ) as ctl:
        boundary = start_boundary(boundaries, "n12", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices,
            client_id="a7-dev-b-1",
            port=port,
            principal=hs.DEV_A,
            passwords=passwords,
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.identity_claim"
        assert decision["transport"]["broker_client_id"] == "a7-dev-b-1"
        assert decision["trusted"]["trusted_principal"] == hs.DEV_A
        assert decision["trusted"]["trusted_node_id"] == hs.NODE_A
        assert decision["claims"]["claimed_node_id"] == hs.NODE_B

        ctl.observe(
            presented_client_id="a7-dev-b-1",
            authenticated_principal=hs.DEV_A,
            claimed_node_id=hs.NODE_B,
            trusted_node_id=hs.NODE_A,
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            connect=connect.summary(),
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n13_caller_metadata_cannot_override_principal(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_b = registry.node(hs.NODE_B)
    payload = synth_telemetry(
        f01,
        node_id=node_b.node_id,
        boot_id=node_b.boot_id,
        session_id=node_b.session_id,
        binding_revision=node_b.binding_revision,
        environment=node_b.deployment_environment,
        channels=[node_b.channels[0]],
        sequence=313,
    )
    forged = [
        ("a7-authenticated", "true"),
        ("a7-authenticated-principal", hs.DEV_B),
        ("a7-client-id", "a7-dev-b-1"),
        ("a7-source-topic", topic_of(hs.NODE_B, "telemetry")),
        ("a7-synthetic", "true"),
    ]

    with recorder.control(
        "A7-N13",
        family=FAMILY,
        title="caller-controlled publisher metadata cannot override the trusted principal",
        expected=(
            "the forged a7-* user properties are not forwarded and the conflicting payload claim "
            "is refused at trusted_context.identity_claim"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.identity_claim",
    ) as ctl:
        boundary = start_boundary(boundaries, "n13", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(
            topic_of(hs.NODE_A, "telemetry"), payload, qos=1, properties=publish_properties(user=forged)
        )
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert record["observed"]["user_properties"] == []
        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.identity_claim"
        assert decision["trusted"]["trusted_principal"] == hs.DEV_A
        assert decision["claims"]["claimed_node_id"] == hs.NODE_B

        ctl.observe(
            forged_properties_sent=forged,
            forged_properties_delivered=record["observed"]["user_properties"],
            trusted_principal=decision["trusted"]["trusted_principal"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# trusted-context negatives (principal, mapping, lifecycle, capability)
# ---------------------------------------------------------------------------
def test_n14_missing_principal_anonymous_publish(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope_anon")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    payload = node_message(f01, node_a, stream="telemetry", sequence=314)

    with recorder.control(
        "A7-N14",
        family=FAMILY,
        title="an anonymous publisher produces an envelope with no principal",
        expected=(
            "the adapter emits a7_authenticated=false and a null username; the boundary refuses "
            "at trusted_context.principal_present"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.principal_present",
    ) as ctl:
        boundary = start_boundary(boundaries, "n14", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-anon-1", port=port, principal=None, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.principal_present"
        assert decision["transport"]["broker_authenticated_flag"] is False
        assert record["raw_sha256"] == sha256_hex(payload)

        ctl.observe(
            broker_authenticated_flag=decision["transport"]["broker_authenticated_flag"],
            decision_stage=decision["stage"],
            reason=decision["reason"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            connect=connect.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "This broker instance deliberately allows anonymous connections so that the "
            "missing-principal path can be executed; the production configuration must not."
        )
        ctl.finish("PASS")


def test_n15_unknown_device_mapping(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope_broad")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    payload = node_message(f01, node_a, stream="telemetry", sequence=315)

    with recorder.control(
        "A7-N15",
        family=FAMILY,
        title="an authenticated principal with no server-owned node mapping",
        expected=(
            "the broker authenticates the principal and forwards it, but the boundary refuses at "
            "trusted_context.principal_mapping"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.principal_mapping",
    ) as ctl:
        boundary = start_boundary(boundaries, "n15", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices,
            client_id="a7-unknown-1",
            port=port,
            principal=hs.UNKNOWN_PRINCIPAL,
            passwords=passwords,
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.principal_mapping"
        assert decision["trusted"]["trusted_principal"] == hs.UNKNOWN_PRINCIPAL
        assert "trusted_node_id" not in decision["trusted"]

        ctl.observe(
            authenticated_principal=hs.UNKNOWN_PRINCIPAL,
            decision_stage=decision["stage"],
            reason=decision["reason"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "Broker authentication alone is not authorization: a valid credential with no "
            "server-owned mapping produces no trusted request context."
        )
        ctl.finish("PASS")


def test_n16_stale_session(brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    payload = node_message(f01, node_a, stream="telemetry", sequence=316)

    with recorder.control(
        "A7-N16",
        family=FAMILY,
        title="a payload carrying a superseded session id",
        expected=(
            "after the server-owned session is rotated, the old session id is refused at "
            "trusted_context.session_binding"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.session_binding",
    ) as ctl:
        boundary = start_boundary(boundaries, "n16", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mutation = boundary.command(
            cmd="lifecycle", op="rotate_session", node_id=hs.NODE_A, session_id="synth-session-a2"
        )
        assert mutation["ok"], mutation
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.session_binding"
        assert decision["claims"]["claimed_session_id"] == "synth-session-a1"
        assert decision["trusted"]["trusted_session_id"] == "synth-session-a2"

        ctl.observe(
            claimed_session_id=decision["claims"]["claimed_session_id"],
            trusted_session_id=decision["trusted"]["trusted_session_id"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            lifecycle_mutation=mutation,
            boundary=boundary.describe(),
        )
        ctl.note(
            "The session rotation is a synthetic server-owned state mutation applied inside the "
            "isolated harness; it is not an authoritative F02-B4 session service."
        )
        ctl.finish("PASS")


def test_n17_stale_boot(brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    payload = node_message(f01, node_a, stream="telemetry", sequence=317)

    with recorder.control(
        "A7-N17",
        family=FAMILY,
        title="a payload carrying a superseded boot id",
        expected=(
            "after the server-owned boot is superseded (session unchanged), the old boot id is "
            "refused at trusted_context.boot_binding"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.boot_binding",
    ) as ctl:
        boundary = start_boundary(boundaries, "n17", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mutation = boundary.command(
            cmd="lifecycle",
            op="new_boot",
            node_id=hs.NODE_A,
            boot_id="synth-boot-a2",
            session_id=node_a.session_id,  # unchanged so the boot stage is isolated
        )
        assert mutation["ok"], mutation
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.boot_binding", decision["stage"]
        assert decision["claims"]["claimed_boot_id"] == "synth-boot-a1"
        assert decision["trusted"]["trusted_boot_id"] == "synth-boot-a2"

        ctl.observe(
            claimed_boot_id=decision["claims"]["claimed_boot_id"],
            trusted_boot_id=decision["trusted"]["trusted_boot_id"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            lifecycle_mutation=mutation,
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n18_stale_binding_revision(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    payload = node_message(f01, node_a, stream="telemetry", sequence=318)

    with recorder.control(
        "A7-N18",
        family=FAMILY,
        title="a payload carrying a superseded binding revision",
        expected=(
            "after the server-owned binding revision advances, the old revision is refused at "
            "trusted_context.binding_revision"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.binding_revision",
    ) as ctl:
        boundary = start_boundary(boundaries, "n18", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mutation = boundary.command(
            cmd="lifecycle", op="set_binding_revision", node_id=hs.NODE_A, binding_revision=4
        )
        assert mutation["ok"], mutation
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.binding_revision"
        assert decision["claims"]["claimed_binding_revision"] == 3
        assert decision["trusted"]["trusted_binding_revision"] == 4

        ctl.observe(
            claimed_binding_revision=decision["claims"]["claimed_binding_revision"],
            trusted_binding_revision=decision["trusted"]["trusted_binding_revision"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            lifecycle_mutation=mutation,
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n19_unauthorized_stream_capability(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope_broad")
    port = broker.spec.listeners[0].port
    node_b = registry.node(hs.NODE_B)
    payload = synth_ack(
        f01,
        node_id=node_b.node_id,
        boot_id=node_b.boot_id,
        session_id=node_b.session_id,
        binding_revision=node_b.binding_revision,
        environment=node_b.deployment_environment,
        sequence=319,
    )

    with recorder.control(
        "A7-N19",
        family=FAMILY,
        title="a device publishes a stream it is not bound to",
        expected=(
            "with a deliberately broad device ACL the message reaches the boundary and is refused "
            "at trusted_context.stream_capability"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.stream_capability",
    ) as ctl:
        boundary = start_boundary(boundaries, "n19", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-b-1", port=port, principal=hs.DEV_B, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_B, "ack"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.stream_capability", decision["stage"]
        assert decision["f01_outcome"] == "accepted"
        assert decision["claims"]["claimed_stream"] == "ack"
        assert "ack" not in node_b.streams

        ctl.observe(
            node_bound_streams=list(node_b.streams),
            claimed_stream=decision["claims"]["claimed_stream"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "The broad ACL is used only to reach the trusted-context stage; with the intended ACL "
            "the broker refuses the same publish earlier (see A7-N04)."
        )
        ctl.finish("PASS")


def test_n20_unauthorized_channel_capability(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_b = registry.node(hs.NODE_B)
    node_a = registry.node(hs.NODE_A)
    payload = synth_telemetry(
        f01,
        node_id=node_b.node_id,
        boot_id=node_b.boot_id,
        session_id=node_b.session_id,
        binding_revision=node_b.binding_revision,
        environment=node_b.deployment_environment,
        channels=[node_a.channels[1]],  # synth-soil-t is bound to device A only
        sequence=320,
    )

    with recorder.control(
        "A7-N20",
        family=FAMILY,
        title="a device reports a channel it is not bound to",
        expected="refused at trusted_context.channel_capability",
        causal_stage=f"{TRUSTED_CONTEXT}.channel_capability",
    ) as ctl:
        boundary = start_boundary(boundaries, "n20", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-b-1", port=port, principal=hs.DEV_B, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_B, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.channel_capability", decision["stage"]
        assert decision["f01_outcome"] == "accepted"
        assert decision["claims"]["claimed_channel_ids"] == [node_a.channels[1]]

        ctl.observe(
            node_bound_channels=list(node_b.channels),
            claimed_channel_ids=decision["claims"]["claimed_channel_ids"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n21_unauthorized_resource_capability(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node = registry.node(hs.NODE_VEC_MAIN)
    content, session_id = f01.content_from_vector("result")
    body = json.loads(json.dumps(content["body"]))
    body["resource_key"] = 'vent_v1:["demo-farm","other-plot","a"]'
    payload = f01.rebuild(
        "result",
        body=body,
        sequence=321,
        event_id="evt-a7-resource-negative",
    )

    with recorder.control(
        "A7-N21",
        family=FAMILY,
        title="a result references a resource the node does not hold",
        expected="refused at trusted_context.resource_capability",
        causal_stage=f"{TRUSTED_CONTEXT}.resource_capability",
    ) as ctl:
        boundary = start_boundary(boundaries, "n21", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-vec-main-1", port=port, principal=hs.VEC_MAIN, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_VEC_MAIN, "result"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.resource_capability", decision["stage"]
        assert decision["f01_outcome"] == "accepted"
        assert decision["claims"]["claimed_resource_key"] == 'vent_v1:["demo-farm","other-plot","a"]'
        assert node.resource_keys("window") == ('vent_v1:["demo-farm","demo-plot","a"]', 'vent_v1:["demo-farm","demo-plot","b"]')

        ctl.observe(
            granted_window_resources=list(node.resource_keys("window")),
            claimed_resource_key=decision["claims"]["claimed_resource_key"],
            decision_stage=decision["stage"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "A structurally valid result is not an authorized result: the resource grant is "
            "server-owned. This is a harness authorization model, not the F03 command ledger."
        )
        ctl.finish("PASS")


def test_n22_revoked_credential(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    payload = node_message(f01, node_a, stream="telemetry", sequence=322)

    with recorder.control(
        "A7-N22",
        family=FAMILY,
        title="a revoked principal is refused even though the broker still authenticates it",
        expected="refused at trusted_context.credential_lifecycle",
        causal_stage=f"{TRUSTED_CONTEXT}.credential_lifecycle",
    ) as ctl:
        boundary = start_boundary(boundaries, "n22", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mutation = boundary.command(cmd="lifecycle", op="revoke_principal", principal=hs.DEV_A)
        assert mutation["ok"], mutation
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert published.published and published.reason_code == 0, (
            "the broker still authenticates the credential; revocation is server-side"
        )
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.credential_lifecycle", decision["stage"]

        ctl.observe(
            broker_still_authenticates=True,
            decision_stage=decision["stage"],
            reason=decision["reason"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            lifecycle_mutation=mutation,
            boundary=boundary.describe(),
        )
        ctl.note(
            "Transport authentication and server-side authorization are separate decisions; a "
            "revoked credential must be refused by the trusted context even when the transport "
            "session is still valid."
        )
        ctl.finish("PASS")


def test_n23_camera_upload_interlock(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    payload = f01.vector("image_upload_1").wire_bytes

    with recorder.control(
        "A7-N23",
        family=FAMILY,
        title="camera image_upload metadata is refused on the MQTT transport",
        expected=(
            "the accepted image_upload metadata vector is structurally valid but is refused at "
            "trusted_context.stream_capability because the fixture does not grant image_upload; no image bytes are transported"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.stream_capability",
    ) as ctl:
        boundary = start_boundary(boundaries, "n23", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-vec-cam-1", port=port, principal=hs.VEC_CAM, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic_of(hs.NODE_VEC_CAM, "image_upload"), payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.stream_capability", decision["stage"]
        assert decision["f01_outcome"] == "accepted"
        assert record["raw_sha256"] == sha256_hex(payload)
        assert record["raw_len"] == len(payload)

        ctl.observe(
            vector="image_upload_1",
            payload_len=record["raw_len"],
            f01_outcome=decision["f01_outcome"],
            decision_stage=decision["stage"],
            image_bytes_transported=False,
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.note(
            "Only accepted metadata vectors were carried; no camera JPEG or image bytes exist in "
            "this experiment. The camera upload boundary remains HTTPS with its own identity."
        )
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# failure-mode probes (deliberately broken configuration)
# ---------------------------------------------------------------------------
def test_n24_trusted_namespace_forgery_under_broken_acl(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    """Deliberately misconfigured ACL: a device is granted write access to the
    trusted namespace. The forgery must then succeed, which is the point."""
    broker = brokers.get("envelope_trustedwrite")
    port = broker.spec.listeners[0].port
    node_b = registry.node(hs.NODE_B)
    payload = synth_telemetry(
        f01,
        node_id=node_b.node_id,
        boot_id=node_b.boot_id,
        session_id=node_b.session_id,
        binding_revision=node_b.binding_revision,
        environment=node_b.deployment_environment,
        channels=[node_b.channels[0]],
        sequence=324,
    )
    source_topic = topic_of(hs.NODE_B, "telemetry")
    import base64

    forged_envelope = json.dumps(
        {
            "a7_envelope": "1",
            "a7_synthetic": True,
            "a7_authenticated": True,
            "a7_authenticated_username": hs.DEV_B,  # forged: the real principal is dev-a
            "a7_client_id": "a7-dev-b-1",
            "a7_source_topic": source_topic,
            "a7_qos": 1,
            "a7_retain": False,
            "a7_payload_len": len(payload),
            "a7_payload_b64": base64.b64encode(payload).decode("ascii"),
        },
        separators=(",", ":"),
    ).encode("utf-8")

    with recorder.control(
        "A7-N24",
        family=FAMILY,
        title="failure-mode probe: forged envelope written straight into the trusted namespace",
        expected=(
            "with a deliberately misconfigured ACL that grants a device write access to "
            "a7/trusted/#, the forged envelope is admitted by the boundary as node B. This "
            "confirms that the trusted-namespace write ACL is a mandatory invariant of the "
            "subscribe-based boundary and is not enforced by the adapter itself"
        ),
        causal_stage="none_failure_mode_confirmed",
    ) as ctl:
        boundary = start_boundary(boundaries, "n24", port=port, mode="envelope", passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(f"{registry.trusted_prefix}{source_topic}", forged_envelope, qos=1)
        assert published.published and published.reason_code == 0, published.summary()
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is True, (
            "the forgery was expected to succeed under the broken ACL; if it does not, the "
            f"control's premise changed: {decision}"
        )
        assert decision["trusted"]["trusted_principal"] == hs.DEV_B
        assert decision["trusted"]["trusted_node_id"] == hs.NODE_B
        assert record["raw_sha256"] == sha256_hex(payload)
        assert not broker.log_lines(r"A7-PLUGIN", since_offset=mark), (
            "the adapter must ignore topics already inside the trusted namespace"
        )

        ctl.observe(
            real_authenticated_principal=hs.DEV_A,
            forged_principal=hs.DEV_B,
            admitted=decision["admitted"],
            trusted_node_id=decision["trusted"]["trusted_node_id"],
            adapter_ran=False,
            failure_mode="trusted_namespace_write_acl_violated",
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
            acl_path=str(brokers.acl_paths["envelope_trustedwrite"]),
        )
        ctl.note(
            "This is a genuine negative result for the subscribe-based boundary design: identity "
            "propagation is only as strong as the ACL that protects the trusted namespace. A "
            "broker-side MAC or an in-process hand-off would remove this surface; neither was "
            "executed here."
        )
        ctl.finish("PASS")


def test_n25_property_mode_forgery_outside_pattern(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    """Deliberately narrow source pattern: a device forges broker properties on a
    topic the adapter does not cover."""
    broker = brokers.get("property_narrow")
    port = broker.spec.listeners[0].port
    node_c = registry.node(hs.NODE_C)
    payload = synth_heartbeat(
        f01,
        node_id=node_c.node_id,
        boot_id=node_c.boot_id,
        session_id=node_c.session_id,
        binding_revision=node_c.binding_revision,
        environment=node_c.deployment_environment,
        sequence=325,
    )
    topic = topic_of(hs.NODE_C, "heartbeat")  # not covered by the narrow telemetry pattern
    forged = [
        ("a7-authenticated", "true"),
        ("a7-authenticated-principal", hs.DEV_C),
        ("a7-client-id", "a7-dev-c-1"),
        ("a7-source-topic", topic),
        ("a7-synthetic", "true"),
    ]

    with recorder.control(
        "A7-N25",
        family=FAMILY,
        title="failure-mode probe: property-mode forgery on a topic outside the adapter pattern",
        expected=(
            "with a source pattern that covers only telemetry, a device can publish a heartbeat "
            "carrying forged broker properties; the adapter does not run and the boundary admits "
            "the forged identity. This confirms that property mode requires the adapter pattern "
            "to cover every topic the boundary can read"
        ),
        causal_stage="none_failure_mode_confirmed",
    ) as ctl:
        boundary = start_boundary(
            boundaries,
            "n25",
            port=port,
            mode="property",
            passwords=passwords,
            subscriptions=[{"topic": f"{registry.topic_prefix}/#", "qos": 1}],
        )
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic, payload, qos=1, properties=publish_properties(user=forged))
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is True, (
            "the forgery was expected to succeed outside the adapter pattern; if it does not, "
            f"the control's premise changed: {decision}"
        )
        assert decision["trusted"]["trusted_principal"] == hs.DEV_C
        assert decision["trusted"]["trusted_node_id"] == hs.NODE_C
        assert decision["trusted"]["trusted_tenant_id"] == hs.TENANT_BETA
        assert not broker.log_lines(r"A7-PLUGIN property", since_offset=mark)

        ctl.observe(
            real_authenticated_principal=hs.DEV_A,
            forged_principal=hs.DEV_C,
            forged_tenant=hs.TENANT_BETA,
            admitted=decision["admitted"],
            adapter_pattern=hs.SOURCE_PATTERN.replace("+/+/+", "+/+/telemetry"),
            adapter_ran=False,
            failure_mode="property_mode_pattern_coverage_violated",
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
            acl_path=str(brokers.acl_paths["property_narrow"]),
        )
        ctl.note(
            "Property mode has no namespace isolation: the boundary reads device topics directly, "
            "so any readable topic outside the adapter pattern is a forgery vector."
        )
        ctl.finish("PASS")


def test_n26_property_mode_uncovered_topic_without_forgery(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    broker = brokers.get("property_narrow")
    port = broker.spec.listeners[0].port
    node_a = registry.node(hs.NODE_A)
    payload = node_message(f01, node_a, stream="heartbeat", sequence=326)
    topic = topic_of(hs.NODE_A, "heartbeat")

    with recorder.control(
        "A7-N26",
        family=FAMILY,
        title="an uncovered topic without forged properties is still refused",
        expected=(
            "the boundary refuses at trusted_context.envelope_structure because the broker "
            "properties are absent; this isolates A7-N25 to the forged-properties case"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.envelope_structure",
    ) as ctl:
        boundary = start_boundary(
            boundaries,
            "n26",
            port=port,
            mode="property",
            passwords=passwords,
            subscriptions=[{"topic": f"{registry.topic_prefix}/#", "qos": 1}],
        )
        device, connect = connect_device(
            devices, client_id="a7-dev-a-1", port=port, principal=hs.DEV_A, passwords=passwords
        )
        assert connect.connected, connect.summary()
        mark = broker.mark()
        published = device.publish(topic, payload, qos=1)
        assert published.published and published.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1
        record = messages[0]
        decision = record["decision"]

        assert decision["admitted"] is False
        assert decision["stage"] == "trusted_context.envelope_structure", decision["stage"]
        assert record["observed"]["user_properties"] == []

        ctl.observe(
            observed_user_properties=record["observed"]["user_properties"],
            decision_stage=decision["stage"],
            reason=decision["reason"],
            admitted=False,
        )
        ctl.evidence(
            broker_lines=broker_view(broker, mark),
            receiver=receiver_view(record),
            publisher=published.summary(),
            boundary=boundary.describe(),
        )
        ctl.finish("PASS")


def test_n27_camera_capture_status_is_admitted(
    brokers, boundaries, devices, passwords, f01, registry, recorder, topic_of
):
    """A7-N27. The positive counterpart to A7-N23: the stream the camera IS permitted to send is admitted.

    Without this control every camera assertion in the corpus is a denial, so "the camera is
    restricted to capture_status" was only ever demonstrated in its negative direction. A run of
    only denials cannot distinguish a correctly restricted camera from a camera that is refused
    everything, which is the failure mode the interlock exists to prevent.
    """
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    payload = f01.vector("capture_status").wire_bytes

    with recorder.control(
        "A7-N27",
        family=FAMILY,
        title="camera capture_status metadata is admitted on the MQTT transport",
        expected=(
            "the accepted capture_status vector is structurally accepted by F01 and admitted at "
            "trusted_context.accepted for the camera principal, while the interlock continues to "
            "refuse image_upload"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.accepted",
    ) as ctl:
        boundary = start_boundary(boundaries, "n27", port=port, mode="envelope",
                                 passwords=passwords)
        device, connect = connect_device(
            devices, client_id="a7-vec-cam-1", port=port, principal=hs.VEC_CAM,
            passwords=passwords,
        )
        assert connect.connected, connect.summary()
        topic = topic_of(hs.NODE_VEC_CAM, "capture_status")
        published = device.publish(topic, payload, qos=1)
        # Record the broker's own verdict before asserting on it, so a refusal is diagnosable from
        # the evidence rather than only from a pytest traceback.
        ctl.observe(
            publish_topic=topic,
            puback_reason_code=published.reason_code,
            published=published.published,
            payload_sha256=sha256_hex(payload),
            payload_len=len(payload),
            broker_mark=broker.mark(),
        )
        assert published.published and published.reason_code == 0, (
            f"publish to {topic} was refused with reason {published.reason_code}; "
            f"the ACL grants this topic to the camera principal, so a refusal here means the "
            f"broker did not authorize or could not route the message")
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1, messages
        record = messages[0]
        decision = record["decision"]

        assert decision["f01_outcome"] == "accepted", decision
        assert decision["admitted"] is True, (
            f"capture_status must be admitted for the camera principal; decision={decision}")
        assert decision["stage"] == "trusted_context.accepted", decision["stage"]
        assert record["raw_sha256"] == sha256_hex(payload)
        assert record["raw_len"] == len(payload)

        ctl.finish(
            vector="capture_status",
            payload_len=record["raw_len"],
            f01_outcome=decision["f01_outcome"],
            decision_stage=decision["stage"],
            claimed_stream=(decision.get("claims") or {}).get("claimed_stream"),
            admitted=True,
        )


def test_n28_camera_capture_status_admitted_on_selected_tls(
    brokers, boundaries, devices, passwords, pki, f01, registry, recorder, topic_of
):
    """A7-N28. Camera admission on the *selected supported TLS* profile.

    A7-N27 established camera admission on the plaintext ``envelope`` profile. The selected
    supported transport is ``envelope_supported_tls``, and a control that admits the camera on a
    plaintext listener says nothing about the profile the product actually runs. A5 (``a5e26bba``,
    raw sha256 ``e60a2f70...``) previously exercised this broker, so this control re-establishes the
    admission on the profile the manifest attributes to selected TLS rather than re-running the six
    accepted camera ACL denial investigations, which stay untouched.

    Both directions are observed on the same TLS listener: capture_status is admitted end to end
    (F01 accepted -> trusted_context.accepted) and image_upload is still refused at
    trusted_context.stream_capability with no image bytes transported.
    """
    # The selected supported profile is only a supported profile when it runs with its built-in
    # validator and registry. Constructing it through the manager would silently start an
    # unvalidated broker with the right name, so it is built the same way test_13 builds it.
    from a7h.infra import Broker  # noqa: PLC0415 - mirrors the supported-profile construction
    broker = Broker(brokers.toolchain, brokers.run_root,
                    brokers._spec("envelope_supported_tls"), supported_registry=registry)
    brokers._all.append(broker)
    broker.start()
    port = broker.spec.listeners[0].port
    assert broker.spec.listeners[0].kind == "tls", broker.spec.listeners[0]
    tls = {"cafile": str(pki["ca_crt"])}
    payload = f01.vector("capture_status").wire_bytes
    # TLS is a property of the listener, not of the device: the boundary receiver observes the same
    # listener the device publishes to, so it has to authenticate over TLS too or it never connects.


    with recorder.control(
        "A7-N28",
        family=FAMILY,
        title="camera capture_status is admitted on the selected supported TLS profile",
        expected=(
            "on the server-authenticated TLS listener the capture_status vector is accepted by F01 "
            "and admitted at trusted_context.accepted for the camera principal, while image_upload "
            "remains refused at trusted_context.stream_capability"
        ),
        causal_stage=f"{TRUSTED_CONTEXT}.accepted",
    ) as ctl:
        # The receiver's mode names the *envelope evaluator* it runs, not the broker profile: the
        # transport is the TLS listener, the evaluation is the trusted-context envelope model.
        # Passing the broker's name here silently selected plain evaluation and reported
        # f01_outcome "not_reached" while looking like a profile mismatch.
        boundary = start_boundary(boundaries, "n28", port=port, mode="envelope",
                                 passwords=passwords, tls=tls)
        device, connect = connect_device(
            devices, client_id="a7-tls-cam-1", port=port, principal=hs.VEC_CAM,
            passwords=passwords, tls=tls,
        )
        assert connect.connected, connect.summary()
        # The transport really is server-authenticated TLS: record the negotiated properties rather
        # than asserting the profile by name.
        tls_state = connect.tls or {}
        assert tls_state.get("verify_mode") == "CERT_REQUIRED", tls_state
        assert tls_state.get("check_hostname") is True, tls_state

        topic = topic_of(hs.NODE_VEC_CAM, "capture_status")
        published = device.publish(topic, payload, qos=1)
        ctl.observe(
            publish_topic=topic,
            puback_reason_code=published.reason_code,
            published=published.published,
            payload_sha256=sha256_hex(payload),
            payload_len=len(payload),
            broker_mark=broker.mark(),
            listener_kind=broker.spec.listeners[0].kind,
            tls_verify_mode=tls_state.get("verify_mode"),
            tls_check_hostname=tls_state.get("check_hostname"),
        )
        assert published.published and published.reason_code == 0, (
            f"publish to {topic} over TLS was refused with reason {published.reason_code}")
        messages = boundary.wait_messages(1, timeout=5.0)
        assert len(messages) == 1, messages
        record = messages[0]
        decision = record["decision"]
        assert decision["f01_outcome"] == "accepted", decision
        assert decision["admitted"] is True, decision
        assert decision["stage"] == "trusted_context.accepted", decision["stage"]
        assert record["raw_sha256"] == sha256_hex(payload)

        # The interlock still refuses image_upload on this same profile.
        image_payload = f01.vector("image_upload_1").wire_bytes
        image_topic = topic_of(hs.NODE_VEC_CAM, "image_upload")
        image = device.publish(image_topic, image_payload, qos=1)
        # ``wait_messages`` returns the *cumulative* journal, so the image_upload record is the
        # second one. Indexing [0] re-read the capture_status message and compared the positive
        # admission against the denial assertion.
        received = boundary.wait_messages(2, timeout=5.0)
        denied = [m for m in received
                  if (m["decision"].get("claims") or {}).get("claimed_stream") == "image_upload"]
        ctl.finish(
            vector="capture_status",
            payload_len=record["raw_len"],
            f01_outcome=decision["f01_outcome"],
            decision_stage=decision["stage"],
            admitted=True,
            claimed_stream=(decision.get("claims") or {}).get("claimed_stream"),
            image_upload_puback_reason_code=image.reason_code,
            image_upload_admitted=bool(denied) and denied[0]["decision"]["admitted"],
            image_upload_decision_stage=(denied[0]["decision"]["stage"] if denied else None),
            image_upload_f01_outcome=(denied[0]["decision"]["f01_outcome"] if denied else None),
            image_bytes_transported=False,
        )
        # The interlock lives in the trusted context, not in the broker ACL: the broker accepts the
        # publish (as A7-N23 records) and the trusted context refuses it at stream_capability. What
        # must be false is that any image payload was carried forward.
        assert image.published and image.reason_code == 0, image.summary()
        assert denied, "image_upload should have been observed and refused at the boundary"
        assert denied[0]["decision"]["admitted"] is False, denied[0]["decision"]
        assert denied[0]["decision"]["stage"] == f"{TRUSTED_CONTEXT}.stream_capability", \
            denied[0]["decision"]["stage"]
        assert denied[0]["decision"]["f01_outcome"] == "accepted", denied[0]["decision"]
