#!/usr/bin/env python3
"""Run one fully disposable synthetic SQLite WAL backup/restore and artifact check."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.parallel.p8_release_preparation.release_artifact_verifier import verify_release_artifact
from scripts.parallel.p8_release_preparation.synthetic_sqlite_rehearsal import backup_database, restore_database


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="p8-cp03-rehearsal-") as temporary:
        root = Path(temporary)
        source = root / "fixture.db"
        writer = sqlite3.connect(source)
        try:
            journal_mode = writer.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower()
            writer.execute("CREATE TABLE synthetic_records (record_id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
            writer.execute("INSERT INTO synthetic_records(value) VALUES (?)", ("wal-committed-fixture",))
            writer.commit()
            wal_path = Path(str(source) + "-wal")
            wal_present_at_backup = wal_path.is_file() and wal_path.stat().st_size > 0
            backup = backup_database("fixture.db", "fixture-backup.db", root)
            restore = restore_database("fixture-backup.db", "fixture-restored.db", root,
                                       expected_logical_sha256=backup["logical_sha256"])
        finally:
            writer.close()
        payload_dir = root / "artifact-fixture"
        payload_dir.mkdir()
        payload = b"bounded synthetic release payload\n"
        (payload_dir / "payload.bin").write_bytes(payload)
        manifest = {"schema_version": 1, "files": [{"path": "payload.bin", "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest()}]}
        (payload_dir / "release-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        artifact = verify_release_artifact(payload_dir)
        report = {
            "schema_version": 1,
            "state": "PASS" if journal_mode == "wal" and wal_present_at_backup
                     and backup["integrity_check"] == "ok" and restore["logical_sha256"] == backup["logical_sha256"]
                     and artifact["state"] == "PASS" else "FAIL",
            "scope": "disposable synthetic SQLite database and synthetic artifact directory only",
            "journal_mode": journal_mode,
            "nonempty_wal_present_at_backup": wal_present_at_backup,
            "backup": backup,
            "restore": restore,
            "artifact_verification": artifact,
            "cleanup": "fixture directory is isolated in TemporaryDirectory and removed by context exit",
            "side_effects": {"owner_database_access": False, "application_db_discovery": False,
                             "network_access": False, "package_installation": False,
                             "production_write": False, "deployment": False},
        }
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0 if report["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
