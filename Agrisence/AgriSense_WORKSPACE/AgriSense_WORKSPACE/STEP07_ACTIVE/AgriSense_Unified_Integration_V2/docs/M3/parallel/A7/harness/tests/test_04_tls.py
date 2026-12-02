"""Development controls for real TLS connections; synthetic and isolated only."""
from __future__ import annotations

from a7h import harness_support as hs
from helpers import connect_device, node_message, receiver_view, sha256_hex, start_boundary


def test_tls_positive_end_to_end(brokers, boundaries, devices, passwords, pki, f01, registry, topic_of, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[0].port
    trust = {"cafile": str(pki["ca_crt"])}
    payload = node_message(f01, registry.node(hs.NODE_A), stream="telemetry", sequence=400)
    with recorder.control("A7-T01", family="tls", title="verified TLS publisher and receiver",
                          expected="both clients verify server, publish and receive the same raw bytes",
                          causal_stage="tls") as ctl:
        boundary = start_boundary(boundaries, "t01", port=port, mode="envelope", passwords=passwords, tls=trust)
        client, obs = connect_device(devices, client_id="a7-tls-device", port=port, principal=hs.DEV_A,
                                    passwords=passwords, tls=trust)
        assert obs.connected, obs.summary()
        assert obs.tls and obs.tls["verify_mode"] == "CERT_REQUIRED" and obs.tls["check_hostname"]
        pub = client.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert pub.published and pub.reason_code == 0, pub.summary()
        record = boundary.wait_record(lambda e: e.get("record") == "message" and e.get("raw_sha256") == sha256_hex(payload), timeout=5)
        assert record and record["decision"]["admitted"]
        ctl.observe(client=obs.summary(), publisher=pub.summary(), raw_sha256=sha256_hex(payload))
        ctl.evidence(receiver=receiver_view(record), boundary=boundary.describe())
        ctl.finish("PASS")


def test_tls_wrong_ca(brokers, devices, passwords, pki, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[2].port
    with recorder.control("A7-T02", family="tls", title="untrusted server CA refused",
                          expected="certificate verification rejects an untrusted CA", causal_stage="tls") as ctl:
        _, obs = connect_device(devices, client_id="a7-tls-untrusted", port=port, principal=hs.DEV_A,
                                passwords=passwords, tls={"cafile": str(pki["ca_crt"])}, timeout=3)
        assert not obs.connected and obs.exception_type == "SSLCertVerificationError", obs.summary()
        ctl.observe(connection=obs.summary())
        ctl.finish("PASS")


def test_tls_wrong_hostname(brokers, devices, passwords, pki, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[1].port
    with recorder.control("A7-T03", family="tls", title="wrong server identity refused",
                          expected="certificate verification rejects a hostname mismatch", causal_stage="tls") as ctl:
        _, obs = connect_device(devices, client_id="a7-tls-wronghost", port=port, principal=hs.DEV_A,
                                passwords=passwords, tls={"cafile": str(pki["ca_crt"])}, timeout=3)
        assert not obs.connected and obs.exception_type == "SSLCertVerificationError", obs.summary()
        assert "mismatch" in (obs.exception_text or "").lower(), obs.summary()
        ctl.observe(connection=obs.summary())
        ctl.finish("PASS")


def test_tls_plaintext_refused(brokers, devices, passwords, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[0].port
    with recorder.control("A7-T04", family="tls", title="plaintext is refused on a TLS listener",
                          expected="plaintext MQTT cannot establish a session and broker reports TLS failure", causal_stage="tls") as ctl:
        mark = broker.mark()
        _, obs = connect_device(devices, client_id="a7-tls-plaintext", port=port, principal=hs.DEV_A,
                                passwords=passwords, timeout=3)
        assert not obs.connected, obs.summary()
        lines = broker.wait_log(r"(SSL error|wrong version number|unknown protocol)", since_offset=mark, timeout=3)
        assert lines, broker.log_lines(".", since_offset=mark)
        ctl.observe(connection=obs.summary())
        ctl.evidence(broker_lines=lines)
        ctl.finish("PASS")


def test_mtls_authenticated_publisher(brokers, boundaries, devices, passwords, pki, f01, registry, topic_of, recorder):
    broker = brokers.get("tls")
    regular_port = broker.spec.listeners[0].port
    mtls_port = broker.spec.listeners[3].port
    trust = {"cafile": str(pki["ca_crt"])}
    client_tls = {**trust, "client_cert": str(pki["client_dev_a_crt"]), "client_key": str(pki["client_dev_a_key"])}
    payload = node_message(f01, registry.node(hs.NODE_A), stream="telemetry", sequence=401)
    with recorder.control("A7-T05", family="tls", title="mTLS certificate identity reaches the boundary",
                          expected="valid client certificate maps its CN to the broker principal", causal_stage="tls") as ctl:
        boundary = start_boundary(boundaries, "t05", port=regular_port, mode="envelope", passwords=passwords, tls=trust)
        # CONNECT username is intentionally different: with use_identity_as_username,
        # the broker must use the verified certificate CN, not this caller claim.
        client, obs = connect_device(devices, client_id="a7-mtls-device", port=mtls_port,
                                     principal=hs.DEV_B, passwords=passwords, tls=client_tls)
        assert obs.connected, obs.summary()
        pub = client.publish(topic_of(hs.NODE_A, "telemetry"), payload, qos=1)
        assert pub.published and pub.reason_code == 0, pub.summary()
        record = boundary.wait_record(lambda e: e.get("record") == "message" and e.get("raw_sha256") == sha256_hex(payload), timeout=5)
        assert record and record["decision"]["admitted"]
        assert record["decision"]["trusted"]["trusted_principal"] == hs.DEV_A
        ctl.observe(connection=obs.summary(), certificate_principal=hs.DEV_A,
                    connect_username=hs.DEV_B, publisher=pub.summary())
        ctl.evidence(receiver=receiver_view(record), boundary=boundary.describe())
        ctl.finish("PASS")


def test_mtls_missing_client_certificate(brokers, devices, passwords, pki, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[3].port
    with recorder.control("A7-T06", family="tls", title="mTLS listener requires a client certificate",
                          expected="missing client certificate is rejected at TLS handshake", causal_stage="tls") as ctl:
        mark = broker.mark()
        _, obs = connect_device(devices, client_id="a7-mtls-no-cert", port=port, principal=hs.DEV_A,
                                passwords=passwords, tls={"cafile": str(pki["ca_crt"])}, timeout=3)
        assert not obs.connected, obs.summary()
        lines = broker.wait_log(r"(peer did not return a certificate|certificate required|SSL error)", since_offset=mark, timeout=3)
        assert lines, broker.log_lines(".", since_offset=mark)
        ctl.observe(connection=obs.summary())
        ctl.evidence(broker_lines=lines)
        ctl.finish("PASS")


def test_mtls_untrusted_client_certificate(brokers, devices, passwords, pki, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[3].port
    tls = {"cafile": str(pki["ca_crt"]), "client_cert": str(pki["client_dev_a_untrusted_crt"]),
           "client_key": str(pki["client_dev_a_untrusted_key"])}
    with recorder.control("A7-T07", family="tls", title="mTLS listener rejects an untrusted client CA",
                          expected="untrusted client certificate fails verification at the broker", causal_stage="tls") as ctl:
        mark = broker.mark()
        _, obs = connect_device(devices, client_id="a7-mtls-untrusted", port=port, principal=hs.DEV_A,
                                passwords=passwords, tls=tls, timeout=3)
        assert not obs.connected, obs.summary()
        lines = broker.wait_log(r"(certificate verify failed|unknown ca|SSL error)", since_offset=mark, timeout=3)
        assert lines, broker.log_lines(".", since_offset=mark)
        ctl.observe(connection=obs.summary())
        ctl.evidence(broker_lines=lines)
        ctl.finish("PASS")
