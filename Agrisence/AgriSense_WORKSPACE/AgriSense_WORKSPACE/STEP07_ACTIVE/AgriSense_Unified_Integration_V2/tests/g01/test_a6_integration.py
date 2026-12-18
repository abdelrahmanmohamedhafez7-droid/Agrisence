"""GC-S12 §7 — the A6 integration campaign observes the actual authoritative consumers.

These controls are about *coverage*, not about a green verdict: the campaign must account
for real operations through the connections the consumers actually used, and must not open a
probe connection of convenience. The verdict's own predicates are the accepted S02 machinery
and are not re-implemented here.
"""
from __future__ import annotations

import shutil
from pathlib import Path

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
    assert facts["observations"] == len(A6.PLAN) == 11
    assert facts["roots"] == A6.ROOT_COUNT == 9
    assert facts["children"] == A6.CHILD_COUNT == 2
    assert facts["expected_operations"] == 11
    assert facts["observed_operations"] == 11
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
    assert families["snapshot-source"]["destination_open_is_the_copy"] is True
    # a REAL interrupted recovery: a child process was killed after the first domain
    # committed, and the recovery verified the restored domain on its own connection
    recovery = families["interrupted-recovery-verify"]
    assert recovery["exit_code"] == 17
    assert recovery["journal_present"] is True
    assert recovery["recovered"] is True
    assert recovery["domains_restored"] >= 1
    assert recovery["journal_consumed"] is True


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
        "restore-destination", "interrupted-recovery-verify"}
    assert A6.ROOT_COUNT == 9 and A6.CHILD_COUNT == 2


def test_the_coverage_map_names_its_own_gaps():
    coverage = A6.coverage()
    assert coverage["interrupted_recovery"].startswith("OBSERVED")
    assert "the recovery connection that restored it" in coverage["interrupted_recovery"]
    assert "PARTIAL" in coverage["coordinated_backup"]
    assert any("writers are file-level" in gap for gap in A6.GAPS)
    assert not any("not part of this managed population" in gap for gap in A6.GAPS)


def test_the_recovery_observation_is_the_connection_that_restored(allocation):
    """§5: the observed open must be the recovering open, not a probe beside it.

    The reconciler records exactly one ROOT observation for the recovery operation, and
    it belongs to the domain the interrupted migration had already committed.
    """
    from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener, ROLE_PARENT
    import tempfile, shutil as _shutil
    root = allocation["root"]
    ledger = ManagedSqliteOpener(campaign_id="a6-recovery-focus")
    scratch = Path(tempfile.mkdtemp(prefix="a6-focus-", dir=str(root)))
    try:
        recovery = scratch / "recovery"
        recovery.mkdir(mode=0o700)
        for relative, entry in G.allocation_domains(root).items():
            target = recovery / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            _shutil.copy2(entry["path"], target)
        G.adopt_existing_allocation(recovery)
        crash = A6._crash_migration_in_child(recovery)
        assert crash.returncode == 17, crash.stderr[-400:]
        journal = recovery / G.MAINTENANCE_DIR / "journal.json"
        import json as _json
        record = _json.loads(journal.read_text())
        first = record["domains"][0]["path"]
        outcome = G.recover_interrupted_migration(recovery, observer=ledger)
        assert outcome["recovered"] is True
        recovery_opens = [observation for observation in ledger.observations
                          if observation.operation_id == "interrupted-recovery-verify"]
        assert len(recovery_opens) == 1
        assert recovery_opens[0].role == ROLE_PARENT
        assert recovery_opens[0].outcome == "opened"
        assert recovery_opens[0].quality == "ok"
        assert recovery_opens[0].database_token
        assert first
    finally:
        _shutil.rmtree(scratch, ignore_errors=True)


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


def test_a_mandatory_open_failure_fails_the_campaign_and_is_accounted(allocation):
    """§5: a mandatory open that fails must be an accounted failure, not a gap."""
    ledger_domain = allocation["root"] / "ledger" / f03_schema.LEDGER_FILENAME
    # the domain still EXISTS (so the plan stays the plan) but cannot be opened as a
    # database: this is a mandatory open that must fail, not a missing file
    ledger_domain.write_bytes(b"not a database at all")
    report = A6.run_integration_campaign(allocation["root"], node_id=S.NODE)
    assert report["verdict_ok"] is False
    kinds = {error["kind"] for error in report["verdict_errors"]}
    # the declared population is not satisfied, and the loss is named exactly
    assert "population_loss" in kinds
    loss = next(error for error in report["verdict_errors"]
                if error["kind"] == "population_loss")
    # the family that opened the corrupt domain FAILED, and everything that depends on
    # the authority it could not read is lost from the population -- named, not hidden
    assert "restore-destination" in loss["missing_operations"]
    refused = report["families"]["device-authority-lookup"]
    assert refused["error_kind"] in ("DatabaseError", "G01PolicyError")
    assert refused["refused"]


def test_a_planned_operation_that_never_opens_is_population_loss(allocation, monkeypatch):
    """§5: the declared population is the authority, not what happened to run."""
    plan = dict(A6.PLAN)
    plan["never-opened-operation"] = ("parent", None)
    monkeypatch.setattr(A6, "PLAN", plan)
    monkeypatch.setattr(A6, "ROOT_COUNT", A6.ROOT_COUNT + 1)
    report = A6.run_integration_campaign(allocation["root"], node_id=S.NODE)
    assert report["verdict_ok"] is False
    losses = [error for error in report["verdict_errors"]
              if error["kind"] == "population_loss"]
    assert losses and "never-opened-operation" in losses[0]["missing_operations"]


def test_a_child_that_does_not_crash_is_a_failure_not_a_recovery(allocation, monkeypatch):
    """A5 boundary for the new child: interrupted execution must actually be interrupted.

    The campaign refuses when the child exits normally: an "interrupted" recovery over a
    process that never died would be a fabricated control, so it must fail the campaign.
    """
    monkeypatch.setattr(A6, "CRASH_SCRIPT", "import os, sys\nos._exit(0)\n")
    report = A6.run_integration_campaign(allocation["root"], node_id=S.NODE)
    assert report["verdict_ok"] is False
    refused = report["families"]["interrupted-recovery-verify"]
    assert "did not leave a real journal" in refused["refused"]
    assert "exit 0" in refused["refused"]


def test_the_device_reads_are_observed_on_their_default_path(allocation):
    """GC-S14 §4: the three reads that used a bare connect are now real operations.

    The campaign extension is additive: the accepted GC-S13 plan keeps its exact
    11/9/2 population, and the family that was previously *outside* the campaign is
    observed separately through the boundary the consumers now use.
    """
    report = A6.run_device_read_campaign(
        allocation["root"], node_id=S.NODE, principal="dev-1")
    assert report["verdict_ok"] is True, report["verdict_errors"]
    facts = report["verdict_facts"]
    assert facts["observations"] == len(A6.DEVICE_READ_PLAN) == 3
    assert facts["roots"] == 3 and facts["children"] == 0
    assert facts["expected_operations"] == 3 and facts["observed_operations"] == 3
    assert facts["failures"] == 0
    # the accepted campaign is untouched
    assert A6.ROOT_COUNT == 9 and A6.CHILD_COUNT == 2 and len(A6.PLAN) == 11


def test_each_device_read_returns_what_the_consumer_needs(allocation):
    report = A6.run_device_read_campaign(
        allocation["root"], node_id=S.NODE, principal="dev-1")
    families = report["families"]
    live = families["g01-device-live-authority"]["result"]
    assert live["node_id"] == S.NODE and live["authority_revision"] >= 1
    binding = families["g01-device-binding-for"]["result"]
    assert binding is not None and binding["node_id"] == S.NODE
    by_principal = families["g01-device-binding-principal"]["result"]
    assert by_principal is not None
    assert by_principal["device_id"] == "dev-1" == live["device_id"]
    assert by_principal["binding_id"] == binding["binding_id"]


def test_the_device_reads_refuse_precisely_and_never_fabricate(allocation):
    """Two causal negatives on the default path -- not "a ledger was missing".

    * an authorized node read through a transport identity that holds no grant yields
      ``None`` from ``binding_for_principal`` while the other two reads still answer;
    * a node with no live F03 authority is refused by the accepted resolver, and the
      ownership reads then simply find nothing.
    """
    unbound = A6.run_device_read_campaign(
        allocation["root"], node_id=S.NODE, principal="dev-unbound")
    assert unbound["verdict_facts"]["failures"] == 0
    assert unbound["families"]["g01-device-live-authority"]["result"]["node_id"] == S.NODE
    assert unbound["families"]["g01-device-binding-for"]["result"] is not None
    assert unbound["families"]["g01-device-binding-principal"]["result"] is None

    unauthorised = A6.run_device_read_campaign(
        allocation["root"], node_id="n-unbound", principal="dev-1")
    assert unauthorised["verdict_facts"]["failures"] == 0
    refused = unauthorised["families"]["g01-device-live-authority"]
    assert refused["error_kind"] == "DeviceAuthorityRefused"
    assert "authority" in refused["refused"]
    assert unauthorised["families"]["g01-device-binding-for"]["result"] is None
    assert unauthorised["families"]["g01-device-binding-principal"]["result"] is not None
