"""CP02-R1: correspondence between a submitted fact and its producer's durable record.

Central reproduced two remaining bypasses:

* ``health_evidence(..., verified_producers_only=True)`` accepted a fact because its ``producer``
  label was in an allowlist, so a **complete fabricated health set** carrying
  ``g03-camera-lifecycle`` produced ``healthy=True`` with no durable reference at all;
* the operational node scope was the caller's, or a unanimous property of the caller's own facts, so
  a caller could decide which node's state they were describing.

Both are now answered by readback, not by labels:

* every health fact must be re-derivable, in full, from its producer's durable record -- the same
  kind, scope, source identity, state, availability and observation;
* a G03 receipt cannot establish an unrelated sensor-health condition, and a G02 handoff from
  another scope, kind, source or state cannot justify the submitted fact;
* a node's scope comes from a durable assignment made by an authorized device-management act;
* if the sensor producer or the assignment is unavailable, the answer is UNKNOWN / refusal, never a
  green indicator.

Fixture behaviour stays explicitly isolated: the synthetic mode is requested by name, and the
operational mode refuses a fixture node map outright.
"""
from __future__ import annotations

import os
import pathlib

import pytest

from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.facts import (ProducerFact, fact_key, g03_capture_evidence, g03_facts,
                                health_evidence, iso, parse_utc)
from services.g04.store import G04Store
from tests.g04 import _support as support4


def strict(tmp_path, *, g02_root=None, g03_root=None, clock=None, assign=True,
           permissions=None, node_id="node-1", farm="farm-a", plot="plot-1"):
    from services.g04.lifecycle import AlertLifecycle

    clock = clock or support4.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = AlertLifecycle(store, allocation=support4.allocation_scope(), clock=clock,
                               authority=support4.fixture_authority(permissions=permissions),
                               g02_root=g02_root, g03_root=g03_root, strict_provenance=True)
    if assign:
        lifecycle.assign_node(node_id=node_id, farm_id=farm, plot_id=plot, actor="owner-a")
    return store, lifecycle, clock


def fabricated_health(clock, *, producer: str, evidence: dict | None = None,
                      farm: str = "farm-a", plot: str = "plot-1") -> list[ProducerFact]:
    """A *complete* health set -- every required kind, fresh, in scope -- and nothing behind it."""
    facts = []
    for kind in C.REQUIRED_HEALTH_KINDS:
        provenance = {"producer": producer}
        if evidence is not None:
            provenance["evidence"] = dict(evidence)
        facts.append(ProducerFact(kind=kind, farm=farm, plot=plot,
                                  source_family="g03.capture", source_record_id="rec-" + kind,
                                  source_event_id="evt-" + kind, source_state="HEALTHY",
                                  observed_at_utc=iso(clock()), availability=C.FACT_AVAILABLE,
                                  provenance=provenance))
    return facts


# --------------------------------------------------------------------------- #
# 1. the label is not the evidence
# --------------------------------------------------------------------------- #
def test_a_complete_fabricated_health_set_under_a_verified_label_is_not_healthy(tmp_path):
    """Central's exact reproduction: every kind present, the right label, nothing durable."""
    store, lifecycle, clock = strict(tmp_path)
    facts = fabricated_health(clock, producer="g03-camera-lifecycle")
    intent = lifecycle.indicator_intent(node_id="node-1", facts=facts)
    health = intent["detail"]["health"]
    assert health["healthy"] is False
    assert intent["colour"] != C.COLOUR_GREEN
    assert len(health["unverified"]) == len(C.REQUIRED_HEALTH_KINDS)
    assert {entry["reason"] for entry in health["unverified"]} == {C.PRODUCER_EVIDENCE_MISMATCH}
    assert health["producer_readback"]["verified"] == []


def test_the_readback_is_what_makes_a_fact_health_not_the_allowlist(tmp_path):
    """The library-level control: without a readback, nothing is verified -- fail-closed."""
    clock = support4.FakeClock()
    facts = fabricated_health(clock, producer="g03-camera-lifecycle")
    insecure = health_evidence(facts, allocation=support4.allocation_scope(), farm_id="farm-a",
                               plot_id="plot-1", now=clock(), verified_producers_only=True)
    assert insecure["healthy"] is False
    assert len(insecure["unverified"]) == len(C.REQUIRED_HEALTH_KINDS)
    # the label is still allowlisted -- so the exclusion cannot have come from the label check
    assert "g03-camera-lifecycle" in C.VERIFIED_PRODUCERS


def test_a_real_capture_reference_does_not_turn_a_sensor_fact_into_health(tmp_path):
    """A G03 receipt attests a capture; it cannot attest a sensor condition."""
    world = support4.provision_g03(tmp_path / "g03root")
    _, lifecycle, clock = strict(tmp_path, g03_root=world["root"], assign=True)
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    facts = fabricated_health(clock, producer="g03-camera-lifecycle",
                              evidence={"capture_id": world["capture_id"]})
    intent = lifecycle.indicator_intent(node_id="node-1", facts=facts)
    assert intent["colour"] != C.COLOUR_GREEN
    assert intent["detail"]["health"]["producer_readback"]["verified"] == []
    assert intent["detail"]["health"]["unverified"]


def durable_g03_degradation(tmp_path) -> tuple[dict, list]:
    """A degradation G03 *durably recorded*, by driving G03's own worker.

    The approved runtime is **deliberately withheld** for this allocation (the supported
    ``G03Unavailable`` boundary), so G03's worker records its own terminal/degraded outcome
    rather than an inference. That is exactly the evidence G04 is allowed to read: the
    producer's own durable record, not a stage a caller asserted. Withholding it explicitly
    keeps the control about degradation instead of about whether this host has torch.
    """
    from tests.g03 import _support as g03_support

    world = support4.provision_g03(tmp_path / "g03root",
                                   predictor=g03_support.unavailable_predictor())
    world["lifecycle"].worker_pass(worker_id="g03-worker-1")
    evidence = g03_capture_evidence(world["root"], world["capture_id"])
    assert evidence["stage"] in {"UNAVAILABLE_OR_DEGRADED", "TERMINAL_FAILURE"}
    facts = g03_facts(evidence, allocation=support4.allocation_scope())
    assert facts, evidence
    return world, facts


def test_a_g03_fact_that_g03_itself_derives_is_verified(tmp_path):
    """The positive control: the same readback accepts what the durable record really says."""
    world, facts = durable_g03_degradation(tmp_path)
    clock = support4.FakeClock(start=parse_utc(facts[0].observed_at_utc))
    _, lifecycle, _ = strict(tmp_path, g03_root=world["root"], clock=clock)
    readback = lifecycle.verify_health_facts(facts, moment=clock())
    assert list(readback) == [fact_key(facts[0])]
    record = next(iter(readback.values()))
    assert record["capture_id"] == world["capture_id"]
    assert record["kind"] == facts[0].kind
    # and the operational path admits it, because it can re-derive it
    admitted = lifecycle.admit(facts[0])
    assert admitted.alert["severity"] == C.SEVERITY_S2


def test_a_fact_that_differs_from_its_durable_origin_in_any_field_is_not_verified(tmp_path):
    """Change one field of a genuine fact and the readback stops matching it."""
    world, facts = durable_g03_degradation(tmp_path)
    genuine = facts[0]
    clock = support4.FakeClock(start=parse_utc(genuine.observed_at_utc))
    _, lifecycle, _ = strict(tmp_path, g03_root=world["root"], clock=clock)
    for tweak in ({"kind": "capture_failed"}, {"source_event_id": "evt-other"},
                  {"source_state": "OTHER"}, {"availability": C.FACT_DEGRADED},
                  {"source_record_id": "capture:other"}):
        altered = ProducerFact(**{**genuine.__dict__, **tweak})
        assert lifecycle.verify_health_facts([altered], moment=clock()) == {}, tweak
    assert fact_key(genuine) != fact_key(ProducerFact(**{**genuine.__dict__,
                                                         "source_state": "OTHER"}))


# --------------------------------------------------------------------------- #
# 2. a G02 handoff justifies only the fact it actually is
# --------------------------------------------------------------------------- #
def _g02_world(tmp_path, *, recovery: bool = True):
    """A real G02 allocation, read through the accepted opener (there is no other way to read it)."""
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
    from services.g04.facts import g02_facts

    clock = support4.FakeClock()
    world = support4.provision_g02(tmp_path / "g02", moment=clock(), recovery=recovery)
    opener = ManagedSqliteOpener(campaign_id="g06-g02-readback")
    facts = g02_facts(world["root"], opener=opener, moment=clock())
    return world, facts, clock


def test_a_genuine_g02_fact_is_verified_against_the_durable_ledger(tmp_path):
    world, facts, clock = _g02_world(tmp_path)
    _, lifecycle, _ = strict(tmp_path, g02_root=world["root"], clock=clock)
    readback = lifecycle.verify_health_facts(facts, moment=clock())
    assert len(readback) == len(facts)
    assert {record["producer"] for record in readback.values()} == {"g02-durable-scheduler"}


@pytest.mark.parametrize("tweak", [{"farm": "farm-z"}, {"plot": "plot-z"},
                                   {"kind": "g02_blocked_dependency"},
                                   {"source_record_id": "job-other"},
                                   {"source_state": "SUCCEEDED"}])
def test_a_g02_fact_that_differs_from_its_handoff_is_not_verified(tmp_path, tweak):
    world, facts, clock = _g02_world(tmp_path)
    _, lifecycle, _ = strict(tmp_path, g02_root=world["root"], clock=clock)
    altered = ProducerFact(**{**facts[0].__dict__, **tweak})
    assert lifecycle.verify_health_facts([altered], moment=clock()) == {}


def test_a_g02_event_id_that_is_not_in_the_ledger_verifies_nothing(tmp_path):
    world, facts, clock = _g02_world(tmp_path)
    _, lifecycle, _ = strict(tmp_path, g02_root=world["root"], clock=clock)
    forged = ProducerFact(**{**facts[0].__dict__,
                             "provenance": {**facts[0].provenance,
                                            "evidence": {"event_id": "g02-handoff-forged"}}})
    assert lifecycle.verify_health_facts([forged], moment=clock()) == {}


# --------------------------------------------------------------------------- #
# 3. the node's scope is an authoritative assignment
# --------------------------------------------------------------------------- #
def test_an_unassigned_node_cannot_report_a_scope(tmp_path):
    store, lifecycle, clock = strict(tmp_path, assign=False)
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="node-1", facts=[],
                                   farm_id="farm-a", plot_id="plot-1")
    assert refused.value.code == C.NODE_NOT_ASSIGNED
    assert store.node_assignment("node-1") is None


def test_the_assignment_is_the_scope_even_when_the_caller_argues(tmp_path):
    _, lifecycle, clock = strict(tmp_path)
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="node-1", facts=[], farm_id="farm-z", plot_id="plot-1")
    assert refused.value.code == C.SCOPE_MISMATCH
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["detail"]["node_scope"] == {"farm": "farm-a", "plot": "plot-1"}


def test_a_caller_cannot_make_a_node_report_on_fabricated_facts_from_another_scope(tmp_path):
    _, lifecycle, clock = strict(tmp_path)
    elsewhere = fabricated_health(clock, producer="g03-camera-lifecycle", farm="farm-z")
    intent = lifecycle.indicator_intent(node_id="node-1", facts=elsewhere)
    assert intent["colour"] != C.COLOUR_GREEN
    assert intent["detail"]["node_scope"] == {"farm": "farm-a", "plot": "plot-1"}
    assert intent["detail"]["health"]["foreign"] or intent["detail"]["health"]["unverified"]


def test_assignment_is_a_device_administration_act(tmp_path):
    _, lifecycle, clock = strict(tmp_path, permissions=("alerts:read", "alerts:act"), assign=False)
    with pytest.raises(G04Refused) as refused:
        lifecycle.assign_node(node_id="node-1", farm_id="farm-a", plot_id="plot-1",
                              actor="owner-a")
    assert refused.value.code == C.AUTHORITY_NOT_HELD
    assert "device:manage" in refused.value.detail
    assert lifecycle.store.node_assignment("node-1") is None


def test_a_revocation_stops_the_node_and_is_audited(tmp_path):
    store, lifecycle, clock = strict(tmp_path)
    assert lifecycle.indicator_intent(node_id="node-1", facts=[])["detail"]["node_scope"]
    lifecycle.revoke_node(node_id="node-1", actor="owner-a")
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert refused.value.code == C.NODE_NOT_ASSIGNED
    chain = store.audit_chain()
    assert chain["intact"] is True and chain["entries"] >= 2
    connection = store.opener.managed_connection  # the accepted opener, not a private one
    assert callable(connection)


def test_an_unassigned_node_never_reports_green_even_with_a_complete_set(tmp_path):
    """Completeness is not authority: with no assignment the answer is a refusal, not UNKNOWN luck."""
    _, lifecycle, clock = strict(tmp_path, assign=False)
    facts = fabricated_health(clock, producer="g03-camera-lifecycle")
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="node-1", facts=facts)
    assert refused.value.code == C.NODE_NOT_ASSIGNED


# --------------------------------------------------------------------------- #
# 4. unavailable producer / fixture isolation
# --------------------------------------------------------------------------- #
def test_an_integrated_sensor_producer_is_absent_and_said_so(tmp_path):
    """No authoritative sensor producer exists: the indicator says UNKNOWN and names the gap."""
    _, lifecycle, clock = strict(tmp_path)
    facts = support4.health_facts(now=clock(), producer="f01-sensor-gateway")
    intent = lifecycle.indicator_intent(node_id="node-1", facts=facts)
    assert intent["colour"] == C.COLOUR_UNKNOWN
    readback = intent["detail"]["health"]["producer_readback"]
    assert readback["sensor_producer"] == C.SENSOR_PRODUCER_UNAVAILABLE
    assert readback["verified"] == []
    assert "f01-sensor-gateway" in readback["unverifiable_producers"]


def test_the_operational_mode_refuses_a_fixture_node_map(tmp_path):
    from services.g04.lifecycle import AlertLifecycle

    clock = support4.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = AlertLifecycle(store, allocation=support4.allocation_scope(), clock=clock,
                               authority=support4.fixture_authority(), strict_provenance=True,
                               node_scopes={"node-1": ("farm-a", "plot-1")})
    with pytest.raises(G04Refused) as refused:
        lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert refused.value.code == C.NODE_SCOPE_UNDECLARED
    assert "fixture node map" in refused.value.detail


def test_the_synthetic_mode_is_requested_by_name_and_still_works(tmp_path):
    """The fixture path is preserved, explicitly: relaxed provenance, declared scope, no claim."""
    clock = support4.FakeClock()
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = support4.lifecycle(store, clock=clock)
    facts = support4.health_facts(now=clock(), producer="f01-sensor-gateway")
    intent = lifecycle.indicator_intent(node_id="node-1", facts=facts)
    # the synthetic mode asks for the relaxed rule explicitly, and the response says so: a green
    # here is a statement about a fixture, never about an installation
    assert intent["detail"]["health"]["verified_producers_only"] is False
    assert intent["detail"]["health"]["producer_readback"]["verified"] == []
    assert intent["colour"] in {C.COLOUR_GREEN, C.COLOUR_UNKNOWN}
    if intent["colour"] == C.COLOUR_GREEN:
        assert lifecycle.strict_provenance is False

def test_the_same_boundary_publishes_a_real_result_when_the_qualified_runtime_is_present(tmp_path):
    """The positive counterpart: with the approved runtime actually available, G03 publishes.

    Skipped only when the qualified runtime is genuinely absent — never because it is present.
    A synthetic predictor is refused here on purpose (``require_actual=True``), so a pass means
    the approved package really executed.
    """
    from services.g03.model import load_approved_pin
    from tests.g03 import _support as g03_support

    repo_root = str(pathlib.Path(__file__).resolve().parents[2])
    try:
        pin = load_approved_pin(repo_root)
    except Exception:                                    # noqa: BLE001 - no pin, no claim
        pytest.skip("approved model pin unavailable in this checkout")
    if not pin.runtime_available:
        pytest.skip("qualified runtime absent (measured, not assumed)")

    os.makedirs(str(tmp_path), mode=0o700, exist_ok=True)
    world = g03_support.provision(tmp_path, name="allocation")
    lifecycle = g03_support.lifecycle(world, tmp_path, require_actual=True, name="g03-real")
    captured = lifecycle.ingest(binding=world["binding"], raw_bytes=g03_support.jpeg_bytes())
    lifecycle.worker_pass(worker_id="g03-worker-real")
    evidence = g03_capture_evidence(os.path.join(str(tmp_path), "g03-real", "state"),
                                    captured["capture_id"])
    assert evidence["stage"] == "RESULT_AVAILABLE", evidence
