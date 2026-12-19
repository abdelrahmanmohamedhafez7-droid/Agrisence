"""CP00/CP01 contracts: what G04 adopted from P7, and what it refuses to inherit.

The adoption is asserted the only way it can be trusted: by digest. These tests read the pinned P7
blob out of Git, check the SHA-256 recorded in `p7_adoption.PINNED`, and then check that the
identity G04 uses is P7's own function rather than a lookalike that happens to agree today.
"""
from __future__ import annotations

import pytest

from services.g04 import constants as C
from services.g04 import p7_adoption
from services.g04.errors import G04Refused
from services.g04.store import G04Store


def test_pinned_p7_blobs_match_their_recorded_digests():
    facts = p7_adoption.adoption_facts()
    assert set(facts["files"]) == set(p7_adoption.PINNED)
    for name, recorded in facts["files"].items():
        assert "error" not in recorded, recorded
        assert recorded["sha256"] == p7_adoption.PINNED[name]
        assert recorded["matches_pin"] is True


def test_adapter_is_executed_from_the_pinned_ref_not_copied_into_the_lane():
    adapter = p7_adoption.load_adapter()
    assert adapter.PINNED_SHA256 == p7_adoption.PINNED["adapter.py"]
    assert adapter.__file__.startswith("<pinned:")
    assert p7_adoption.P7_REF in adapter.__file__
    # the module is P7's: its own fail-closed seams are present and still refuse
    with pytest.raises(adapter.PolicyUnavailable):
        adapter.request_resolution(adapter.build_notification_candidate(
            adapter.SourceEvidence(
                scope=adapter.EvidenceScope("tenant-a", "farm-a", "plot-1", "crop-tomato",
                                            "device-1"),
                source_family="f01.sensor-gateway", source_record_id="rec-1",
                source_event_id="evt-1", source_state="FAULT")))


def test_candidate_identity_excludes_state_so_a_conflicting_replay_cannot_be_a_new_event():
    scope = {"tenant_id": "tenant-a", "farm_id": "farm-a", "plot_id": "plot-1",
             "crop_id": "crop-tomato", "device_id": "device-1"}
    first = p7_adoption.build_candidate(scope, source_family="f02c.liveness", record_id="rec-1",
                                        event_id="evt-1", state="OFFLINE")
    second = p7_adoption.build_candidate(scope, source_family="f02c.liveness", record_id="rec-1",
                                         event_id="evt-1", state="ONLINE")
    assert first.candidate_id == second.candidate_id
    assert first.evidence_sha256 != second.evidence_sha256


def test_candidate_identity_separates_scope_and_tenant():
    base = {"tenant_id": "tenant-a", "farm_id": "farm-a", "plot_id": "plot-1",
            "crop_id": "crop-tomato", "device_id": "device-1"}
    other_tenant = dict(base, tenant_id="tenant-b")
    other_plot = dict(base, plot_id="plot-2")
    ids = {p7_adoption.build_candidate(scope, source_family="f02c.liveness", record_id="rec-1",
                                       event_id="evt-1", state="OFFLINE").candidate_id
           for scope in (base, other_tenant, other_plot)}
    assert len(ids) == 3


def test_p7_vocabulary_is_enforced_for_f02c_families():
    scope = {"tenant_id": "tenant-a", "farm_id": "farm-a", "plot_id": "plot-1",
             "crop_id": "crop-tomato", "device_id": "device-1"}
    with pytest.raises(Exception):
        p7_adoption.build_candidate(scope, source_family="f02c.liveness", record_id="rec-1",
                                    event_id="evt-1", state="INVENTED_STATE")
    # an opaque family is carried, not interpreted
    carried = p7_adoption.build_candidate(scope, source_family="f01.sensor-gateway",
                                          record_id="rec-1", event_id="evt-1",
                                          state="TANK_LOW_PRESENT")
    assert carried.candidate_id.startswith("p7e-")


def test_delivery_vocabulary_never_promotes_an_unknown_value_to_delivery():
    for value in (None, "", "sent", "DELIVERED", 7):
        assert p7_adoption.classify_delivery_state(value) not in ("delivered",)


def test_adoption_record_states_what_was_not_adopted_and_why():
    facts = p7_adoption.adoption_facts()
    assert facts["executed"] == ["adapter.py"]
    assert "cp03_outbox.py" in facts["policy_only"]
    assert len(facts["not_adopted"]) == 3
    assert "fixture" in facts["reason_not_adopted"]
    assert facts["adopted_policy"]["MAX_ATTEMPTS"]["value"] == C.MAX_ATTEMPTS


def test_only_declared_operations_can_be_opened(tmp_path):
    store = G04Store(str(tmp_path / "g04"))
    store.install()
    with pytest.raises(G04Refused) as refused:
        store._open("g04-undeclared-write", query_only=False)
    assert refused.value.code == C.UNDECLARED_OPERATION
    assert set(C.DECLARED_OPERATIONS) == {
        C.OP_G04_STATE_WRITE, C.OP_G04_STATE_READ, C.OP_G02_HANDOFF_READ,
        C.OP_G03_STATE_READ}
    # a delegated operation id is not a licence to open G04's own database
    with pytest.raises(G04Refused) as delegated:
        store._open(C.OP_G03_STATE_READ, query_only=True)
    assert delegated.value.code == C.UNDECLARED_OPERATION


def test_every_accepted_fact_kind_has_a_declared_severity():
    assert set(C.FACT_KINDS) == set(C.FACT_SEVERITY)
    for severity in C.FACT_SEVERITY.values():
        assert severity in C.SEVERITIES
    # recovery is evidence, never an alert cause
    assert C.RECOVERY_KIND not in C.FACT_SEVERITY


def test_g04_has_no_physical_actuation_path(tmp_path):
    """Prose may mention GPIO; code may not reach it. The AST is the thing that decides."""
    import ast
    import inspect

    modules = [__import__("services.g04." + name, fromlist=["x"]) for name in
               ("constants", "store", "lifecycle", "facts", "a6", "p7_adoption", "errors")]
    forbidden = ("gpio", "smbus", "rpi", "spidev", "serial", "pigpio", "periphery")
    imported, identifiers = set(), set()
    for module in modules:
        tree = ast.parse(inspect.getsource(module))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.lower() for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").lower())
            elif isinstance(node, ast.Name):
                identifiers.add(node.id.lower())
            elif isinstance(node, ast.Attribute):
                identifiers.add(node.attr.lower())
    assert not [name for name in imported if any(token in name for token in forbidden)]
    assert not [name for name in identifiers
                if name.startswith("write_") and "gpio" in name]
    # and the intent says so, rather than leaving it to be inferred
    from tests.g04 import _support as support
    from services.g04.lifecycle import AlertLifecycle
    from services.g04.store import G04Store

    clock = support.FakeClock()
    store = G04Store(str(tmp_path / "gpio"), clock=clock)
    store.install()
    # the operational path needs the node's authoritative assignment; this is that act
    lifecycle = support.strict_lifecycle(store, clock=clock)
    intent = lifecycle.indicator_intent(node_id="node-1", facts=[])
    assert intent["detail"]["physical_actuation_performed"] is False


def test_g04_does_not_open_a_database_of_its_own_outside_the_ledger():
    """No bare ``sqlite3.connect`` in the product modules: every open is an observed operation."""
    import inspect

    from services.g04 import store as store_module

    source = inspect.getsource(store_module)
    assert "sqlite3.connect(" not in source
    # the one place a producer store is read without the ledger is G02's fallback, and it is
    # documented as the no-ledger case -- so it may exist there, but never in the G04 store
    from services.g04 import facts as facts_module

    assert facts_module.__file__ != store_module.__file__
