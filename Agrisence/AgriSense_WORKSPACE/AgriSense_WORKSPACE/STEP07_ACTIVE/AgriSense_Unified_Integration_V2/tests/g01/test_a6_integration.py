"""GC-S12 §7 — the A6 integration campaign observes the actual authoritative consumers.

These controls are about *coverage*, not about a green verdict: the campaign must account
for real operations through the connections the consumers actually used, and must not open a
probe connection of convenience. The verdict's own predicates are the accepted S02 machinery
and are not re-implemented here.
"""
from __future__ import annotations

import shutil

import pytest

import services.g01.a6_integration as A6
import services.g01.storage_adoption as G
from iot import f03_schema
import tests.f04_test_support as S


@pytest.fixture()
def allocation(tmp_path, monkeypatch):
    token = "s12-a6-bootstrap-token-0001"
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", token)
    subject = G.build_representative_subject("moving")
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    shutil.copy2(subject["db_path"], root / "app_state.sqlite3")
    G.adopt_existing_allocation(root)
    from services.g01.identity import G01Authority
    authority = G01Authority(str(root / "authority.sqlite3"))
    authority.bootstrap_owner(username="owner", password="owner-strong-password",
                              authority_token=token)
    S.provision_f02(root)
    assignment = S.f03_assignment(root / "ledger")
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection)
    # the accepted device authority ledger is the F03 ledger; the binding tool resolves
    # the live authority through it, so a grant can only exist over a real one
    monkeypatch.setenv("AGRISENCE_DEVICE_AUTHORITY_DB",
                       str(root / "ledger" / f03_schema.LEDGER_FILENAME))
    # the application authority resolves through the same provisioned allocation
    monkeypatch.setenv("AGRISENCE_G01_DB", str(root / "authority.sqlite3"))
    from services.g01 import api_scope, device_authority
    api_scope.reset_authority()
    actor = authority.resolve_session(authority.authenticate("owner",
                                                             "owner-strong-password"))
    device_authority.grant_binding(actor, node_id=S.NODE, farm=S.FARM, plot=None)
    return {"root": root, "authority": authority}


def test_the_campaign_reconciles_the_real_population(allocation):
    report = A6.run_integration_campaign(allocation["root"], node_id=S.NODE)
    assert report["verdict_ok"] is True, report["verdict_errors"]
    facts = report["verdict_facts"]
    assert facts["observations"] == len(A6.PLAN) == 10
    assert facts["roots"] == A6.ROOT_COUNT == 8
    assert facts["children"] == A6.CHILD_COUNT == 2
    assert facts["expected_operations"] == 10
    assert facts["observed_operations"] == 10
    assert facts["failures"] == 0


def test_every_covered_family_reports_a_real_result(allocation):
    report = A6.run_integration_campaign(allocation["root"], node_id=S.NODE)
    families = report["families"]
    assert families["g01-identity-ownership"]["users"] >= 1
    assert families["g01-identity-ownership"]["ownership_binding_found"] is True
    assert families["device-authority-lookup"]["resolved"] is True
    assert families["device-authority-lookup"]["node_id"] == S.NODE
    assert families["device-ownership-lookup"]["binding_found"] is True
    assert families["migration-inventory"]["family"]
    assert families["migration-verification"]["digest_verified"] is True
    assert families["snapshot-source"]["tables_in_snapshot"] > 0
    assert families["backup-source"]["domain_count"] >= 3
    assert families["restore-destination"]["integrity_ok"] is True
    assert families["restore-destination"]["authority_activated"] is False


def test_the_snapshot_destination_is_a_real_child_of_the_source(allocation):
    """The parent/child pair is what makes a destination open attributable."""
    from services.g01.sqlite_open_reconciliation import (
        ManagedSqliteOpener, reconcile)  # noqa: F401  (documented boundary)
    report = A6.run_integration_campaign(allocation["root"], node_id=S.NODE)
    plan = report["plan"]
    assert plan["snapshot-destination"][0] == "child"
    assert plan["snapshot-destination"][1] == "snapshot-source"
    assert plan["backup-destination"][1] == "backup-source"


def test_the_campaign_declares_its_plan_before_running(allocation):
    """A verdict cannot be satisfied by whatever happened to be observed."""
    assert set(A6.PLAN) == {
        "g01-identity-ownership", "device-authority-lookup", "device-ownership-lookup",
        "migration-inventory", "migration-verification", "snapshot-source",
        "snapshot-destination", "backup-source", "backup-destination",
        "restore-destination"}
    assert A6.ROOT_COUNT == 8 and A6.CHILD_COUNT == 2


def test_the_coverage_map_names_its_own_gaps():
    coverage = A6.coverage()
    assert "NOT_COVERED" in coverage["interrupted_recovery"]
    assert "PARTIAL" in coverage["coordinated_backup"]
    assert any("interrupted recovery" in gap for gap in A6.GAPS)


def test_a_refused_family_is_an_accounted_failure_not_a_silent_gap(allocation):
    """If the allocation is under maintenance the campaign cannot pass vacuously."""
    import json, os
    lock_dir = allocation["root"] / G.MAINTENANCE_DIR
    lock_dir.mkdir(mode=0o700, exist_ok=True)
    # a malformed claim fails closed, so the very first family open is refused
    (lock_dir / G.LOCK_NAME).write_text("{not-json")
    report = A6.run_integration_campaign(allocation["root"], node_id=S.NODE)
    assert report["verdict_ok"] is False
    kinds = {error["kind"] for error in report["verdict_errors"]}
    assert "stage_failure" in kinds or "population_loss" in kinds
    assert report["verdict_facts"]["observed_operations"] < len(A6.PLAN)
    (lock_dir / G.LOCK_NAME).unlink()
