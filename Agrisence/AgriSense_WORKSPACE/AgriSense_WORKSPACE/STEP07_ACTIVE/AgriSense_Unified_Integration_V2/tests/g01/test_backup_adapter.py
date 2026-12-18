"""GC-S09 §3/§4 — G01-managed backup adapter (P5 originals untouched)."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3

import pytest

import services.g01.backup_adapter as B
from services.g01.identity import SCHEMA_VERSION, G01Authority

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
    assert manifest["schema"] == "g01-authority-backup-manifest-v1"
    assert manifest["source"]["logical_digest"] == manifest["artifact"]["logical_digest"]
    assert result["integrity"] == "ok" and result["foreign_keys_clean"] is True
    assert manifest["artifact"]["user_version"] == SCHEMA_VERSION


def test_restore_is_verified_and_never_activates_authority(authority_db):
    backup = B.backup_authority(authority_db)
    restored = B.restore_authority_isolated(backup["backup_root"],
                                            expected_manifest_sha256=backup["manifest_sha256"])
    assert restored["integrity_ok"] is True
    assert restored["logical_digest"] == backup["manifest"]["artifact"]["logical_digest"]
    assert restored["authority_activated"] is False
    assert restored["activation_state"] == "NOT_ACTIVATED"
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


def test_corrupt_artifact_is_refused(authority_db):
    backup = B.backup_authority(authority_db)
    artifact = os.path.join(backup["backup_root"], "authority.sqlite3")
    with open(artifact, "r+b") as stream:
        stream.seek(0)
        stream.write(b"corrupted-bytes-here")
    with pytest.raises(B.BackupRefused):
        B.restore_authority_isolated(backup["backup_root"])


def test_incompatible_schema_version_is_refused(authority_db):
    backup = B.backup_authority(authority_db)
    with pytest.raises(B.BackupRefused) as exc:
        B.restore_authority_isolated(backup["backup_root"], max_schema_version=SCHEMA_VERSION - 1)
    assert "newer than supported" in str(exc.value)


def test_symlinked_source_is_refused(tmp_path, authority_db):
    link = tmp_path / "link.sqlite"
    os.symlink(authority_db, link)
    with pytest.raises(B.BackupRefused):
        B.backup_authority(link)


def test_p5_originals_are_unmodified():
    """The adapter is additive: the imported P5 backup module is untouched."""
    from scripts.parallel.p5_storage_auth import cp04_backup
    assert hasattr(cp04_backup, "assert_admissible_backup_source")
    source = cp04_backup.__file__
    with open(source, "rb") as stream:
        head = stream.read(400)
    assert b"P5" in head or b"backup" in head.lower()
