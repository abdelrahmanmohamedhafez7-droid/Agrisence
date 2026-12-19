"""R1.3 focused controls -- claim fencing and concurrent admission/transitions.

Central asked for *causal* controls rather than sequential-only assertions, so these tests run real
threads with real barriers and assert on the outcom:
a duplicate race that must produce exactly one alert and one notification, a stale completion that
must be refused even when the same worker identifier reclaims the work, and a state transition that
must not overwrite a state its caller never observed.
"""
from __future__ import annotations

import threading

import pytest

from services.g04 import constants as C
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
    return store, lifecycle, clock


# --------------------------------------------------------------------------- #
# fencing
# --------------------------------------------------------------------------- #
def test_a_reclaimed_intent_refuses_the_previous_claims_completion(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    lifecycle.admit(support.fact(observed=clock()))
    first = store.claim_due(moment=clock(), worker_id="worker-1",
                            lease_s=C.DELIVERY_LEASE_S)[0]
    clock.advance(C.DELIVERY_LEASE_S + 1)
    store.expire_leases(moment=clock())
    second = store.claim_due(moment=clock(), worker_id="worker-1",
                             lease_s=C.DELIVERY_LEASE_S)[0]
    assert second["notification_id"] == first["notification_id"]
    assert second["lease_epoch"] == first["lease_epoch"] + 1
    assert second["lease_token"] != first["lease_token"]
    # the same worker identifier, completing the *earlier* claim, is stale
    with pytest.raises(G04Refused) as refused:
        store.record_attempt(notification_id=first["notification_id"], worker_id="worker-1",
                             outcome=C.PROVIDER_DELIVERED, moment=clock(),
                             lease_token=first["lease_token"],
                             lease_epoch=first["lease_epoch"])
    assert refused.value.code == C.DELIVERY_TOKEN_MISMATCH
    # and the current claim still completes
    delivered = store.record_attempt(notification_id=second["notification_id"],
                                     worker_id="worker-1", outcome=C.PROVIDER_DELIVERED,
                                     moment=clock(), lease_token=second["lease_token"],
                                     lease_epoch=second["lease_epoch"])
    assert delivered["state"] == C.DELIVERY_DELIVERED


def test_a_completion_after_the_claim_deadline_is_refused(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    lifecycle.admit(support.fact(observed=clock()))
    claim = store.claim_due(moment=clock(), worker_id="worker-1", lease_s=5)[0]
    clock.advance(6)
    with pytest.raises(G04Refused) as refused:
        store.record_attempt(notification_id=claim["notification_id"], worker_id="worker-1",
                             outcome=C.PROVIDER_DELIVERED, moment=clock(),
                             lease_token=claim["lease_token"], lease_epoch=claim["lease_epoch"])
    assert refused.value.code == C.DELIVERY_LEASE_EXPIRED
    assert store.notification(claim["notification_id"])["state"] == C.DELIVERY_LEASED


def test_two_workers_racing_for_one_intent_never_both_win(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    lifecycle.admit(support.fact(observed=clock()))
    barrier = threading.Barrier(2)
    winners: list[list] = []
    errors: list[Exception] = []

    def claim(worker: str) -> None:
        own = G04Store(str(tmp_path / "g04"), clock=clock)
        try:
            barrier.wait(timeout=10)
            winners.append(own.claim_due(moment=clock(), worker_id=worker, lease_s=30))
        except Exception as exc:                      # noqa: BLE001 - reported, not swallowed
            errors.append(exc)

    threads = [threading.Thread(target=claim, args=(f"worker-{index}",)) for index in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert sum(len(claims) for claims in winners) == 1
    assert store.notifications()[0]["state"] == C.DELIVERY_LEASED


# --------------------------------------------------------------------------- #
# concurrent admission
# --------------------------------------------------------------------------- #
def test_concurrent_duplicate_admission_is_one_alert_many_occurrences(tmp_path):
    """The S01 read-then-insert raced into a uniqueness error; the UNIQUE key is now the arbiter."""
    store, lifecycle, clock = build(tmp_path)
    workers = 8
    barrier = threading.Barrier(workers)
    results, errors = [], []

    def admit(index: int) -> None:
        own = G04Store(str(tmp_path / "g04"), clock=clock)
        own_lifecycle = support.lifecycle(own, clock=clock)
        try:
            barrier.wait(timeout=15)
            results.append(own_lifecycle.admit(support.fact(observed=clock())))
        except Exception as exc:                      # noqa: BLE001 - reported, not swallowed
            errors.append(exc)

    threads = [threading.Thread(target=admit, args=(index,)) for index in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == [], errors
    alerts = store.alerts()
    assert len(alerts) == 1, [alert["alert_id"] for alert in alerts]
    assert alerts[0]["occurrences"] == workers
    notifications = store.notifications()
    assert len(notifications) == 1, "a duplicate race must not mint a second intent"
    assert len({result.alert["alert_id"] for result in results}) == 1
    assert store.audit_chain()["intact"] is True
    assert store.reconcile(moment=clock())["orphan_notifications"] == 0


def test_concurrent_distinct_admissions_all_land(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    workers = 6
    barrier = threading.Barrier(workers)
    errors = []

    def admit(index: int) -> None:
        own = G04Store(str(tmp_path / "g04"), clock=clock)
        own_lifecycle = support.lifecycle(own, clock=clock)
        try:
            barrier.wait(timeout=15)
            own_lifecycle.admit(support.fact(event_id=f"evt-{index}", observed=clock()))
        except Exception as exc:                      # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=admit, args=(index,)) for index in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert len(store.alerts()) == workers
    assert len(store.notifications()) == workers
    assert store.audit_chain()["intact"] is True


# --------------------------------------------------------------------------- #
# stale transitions
# --------------------------------------------------------------------------- #
def test_a_stale_state_transition_is_refused(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    version = store.alert(admitted.alert["alert_id"])["state_version"]
    lifecycle.acknowledge(admitted.alert["alert_id"], actor="operator-a",
                          expected_version=version)
    with pytest.raises(G04Refused) as refused:
        lifecycle.acknowledge(admitted.alert["alert_id"], actor="operator-a",
                              expected_version=version)
    assert refused.value.code in (C.STATE_CONFLICT, C.ALERT_NOT_OPEN)


def test_concurrent_acknowledgements_admit_exactly_one(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    version = store.alert(admitted.alert["alert_id"])["state_version"]
    barrier = threading.Barrier(2)
    outcomes: list[str] = []
    errors: list[Exception] = []

    def ack(actor: str) -> None:
        own = G04Store(str(tmp_path / "g04"), clock=clock)
        own_lifecycle = support.lifecycle(own, clock=clock)
        try:
            barrier.wait(timeout=10)
            own_lifecycle.acknowledge(admitted.alert["alert_id"], actor=actor,
                                      expected_version=version)
            outcomes.append(actor)
        except G04Refused as exc:
            outcomes.append(exc.code)
        except Exception as exc:                      # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=ack, args=(f"operator-{index}",)) for index in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert len([outcome for outcome in outcomes if not outcome.startswith("AUTHORITY")
                and outcome not in (C.STATE_CONFLICT, C.ALERT_NOT_OPEN)]) == 1
    alert = store.alert(admitted.alert["alert_id"])
    assert alert["state"] == C.STATE_ACKNOWLEDGED
    assert alert["state_version"] == version + 1


def test_a_resolution_cannot_overwrite_a_newer_transition(tmp_path):
    store, lifecycle, clock = build(tmp_path)
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path)
    lifecycle = support.lifecycle(store, clock=clock, g02_root=g02["root"])
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    lifecycle.admit_g02(g02["root"])
    alert = next(alert for alert in store.alerts()
                 if alert["fact_kind"] == "g02_terminal_failure")
    stale_version = store.alert(alert["alert_id"])["state_version"]
    lifecycle.mute(alert["alert_id"], actor="operator-a", seconds=30)
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(alert["alert_id"], actor="operator-a",
                          expected_version=stale_version)
    assert refused.value.code == C.STATE_CONFLICT
    assert store.alert(alert["alert_id"])["state"] != C.STATE_RESOLVED
