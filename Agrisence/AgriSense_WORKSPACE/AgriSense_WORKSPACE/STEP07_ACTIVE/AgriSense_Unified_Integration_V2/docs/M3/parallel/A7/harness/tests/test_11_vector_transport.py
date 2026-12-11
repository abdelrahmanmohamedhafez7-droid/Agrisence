"""Immutable F01 corpus across synthetic MQTT envelope path (development)."""
from __future__ import annotations

import base64
from a7h import harness_support as hs
from helpers import connect_device, sha256_hex, start_boundary


def test_v3_corpus_transmitted_unmodified_and_f01_evaluated(
    brokers, boundaries, devices, passwords, f01, registry, topic_of, recorder
):
    broker = brokers.get("envelope")
    port = broker.spec.listeners[0].port
    topic = topic_of(hs.NODE_VEC_MAIN, "telemetry")
    vectors = f01.v3_vectors()
    with recorder.control("A7-V03", family="f01_vectors", title="immutable v3 corpus over envelope MQTT",
                          expected="each original wire payload crosses the broker unchanged and reaches canonical F01 evaluation",
                          causal_stage="transport_and_canonical_f01") as ctl:
        boundary = start_boundary(boundaries, "v03", port=port, mode="envelope", passwords=passwords,
                                  subscriptions=[{"topic": registry.trusted_prefix + topic, "qos": 1}])
        client, connected = connect_device(devices, client_id="a7-v03-vector-sender", port=port,
                                           principal=hs.VEC_MAIN, passwords=passwords)
        assert connected.connected
        outcomes = []
        assert vectors
        for index, vector in enumerate(vectors, 1):
            pub = client.publish(topic, vector.wire_bytes, qos=1)
            assert pub.published and pub.reason_code == 0, (vector.vector_id, pub.summary())
            messages = boundary.wait_messages(index, timeout=5)
            assert len(messages) == index, (vector.vector_id, len(messages), index)
            record = messages[index - 1]
            assert base64.b64decode(record["raw_b64"], validate=True) == vector.wire_bytes, vector.vector_id
            assert record["raw_sha256"] == sha256_hex(vector.wire_bytes), vector.vector_id
            assert record["raw_len"] == len(vector.wire_bytes), vector.vector_id
            decision = record["decision"]
            assert decision["trusted"]["trusted_principal"] == hs.VEC_MAIN, vector.vector_id
            observed = decision["f01_outcome"]
            expected = "accepted" if vector.is_accept else "rejected"
            assert observed == expected, (vector.vector_id, expected, decision)
            outcomes.append({"id": vector.vector_id, "expected_f01": expected, "observed_f01": observed,
                             "raw_sha256": record["raw_sha256"], "raw_len": record["raw_len"],
                             "post_f01_stage": decision["stage"], "admitted": decision["admitted"]})
        ctl.observe(count=len(outcomes), vectors=outcomes)
        ctl.note("The fixed telemetry topic and main principal exercise F01 processing, not valid end-to-end routing for every vector; later policy stages can reject otherwise valid F01 payloads. No hardware or image transport authority is implied.")
        ctl.finish("PASS")
