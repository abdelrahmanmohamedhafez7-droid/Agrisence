"""Canonical F01 development controls; no transport or production startup."""
from __future__ import annotations

import hashlib
import pytest
import rfc8785
from a7h.f01reuse import OMIT


def test_all_v3_selected_accepted_vectors(f01, recorder):
    vectors = f01.v3_vectors()
    mode, environment = f01.vector_deployment()
    deployment = f01.Deployment(mode, environment)
    outcomes = []
    with recorder.control("A7-V01", family="f01_vectors", title="canonical v3-selected vector corpus",
                          expected="each source vector agrees with canonical F01 validation and accepted canonical bytes",
                          causal_stage="canonical_f01") as ctl:
        assert vectors
        for vector in vectors:
            try:
                msg = f01.validate_message(vector.wire_bytes, expected_deployment=deployment,
                                           expected_protocol_version=f01.PROTOCOL_VERSION_V3)
                result = "accept"
                reason = None
                content = f01.parse_strict_json(vector.wire_bytes)["content"]
                canonical = rfc8785.dumps(content)
                assert vector.canonical_content_utf8 is not None and canonical == vector.canonical_content_utf8.encode("utf-8"), vector.vector_id
                assert vector.sha256 == hashlib.sha256(canonical).hexdigest() == msg.content_sha256, vector.vector_id
            except f01.ContractRejected as exc:
                result = "reject"
                reason = str(exc)
            assert result == vector.expected_outcome, (vector.vector_id, vector.expected_outcome, result, reason)
            outcomes.append({"id": vector.vector_id, "expected": vector.expected_outcome,
                             "observed": result, "source_category": vector.rejection_category,
                             "actual_reason": reason,
                             "wire_sha256": hashlib.sha256(vector.wire_bytes).hexdigest(),
                             "wire_len": len(vector.wire_bytes)})
        ctl.observe(selected_version=f01.PROTOCOL_VERSION_V3, vector_count=len(vectors),
                    accepts=sum(x["observed"] == "accept" for x in outcomes),
                    rejects=sum(x["observed"] == "reject" for x in outcomes), vectors=outcomes)
        ctl.note("Canonical-validator-only probe; raw bytes were not sent over MQTT by this control.")
        ctl.finish("PASS")


def test_version_boundary_is_server_owned(f01, recorder):
    deployment = f01.Deployment(*f01.vector_deployment())
    cases = {"missing": OMIT, "unsupported": "f01-msg/9.0", "downgrade": "f01-msg/2.0"}
    with recorder.control("A7-V02", family="f01_vectors", title="missing, unsupported and downgrade versions rejected",
                          expected="canonical validator requires server-selected f01-msg/3.0", causal_stage="canonical_f01") as ctl:
        accepted = f01.vector("telemetry").wire_bytes
        assert f01.validate_message(accepted, expected_deployment=deployment,
                                    expected_protocol_version=f01.PROTOCOL_VERSION_V3)
        reasons = {}
        for label, version in cases.items():
            raw = f01.rebuild("telemetry", protocol_version=version)
            with pytest.raises(f01.ContractRejected) as exc:
                f01.validate_message(raw, expected_deployment=deployment,
                                     expected_protocol_version=f01.PROTOCOL_VERSION_V3)
            reasons[label] = str(exc.value)
        ctl.observe(expected_version=f01.PROTOCOL_VERSION_V3, rejection_reasons=reasons)
        ctl.finish("PASS")
