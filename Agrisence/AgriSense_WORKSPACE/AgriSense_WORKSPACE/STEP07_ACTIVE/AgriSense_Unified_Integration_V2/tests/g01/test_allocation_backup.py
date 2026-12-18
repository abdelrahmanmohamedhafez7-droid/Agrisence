"""GC-S10 §5 — one coordinated allocation backup and verified isolated restore.

The representative allocation is the real one used by the migration suite: a
nonempty P5 application store, the G01 authority with a human owner, an F02
registry node, an F03 live authority and G01 device ownership records that include
both a revoked and an active binding.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3

import pytest

import services.g01.allocation_backup as A
import services.g01.storage_adoption as G
from iot import f03_schema
import tests.f04_test_support as S


@pytest.fixture()
def allocation(tmp_path, monkeypatch):
    token = "s10-bootstrap-token-00000001"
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
    actor = authority.resolve_session(authority.authenticate("owner",
                                                             "owner-strong-password"))
    from services.g01 import api_scope, device_authority
    previous = os.environ.get("AGRISENCE_G01_DB")
    os.environ["AGRISENCE_G01_DB"] = str(root / "authority.sqlite3")
    os.environ["AGRISENCE_DEVICE_AUTHORITY_DB"] = str(
        root / "ledger" / f03_schema.LEDGER_FILENAME)
    api_scope.reset_authority()
    try:
        first = device_authority.grant_binding(actor, node_id=S.NODE, farm=S.FARM,
                                               plot=S.PLOT)
        device_authority.revoke_binding(actor, first["binding_id"], reason="rotated")
        device_authority.grant_binding(actor, node_id=S.NODE, farm=S.FARM, plot=S.PLOT)
    finally:
        api_scope.reset_authority()
        os.environ.pop("AGRISENCE_DEVICE_AUTHORITY_DB", None)
        if previous is None:
            os.environ.pop("AGRISENCE_G01_DB", None)
        else:
            os.environ["AGRISENCE_G01_DB"] = previous
    return {"root": root, "app": root / "app_state.sqlite3",
            "authority": root / "authority.sqlite3"}


def _rows(path, statement):
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        return connection.execute(statement).fetchall()


def test_the_backup_covers_every_domain_exactly(allocation):
    live = G.allocation_domains(allocation["root"])
    backup = A.backup_allocation(allocation["root"])
    assert set(backup["domains"]) == set(live)
    assert backup["domain_count"] == len(live)
    manifest = backup["manifest"]
    # every domain, including the device domains, is a member with its identity
    for relative in live:
        entry = manifest["domains"][relative]
        assert entry["bytes"] > 0 and len(entry["sha256"]) == 64
        assert len(entry["logical_digest"]) == 64
        assert entry["tables"]
        assert entry["logical_digest"] == G._logical_digest(live[relative]["path"])
    assert {entry["domain"] for entry in manifest["domains"].values()} >= {
        "application", "g01-authority", "f03-ledger", "f02-registry"}


def test_the_backup_is_wal_consistent(allocation):
    """A committed row that only exists in the WAL is still in the artifact."""
    with sqlite3.connect(str(allocation["app"])) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE IF NOT EXISTS wal_probe (id INTEGER PRIMARY KEY)")
        connection.execute("INSERT INTO wal_probe (id) VALUES (1)")
        connection.commit()
    backup = A.backup_allocation(allocation["root"])
    artifact = os.path.join(backup["backup_root"],
                            backup["manifest"]["domains"]["app_state.sqlite3"]["artifact"])
    assert _rows(artifact, "SELECT COUNT(*) FROM wal_probe")[0][0] == 1


def test_verified_isolated_restore_conserves_every_domain(allocation):
    before = {relative: G._logical_digest(domain["path"])
              for relative, domain in G.allocation_domains(allocation["root"]).items()}
    backup = A.backup_allocation(allocation["root"])
    restored = A.restore_allocation_isolated(
        backup["backup_root"], expected_manifest_sha256=backup["manifest_sha256"])
    assert restored["domain_count"] == len(before)
    for relative, digest in restored["logical_digests"].items():
        assert digest == before[relative], relative
    assert restored["integrity_ok"] is True and restored["foreign_keys_clean"] is True
    assert restored["authority_activated"] is False
    assert restored["activation_state"] == "NOT_ACTIVATED"
    # the restored allocation is not live and carries no provenance marker
    assert restored["allocation_marker_written"] is False
    assert not os.path.exists(os.path.join(restored["restored_root"],
                                           ".g01-allocation.json"))


def test_revoked_and_active_device_records_are_conserved(allocation):
    backup = A.backup_allocation(allocation["root"])
    restored = A.restore_allocation_isolated(
        backup["backup_root"], expected_manifest_sha256=backup["manifest_sha256"])
    authority_file = os.path.join(restored["restored_root"], "authority.sqlite3")
    rows = _rows(authority_file,
                 "SELECT revoked_at, COUNT(*) FROM g01_device_bindings GROUP BY revoked_at")
    assert any(revoked is None for revoked, _ in rows), "the active binding was lost"
    assert any(revoked is not None for revoked, _ in rows), "the revoked binding was lost"
    # audit history is immutable and complete
    live_count = _rows(allocation["authority"], "SELECT COUNT(*) FROM g01_audit_log")[0][0]
    assert _rows(authority_file, "SELECT COUNT(*) FROM g01_audit_log")[0][0] == live_count


def test_application_history_is_conserved(allocation):
    backup = A.backup_allocation(allocation["root"])
    restored = A.restore_allocation_isolated(
        backup["backup_root"], expected_manifest_sha256=backup["manifest_sha256"])
    for relative, entry in backup["manifest"]["domains"].items():
        if entry["domain"] != "application":
            continue
        restored_file = os.path.join(restored["restored_root"], relative)
        with sqlite3.connect(f"file:{allocation['app']}?mode=ro", uri=True) as live:
            tables = [r[0] for r in live.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            assert _rows(restored_file, f'SELECT COUNT(*) FROM "{table}"')[0][0] == \
                _rows(allocation["app"], f'SELECT COUNT(*) FROM "{table}"')[0][0]


def test_wrong_identity_is_refused(allocation):
    backup = A.backup_allocation(allocation["root"])
    with pytest.raises(A.AllocationBackupRefused):
        A.restore_allocation_isolated(backup["backup_root"],
                                      expected_manifest_sha256="1" * 64)


def test_a_missing_trusted_identity_is_refused(allocation):
    backup = A.backup_allocation(allocation["root"])
    with pytest.raises(A.AllocationBackupRefused) as exc:
        A.restore_allocation_isolated(backup["backup_root"])
    assert "trusted expected manifest identity" in str(exc.value)


def test_a_wrong_domain_artifact_is_refused(allocation):
    """A manifest that points one domain at another domain's file is refused."""
    backup = A.backup_allocation(allocation["root"])
    root = backup["backup_root"]
    manifest_path = os.path.join(root, "allocation-manifest.json")
    manifest = json.loads(open(manifest_path).read())
    target = next(relative for relative, meta in manifest["domains"].items()
                  if meta["domain"] == "f03-ledger")
    artifact = os.path.join(root, manifest["domains"][target]["artifact"])
    shutil.copyfile(os.path.join(root, manifest["domains"]["authority.sqlite3"]["artifact"]),
                    artifact)
    entry = manifest["domains"][target]
    entry["bytes"] = os.path.getsize(artifact)
    entry["sha256"] = A._sha256_file(artifact)
    open(manifest_path, "w").write(json.dumps(manifest, indent=1, sort_keys=True))
    with pytest.raises(A.AllocationBackupRefused):
        A.restore_allocation_isolated(root,
                                      expected_manifest_sha256=A._sha256_file(manifest_path))


def test_a_corrupt_artifact_is_refused(allocation):
    backup = A.backup_allocation(allocation["root"])
    artifact = os.path.join(backup["backup_root"], "authority.sqlite3")
    with open(artifact, "r+b") as stream:
        stream.seek(0)
        stream.write(b"corrupt-coordinated-artifact")
    with pytest.raises(A.AllocationBackupRefused):
        A.restore_allocation_isolated(backup["backup_root"],
                                      expected_manifest_sha256=backup["manifest_sha256"])


def test_an_unexpected_path_is_refused(allocation):
    backup = A.backup_allocation(allocation["root"])
    with open(os.path.join(backup["backup_root"], "stray.sqlite3"), "wb") as stream:
        stream.write(b"x")
    with pytest.raises(A.AllocationBackupRefused) as exc:
        A.restore_allocation_isolated(backup["backup_root"],
                                      expected_manifest_sha256=backup["manifest_sha256"])
    assert "unexpected path" in str(exc.value)


def test_a_partial_restore_is_cleaned_up(allocation):
    import glob
    import tempfile
    pattern = os.path.join(tempfile.gettempdir(), "g01-allocation-restore-*")
    before = set(glob.glob(pattern))
    backup = A.backup_allocation(allocation["root"])
    with pytest.raises(A.AllocationBackupRefused):
        A.restore_allocation_isolated(backup["backup_root"],
                                      expected_manifest_sha256=backup["manifest_sha256"],
                                      fail_at="after_first_domain")
    leaked = set(glob.glob(pattern)) - before
    assert not leaked, f"a partial restore was left behind: {leaked}"


def test_a_closed_allocation_cannot_be_backed_up(allocation):
    G._write_blocked(allocation["root"], "test closure")
    with pytest.raises(G.G01PolicyError):
        A.backup_allocation(allocation["root"])


def test_activation_of_a_restored_allocation_is_always_refused():
    with pytest.raises(A.RestoredAllocationActivationRefused):
        A.activate_restored_allocation("/tmp/anything")
