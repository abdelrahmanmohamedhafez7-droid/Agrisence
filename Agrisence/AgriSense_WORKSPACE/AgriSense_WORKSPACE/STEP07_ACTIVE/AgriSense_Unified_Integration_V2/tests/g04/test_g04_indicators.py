"""CP04: LED/buzzer *intent* semantics -- software only, evidence-gated, no actuation.

The two rules that carry the requirement:

* yellow follows a **durable upload receipt**, never an inference completion;
* the buzzer is a severity signal and a **mute is independent of resolution** (and of state).

The real G03 projection in these tests is produced by G03's own accepted lifecycle; the
`RESULT_AVAILABLE` projection is the one synthetic input, and it is labelled as such because a real
one would require running a model to prove a negative.
"""
from __future__ import annotations

import pytest

from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.facts import (g03_capture_evidence, parse_utc, receipt_window_expired,
                                verified_receipt, verify_receipt_claim, yellow_eligible)
from services.g04.lifecycle import AlertLifecycle
from services.g04.store import G04Store
from tests.g04 import _support as support


def build(tmp_path, *, clock=None, recipient: bool = False):
    clock = clock or support.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = AlertLifecycle(store, allocation=support.allocation_scope(), clock=clock)
    if recipient:
        lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                     farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    return store, lifecycle, clock


@pytest.fixture(scope="module")
def g03_projection(tmp_path_factory):
    """One real G03 capture, built once: a durable upload receipt with inference pending."""
    root = tmp_path_factory.mktemp("g03")
    world = support.provision_g03(root)
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    assert evidence is not None
    return world, evidence


def test_an_open_s1_alert_turns_the_intent_red_and_the_buzzer_critical(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    lifecycle.admit(support.fact(observed=clock()))
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["colour"] == C.COLOUR_RED
    assert intent["buzzer"] == C.BUZZER_CRITICAL
    assert intent["reason"] == "OPEN_S1_ALERT"
    assert intent["detail"]["physical_actuation_performed"] is False


def test_muting_silences_the_buzzer_without_changing_the_intent_or_the_alert(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    lifecycle.mute(admitted.alert["alert_id"], actor="operator-a", seconds=120)
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["colour"] == C.COLOUR_RED          # muting is not resolving and not hiding
    assert intent["buzzer"] == C.BUZZER_SILENT
    assert store.alert(admitted.alert["alert_id"])["state"] == C.STATE_ACTIVE
    assert intent["detail"]["mute_is_a_resolution"] is False


def test_acknowledging_does_not_silence_the_buzzer(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    lifecycle.acknowledge(admitted.alert["alert_id"], actor="operator-a")
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["buzzer"] == C.BUZZER_CRITICAL
    assert intent["colour"] == C.COLOUR_RED


def test_green_requires_evidence_and_is_never_the_default(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    empty = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert empty["colour"] == C.COLOUR_UNKNOWN
    assert empty["reason"] == "INSUFFICIENT_EVIDENCE"
    healthy = lifecycle.indicator_intent(
        node_id="node-1", facts=[support.fact(kind="reading_fresh", observed=clock())])
    assert healthy["colour"] == C.COLOUR_GREEN
    assert healthy["reason"] == "CONDITIONS_HEALTHY_AND_FRESH"


def test_a_breach_or_a_stale_fact_prevents_green(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    stale = support.fact(kind="reading_stale", availability=C.FACT_STALE, observed=clock())
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[stale])
    assert intent["colour"] == C.COLOUR_UNKNOWN
    assert intent["detail"]["health"]["healthy"] is False


def test_yellow_follows_a_durable_upload_receipt_and_expires_after_two_seconds(
        tmp_path, g03_projection):
    world, projection = g03_projection
    receipt_at = parse_utc(projection["receipt"]["receipt_at_utc"])
    clock = support.FakeClock(receipt_at)
    store, lifecycle, _ = build(tmp_path, clock=clock)
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[], projection=projection)
    assert projection["stage"] == "INFERENCE_PENDING"
    assert yellow_eligible(projection) is True
    assert intent["colour"] == C.COLOUR_YELLOW
    assert intent["reason"] == "DURABLE_RECEIPT_AWAITING_INFERENCE"
    assert intent["detail"]["receipt_verified"] is True
    expires = parse_utc(intent["expires_utc"])
    assert (expires - receipt_at).total_seconds() == C.YELLOW_DURATION_SECONDS
    clock.advance(C.YELLOW_DURATION_SECONDS + 1)
    after = lifecycle.indicator_intent(node_id="node-1", facts=[], projection=projection)
    assert after["colour"] != C.COLOUR_YELLOW
    assert receipt_window_expired(projection["receipt"]["receipt_at_utc"], clock.now()) is True


def test_yellow_is_not_triggered_by_inference_completion(tmp_path, g03_projection):
    """SYNTHETIC projection: a real result would need a model run to prove a negative."""
    _, projection = g03_projection
    completed = dict(projection)
    completed["stage"] = "RESULT_AVAILABLE"
    clock = support.FakeClock(parse_utc(projection["receipt"]["receipt_at_utc"]))
    store, lifecycle, _ = build(tmp_path, clock=clock)
    assert yellow_eligible(completed) is False
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[], projection=completed)
    assert intent["colour"] != C.COLOUR_YELLOW
    assert intent["detail"]["inference_started"] is True


def test_a_fabricated_or_contradicted_receipt_is_refused(tmp_path, g03_projection):
    _, projection = g03_projection
    durable = verified_receipt(projection)
    assert verify_receipt_claim(projection, {"bytes_sha256": durable["bytes_sha256"]})
    with pytest.raises(G04Refused) as mismatch:
        verify_receipt_claim(projection, {"bytes_sha256": "0" * 64})
    assert mismatch.value.code == C.RECEIPT_UNVERIFIED
    with pytest.raises(G04Refused) as absent:
        verify_receipt_claim(None, {"bytes_sha256": "0" * 64})
    assert absent.value.code == C.RECEIPT_UNVERIFIED
    with pytest.raises(G04Refused) as wrong_capture:
        verify_receipt_claim(projection, {"capture_id": "capture:someone-else"})
    assert wrong_capture.value.code == C.RECEIPT_UNVERIFIED


def test_the_intent_never_mutates_the_alert_it_reports_on(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    before = store.alert(admitted.alert["alert_id"])
    lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert store.alert(admitted.alert["alert_id"]) == before
    assert store.audit_chain()["intact"] is True


def test_an_intent_needs_a_node_and_a_scope_mismatch_cannot_widen_it(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="", facts=[])
    assert refused.value.code == C.SCOPE_UNAVAILABLE
    # an S1 alert on another plot must not turn this node red
    lifecycle.admit(support.fact(farm="farm-z", plot="plot-7", observed=clock()))
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[], farm_id="farm-a",
                                       plot_id="plot-1")
    assert intent["colour"] == C.COLOUR_UNKNOWN
    wider = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert wider["colour"] == C.COLOUR_RED, "without a node scope the tenant still binds it"
