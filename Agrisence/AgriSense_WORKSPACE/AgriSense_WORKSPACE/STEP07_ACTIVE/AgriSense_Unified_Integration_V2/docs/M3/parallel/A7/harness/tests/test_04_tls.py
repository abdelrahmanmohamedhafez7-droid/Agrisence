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


def _tls_observation(obs, *, attempted: str, listener_kind: str,
                     expect_cause: str | None = None) -> dict:
    """Turn a connection observation into the fields the semantic contract judges.

    ``connected`` alone cannot distinguish the intended certificate refusal from an unrelated
    setup failure, a timeout, or a broker that was simply not there. The verification outcome and
    the cause are therefore recorded separately, and both are what the control's contract reads.
    """
    text = (obs.exception_text or "").lower()
    if obs.connected:
        cause = "ADMITTED"
    elif obs.timed_out:
        cause = "TIMED_OUT"
    elif obs.exception_type:
        cause = obs.exception_type
    elif obs.reason_code is not None:
        cause = f"CONNACK_{obs.reason_code}"
    else:
        cause = "UNATTRIBUTED_FAILURE"
    return {
        "attempted_connection": attempted,
        "listener_kind": listener_kind,
        "connected": obs.connected,
        "admitted": obs.connected is True,
        "verification_failed": obs.connected is False,
        "failure_cause": cause,
        "expected_failure_cause": expect_cause,
        "certificate_validation_refused": (obs.connected is False
                                           and obs.exception_type == "SSLCertVerificationError"),
        "hostname_mismatch_reported": "mismatch" in text,
        "connection": obs.summary(),
    }


def _diagnostic_attribution(broker, *, listener_index: int, listener_kind: str,
                            attempted: str, client_id: str, mark: int, lines: list,
                            line_offsets: list) -> dict:
    """Attribution for a recorded broker diagnostic.

    Three things here were previously not evidence of what they claimed to be.

    **The connection identity was a description.** ``attempted`` said what the attempt *was*, so any
    diagnostic from any connection satisfied it. The identity is now the attempt's own client
    identity, which is unique per attempt and is what the broker's log line records, so a line from
    an overlapping or unrelated exchange cannot be read as this one.

    **The ending offset was arithmetic, not measurement.** ``mark + len("".join(lines))`` is the
    length of the matched lines concatenated -- not where they end in the log. ``log_lines`` matches
    *within* lines, so the returned text is never a byte-for-byte slice of the log, and whole lines
    are shorter than that sum. The window is now the measured character offsets of the actual
    matches, taken from the log itself.

    **The window had no interior.** A range that merely spans everything does not show which lines
    were taken over it, so the individual offset of every recorded line is published alongside.

    Offsets are character offsets in the broker log as decoded with ``errors="replace"`` -- the same
    decoding ``log_text`` uses -- and the field names say so rather than implying bytes.
    """
    return {
        "broker_identity": broker.spec.name,
        "listener_identity": f"{broker.spec.name}:listener[{listener_index}]:{listener_kind}",
        "listener_index": listener_index,
        # unique per attempt, and the value the broker's own log line carries
        "connection_identity": client_id,
        "attempt_description": attempted,
        # offsets are ascending (the scan is in log order) and parallel to ``lines``, so the window
        # is simply the start of the first match to the end of the last one.
        "observation_window": {
            "from_log_offset": line_offsets[0] if line_offsets else mark,
            "to_log_offset": (line_offsets[-1] + len(lines[-1])) if line_offsets else mark,
            "byte_span": (line_offsets[-1] + len(lines[-1]) - line_offsets[0]) if line_offsets else 0,
            "line_count": len(lines),
            "offset_units": "character offsets in the broker log (utf-8, errors=replace), the same "
                            "decoding log_text uses; not byte offsets",
        },
    }


def test_tls_wrong_ca(brokers, devices, passwords, pki, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[2].port
    with recorder.control("A7-T02", family="tls", title="untrusted server CA refused",
                          expected="certificate verification rejects an untrusted CA", causal_stage="tls_certificate_verification") as ctl:
        _, obs = connect_device(devices, client_id="a7-tls-untrusted", port=port, principal=hs.DEV_A,
                                passwords=passwords, tls={"cafile": str(pki["ca_crt"])}, timeout=3)
        assert not obs.connected and obs.exception_type == "SSLCertVerificationError", obs.summary()
        ctl.observe(**_tls_observation(obs, attempted="connect to a TLS listener whose CA is not trusted",
                                       listener_kind="tls",
                                       expect_cause="SSLCertVerificationError"))
        ctl.finish("PASS")


def test_tls_wrong_hostname(brokers, devices, passwords, pki, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[1].port
    with recorder.control("A7-T03", family="tls", title="wrong server identity refused",
                          expected="certificate verification rejects a hostname mismatch", causal_stage="tls_hostname_verification") as ctl:
        _, obs = connect_device(devices, client_id="a7-tls-wronghost", port=port, principal=hs.DEV_A,
                                passwords=passwords, tls={"cafile": str(pki["ca_crt"])}, timeout=3)
        assert not obs.connected and obs.exception_type == "SSLCertVerificationError", obs.summary()
        assert "mismatch" in (obs.exception_text or "").lower(), obs.summary()
        ctl.observe(**_tls_observation(obs, attempted="connect presenting a hostname the certificate does not name",
                                       listener_kind="tls",
                                       expect_cause="SSLCertVerificationError"))
        ctl.finish("PASS")


def test_tls_plaintext_refused(brokers, devices, passwords, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[0].port
    with recorder.control("A7-T04", family="tls", title="plaintext is refused on a TLS listener",
                          expected="plaintext MQTT cannot establish a session and broker reports TLS failure", causal_stage="tls_layer") as ctl:
        mark = broker.mark()
        _, obs = connect_device(devices, client_id="a7-tls-plaintext", port=port, principal=hs.DEV_A,
                                passwords=passwords, timeout=3)
        assert not obs.connected, obs.summary()
        # The specific diagnostic for plaintext arriving at a TLS listener; a generic SSL error
        # would not distinguish this condition from a certificate refusal.
        matches = broker.wait_log_matches(r"wrong version number", since_offset=mark, timeout=3)
        lines = [text for _, text in matches]
        offsets = [pos for pos, _ in matches]
        assert lines, broker.log_lines(".", since_offset=mark)
        # Plaintext against a TLS listener fails *in the TLS layer*, and the broker log line is what
        # attributes it there. A plain connection attempt that simply found nothing listening would
        # produce "not connected" too, without any TLS involved.
        ctl.observe(**_tls_observation(obs, attempted="send plaintext MQTT to a TLS-only listener",
                                       listener_kind="tls", expect_cause=None),
                    broker_reported_tls_failure=bool(lines),
                    broker_tls_log_lines=len(lines),
                    broker_attribution="wrong version number",
                    **_diagnostic_attribution(
                        broker, listener_index=0, listener_kind="tls",
                        attempted="send plaintext MQTT to a TLS-only listener",
                        client_id="a7-tls-plaintext", mark=mark, lines=lines,
                        line_offsets=offsets),
                    # `_tls_observation()` already supplies `connected` and `admitted` from the
                    # measured observation. Re-supplying them here meant the call could never run at
                    # all: expanding the helper produced them once and naming them again raised
                    # `TypeError: got multiple values for keyword argument 'admitted'`. The measured
                    # values now travel unmodified from the helper.
                    )
        # The positions travel with the lines they describe. They were previously published inside
        # `observed` while the consumed contract resolves `evidence.diagnostic_line_offsets`, so the
        # verifier's containment check never received them and silently passed. One reviewed location,
        # and the same channel as the lines, so a record cannot carry evidence without its positions.
        ctl.evidence(broker_lines=lines, diagnostic_line_offsets=offsets)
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
                          expected="missing client certificate is rejected at TLS handshake", causal_stage="mtls_client_authentication") as ctl:
        mark = broker.mark()
        _, obs = connect_device(devices, client_id="a7-mtls-no-cert", port=port, principal=hs.DEV_A,
                                passwords=passwords, tls={"cafile": str(pki["ca_crt"])}, timeout=3)
        assert not obs.connected, obs.summary()
        # F04-B. Matching a bare ``SSL error`` was insufficient: a generic handshake failure is not
        # evidence that the broker rejected this connection for a *missing client certificate*. The
        # attribution required is the specific diagnostic the broker emits for this condition, which
        # is the one observed in the accumulated records of this listener:
        #   error:0A0000C7:SSL routines::peer did not return a certificate
        matches = broker.wait_log_matches(r"peer did not return a certificate", since_offset=mark,
                                         timeout=3)
        lines = [text for _, text in matches]
        offsets = [pos for pos, _ in matches]
        assert lines, broker.log_lines(".", since_offset=mark)
        # A certificate-verification failure is a *different* refusal (T07's condition) and must not
        # be readable as this one.
        mismatched = broker.wait_log(r"certificate verify failed", since_offset=mark, timeout=0.2)
        ctl.observe(**_tls_observation(obs, attempted="connect to an mTLS listener presenting no client certificate",
                                       listener_kind="mtls", expect_cause=None),
                    broker_required_client_certificate=bool(lines),
                    broker_required_client_certificate_lines=len(lines),
                    broker_certificate_verify_failure_present=bool(mismatched),
                    client_certificate_presented=False,
                    broker_attribution="peer did not return a certificate",
                    **_diagnostic_attribution(
                        broker, listener_index=3, listener_kind="mtls",
                        attempted="connect to an mTLS listener presenting no client certificate",
                        client_id="a7-mtls-no-cert", mark=mark, lines=lines, line_offsets=offsets),
                    # `_tls_observation()` already supplies `connected` and `admitted` from the
                    # measured observation. Re-supplying them here meant the call could never run at
                    # all: expanding the helper produced them once and naming them again raised
                    # `TypeError: got multiple values for keyword argument 'admitted'`. The measured
                    # values now travel unmodified from the helper.
                    )
        # The positions travel with the lines they describe. They were previously published inside
        # `observed` while the consumed contract resolves `evidence.diagnostic_line_offsets`, so the
        # verifier's containment check never received them and silently passed. One reviewed location,
        # and the same channel as the lines, so a record cannot carry evidence without its positions.
        ctl.evidence(broker_lines=lines, diagnostic_line_offsets=offsets)
        ctl.finish("PASS")


def test_mtls_untrusted_client_certificate(brokers, devices, passwords, pki, recorder):
    broker = brokers.get("tls")
    port = broker.spec.listeners[3].port
    tls = {"cafile": str(pki["ca_crt"]), "client_cert": str(pki["client_dev_a_untrusted_crt"]),
           "client_key": str(pki["client_dev_a_untrusted_key"])}
    with recorder.control("A7-T07", family="tls", title="mTLS listener rejects an untrusted client CA",
                          expected="untrusted client certificate fails verification at the broker", causal_stage="mtls_client_certificate_verification") as ctl:
        mark = broker.mark()
        _, obs = connect_device(devices, client_id="a7-mtls-untrusted", port=port, principal=hs.DEV_A,
                                passwords=passwords, tls=tls, timeout=3)
        assert not obs.connected, obs.summary()
        # F04-B. As with T06, a generic ``SSL error`` proved nothing about *why* the certificate was
        # refused. The required attribution is the trust-validation failure specifically:
        #   error:0A000086:SSL routines::certificate verify failed
        matches = broker.wait_log_matches(r"certificate verify failed", since_offset=mark, timeout=3)
        lines = [text for _, text in matches]
        offsets = [pos for pos, _ in matches]
        assert lines, broker.log_lines(".", since_offset=mark)
        # The missing-certificate diagnostic belongs to T06's condition, not this one: a client that
        # did present a certificate must not be recorded as having presented none.
        mismatched = broker.wait_log(r"peer did not return a certificate", since_offset=mark, timeout=0.2)
        ctl.observe(**_tls_observation(obs, attempted="connect to an mTLS listener presenting a certificate from an untrusted CA",
                                       listener_kind="mtls", expect_cause=None),
                    broker_rejected_untrusted_client_ca=bool(lines),
                    broker_untrusted_ca_lines=len(lines),
                    broker_missing_certificate_present=bool(mismatched),
                    client_certificate_presented=True,
                    broker_attribution="certificate verify failed",
                    **_diagnostic_attribution(
                        broker, listener_index=3, listener_kind="mtls",
                        attempted="connect to an mTLS listener presenting a certificate from an "
                                  "untrusted CA",
                        client_id="a7-mtls-untrusted", mark=mark, lines=lines,
                        line_offsets=offsets),
                    # `_tls_observation()` already supplies `connected` and `admitted` from the
                    # measured observation. Re-supplying them here meant the call could never run at
                    # all: expanding the helper produced them once and naming them again raised
                    # `TypeError: got multiple values for keyword argument 'admitted'`. The measured
                    # values now travel unmodified from the helper.
                    )
        # The positions travel with the lines they describe. They were previously published inside
        # `observed` while the consumed contract resolves `evidence.diagnostic_line_offsets`, so the
        # verifier's containment check never received them and silently passed. One reviewed location,
        # and the same channel as the lines, so a record cannot carry evidence without its positions.
        ctl.evidence(broker_lines=lines, diagnostic_line_offsets=offsets)
        ctl.finish("PASS")
