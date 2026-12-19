"""GC-G03-S03-R1 / item 2 -- the A6 reconciliation, across one shared campaign ledger.

Central accepted ``ManagedSqliteOpener`` and accepted the CP02 lifecycle, but refused the CP02
*operation report*: it reconciled local observer names, which proves only that G03 called its own
callback. These controls assert the correspondence Central asked for -- declared operations
against the accepted instrumentation's actual observations, attestations, roots, children and
failures, for the G02 request reads, the G03 state reads/writes and the delegated G01 ordering
guard, all in one population.

Two of the controls are deliberately negative. A reconciliation that cannot fail is not a
reconciliation: the fourth control under-declares the population and requires the accepted
reconciler to refuse it, and the third declares a byte-store operation as if it were a SQLite
open and requires the reconciler to report the declared population as lost. That is what makes
"a byte-store scan is not an open" a checkable fact rather than a sentence in a report.
"""
from __future__ import annotations

import pytest

from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener, qualify_campaign
from services.g03.a6_campaign import (G03_BYTE_STORE_OPERATIONS, G03_CAMPAIGN_OPENS,
                                      G03_DELEGATED_PLAN, G03_STORE_PLAN, run_g03_campaign)
from services.g03.constants import OP_G03_OBJECT_SCAN, OP_G03_STATE_WRITE, UNDECLARED_OPERATION
from services.g03.errors import G03Refused
from tests.g03 import _support as S


@pytest.fixture(scope="module")
def campaign(tmp_path_factory):
    """One campaign, run once: the population is a durable fact, not a per-test convenience."""
    tmp_path = tmp_path_factory.mktemp("a6-campaign")
    world = S.provision(tmp_path)
    return run_g03_campaign(allocation=world["root"], g03_root=str(tmp_path / "g03"),
                            binding=world["binding"], raw_bytes=S.jpeg_bytes())


def test_one_shared_ledger_reconciles_every_authoritative_open(campaign):
    assert campaign["verdict_ok"] is True, campaign["verdict_errors"]
    assert campaign["verdict_errors"] == []
    # declared BEFORE execution, and the run met the declaration exactly
    assert campaign["campaign_opens_declared"] == G03_CAMPAIGN_OPENS
    assert campaign["campaign_opens_observed"] == G03_CAMPAIGN_OPENS
    facts = campaign["verdict_facts"]
    assert facts["roots"] == G03_CAMPAIGN_OPENS
    assert facts["children"] == 0
    # an opened connection is attested, so the population is not merely counted
    assert facts["attestations"] == facts["observations"] == G03_CAMPAIGN_OPENS
    assert facts["failures"] == 0 and campaign["failures"] == []
    assert campaign["stage_failures"] == []
    assert campaign["undeclared_observed"] == []
    # every observed operation was declared, and every declared operation was observed
    assert set(campaign["observed_by_operation"]) == (set(G03_STORE_PLAN)
                                                      | set(G03_DELEGATED_PLAN))


def test_the_population_covers_the_consumer_reads_and_the_delegated_guard(campaign):
    delegated = campaign["delegated_class_observed"]
    # G03 reads G02's camera request through the shared ledger -- the consumer read is not
    # quietly outside the population
    assert delegated["g03-g02-camera-request-read"] >= 1
    # and the ordering guard's own open of the G01 authority store is declared, delegated and
    # observed: four times, once per protected effect plus the campaign's own held guard
    assert delegated["g01-admission-ordering"] == 4
    reconciled = campaign["reconciled_class_observed"]
    assert reconciled["g03-state-write"] >= 1 and reconciled["g03-state-read"] >= 1
    assert campaign["guard"]["held"] is True
    assert campaign["guard"]["record"]["released"] is True
    assert campaign["guard"]["record"]["database_basename"] == "authority.sqlite3"


def test_a_byte_store_scan_is_observed_but_is_never_a_sqlite_open(campaign):
    # the byte store ran, and its operations are visible in the observer trace
    assert OP_G03_OBJECT_SCAN in campaign["observer_trace_operations"]
    assert set(campaign["observer_trace_operations"]) & set(G03_BYTE_STORE_OPERATIONS)
    # ... and none of them is in the reconciled SQLite population
    assert campaign["byte_store_operations_in_population"] == []
    assert campaign["byte_store_counted_as_sqlite_open"] is False
    assert not (set(campaign["observed_by_operation"]) & set(G03_BYTE_STORE_OPERATIONS))

    # a byte-store operation declared as an open is a population LOSS, which is the refusal
    # that keeps the census honest
    ledger = ManagedSqliteOpener(campaign_id="g03-a6-byte-store-control")
    expected = ledger.declare_expected(operation_ids={OP_G03_STATE_WRITE, OP_G03_OBJECT_SCAN},
                                       root_count=1, child_count=0)
    ledger.open(":memory:", operation_id=OP_G03_STATE_WRITE)
    verdict = qualify_campaign(ledger, expected=expected)
    assert verdict.ok is False
    assert "population_loss" in {error["kind"] for error in verdict.errors}


def test_the_reconciler_refuses_a_population_that_does_not_conserve(campaign):
    """Under-declaring the real population must be refused, not rounded up to a pass."""
    ledger = ManagedSqliteOpener(campaign_id=campaign["campaign_id"])
    expected = ledger.declare_expected(operation_ids={OP_G03_STATE_WRITE},
                                       root_count=1, child_count=0)
    ledger.open(":memory:", operation_id=OP_G03_STATE_WRITE)
    declared_short = ledger.declare_expected(operation_ids={OP_G03_STATE_WRITE},
                                             root_count=2, child_count=0)
    verdict = qualify_campaign(ledger, expected=declared_short)
    assert verdict.ok is False
    assert "population_conservation" in {error["kind"] for error in verdict.errors}
    # and the same ledger reconciles when the declaration matches what happened
    assert qualify_campaign(ledger, expected=expected).ok is True


def test_an_operation_that_is_not_declared_cannot_open_the_store(tmp_path):
    """The population cannot grow behind the declaration's back."""
    from services.g03.store import G03Store

    ledger = ManagedSqliteOpener(campaign_id="g03-a6-undeclared-control")
    store = G03Store(str(tmp_path / "state"), opener=ledger)
    store.install()
    before = len(ledger.observations)
    with pytest.raises(G03Refused) as refused:
        with store._open("g03-not-a-declared-operation", query_only=True):  # noqa: SLF001
            pass
    assert refused.value.code == UNDECLARED_OPERATION
    assert len(ledger.observations) == before
