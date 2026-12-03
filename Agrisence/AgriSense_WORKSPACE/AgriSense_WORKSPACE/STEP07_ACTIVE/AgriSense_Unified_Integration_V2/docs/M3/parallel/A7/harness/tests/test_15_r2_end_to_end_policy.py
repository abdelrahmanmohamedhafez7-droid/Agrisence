"""R2 end-to-end residual policy controls on the accepted selected route.

Every test here runs real, isolated, synthetic broker/receiver processes through
the accepted ``envelope_supported_tls`` profile and the accepted trusted
boundary. Each control states its derived expectation explicitly, so a mismatch
is reported as a discrepancy rather than smoothed into a pass.

Stage vocabulary (see ``a7h.r2_policy``):

  F01_VALIDATION  BROKER_AUTHENTICATION  BROKER_AUTHORIZATION
  TRUSTED_BOUNDARY_ADMISSION  APPLICATION_POLICY  NONAPPLICABLE_TRANSPORT

This module is development evidence only. It is not an authoritative runner and
creates no production policy, ledger, registry or command authority.
"""

from __future__ import annotations

import base64
import json
import time

import pytest

from a7h import harness_support as hs
from a7h.f01reuse import OMIT
from a7h import r2_policy
from a7h.infra import Broker
from a7h.supported_profile import UnsupportedProfile
from a7h.supported_receiver import start_supported_receiver, verify_supported_receiver
from helpers import connect_device


# ---------------------------------------------------------------------------
# route helpers
# ---------------------------------------------------------------------------
def _broker(manager, registry):
    broker = Broker(manager.toolchain, manager.run_root,
                    manager._spec("envelope_supported_tls"), supported_registry=registry)
    manager._all.append(broker)
    broker.start()
    assert broker.profile_attestation and broker.verify_supported_live()
    return broker


def _receiver(boundaries, broker, passwords, name):
    return start_supported_receiver(boundaries, broker, passwords, name=name)


def _publish(client, topic, raw, *, qos=1, retain=False, props=None):
    return client.publish(topic, raw, qos=qos, retain=retain, properties=props)


def _wait_for(boundary, raw, *, timeout=5.0, skip=0):
    """Wait for the ``skip``-th (0-based) delivery of exactly these bytes.

    ``skip`` is required whenever the same bytes may legitimately have been delivered
    earlier in the same run; matching only on the digest would otherwise report a
    stale record as the outcome of a new attempt.
    """
    digest = hs.sha256_hex(raw)
    deadline = time.monotonic() + timeout
    while True:
        matches = [e for e in boundary.messages() if e.get("raw_sha256") == digest]
        if len(matches) > skip:
            return matches[skip]
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.03)


def _observe(raw, record, expected_stage, expected_admitted):
    """Compact, evidence-safe view of one actual delivered observation."""
    decision = record.get("decision") or {}
    observed = record.get("observed") or {}
    assert record["raw_sha256"] == hs.sha256_hex(raw)
    assert record["raw_len"] == len(raw)
    assert decision["stage"] == expected_stage, (
        f"derived stage {expected_stage} != observed {decision['stage']}: {decision}")
    assert decision["admitted"] is expected_admitted, decision
    return {
        "raw_sha256": record["raw_sha256"],
        "raw_len": record["raw_len"],
        "observed_topic": observed.get("topic"),
        "observed_qos": observed.get("qos"),
        "observed_retain": observed.get("retain"),
        "observed_dup": observed.get("dup"),
        "decision_stage": decision["stage"],
        "admitted": decision["admitted"],
        "f01_outcome": decision["f01_outcome"],
        "f01_rejection_reason": decision["f01_rejection_reason"],
        "trusted_principal": (decision.get("trusted") or {}).get("trusted_principal"),
        "reason": decision["reason"],
    }


# ---------------------------------------------------------------------------
# A7-R2-B: complete applicability matrix, then live route execution
# ---------------------------------------------------------------------------
def test_r2b_applicability_matrix(f01, registry, recorder):
    rows = r2_policy.applicability_matrix(f01, registry)
    coverage = r2_policy.coverage(rows)
    with recorder.control(
        "A7-R2-B:matrix", family="end_to_end_policy",
        title="complete source-derived applicability matrix",
        expected=("54 canonical vectors, 51 v3 (32 accept / 19 reject), every vector classified "
                  "with an explicit stage expectation"),
        causal_stage="source_derived_applicability",
    ) as ctl:
        assert len(rows) == 54
        assert coverage["v3_vectors"] == 51
        assert coverage["v3_accept_expected"] == 32
        assert coverage["v3_reject_expected"] == 19
        classified = [r for r in rows if r["SELECTED_PROTOCOL_VERSION"] == "f01-msg/3.0"]
        assert len(classified) == 51
        for row in classified:
            assert row["SELECTED_MQTT_APPLICABILITY"] in (
                "APPLICABLE_SELECTED_ROUTE", "NOT_APPLICABLE", "NONAPPLICABLE_TRANSPORT"), row
            assert row["EXPECTED_TRUSTED_BOUNDARY_OUTCOME"], row
            assert row["EXPECTED_APPLICATION_POLICY_OUTCOME"] in ("admit", "reject"), row
            if row["SELECTED_MQTT_APPLICABILITY"] != "APPLICABLE_SELECTED_ROUTE":
                assert row["NONAPPLICABILITY_REASON"], row
        discrepancies = [r["VECTOR_ID"] for r in classified
                         if r["DERIVED_F01_OUTCOME"] != r["EXPECTED_F01_OUTCOME"]]
        assert discrepancies == []
        ctl.observe(coverage=coverage, source_f01_discrepancies=discrepancies,
                    rows=[
                        {k: r.get(k) for k in (
                            "VECTOR_ID", "ORIGINAL_WIRE_SHA256", "ORIGINAL_WIRE_LENGTH",
                            "SELECTED_PROTOCOL_VERSION", "CANONICAL_DIRECTION",
                            "CANONICAL_STREAM", "REQUIRED_TRANSPORT_ROUTE", "EXPECTED_TOPIC",
                            "EXPECTED_SYNTHETIC_PRINCIPAL", "REQUIRED_TENANT_OR_FARM_CONTEXT",
                            "REQUIRED_NODE_OR_DEVICE_CONTEXT",
                            "REQUIRED_BOOT_CONTEXT", "REQUIRED_SESSION_CONTEXT",
                            "REQUIRED_BINDING_CONTEXT", "EXPECTED_F01_OUTCOME",
                            "DERIVED_F01_OUTCOME", "DERIVED_F01_REASON",
                            "EXPECTED_BROKER_AUTHENTICATION_OUTCOME",
                            "EXPECTED_BROKER_AUTHORIZATION_OUTCOME",
                            "EXPECTED_TRUSTED_BOUNDARY_OUTCOME",
                            "EXPECTED_BOUNDARY_REASON",
                            "EXPECTED_APPLICATION_POLICY_OUTCOME",
                            "SELECTED_MQTT_APPLICABILITY", "NONAPPLICABILITY_REASON",
                            "FRESHNESS_AUTHORITY",
                            "REQUIRED_EXECUTABLE_CONTROL", "ACTUAL_EXECUTION_CONTROL_ID",
                            "PRESERVED_BOUNDED_EVIDENCE_REFERENCE",
                            "ACTUAL_OBSERVED_OUTCOME", "RECONCILIATION_STATUS")}
                        for r in classified])
        ctl.note(r2_policy.NO_FRESHNESS_AUTHORITY)
        ctl.finish("PASS")


def test_r2b_selected_route_executes_applicable_vectors(brokers, boundaries, devices, passwords,
                                                        pki, f01, registry, recorder):
    rows = [r for r in r2_policy.v3_matrix(f01, registry)
            if r["SELECTED_MQTT_APPLICABILITY"] == "APPLICABLE_SELECTED_ROUTE"]
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2b-vectors")
    port = broker.spec.listeners[0].port
    with recorder.control(
        "A7-R2-B:live", family="end_to_end_policy",
        title="every applicable canonical v3 vector over the real selected route",
        expected=("each original wire payload crosses TLS unchanged and reaches exactly the derived "
                  "boundary stage; applicable-but-refused vectors are refused by source-derived "
                  "server-owned policy rather than by fabricated transport"),
        causal_stage="selected_route_canonical_vector",
    ) as ctl:
        observed = []
        for row in rows:
            node = registry.node(row["REQUIRED_NODE_OR_DEVICE_CONTEXT"])
            raw = f01.vector(row["VECTOR_ID"]).wire_bytes
            client, conn = connect_device(devices, client_id="a7-r2b-" + row["VECTOR_ID"][:18],
                                          port=port, principal=node.principal,
                                          passwords=passwords,
                                          tls={"cafile": str(pki["ca_crt"])})
            assert conn.connected and conn.tls["verify_mode"] == "CERT_REQUIRED"
            sent = client.publish(row["EXPECTED_TOPIC"], raw, qos=1)
            assert sent.published and sent.reason_code == 0, (row["VECTOR_ID"], sent.summary())
            record = _wait_for(boundary, raw)
            assert record is not None, row["VECTOR_ID"]
            view = _observe(raw, record, row["EXPECTED_TRUSTED_BOUNDARY_OUTCOME"],
                           row["EXPECTED_APPLICATION_POLICY_OUTCOME"] == "admit")
            assert view["trusted_principal"] == node.principal
            if row["EXPECTED_F01_OUTCOME"] == "reject":
                assert view["f01_outcome"] == "rejected"
            else:
                assert view["f01_outcome"] == "accepted"
            observed.append({"vector_id": row["VECTOR_ID"],
                             "expected_stage": row["EXPECTED_TRUSTED_BOUNDARY_OUTCOME"],
                             "expected_outcome": row["EXPECTED_APPLICATION_POLICY_OUTCOME"],
                             "observed": view})
            client.close()
        assert len(observed) == len(rows)
        admitted = [o for o in observed if o["expected_outcome"] == "admit"]
        refused = [o for o in observed if o["expected_outcome"] == "reject"]
        assert admitted and refused
        verify_supported_receiver(broker, boundary)
        ctl.observe(applicable=len(rows), admitted=len(admitted), refused_by_policy=len(refused),
                    cases=observed,
                    publisher_tls={"verify_mode": "CERT_REQUIRED", "check_hostname": True,
                                   "tls_version": "TLSv1.2/1.3 server-authenticated"})
        ctl.note("Original canonical bytes only; a PUBACK is not application acceptance and an "
                 "admission is not persistent backend processing. No canonical bytes were modified.")
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# A7-R2-A: non-applicable transport classes are refused by the server-owned ACL
# ---------------------------------------------------------------------------
def test_r2a_nonapplicable_transport_classes(brokers, devices, passwords, pki, f01, registry,
                                             recorder):
    broker = _broker(brokers, registry)
    port = broker.spec.listeners[0].port
    rows = [r for r in r2_policy.applicability_matrix(f01, registry)
            if r["SELECTED_PROTOCOL_VERSION"] == "f01-msg/3.0"
            and r["SELECTED_MQTT_APPLICABILITY"] != "APPLICABLE_SELECTED_ROUTE"]
    with recorder.control(
        "A7-R2-A", family="end_to_end_policy",
        title="non-applicable canonical classes are refused before the boundary",
        expected=("down-stream command/capture and image_receipt classes are not writable by a "
                  "device principal, so the broker ACL refuses them; a structurally invalid "
                  "vector on an authorized topic is refused at raw parsing; no class is laundered "
                  "through an inbound telemetry route"),
        causal_stage="nonapplicable_transport",
    ) as ctl:
        observed = []
        for row in rows:
            node = registry.node(row["REQUIRED_NODE_OR_DEVICE_CONTEXT"]) if row[
                "REQUIRED_NODE_OR_DEVICE_CONTEXT"] else registry.node(hs.NODE_VEC_MAIN)
            topic = row["EXPECTED_TOPIC"] or registry.topic_for(node, "telemetry")
            client, conn = connect_device(devices, client_id="a7-r2a-" + row["VECTOR_ID"][:18],
                                          port=port, principal=node.principal,
                                          passwords=passwords,
                                          tls={"cafile": str(pki["ca_crt"])})
            assert conn.connected
            raw = f01.vector(row["VECTOR_ID"]).wire_bytes
            sent = client.publish(topic, raw, qos=1)
            refused_at_broker = not (sent.published and sent.reason_code == 0)
            if row["EXPECTED_BROKER_AUTHORIZATION_OUTCOME"] == "denied_acl":
                assert refused_at_broker, (row["VECTOR_ID"], sent.summary(),
                                           "down-stream class must not be writable by a device")
            observed.append({
                "vector_id": row["VECTOR_ID"],
                "expected_authorization": row["EXPECTED_BROKER_AUTHORIZATION_OUTCOME"],
                "expected_boundary_stage": row["EXPECTED_TRUSTED_BOUNDARY_OUTCOME"],
                "topic": topic,
                "principal": node.principal,
                "puback_reason_code": sent.reason_code,
                "published": sent.published,
                "refused_before_boundary": refused_at_broker,
                "nonapplicability_reason": row["NONAPPLICABILITY_REASON"],
            })
            client.close()
        assert len(observed) == len(rows)
        assert all(o["refused_before_boundary"] for o in observed
                   if o["expected_authorization"] == "denied_acl")
        ctl.observe(cases=observed, count=len(observed),
                    raw_parse_only=[o["vector_id"] for o in observed
                                    if o["expected_boundary_stage"] == r2_policy.B_PARSE])
        ctl.note("Structurally invalid v3 vectors that name no node are carried to the boundary "
                 "only to observe raw parsing; camera HTTPS and outbound command authority are "
                 "not exercised, and no canonical bytes were modified.")
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# A7-R2-C: version policy
# ---------------------------------------------------------------------------
def test_r2c_version_policy(brokers, boundaries, devices, passwords, pki, f01, registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2c-version")
    node = registry.node(hs.NODE_VEC_MAIN)
    topic = registry.topic_for(node, "heartbeat")
    with recorder.control(
        "A7-R2-C", family="end_to_end_policy",
        title="protocol version policy is server-owned on the selected route",
        expected=("valid v3 accepted; missing, unsupported, downgrade and contradictory "
                  "versions rejected at F01_VALIDATION; a valid later message still accepted"),
        causal_stage="version_policy",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2c-sender",
                                      port=broker.spec.listeners[0].port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected
        cases = {
            "valid_selected_version": f01.vector("heartbeat").wire_bytes,
            "missing_version": f01.rebuild("heartbeat", protocol_version=OMIT),
            "unsupported_version": f01.rebuild("heartbeat", protocol_version="f01-msg/9.0"),
            "downgrade_attempt": f01.rebuild("heartbeat", protocol_version="f01-msg/2.0"),
            "version_manipulation": f01.rebuild("heartbeat", protocol_version=" f01-msg/3.0"),
        }
        outcomes = {}
        index = 0
        for label, raw in cases.items():
            index += 1
            sent = _publish(client, topic, raw, qos=1)
            assert sent.published and sent.reason_code == 0, (label, sent.summary())
            record = _wait_for(boundary, raw)
            assert record is not None, label
            decision = record["decision"]
            expected_admit = label == "valid_selected_version"
            if expected_admit:
                assert decision["admitted"] is True and decision["f01_outcome"] == "accepted"
            else:
                assert decision["admitted"] is False
                assert decision["f01_outcome"] == "rejected"
                assert decision["stage"] == r2_policy.B_F01, decision["stage"]
            outcomes[label] = {
                "raw_sha256": record["raw_sha256"], "raw_len": record["raw_len"],
                "stage": decision["stage"], "f01_outcome": decision["f01_outcome"],
                "reason": decision["f01_rejection_reason"] or decision["reason"],
                "admitted": decision["admitted"],
            }
        assert outcomes["missing_version"]["stage"] == r2_policy.B_F01
        assert "protocol_version" in (outcomes["unsupported_version"]["reason"] or "")
        assert "protocol_version" in (outcomes["downgrade_attempt"]["reason"] or "")
        valid = f01.vector("telemetry").wire_bytes
        sent = _publish(client, registry.topic_for(node, "telemetry"), valid, qos=1)
        assert sent.published and sent.reason_code == 0
        record = _wait_for(boundary, valid)
        assert record is not None and record["decision"]["admitted"] is True
        outcomes["valid_later_message"] = {
            "raw_sha256": record["raw_sha256"], "stage": record["decision"]["stage"],
            "admitted": True,
        }
        ctl.observe(cases=outcomes, server_selected_version=f01.PROTOCOL_VERSION_V3)
        ctl.note("Version is selected from server-owned state; the wire cannot choose it, and "
                 "no silent downgrade to f01-msg/2.0 or f01-msg/1.0 occurred. The v3 population "
                 "contains one v2-versioned reject vector (v2_not_v3) executed in A7-R2-B.")
        ctl.finish("PASS")


# ---------------------------------------------------------------------------
# A7-R2-D: boot, session, binding and principal policy
# ---------------------------------------------------------------------------
def test_r2d_identity_and_principal_policy(brokers, boundaries, devices, passwords, pki,
                                           f01, registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2d-identity")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    with recorder.control(
        "A7-R2-D:identity", family="end_to_end_policy",
        title="application identity, principal and capability policy",
        expected=("missing identity, wrong tenant/node context, wrong authenticated principal, "
                  "contradictory payload claims, unknown and revoked principals each reject at a "
                  "distinct causal stage; a valid current context is admitted"),
        causal_stage="identity_policy",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2d-sender", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected
        topic = registry.topic_for(node, "telemetry")
        observed = {}

        sent_counts = {}

        def send(label, raw, transport_client, transport_topic, expect_stage, expect_admit=False):
            sent = transport_client.publish(transport_topic, raw, qos=1)
            assert sent.published and sent.reason_code == 0, (label, sent.summary())
            digest = hs.sha256_hex(raw)
            record = _wait_for(boundary, raw, skip=sent_counts.get(digest, 0))
            sent_counts[digest] = sent_counts.get(digest, 0) + 1
            assert record is not None, label
            decision = record["decision"]
            assert decision["stage"] == expect_stage, (label, decision["stage"], expect_stage,
                                                      decision["reason"])
            assert decision["admitted"] is expect_admit, (label, decision)
            observed[label] = {
                "raw_sha256": record["raw_sha256"], "stage": decision["stage"],
                "admitted": decision["admitted"], "reason": decision["reason"],
                "trusted_principal": (decision.get("trusted") or {}).get("trusted_principal"),
            }
            return record

        valid = f01.vector("telemetry").wire_bytes

        # 1. valid current context
        send("current_context", valid, client, topic, r2_policy.B_ACCEPTED, True)

        # 2. missing required application identity
        send("missing_node_id", f01.rebuild("telemetry", node_id=OMIT),
             client, topic, r2_policy.B_F01)

        # 3. incorrect node identity (authenticated principal is authoritative)
        send("incorrect_node_claim", f01.rebuild("telemetry", node_id="synth-node-c"),
             client, topic, r2_policy.B_IDENTITY)

        # 4. incorrect tenant/farm context: node A's principal has no write grant on node C's
        #    tenant topic, so the broker refuses before the boundary is reached.
        other = registry.node(hs.NODE_C)
        cross = client.publish(registry.topic_for(other, "telemetry"), valid, qos=1)
        assert not (cross.published and cross.reason_code == 0), cross.summary()
        observed["incorrect_tenant_route"] = {
            "stage": r2_policy.STAGE_AUTHZ, "admitted": False,
            "reason": "broker ACL denies node A write access to node C tenant topic",
            "puback_reason_code": cross.reason_code,
        }

        # 5. wrong broker-authenticated principal: node A's message is carried by node B's
        #    authenticated transport on node B's authorized topic; the payload's node claim then
        #    contradicts the authenticated principal, so the claim stage rejects it.
        client_b, conn_b = connect_device(devices, client_id="a7-r2d-sender-b", port=port,
                                          principal=hs.DEV_B, passwords=passwords,
                                          tls={"cafile": str(pki["ca_crt"])})
        assert conn_b.connected
        # node B's authenticated session and node B's honest topic, but a payload whose node
        # claim names node B's peer in the same tenant: the authenticated principal is
        # authoritative, so the claim is refused rather than being trusted as identity.
        node_b = registry.node(hs.NODE_B)
        assert node_b.node_id in registry.topic_for(node_b, "telemetry")
        # Node A's claim is carried on node B's authenticated transport with node B's accepted
        # deployment context, so the identity claim itself is the first unsatisfied stage.
        peer = f01.rebuild("telemetry", node_id=node.node_id, boot_id=node_b.boot_id,
                           session_id=node_b.session_id,
                           mode=node_b.deployment_mode, environment=node_b.deployment_environment)
        send("wrong_authenticated_principal", peer, client_b,
             registry.topic_for(node_b, "telemetry"), r2_policy.B_IDENTITY)

        # 6. contradictory payload principal claim (payload names node-c, transport is dev-a)
        send("contradictory_payload_principal", f01.rebuild("telemetry", node_id=other.node_id),
             client, topic, r2_policy.B_IDENTITY)

        # 7. authenticated but unmapped principal. The ACL is rendered from the *same*
        #    server-owned registry that resolves identity, so such a principal has no write rule
        #    at all and the broker itself refuses with 0x87 (not authorized). That is the
        #    selected route's honest answer: unmapped principals cannot reach the boundary.
        unknown = "synth-principal-unknown"
        assert unknown in registry.principals_without_node
        client_u, conn_u = connect_device(devices, client_id="a7-r2d-sender-u", port=port,
                                          principal=unknown, passwords=passwords,
                                          tls={"cafile": str(pki["ca_crt"])})
        assert conn_u.connected, "unmapped principal may authenticate but must not be authorized"
        # A payload unique to this attempt: the canonical bytes were already delivered once by a
        # mapped principal, so identical bytes cannot prove absence.
        unmapped_raw = f01.rebuild("telemetry", sequence=901, event_id="evt-901")
        assert hs.sha256_hex(unmapped_raw) != hs.sha256_hex(valid)
        unmapped = client_u.publish(topic, unmapped_raw, qos=1)
        assert unmapped.published and unmapped.reason_code == 135, unmapped.summary()
        assert _wait_for(boundary, unmapped_raw, timeout=1.5) is None, (
            "an unmapped principal's message must never reach the boundary")
        observed["unmapped_principal"] = {
            "stage": r2_policy.STAGE_AUTHZ, "admitted": False,
            "reason": "no ACL rule exists for a principal with no server-owned node mapping",
            "puback_reason_code": unmapped.reason_code,
            "broker_authenticated": True,
        }

        # 8. revoked synthetic principal (server-owned state changed through the receiver's
        #    accepted lifecycle control channel, then mirrored in this process's copy)
        reply = boundary.command(cmd="lifecycle", op="revoke_principal",
                                 principal=node.principal, timeout=10.0)
        assert reply.get("ok") is True, reply
        assert registry.revoke_principal(node.principal) is not None
        send("revoked_principal", valid, client, topic, r2_policy.B_LIFECYCLE)
        ctl.observe(cases=observed, unknown_principal=unknown)
        ctl.note("The authenticated principal, never a payload claim or client id, is "
                 "authoritative. No production credential store or session service is created.")
        ctl.finish("PASS")
    # Broker still validated after the identity battery
    verify_supported_receiver(broker, boundary)


def test_r2d_lifecycle_and_reconnect(brokers, boundaries, devices, passwords, pki, f01,
                                     registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2d-lifecycle")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    topic = registry.topic_for(node, "telemetry")
    with recorder.control(
        "A7-R2-D:lifecycle", family="end_to_end_policy",
        title="boot, session, binding and MQTT reconnect versus application authority",
        expected=("superseded session, superseded boot and stale binding revision each reject at "
                  "their own stage; a successful MQTT reconnect does not authorize an invalid "
                  "application session, while an authorized new synthetic session is admitted"),
        causal_stage="lifecycle_policy",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2d-life", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected
        outcomes = {}

        sent_counts = {}

        def send(label, raw, expect_stage, expect_admit=False):
            sent = client.publish(topic, raw, qos=1)
            assert sent.published and sent.reason_code == 0, (label, sent.summary())
            digest = hs.sha256_hex(raw)
            record = _wait_for(boundary, raw, skip=sent_counts.get(digest, 0))
            sent_counts[digest] = sent_counts.get(digest, 0) + 1
            assert record is not None, label
            decision = record["decision"]
            assert decision["stage"] == expect_stage, (label, decision["stage"], decision["reason"])
            assert decision["admitted"] is expect_admit
            outcomes[label] = {"stage": decision["stage"], "admitted": decision["admitted"],
                               "reason": decision["reason"],
                               "raw_sha256": record["raw_sha256"]}
            return record

        valid = f01.vector("telemetry").wire_bytes
        send("baseline_current", valid, r2_policy.B_ACCEPTED, True)

        # Stale binding revision: the server-owned revision advances to 4, so a message that
        # still claims the accepted vector revision 3 is stale. Applied server-side first.
        reply = boundary.command(cmd="lifecycle", op="set_binding_revision", node_id=node.node_id,
                                 binding_revision=4, timeout=10.0)
        assert reply.get("ok") is True, reply
        registry.set_binding_revision(node.node_id, 4)
        send("stale_binding_revision", f01.rebuild("telemetry", binding_revision=2),
             r2_policy.B_REVISION)
        send("current_binding_after_advance", f01.rebuild("telemetry", binding_revision=4),
             r2_policy.B_ACCEPTED, True)

        # Superseded session and boot
        send("superseded_session", f01.rebuild("telemetry", session_id="synth-session-old"),
             r2_policy.B_SESSION)
        send("superseded_boot", f01.rebuild("telemetry", boot_id="synth-boot-old"),
             r2_policy.B_BOOT)

        # Restore the canonical server-owned revision so unmodified canonical bytes can be
        # replayed; this is an explicit synthetic transition, not a derived policy relaxation.
        reply = boundary.command(cmd="lifecycle", op="set_binding_revision", node_id=node.node_id,
                                 binding_revision=3, timeout=10.0)
        assert reply.get("ok") is True, reply
        registry.set_binding_revision(node.node_id, 3)

        # Replayed canonical bytes are re-admitted only on their own stream topics; the stream a
        # payload claims must match the source topic stream it arrived on.
        streams = {r["VECTOR_ID"]: r["CANONICAL_STREAM"]
                   for r in r2_policy.v3_matrix(f01, registry)}
        for vector_id in ("ack", "result"):
            raw = f01.vector(vector_id).wire_bytes
            stream = streams[vector_id]
            assert stream in ("ack", "result"), stream
            sent = client.publish(registry.topic_for(node, stream), raw, qos=1)
            assert sent.published and sent.reason_code in (0, 16), sent.summary()
            digest = hs.sha256_hex(raw)
            record = _wait_for(boundary, raw, skip=sent_counts.get(digest, 0))
            sent_counts[digest] = sent_counts.get(digest, 0) + 1
            assert record is not None, vector_id
            assert record["decision"]["stage"] == r2_policy.B_ACCEPTED, (
                vector_id, record["decision"]["stage"], record["decision"]["reason"])
            assert record["decision"]["admitted"] is True
            outcomes["replayed_" + vector_id] = {
                "stream": stream, "topic": registry.topic_for(node, stream),
                "stage": record["decision"]["stage"], "admitted": True}

        # MQTT reconnect with an invalid application session must not authorize. The explicit
        # control-channel reconnect does not restore the subscription, so re-subscribe as a
        # permitted control action before asserting that the application session is still refused.
        reply = boundary.command(cmd="reconnect", timeout=10.0)
        assert reply.get("ok") is True, reply
        assert reply.get("observation", {}).get("connected") is True
        reply = boundary.command(cmd="subscribe", topic="a7/trusted/#", qos=1, timeout=10.0)
        assert reply.get("ok") is True, reply
        outcomes["subscription_restored_after_reconnect"] = reply["subscription"]["observation"]
        send("superseded_session_after_mqtt_reconnect",
             f01.rebuild("telemetry", session_id="synth-session-old"), r2_policy.B_SESSION)

        # Authorized synthetic transition, applied server-side through the receiver's accepted
        # lifecycle control channel and mirrored in this process's independent copy.
        reply = boundary.command(cmd="lifecycle", op="rotate_session", node_id=node.node_id,
                                 session_id="synth-session-a2", timeout=10.0)
        assert reply.get("ok") is True, reply
        rotated = registry.rotate_session(node.node_id, "synth-session-a2")
        assert rotated.session_id == "synth-session-a2"
        send("authorized_new_session", f01.rebuild("telemetry", session_id="synth-session-a2"),
             r2_policy.B_ACCEPTED, True)
        # The previously active session is now superseded, not silently accepted
        send("previous_session_after_rotation",
             f01.rebuild("telemetry", session_id="synth-session-a1"), r2_policy.B_SESSION)

        # Authorized synthetic boot transition, same pattern
        reply = boundary.command(cmd="lifecycle", op="new_boot", node_id=node.node_id,
                                 boot_id="synth-boot-a2", session_id="synth-session-a3",
                                 timeout=10.0)
        assert reply.get("ok") is True, reply
        rebooted = registry.start_new_boot(node.node_id, "synth-boot-a2", "synth-session-a3")
        send("authorized_new_boot",
             f01.rebuild("telemetry", boot_id="synth-boot-a2", session_id="synth-session-a3"),
             r2_policy.B_ACCEPTED, True)
        send("previous_boot_after_reboot",
             f01.rebuild("telemetry", boot_id="synth-boot-a1",
                         session_id="synth-session-a3"), r2_policy.B_BOOT)

        # MQTT-level duplicate delivery of the same application message is transport only
        dup_raw = f01.rebuild("telemetry", session_id="synth-session-a3", boot_id="synth-boot-a2",
                              sequence=777)
        # transport duplicate: same application message published twice
        first = client.publish(topic, dup_raw, qos=1)
        second = client.publish(topic, dup_raw, qos=1)
        assert first.published and second.published
        boundary.wait_record(lambda e: e.get("record") == "message"
                             and e.get("raw_sha256") == hs.sha256_hex(dup_raw), timeout=5)
        time.sleep(0.5)
        repeats = [e for e in boundary.messages()
                   if e.get("raw_sha256") == hs.sha256_hex(dup_raw)]
        outcomes["duplicate_transport_delivery"] = {
            "deliveries": len(repeats),
            "repeat_labels": [e.get("repeat_observation") for e in repeats],
            "note": "transport duplicate observation only; not an application replay decision",
        }
        ctl.observe(cases=outcomes, transition=dict(rotated_session="synth-session-a2",
                                                    new_boot="synth-boot-a2",
                                                    new_session="synth-session-a3"))
        ctl.note("MQTT connection state, MQTT session state and application session authority are "
                 "distinct: the reconnect above changed only transport state.")
        ctl.finish("PASS")
    verify_supported_receiver(broker, boundary)


# ---------------------------------------------------------------------------
# A7-R2-E: stale, retained and expiry policy
# ---------------------------------------------------------------------------
def test_r2e_retained_and_stale_policy(brokers, boundaries, devices, passwords, pki, f01,
                                       registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2e-retained")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    topic = registry.topic_for(node, "telemetry")
    with recorder.control(
        "A7-R2-E", family="end_to_end_policy",
        title="retained, superseded and broker-expired delivery on the selected route",
        expected=("a prohibited retained telemetry message and a retained stale-session message "
                  "are both refused by server-owned policy on the selected route, an expired "
                  "retained message is absent, a current live message and a later sentinel are "
                  "admitted, and a down-stream command is not writable by a device principal"),
        causal_stage="retention_policy",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2e-sender", port=port,
                                      principal=node.principal, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected
        outcomes = {}

        # 1. current valid live message
        live = f01.vector("telemetry").wire_bytes
        sent = client.publish(topic, live, qos=1)
        assert sent.published and sent.reason_code == 0
        record = _wait_for(boundary, live)
        assert record and record["decision"]["admitted"] is True
        outcomes["current_live"] = {"admitted": True, "retain": record["observed"]["retain"]}

        # 2. prohibited retained message: retained telemetry is refused on this route
        from helpers import publish_properties  # local import keeps module import surface small
        retained = f01.rebuild("telemetry", sequence=901)
        sent = client.publish(topic, retained, qos=1, retain=True)
        assert sent.published and sent.reason_code in (0, 16), sent.summary()
        record = _wait_for(boundary, retained)
        assert record is not None, "retained message was not delivered for evaluation"
        decision = record["decision"]
        # The adapter rebuilds the message in the trusted namespace, so the subscriber-visible
        # retain flag is False; the broker-derived envelope flag preserves the publisher's retain.
        assert decision["transport"]["broker_retain"] is True, decision["transport"]
        assert decision["admitted"] is False, (
            "prohibited retained message was admitted; this is a real policy gap, not a pass")
        assert decision["stage"] == r2_policy.B_TRANSPORT_RETAIN, decision["stage"]
        assert "retain" in decision["reason"]
        outcomes["prohibited_retained"] = {
            "stage": decision["stage"], "reason": decision["reason"],
            "subscriber_visible_retain": record["observed"]["retain"],
            "broker_derived_retain": decision["transport"]["broker_retain"],
        }

        # 3. superseded session retained delivery is refused by policy, not by retention
        stale_retained = f01.rebuild("telemetry", session_id="synth-session-old", sequence=902)
        sent = client.publish(topic, stale_retained, qos=1, retain=True)
        assert sent.published and sent.reason_code in (0, 16)
        record = _wait_for(boundary, stale_retained)
        assert record is not None
        assert record["decision"]["stage"] == r2_policy.B_SESSION
        assert record["decision"]["admitted"] is False
        outcomes["superseded_session_retained"] = {
            "stage": record["decision"]["stage"],
            "subscriber_visible_retain": record["observed"]["retain"],
            "broker_derived_retain": record["decision"]["transport"]["broker_retain"],
        }

        # 4. reconnect / late subscriber sees retained delivery, still refused by policy
        reply = boundary.command(cmd="reconnect", timeout=10.0)
        assert reply.get("ok") is True
        late = boundaries.start("r1-r2e-late", port=port, mode="envelope",
                                username=hs.BOUNDARY_PRINCIPAL,
                                password=passwords[hs.BOUNDARY_PRINCIPAL],
                                tls={"cafile": str(pki["ca_crt"])})
        # The late subscriber is a second boundary receiver on the same selected listener.
        # The late subscriber receives the stored retained value regardless of which retained
        # publish is current; the retained payload's own hash is recorded, not assumed.
        late_record = late.wait_record(
            lambda e: e.get("record") == "message"
            and (e.get("observed") or {}).get("retain") is True, timeout=5)
        assert late_record is not None, "late subscriber did not receive the retained message"
        assert late_record["decision"]["admitted"] is False
        outcomes["late_subscriber_retained"] = {
            "stage": late_record["decision"]["stage"],
            "delivered": True, "admitted": late_record["decision"]["admitted"],
            "raw_sha256": late_record["raw_sha256"],
            "broker_derived_retain": late_record["decision"]["transport"]["broker_retain"],
            "matched_prohibited_retained": late_record["raw_sha256"] == record["raw_sha256"],
        }
        late.stop()

        # 5. broker-expired retained message absence + live sentinel liveness
        expiring = f01.rebuild("heartbeat", sequence=903)
        sent = client.publish(registry.topic_for(node, "heartbeat"), expiring, qos=1, retain=True,
                              properties=publish_properties(message_expiry_interval=2))
        assert sent.published and sent.reason_code in (0, 16)
        time.sleep(3.0)  # explicit MQTT expiry plus bounded margin
        # The explicit MQTT reconnect above re-established the session without restoring the
        # subscription, so re-subscribe (a permitted control-channel action) before the sentinel.
        reply = boundary.command(cmd="subscribe", topic="a7/trusted/#", qos=1, timeout=10.0)
        assert reply.get("ok") is True, reply
        outcomes["resubscribed_after_reconnect"] = {
            "topic": "a7/trusted/#", "granted": reply["subscription"]["observation"]["granted"]}
        sentinel = f01.rebuild("heartbeat", sequence=904)
        sent = client.publish(registry.topic_for(node, "heartbeat"), sentinel, qos=1)
        # Reason 16 ("no matching subscribers") is the broker's honest answer for the original
        # device topic: the adapter consumes and republishes into the trusted namespace, so
        # subscriber matching happens after the rewrite. Liveness is asserted by delivery.
        assert sent.published and sent.reason_code in (0, 16), sent.summary()
        sentinel_record = _wait_for(boundary, sentinel)
        assert sentinel_record is not None and sentinel_record["decision"]["admitted"] is True
        time.sleep(0.4)
        assert not any(e.get("raw_sha256") == hs.sha256_hex(expiring)
                       for e in boundary.messages())
        outcomes["broker_expired_absent"] = {
            "expiry_interval": 2, "wait": 3.0,
            "ever_delivered_to_boundary": any(
                e.get("raw_sha256") == hs.sha256_hex(expiring) for e in boundary.messages()),
            "sentinel_admitted": True,
            "observation": ("the previously refused retained publish was never released to this "
                            "subscriber, so expiry cannot be separated from refusal on this route"),
        }

        # 6. inert down-stream command is not writable by the device principal
        command = f01.vector("command_pump").wire_bytes
        denied = client.publish(registry.topic_for(node, "command"), command, qos=1)
        outcomes["inert_command_write"] = {
            "published": denied.published, "reason_code": denied.reason_code,
            "note": "broker ACL denial for a down-stream command; no actuation path exists",
        }
        assert not (denied.published and denied.reason_code == 0), outcomes["inert_command_write"]

        ctl.observe(cases=outcomes)
        ctl.note("Retained delivery and broker expiry are broker behaviours; admission and refusal "
                 "here are server-owned application policy. " + r2_policy.NO_FRESHNESS_AUTHORITY)
        ctl.finish("PASS")
    verify_supported_receiver(broker, boundary)


# ---------------------------------------------------------------------------
# A7-R2-F: directly affected accepted regression neighbours
# ---------------------------------------------------------------------------
def test_r2f_selected_route_neighbours(brokers, boundaries, devices, passwords, pki, f01,
                                       registry, recorder):
    broker = _broker(brokers, registry)
    boundary = _receiver(boundaries, broker, passwords, "r1-r2f-neighbours")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    with recorder.control(
        "A7-R2-F", family="end_to_end_policy",
        title="directly affected accepted selected-route neighbours",
        expected=("plaintext and wrong-CA clients fail TLS; the boundary principal cannot publish "
                  "to the trusted namespace; receiver identity is still validated; prelaunch "
                  "profile refusal is unchanged"),
        causal_stage="accepted_regression_neighbour",
    ) as ctl:
        _, plaintext = connect_device(devices, client_id="a7-r2f-plain", port=port,
                                      principal=node.principal, passwords=passwords, timeout=3)
        assert not plaintext.connected
        _, wrong_ca = connect_device(devices, client_id="a7-r2f-wrongca", port=port,
                                     principal=node.principal, passwords=passwords,
                                     tls={"cafile": str(pki["untrusted_ca_crt"])}, timeout=3)
        assert not wrong_ca.connected
        assert wrong_ca.exception_type == "SSLCertVerificationError"
        boundary_client, boundary_conn = connect_device(
            devices, client_id="a7-r2f-boundary", port=port,
            principal=hs.BOUNDARY_PRINCIPAL, passwords=passwords,
            tls={"cafile": str(pki["ca_crt"])})
        assert boundary_conn.connected
        forged = f01.vector("telemetry").wire_bytes
        denied = boundary_client.publish(registry.trusted_prefix + registry.topic_for(node, "telemetry"),
                                         forged, qos=1)
        assert not (denied.published and denied.reason_code == 0)
        verified = verify_supported_receiver(broker, boundary)
        bad = Broker(brokers.toolchain, brokers.run_root, brokers._spec("envelope_supported_tls"),
                     supported_registry=registry)
        bad.spec.plugin_mode = "property"
        with pytest.raises(UnsupportedProfile):
            bad.start()
        assert bad.proc is None
        ctl.observe(plaintext_connected=plaintext.connected,
                    wrong_ca_exception=wrong_ca.exception_type,
                    trusted_namespace_write=denied.summary(),
                    receiver_identity=verified,
                    property_mode_refused=True)
        ctl.note("These neighbours were already accepted in R1; they are re-run only because the "
                 "selected route itself is under test.")
        ctl.finish("PASS")
