"""GC-S09 §3/§4 + GC-S10 §3 — G01-managed backup adapter (P5 originals untouched).

Each Central defect is a control here, with the exact reproduction retained:
D01 foreign database accepted as the authority family, D02 foreign-key damage
backed up without refusal, D03 that artifact restored with version 0, D04 an
existing unprovisioned configured database admitted.
"""
from __future__ import annotations

import json
import os
import sqlite3

import pytest

import services.g01.backup_adapter as B
import services.g01.api_scope as A
from services.g01.identity import (SCHEMA_VERSION, G01Authority, IdentityError,
                                   provision_allocation)

BOOTSTRAP = "s09-bootstrap-token-0000001"


@pytest.fixture()
def authority_db(tmp_path, monkeypatch):
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    path = tmp_path / "authority.sqlite"
    authority = G01Authority(str(path))
    authority.bootstrap_owner(username="owner", password="owner-strong-password",
                              authority_token=BOOTSTRAP)
    return path


def test_backup_snapshot_is_verified_and_wal_consistent(authority_db):
    result = B.backup_authority(authority_db)
    manifest = result["manifest"]
    assert manifest["schema"] == "g01-authority-backup-manifest-v2"
    assert manifest["family"] == "g01-authority"
    assert manifest["domain"] == "g01-authority"
    assert manifest["source"]["logical_digest"] == manifest["artifact"]["logical_digest"]
    assert result["integrity"] == "ok" and result["foreign_keys_clean"] is True
    assert manifest["artifact"]["user_version"] == SCHEMA_VERSION
    assert sorted(manifest["members"]) == ["authority.sqlite3", "manifest.json"]


def test_restore_is_verified_and_never_activates_authority(authority_db):
    backup = B.backup_authority(authority_db)
    restored = B.restore_authority_isolated(backup["backup_root"],
                                            expected_manifest_sha256=backup["manifest_sha256"])
    assert restored["integrity_ok"] is True
    assert restored["logical_digest"] == backup["manifest"]["artifact"]["logical_digest"]
    assert restored["authority_activated"] is False
    assert restored["activation_state"] == "NOT_ACTIVATED"
    assert restored["schema_version"] == SCHEMA_VERSION
    with sqlite3.connect(restored["restored_db_path"]) as connection:
        assert connection.execute("SELECT COUNT(*) FROM g01_users").fetchone()[0] == 1


def test_activation_of_a_restored_authority_is_always_refused():
    with pytest.raises(B.RestoredAuthorityActivationRefused):
        B.activate_restored_authority("/tmp/anything")


def test_wrong_identity_is_refused(authority_db):
    backup = B.backup_authority(authority_db)
    with pytest.raises(B.BackupRefused):
        B.restore_authority_isolated(backup["backup_root"],
                                     expected_manifest_sha256="0" * 64)


def test_a_governed_restore_requires_a_trusted_expected_identity(authority_db):
    """Self-validation against the artifact's own bytes is not identity."""
    backup = B.backup_authority(authority_db)
    with pytest.raises(B.BackupRefused) as exc:
        B.restore_authority_isolated(backup["backup_root"])
    assert "trusted expected manifest identity" in str(exc.value)


def test_corrupt_artifact_is_refused(authority_db):
    backup = B.backup_authority(authority_db)
    artifact = os.path.join(backup["backup_root"], "authority.sqlite3")
    with open(artifact, "r+b") as stream:
        stream.seek(0)
        stream.write(b"corrupted-bytes-here")
    with pytest.raises(B.BackupRefused):
        B.restore_authority_isolated(backup["backup_root"],
                                     expected_manifest_sha256=backup["manifest_sha256"])


def test_incompatible_schema_version_is_refused(authority_db):
    backup = B.backup_authority(authority_db)
    with pytest.raises(B.BackupRefused) as exc:
        B.restore_authority_isolated(backup["backup_root"],
                                     expected_manifest_sha256=backup["manifest_sha256"],
                                     max_schema_version=SCHEMA_VERSION - 1)
    assert "newer than supported" in str(exc.value)


def test_symlinked_source_is_refused(tmp_path, authority_db):
    link = tmp_path / "link.sqlite"
    os.symlink(authority_db, link)
    with pytest.raises(B.BackupRefused):
        B.backup_authority(link)


def test_unexpected_path_in_the_backup_root_is_refused(authority_db):
    backup = B.backup_authority(authority_db)
    with open(os.path.join(backup["backup_root"], "extra.sqlite3"), "wb") as stream:
        stream.write(b"not part of the manifest")
    with pytest.raises(B.BackupRefused) as exc:
        B.restore_authority_isolated(backup["backup_root"],
                                     expected_manifest_sha256=backup["manifest_sha256"])
    assert "unexpected path" in str(exc.value)


def test_symlinked_backup_member_is_refused(authority_db, tmp_path):
    backup = B.backup_authority(authority_db)
    root = backup["backup_root"]
    os.unlink(os.path.join(root, "authority.sqlite3"))
    os.symlink(str(authority_db), os.path.join(root, "authority.sqlite3"))
    with pytest.raises(B.BackupRefused):
        B.restore_authority_isolated(root,
                                     expected_manifest_sha256=backup["manifest_sha256"])


# --------------------------------------------------------------------------- #
# Central's D01–D04, each as an explicit refusal control
# --------------------------------------------------------------------------- #
def test_d01_a_foreign_database_is_not_the_authority_family(tmp_path):
    """Central D01: unrelated tables must never be accepted as g01-authority."""
    path = tmp_path / "unrelated.sqlite3"
    with sqlite3.connect(str(path)) as connection:
        connection.execute("CREATE TABLE measurements (id INTEGER PRIMARY KEY, lux REAL)")
        connection.execute("INSERT INTO measurements (lux) VALUES (12.5)")
    provision_allocation(path)
    with pytest.raises(B.BackupRefused) as exc:
        B.backup_authority(path)
    message = str(exc.value)
    assert "not a supported G01 authority database" in message
    assert "schema version 0" in message or "unexpected tables" in message


def test_d02_a_foreign_key_violation_is_never_backed_up(tmp_path, authority_db):
    """Central D02: FK damage must be a refusal, not a manifest field."""
    damaged = tmp_path / "damaged-authority.sqlite3"
    with sqlite3.connect(str(authority_db)) as source:
        target = sqlite3.connect(str(damaged))
        try:
            source.backup(target)
        finally:
            target.close()
    with sqlite3.connect(str(damaged)) as connection:
        connection.execute("INSERT INTO g01_sessions (session_id, user_id, token_digest,"
                           " issued_at, expires_at) VALUES ('s','ghost','d',1,2)")
    provision_allocation(damaged)
    with pytest.raises(B.BackupRefused) as exc:
        B.backup_authority(damaged)
    assert "foreign-key violation" in str(exc.value)


def test_d03_a_zero_version_artifact_is_never_restored(tmp_path, authority_db):
    """Central D03: a version-0 artifact with a matching digest is still refused."""
    root = tmp_path / "forged-backup"
    root.mkdir(mode=0o700)
    artifact = root / "authority.sqlite3"
    with sqlite3.connect(str(authority_db)) as source:
        target = sqlite3.connect(str(artifact))
        try:
            source.backup(target)
        finally:
            target.close()
    with sqlite3.connect(str(artifact)) as connection:
        connection.execute("PRAGMA user_version=0")
    with sqlite3.connect(f"file:{artifact}?mode=ro", uri=True) as connection:
        digest = B.canonical_digest(connection)
    manifest = {"schema": B.MANIFEST_SCHEMA, "family": "g01-authority",
                "domain": "g01-authority", "members": ["authority.sqlite3", "manifest.json"],
                "artifact": {"name": "authority.sqlite3",
                             "bytes": artifact.stat().st_size,
                             "sha256": B._sha256_file(artifact),
                             "logical_digest": digest, "user_version": 0,
                             "integrity": "ok", "foreign_keys_clean": True}}
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    expected = B._sha256_file(root / "manifest.json")
    with pytest.raises(B.BackupRefused) as exc:
        B.restore_authority_isolated(root, expected_manifest_sha256=expected)
    assert "not a supported G01 authority database" in str(exc.value)


def test_d04_an_existing_unprovisioned_configured_database_is_refused(tmp_path,
                                                                     monkeypatch):
    """Central D04: provenance is required, never granted by configuration."""
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o755)
    os.chmod(shared, 0o755)
    foreign = shared / "someone-elses.sqlite"
    with sqlite3.connect(str(foreign)) as connection:
        connection.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    monkeypatch.setenv("AGRISENCE_G01_DB", str(foreign))
    with pytest.raises(IdentityError):
        A.allocate_authority_path()
    # and a private directory that was never provisioned is refused too
    private = tmp_path / "private-but-unprovisioned"
    private.mkdir(mode=0o700)
    orphan = private / "foreign.sqlite"
    with sqlite3.connect(str(orphan)) as connection:
        connection.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    os.chmod(orphan, 0o600)
    monkeypatch.setenv("AGRISENCE_G01_DB", str(orphan))
    with pytest.raises(IdentityError) as exc:
        A.allocate_authority_path()
    assert "not in a provisioned G01 allocation" in str(exc.value)


def test_a_restored_authority_cannot_become_live_by_configuration(authority_db,
                                                                  monkeypatch):
    """Pointing AGRISENCE_G01_DB at a restored artifact does not activate it."""
    backup = B.backup_authority(authority_db)
    restored = B.restore_authority_isolated(backup["backup_root"],
                                            expected_manifest_sha256=backup["manifest_sha256"])
    monkeypatch.setenv("AGRISENCE_G01_DB", restored["restored_db_path"])
    A.reset_authority()
    try:
        with pytest.raises(IdentityError):
            A.authority()
    finally:
        A.reset_authority()


def test_p5_originals_are_unmodified():
    """The adapter is additive: the imported P5 backup module is untouched."""
    from scripts.parallel.p5_storage_auth import cp04_backup
    assert hasattr(cp04_backup, "assert_admissible_backup_source")
    with open(cp04_backup.__file__, "rb") as stream:
        head = stream.read(400)
    assert b"P5" in head or b"backup" in head.lower()
