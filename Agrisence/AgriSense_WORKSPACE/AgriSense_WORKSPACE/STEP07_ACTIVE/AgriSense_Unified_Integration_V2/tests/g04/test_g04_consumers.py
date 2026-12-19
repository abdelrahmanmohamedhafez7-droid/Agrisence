"""CP02: fault-producer integration -- G02 handoffs and G03 projection, consumed not re-derived.

The producers are real: G02's durable audit rows are written by G02's own accepted `handoff.emit`,
and G03's projection is read through G03's own accepted `ConsumerProjection`. G04 asserts on what
those produce; where a control needs a state the fixtures cannot reach cheaply (a terminal
inference failure), it says so and constructs the projection explicitly.
"""
from __future__ import annotations

import pytest

from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.facts import (g02_facts, g02_handoff_events, g03_capture_evidence, g03_facts,
                                verified_receipt)
from services.g04.lifecycle import AlertLifecycle
from services.g04.store import G04Store
from tests.g04 import _support as support


def build(tmp_path, *, g02_root=None, g03_root=None, clock=None):
    clock = clock or support.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = support.lifecycle(store, clock=clock, g02_root=g02_root, g03_root=g03_root)
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    return store, lifecycle, clock


def test_g02_handoffs_are_read_only_from_the_accepted_store(tmp_path):
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener

    g02 = support.provision_g02(tmp_path / "g02", moment=support.FakeClock()())
    read = g02_handoff_events(g02["root"],
                              opener=ManagedSqliteOpener(campaign_id="g04-consumer-read"))
    assert read["available"] is True
    assert read["handoff_versions"] == ["g02-p7-handoff/1"]
    kinds = {event["kind"] for event in read["events"]}
    assert kinds == {"terminal_failure", "outcome_uncertain", "recovery"}
    # and reading them did not write anything: the store's own audit is unchanged
    assert len(g02["store"].audit()) == 3


def test_terminal_and_uncertain_dispositions_become_alerts_and_recovery_does_not(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    result = lifecycle.admit_g02(g02["root"])
    assert result["available"] is True
    kinds = sorted(admission["alert_id"] for admission in result["admitted"])
    assert len(kinds) == 2
    assert [item["reason"] for item in result["skipped"]] == ["recovery_evidence"]
    severities = {alert["fact_kind"]: alert["severity"] for alert in store.alerts()}
    assert severities == {"g02_terminal_failure": C.SEVERITY_S1,
                          "g02_outcome_uncertain": C.SEVERITY_S1}


def test_recovery_closes_the_alert_it_recovers_through_durable_readback(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    lifecycle.admit_g02(g02["root"])
    alert = next(alert for alert in store.alerts()
                 if alert["fact_kind"] == "g02_terminal_failure")
    resolved = lifecycle.resolve(alert["alert_id"], actor="operator-a")
    assert resolved["state"] == C.STATE_RESOLVED
    incident = next(item for item in store.incidents()
                    if item["alert_id"] == alert["alert_id"])
    assert incident["state"] == C.STATE_RESOLVED
    assert len(incident["resolution_evidence_sha256"]) == 64


def test_consuming_the_same_handoffs_twice_is_idempotent(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    first = lifecycle.admit_g02(g02["root"])
    second = lifecycle.admit_g02(g02["root"])
    assert len(first["admitted"]) == 2
    assert len(second["admitted"]) == 2
    assert all(admission["duplicate"] for admission in second["admitted"])
    assert len(store.alerts()) == 2
    assert len(store.notifications()) == 2


def test_a_missing_g02_store_is_unavailable_and_invents_no_alert(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    result = lifecycle.admit_g02(str(tmp_path / "absent"))
    assert result["available"] is False
    assert result["reason"] == "SCHEDULER_STORE_ABSENT"
    assert result["availability"] == C.FACT_UNAVAILABLE
    assert result["admitted"] == []
    assert store.alerts() == []


def test_g02_events_from_another_scope_are_admitted_into_their_own_scope_only(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    lifecycle.admit_g02(g02["root"])
    recipients = {n["recipient_id"] for n in store.notifications()}
    assert recipients == {"rcp-a"}
    other = support.provision_g02(tmp_path / "g02-other", moment=clock(), recovery=False)
    import sqlite3

    connection = sqlite3.connect(other["root"] + "/g02_scheduler.sqlite3")
    try:
        connection.execute(
            "UPDATE g02_audit SET detail_json = replace(detail_json, '\"farm\": \"farm-a\"',"
            " '\"farm\": \"farm-z\"')")
        connection.commit()
    finally:
        connection.close()
    lifecycle.admit_g02(other["root"])
    cross = [alert for alert in store.alerts() if alert["farm_id"] == "farm-z"]
    assert cross, "the fact belongs to farm-z and must be admitted there"
    assert all(notification["farm_id"] == "farm-z"
               for notification in store.notifications()
               if notification["alert_id"] == cross[0]["alert_id"])


def test_g03_pending_inference_is_not_degradation(tmp_path):
    world = support.provision_g03(tmp_path / "g03root")
    clock = support.FakeClock()
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    store, lifecycle, clock = build(tmp_path, g03_root=world["root"], clock=clock)
    result = lifecycle.admit_g03(evidence, capture_id=world["capture_id"])
    assert result["admitted"] == []
    assert store.alerts() == []
    assert g03_facts(evidence, allocation=support.allocation_scope()) == []
    assert evidence["stage"] == "INFERENCE_PENDING"
    assert verified_receipt(evidence)["authority"] == "g03-durable-store"
    assert evidence["projection_module_imported"] is False


def test_g03_an_unknown_capture_yields_nothing_and_no_exception(tmp_path):
    world = support.provision_g03(tmp_path / "g03root")
    evidence = g03_capture_evidence(world["root"], "capture:absent")
    assert evidence["stage"] == "NO_ADMITTED_CAPTURE"
    assert g03_facts(evidence, allocation=support.allocation_scope()) == []
    with pytest.raises(G04Refused) as refused:
        verified_receipt(evidence)
    assert refused.value.code == C.RECEIPT_UNVERIFIED


def test_inference_degradation_is_admitted_from_a_failed_stage(tmp_path):
    """SYNTHETIC stage: a real terminal failure needs a model run; the mapping is the object."""
    world = support.provision_g03(tmp_path / "g03root")
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    degraded = dict(evidence)
    degraded["stage"] = "TERMINAL_FAILURE"
    degraded["job_state"] = "TERMINAL_FAILURE"
    store, lifecycle, clock = build(tmp_path, g03_root=world["root"])
    facts = g03_facts(degraded, allocation=support.allocation_scope(), moment=clock())
    assert [fact.kind for fact in facts] == ["inference_degraded"]
    assert facts[0].provenance["degraded_reason"] == "INFERENCE_TERMINAL_FAILURE"
    admitted = lifecycle.admit(facts[0], actor="g03-camera-lifecycle")
    assert admitted.alert["severity"] == C.SEVERITY_S2
    assert admitted.alert["fact_kind"] == "inference_degraded"
    assert admitted.alert["farm_id"] == "farm-a"


def test_the_stage_crosswalk_agrees_with_g03s_own_projection(tmp_path):
    """The crosswalk is only a *reading* of G03's labels if G03 agrees with it."""
    from services.g03.projection import ConsumerProjection
    from services.g03.store import G03Store

    world = support.provision_g03(tmp_path / "g03root")
    store = G03Store(world["root"], environment="broker")
    g03_view = ConsumerProjection(store).project(world["capture_id"])
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    assert evidence["stage"] == g03_view["stage"]
    assert evidence["receipt"]["bytes_sha256"] == g03_view["receipt"]["bytes_sha256"]
    assert evidence["receipt"]["receipt_at_utc"] == g03_view["receipt"]["receipt_at_utc"]
    world["lifecycle"].worker_pass(worker_id="g03-worker-1")
    moved = g03_capture_evidence(world["root"], world["capture_id"])
    moved_view = ConsumerProjection(store).project(world["capture_id"])
    assert moved["stage"] == moved_view["stage"]
    assert moved["stage"] != evidence["stage"]


def test_a_g03_fact_carrying_no_scope_is_refused(tmp_path):
    world = support.provision_g03(tmp_path / "g03root")
    from services.g04.facts import ProducerFact, iso

    fact = ProducerFact(kind="inference_degraded", farm="", plot="", source_family="g03.capture",
                        source_record_id=world["capture_id"],
                        source_event_id="x", source_state="TERMINAL_FAILURE",
                        observed_at_utc=iso(support.FakeClock()()),
                        provenance={"producer": "g03-camera-lifecycle"})
    store, lifecycle, clock = build(tmp_path, g03_root=world["root"])
    with pytest.raises(G04Refused) as refused:
        lifecycle.admit(fact)
    assert refused.value.code == C.SCOPE_UNAVAILABLE
