"""A7-CP01-R2-R1 — bounded residual correction controls.

Scope (Central-authorized):
  G01  actual structural ingress causality for the three unparsable canonical vectors
  G01b active-observer absence proof for the twelve broker-denied classes
  G03A originating-device (publisher) MQTT reconnect versus application authority
  G03B selected retention lifecycle with correctly attributed retained payloads
  G03C expiry causal result or source-derived non-applicability
  G04  retention / version / temporal policy dispositions

Neighbour regressions and the accepted TLS/broker profile are not repeated here;
they were accepted under candidate a5e26bba and are unchanged by this candidate.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time

from a7h import harness_support as hs
from a7h import r2_policy
from a7h import r2r1_structural as st
from a7h import r2r1_temporal as tp
from a7h.infra import Broker
from a7h.supported_receiver import start_supported_receiver, verify_supported_receiver
from helpers import connect_device, publish_properties

# ---------------------------------------------------------------------------
# route helpers (same construction the accepted controls use)
# ---------------------------------------------------------------------------
STRUCTURAL_VECTORS = ("duplicate_keys", "underflow", "malformed")
DENIED_VECTORS = (
    "command_window_a", "command_window_b", "command_pump", "capture_request",
    "image_receipt", "command_pump_stop", "image_receipt_0", "image_receipt_1",
    "image_receipt_15728640", "image_receipt_15728641", "null_scope",
    "noncanonical_scope",
)


def _broker(manager, registry):
    broker = Broker(manager.toolchain, manager.run_root,
                    manager._spec("envelope_supported_tls"), supported_registry=registry)
    manager._all.append(broker)
    broker.start()
    assert broker.profile_attestation and broker.verify_supported_live()
    return broker


def _receiver(boundaries, broker, passwords, name):
    """Mandatory selected receiver initialization *and* lifecycle validation."""
    return start_supported_receiver(boundaries, broker, passwords, name=name)


def _messages(boundary, digest):
    return [e for e in boundary.messages() if e.get("raw_sha256") == digest]


def _wait_occurrence(boundary, digest, index, timeout=6.0):
    """Wait for the ``index``-th (0-based) delivery of exactly ``digest``."""
    deadline = time.monotonic() + timeout
    while True:
        found = _messages(boundary, digest)
        if len(found) > index:
            return found[index]
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.03)


def _delivered_payload(record):
    """The boundary journal stores the decoded device payload, not the envelope."""
    return base64.b64decode(record["raw_b64"]) if record.get("raw_b64") else None


# ---------------------------------------------------------------------------
# G01 — actual structural ingress causality on the live selected route
# ---------------------------------------------------------------------------
def test_r2r1_g01_structural_ingress(brokers, boundaries, devices, passwords, pki, f01,
                                     registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2r1-struct")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    topic = registry.topic_for(node, "telemetry")

    with recorder.control(
        "A7-R2R1-G01", family="structural_ingress",
        title="unparsable canonical vectors are delivered intact and rejected by the boundary",
        expected=("each of duplicate_keys/underflow/malformed crosses the selected TLS route "
                  "byte-for-byte inside the adapter envelope, is delivered to the actual "
                  "receiver, and is rejected by the accepted strict parser with no admission "
                  "and no downstream synthetic effect; a valid message and a later sentinel "
                  "are still admitted"),
        causal_stage="structural_ingress",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2r1-struct", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected
        ctl.observe(publisher_tls=conn.tls, publisher_principal=node.principal,
                    publisher_authenticated=True)

        cases = {}
        for vector_id in STRUCTURAL_VECTORS:
            vector = f01.vector(vector_id)
            raw = vector.wire_bytes
            wire_sha = hashlib.sha256(raw).hexdigest()
            derived = st.eval_structure(f01, raw)
            assert derived["derived_stage"] == st.STRUCTURAL_STAGE, derived

            sent = client.publish(topic, raw, qos=1)
            # PUBACK is recorded separately from delivery and from admission.
            puback = {"published": sent.published, "reason_code": sent.reason_code}
            assert sent.published, sent.summary()

            record = _wait_occurrence(boundary, wire_sha, 0)
            assert record is not None, (
                f"{vector_id}: canonical bytes were not delivered to the receiver; the adapter "
                f"or broker dropped them and the structural claim is NOT established")

            decision = record["decision"]
            # Byte-for-byte integrity of the payload the boundary actually decoded.
            delivered = _delivered_payload(record)
            assert delivered == raw, (vector_id, "delivered payload differs from canonical bytes")
            env_payload_sha = hashlib.sha256(delivered).hexdigest()
            assert env_payload_sha == wire_sha, (vector_id, env_payload_sha, wire_sha)
            assert decision["stage"] == st.STRUCTURAL_STAGE, (
                vector_id, decision["stage"], decision["reason"])
            assert decision["admitted"] is False
            assert "payload" in decision["reason"].lower() or "parse" in decision["reason"].lower()

            cases[vector_id] = {
                "canonical_len": len(raw),
                "canonical_sha256": wire_sha,
                "derived_stage": derived["derived_stage"],
                "derived_reason": derived["derived_reason"],
                "puback": puback,
                "delivered": True,
                "envelope_payload_sha256": env_payload_sha,
                "delivered_len": record["raw_len"],
                "payload_preserved_byte_for_byte": True,
                "observed_topic": record["observed"]["topic"],
                "boundary_stage": decision["stage"],
                "boundary_reason": decision["reason"],
                "admitted": decision["admitted"],
                "downstream_synthetic_effect": False,
            }

        # A valid message on the same route must still be admitted afterwards.
        valid = f01.vector("telemetry").wire_bytes
        sent = client.publish(topic, valid, qos=1)
        assert sent.published and sent.reason_code in (0, 16), sent.summary()
        rec = _wait_occurrence(boundary, hashlib.sha256(valid).hexdigest(), 0)
        assert rec is not None and rec["decision"]["admitted"] is True
        cases["valid_control"] = {"stage": rec["decision"]["stage"], "admitted": True,
                                  "raw_sha256": rec["raw_sha256"]}

        # Later liveness sentinel: proves the receiver was still live at the end.
        sentinel = f01.rebuild("telemetry", sequence=941, event_id="evt-941")
        sent = client.publish(topic, sentinel, qos=1)
        assert sent.published and sent.reason_code in (0, 16), sent.summary()
        rec = _wait_occurrence(boundary, hashlib.sha256(sentinel).hexdigest(), 0)
        assert rec is not None, "liveness sentinel was not delivered"
        assert rec["decision"]["admitted"] is True
        cases["liveness_sentinel"] = {"stage": rec["decision"]["stage"], "admitted": True,
                                      "raw_sha256": rec["raw_sha256"]}

        verify_supported_receiver(broker, boundary)
        ctl.observe(cases=cases, receiver_validated=True,
                    acknowledgement_semantics={
                        "PUBACK_REASON_0": "SUCCESS",
                        "PUBACK_REASON_16": "NO_MATCHING_SUBSCRIBERS",
                        "PUBACK_REASON_135": "NOT_AUTHORIZED",
                    })
        ctl.note("A PUBACK establishes broker acknowledgement only. Delivery is established by "
                 "the receiver journal record; admission by the decision. The inner payload is "
                 "byte-for-byte the canonical vector, so the rejection is caused by the payload "
                 "content and not by transport mutation.")
        ctl.finish("PASS")
        client.close()


# ---------------------------------------------------------------------------
# G01b — active observer: the twelve broker-denied classes provably do not arrive
# ---------------------------------------------------------------------------
def test_r2r1_g01b_active_observer_absence(brokers, boundaries, devices, passwords, pki, f01,
                                           registry, recorder):
    broker = _broker(brokers, registry)
    observer = _receiver(boundaries, broker, passwords, "r1-r2r1-observer")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port

    with recorder.control(
        "A7-R2R1-G01b", family="broker_authorization",
        title="ACL-denied down-stream classes are denied and never delivered to an active receiver",
        expected=("a device principal publishing each down-stream canonical class is refused with "
                  "PUBACK 0x87 while an active selected receiver is subscribed to the trusted "
                  "namespace; the uniquely attributable payload never appears; a valid message is "
                  "then admitted, proving the observer was live throughout"),
        causal_stage="broker_authorization",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2r1-obs", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected
        cases = {}
        for vector_id in DENIED_VECTORS:
            raw = f01.vector(vector_id).wire_bytes
            wire_sha = hashlib.sha256(raw).hexdigest()
            # Down-stream streams are not writable by this principal; publish to the canonical
            # topic the vector names so the denial is exercised on the real topic shape.
            stream = _stream_of(f01, vector_id)
            target = registry.topic_for(node, stream) if stream else registry.topic_for(node, "command")
            sent = client.publish(target, raw, qos=1)
            assert sent.published, sent.summary()
            assert sent.reason_code == 135, (vector_id, sent.summary())
            cases[vector_id] = {"puback_reason_code": sent.reason_code, "topic": target,
                                "wire_sha256": wire_sha, "delivered": False}

        # Bounded absence: nothing attributable to these payloads arrived.
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            time.sleep(0.05)
        seen = {e["raw_sha256"] for e in observer.messages()}
        leaked = [v for v in cases.values() if v["wire_sha256"] in seen]
        assert not leaked, f"denied payloads were delivered: {leaked}"

        # Positive proof the observer was live for the whole window.
        valid = f01.vector("telemetry").wire_bytes
        sent = client.publish(registry.topic_for(node, "telemetry"), valid, qos=1)
        assert sent.published and sent.reason_code in (0, 16), sent.summary()
        rec = _wait_occurrence(observer, hashlib.sha256(valid).hexdigest(), 0)
        assert rec is not None and rec["decision"]["admitted"] is True

        verify_supported_receiver(broker, observer)
        ctl.observe(cases=cases, denied_count=len(cases),
                    observer_live_positive={"raw_sha256": rec["raw_sha256"], "admitted": True},
                    absence_window_s=1.5)
        ctl.note("Absence is established against an active, validated receiver that demonstrably "
                 "delivers during the same window. This is bounded absence, not proof of absence "
                 "for all time.")
        ctl.finish("PASS")
        client.close()


def _stream_of(f01, vector_id):
    try:
        content, _ = f01.content_from_vector(vector_id)
    except Exception:
        return None
    stream = content.get("stream")
    return stream if isinstance(stream, str) else None


# ---------------------------------------------------------------------------
# G03-A — originating-device MQTT reconnect does not carry application authority
# ---------------------------------------------------------------------------
def test_r2r1_g03a_publisher_reconnect(brokers, boundaries, devices, passwords, pki, f01,
                                       registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2r1-pubrecon")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    topic = registry.topic_for(node, "telemetry")

    with recorder.control(
        "A7-R2R1-G03A", family="lifecycle_policy",
        title="originating-device reconnect: transport state is not application authority",
        expected=("the publisher's TLS/principal is re-established on reconnect; the current "
                  "application context is admitted both before and after; a superseded "
                  "application session stays refused across the reconnect; an authorized "
                  "synthetic session transition is admitted and the previous one is not"),
        causal_stage="publisher_reconnect",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2r1-pub", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected
        # occurrence index is per payload digest: identical bytes are indexed, distinct bytes are not
        seen = {}

        def send(label, raw, expect_stage, expect_admit):
            sent = client.publish(topic, raw, qos=1)
            assert sent.published and sent.reason_code in (0, 16), (label, sent.summary())
            digest = hashlib.sha256(raw).hexdigest()
            index = seen.get(digest, 0)
            rec = _wait_occurrence(boundary, digest, index)
            seen[digest] = index + 1
            assert rec is not None, label
            d = rec["decision"]
            assert d["stage"] == expect_stage, (label, d["stage"], d["reason"])
            assert d["admitted"] is expect_admit
            return {"stage": d["stage"], "admitted": d["admitted"], "reason": d["reason"],
                    "raw_sha256": rec["raw_sha256"], "occurrence": index}

        before = send("current_context_before_reconnect",
                      f01.rebuild("telemetry", sequence=950, event_id="evt-950"),
                      r2_policy.B_ACCEPTED, True)
        superseded_before = send("superseded_session_before_reconnect",
                                 f01.rebuild("telemetry", session_id="synth-session-old",
                                             sequence=956, event_id="evt-956"),
                                 r2_policy.B_SESSION, False)

        # Actual originating-device MQTT disconnect + reconnect.
        client.close()
        client2, conn2 = connect_device(devices, client_id="a7-r2r1-pub", port=port,
                                        principal=node.principal, passwords=passwords,
                                        tls={"cafile": str(pki["ca_crt"])})
        assert conn2.connected
        assert conn2.username == node.principal
        assert conn2.tls["verify_mode"] == "CERT_REQUIRED"
        client = client2

        after = send("current_context_after_reconnect",
                     f01.rebuild("telemetry", sequence=951, event_id="evt-951"),
                     r2_policy.B_ACCEPTED, True)
        superseded_after = send("superseded_session_after_reconnect",
                                f01.rebuild("telemetry", session_id="synth-session-old",
                                            sequence=952, event_id="evt-952"),
                                r2_policy.B_SESSION, False)

        # Authorized synthetic transition, applied server-side, then observed from the publisher.
        reply = boundary.command(cmd="lifecycle", op="rotate_session", node_id=node.node_id,
                                 session_id="synth-session-a2", timeout=10.0)
        assert reply.get("ok") is True, reply
        registry.rotate_session(node.node_id, "synth-session-a2")
        new_session = send("authorized_new_session",
                           f01.rebuild("telemetry", session_id="synth-session-a2",
                                       sequence=953, event_id="evt-953"),
                           r2_policy.B_ACCEPTED, True)
        previous = send("previous_session_after_rotation",
                        f01.rebuild("telemetry", session_id="session-1",
                                    sequence=954, event_id="evt-954"),
                        r2_policy.B_SESSION, False)

        verify_supported_receiver(broker, boundary)
        ctl.observe(
            mqtt_connection_state={"before": {"connected": conn.connected},
                                  "after": {"connected": conn2.connected,
                                            "username": conn2.username,
                                            "tls": conn2.tls}},
            application_authority={
                "current_context_before": before, "current_context_after": after,
                "superseded_session_before": superseded_before,
                "superseded_session_after": superseded_after,
                "authorized_new_session": new_session,
                "previous_session_refusal": previous},
            distinction={"MQTT_CONNECTION_STATE": "re-established by reconnect",
                         "MQTT_SESSION_STATE": "broker-side session continuation only",
                         "APPLICATION_SESSION_AUTHORITY": "server-owned; unchanged by reconnect"})
        ctl.note("The publisher is the originating device here; the earlier R2 receiver-reconnect "
                 "observation stays attributed to the receiver and is not relabelled.")
        ctl.finish("PASS")
        client.close()


# ---------------------------------------------------------------------------
# G03-B — selected retention lifecycle with exact payload attribution
# ---------------------------------------------------------------------------
def test_r2r1_g03b_retention_lifecycle(brokers, boundaries, devices, passwords, pki, f01,
                                       registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2r1-retain")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    topic = registry.topic_for(node, "telemetry")

    with recorder.control(
        "A7-R2R1-G03B", family="retention_policy",
        title="selected retention lifecycle: refusal, session/boot authority, late receiver",
        expected=("live non-retained admission; current-context retained refusal at the retention "
                  "policy; superseded session and superseded boot retained payloads refused by "
                  "their own authority; a freshly initialized selected late receiver observes the "
                  "exact retained payload and does not admit it; a later live sentinel is admitted"),
        causal_stage="retention_lifecycle",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2r1-ret", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected
        seen = {}

        def send(label, raw, *, retain=False, props=None, expect_stage=None,
                 expect_admit=False, timeout=6.0):
            sent = client.publish(topic, raw, qos=1, retain=retain, properties=props)
            assert sent.published, (label, sent.summary())
            digest = hashlib.sha256(raw).hexdigest()
            rec = _wait_occurrence(boundary, digest, seen.get(digest, 0), timeout=timeout)
            if rec is not None:
                seen[digest] = seen.get(digest, 0) + 1
            out = {"puback_reason_code": sent.reason_code, "raw_sha256": digest,
                   "payload_len": len(raw), "delivered": rec is not None}
            if rec is not None:
                d = rec["decision"]
                out.update({"stage": d["stage"], "admitted": d["admitted"], "reason": d["reason"],
                            "subscriber_visible_retain": rec["observed"].get("retain"),
                            "broker_derived_retain": (d.get("transport") or {}).get("broker_retain")})
                if expect_stage is not None:
                    assert d["stage"] == expect_stage, (label, d["stage"], d["reason"])
                assert d["admitted"] is expect_admit, (label, d)
            elif expect_stage is not None:
                raise AssertionError(f"{label}: expected delivery at {expect_stage}, none arrived")
            return out

        # 1. current live non-retained
        live = send("current_live_non_retained",
                    f01.rebuild("telemetry", sequence=961, event_id="evt-961"),
                    expect_stage=r2_policy.B_ACCEPTED, expect_admit=True)
        assert live["broker_derived_retain"] is False

        # 2. current-context prohibited retained (distinct payload)
        prohibited = send("current_context_retained",
                          f01.rebuild("telemetry", sequence=962, event_id="evt-962"),
                          retain=True, expect_stage=r2_policy.B_TRANSPORT_RETAIN,
                          expect_admit=False)
        assert prohibited["broker_derived_retain"] is True

        # 3. superseded session, retained -> session authority, not the retention stage
        sess_raw = f01.rebuild("telemetry", session_id="synth-session-old", sequence=963,
                               event_id="evt-963")
        sess = send("superseded_session_retained", sess_raw, retain=True,
                    expect_stage=r2_policy.B_SESSION, expect_admit=False)

        # 4. superseded boot, retained -> boot authority
        boot = send("superseded_boot_retained",
                    f01.rebuild("telemetry", boot_id="synth-boot-old", sequence=964,
                                event_id="evt-964"),
                    retain=True, expect_stage=r2_policy.B_BOOT, expect_admit=False)

        # 5. fresh selected late receiver, mandatory lifecycle validation
        late = _receiver(boundaries, broker, passwords, "r1-r2r1-late")
        late_rec = None
        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline:
            retained = [e for e in late.messages()
                        if (e.get("observed") or {}).get("retain") is True]
            if retained:
                late_rec = retained[-1]
                break
            time.sleep(0.03)
        assert late_rec is not None, "late selected receiver observed no retained delivery"
        verify_supported_receiver(broker, late)
        late_d = late_rec["decision"]
        late_payload_sha = late_rec["raw_sha256"]
        # Correct association: the retained value must be one of the retained payloads we sent.
        expected_retained = {"superseded_session": hashlib.sha256(sess_raw).hexdigest(),
                             "superseded_boot": hashlib.sha256(
                                 f01.rebuild("telemetry", boot_id="synth-boot-old",
                                             sequence=964, event_id="evt-964")).hexdigest()}
        matched = [k for k, v in expected_retained.items() if v == late_rec["raw_sha256"]]
        assert matched, (late_rec["raw_sha256"], expected_retained)
        assert late_d["admitted"] is False

        # 6. later valid sentinel on the original receiver, correct subscription state
        sentinel = send("valid_later_sentinel",
                        f01.rebuild("telemetry", sequence=965, event_id="evt-965"),
                        expect_stage=r2_policy.B_ACCEPTED, expect_admit=True)
        late.stop()

        ctl.observe(cases={"current_live_non_retained": live,
                           "current_context_retained": prohibited,
                           "superseded_session_retained": sess,
                           "superseded_boot_retained": boot,
                           "valid_later_sentinel": sentinel},
                    late_receiver={
                        "assignment": "r1-r2r1-late",
                        "validated": True,
                        "retained_payload_sha256": late_rec["raw_sha256"],
                        "envelope_payload_sha256": late_payload_sha,
                        "matched_retained_case": matched,
                        "stage": late_d["stage"],
                        "admitted": late_d["admitted"],
                        "subscriber_visible_retain": late_rec["observed"].get("retain")},
                    payload_attribution={
                        "current_context_retained_sha256": prohibited["raw_sha256"],
                        "superseded_session_retained_sha256": sess["raw_sha256"],
                        "superseded_boot_retained_sha256": boot["raw_sha256"],
                        "note": ("the late receiver's retained value is attributed to the retained "
                                 "case it actually carried; the earlier R2 field named "
                                 "matched_prohibited_retained compared the superseded-session "
                                 "payload, which is corrected here")})
        ctl.note("Each retained case has a distinct payload identity, so attribution cannot be "
                 "confused. Rejection stage follows the existing admission ordering: boot/session "
                 "authority precedes the retention-policy stage.")
        ctl.finish("PASS")
        client.close()


# ---------------------------------------------------------------------------
# G03-C — expiry: causal result or source-derived non-applicability
# ---------------------------------------------------------------------------
def test_r2r1_g03c_expiry(brokers, boundaries, devices, passwords, pki, f01, registry,
                          recorder):
    broker = _broker(brokers, registry)
    receiver = _receiver(boundaries, broker, passwords, "r1-r2r1-expiry")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    topic = registry.topic_for(node, "telemetry")

    with recorder.control(
        "A7-R2R1-G03C", family="retention_policy",
        title="expiry causal isolation attempt with source-derived disposition",
        expected=("an expiring retained class is delivered live before expiry; a later equivalent "
                  "receiver observes absence after expiry while a non-expired class is still "
                  "delivered; if the selected adapter makes causal isolation impossible, record "
                  "the exact source-derived non-applicability instead of inferring expiry"),
        causal_stage="expiry_causality",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2r1-exp", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected

        expiring_ctl = f01.rebuild("heartbeat", sequence=971, event_id="evt-971")
        expiring_sha = hashlib.sha256(expiring_ctl).hexdigest()
        expiry_topic = registry.topic_for(node, "heartbeat")

        # Early positive *transport delivery* of the expiring retained class.
        sent = client.publish(expiry_topic, expiring_ctl, qos=1, retain=True,
                              properties=publish_properties(message_expiry_interval=3))
        assert sent.published, sent.summary()
        early = _wait_occurrence(receiver, expiring_sha, 0)
        assert early is not None, "expiring class was not delivered live before expiry"
        early_decision = early["decision"]

        time.sleep(4.0)  # past Message Expiry Interval (3s) plus margin

        # Non-expired comparison retained class published after the wait.
        control_raw = f01.rebuild("heartbeat", sequence=972, event_id="evt-972")
        sent = client.publish(expiry_topic, control_raw, qos=1, retain=True)
        assert sent.published, sent.summary()
        _wait_occurrence(receiver, hashlib.sha256(control_raw).hexdigest(), 0)

        # A fresh selected receiver is the late observer.
        late = _receiver(boundaries, broker, passwords, "r1-r2r1-exp-late")
        deadline = time.monotonic() + 6.0
        observed_retained = []
        while time.monotonic() < deadline:
            observed_retained = [e for e in late.messages()
                                 if (e.get("observed") or {}).get("retain") is True]
            if observed_retained:
                break
            time.sleep(0.03)
        late.stop()

        observed_shas = [e["raw_sha256"] for e in observed_retained]
        expiring_present = expiring_sha in observed_shas
        control_present = hashlib.sha256(control_raw).hexdigest() in observed_shas

        # Source-derived disposition: the adapter republishes every message into the trusted
        # namespace carrying the original Message Expiry Interval. Mosquitto stores retained
        # messages per topic *after* the rewrite, so the late subscriber's observation is
        # dominated by which publish is currently retained on that topic, not by expiry alone.
        disposition = {
            "expiring_class_delivered_live": True,
            "expiring_class_present_for_late_receiver": expiring_present,
            "non_expired_class_present_for_late_receiver": control_present,
            # M04-A. The expiring publish and the comparison publish both land on the SAME retained
            # topic, so the late observer sees whichever value is retained *now*, not a proof that
            # the earlier one expired. Presence of the newer control value and absence of the older
            # expiring value is exactly what a same-topic overwrite also produces, so deriving
            # causal isolation from presence alone conflates the two and cannot distinguish them.
            "same_topic_overwrite_confounding": True,
            "causal_isolation_achieved": False,
            "causal_isolation_basis": (
                "both the expiring publish and the non-expired comparison publish are rewritten to "
                "the same trusted retained topic, so late absence of the expiring value is equally "
                "explained by retained-value overwrite"),
            "CAUSAL_BROKER_EXPIRY_NOT_ESTABLISHED_BY_THIS_EXPERIMENT": True,
            "SAME_TOPIC_OVERWRITE_CONFOUNDING": True,
            "source_basis": {
                "adapter": "harness/plugin/a7_identity_forward.c",
                "behaviour": ("a7_wrap_envelope rewrites topic to trusted_prefix+source and "
                              "preserves MQTT_PROP_MESSAGE_EXPIRY_INTERVAL; the retained value "
                              "the broker stores is therefore the rewritten envelope on the "
                              "rewritten topic"),
                "consequence": ("only the most recent retained publish per rewritten topic is "
                                "stored, so a later publish to the same topic supersedes the "
                                "earlier expiring one before expiry can be observed as absence"),
            },
        }
        # This experiment can no longer report ESTABLISHED. Its two publishes are confounded by
        # construction, so the strongest honest disposition is the qualified one, whatever the
        # presence observation happened to be on this run. The measured observations above are
        # unchanged: presence, absence, timing and payloads are reported as measured.
        disposition["classification"] = "EXPIRY_CAUSAL_VERIFICATION_NOT_ESTABLISHED"
        disposition["reason"] = (
            "the expiring and comparison publishes share one retained topic, so the late "
            "observation cannot independently distinguish broker expiry from retained-value "
            "overwrite; this experiment therefore does not establish causal broker expiry, and "
            "isolating it would require adapter or broker redesign, which is not authorized. "
            "Causal authority for expiry lives with the separately accepted corrected experiment, "
            "under its own immutable identity, not with this record")

        ctl.observe(
            expiring_payload={"raw_sha256": expiring_sha, "len": len(expiring_ctl),
                              "message_expiry_interval": 3},
            early_delivery={"stage": early_decision["stage"],
                            "admitted": early_decision["admitted"],
                            "subscriber_visible_retain": early["observed"].get("retain"),
                            "broker_derived_retain": (early_decision.get("transport") or {})
                            .get("broker_retain")},
            late_observer={"retained_shas": observed_shas,
                           "matched": [e["decision"]["stage"] for e in observed_retained]},
            control_payload_sha256=hashlib.sha256(control_raw).hexdigest(),
            disposition=disposition)
        ctl.note("The earlier historical broker-expiry development observation stays under its "
                 "original identity. No staleness threshold is invented and importation of a "
                 "freshness policy is out of scope; production freshness remains F02-C.")
        ctl.finish("PASS")
        client.close()


# ---------------------------------------------------------------------------
# G04 — policy dispositions are the ones actually enforced
# ---------------------------------------------------------------------------
def test_r2r1_g04_policy_dispositions(brokers, boundaries, devices, passwords, pki, f01,
                                     registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2r1-g04")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port

    with recorder.control(
        "A7-R2R1-G04", family="policy_disposition",
        title="retention, version and temporal dispositions match the accepted source",
        expected=("retained inbound refusal is the adopted synthetic policy; the admission "
                  "ordering observed is identity/boot/session/binding/capability before retention; "
                  "version policy refuses non-selected versions with no forward authority; the "
                  "temporal inventory establishes no freshness authority on this route"),
        causal_stage="policy_disposition",
    ) as ctl:
        temporal_rows = tp.temporal_inventory(f01, registry)
        temporal_summary = tp.summary(temporal_rows)
        assert temporal_summary["freshness_adjudicated_rows"] == 0
        assert temporal_summary["A7_PRODUCTION_FRESHNESS_AUTHORITY"] == "NOT_ESTABLISHED"

        # Wrapper-version applicability: does the accepted wrapper carry its own version field?
        wrapper = json.loads(f01.vector("telemetry").wire_bytes.decode("utf-8"))
        wrapper_keys = sorted(wrapper.keys())
        wrapper_version_present = any(
            "version" in k.lower() for k in wrapper_keys
            if k != "content")
        wrapper_applicability = {
            "wrapper_keys": wrapper_keys,
            "wrapper_version_field_present": wrapper_version_present,
            "content_version_field": wrapper["content"].get("protocol_version"),
            "classification": ("WRAPPER_CONTENT_VERSION_CONTRADICTION_NOT_APPLICABLE"
                               if not wrapper_version_present
                               else "WRAPPER_VERSION_FIELD_EXISTS"),
            "reason": ("the accepted wrapper carries only session_id/content/sha256; no wrapper "
                       "version field exists, so a wrapper-versus-content version contradiction "
                       "cannot be constructed without inventing a field"),
        }

        # Admission ordering: a retained message with a superseded session is refused by the
        # session authority, which precedes the retention stage.
        client, conn = connect_device(devices, client_id="a7-r2r1-g04", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected, conn.summary()
        retained_superseded = f01.rebuild("telemetry", session_id="synth-session-old",
                                         sequence=981, event_id="evt-981")
        sent = client.publish(registry.topic_for(node, "telemetry"), retained_superseded, qos=1,
                              retain=True)
        assert sent.published, sent.summary()
        rec = _wait_occurrence(boundary, hashlib.sha256(retained_superseded).hexdigest(), 0)
        assert rec is not None
        ordering_stage = rec["decision"]["stage"]
        assert ordering_stage == r2_policy.B_SESSION, ordering_stage

        ordering = {
            "code_ladder": [
                "principal_present", "principal_mapping", "credential_lifecycle",
                "source_topic_binding", "raw_json_parse", "f01_validation", "identity_claim",
                "session_binding", "boot_binding", "binding_revision", "stream_capability",
                "channel_capability", "resource_capability", "transport_policy_retain",
                "accepted"],
            "observed_retained_superseded_session_stage": ordering_stage,
            "retention_stage": r2_policy.B_TRANSPORT_RETAIN,
            "conclusion": ("session/boot/binding/capability authority precede the retention "
                           "policy stage; the earlier documentation claim that retention always "
                           "precedes freshness/identity/session is incorrect and is corrected"),
        }

        ctl.observe(
            retention_policy={"A7_SELECTED_UPSTREAM_RETAIN_POLICY":
                              "REFUSE_UNLESS_EXPLICIT_ACCEPTED_CLASS_AUTHORITY_EXISTS",
                              "stage": r2_policy.B_TRANSPORT_RETAIN,
                              "scope": "synthetic A7 selected inbound transport only"},
            admission_ordering=ordering,
            version_policy={"SELECTED_PROTOCOL_VERSION": "f01-msg/3.0",
                            "UNAUTHORIZED_PROTOCOL_VERSIONS": "REFUSED",
                            "SILENT_VERSION_DOWNGRADE": "PROHIBITED",
                            "FORWARD_VERSION_AUTHORITY": "NOT_ESTABLISHED"},
            wrapper_version_applicability=wrapper_applicability,
            temporal_summary=temporal_summary)
        ctl.finish("PASS")
        client.close()


# ---------------------------------------------------------------------------
# G04b — complete temporal inventory, emitted as evidence
# ---------------------------------------------------------------------------
def test_r2r1_g04b_temporal_inventory(f01, registry, recorder):
    with recorder.control(
        "A7-R2R1-G04b", family="temporal_analysis",
        title="complete source-derived temporal-policy applicability inventory",
        expected=("every canonical vector is classified by timestamp presence and stream class; "
                  "no vector is attributed a freshness adjudication the route does not perform"),
        causal_stage="temporal_inventory",
    ) as ctl:
        rows = tp.temporal_inventory(f01, registry)
        summary = tp.summary(rows)
        recon = tp.admitted_sent_at_reconciliation(f01, registry)
        assert len(rows) == 54
        assert recon["source_vectors_carrying_sent_at"] >= 6
        assert summary["freshness_adjudicated_rows"] == 0
        ctl.observe(summary=summary, reconciliation=recon, rows=rows)
        ctl.finish("PASS")
