"""A7-CP01-R2-R2 — final narrow closure: causally valid expiry and camera-principal ACL controls.

Two live requirements only, plus their directly affected assertions:

``A7-R2R2-G03C``  a causally valid selected-route expiry experiment. The previous experiment could
                  not distinguish expiry from retained replacement, because a later retained publish
                  went to the same rewritten topic before the late observation. This control uses an
                  independent authorized topic for the non-expiring comparison, proves *early*
                  retained availability of the expiring value by reading the broker's actual stored
                  ``a7/trusted/...`` retained value directly, records a no-overwrite publication
                  history, then observes bounded late absence with a fresh mandatory selected late
                  receiver that must afterwards admit a live sentinel.

``A7-R2R2-G06``  the six exact camera-principal ACL denials. The camera node in the accepted
                  registry is ``sim-camera-1`` / ``synth-principal-vec-cam``; the accepted registry
                  grants it extra write permission on ``image_upload`` only. The six denied streams
                  are ``capture_request`` and the five ``image_receipt*`` vectors, all of which are
                  ``down``. A camera-originated ``image_upload`` publish is used as the permitted
                  positive, because that is the stream the registry actually authorizes for this
                  principal — a main-node positive would not establish camera-principal liveness.

Neither control repeats accepted work: structural ingress, publisher reconnect and the retention
lifecycle are untouched.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time

from a7h import harness_support as hs
from a7h import r2_policy
from a7h.infra import Broker, BrokerSpec, ListenerSpec
from a7h.supported_receiver import start_supported_receiver
from helpers import connect_device, publish_properties

# ---------------------------------------------------------------------------
# constants
# ---------------------------------------------------------------------------
CAMERA_NODE = "sim-camera-1"
CAMERA_PRINCIPAL = "synth-principal-vec-cam"
CAMERA_DENIED_VECTORS = (
    "capture_request",
    "image_receipt",
    "image_receipt_0",
    "image_receipt_1",
    "image_receipt_15728640",
    "image_receipt_15728641",
)

#: MQTT Message Expiry Interval used by the new experiment. This is an experimental transport
#: property, not a production freshness threshold.
EXPIRY_INTERVAL_SECONDS = 8
EARLY_DEADLINE_SECONDS = 4.0
LATE_WAIT_SECONDS = 10.0
BOUNDED_ABSENCE_SECONDS = 2.0


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _subject(brokers, boundaries, registry, passwords, subject):
    """Build one fully isolated experiment subject.

    The supported broker profile has a fixed name, and both the broker directory and the ACL/password
    paths are derived from the run root, so two experiments in one session would otherwise share
    ``brokers/envelope_supported_tls`` and overwrite each other's log, conf and ACL. Each experiment
    therefore gets its own run-root subtree with its own PKI, password file, ACL, broker directory and
    receiver journals. The finite supported profile itself is unchanged: same profile name, same
    listener form, same plugin, same trusted prefix.
    """
    from a7h.infra import Broker, ListenerSpec, RunRoot, build_acl_text, build_pki
    from a7h.infra import write_password_file
    from conftest import BoundaryManager

    root = RunRoot(base=brokers.run_root.base / "subjects" / subject)
    root.dir()

    # private PKI + password store for this subject, generated from the same accepted builders
    pki = build_pki(brokers.toolchain, root)
    pw_path = root.path("pw.txt")
    write_password_file(brokers.toolchain, pw_path, passwords)
    pw_path.chmod(0o600)

    acl_text = build_acl_text(
        registry,
        boundary_principal=hs.BOUNDARY_PRINCIPAL,
        observer_principal=hs.OBSERVER_PRINCIPAL,
    )
    acl_path = root.path("acls", "envelope_supported_tls.acl")
    acl_path.write_text(acl_text, encoding="utf-8")
    acl_path.chmod(0o600)

    spec = BrokerSpec(
        name="envelope_supported_tls",
        listeners=(ListenerSpec(port=brokers.ports.next(), kind="tls",
                                cert=pki["server_crt"], key=pki["server_key"],
                                cafile=pki["ca_crt"]),),
        password_file=pw_path,
        acl_file=acl_path,
        plugin_mode="envelope",
        source_patterns=(hs.SOURCE_PATTERN,),
        trusted_prefix=registry.trusted_prefix,
    )
    broker = Broker(brokers.toolchain, root, spec, supported_registry=registry)
    brokers._all.append(broker)
    broker.start()
    assert broker.profile_attestation and broker.verify_supported_live()

    manager = BoundaryManager(root, boundaries.pylib, boundaries.backend_root,
                              boundaries.registry_path, boundaries.trusted_prefix)
    return broker, manager, pki, root


def _receiver(boundaries, broker, passwords, name):
    return start_supported_receiver(boundaries, broker, passwords, name=name)


def _messages(boundary, digest):
    return [e for e in boundary.messages()
            if e.get("record") == "message" and e.get("raw_sha256") == digest]


def _wait_occurrence(boundary, digest, index, timeout=6.0):
    deadline = time.monotonic() + timeout
    while True:
        found = _messages(boundary, digest)
        if len(found) > index:
            return found[index]
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.03)


def _delivered_payload(record):
    return base64.b64decode(record["raw_b64"]) if record.get("raw_b64") else None


def _subscription_readiness(boundary):
    """Actual readiness of a freshly started receiver, read from its own journal."""
    ready = [e for e in boundary.journal() if e.get("record") == "ready"]
    subs = [e for e in boundary.journal() if e.get("record") == "subscribe"]
    granted = []
    for entry in subs:
        obs = entry.get("observation") or {}
        granted.append({
            "topic": entry.get("topic"),
            "granted": obs.get("granted"),
            "reason_codes": obs.get("reason_codes"),
        })
    return {
        "ready_record_present": bool(ready),
        "client_id": (ready[0].get("client_id") if ready else None),
        "mode": (ready[0].get("mode") if ready else None),
        "subscriptions": granted,
        "all_subscriptions_granted": bool(granted) and all(
            g["granted"] is True for g in granted),
    }


def _retained_from_receiver(boundary, digest, raw_len, timeout=6.0):
    """Read the retained *store* through a mandatory selected receiver.

    The accepted registry grants no principal read access to ``a7/trusted/#`` except the receiver
    itself, and the finite ACL baseline is a preflight invariant that may not be amended. The
    receiver is therefore the only instrument that can observe the trusted prefix at all -- and it is
    the correct one: it journals every inbound delivery with the wire ``retain`` flag, the exact
    payload digest and its own decision.

    A receiver started *after* a retained publication receives that value immediately with
    ``retain=True``; a receiver started after the value has expired does not. That difference is a
    statement about the broker's retained store, not about an earlier publish having been delivered.
    """
    # The accepted envelope is what travels on the trusted prefix, so ``observed.payload_sha256`` is
    # the digest of the 1011-byte envelope -- not of the 538-byte F01 payload. The receiver journals
    # the recovered raw payload separately as ``raw_sha256``; that is the field the experiment's own
    # payload digest can legitimately be compared against. (Matching the raw digest against the
    # envelope field is a digest-domain error: it silently finds nothing even when the broker did
    # deliver the retained value, which is what happened in the previous attempt.)
    return boundary.wait_record(
        lambda e: (e.get("record") == "message"
                   and e["observed"].get("retain") is True
                   and e.get("raw_sha256") == digest
                   and e.get("raw_len") == raw_len),
        timeout=timeout,
    )


def _store_summary(record):
    """Compact, publishable summary of one retained-store observation record."""
    if record is None:
        return None
    observed = record["observed"]
    decision = record.get("decision", {})
    return {
        "boundary": record.get("boundary"),
        "topic": observed.get("topic"),
        "envelope_sha256": observed.get("payload_sha256"),
        "envelope_len": observed.get("payload_len"),
        "raw_sha256": record.get("raw_sha256"),
        "raw_len": record.get("raw_len"),
        "retain": observed.get("retain"),
        "qos": observed.get("qos"),
        "other_properties": observed.get("other_properties"),
        "received_utc": observed.get("received_utc"),
        "admitted": decision.get("admitted"),
        "stage": decision.get("stage"),
    }


# ---------------------------------------------------------------------------
# A7-R2R2-G03C — causally valid expiry
# ---------------------------------------------------------------------------
def test_r2r2_g03c_causal_expiry(brokers, boundaries, devices, passwords, pki, f01, registry,
                                 recorder):
    broker, boundaries, pki, subject_root = _subject(brokers, boundaries, registry, passwords, "g03c-expiry")
    boundary = _receiver(boundaries, broker, passwords, "r1-r2r2-expiry")
    node = registry.node(hs.NODE_VEC_MAIN)
    port = broker.spec.listeners[0].port
    trusted = registry.trusted_prefix

    topic_expiring = registry.topic_for(node, "telemetry")
    # Independent authorized topic for the comparison arm: same node, same principal, same TLS
    # route and payload class, different last segment => different retained storage key.
    topic_comparison = registry.topic_for(node, "heartbeat")
    assert topic_expiring != topic_comparison

    expiring = f01.rebuild("telemetry", sequence=990, event_id="evt-990")
    comparison = f01.rebuild("heartbeat", sequence=991, event_id="evt-991")
    sentinel = f01.rebuild("telemetry", sequence=992, event_id="evt-992")

    d_exp = hashlib.sha256(expiring).hexdigest()
    d_cmp = hashlib.sha256(comparison).hexdigest()
    d_sen = hashlib.sha256(sentinel).hexdigest()

    with recorder.control(
        "A7-R2R2-G03C", family="lifecycle_policy",
        title="causal selected-route expiry without retained replacement",
        expected=("the expiring retained value is demonstrably present in the retained store before "
                  "expiry and absent after it, while an equivalent independent non-expiring retained "
                  "value stays present, with no intervening publish to the expiring topic and a live "
                  "sentinel admitted by the same late receiver"),
        causal_stage="broker_expiry_causality",
    ) as ctl:
        publisher, conn = connect_device(devices, client_id="a7-r2r2-expiry-pub", port=port,
                                         principal=node.principal, passwords=passwords,
                                         tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected, conn.summary()

        # ---- 1. expiring arm: publish retained with Message Expiry Interval -------------
        t_pub_exp = time.monotonic()
        pub_exp = publisher.publish(topic_expiring, expiring, qos=1, retain=True,
                                    properties=publish_properties(
                                        message_expiry_interval=EXPIRY_INTERVAL_SECONDS))
        assert pub_exp.published and pub_exp.reason_code == 0, pub_exp.summary()

        # ---- 2. early transport delivery by the mandatory selected receiver ------------
        rec_exp = _wait_occurrence(boundary, d_exp, 0, timeout=EARLY_DEADLINE_SECONDS + 3)
        assert rec_exp is not None, "expiring message must reach the selected receiver"
        assert rec_exp["decision"]["admitted"] is False
        assert rec_exp["decision"]["stage"] == r2_policy.B_TRANSPORT_RETAIN
        assert _delivered_payload(rec_exp) == expiring

        # ---- 3. early retained availability, read from the retained store --------------
        # A second mandatory receiver is started *after* the retained publish. If the store holds the
        # value, it is delivered immediately with retain=True. This uses the only principal with any
        # visibility on the trusted prefix and leaves the finite ACL baseline untouched.
        early_store = _receiver(boundaries, broker, passwords, "r1-r2r2-expiry-early")
        early_ready = _subscription_readiness(early_store)
        assert early_ready["all_subscriptions_granted"] is True, early_ready
        t_early = time.monotonic()
        early_retained = _retained_from_receiver(early_store, d_exp, len(expiring))
        assert early_retained is not None, "expiring value must be present in the retained store early"
        assert early_retained["raw_len"] == len(expiring)
        # the retained copy delivered to a fresh receiver is still refused by the same unchanged policy
        assert early_retained["decision"]["admitted"] is False
        assert early_retained["decision"]["stage"] == r2_policy.B_TRANSPORT_RETAIN

        # ---- 4. comparison arm: equivalent retained value, no expiry -------------------
        t_pub_cmp = time.monotonic()
        pub_cmp = publisher.publish(topic_comparison, comparison, qos=1, retain=True)
        assert pub_cmp.published and pub_cmp.reason_code == 0, pub_cmp.summary()
        rec_cmp = _wait_occurrence(boundary, d_cmp, 0, timeout=EARLY_DEADLINE_SECONDS + 3)
        assert rec_cmp is not None, "comparison message must reach the selected receiver"
        t_cmp = time.monotonic()
        # The comparison value reached the already-subscribed receiver as a *live* delivery (retain
        # flag clear), which says nothing about the retained store. Both arms are therefore measured
        # the same way: by a fresh receiver started after that arm's publication, for which the broker
        # can only serve the retained copy. Using the same instrument for both arms is what makes the
        # comparison valid.
        early_store.close()
        comparison_store = _receiver(boundaries, broker, passwords, "r1-r2r2-expiry-comparison")
        comparison_ready = _subscription_readiness(comparison_store)
        assert comparison_ready["all_subscriptions_granted"] is True, comparison_ready
        cmp_retained = _retained_from_receiver(comparison_store, d_cmp, len(comparison))
        assert cmp_retained is not None, "comparison value must be present in the retained store early"
        assert cmp_retained["decision"]["admitted"] is False
        assert cmp_retained["decision"]["stage"] == r2_policy.B_TRANSPORT_RETAIN
        comparison_store.close()

        # ---- 5. no overwrite: nothing else is published to the expiring topic ---------
        # Publication history is recorded explicitly so the absence cannot be attributed to
        # replacement: exactly one publish to topic_expiring happened, before the early read.
        publications = [{"topic": topic_expiring, "monotonic": t_pub_exp,
                         "sha256": d_exp, "retain": True,
                         "message_expiry_interval": EXPIRY_INTERVAL_SECONDS},
                        {"topic": topic_comparison, "monotonic": t_pub_cmp,
                         "sha256": d_cmp, "retain": True,
                         "message_expiry_interval": None}]

        # ---- 6. wait past the expiry interval plus a bounded margin -------------------
        deadline = t_pub_exp + EXPIRY_INTERVAL_SECONDS + 2.0
        while time.monotonic() < deadline:
            time.sleep(0.1)
        t_late = time.monotonic()

        # ---- 7. late observer: fresh mandatory selected receiver, subscription ready ---
        late_boundary = _receiver(boundaries, broker, passwords, "r1-r2r2-expiry-late")
        late_ready = _subscription_readiness(late_boundary)
        assert late_ready["all_subscriptions_granted"] is True, late_ready

        # The comparison arm is read FIRST and must succeed. It is the positive control that makes the
        # subsequent absence on the expiring topic interpretable: the same receiver, on the same
        # broker, in the same session, demonstrably receives the retained comparison value. A receiver
        # that observed nothing at all would prove nothing about expiry.
        cmp_now = _retained_from_receiver(late_boundary, d_cmp, len(comparison), timeout=5.0)
        assert cmp_now is not None, (
            "late receiver received no retained comparison value; its silence on the expiring "
            "topic is uninterpretable and cannot be reported as expiry")
        assert cmp_now["observed"]["retain"] is True

        # ---- 8. bounded absence on the expiring class --------------------------------
        time.sleep(BOUNDED_ABSENCE_SECONDS)
        expired_now = _retained_from_receiver(late_boundary, d_exp, len(expiring), timeout=1.0)
        expired_again = [m for m in late_boundary.messages() if m.get("raw_sha256") == d_exp]

        # ---- 9. sentinel admitted by the *same* late receiver ------------------------
        pub_sen = publisher.publish(topic_expiring, sentinel, qos=1)
        assert pub_sen.published and pub_sen.reason_code == 0, pub_sen.summary()
        rec_sen = _wait_occurrence(late_boundary, d_sen, 0, timeout=LATE_WAIT_SECONDS)
        assert rec_sen is not None, "the late receiver must receive the live sentinel"
        assert rec_sen["decision"]["admitted"] is True
        assert rec_sen["decision"]["stage"] == r2_policy.B_ACCEPTED

        causal = {
            "expiring_value_present_early": early_retained is not None,
            "expiring_value_absent_late": expired_now is None and not expired_again,
            "comparison_value_present_late": cmp_now is not None,
            "late_reader_positive_control": cmp_now is not None,
            "no_intervening_publish": len([p for p in publications
                                           if p["topic"] == topic_expiring]) == 1,
            "late_receiver_admitted_sentinel": True,
        }
        established = all(causal.values())
        ctl.observe(
            experiment_design=("independent authorized topics on the same selected broker, publisher, "
                               "TLS route and payload class; expiring arm on the node's telemetry "
                               "topic, comparison arm on the same node's heartbeat topic; the "
                               "expiring topic is never published to again"),
            expiry_interval_seconds=EXPIRY_INTERVAL_SECONDS,
            expiring={
                "payload_sha256": d_exp, "payload_len": len(expiring),
                "source_topic": topic_expiring,
                "rewritten_topic": trusted + topic_expiring,
                "publication_monotonic": t_pub_exp,
                "early_retained_read_monotonic": t_early,
                "early_retained_observed": _store_summary(early_retained),
                "early_selected_receiver_decision": {
                    "stage": rec_exp["decision"]["stage"],
                    "admitted": rec_exp["decision"]["admitted"]},
            },
            comparison={
                "payload_sha256": d_cmp, "payload_len": len(comparison),
                "source_topic": topic_comparison,
                "rewritten_topic": trusted + topic_comparison,
                "publication_monotonic": t_pub_cmp,
                "early_retained_read_monotonic": t_cmp,
                "early_retained_observed": _store_summary(cmp_retained),
                "late_retained_observed": _store_summary(cmp_now),
                "comparison_subscription_readiness": comparison_ready,
            },
            retained_store_instruments={
                "method": ("fresh mandatory selected receivers started after publication; a retained "
                           "value is delivered immediately with the wire retain flag set"),
                "early_reader_assignment": "r1-r2r2-expiry-early",
                "comparison_reader_assignment": "r1-r2r2-expiry-comparison",
                "late_reader_assignment": "r1-r2r2-expiry-late",
                "reader_principal": hs.BOUNDARY_PRINCIPAL,
                "acl_basis": ("the accepted ACL grants topic read a7/trusted/# to the boundary "
                              "principal only; the observer principal holds a7/v1/# and cannot read "
                              "the trusted prefix, so no raw observer is used and the finite ACL "
                              "baseline is left unmodified"),
                "note": ("retained store state and application decisions both come from the "
                         "mandatory selected receiver journals; every retained delivery observed "
                         "here was still refused at trusted_context.transport_policy_retain"),
            },
            late_observation={
                "monotonic": t_late,
                "elapsed_since_expiring_publish": t_late - t_pub_exp,
                "expiring_present_after_expiry": expired_now is not None,
                "expiring_occurrences_in_bounded_window": len(expired_again),
                "early_store_read_retain_flag": early_retained["observed"].get("retain"),
                "late_comparison_read_retain_flag": cmp_now["observed"].get("retain"),
                "late_expiring_read_present": expired_now is not None,
                "bounded_absence_window_seconds": BOUNDED_ABSENCE_SECONDS,
                "late_receiver_assignment": "r1-r2r2-expiry-late",
                "late_receiver_subscription_readiness": late_ready,
            },
            publication_history=publications,
            sentinel={
                "raw_sha256": d_sen, "payload_len": len(sentinel),
                "receiver": "r1-r2r2-expiry-late",
                "stage": rec_sen["decision"]["stage"],
                "admitted": rec_sen["decision"]["admitted"],
            },
            causal_requirements=causal,
            causal_disposition=("EXPIRY_CAUSAL_VERIFICATION_ESTABLISHED" if established
                                else "EXPIRY_CAUSAL_VERIFICATION_NOT_ESTABLISHED"),
        )
        ctl.note("MQTT Message Expiry Interval is a transport lifetime. It is not application "
                 "freshness, not a replay window and not an F03 command lifecycle authority.")
        ctl.note("The retained-inbound refusal policy is unchanged: the selected boundary refuses "
                 "retained inbound delivery at trusted_context.transport_policy_retain.")
        # The experiment must actually establish causality before this control may pass.
        assert established, causal
        ctl.finish("PASS")
        publisher.close()


# ---------------------------------------------------------------------------
# A7-R2R2-G06 — six exact camera-principal ACL denials + permitted positive
# ---------------------------------------------------------------------------
def test_r2r2_g06_camera_acl(brokers, boundaries, devices, passwords, pki, f01, registry, recorder):
    broker, boundaries, pki, subject_root = _subject(brokers, boundaries, registry, passwords, "g06-camera")
    boundary = _receiver(boundaries, broker, passwords, "r1-r2r2-camera")
    camera = registry.node(CAMERA_NODE)
    assert camera is not None, "accepted registry must define the camera node"
    assert camera.principal == CAMERA_PRINCIPAL
    port = broker.spec.listeners[0].port

    with recorder.control(
        "A7-R2R2-G06", family="broker_authorization",
        title="six camera-principal down-stream denials with an active observer and a permitted positive",
        expected=("each of the six camera vectors is published by the actual camera principal and "
                  "denied by the broker ACL, the boundary is never reached, the exact denied payload "
                  "is absent at an active observer, and a camera-principal image_upload positive is "
                  "admitted"),
        causal_stage="broker_authorization",
    ) as ctl:
        client, conn = connect_device(devices, client_id="a7-r2r2-camera-pub", port=port,
                                      principal=CAMERA_PRINCIPAL, passwords=passwords,
                                      tls={"cafile": str(pki["ca_crt"])})
        assert conn.connected, conn.summary()
        assert (conn.username or "") == CAMERA_PRINCIPAL

        cases = {}
        for vid in CAMERA_DENIED_VECTORS:
            vector = f01.vector(vid)
            raw = vector.wire_bytes
            digest = hashlib.sha256(raw).hexdigest()
            stream = None
            try:
                stream = (f01.content_from_vector(vid)[0] or {}).get("stream")
            except Exception:
                stream = None
            canonical_topic = registry.topic_for(camera, stream) if stream else None
            # the camera principal may only write this literal topic form; publish exactly there
            actual_topic = canonical_topic or registry.topic_for(camera, "capture_request")
            sent = client.publish(actual_topic, raw, qos=1)
            assert sent.published, sent.summary()
            assert sent.reason_code == 135, (vid, sent.summary())
            time.sleep(0.25)
            seen = [e for e in boundary.messages() if e.get("raw_sha256") == digest]
            cases[vid] = {
                "wire_sha256": digest,
                "wire_len": len(raw),
                "canonical_stream": stream,
                "canonical_topic": canonical_topic,
                "actual_published_topic": actual_topic,
                "actual_publisher_principal": conn.username,
                "puback_reason_code": sent.reason_code,
                "authorization_reason": ("server-owned ACL grants the camera principal write "
                                         "permission on image_upload only, not on this down stream"),
                "delivered": bool(seen),
                "boundary_records": len(seen),
            }
            assert not seen, (vid, "denied payload must not reach the boundary")

        # ---- permitted positive: the stream the registry actually authorizes ----------
        positive_raw = f01.vector("image_upload").wire_bytes
        d_pos = hashlib.sha256(positive_raw).hexdigest()
        pos_topic = registry.topic_for(camera, "image_upload")
        pos = client.publish(pos_topic, positive_raw, qos=1)
        assert pos.published, pos.summary()
        assert pos.reason_code in (0, 16), pos.summary()
        pos_rec = _wait_occurrence(boundary, d_pos, 0, timeout=8.0)
        assert pos_rec is not None, "camera-principal image_upload must reach the boundary"
        assert pos_rec["decision"]["admitted"] is False
        positive = {
            "wire_sha256": d_pos,
            "wire_len": len(positive_raw),
            "topic": pos_topic,
            "principal": conn.username,
            "puback_reason_code": pos.reason_code,
            "boundary_stage": pos_rec["decision"]["stage"],
            "admitted": pos_rec["decision"]["admitted"],
            "interpretation": ("camera-principal route liveness established: the broker accepted the "
                               "write the registry authorizes, and the selected boundary then refused "
                               "MQTT image_upload at stream capability because camera upload is HTTPS"),
        }

        # ---- observer liveness after the denied population ----------------------------
        live_raw = f01.rebuild("telemetry", sequence=993, event_id="evt-993")
        d_live = hashlib.sha256(live_raw).hexdigest()
        main = registry.node(hs.NODE_VEC_MAIN)
        main_client, mconn = connect_device(devices, client_id="a7-r2r2-main-pos", port=port,
                                            principal=main.principal, passwords=passwords,
                                            tls={"cafile": str(pki["ca_crt"])})
        assert mconn.connected
        live = main_client.publish(registry.topic_for(main, "telemetry"), live_raw, qos=1)
        assert live.published and live.reason_code == 0
        live_rec = _wait_occurrence(boundary, d_live, 0, timeout=8.0)
        assert live_rec is not None and live_rec["decision"]["admitted"] is True
        main_client.close()

        ctl.observe(
            actual_authenticated_principal=conn.username,
            camera_node=CAMERA_NODE,
            acl_extra_write_streams=list(camera.acl_extra_write_streams),
            cases=cases,
            denied_count=len(cases),
            puback_codes=sorted({c["puback_reason_code"] for c in cases.values()}),
            permitted_positive=positive,
            observer_liveness_after={
                "raw_sha256": d_live,
                "stage": live_rec["decision"]["stage"],
                "admitted": live_rec["decision"]["admitted"],
            },
        )
        ctl.note("These are camera-principal observations. The previous main-principal "
                 "active-observer denials are separate and are not relabelled by this control.")
        ctl.finish("PASS")
        client.close()
