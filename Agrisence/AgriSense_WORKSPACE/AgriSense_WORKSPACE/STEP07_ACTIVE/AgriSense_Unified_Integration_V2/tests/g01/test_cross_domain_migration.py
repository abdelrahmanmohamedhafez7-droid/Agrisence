"""GC-S08 §3 — coordinated cross-domain migration on one real allocation.

Two authoritative domains live in one private allocation: the application store
(P5-imported migration primitive) and the G01 authority (its own additive schema).
Neither `user_version` is written by the other domain, neither file is merged into
the other, and a failure in either domain restores every file.

The device-trust population is real: an F02 registry node and an F03 live
authority are provisioned through the accepted builders, and a G01 ownership
binding is granted, so conservation is asserted over device trust and revocation
rather than over empty tables.
"""
from __future__ import annotations

import os
import shutil
import sqlite3

import pytest

import services.g01.storage_adoption as G
from iot import f03_schema
import tests.f04_test_support as S


def _counts(path):
    with sqlite3.connect(path) as connection:
        names = [r[0] for r in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {name: connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                for name in names}


def _version(path):
    with sqlite3.connect(path) as connection:
        return connection.execute("PRAGMA user_version").fetchone()[0]


@pytest.fixture()
def allocation(tmp_path, monkeypatch):
    """One disposable allocation holding a nonempty app store and an authority."""
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", "s08-bootstrap-token-00000001")
    subject = G.build_representative_subject("moving")
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    shutil.copy2(subject["db_path"], root / "app_state.sqlite3")
    G.adopt_existing_allocation(root)
    from services.g01.identity import G01Authority
    authority = G01Authority(str(root / "authority.sqlite3"))
    authority.bootstrap_owner(username="owner", password="owner-strong-password",
                              authority_token="s08-bootstrap-token-00000001")
    # real device trust: F02 registry + F03 live authority + G01 ownership binding
    f02_root = S.provision_f02(root)
    assignment = S.f03_assignment(root / "ledger")
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection)
    actor = authority.resolve_session(authority.authenticate("owner", "owner-strong-password"))
    from services.g01 import api_scope
    previous = os.environ.get("AGRISENCE_G01_DB")
    os.environ["AGRISENCE_G01_DB"] = str(root / "authority.sqlite3")
    api_scope.reset_authority()
    try:
        from services.g01 import device_authority
        os.environ["AGRISENCE_DEVICE_AUTHORITY_DB"] = str(
            root / "ledger" / f03_schema.LEDGER_FILENAME)
        device_authority.grant_binding(actor, node_id=S.NODE, farm=S.FARM, plot=S.PLOT)
    finally:
        api_scope.reset_authority()
        if previous is None:
            os.environ.pop("AGRISENCE_G01_DB", None)
        else:
            os.environ["AGRISENCE_G01_DB"] = previous
    return {"root": root, "f02_root": f02_root,
            "app": root / "app_state.sqlite3", "authority": root / "authority.sqlite3"}


def test_allocation_gate_refuses_a_configured_database(allocation, tmp_path):
    """An arbitrary existing database is never a migration subject."""
    outsider = tmp_path / "configured.sqlite3"
    shutil.copy2(allocation["app"], outsider)
    with pytest.raises(G.G01PolicyError):
        G.assert_disposable_subject(outsider)


def test_cross_domain_migration_preserves_both_domains(allocation):
    before = G.cross_domain_state(allocation["root"])
    result = G.migrate_allocation(allocation["root"])
    after = G.cross_domain_state(allocation["root"])
    assert set(result["domains"]) >= {"app_state.sqlite3", "authority.sqlite3"}
    # the device domains participate in the inventory and are explicitly unchanged
    for name, entry in result["domains"].items():
        if name not in ("app_state.sqlite3", "authority.sqlite3"):
            assert entry["participated"] == "UNCHANGED_BY_DESIGN"
    # the application domain migrates in its own version domain
    assert result["domains"]["app_state.sqlite3"]["version_after"] >= before["app_state.sqlite3"]["user_version"]
    # the authority domain keeps its own version and its identity rows
    from services.g01.identity import SCHEMA_VERSION
    assert after["authority.sqlite3"]["user_version"] == \
        before["authority.sqlite3"]["user_version"] == SCHEMA_VERSION
    assert after["authority.sqlite3"]["tables"]["g01_users"] == before["authority.sqlite3"]["tables"]["g01_users"]
    assert after["authority.sqlite3"]["tables"]["g01_device_bindings"] == 1
    # every application row survives
    for table, count in before["app_state.sqlite3"]["tables"].items():
        assert after["app_state.sqlite3"]["tables"][table] >= count


def test_migration_failure_restores_every_domain(allocation):
    """A late-domain failure after an earlier commit restores every domain."""
    before = G.cross_domain_state(allocation["root"])
    with pytest.raises(Exception):
        G.migrate_allocation(allocation["root"], fail_at="after_first_domain")
    after = G.cross_domain_state(allocation["root"])
    for name in before:
        assert after[name]["logical_digest"] == before[name]["logical_digest"], name


def test_early_failure_also_restores(allocation):
    before = G.cross_domain_state(allocation["root"])
    with pytest.raises(Exception):
        G.migrate_allocation(allocation["root"], fail_at="after_version_stamp")
    after = G.cross_domain_state(allocation["root"])
    for name in before:
        assert after[name]["logical_digest"] == before[name]["logical_digest"], name


def test_without_a_journal_recovery_reports_nothing_to_do(allocation):
    assert G.recover_interrupted_migration(allocation["root"])["recovered"] is False


def test_committed_wal_rows_survive_a_snapshot(allocation):
    """Central's mechanism discriminator: a raw main-file copy can lose them."""
    path = allocation["app"]
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS wal_probe (id INTEGER PRIMARY KEY)")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("INSERT INTO wal_probe (id) VALUES (1)")
        connection.commit()
        rows_direct = connection.execute("SELECT COUNT(*) FROM wal_probe").fetchone()[0]
    assert rows_direct == 1
    snapshot = allocation["root"].parent / "wal-snapshot.sqlite3"
    G._online_snapshot(path, snapshot)
    with sqlite3.connect(snapshot) as connection:
        assert connection.execute("SELECT COUNT(*) FROM wal_probe").fetchone()[0] == 1


def test_migration_is_idempotent_and_survives_restart(allocation):
    G.migrate_allocation(allocation["root"])
    first = G.cross_domain_state(allocation["root"])
    G.migrate_allocation(allocation["root"])
    assert G.cross_domain_state(allocation["root"]) == first


def test_device_trust_and_revocation_survive_the_migration(allocation):
    from services.g01 import api_scope, device_authority
    os.environ["AGRISENCE_G01_DB"] = str(allocation["authority"])
    api_scope.reset_authority()
    try:
        binding = device_authority.binding_for(S.NODE)
        assert binding is not None and binding["farm"] == S.FARM
        live = device_authority.live_authority(S.NODE)
        assert live["binding_revision"] == binding["binding_revision"]
        G.migrate_allocation(allocation["root"])
        assert device_authority.binding_for(S.NODE)["binding_id"] == binding["binding_id"]
        assert device_authority.live_authority(S.NODE)["authority_revision"] == 1
    finally:
        api_scope.reset_authority()
        os.environ.pop("AGRISENCE_G01_DB", None)


def test_wal_backup_and_isolated_restore_of_the_application_domain(allocation):
    # the accepted backup primitive requires its own private allocation directly
    # under the OS temp root, so it is exercised on a representative subject
    subject = G.build_representative_subject("moving")
    backup = G.backup_disposable(subject["db_path"])
    assert backup["integrity"] is True and backup["foreign_keys_clean"] is True
    restored = G.restore_isolated(backup["backup_root"],
                                  expected_manifest_sha256=backup["manifest_sha256"])
    assert restored["integrity_ok"] is True and restored["foreign_keys_clean"] is True
    assert restored["authority_activated"] is False


def test_restored_authority_activation_is_always_refused(allocation):
    with pytest.raises(G.AuthorityActivationRefused):
        G.activate_authority(allocation["root"])


# --------------------------------------------------------------------------- #
# GC-S10 §4 — actual interruption, actual recovery, refusal to serve doubt
# --------------------------------------------------------------------------- #
CRASH_SCRIPT = """
import os, sys
sys.path.insert(0, {repo!r})
import services.g01.storage_adoption as G
root = {root!r}
G.adopt_existing_allocation(root)
G.migrate_allocation(root, crash_after_first_domain=True)
os._exit(0)
"""


def _crash_in_a_separate_process(root, repo):
    import subprocess
    import sys

    script = root.parent / "crash_migration.py"
    script.write_text(CRASH_SCRIPT.format(repo=str(repo), root=str(root)))
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    completed = subprocess.run([sys.executable, "-B", str(script)],
                               capture_output=True, text=True, env=environment,
                               cwd=str(repo), timeout=180)
    return completed


def _repo_root():
    from pathlib import Path
    return Path(__file__).resolve().parents[2]


def test_a_real_process_interruption_is_actually_recovered(allocation):
    """The process dies after a committed domain; restart recovery restores it."""
    before = G.cross_domain_state(allocation["root"])
    completed = _crash_in_a_separate_process(allocation["root"], _repo_root())
    assert completed.returncode == 17, (completed.returncode, completed.stderr[-800:])
    journal = allocation["root"] / G.MAINTENANCE_DIR / G.JOURNAL_NAME
    assert journal.is_file(), "an interrupted migration must leave its journal"
    diverged = G.cross_domain_state(allocation["root"])
    assert diverged["app_state.sqlite3"]["logical_digest"] != \
        before["app_state.sqlite3"]["logical_digest"], "the crash committed a domain"

    outcome = G.recover_interrupted_migration(allocation["root"])
    assert outcome["recovered"] is True and outcome["journal_removed"] is True
    assert set(outcome["domains_restored"]) >= {"app_state.sqlite3", "authority.sqlite3"}
    after = G.cross_domain_state(allocation["root"])
    for name in before:
        assert after[name]["logical_digest"] == before[name]["logical_digest"], name
    assert not journal.exists()
    assert G.recovery_blocked(allocation["root"]) is None


def test_recovery_refuses_a_missing_snapshot_and_closes_the_allocation(allocation):
    completed = _crash_in_a_separate_process(allocation["root"], _repo_root())
    assert completed.returncode == 17
    snapshots = list((allocation["root"] / G.MAINTENANCE_DIR / "snapshots").rglob("*.sqlite3"))
    assert snapshots
    snapshots[0].unlink()
    with pytest.raises(G.G01PolicyError) as exc:
        G.recover_interrupted_migration(allocation["root"])
    assert "closed" in str(exc.value) or "missing" in str(exc.value)
    assert (allocation["root"] / G.MAINTENANCE_DIR / G.JOURNAL_NAME).exists()
    assert G.recovery_blocked(allocation["root"]) is not None
    with pytest.raises(G.G01PolicyError):
        G.assert_not_blocked(allocation["root"])
    # the closed allocation cannot be opened through the application boundary either
    from services.g01.identity import IdentityError, allocation_provenance
    with pytest.raises(IdentityError):
        allocation_provenance(allocation["authority"])


def test_recovery_refuses_a_corrupt_snapshot(allocation):
    completed = _crash_in_a_separate_process(allocation["root"], _repo_root())
    assert completed.returncode == 17
    snapshot = sorted((allocation["root"] / G.MAINTENANCE_DIR / "snapshots").rglob(
        "authority.sqlite3"))[0]
    with open(snapshot, "r+b") as stream:
        stream.seek(0)
        stream.write(b"corrupt-snapshot-bytes")
    with pytest.raises(G.G01PolicyError):
        G.recover_interrupted_migration(allocation["root"])
    assert (allocation["root"] / G.MAINTENANCE_DIR / G.JOURNAL_NAME).exists()


def test_concurrent_maintenance_is_refused(allocation):
    with G.maintenance_lease(allocation["root"], caller="holder"):
        with pytest.raises(G.G01PolicyError):
            with G.maintenance_lease(allocation["root"], caller="second"):
                pass
        with pytest.raises(G.G01PolicyError):
            G.migrate_allocation(allocation["root"])


def test_a_foreign_writer_blocks_maintenance(allocation):
    """Quiescence is coordinated, not assumed: a held write lock is a refusal."""
    holder = sqlite3.connect(str(allocation["app"]), isolation_level=None)
    try:
        holder.execute("BEGIN IMMEDIATE")
        with pytest.raises(G.G01PolicyError) as exc:
            G.migrate_allocation(allocation["root"])
        assert "not quiescent" in str(exc.value)
    finally:
        holder.execute("ROLLBACK")
        holder.close()
