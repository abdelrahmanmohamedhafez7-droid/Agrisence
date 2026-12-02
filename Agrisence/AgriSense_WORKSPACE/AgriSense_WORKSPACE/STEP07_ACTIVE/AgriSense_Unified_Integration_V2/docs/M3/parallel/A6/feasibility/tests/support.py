"""Test support: private root management and per-test synthetic databases.

R01-C: every synthetic SQLite open goes through the common validated and
attested connection boundary. Test identity, connection purpose and the
expected candidate are attached to every connection record.
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from feasibility.common import isolation
from feasibility.fixtures import builders


class SyntheticDatabaseTest(unittest.TestCase):
    """Each test receives its own explicit DB paths under the runner-owned root."""

    @classmethod
    def setUpClass(cls):
        cls.private_root = Path(os.environ["A6_PRIVATE_ROOT"])
        cls._dbs = []

    @classmethod
    def tearDownClass(cls):
        # The runner owns the private root and its validated removal.
        return None

    def _test_identity(self) -> str:
        return self.id()

    def new_db(self, name: str, *, journal_mode="DELETE", purpose="fixture_creation"):
        safe_id = self._testMethodName or "test"
        if name.endswith(".sqlite3"):
            name = f"{name[:-len('.sqlite3')]}-{safe_id}.sqlite3"
        else:
            name = f"{name}-{safe_id}"
        path = isolation.assign_database(self.private_root, name)
        conn, att = isolation.connect_synthetic(
            path, self.private_root, journal_mode=journal_mode,
            purpose=purpose, test_identity=self._test_identity())
        self._dbs.append((conn, att))
        self.addCleanup(self._close_db, conn)
        self.attestations = getattr(self, "attestations", [])
        self.attestations.append(att)
        return conn, path

    def reopen_db(self, path, *, journal_mode="DELETE", purpose="reopen", timeout=5.0):
        conn, att = isolation.connect_synthetic(
            path, self.private_root, journal_mode=journal_mode, timeout=timeout,
            purpose=purpose, test_identity=self._test_identity())
        self.addCleanup(self._close_db, conn)
        self.attestations = getattr(self, "attestations", [])
        self.attestations.append(att)
        return conn, att

    def backup_db(self, source_conn, name: str):
        """R01-C: backup destination opened through the common boundary."""
        dest_path = isolation.assign_database(self.private_root, name)
        dest, att = isolation.connect_synthetic(
            dest_path, self.private_root, purpose="backup_destination",
            test_identity=self._test_identity())
        try:
            source_conn.backup(dest)
        except BaseException:
            dest.close()
            raise
        self.attestations = getattr(self, "attestations", [])
        self.attestations.append(att)
        return dest, dest_path, att

    @staticmethod
    def _close_db(conn):
        try:
            conn.close()
        except Exception:
            pass

    def build_greenhouse(self, name="greenhouse.sqlite3"):
        conn, path = self.new_db(name, purpose="greenhouse_fixture_creation")
        before = builders.build_greenhouse_legacy(conn)
        conn.commit()
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        return conn, path, before

    def build_iot(self, name="iot.sqlite3"):
        conn, path = self.new_db(name, purpose="iot_fixture_creation")
        before = builders.build_iot_v1(conn)
        conn.commit()
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        return conn, path, before