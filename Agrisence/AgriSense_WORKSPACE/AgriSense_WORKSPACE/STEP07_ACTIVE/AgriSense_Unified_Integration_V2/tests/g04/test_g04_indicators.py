"""CP04 (R1): indicator intent -- truth, scope, and an absolute receipt window.

R1.2 fixed three product defects Central reproduced:

* green was claimed from a single stale fact (a `reading_fresh` observed 48 hours earlier);
* yellow was claimed from a caller-supplied "projection" with no durable digest and a foreign farm;
* muting one critical incident silenced the buzzer for all of them.

These tests are written against the *entry point an operator actually calls*, not against a helper.
"""
from __future__ import annotations

import pytest

from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.facts import g03_capture_evidence, parse_utc
from services.g04.store import G04Store
from tests.g04 import _support as support


def build(tmp_path, *, clock=None, g03_root=None, recipient: bool = False):
    clock = clock or support.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = support.lifecycle(store, clock=clock, g03_root=g03_root)
    if recipient:
        lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                     farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    return store, lifecycle, clock


@pytest.fixture(scope="module")
def g03_capture(tmp_path_factory):
    root = tmp_path_factory.mktemp("g03")
    world = support.provision_g03(root)
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    assert evidence["stage"] == "INFERENCE_PENDING"
    return world, evidence


# --------------------------------------------------------------------------- #
# red / buzzer
# --------------------------------------------------------------------------- #
def test_an_open_s1_alert_turns_the_intent_red_and_the_buzzer_critical(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    lifecycle.admit(support.fact(observed=clock()))
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["colour"] == C.COLOUR_RED
    assert intent["buzzer"] == C.BUZZER_CRITICAL
    assert intent["reason"] == "OPEN_S1_ALERT"
    assert intent["detail"]["physical_actuation_performed"] is False


def test_muting_one_critical_incident_does_not_silence_another(tmp_path):
    """Central's reproduction: two incidents, one muted, the buzzer must not go quiet."""
    _, lifecycle, clock = build(tmp_path)
    first = lifecycle.admit(support.fact(event_id="evt-1", observed=clock()))
    second = lifecycle.admit(support.fact(event_id="evt-2", observed=clock()))
    lifecycle.mute(first.alert["alert_id"], actor="operator-a", seconds=120)
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["colour"] == C.COLOUR_RED
    assert intent["buzzer"] == C.BUZZER_CRITICAL, "an unmuted critical incident still sounds"
    assert intent["detail"]["buzzer_source"] == f"unmuted-criticals:{second.alert['alert_id']}"
    # and once both are muted the buzzer is silent while both alerts stay open
    lifecycle.mute(second.alert["alert_id"], actor="operator-a", seconds=120)
    quiet = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert quiet["buzzer"] == C.BUZZER_SILENT
    assert quiet["colour"] == C.COLOUR_RED
    assert all(alert["state"] == C.STATE_ACTIVE for alert in
               (lifecycle.store.alert(first.alert["alert_id"]),
                lifecycle.store.alert(second.alert["alert_id"])))


def test_acknowledging_does_not_silence_the_buzzer(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    lifecycle.acknowledge(admitted.alert["alert_id"], actor="operator-a")
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["buzzer"] == C.BUZZER_CRITICAL
    assert intent["colour"] == C.COLOUR_RED


# --------------------------------------------------------------------------- #
# green: complete, fresh, attributed, in-scope evidence
# --------------------------------------------------------------------------- #
def test_a_single_available_fact_is_not_green(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    one = support.health_facts(now=clock(), kinds=[C.REQUIRED_HEALTH_KINDS[0]])
    intent = lifecycle.indicator_intent(node_id="node-1", facts=one, farm_id="farm-a",
                                        plot_id="plot-1")
    assert intent["colour"] == C.COLOUR_UNKNOWN
    assert intent["reason"] == "INSUFFICIENT_EVIDENCE"
    assert set(intent["detail"]["health"]["missing"]) == set(C.REQUIRED_HEALTH_KINDS[1:])


def test_a_fresh_reading_observed_48_hours_ago_is_not_healthy(tmp_path):
    """Central's reproduction, verbatim: fresh-in-name, stale-in-fact."""
    clock = support.FakeClock()
    _, lifecycle, _ = build(tmp_path, clock=clock)
    stale = support.health_facts(now=clock(), observed=clock().replace(day=15))
    intent = lifecycle.indicator_intent(node_id="node-1", facts=stale, farm_id="farm-a",
                                        plot_id="plot-1")
    assert intent["detail"]["health"]["healthy"] is False
    assert intent["colour"] == C.COLOUR_UNKNOWN
    assert intent["detail"]["health"]["stale"], "the refusal must name the stale evidence"


def test_complete_fresh_attributed_in_scope_evidence_is_green(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    intent = lifecycle.indicator_intent(node_id="node-1",
                                        facts=support.health_facts(now=clock()),
                                        farm_id="farm-a", plot_id="plot-1")
    assert intent["colour"] == C.COLOUR_GREEN
    assert intent["reason"] == "CONDITIONS_HEALTHY_AND_FRESH"
    assert intent["detail"]["health"]["evidence_count"] == len(C.REQUIRED_HEALTH_KINDS)


def test_foreign_scope_future_timestamp_and_missing_producer_all_refuse_green(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    foreign = support.health_facts(now=clock(), farm="farm-z", plot="plot-9")
    assert lifecycle.indicator_intent(node_id="node-1", facts=foreign, farm_id="farm-a",
                                      plot_id="plot-1")["colour"] == C.COLOUR_UNKNOWN
    from datetime import timedelta
    future = support.health_facts(now=clock(), observed=clock() + timedelta(minutes=30))
    future_intent = lifecycle.indicator_intent(node_id="node-1", facts=future,
                                               farm_id="farm-a", plot_id="plot-1")
    assert future_intent["detail"]["health"]["future"]
    assert future_intent["colour"] == C.COLOUR_UNKNOWN
    unattributed = support.health_facts(now=clock(), producer="")
    unattributed_intent = lifecycle.indicator_intent(node_id="node-1", facts=unattributed,
                                                     farm_id="farm-a", plot_id="plot-1")
    assert unattributed_intent["detail"]["health"]["unattributed"]
    assert unattributed_intent["colour"] == C.COLOUR_UNKNOWN


def test_unknown_timestamp_fails_closed(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    facts = support.health_facts(now=clock())
    broken = [type(fact)(**{**fact.__dict__, "observed_at_utc": "not-a-time"}) for fact in facts]
    intent = lifecycle.indicator_intent(node_id="node-1", facts=broken, farm_id="farm-a",
                                        plot_id="plot-1")
    assert intent["colour"] == C.COLOUR_UNKNOWN
    assert intent["detail"]["health"]["stale"]


# --------------------------------------------------------------------------- #
# yellow: durable receipt, node scope, absolute window
# --------------------------------------------------------------------------- #
def test_yellow_requires_durable_receipt_readback_not_a_caller_projection(tmp_path, g03_capture):
    """Central's reproduction: a caller-shaped projection is not accepted at all."""
    world, evidence = g03_capture
    clock = support.FakeClock(parse_utc(evidence["receipt"]["receipt_at_utc"]))
    store, lifecycle, _ = build(tmp_path, clock=clock, g03_root=world["root"])
    with pytest.raises(TypeError):
        lifecycle.indicator_intent(node_id="node-1", facts=[], projection=evidence)  # noqa: E112
    without_capture = lifecycle.indicator_intent(node_id="node-1", facts=[], farm_id="farm-a",
                                                 plot_id="plot-1")
    assert without_capture["colour"] == C.COLOUR_UNKNOWN
    assert without_capture["detail"]["receipt"]["reason"] == "NO_CAPTURE_REFERENCED"


def test_yellow_in_the_nodes_own_scope_inside_the_absolute_window(tmp_path, g03_capture):
    world, evidence = g03_capture
    receipt_at = parse_utc(evidence["receipt"]["receipt_at_utc"])
    clock = support.FakeClock(receipt_at)
    _, lifecycle, _ = build(tmp_path, clock=clock, g03_root=world["root"])
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[],
                                        capture_id=world["capture_id"], farm_id="farm-a",
                                        plot_id="plot-1")
    assert intent["colour"] == C.COLOUR_YELLOW
    assert intent["detail"]["receipt_verified"] is True
    assert intent["detail"]["receipt"]["source"] == "g03-durable-store"
    assert intent["detail"]["receipt"]["bytes_sha256"]
    expires = parse_utc(intent["expires_utc"])
    assert (expires - receipt_at).total_seconds() == C.YELLOW_DURATION_SECONDS


def test_repeated_evaluation_does_not_extend_the_receipt_window(tmp_path, g03_capture):
    world, evidence = g03_capture
    receipt_at = parse_utc(evidence["receipt"]["receipt_at_utc"])
    clock = support.FakeClock(receipt_at)
    _, lifecycle, _ = build(tmp_path, clock=clock, g03_root=world["root"])
    first = lifecycle.indicator_intent(node_id="node-1", facts=[],
                                       capture_id=world["capture_id"], farm_id="farm-a",
                                       plot_id="plot-1")
    clock.advance(C.YELLOW_DURATION_SECONDS - 0.5)
    second = lifecycle.indicator_intent(node_id="node-1", facts=[],
                                        capture_id=world["capture_id"], farm_id="farm-a",
                                        plot_id="plot-1")
    assert second["colour"] == C.COLOUR_YELLOW
    assert second["expires_utc"] == first["expires_utc"], "the window is absolute, not renewed"
    clock.advance(1.0)
    third = lifecycle.indicator_intent(node_id="node-1", facts=[],
                                       capture_id=world["capture_id"], farm_id="farm-a",
                                       plot_id="plot-1")
    assert third["colour"] != C.COLOUR_YELLOW


def test_a_foreign_node_scope_gets_no_yellow(tmp_path, g03_capture):
    world, evidence = g03_capture
    clock = support.FakeClock(parse_utc(evidence["receipt"]["receipt_at_utc"]))
    _, lifecycle, _ = build(tmp_path, clock=clock, g03_root=world["root"])
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[],
                                        capture_id=world["capture_id"], farm_id="farm-z",
                                        plot_id="plot-9")
    assert intent["colour"] == C.COLOUR_UNKNOWN
    assert intent["detail"]["receipt"]["reason"] == C.RECEIPT_SCOPE_MISMATCH
    assert intent["detail"]["receipt_verified"] is False


def test_an_unknown_capture_and_an_unconfigured_g03_root_both_fail_closed(tmp_path, g03_capture):
    world, evidence = g03_capture
    clock = support.FakeClock(parse_utc(evidence["receipt"]["receipt_at_utc"]))
    _, lifecycle, _ = build(tmp_path, clock=clock, g03_root=world["root"])
    unknown = lifecycle.indicator_intent(node_id="node-1", facts=[], capture_id="capture:absent",
                                         farm_id="farm-a", plot_id="plot-1")
    assert unknown["colour"] == C.COLOUR_UNKNOWN
    assert unknown["detail"]["receipt"]["reason"] == C.RECEIPT_UNVERIFIED
    from services.g04.lifecycle import AlertLifecycle
    unconfigured = AlertLifecycle(lifecycle.store, allocation=support.allocation_scope(),
                                  clock=clock, authority=support.fixture_authority())
    intent = unconfigured.indicator_intent(node_id="node-1", facts=[],
                                           capture_id=world["capture_id"], farm_id="farm-a",
                                           plot_id="plot-1")
    assert intent["colour"] == C.COLOUR_UNKNOWN
    assert intent["detail"]["receipt"]["reason"] == C.EVIDENCE_NOT_DURABLE


def test_inference_completion_is_not_yellow(tmp_path, g03_capture):
    world, evidence = g03_capture
    clock = support.FakeClock(parse_utc(evidence["receipt"]["receipt_at_utc"]))
    store, lifecycle, _ = build(tmp_path, clock=clock, g03_root=world["root"])
    # drive G03's own worker so the job leaves the "receipt only" stage
    world["lifecycle"].worker_pass(worker_id="g03-worker-1")
    moved = g03_capture_evidence(world["root"], world["capture_id"])
    assert moved["stage"] != "INFERENCE_PENDING"
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[],
                                        capture_id=world["capture_id"], farm_id="farm-a",
                                        plot_id="plot-1")
    assert intent["colour"] != C.COLOUR_YELLOW
    assert intent["detail"]["inference_started"] is True


def test_the_intent_never_mutates_the_alert_it_reports_on(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    before = store.alert(admitted.alert["alert_id"])
    lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert store.alert(admitted.alert["alert_id"]) == before
    assert store.audit_chain()["intact"] is True


def test_an_intent_needs_a_node_and_a_tenant_scope_still_binds_it(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="", facts=[])
    assert refused.value.code == C.SCOPE_UNAVAILABLE
    lifecycle.admit(support.fact(farm="farm-z", plot="plot-7", observed=clock()))
    scoped = lifecycle.indicator_intent(node_id="node-1", facts=[], farm_id="farm-a",
                                        plot_id="plot-1")
    assert scoped["colour"] == C.COLOUR_UNKNOWN
    wider = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert wider["colour"] == C.COLOUR_RED, "without a node scope the tenant still binds it"
