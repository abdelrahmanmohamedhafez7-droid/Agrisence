"""CP03 (R1): the notification outbox -- durable intent, fenced claims, retry, terminal failure.

R1.3 added claim identity: a claim is now `(lease_token, lease_epoch, deadline)`, so a completion
from an earlier claim is refused even when the same worker identifier comes back for it. The
negative invariant still leads: **no code path marks a notification delivered without a provider
outcome that says `delivered`.**
"""
from __future__ import annotations

import sqlite3

import pytest

from services.g04 import constants as C
from services.g04.a6 import MemoryDispatcher
from services.g04.errors import G04Refused
from services.g04.store import G04Store
from tests.g04 import _support as support


def build(tmp_path, *, recipients: int = 1):
    clock = support.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = support.lifecycle(store, clock=clock)
    for index in range(recipients):
        lifecycle.register_recipient(recipient_id=f"rcp-{index}",
                                     principal_id=f"operator-{index}", farm_id="farm-a",
                                     plot_id="plot-1", actor="owner-a")
    admitted = lifecycle.admit(support.fact(observed=clock()))
    return store, lifecycle, clock, admitted


def claim_one(store, clock, worker: str = "worker-1") -> dict:
    claimed = store.claim_due(moment=clock(), worker_id=worker, lease_s=C.DELIVERY_LEASE_S)
    assert len(claimed) == 1, claimed
    return claimed[0]


def finish(store, claim: dict, outcome: str, clock, *, worker: str = "worker-1", **extra):
    return store.record_attempt(notification_id=claim["notification_id"], worker_id=worker,
                                outcome=outcome, moment=clock(),
                                lease_token=claim["lease_token"],
                                lease_epoch=claim["lease_epoch"], **extra)


def test_each_eligible_recipient_gets_exactly_one_intent(tmp_path):
    store, _, _, admitted = build(tmp_path, recipients=3)
    notifications = store.notifications()
    assert len(notifications) == 3
    assert len({n["recipient_id"] for n in notifications}) == 3
    assert all(n["alert_id"] == admitted.alert["alert_id"] for n in notifications)
    assert {n["state"] for n in notifications} == {C.DELIVERY_PENDING}


def test_two_workers_claim_disjoint_sets_and_never_the_same_intent(tmp_path):
    store, lifecycle, clock, _ = build(tmp_path, recipients=4)
    first = store.claim_due(moment=clock(), worker_id="worker-1", lease_s=30, limit=2)
    second = store.claim_due(moment=clock(), worker_id="worker-2", lease_s=30, limit=4)
    assert len(first) == 2 and len(second) == 2
    assert not {n["notification_id"] for n in first} & {n["notification_id"] for n in second}
    assert {n["state"] for n in first + second} == {C.DELIVERY_LEASED}
    assert store.claim_due(moment=clock(), worker_id="worker-3", lease_s=30) == []
    assert len({n["lease_token"] for n in first + second}) == 4


def test_a_delivery_outcome_can_only_come_from_the_lease_holder(tmp_path):
    store, _, clock, _ = build(tmp_path)
    claim = claim_one(store, clock)
    with pytest.raises(G04Refused) as refused:
        store.record_attempt(notification_id=claim["notification_id"], worker_id="worker-2",
                             outcome=C.PROVIDER_DELIVERED, moment=clock(),
                             lease_token=claim["lease_token"],
                             lease_epoch=claim["lease_epoch"])
    assert refused.value.code == C.DELIVERY_NOT_LEASED


def test_delivery_requires_the_provider_to_say_delivered(tmp_path):
    store, _, clock, _ = build(tmp_path)
    claim = claim_one(store, clock)
    accepted = finish(store, claim, C.PROVIDER_ACCEPTED, clock)
    assert accepted["state"] != C.DELIVERY_DELIVERED
    assert accepted["last_outcome"] == C.PROVIDER_ACCEPTED
    assert accepted["state"] == C.DELIVERY_RETRY_WAIT


def test_a_provider_error_backs_off_and_is_not_claimable_before_its_time(tmp_path):
    store, _, clock, _ = build(tmp_path)
    claim = claim_one(store, clock)
    failed = finish(store, claim, C.PROVIDER_ERROR, clock, detail={"error": "synthetic 503"})
    assert failed["attempt_count"] == 1
    assert failed["state"] == C.DELIVERY_RETRY_WAIT
    assert store.claim_due(moment=clock(), worker_id="worker-1", lease_s=30) == []
    clock.advance(C.RETRY_BACKOFF_SECONDS[0])
    assert len(store.claim_due(moment=clock(), worker_id="worker-1", lease_s=30)) == 1


def test_exhausted_attempts_are_terminal_and_named(tmp_path):
    store, _, clock, _ = build(tmp_path)
    notification_id = store.notifications()[0]["notification_id"]
    for attempt in range(C.MAX_ATTEMPTS):
        claim = claim_one(store, clock)
        assert claim["notification_id"] == notification_id
        finish(store, claim, C.PROVIDER_ERROR, clock, detail={"error": "synthetic 503"})
        clock.advance(60)
    final = store.notification(notification_id)
    assert final["state"] == C.DELIVERY_TERMINAL_FAILED
    assert final["terminal_reason"] == "ATTEMPTS_EXHAUSTED"
    assert store.claim_due(moment=clock(), worker_id="worker-1", lease_s=30) == []
    with pytest.raises(G04Refused):
        store.record_attempt(notification_id=notification_id, worker_id="worker-1",
                             outcome=C.PROVIDER_DELIVERED, moment=clock(),
                             lease_token=final["lease_token"],
                             lease_epoch=final["lease_epoch"])


def test_a_provider_that_is_unavailable_is_reported_as_unavailable_not_failed(tmp_path):
    store, _, clock, _ = build(tmp_path)
    for attempt in range(C.MAX_ATTEMPTS):
        claim = claim_one(store, clock)
        finish(store, claim, C.PROVIDER_UNAVAILABLE, clock, detail={"error": "fcm not configured"})
        clock.advance(60)
    final = store.notifications()[0]
    assert final["state"] == C.DELIVERY_TERMINAL_FAILED
    assert final["terminal_reason"] == "PROVIDER_UNAVAILABLE"
    assert final["last_outcome"] == C.PROVIDER_UNAVAILABLE


def test_no_dispatcher_means_provider_unavailable_and_the_intent_is_not_abandoned(tmp_path):
    store, lifecycle, clock, _ = build(tmp_path)
    result = lifecycle.worker_pass(worker_id="worker-1")
    assert result["claimed"] == 1
    notification = store.notifications()[0]
    assert notification["last_outcome"] == C.PROVIDER_UNAVAILABLE
    assert notification["state"] == C.DELIVERY_UNAVAILABLE
    assert notification["attempt_count"] == 1
    assert notification["lease_owner"] is None
    assert notification["lease_token"] is None


def test_a_dispatcher_that_raises_is_a_provider_error_not_a_lost_intent(tmp_path):
    store, lifecycle, clock, _ = build(tmp_path)

    class Exploding:
        def send(self, notification):
            raise RuntimeError("socket exploded")

    lifecycle.worker_pass(worker_id="worker-1", dispatcher=Exploding())
    notification = store.notifications()[0]
    assert notification["last_outcome"] == C.PROVIDER_ERROR
    assert "socket exploded" in notification["last_error"]


def test_delivery_is_recorded_once_per_attempt_with_the_provider_reference(tmp_path):
    store, lifecycle, clock, _ = build(tmp_path)
    dispatcher = MemoryDispatcher()
    lifecycle.worker_pass(worker_id="worker-1", dispatcher=dispatcher)
    notification = store.notifications()[0]
    assert notification["state"] == C.DELIVERY_DELIVERED
    assert notification["next_attempt_utc"] is None
    connection = sqlite3.connect(store.db_path)
    try:
        rows = connection.execute(
            "SELECT attempt_no, outcome, provider_ref FROM g04_delivery_attempt"
            " WHERE notification_id=?", (notification["notification_id"],)).fetchall()
    finally:
        connection.close()
    assert len(rows) == 1
    assert rows[0][0] == 1 and rows[0][1] == C.PROVIDER_DELIVERED
    assert rows[0][2].startswith("memory:")


def test_an_expired_lease_returns_the_intent_to_the_queue(tmp_path):
    store, lifecycle, clock, _ = build(tmp_path)
    store.claim_due(moment=clock(), worker_id="crashed-worker", lease_s=C.DELIVERY_LEASE_S)
    assert store.notifications()[0]["state"] == C.DELIVERY_LEASED
    result = lifecycle.worker_pass(worker_id="recovery-worker", dispatcher=None)
    assert result["recovered_leases"] == 0, "the lease has not expired yet"
    clock.advance(C.DELIVERY_LEASE_S + 1)
    result = lifecycle.worker_pass(worker_id="recovery-worker", dispatcher=None)
    assert result["recovered_leases"] == 1
    assert store.notifications()[0]["attempt_count"] == 1


def test_revoking_a_recipient_terminates_their_pending_intents(tmp_path):
    store, lifecycle, clock, _ = build(tmp_path, recipients=2)
    lifecycle.revoke_recipient(recipient_id="rcp-0", actor="owner-a")
    states = {notification["recipient_id"]: (notification["state"], notification["terminal_reason"])
              for notification in store.notifications()}
    assert states["rcp-0"] == (C.DELIVERY_TERMINAL_FAILED, "RECIPIENT_REVOKED")
    assert states["rcp-1"] == (C.DELIVERY_PENDING, None)
    claimed = store.claim_due(moment=clock(), worker_id="worker-1", lease_s=30)
    assert [n["recipient_id"] for n in claimed] == ["rcp-1"]


def test_an_unknown_provider_outcome_is_refused_rather_than_recorded(tmp_path):
    store, _, clock, _ = build(tmp_path)
    claim = claim_one(store, clock)
    with pytest.raises(G04Refused) as refused:
        finish(store, claim, "sent", clock)
    assert refused.value.code == C.DELIVERY_UNKNOWN_OUTCOME
