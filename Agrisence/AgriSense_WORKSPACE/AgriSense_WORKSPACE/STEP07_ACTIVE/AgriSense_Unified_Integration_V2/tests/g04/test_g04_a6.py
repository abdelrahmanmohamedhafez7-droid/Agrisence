"""CP05 (R1): the A6 accounting control -- one shared ledger, a declared population, a real verdict.

The campaign now runs under a *real* G01 authority with a real actor, and resolves its incident on
durable producer evidence. The control is tested both ways: it must reconcile at the pinned
population, and a deliberately wrong declaration must fail.
"""
from __future__ import annotations

import pytest

from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener, qualify_campaign
from services.g04 import constants as C
from services.g04.a6 import (G04_CAMPAIGN_OPENS, G04_DELEGATED_PLAN, G04_STORE_PLAN,
                             MemoryDispatcher, run_g04_campaign)


def real_principal(root):
    """A real G01 authority, a real owner actor, and a real operator recipient."""
    from services.g01.identity import VerifiedActor
    from tests.g04 import _support as support

    authority, grant = support.real_authority(root)
    actor = VerifiedActor(user_id=grant["subject"], session_id=grant["session"], domain="human")
    operator = support.add_operator(grant, farm="farm-a", plot="plot-1",
                                    username="g04-operator-1")
    recipient = {"recipient_id": "rcp-operator-1", "principal_id": operator["subject"],
                 "farm": "farm-a", "plot": "plot-1", "session": operator["session"]}
    return authority, actor, recipient


@pytest.fixture(scope="module")
def campaign(tmp_path_factory):
    from tests.g04 import _support as support

    root = tmp_path_factory.mktemp("a6")
    clock = support.FakeClock()
    g02 = support.provision_g02(root / "g02", moment=clock())
    g03 = support.provision_g03(root / "g03world")
    authority, actor, recipient = real_principal(root / "auth")
    return run_g04_campaign(g04_root=str(root / "g04"), g02_root=g02["root"],
                            g03_root=g03["root"], capture_id=g03["capture_id"],
                            allocation=support.allocation_scope(), authority=authority,
                            actor=actor, recipient=recipient, clock=clock)


def test_the_campaign_reconciles_the_declared_population(campaign):
    assert campaign["verdict_ok"] is True, campaign["verdict_errors"]
    assert campaign["verdict_errors"] == []
    assert campaign["campaign_opens_observed"] == G04_CAMPAIGN_OPENS
    assert campaign["verdict_facts"]["roots"] == G04_CAMPAIGN_OPENS
    assert campaign["verdict_facts"]["attestations"] == campaign["campaign_opens_observed"]
    assert campaign["verdict_facts"]["failures"] == 0
    assert campaign["stage_failures"] == []
    assert campaign["anchor_issuer"]


def test_no_operation_is_undeclared_and_both_classes_are_populated(campaign):
    assert campaign["undeclared_observed"] == []
    assert set(campaign["observed_by_operation"]) == set(G04_STORE_PLAN) | set(G04_DELEGATED_PLAN)
    assert campaign["reconciled_class_observed"][C.OP_G04_STATE_WRITE] > 0
    assert campaign["reconciled_class_observed"][C.OP_G04_STATE_READ] > 0
    assert campaign["delegated_class_observed"][C.OP_G02_HANDOFF_READ] >= 1
    assert campaign["delegated_class_observed"]["g03-state-read"] >= 1


def test_the_campaign_exercised_the_behaviour_it_reports(campaign):
    assert campaign["stages"] == [
        "install", "admit-local-fault", "register-recipient", "admit-duplicate", "admit-g02",
        "project-g03", "acknowledge", "resolve-on-durable-recovery", "mute", "assign-node",
        "indicator-intent", "drain-outbox", "summary"]
    assert campaign["admission"]["state"] == C.STATE_ACTIVE
    assert campaign["duplicate_admission"]["duplicate"] is True
    assert campaign["acknowledged_state"] == C.STATE_ACKNOWLEDGED
    assert campaign["resolved_state"] == C.STATE_RESOLVED
    assert campaign["resolved_evidence_id"].startswith("ev-")
    assert campaign["g03_projection_stage"] == "INFERENCE_PENDING"
    assert campaign["g03_yellow_eligible"] is True
    assert campaign["indicator"]["receipt_verified"] is True
    assert campaign["indicator"]["receipt_source"] == "g03-durable-store"
    assert campaign["delivery"]["claimed"] == 2
    assert set(campaign["delivery"]["results"]) == {"DELIVERED"}
    assert campaign["delivery"]["refused"] == []
    assert campaign["summary"]["audit_intact"] is True
    assert campaign["summary"]["orphan_notifications"] == 0
    assert campaign["summary"]["orphan_incidents"] == 0
    assert campaign["summary"]["resolved_without_evidence"] == 0
    assert campaign["authority_mode"] == "operator-authority"
    assert campaign["summary"]["authority_mode"] == "operator-authority"
    assert campaign["status"] == "HOST_TESTED"


def test_the_population_is_pinned_so_a_control_flow_drift_fails():
    from services.g04 import a6

    # GC-G06-S01 CP02: 53 -> 56, because admission now re-derives each fact's origin (one extra
    # G02 handoff read, one extra G03 durable capture read) instead of believing a producer label,
    # and the absolute claim-expiry settlement opens the state database once per worker pass.
    # GC-G06-S01 R1: 56 -> 59, because the campaign declares the node's authoritative assignment
    # (write + readback) and the indicator reads that assignment rather than a caller's scope.
    # UX-CP04-A: 59 -> 61, because capture evidence reads the capture's own crop binding and the
    # alert lifecycle resolves the scope's crop from G01's crop sessions (F-02: no tomato default).
    assert a6.G04_CAMPAIGN_OPENS == 61


def test_a_wrong_declaration_fails_the_same_reconciler(tmp_path):
    """The negative control: the verdict is not vacuous."""
    from services.g04.facts import AllocationScope, ProducerFact, iso
    from services.g04.lifecycle import AlertLifecycle
    from services.g04.store import G04Store
    from tests.g04 import _support as support

    ledger = ManagedSqliteOpener(campaign_id="g04-negative-control")
    expected = ledger.declare_expected(
        operation_ids=set(G04_STORE_PLAN) | set(G04_DELEGATED_PLAN),
        root_count=G04_CAMPAIGN_OPENS - 1, child_count=0)
    clock = support.FakeClock()
    store = G04Store(str(tmp_path / "g04"), opener=ledger, clock=clock)
    store.install()
    lifecycle = AlertLifecycle(store, allocation=AllocationScope("tenant-a", "crop-tomato",
                                                                "device-1"), clock=clock,
                               authority=support.fixture_authority())
    lifecycle.admit(ProducerFact(kind="tank_low", farm="farm-a", plot="plot-1",
                                 source_family="f01.sensor-gateway", source_record_id="rec",
                                 source_event_id="evt", source_state="TANK_LOW_PRESENT",
                                 observed_at_utc=iso(clock()),
                                 provenance={"producer": "f01-sensor-gateway"}))
    verdict = qualify_campaign(ledger, expected=expected)
    assert verdict.ok is False
    assert any(error["kind"] == "population_conservation" for error in verdict.errors)


def test_the_dispatcher_double_is_explicit_about_its_outcome():
    assert MemoryDispatcher().send({"notification_id": "n1"})["outcome"] == C.PROVIDER_DELIVERED
    error = MemoryDispatcher(C.PROVIDER_ERROR, error="503").send({"notification_id": "n1"})
    assert error["outcome"] == C.PROVIDER_ERROR and error["detail"]["error"] == "503"
    unavailable = MemoryDispatcher(C.PROVIDER_UNAVAILABLE).send({"notification_id": "n1"})
    assert unavailable["outcome"] == C.PROVIDER_UNAVAILABLE
