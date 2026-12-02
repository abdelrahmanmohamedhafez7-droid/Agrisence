"""Test support: private root management and per-test synthetic databases."""
from __future__ import annotations

import os
import shutil
import unittest
from pathlib import Path

from feasibility.common import isolation
from feasibility.fixtures import builders


class SyntheticDatabaseTest(unittest.TestCase):
    """Each test receives its own 0700 private root and explicit DB paths."""

    @classmethod
    def setUpClass(cls):
        cls.private_root = isolation.create_private_root()
        cls._dbs = []

    @classmethod
    def tearDownClass(cls):
        root = getattr(cls, "private_root", None)
        if root and Path(root).is_dir():
            shutil.rmtree(root, ignore_errors=False)

    def new_db(self, name: str, *, journal_mode="DELETE"):
        # Per-test-method database identity prevents cross-test contamination
        # while keeping an explicit, auditable synthetic path.
        safe_id = self._testMethodName or "test"
        if name.endswith(".sqlite3"):
            name = f"{name[:-len('.sqlite3')]}-{safe_id}.sqlite3"
        else:
            name = f"{name}-{safe_id}"
        path = isolation.assign_database(self.private_root, name)
        conn, att = isolation.connect_synthetic(path, self.private_root, journal_mode=journal_mode)
        self._dbs.append((conn, att))
        self.addCleanup(self._close_db, conn)
        self.attestations = getattr(self, "attestations", [])
        self.attestations.append(att)
        log = os.environ.get("A6_DB_ATTESTATION_LOG")
        if log:
            import json as _json
            with open(log, "a", encoding="utf-8") as handle:
                handle.write(_json.dumps({"test": self._testMethodName, "attestation": att}) + "\n")
        return conn, path

    @staticmethod
    def _close_db(conn):
        try:
            conn.close()
        except Exception:
            pass

    def build_greenhouse(self, name="greenhouse.sqlite3"):
        conn, path = self.new_db(name)
        before = builders.build_greenhouse_legacy(conn)
        conn.commit()
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        return conn, path, before

    def build_iot(self, name="iot.sqlite3"):
        conn, path = self.new_db(name)
        before = builders.build_iot_v1(conn)
        conn.commit()
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        return conn, path, before
