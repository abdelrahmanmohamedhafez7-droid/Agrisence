"""CP01-B — G04's refusal boundaries, after the classification correction.

The defect: one ``except Exception`` in ``AlertLifecycle.admit`` reported four different
failures as ``FACT_VOCABULARY_MISMATCH``. An operator whose clone merely lacked the pinned
P7 commit was told their producer facts used the wrong words.

Each control pins one boundary. Two of them exercise the classifier directly, because the
pinned envelope's own exceptions cannot be produced through the public lifecycle without
first changing the fact into something the provenance gate legitimately refuses -- and a
control that has to fake its way past an earlier gate proves nothing about the later one.
"""
from __future__ import annotations

import json

import pytest

from services.g04 import constants as C
from services.g04 import p7_adoption
from services.g04.errors import G04Refused
from services.g04.facts import (AllocationScope, ProducerFact, g02_facts_and_skips, iso)
from services.g04.lifecycle import _candidate_failure_code
from services.g04.store import G04Store
from tests.g04 import _support as support


@pytest.fixture()
def world(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock(), recovery=True)
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = support.lifecycle(store, clock=clock, g02_root=g02["root"])
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    return {"store": store, "lifecycle": lifecycle, "clock": clock, "g02": g02}


@pytest.fixture()
def pinned_object_absent(monkeypatch):
    """Make the pinned P7 commit unreadable, exactly as a shallow clone would."""
    monkeypatch.setattr(p7_adoption, "P7_REF", "0" * 40)
    p7_adoption._ADAPTER_CACHE.clear()
    yield
    p7_adoption._ADAPTER_CACHE.clear()


def _fact(**overrides) -> ProducerFact:
    values = dict(kind="tank_low", farm="farm-a", plot="plot-1",
                  source_family="f01.sensor-gateway", source_record_id="rec-1",
                  source_event_id="evt-1", source_state="TANK_LOW_PRESENT",
                  observed_at_utc=iso(support.FakeClock()()),
                  provenance={"producer": "f01-sensor-gateway", "evidence": {"ok": True}})
    values.update(overrides)
    return ProducerFact(**values)


# --------------------------------------------------------------------------- #
# 1. the boundary the operator actually hit
# --------------------------------------------------------------------------- #
def test_a_missing_pinned_p7_commit_reports_its_own_code(world, pinned_object_absent):
    """A shallow clone is a configuration defect; it must not be reported as bad facts."""
    result = world["lifecycle"].admit_g02(world["g02"]["root"])
    reasons = [item["reason"] for item in result["skipped"]]
    # recovery evidence is skipped by name before the envelope; the two fault events are
    # refused by the reuse boundary, not by the vocabulary
    assert reasons.count(C.P7_REUSE_UNAVAILABLE) == 2, reasons
    assert C.FACT_VOCABULARY_MISMATCH not in reasons
    assert result["admitted"] == []
    assert world["store"].alerts() == []


def test_a_missing_pinned_p7_commit_is_not_a_vocabulary_error(world, pinned_object_absent):
    with pytest.raises(G04Refused) as caught:
        world["lifecycle"].admit(_fact(), actor="producer")
    assert caught.value.code == C.P7_REUSE_UNAVAILABLE
    assert caught.value.code != C.FACT_VOCABULARY_MISMATCH
    assert "P7_REUSE_UNAVAILABLE" in str(caught.value)


def test_the_pinned_p7_commit_still_admits_when_present(world):
    """The positive control for the two above: same fact, same store, pin present."""
    admission = world["lifecycle"].admit(_fact(), actor="producer")
    assert admission.as_json()["alert_id"].startswith("alr-")
    assert len(world["store"].alerts()) == 1


# --------------------------------------------------------------------------- #
# 2. the four failures, told apart at the boundary
# --------------------------------------------------------------------------- #
def test_the_classifier_separates_the_four_failure_classes():
    """The pinned envelope raises three exception types that mean three different things."""
    from services.g04.lifecycle import _candidate_failure_code as code

    adapter = p7_adoption.load_adapter()
    scope = adapter.EvidenceScope(tenant_id="t", farm_id="f", plot_id="p",
                                  crop_id="c", device_id="d")

    def raises(**fields):
        evidence = adapter.SourceEvidence(scope=scope, source_family=fields["family"],
                                          source_record_id=fields["record"],
                                          source_event_id=fields["event"],
                                          source_state=fields["state"])
        adapter.build_notification_candidate(evidence)

    with pytest.raises(Exception) as blank_identity:
        raises(family="g02.handoff", record="r", event="e", state="")
    assert type(blank_identity.value).__name__ == "EvidenceError"
    assert code(blank_identity.value) == C.FACT_IDENTITY_INCOMPLETE

    with pytest.raises(Exception) as vocabulary:
        raises(family="f02c.liveness", record="r", event="e", state="NOT_A_LIVENESS_STATE")
    assert code(vocabulary.value) == C.FACT_VOCABULARY_MISMATCH

    with pytest.raises(Exception) as scope_blank:
        p7_adoption.build_candidate({"tenant_id": "t", "farm_id": "f", "plot_id": "p",
                                     "crop_id": "", "device_id": "d"},
                                    source_family="g02.handoff", record_id="r",
                                    event_id="e", state="blocked")
    assert type(scope_blank.value).__name__ == "ScopeUnavailable"
    assert code(scope_blank.value) == C.SCOPE_UNAVAILABLE

    assert code(RuntimeError("adapter exploded")) == C.FACT_ADAPTER_FAILED


def test_a_refusal_from_the_reuse_boundary_is_not_reclassified(world, monkeypatch):
    """`G04Refused` raised by the boundary is the answer and must pass through untouched."""
    def refuse(*args, **kwargs):
        raise G04Refused(C.P7_REUSE_UNAVAILABLE, "the pinned P7 reference is absent")

    monkeypatch.setattr(p7_adoption, "build_candidate", refuse)
    with pytest.raises(G04Refused) as caught:
        world["lifecycle"].admit(_fact(), actor="producer")
    assert caught.value.code == C.P7_REUSE_UNAVAILABLE
    assert world["store"].alerts() == []


def test_a_blank_source_identity_through_the_lifecycle_is_incomplete(world):
    """A fact whose identity is blank never reaches the envelope, and says which it is."""
    fact = _fact(source_state="")
    with pytest.raises(G04Refused) as caught:
        world["lifecycle"].admit(fact, actor="producer")
    # the provenance gate refuses it first -- with its own code, which is the point:
    # nothing here is reported as a vocabulary mismatch.
    assert caught.value.code != C.FACT_VOCABULARY_MISMATCH, caught.value.as_json()
    assert world["store"].alerts() == []


# --------------------------------------------------------------------------- #
# 3. handoff versions: the guard G02 already had and G04 did not
# --------------------------------------------------------------------------- #
def _foreign_version_event(version: str = "g02-p7-handoff/0") -> dict:
    """One audit row in a version this G04 does not implement.

    This is a control, not evidence: it is written into a disposable fixture store to
    prove the guard refuses it, and nothing here is reported as a real producer outcome.
    """
    moment = support.FakeClock()()
    return {
        "handoff_version": version,
        "event_id": "g02-handoff-future-0001",
        "dedup_identity": "g02-handoff-future-0001",
        "kind": "terminal_failure",
        "source": {"job_id": "job-future", "state": "FAILED", "outcome_code": "FUTURE"},
        "authority_scope": {"farm": "farm-a", "plot": "plot-1"},
        "provenance": {"producer": "g02-durable-scheduler"},
        "occurred_at_utc": iso(moment),
        "recorded_at_utc": iso(moment),
    }


def test_an_unsupported_handoff_version_is_skipped_by_name_and_never_admitted(world):
    store = world["g02"]["store"]
    event = _foreign_version_event()
    store.record_handoff(event, now=support.FakeClock()())

    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener

    opener = ManagedSqliteOpener(campaign_id="cp01-version-read")
    facts, skips = g02_facts_and_skips(world["g02"]["root"], opener=opener,
                                       moment=support.FakeClock()())
    assert event["event_id"] not in {fact.source_event_id for fact in facts}
    assert [skip["reason"] for skip in skips] == [C.HANDOFF_VERSION_UNSUPPORTED]

    result = world["lifecycle"].admit_g02(world["g02"]["root"])
    reasons = [item["reason"] for item in result["skipped"]]
    assert C.HANDOFF_VERSION_UNSUPPORTED in reasons, reasons
    assert len(result["admitted"]) == 2, result["admitted"]
    assert all(alert["source_event_id"] != event["event_id"]
               for alert in world["store"].alerts())


def test_a_supported_version_admits_and_a_duplicate_joins(world):
    """Positive control plus dedup: the guard did not make admission stricter than G02."""
    first = world["lifecycle"].admit_g02(world["g02"]["root"])
    assert len(first["admitted"]) == 2
    assert all(item["duplicate"] is False for item in first["admitted"])
    second = world["lifecycle"].admit_g02(world["g02"]["root"])
    assert all(item["duplicate"] is True for item in second["admitted"])
    assert len(world["store"].alerts()) == 2


def test_recovery_evidence_still_gates_resolution(world):
    """The behaviour that must not move: resolution needs the producer's own recovery."""
    world["lifecycle"].admit_g02(world["g02"]["root"])
    alert = next(alert for alert in world["store"].alerts()
                 if alert["fact_kind"] == "g02_terminal_failure")
    assert world["lifecycle"].resolve(alert["alert_id"],
                                      actor="operator-a")["state"] == C.STATE_RESOLVED
    other = next(alert for alert in world["store"].alerts()
                 if alert["fact_kind"] == "g02_outcome_uncertain")
    with pytest.raises(G04Refused) as caught:
        world["lifecycle"].resolve(other["alert_id"], actor="operator-a")
    # the recovery that exists belongs to another job: it cannot close this one
    assert caught.value.code in (C.EVIDENCE_NOT_DURABLE, "NO_RECOVERY_EVENT",
                                 "RECOVERY_UNRELATED_SOURCE")


# --------------------------------------------------------------------------- #
# 4. the selected scope (CP01-A F-05d, at the service boundary)
# --------------------------------------------------------------------------- #
def test_admission_inside_a_selected_scope_only(world):
    result = world["lifecycle"].admit_g02(world["g02"]["root"], scope=("farm-b", "plot-9"))
    assert result["admitted"] == []
    # CP02-P0 (B): the refusal became silent. Reporting the skipped event id (or its count,
    # or a distinct reason) told a farm-b caller that farm-a has durable handoffs — the same
    # oracle the read routes close. Nothing about farm-a may appear in a farm-b answer.
    assert result["skipped"] == []
    assert "farm-a" not in json.dumps(result)
    assert world["store"].alerts() == []
    owned = world["lifecycle"].admit_g02(world["g02"]["root"], scope=("farm-a", "plot-1"))
    assert len(owned["admitted"]) == 2
