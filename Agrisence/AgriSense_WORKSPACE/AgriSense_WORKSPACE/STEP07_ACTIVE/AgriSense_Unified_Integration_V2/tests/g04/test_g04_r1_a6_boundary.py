"""R1.4 focused controls -- no uninstrumented producer read, and one reconciled population.

The S01 `facts.g02_handoff_events` fell back to a raw ``sqlite3.connect`` when no opener was
supplied. That is an authoritative producer read the A6 census could never see. These controls
assert the boundary: the fallback is gone, a missing managed opener is a refusal, and a lifecycle
constructed without an explicit opener still routes every open through the accepted instrumentation.
"""
from __future__ import annotations

import ast
import inspect
import os

import pytest

from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.facts import g02_handoff_events, g03_capture_evidence
from services.g04.store import G04Store
from tests.g04 import _support as support


def g04_modules():
    import services.g04.a6 as a6
    import services.g04.authority as authority
    import services.g04.constants as constants
    import services.g04.errors as errors
    import services.g04.facts as facts
    import services.g04.lifecycle as lifecycle
    import services.g04.p7_adoption as p7_adoption
    import services.g04.store as store

    return [constants, errors, facts, store, lifecycle, a6, p7_adoption, authority]


def test_no_g04_module_opens_a_database_outside_instrumentation():
    for module in g04_modules():
        tree = ast.parse(inspect.getsource(module))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "connect":
                base = node.value
                assert not (isinstance(base, ast.Name) and base.id == "sqlite3"), (
                    f"{module.__name__} opens a database with sqlite3.connect")


def test_reading_g02_without_the_managed_opener_is_refused(tmp_path):
    g02 = support.provision_g02(tmp_path / "g02", moment=support.FakeClock()())
    with pytest.raises(G04Refused) as refused:
        g02_handoff_events(g02["root"])
    assert refused.value.code == C.EVIDENCE_NOT_DURABLE
    # the same read with the accepted opener works, and is observed
    opener = ManagedSqliteOpener(campaign_id="g04-r1-boundary")
    read = g02_handoff_events(g02["root"], opener=opener)
    assert read["available"] is True
    assert [o.operation_id for o in opener.observations] == [C.OP_G02_HANDOFF_READ]


def test_a_lifecycle_without_an_explicit_opener_still_uses_the_accepted_one(tmp_path):
    clock = support.FakeClock()
    g02 = support.provision_g02(tmp_path / "g02", moment=clock())
    store = G04Store(str(tmp_path / "g04"), clock=clock)
    store.install()
    lifecycle = support.lifecycle(store, clock=clock, g02_root=g02["root"])
    lifecycle.register_recipient(recipient_id="rcp-a", principal_id="operator-a",
                                 farm_id="farm-a", plot_id="plot-1", actor="owner-a")
    lifecycle.admit_g02(g02["root"])
    observed = [o.operation_id for o in store.opener.observations]
    assert C.OP_G02_HANDOFF_READ in observed, observed
    assert store.alerts(), "the consumption still produced alerts"


def test_g03_reads_are_visible_in_the_delegated_class(tmp_path):
    world = support.provision_g03(tmp_path / "g03root")
    opener = ManagedSqliteOpener(campaign_id="g04-r1-g03-boundary")
    evidence = g03_capture_evidence(world["root"], world["capture_id"], opener=opener)
    assert evidence["stage"]
    operations = {o.operation_id for o in opener.observations}
    assert operations == {"g03-state-read"}, operations


def test_the_declared_population_includes_every_delegated_operation():
    from services.g04.a6 import G04_DELEGATED_PLAN, G04_STORE_PLAN, g04_population_sources

    sources = g04_population_sources()
    assert set(sources["declared_operation_ids"]) == set(G04_STORE_PLAN) | set(G04_DELEGATED_PLAN)
    assert set(sources["declared_operation_ids"]) == set(C.DECLARED_OPERATIONS)
    assert sources["excluded"] == {}, "G04 has no byte store; it declares no excluded class"
