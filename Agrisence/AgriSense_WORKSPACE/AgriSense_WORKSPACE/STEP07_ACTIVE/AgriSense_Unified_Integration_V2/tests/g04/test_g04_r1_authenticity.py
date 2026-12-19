"""R1.1 focused controls -- recovery evidence authenticity.

Central reproduced acceptance of a *fabricated, stale recovery event belonging to an unrelated
job*. These controls reproduce each half of that finding against the corrected entry point
(`AlertLifecycle.resolve`, which no longer accepts caller evidence at all) and pair every negative
with a positive: the producer's own recovery, for its own job, in the alert's own scope, still
resolves.

Tampering is done the way an attacker would have to: by editing G02's durable row and re-reading it.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.facts import durable_recovery_evidence
from services.g04.store import G04Store
from tests.g04 import _support as support


def build(tmp_path, *, g02_root=None, clock=None):
    clock = clock or support.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = support.lifecycle(store, clock=clock, g02_root=g02_root)
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    return store, lifecycle, clock


def terminal_alert(store, lifecycle, g02_root):
    lifecycle.admit_g02(g02_root)
    return next(alert for alert in store.alerts()
                if alert["fact_kind"] == "g02_terminal_failure")


def patch_event(root: str, *, event_id: str, mutate) -> None:
    """Rewrite one durable handoff event exactly as a tampering writer would."""
    connection = sqlite3.connect(root + "/g02_scheduler.sqlite3")
    try:
        row = connection.execute("SELECT audit_id, detail_json FROM g02_audit WHERE audit_id=?",
                                 (f"handoff:{event_id}",)).fetchone()
        assert row is not None, f"no durable row for {event_id}"
        event = json.loads(row[1])
        mutate(event)
        connection.execute("UPDATE g02_audit SET detail_json=? WHERE audit_id=?",
                           (json.dumps(event, sort_keys=True), row[0]))
        connection.commit()
    finally:
        connection.close()


# --------------------------------------------------------------------------- #
# negatives: what must not resolve
# --------------------------------------------------------------------------- #
def test_a_caller_supplied_recovery_fact_is_not_accepted_at_all(tmp_path):
    """The S01 signature let a caller hand in its own evidence. The entry point no longer has one."""
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    alert = terminal_alert(store, lifecycle, g02["root"])
    forged = support.fact(kind=C.RECOVERY_KIND, event_id="evt-forged", observed=clock(),
                          producer="g02-durable-scheduler")
    with pytest.raises(TypeError):
        lifecycle.resolve(alert["alert_id"], actor="operator-a", evidence=[forged])  # noqa: E112
    assert store.alert(alert["alert_id"])["state"] != C.STATE_RESOLVED


def test_an_unrelated_recovery_in_the_same_plot_resolves_nothing(tmp_path):
    clock = support.FakeClock()
    # two faults, and a recovery for only the first: the second must stay open
    g02 = support.provision_g02(tmp_path / "g02", moment=clock(), second_fault=True,
                               recovery_job="job-terminal")
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    lifecycle.admit_g02(g02["root"])
    unrelated = next(alert for alert in store.alerts()
                     if alert["source_record_id"] == "job-other")
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(unrelated["alert_id"], actor="operator-a")
    assert refused.value.code == C.RECOVERY_UNRELATED_SOURCE
    # the incident the recovery *does* name is still resolvable -- the control is not blanket
    own = next(alert for alert in store.alerts() if alert["source_record_id"] == "job-terminal")
    assert lifecycle.resolve(own["alert_id"], actor="operator-a")["state"] == C.STATE_RESOLVED
    assert store.alert(unrelated["alert_id"])["state"] != C.STATE_RESOLVED


def test_a_recovery_recorded_before_the_fault_is_not_causal(tmp_path):
    from datetime import timedelta

    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    alert = terminal_alert(store, lifecycle, g02["root"])
    earlier = support.iso(clock() - timedelta(minutes=5))
    patch_event(g02["root"], event_id=g02["recovery"]["event_id"],
                mutate=lambda event: event.update({"occurred_at_utc": earlier,
                                                   "recorded_at_utc": earlier}))
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(alert["alert_id"], actor="operator-a")
    assert refused.value.code == C.RECOVERY_NOT_CAUSAL


def test_a_recovery_older_than_the_bound_is_stale(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    alert = terminal_alert(store, lifecycle, g02["root"])
    clock.advance(C.RECOVERY_MAX_AGE_S + 60)
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(alert["alert_id"], actor="operator-a")
    assert refused.value.code == C.RECOVERY_STALE


def test_a_future_dated_recovery_is_refused(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    alert = terminal_alert(store, lifecycle, g02["root"])
    from datetime import timedelta

    future = support.iso(clock() + timedelta(hours=2))
    patch_event(g02["root"], event_id=g02["recovery"]["event_id"],
                mutate=lambda event: event.update({"occurred_at_utc": future,
                                                   "recorded_at_utc": future}))
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(alert["alert_id"], actor="operator-a")
    assert refused.value.code == C.RECOVERY_NOT_CAUSAL


def test_a_tampered_event_identity_is_refused(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    alert = terminal_alert(store, lifecycle, g02["root"])
    patch_event(g02["root"], event_id=g02["recovery"]["event_id"],
                mutate=lambda event: event.update({"event_id": "g02-handoff-forgedidentity"}))
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(alert["alert_id"], actor="operator-a")
    assert refused.value.code == C.RECOVERY_EVENT_UNVERIFIED


def test_a_recovery_from_another_contract_version_is_refused(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    alert = terminal_alert(store, lifecycle, g02["root"])
    patch_event(g02["root"], event_id=g02["recovery"]["event_id"],
                mutate=lambda event: event.update({"handoff_version": "g02-p7-handoff/0"}))
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(alert["alert_id"], actor="operator-a")
    assert refused.value.code == C.RECOVERY_EVENT_UNVERIFIED


def test_a_recovery_from_a_foreign_scope_is_refused(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store, lifecycle, clock = build(tmp_path, g02_root=g02["root"], clock=clock)
    alert = terminal_alert(store, lifecycle, g02["root"])
    patch_event(g02["root"], event_id=g02["recovery"]["event_id"],
                mutate=lambda event: event["authority_scope"].update({"plot": "plot-9"}))
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(alert["alert_id"], actor="operator-a")
    assert refused.value.code in (C.RECOVERY_SCOPE_MISMATCH, C.RECOVERY_EVENT_UNVERIFIED)


def test_without_durable_readback_resolution_is_refused_and_the_dependency_named(tmp_path):
    clock = support.FakeClock()
    store, lifecycle, clock = build(tmp_path, g02_root=None, clock=clock)
    admitted = lifecycle.admit(support.fact(observed=clock()))
    with pytest.raises(G04Refused) as refused:
        lifecycle.resolve(admitted.alert["alert_id"], actor="operator-a")
    assert refused.value.code == C.EVIDENCE_NOT_DURABLE
    assert "G04-DEP-12" in refused.value.detail


def test_the_evidence_reader_returns_provenance_for_the_durable_row(tmp_path):
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener

    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    opener = ManagedSqliteOpener(campaign_id="g04-r1-authenticity")
    proof = durable_recovery_evidence(
        allocation_root=g02["root"], opener=opener, source_job_id="job-terminal",
        farm="farm-a", plot="plot-1", occurred_after_utc=support.iso(clock()), now=clock())
    assert proof["authority"] == "g02-durable-audit"
    assert proof["recovery"]["job_id"] == "job-terminal"
    assert proof["recovery"]["producer"] == "g02-durable-scheduler"
    assert proof["durable_read"] is True
    assert proof["version"] == C.RECOVERY_EVIDENCE_VERSION
