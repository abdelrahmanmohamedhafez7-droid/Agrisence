"""R1.3 focused controls -- operational authority, fixture isolation, dispatch revalidation.

The S01 lifecycle skipped every authority check when no authority object was supplied. These
controls assert the three properties that close that hole:

* an operational action without an authority is **refused** (not silently allowed);
* a synthetic fixture authority is usable but **labelled**, in the audit trail itself;
* a queued or leased intent is revalidated against registration *and* current authority
  immediately before dispatch, so a revoked recipient or an expired session is never handed a
  notification.
"""
from __future__ import annotations

import sqlite3

import pytest

from services.g01.identity import G01Authority, VerifiedActor
from services.g04 import constants as C
from services.g04.a6 import MemoryDispatcher
from services.g04.authority import G04Authority
from services.g04.errors import G04Refused
from services.g04.lifecycle import AlertLifecycle
from services.g04.store import G04Store
from tests.g04 import _support as support


def store_and_clock(tmp_path):
    clock = support.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    return store, clock


def audit_modes(store) -> list[str]:
    connection = sqlite3.connect(store.db_path)
    try:
        rows = connection.execute(
            "SELECT detail_json FROM g04_audit WHERE kind IN"
            " ('alert.acknowledged','alert.muted','incident.resolved','recipient.registered')"
        ).fetchall()
    finally:
        connection.close()
    import json

    modes = []
    for (detail,) in rows:
        parsed = json.loads(detail)
        if "authority_mode" in parsed:
            modes.append(parsed["authority_mode"])
    return modes


# --------------------------------------------------------------------------- #
# no unguarded operational path
# --------------------------------------------------------------------------- #
def test_operational_actions_without_an_authority_are_refused(tmp_path):
    store, clock = store_and_clock(tmp_path)
    bare = AlertLifecycle(store, allocation=support.allocation_scope(), clock=clock)
    admitted = bare.admit(support.fact(observed=clock()))
    assert bare.authority_mode == "absent"
    for call in (
        lambda: bare.acknowledge(admitted.alert["alert_id"], actor="operator-a"),
        lambda: bare.mute(admitted.alert["alert_id"], actor="operator-a", seconds=10),
        lambda: bare.resolve(admitted.alert["alert_id"], actor="operator-a"),
        lambda: bare.register_recipient(recipient_id="rcp-x", principal_id="operator-x",
                                        farm_id="farm-a", plot_id="plot-1", actor="owner-a"),
    ):
        with pytest.raises(G04Refused) as refused:
            call()
        assert refused.value.code == C.AUTHORITY_UNAVAILABLE
    assert store.alert(admitted.alert["alert_id"])["state"] == C.STATE_ACTIVE


def test_an_authority_that_denies_the_permission_is_refused(tmp_path):
    store, clock = store_and_clock(tmp_path)
    read_only = support.fixture_authority(permissions=("inventory:read",))
    lifecycle = support.lifecycle(store, clock=clock, authority=read_only)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    with pytest.raises(G04Refused) as refused:
        lifecycle.acknowledge(admitted.alert["alert_id"], actor="operator-a")
    assert refused.value.code == C.AUTHORITY_NOT_HELD


def test_a_revoked_actor_is_refused(tmp_path):
    store, clock = store_and_clock(tmp_path)
    authority = support.fixture_authority(revoked=("operator-a",))
    lifecycle = support.lifecycle(store, clock=clock, authority=authority)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    with pytest.raises(G04Refused) as refused:
        lifecycle.mute(admitted.alert["alert_id"], actor="operator-a", seconds=5)
    assert refused.value.code in (C.AUTHORITY_NOT_HELD, "AUTHORITY_REVOKED")


def test_a_synthetic_authority_is_usable_but_labelled_in_the_audit_trail(tmp_path):
    store, clock = store_and_clock(tmp_path)
    lifecycle = support.lifecycle(store, clock=clock)     # the support fixture is synthetic
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    admitted = lifecycle.admit(support.fact(observed=clock()))
    lifecycle.acknowledge(admitted.alert["alert_id"], actor="operator-a")
    lifecycle.mute(admitted.alert["alert_id"], actor="operator-a", seconds=30)
    assert lifecycle.authority_mode == "synthetic-fixture"
    modes = audit_modes(store)
    assert modes and set(modes) == {"synthetic-fixture"}, modes


def test_the_real_g01_authority_is_recorded_as_operational(tmp_path):
    store, clock = store_and_clock(tmp_path)
    authority, grant = support.real_authority(tmp_path / "auth")
    actor = VerifiedActor(user_id=grant["subject"], session_id=grant["session"], domain="human")
    lifecycle = support.lifecycle(store, clock=clock, authority=authority)
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id=grant["subject"],
                                 farm_id="farm-a", plot_id="plot-1", actor=actor,
                                 principal_session=grant["session"])
    admitted = lifecycle.admit(support.fact(observed=clock()))
    lifecycle.acknowledge(admitted.alert["alert_id"], actor=actor)
    assert lifecycle.authority_mode == "operator-authority"
    assert set(audit_modes(store)) == {"operator-authority"}
    assert store.alert(admitted.alert["alert_id"])["acked_by"] == grant["subject"]


# --------------------------------------------------------------------------- #
# dispatch revalidation
# --------------------------------------------------------------------------- #
def test_a_recipient_revoked_after_queueing_is_not_dispatched(tmp_path):
    store, clock = store_and_clock(tmp_path)
    lifecycle = support.lifecycle(store, clock=clock)
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    lifecycle.admit(support.fact(observed=clock()))
    lifecycle.revoke_recipient(recipient_id="rcp-a", actor="owner-a")
    dispatcher = MemoryDispatcher()
    result = lifecycle.worker_pass(worker_id="worker-1", dispatcher=dispatcher)
    notification = store.notifications()[0]
    assert dispatcher.calls == [], "a revoked recipient must never reach the provider"
    assert notification["state"] == C.DELIVERY_TERMINAL_FAILED
    assert notification["terminal_reason"] == "RECIPIENT_REVOKED"
    assert result["claimed"] == 0 or result["refused"] == []


def test_authority_revoked_after_queueing_stops_the_dispatch(tmp_path):
    """The recipient is still registered; the *authority* was revoked. Both must be revalidated."""
    store, clock = store_and_clock(tmp_path)
    authority, grant = support.real_authority(tmp_path / "auth")
    owner = VerifiedActor(user_id=grant["subject"], session_id=grant["session"], domain="human")
    operator = support.add_operator(grant, farm="farm-a", plot="plot-1",
                                    username="g04-revoked-operator")
    lifecycle = support.lifecycle(store, clock=clock, authority=authority)
    lifecycle.register_recipient(recipient_id="rcp-op", principal_id=operator["subject"],
                                 farm_id="farm-a", plot_id="plot-1", actor=owner,
                                 principal_session=operator["session"])
    lifecycle.admit(support.fact(observed=clock()))
    assert store.notifications(), "the intent must exist before the revocation"
    G01Authority(str(tmp_path / "auth" / "authority.sqlite3")).revoke_session(
        owner, operator["session"], reason="R1 control revocation")
    dispatcher = MemoryDispatcher()
    lifecycle.worker_pass(worker_id="worker-1", dispatcher=dispatcher)
    notification = store.notifications()[0]
    assert dispatcher.calls == []
    assert notification["state"] != C.DELIVERY_DELIVERED
    assert notification["last_error"] in (C.AUTHORITY_NOT_HELD, "AUTHORITY_REVOKED")


def test_provider_unavailable_intents_are_terminated_on_revocation(tmp_path):
    store, clock = store_and_clock(tmp_path)
    lifecycle = support.lifecycle(store, clock=clock)
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    lifecycle.admit(support.fact(observed=clock()))
    lifecycle.worker_pass(worker_id="worker-1", dispatcher=None)   # provider unavailable
    assert store.notifications()[0]["state"] == C.DELIVERY_UNAVAILABLE
    lifecycle.revoke_recipient(recipient_id="rcp-a", actor="owner-a")
    notification = store.notifications()[0]
    assert notification["state"] == C.DELIVERY_TERMINAL_FAILED
    assert notification["terminal_reason"] == "RECIPIENT_REVOKED"


def test_a_leased_intent_is_terminated_on_revocation_and_never_dispatched(tmp_path):
    store, clock = store_and_clock(tmp_path)
    lifecycle = support.lifecycle(store, clock=clock)
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    lifecycle.admit(support.fact(observed=clock()))
    store.claim_due(moment=clock(), worker_id="worker-1", lease_s=C.DELIVERY_LEASE_S)
    lifecycle.revoke_recipient(recipient_id="rcp-a", actor="owner-a")
    notification = store.notifications()[0]
    assert notification["state"] == C.DELIVERY_TERMINAL_FAILED
    assert notification["lease_token"] is None


def test_the_synthetic_fixture_gate_is_explicit_in_the_authority_record():
    fixture = support.fixture_authority()
    assert fixture.describe() == {"mode": "synthetic-fixture", "label": "test-fixture-authority",
                                  "synthetic": True}
    real = G04Authority(object(), synthetic=False, label="op")
    assert real.describe()["mode"] == "operator-authority"
    with pytest.raises(G04Refused) as refused:
        G04Authority(None)
    assert refused.value.code == C.AUTHORITY_UNAVAILABLE
