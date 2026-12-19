"""CP01: durable incident/alert lifecycle -- identity, scope, dedup, suppression, ack, resolution.

Each test names the property it defends. Where a control is about a *refusal*, it asserts the
reason code rather than "an exception", because the reason is part of the contract.
"""
from __future__ import annotations

import sqlite3

import pytest

from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.lifecycle import AlertLifecycle
from services.g04.store import G04Store
from tests.g04 import _support as support


def build(tmp_path, *, with_recipient: bool = True, clock=None, name: str = "g04"):
    clock = clock or support.FakeClock()
    store = G04Store(str(tmp_path / name), clock=clock)
    store.install()
    lifecycle = AlertLifecycle(store, allocation=support.allocation_scope(), clock=clock)
    if with_recipient:
        lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                     farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    return store, lifecycle, clock


def test_admission_creates_alert_incident_and_outbox_intent_in_one_transaction(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    assert admitted.alert["state"] == C.STATE_ACTIVE
    assert admitted.alert["severity"] == C.SEVERITY_S1
    assert admitted.notifications, "an admitted alert with an eligible recipient owes a delivery"
    reconciliation = store.reconcile(moment=clock())
    assert reconciliation["orphan_notifications"] == 0
    assert reconciliation["orphan_incidents"] == 0
    assert reconciliation["audit"]["intact"] is True
    assert len(store.incidents()) == 1
    assert [n["alert_id"] for n in store.notifications()] == [admitted.alert["alert_id"]]


def test_a_failure_mid_transaction_leaves_no_alert_and_no_notification(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    with pytest.raises(Exception):
        # the second notification row is missing a required field: the INSERT raises inside the
        # transaction, so the alert must not survive
        store.admit_alert(
            alert={"alert_id": "alr-broken", "incident_id": "inc-broken", "dedup_key": "dk-b",
                   "fingerprint": "fp", "source_family": "f01.sensor-gateway",
                   "source_record_id": "rec", "source_event_id": "evt", "source_state": "S",
                   "fact_kind": "tank_low", "severity": C.SEVERITY_S1, "state": C.STATE_ACTIVE,
                   "tenant_id": "tenant-a", "farm_id": "farm-a", "plot_id": "plot-1",
                   "crop_id": "crop", "device_id": "device", "first_seen_utc": "2026-12-17T09:00:00Z",
                   "last_seen_utc": "2026-12-17T09:00:00Z"},
            incident={"incident_id": "inc-broken", "alert_id": "alr-broken", "dedup_key": "dk-b",
                      "opened_utc": "2026-12-17T09:00:00Z"},
            notifications=[{"notification_id": "ntf-x"}], actor="test")
    assert store.alert("alr-broken") is None
    assert store.alert_by_dedup("dk-b") is None
    assert store.reconcile(moment=clock())["counts"]["g04_alert"] == 0
    assert store.reconcile(moment=clock())["counts"]["g04_incident"] == 0


def test_the_same_event_replayed_is_one_alert_and_the_replay_is_recorded(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    first = lifecycle.admit(support.fact(observed=clock()))
    replay = lifecycle.admit(support.fact(observed=clock()))
    assert replay.duplicate is True
    assert replay.alert["alert_id"] == first.alert["alert_id"]
    assert replay.alert["occurrences"] == 2
    assert len(store.alerts()) == 1
    # a replay must not mint a second recipient notification
    assert len(store.notifications()) == 1


def test_a_conflicting_replay_with_a_different_state_is_still_the_same_event(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    first = lifecycle.admit(support.fact(state="FAULT_PRESENT", observed=clock()))
    conflicting = lifecycle.admit(support.fact(state="RECOVERED_PENDING", observed=clock()))
    assert conflicting.alert["alert_id"] == first.alert["alert_id"]
    assert conflicting.alert["fingerprint"] != first.alert["fingerprint"]
    assert len(store.alerts()) == 1


def test_distinct_producer_events_are_distinct_alerts(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    lifecycle.admit(support.fact(event_id="evt-1", observed=clock()))
    lifecycle.admit(support.fact(event_id="evt-2", observed=clock()))
    assert len(store.alerts()) == 2


def test_an_acknowledgement_does_not_resolve_and_the_incident_stays_open(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    acknowledged = lifecycle.acknowledge(admitted.alert["alert_id"], actor="operator-a")
    assert acknowledged["state"] == C.STATE_ACKNOWLEDGED
    assert acknowledged["acked_by"] == "operator-a"
    assert acknowledged["resolved_utc"] is None
    incident = store.incidents()[0]
    assert incident["state"] == C.STATE_ACTIVE and incident["closed_utc"] is None
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(admitted.alert["alert_id"], actor="operator-a", evidence=[])
    assert refused.value.code == C.RESOLUTION_EVIDENCE_REQUIRED


def test_resolution_requires_producer_emitted_recovery_evidence(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    # an operator statement shaped like a fact is not producer evidence
    forged = support.fact(kind=C.RECOVERY_KIND, event_id="evt-r", observed=clock(),
                          producer="")
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(admitted.alert["alert_id"], actor="operator-a", evidence=[forged])
    assert refused.value.code == C.RESOLUTION_EVIDENCE_REQUIRED
    # the same shape, carrying its producer, resolves the incident and closes it durably
    recovery = support.fact(kind=C.RECOVERY_KIND, event_id="evt-r", observed=clock(),
                            producer="g02-durable-scheduler")
    resolved = lifecycle.resolve(admitted.alert["alert_id"], actor="operator-a",
                                 evidence=[recovery])
    assert resolved["state"] == C.STATE_RESOLVED
    assert resolved["resolved_by"] == "operator-a"
    assert resolved["resolution_evidence_id"].startswith("ev-")
    incident = store.incidents()[0]
    assert incident["state"] == C.STATE_RESOLVED
    assert len(incident["resolution_evidence_sha256"]) == 64


def test_recovery_evidence_must_match_the_alert_scope(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    other_scope = lifecycle.admit(support.fact(farm="farm-b", plot="plot-9", event_id="evt-b",
                                               observed=clock()))
    recovery = support.fact(kind=C.RECOVERY_KIND, event_id="evt-r", farm="farm-a",
                            plot="plot-1", observed=clock(), producer="g02-durable-scheduler")
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(other_scope.alert["alert_id"], actor="operator-a", evidence=[recovery])
    assert refused.value.code == C.RESOLUTION_EVIDENCE_REQUIRED


def test_mute_is_independent_of_resolution_and_of_the_alert_state(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    muted = lifecycle.mute(admitted.alert["alert_id"], actor="operator-a", seconds=30)
    assert muted["state"] == C.STATE_ACTIVE
    assert muted["muted_until_utc"] is not None
    assert muted["resolved_utc"] is None
    resolved = lifecycle.resolve(
        admitted.alert["alert_id"], actor="operator-a",
        evidence=[support.fact(kind=C.RECOVERY_KIND, event_id="evt-r", observed=clock(),
                               producer="g02-durable-scheduler")])
    assert resolved["muted_until_utc"] is None
    assert store.audit_chain()["intact"] is True


def test_stale_unavailable_and_unknown_facts_are_refused_by_reason(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    old = clock()
    clock.advance(C.FACT_FRESHNESS_S + 1)
    with pytest.raises(G04Refused) as stale:
        lifecycle.admit(support.fact(observed=old))
    assert stale.value.code == C.FACT_STALE_REFUSED
    with pytest.raises(G04Refused) as unavailable:
        lifecycle.admit(support.fact(observed=clock(), availability=C.FACT_UNAVAILABLE))
    assert unavailable.value.code == C.FACT_UNAVAILABLE_REFUSED
    with pytest.raises(G04Refused) as unknown:
        lifecycle.admit(support.fact(kind="crop_diagnosis", observed=clock()))
    assert unknown.value.code == C.UNKNOWN_FACT_KIND
    assert store.alerts() == []


def test_a_fact_without_a_farm_is_refused_rather_than_defaulted(tmp_path):
    _, lifecycle, clock = build(tmp_path)
    with pytest.raises(G04Refused) as refused:
        lifecycle.admit(support.fact(farm="", observed=clock()))
    assert refused.value.code == C.SCOPE_UNAVAILABLE


def test_recipients_are_scoped_and_cross_scope_delivery_is_not_enqueued(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    lifecycle.register_recipient(recipient_id="rcp-b", principal_id="operator-b",
                                 farm_id="farm-b", plot_id="plot-9", actor="owner-b")
    lifecycle.admit(support.fact(farm="farm-a", plot="plot-1", observed=clock()))
    recipients = {notification["recipient_id"] for notification in store.notifications()}
    assert recipients == {"rcp-a"}
    lifecycle.admit(support.fact(farm="farm-b", plot="plot-9", event_id="evt-b",
                                 observed=clock()))
    recipients = {notification["recipient_id"]: notification["farm_id"]
                  for notification in store.notifications()}
    assert recipients["rcp-b"] == "farm-b"


def test_a_revoked_recipient_receives_nothing_new(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    lifecycle.revoke_recipient(recipient_id="rcp-a", actor="owner-a")
    lifecycle.admit(support.fact(observed=clock()))
    assert store.notifications() == []
    with pytest.raises(G04Refused) as refused:
        lifecycle.revoke_recipient(recipient_id="rcp-missing", actor="owner-a")
    assert refused.value.code == C.RECIPIENT_NOT_REGISTERED


def test_a_storm_is_suppressed_without_losing_the_first_cause(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = [lifecycle.admit(support.fact(event_id=f"evt-{index}", observed=clock()))
                for index in range(C.STORM_LIMIT + 3)]
    assert len(store.alerts()) == C.STORM_LIMIT + 3        # nothing invented, nothing dropped
    suppressed = [admission for admission in admitted if admission.suppressed]
    assert suppressed, "past the storm limit further admissions must be marked suppressed"
    assert all(not admission.notifications for admission in suppressed)
    assert len(store.notifications()) == C.STORM_LIMIT
    assert store.audit_chain()["intact"] is True


def test_state_survives_a_restart_and_the_audit_chain_still_verifies(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    chain_before = store.audit_chain()
    reopened = G04Store(str(tmp_path / "g04"), clock=clock)
    assert reopened.alert(admitted.alert["alert_id"])["state"] == C.STATE_ACTIVE
    assert reopened.audit_chain() == chain_before
    assert reopened.audit_chain()["entries"] >= 2


def test_a_tampered_audit_row_breaks_the_chain_detectably(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    lifecycle.admit(support.fact(observed=clock()))
    connection = sqlite3.connect(store.db_path)
    try:
        connection.execute("UPDATE g04_audit SET actor='someone-else' WHERE seq=1")
        connection.commit()
    finally:
        connection.close()
    chain = store.audit_chain()
    assert chain["intact"] is False
    assert chain["broken_sequences"]


def test_open_alerts_and_audit_are_readable_after_concurrent_writers(tmp_path):
    """Two lifecycles on one store: serialised by BEGIN IMMEDIATE, not by luck."""
    import threading

    clock = support.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = AlertLifecycle(store, allocation=support.allocation_scope(), clock=clock)
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    errors: list[Exception] = []

    def worker(index: int) -> None:
        own_store = G04Store(str(tmp_path / "g04"), clock=clock)
        own = AlertLifecycle(own_store, allocation=support.allocation_scope(), clock=clock)
        try:
            for event in range(4):
                own.admit(support.fact(event_id=f"evt-{index}-{event}", observed=clock()))
        except Exception as exc:                       # noqa: BLE001 - reported, not swallowed
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert len(store.alerts()) == 12
    assert store.audit_chain()["intact"] is True
    assert store.reconcile(moment=clock())["orphan_notifications"] == 0
