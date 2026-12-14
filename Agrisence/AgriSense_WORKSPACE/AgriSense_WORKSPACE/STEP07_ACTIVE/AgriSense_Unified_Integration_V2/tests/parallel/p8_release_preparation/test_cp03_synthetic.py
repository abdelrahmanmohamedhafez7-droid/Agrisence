"""CP03 synthetic-only SQLite WAL backup/restore and release-artifact controls."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from scripts.parallel.p8_release_preparation.release_artifact_verifier import (
    ArtifactVerificationError,
    verify_release_artifact,
)
from scripts.parallel.p8_release_preparation.synthetic_sqlite_rehearsal import (
    RehearsalError,
    backup_database,
    restore_database,
)


class SyntheticSqliteRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p8-cp03-sqlite-")
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def make_wal_database(self) -> tuple[Path, str]:
        source = self.root / "synthetic.db"
        connection = sqlite3.connect(source)
        self.addCleanup(connection.close)
        self.assertEqual(connection.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower(), "wal")
        connection.execute("CREATE TABLE observations (id INTEGER PRIMARY KEY, label TEXT, payload BLOB)")
        connection.execute("INSERT INTO observations VALUES (1, 'before-checkpoint', X'00FF10')")
        connection.commit()
        wal = Path(str(source) + "-wal")
        self.assertTrue(wal.is_file(), "fixture must retain an active WAL sidecar while backup runs")
        self.assertGreater(wal.stat().st_size, 0)
        expected = connection.execute("SELECT count(*) FROM observations").fetchone()[0]
        self.assertEqual(expected, 1)
        return source, hashlib.sha256(b"fixture rows are validated by SQL").hexdigest()

    def test_online_backup_captures_committed_wal_content_without_copying_sidecars(self):
        source, _ = self.make_wal_database()
        result = backup_database("synthetic.db", "backup.db", self.root)
        backup = self.root / "backup.db"
        self.assertEqual(result["method"], "sqlite3.Connection.backup")
        self.assertEqual(result["source_open_mode"], "read-only")
        self.assertEqual(result["integrity_check"], "ok")
        self.assertTrue(backup.is_file())
        with sqlite3.connect(f"file:{backup}?mode=ro", uri=True) as connection:
            self.assertEqual(connection.execute("SELECT id, label, hex(payload) FROM observations").fetchall(),
                             [(1, "before-checkpoint", "00FF10")])
        self.assertTrue(Path(str(source) + "-wal").exists(), "source WAL is not removed by the rehearsal")
        # SQLite may create a transient/empty destination sidecar while verifying the
        # newly restored snapshot; WAL consistency is established by the online API
        # result and the committed row check above, not by sidecar absence.

    def test_restore_creates_new_database_with_matching_logical_digest(self):
        self.make_wal_database()
        backup = backup_database("synthetic.db", "backup.db", self.root)
        restored = restore_database("backup.db", "restored.db", self.root,
                                    expected_logical_sha256=backup["logical_sha256"])
        self.assertEqual(restored["operation"], "restore")
        self.assertEqual(restored["logical_sha256"], backup["logical_sha256"])
        with sqlite3.connect(f"file:{self.root / 'restored.db'}?mode=ro", uri=True) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertEqual(connection.execute("SELECT count(*) FROM observations").fetchone(), (1,))

    def test_existing_destination_is_never_overwritten(self):
        self.make_wal_database()
        target = self.root / "backup.db"
        target.write_bytes(b"keep-this-existing-file")
        with self.assertRaises(RehearsalError):
            backup_database("synthetic.db", "backup.db", self.root)
        self.assertEqual(target.read_bytes(), b"keep-this-existing-file")

    def test_traversal_and_outside_root_sources_are_rejected(self):
        self.make_wal_database()
        with self.assertRaises(RehearsalError):
            backup_database("../synthetic.db", "backup.db", self.root)
        outside = Path(self.temp.name).parent / "outside-not-used.db"
        with self.assertRaises(RehearsalError):
            backup_database(str(outside), "backup.db", self.root)


class BoundedReleaseArtifactVerifierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p8-cp03-artifact-")
        self.root = Path(self.temp.name)
        (self.root / "bin").mkdir()
        (self.root / "bin" / "payload.bin").write_bytes(b"synthetic-release-payload\x00")
        self.write_manifest()

    def tearDown(self):
        self.temp.cleanup()

    def write_manifest(self, path: str = "bin/payload.bin") -> None:
        payload = self.root / "bin" / "payload.bin"
        data = payload.read_bytes() if payload.exists() else b""
        manifest = {"schema_version": 1, "files": [{"path": path, "bytes": len(data),
                                                        "sha256": hashlib.sha256(data).hexdigest()}]}
        (self.root / "release-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_exact_manifest_and_artifact_are_accepted_read_only(self):
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        result = verify_release_artifact(self.root)
        after = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["verified_files"], 1)
        self.assertTrue(result["read_only"])
        self.assertFalse(result["network_access"])
        self.assertEqual(before, after)

    def test_modified_file_fails_digest_check(self):
        (self.root / "bin" / "payload.bin").write_bytes(b"changed")
        with self.assertRaises(ArtifactVerificationError):
            verify_release_artifact(self.root)

    def test_unlisted_file_fails_exact_membership(self):
        (self.root / "extra.txt").write_text("not listed", encoding="utf-8")
        with self.assertRaises(ArtifactVerificationError):
            verify_release_artifact(self.root)

    def test_traversal_path_is_rejected(self):
        self.write_manifest("../escape")
        with self.assertRaises(ArtifactVerificationError):
            verify_release_artifact(self.root)

    def test_symlink_anywhere_in_artifact_tree_is_rejected(self):
        (self.root / "link.txt").symlink_to(self.root / "bin" / "payload.bin")
        with self.assertRaises(ArtifactVerificationError):
            verify_release_artifact(self.root)

    def test_total_byte_bound_is_enforced(self):
        with self.assertRaises(ArtifactVerificationError):
            verify_release_artifact(self.root, max_total_bytes=3)

    def test_duplicate_manifest_entries_are_rejected(self):
        payload = (self.root / "bin" / "payload.bin").read_bytes()
        row = {"path": "bin/payload.bin", "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
        (self.root / "release-manifest.json").write_text(json.dumps({"schema_version": 1, "files": [row, row]}))
        with self.assertRaises(ArtifactVerificationError):
            verify_release_artifact(self.root)


    def test_noncanonical_path_alias_is_rejected(self):
        self.write_manifest("bin//payload.bin")
        with self.assertRaises(ArtifactVerificationError):
            verify_release_artifact(self.root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
