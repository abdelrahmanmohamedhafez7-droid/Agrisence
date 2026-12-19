"""CP02: G04 closed at its real boundaries.

Five corrections, each with the control that would have caught the original gap:

1. **an alert-specific permission contract** — G04 borrowed ``inventory:read`` / ``device:manage``,
   which means a caller holding an unrelated permission was admitted to an alert operation;
2. **authoritative health-fact provenance** — ``health_evidence`` trusted the ``producer`` label a
   fact carried, so a caller could assert its own origin and be believed;
3. **exact node/farm/plot correspondence** — an indicator intent could be computed over evidence from
   another scope, or over evidence that declared no scope at all;
4. **a valid claim and recipient authority at dispatch** — including an absolute bound, so a claim
   that waited is settled rather than delivered late;
5. **critical precedence** — a critical claim is dispatched ahead of a routine one at equal readiness.

No control here claims a delivery: there is no authorized provider in this candidate, and a
``provider_unavailable`` outcome is reported as what it is.
"""
from __future__ import annotations

import pytest

from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.facts import (ProducerFact, g03_capture_evidence, g03_facts, health_evidence,
                                iso, verified_receipt)
from services.g04.lifecycle import AlertLifecycle
from services.g04.store import G04Store
from tests.g04 import _support as support4


# --------------------------------------------------------------------------- #
# fixtures
# --------------------------------------------------------------------------- #
def strict(tmp_path, *, g02_root=None, g03_root=None, node_scopes=None, permissions=None,
           clock=None, assign=True, node_id="node-1", farm="farm-a", plot="plot-1"):
    """A lifecycle in the *operational* provenance mode, on a synthetic fixture authority.

    ``assign`` declares the node's authoritative scope through the same authorized act a deployment
    uses: the operational mode has no other way to learn a node's (farm, plot).
    """
    clock = clock or support4.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = AlertLifecycle(
        store, allocation=support4.allocation_scope(), clock=clock,
        authority=support4.fixture_authority(permissions=permissions),
        g02_root=g02_root, g03_root=g03_root, strict_provenance=True, node_scopes=node_scopes)
    if assign:
        lifecycle.assign_node(node_id=node_id, farm_id=farm, plot_id=plot, actor="owner-a")
    return store, lifecycle, clock


def recipient(lifecycle, *, recipient_id: str = "rcp-a", principal: str = "operator-a",
              farm: str = "farm-a", plot: str = "plot-1") -> dict:
    return lifecycle.register_recipient(recipient_id=recipient_id, principal_id=principal,
                                        farm_id=farm, plot_id=plot, actor="owner-a")


# --------------------------------------------------------------------------- #
# 1. the alert-specific permission family
# --------------------------------------------------------------------------- #
def test_the_alert_permissions_are_their_own_reviewed_family():
    from services.g01.identity import (PERMISSION_MATRIX, ROLE_OPERATOR, ROLE_OWNER, ROLE_VIEWER)

    assert C.PERMISSION_READ == "alerts:read"
    assert C.PERMISSION_ACT == "alerts:act"
    assert C.PERMISSION_NOTIFY == "notifications:manage"
    # a viewer may see an alert and must not act on it
    assert ROLE_VIEWER in PERMISSION_MATRIX["alerts:read"]
    assert ROLE_VIEWER not in PERMISSION_MATRIX["alerts:act"]
    assert {ROLE_OWNER, ROLE_OPERATOR} <= PERMISSION_MATRIX["alerts:act"]
    # registering who may be notified is administrative, not operational
    assert PERMISSION_MATRIX["notifications:manage"] == frozenset({ROLE_OWNER})
    # the borrowed permissions are not part of the new contract
    assert C.PERMISSION_ACT not in {"inventory:read", "device:manage"}


def test_an_unrelated_permission_does_not_admit_an_alert_action(tmp_path):
    """The finding: borrowing inventory/device permissions made an unrelated grant sufficient."""
    _, lifecycle, clock = strict(tmp_path, permissions=("inventory:read", "device:manage"))
    with pytest.raises(G04Refused) as refused:
        recipient(lifecycle)
    assert refused.value.code == C.AUTHORITY_NOT_HELD
    assert "notifications:manage" in refused.value.detail

    _, acting, clock = strict(tmp_path / "acting", permissions=("inventory:read", "device:manage"))
    admitted = acting.admit(support4.fact(observed=clock()))
    with pytest.raises(G04Refused) as acting_refused:
        acting.acknowledge(admitted.alert["alert_id"], actor="owner-a")
    assert acting_refused.value.code == C.AUTHORITY_NOT_HELD
    assert "alerts:act" in acting_refused.value.detail


def test_reading_acting_and_administering_are_three_different_grants(tmp_path):
    _, lifecycle, clock = strict(tmp_path, permissions=("alerts:read", "alerts:act"), assign=False)
    with pytest.raises(G04Refused) as refused:
        recipient(lifecycle)
    assert "notifications:manage" in refused.value.detail

    _, reader, clock = strict(tmp_path / "reader", permissions=("alerts:read",), assign=False)
    reader_alert = reader.admit(support4.fact(observed=clock()))
    with pytest.raises(G04Refused) as reader_refused:
        reader.acknowledge(reader_alert.alert["alert_id"], actor="owner-a")
    assert reader_refused.value.code == C.AUTHORITY_NOT_HELD
    # ... while the same reader is allowed to *read* the alert it may not act on
    assert reader.store.alert(reader_alert.alert["alert_id"]) is not None


# --------------------------------------------------------------------------- #
# 2. provenance: a label is a claim
# --------------------------------------------------------------------------- #
def test_a_label_without_durable_evidence_is_refused(tmp_path):
    """The exact historical hole: ``producer="g03-camera-lifecycle"`` and nothing else."""
    _, lifecycle, clock = strict(tmp_path)
    fact = ProducerFact(kind="capture_failed", farm="farm-a", plot="plot-1",
                        source_family="g03.capture", source_record_id="rec-1",
                        source_event_id="evt-1", source_state="TERMINAL_FAILURE",
                        observed_at_utc=iso(clock()),
                        provenance={"producer": "g03-camera-lifecycle"})
    with pytest.raises(G04Refused) as refused:
        lifecycle.admit(fact)
    assert refused.value.code == C.PRODUCER_UNVERIFIED
    assert "label alone is not proof of origin" in refused.value.detail
    assert lifecycle.store.alerts() == []


def test_fabricated_evidence_for_a_real_capture_is_refused(tmp_path):
    """A capture id plus a plausible digest is not the capture."""
    world = support4.provision_g03(tmp_path / "g03root")
    _, lifecycle, clock = strict(tmp_path, g03_root=world["root"])
    fact = ProducerFact(kind="capture_failed", farm="farm-a", plot="plot-1",
                        source_family="g03.capture", source_record_id=world["capture_id"],
                        source_event_id="evt-1", source_state="TERMINAL_FAILURE",
                        observed_at_utc=iso(clock()),
                        provenance={"producer": "g03-camera-lifecycle",
                                    "evidence": {"capture_id": world["capture_id"],
                                                 "receipt_sha256": "0" * 64}})
    with pytest.raises(G04Refused) as refused:
        lifecycle.admit(fact)
    assert refused.value.code == C.PRODUCER_UNVERIFIED
    assert lifecycle.store.alerts() == []


def test_evidence_from_another_scope_is_refused_even_when_the_capture_is_real(tmp_path):
    world = support4.provision_g03(tmp_path / "g03root")
    receipt = verified_receipt(g03_capture_evidence(world["root"], world["capture_id"]))
    other = f"{receipt['scope']['farm']}-other"
    _, lifecycle, clock = strict(tmp_path, g03_root=world["root"])
    fact = ProducerFact(kind="capture_failed", farm=other, plot="plot-1",
                        source_family="g03.capture", source_record_id=world["capture_id"],
                        source_event_id="evt-1", source_state="TERMINAL_FAILURE",
                        observed_at_utc=iso(clock()),
                        provenance={"producer": "g03-camera-lifecycle",
                                    "evidence": {"capture_id": world["capture_id"],
                                                 "receipt_sha256": receipt["bytes_sha256"]}})
    with pytest.raises(G04Refused) as refused:
        lifecycle.admit(fact)
    assert refused.value.code == C.PRODUCER_UNVERIFIED
    assert "scope does not correspond" in refused.value.detail


def test_genuine_g03_evidence_is_admitted_and_the_alert_records_its_origin(tmp_path):
    world = support4.provision_g03(tmp_path / "g03root")
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    degraded = {**evidence, "stage": "TERMINAL_FAILURE", "job_state": "TERMINAL_FAILURE"}
    facts = g03_facts(degraded, allocation=support4.allocation_scope())
    assert facts and facts[0].provenance["evidence"]["capture_id"] == world["capture_id"]
    # the clock is the capture's own moment: a fact observed after the clock is a future fact,
    # and refusing it would be correct behaviour rather than a test detail
    from services.g04.facts import parse_utc

    clock = support4.FakeClock(start=parse_utc(facts[0].observed_at_utc))
    _, lifecycle, clock = strict(tmp_path, g03_root=world["root"], clock=clock)
    admitted = lifecycle.admit(facts[0])
    assert admitted.alert["severity"] == C.SEVERITY_S2
    # the alert records the source identity the fact carried, and the capture it was re-derived from
    assert admitted.alert["source_family"] == "g03.capture"
    assert admitted.alert["source_record_id"] == world["capture_id"]


def test_a_g02_fact_with_no_durable_handoff_is_refused(tmp_path):
    root = support4.provision_g02(tmp_path / "g02", moment=support4.FakeClock()())
    _, lifecycle, clock = strict(tmp_path, g02_root=root["root"])
    fact = ProducerFact(kind="g02_terminal_failure", farm="farm-a", plot="plot-1",
                        source_family="g02.jobs", source_record_id="job-1",
                        source_event_id="g02-handoff-forged", source_state="FAILED",
                        observed_at_utc=iso(clock()),
                        provenance={"producer": "g02-durable-scheduler",
                                    "evidence": {"event_id": "g02-handoff-forged"}})
    with pytest.raises(G04Refused) as refused:
        lifecycle.admit(fact)
    assert refused.value.code == C.PRODUCER_UNVERIFIED
    assert "no durable handoff event" in refused.value.detail


def test_a_g02_fact_cannot_be_admitted_without_its_ledger_in_reach(tmp_path):
    _, lifecycle, clock = strict(tmp_path)          # no g02_root configured
    fact = ProducerFact(kind="g02_terminal_failure", farm="farm-a", plot="plot-1",
                        source_family="g02.jobs", source_record_id="job-1",
                        source_event_id="g02-handoff-1", source_state="FAILED",
                        observed_at_utc=iso(clock()),
                        provenance={"producer": "g02-durable-scheduler",
                                    "evidence": {"event_id": "g02-handoff-1"}})
    with pytest.raises(G04Refused) as refused:
        lifecycle.admit(fact)
    assert refused.value.code == C.EVIDENCE_NOT_DURABLE


def test_an_unverifiable_producer_can_never_make_a_node_healthy(tmp_path):
    """A complete, fresh, in-scope set from a producer this candidate cannot verify is not green."""
    _, lifecycle, clock = strict(tmp_path)
    facts = support4.health_facts(now=clock(), producer="f01-sensor-gateway")
    intent = lifecycle.indicator_intent(node_id="node-1", facts=facts)
    assert intent["colour"] != C.COLOUR_GREEN
    health = health_evidence(facts, allocation=support4.allocation_scope(), farm_id="farm-a",
                             plot_id="plot-1", now=clock(), verified_producers_only=True)
    assert health["healthy"] is False
    assert {entry["kind"] for entry in health["unverified"]} == set(C.REQUIRED_HEALTH_KINDS)
    assert all(entry["reason"] == C.PRODUCER_UNVERIFIED for entry in health["unverified"])
    assert "f01-sensor-gateway" in C.UNVERIFIED_PRODUCERS


def test_the_relaxed_fixture_mode_is_declared_and_never_the_product_default():
    """The synthetic harness says so out loud, in one place; the accepted default is strict."""
    import inspect

    signature = inspect.signature(AlertLifecycle.__init__)
    assert signature.parameters["strict_provenance"].default is True


# --------------------------------------------------------------------------- #
# 3. exact node / farm / plot correspondence
# --------------------------------------------------------------------------- #
def test_a_node_must_correspond_to_the_assignment_it_reports_on(tmp_path):
    """The scope comes from the assignment, and a caller cannot widen or move it."""
    _, lifecycle, clock = strict(tmp_path)
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="node-1", facts=[], farm_id="farm-a", plot_id="plot-9")
    assert refused.value.code == C.SCOPE_MISMATCH
    with pytest.raises(G04Refused) as unassigned:
        lifecycle.indicator_intent(node_id="node-unknown", facts=[])
    assert unassigned.value.code == C.NODE_NOT_ASSIGNED
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["detail"]["node_scope"] == {"farm": "farm-a", "plot": "plot-1"}
    # and the assignment is authoritative over a caller who agrees: it is still the source
    agreeing = lifecycle.indicator_intent(node_id="node-1", facts=[], farm_id="farm-a",
                                          plot_id="plot-1")
    assert agreeing["detail"]["node_scope"] == {"farm": "farm-a", "plot": "plot-1"}


def test_a_revoked_assignment_stops_the_node_from_reporting(tmp_path):
    _, lifecycle, clock = strict(tmp_path)
    lifecycle.revoke_node(node_id="node-1", actor="owner-a")
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert refused.value.code == C.NODE_NOT_ASSIGNED


def test_a_fixture_node_map_is_refused_in_the_operational_mode(tmp_path):
    """Explicit isolation: the synthetic map cannot stand in for an authoritative assignment."""
    _, lifecycle, clock = strict(tmp_path, node_scopes={"node-1": ("farm-a", "plot-1")})
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert refused.value.code == C.NODE_SCOPE_UNDECLARED
    assert "fixture node map" in refused.value.detail


def test_evidence_from_two_scopes_is_not_counted_for_the_assigned_one(tmp_path):
    """Two plots' evidence cannot add up to one node's health."""
    _, lifecycle, clock = strict(tmp_path)
    mixed = support4.health_facts(now=clock()) + support4.health_facts(now=clock(), plot="plot-2")
    intent = lifecycle.indicator_intent(node_id="node-1", facts=mixed)
    health = intent["detail"]["health"]
    assert intent["colour"] != C.COLOUR_GREEN
    assert health["healthy"] is False
    # every one of the eight facts is accounted for, and none of them makes the node healthy
    assert len(health["unverified"]) + len(health["foreign"]) == len(mixed)


def test_a_plot_that_is_not_the_assigned_one_is_foreign(tmp_path):
    """The scope check compares both labels, not only the farm."""
    store = G04Store(str(tmp_path / "relaxed"), clock=support4.FakeClock())
    store.install()
    clock = support4.FakeClock()
    relaxed = support4.lifecycle(store, clock=clock)
    mixed = support4.health_facts(now=clock()) + support4.health_facts(now=clock(), plot="plot-2")
    health = health_evidence(mixed, allocation=support4.allocation_scope(), farm_id="farm-a",
                             plot_id="plot-1", now=clock())
    assert health["healthy"] is False
    assert {entry["kind"] for entry in health["foreign"]} == set(C.REQUIRED_HEALTH_KINDS)


def test_evidence_that_declares_no_scope_cannot_support_a_claim(tmp_path):
    """A fact with no scope is not in *some* scope: it is out of scope, and out of health."""
    _, lifecycle, clock = strict(tmp_path)
    facts = [ProducerFact(kind="tank_low", farm="", plot="", source_family="f01.sensor-gateway",
                          source_record_id="rec-1", source_event_id="evt-1",
                          source_state="FAULT_PRESENT", observed_at_utc=iso(clock()),
                          provenance={"producer": "f01-sensor-gateway"})]
    intent = lifecycle.indicator_intent(node_id="node-1", facts=facts)
    assert intent["colour"] != C.COLOUR_GREEN
    # the reported scope is the assignment, not the fact's empty one
    assert intent["detail"]["node_scope"] == {"farm": "farm-a", "plot": "plot-1"}
    assert intent["detail"]["health"]["healthy"] is False
    health = health_evidence(facts, allocation=support4.allocation_scope(), farm_id="farm-a",
                             plot_id="plot-1", now=clock())
    assert health["healthy"] is False
    assert health["missing"] or health["foreign"] or health["unavailable"]


def test_an_indicator_is_bound_to_the_scope_the_evidence_declares(tmp_path):
    _, lifecycle, clock = strict(tmp_path)
    intent = lifecycle.indicator_intent(node_id="node-1",
                                       facts=support4.health_facts(now=clock()))
    assert intent["detail"]["node_scope"] == {"farm": "farm-a", "plot": "plot-1"}
    assert intent["detail"]["health"]["healthy"] is False   # unverifiable producer is not health


# --------------------------------------------------------------------------- #
# 4. the claim, its absolute bound, and no delivery claim without a provider
# --------------------------------------------------------------------------- #
class _Recorder:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, notification: dict) -> dict:
        self.sent.append(notification)
        return {"outcome": C.PROVIDER_DELIVERED}


def test_a_claim_past_the_absolute_bound_is_settled_not_delivered(tmp_path):
    store, lifecycle, clock = strict(tmp_path)
    recipient(lifecycle)
    lifecycle.admit(support4.fact(observed=clock()))
    recorder = _Recorder()
    clock.advance(C.NOTIFICATION_CLAIM_TTL_S + 1)
    result = lifecycle.worker_pass(worker_id="worker-1", dispatcher=recorder)
    assert len(result["expired"]) == 1
    assert result["expired"][0]["reason"] == C.CLAIM_EXPIRED
    assert result["claimed"] == 0                    # it was never even claimed
    assert recorder.sent == []                       # and certainly never delivered
    settled = store.notifications()[0]
    assert settled["state"] == C.DELIVERY_TERMINAL_FAILED
    assert settled["terminal_reason"] == C.CLAIM_EXPIRED


def test_within_the_bound_the_claim_proceeds_normally(tmp_path):
    store, lifecycle, clock = strict(tmp_path)
    recipient(lifecycle)
    lifecycle.admit(support4.fact(observed=clock()))
    recorder = _Recorder()
    clock.advance(30)
    result = lifecycle.worker_pass(worker_id="worker-1", dispatcher=recorder)
    assert result["expired"] == []
    assert result["claimed"] == 1
    assert len(recorder.sent) == 1
    assert store.notifications()[0]["state"] == C.DELIVERY_DELIVERED


def test_no_delivery_is_claimed_without_a_configured_provider(tmp_path):
    store, lifecycle, clock = strict(tmp_path)
    recipient(lifecycle)
    lifecycle.admit(support4.fact(observed=clock()))
    result = lifecycle.worker_pass(worker_id="worker-1", dispatcher=None)
    assert result["claimed"] == 1
    assert [item["last_outcome"] for item in result["results"]] == [C.PROVIDER_UNAVAILABLE]
    assert store.notifications()[0]["state"] in C.OPEN_DELIVERY_STATES
    assert store.notifications()[0]["state"] != C.DELIVERY_DELIVERED


def test_a_revoked_recipient_is_refused_at_dispatch_not_delivered(tmp_path):
    store, lifecycle, clock = strict(tmp_path)
    recipient(lifecycle)
    lifecycle.admit(support4.fact(observed=clock()))
    lifecycle.revoke_recipient(recipient_id="rcp-a", actor="owner-a")
    recorder = _Recorder()
    result = lifecycle.worker_pass(worker_id="worker-1", dispatcher=recorder)
    assert recorder.sent == []
    assert all(item.get("last_outcome") != C.PROVIDER_DELIVERED
               for item in store.notifications()) or store.notifications() == []
    assert result["claimed"] == len(result["results"])


# --------------------------------------------------------------------------- #
# 5. critical precedence
# --------------------------------------------------------------------------- #
def test_a_critical_claim_is_dispatched_before_a_routine_one(tmp_path):
    store, lifecycle, clock = strict(tmp_path)
    recipient(lifecycle)
    lifecycle.admit(support4.fact(kind="reading_stale", event_id="evt-s2", observed=clock()))
    lifecycle.admit(support4.fact(kind="tank_low", event_id="evt-s1", observed=clock()))
    severities = {alert["alert_id"]: alert["severity"] for alert in store.alerts()}
    claimant = store.claim_due(moment=clock(), worker_id="worker-1", lease_s=C.DELIVERY_LEASE_S,
                               limit=1)
    assert len(claimant) == 1
    assert severities[claimant[0]["alert_id"]] == C.SEVERITY_S1
    assert C.FACT_SEVERITY["reading_stale"] == C.SEVERITY_S2
