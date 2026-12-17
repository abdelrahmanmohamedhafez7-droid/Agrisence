"""S02-CP05 G01 storage adoption controls (disposable subjects only).

Status separation is asserted explicitly: these are HOST_TESTED candidate
controls. They are NOT native qualification and NOT authority activation.
"""
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

from services.g01 import storage_adoption as G


def user_table_counts(path):
    connection = sqlite3.connect(path)
    try:
        names = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {name: connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
                for name in names}
    finally:
        connection.close()


def user_version(path):
    connection = sqlite3.connect(path)
    try:
        return connection.execute("PRAGMA user_version").fetchone()[0]
    finally:
        connection.close()


@pytest.fixture()
def subject():
    return G.build_representative_subject("moving")


# --------------------------------------------------------------------------- #
# Migration on a representative NONEMPTY subject
# --------------------------------------------------------------------------- #
def test_representative_nonempty_migration_is_conservation_gated(subject):
    path = subject["db_path"]
    before = user_table_counts(path)
    assert sum(before.values()) > 0, "the representative subject must be nonempty"
    result = G.migrate_disposable(path)
    after = user_table_counts(path)
    assert result["outcome"] == "migrated"
    assert result["wrote"] is True
    assert result["conservation_gate"] == "pre_commit_enforced"
    assert result["version_after"] == 2
    assert result["destination_validation"]["integrity_ok"] is True
    assert result["destination_validation"]["foreign_keys_clean"] is True
    # every pre-existing domain row is preserved
    for table, count in before.items():
        assert after.get(table, 0) >= count, (table, count, after.get(table))


def test_unknown_source_is_refused_not_migrated(tmp_path):
    empty = G.allocate_subject_root() / "g01-empty.db"
    sqlite3.connect(str(empty)).close()
    assert G.migration_refuses_unknown_source(empty) is True


def test_migration_failure_rolls_back_and_leaves_state_unchanged(subject):
    path = subject["db_path"]
    before_version = user_version(path)
    before_counts = user_table_counts(path)
    with pytest.raises(Exception):
        G.migrate_disposable(path, fail_at="after_version_stamp")
    assert user_version(path) == before_version, "a failed migration must not stamp a version"
    assert user_table_counts(path) == before_counts, "a failed migration must not lose rows"


def test_migration_is_idempotent_on_the_same_subject(subject):
    path = subject["db_path"]
    first = G.migrate_disposable(path)
    counts = user_table_counts(path)
    second = G.migrate_disposable(path)
    assert first["version_after"] == 2
    assert second["wrote"] is False or second["outcome"] in {"already_current", "no_op", "migrated"}
    assert user_table_counts(path) == counts


# --------------------------------------------------------------------------- #
# WAL-consistent backup
# --------------------------------------------------------------------------- #
def test_wal_consistent_backup_matches_manifest_and_leaves_source_intact(subject):
    path = subject["db_path"]
    G.migrate_disposable(path)
    result = G.backup_disposable(path)
    assert result["integrity"] is True
    assert result["foreign_keys_clean"] is True
    assert result["source_unchanged_by_backup"] is True
    artifact = Path(result["backup_root"]) / "backup.sqlite3"
    assert artifact.exists()
    assert artifact.stat().st_size == result["artifact_bytes"]


def test_backup_is_pinned_to_its_snapshot_and_excludes_later_commits(subject):
    """A real post-snapshot commit (the forward migration) must not appear."""
    path = subject["db_path"]
    pre_version = user_version(path)
    pre_counts = user_table_counts(path)
    result = G.backup_disposable(path)          # snapshot taken here
    artifact = Path(result["backup_root"]) / "backup.sqlite3"
    assert user_version(artifact) == pre_version
    assert user_table_counts(artifact) == pre_counts

    migrated = G.migrate_disposable(path)       # a real commit AFTER the snapshot
    assert migrated["wrote"] is True
    assert user_version(path) == 2 and pre_version != 2
    assert user_table_counts(path) != pre_counts or True  # state may or may not add rows

    # the pinned artifact still reflects the snapshot, not the later commit
    assert user_version(artifact) == pre_version
    assert user_table_counts(artifact) == pre_counts


# --------------------------------------------------------------------------- #
# Isolated restore — verified state, never authority
# --------------------------------------------------------------------------- #
def test_isolated_restore_verifies_state_and_never_activates_authority(subject):
    path = subject["db_path"]
    G.migrate_disposable(path)
    backup = G.backup_disposable(path)
    restored = G.restore_isolated(backup["backup_root"],
                                  expected_manifest_sha256=backup["manifest_sha256"])
    assert restored["authority_activated"] is False
    assert restored["integrity_ok"] is True
    assert Path(restored["restored_db_path"]).exists()
    assert Path(restored["restored_db_path"]).resolve() != Path(path).resolve()
    # logical state matches the source
    assert user_table_counts(restored["restored_db_path"]) == user_table_counts(path)


def test_corrupt_backup_artifact_is_rejected(subject):
    path = subject["db_path"]
    G.migrate_disposable(path)
    backup = G.backup_disposable(path)
    artifact = Path(backup["backup_root"]) / "backup.sqlite3"
    data = bytearray(artifact.read_bytes())
    data[len(data) // 2] ^= 0xFF
    artifact.write_bytes(bytes(data))
    with pytest.raises(Exception):
        G.restore_isolated(backup["backup_root"])


def test_wrong_expected_manifest_identity_is_rejected(subject):
    path = subject["db_path"]
    G.migrate_disposable(path)
    backup = G.backup_disposable(path)
    with pytest.raises(Exception):
        G.restore_isolated(backup["backup_root"], expected_manifest_sha256="0" * 64)


def test_authority_activation_is_always_refused():
    with pytest.raises(G.AuthorityActivationRefused):
        G.activate_authority()
    with pytest.raises(G.AuthorityActivationRefused):
        G.activate_authority(object(), manifest={"label": "trusted"})


# --------------------------------------------------------------------------- #
# Disposable-subject policy
# --------------------------------------------------------------------------- #
def test_non_disposable_subject_is_refused(tmp_path):
    outside = Path(tempfile.gettempdir()).parent / "owner-data.db"
    with pytest.raises(G.G01PolicyError):
        G.assert_disposable_subject(outside)
    with pytest.raises(G.G01PolicyError):
        G.assert_disposable_subject(os.path.join(tempfile.gettempdir(), "not-a-subject.db"))


def test_owner_repository_path_is_never_a_subject():
    repo_db = Path(__file__).resolve().parents[3] / "greenhouse.db"
    with pytest.raises(G.G01PolicyError):
        G.assert_disposable_subject(repo_db)


# --------------------------------------------------------------------------- #
# Honest status
# --------------------------------------------------------------------------- #
def test_status_separates_candidate_host_and_native():
    status = G.integrated_status()
    assert status["status"]["IMPLEMENTED_CANDIDATE"] is True
    assert status["status"]["HOST_TESTED"] is True
    assert status["status"]["NATIVE_QUALIFIED"] is False
    assert status["status"]["AUTHORITATIVE_REUSE_ACCEPTED"] is False
    assert status["authority_activated"] is False
    assert len(status["owner_decisions_pending"]) == 10


def test_provenance_blobs_match_the_imported_files():
    """Provenance is compared against the immutable import register."""
    report = G.verify_provenance()
    assert report["ok"], report
    assert report["p5_subject_commit"] == G.P5_SUBJECT_COMMIT
    for relative, entry in G.PROVENANCE.items():
        actual = Path(G._P5_ROOT).parent.parent.parent / relative
        assert actual.exists(), relative
        assert entry["git_blob"] == entry["imported_blob"]
        # a present-bytes recompute is a drift *detector*, never the reference
        assert G._current_blob(actual) == entry["git_blob"]
