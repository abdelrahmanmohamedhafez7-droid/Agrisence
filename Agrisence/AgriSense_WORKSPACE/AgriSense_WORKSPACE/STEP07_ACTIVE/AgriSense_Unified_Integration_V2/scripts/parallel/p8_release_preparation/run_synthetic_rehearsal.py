#!/usr/bin/env python3
"""Execute corrected CP03-R1 synthetic WAL backup/restore and trusted manifest exercise."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import platform
import shutil
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.parallel.p8_release_preparation.release_artifact_verifier import verify_release_candidate
from scripts.parallel.p8_release_preparation.synthetic_sqlite_rehearsal import (
    backup_database, campaign_allocation, capture_fixture_expectation, create_supported_fixture,
    restore_database,
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run() -> dict:
    with campaign_allocation() as allocation:
        allocation.mkdir("backups")
        allocation.mkdir("restores")
        source, writer = create_supported_fixture(allocation)
        try:
            before = capture_fixture_expectation(allocation, "fixture/source.sqlite3")
            wal = Path(str(source) + "-wal")
            wal_size_at_start = wal.stat().st_size if wal.exists() else 0
            writer.execute("BEGIN")
            writer.execute("INSERT INTO synthetic_parent VALUES(999,'uncommitted-runner-row','2030-02-01T00:00:00Z')")
            backup = backup_database("fixture/source.sqlite3", "backups/synthetic-backup.sqlite3", allocation,
                                     expected_fixture=before)
            with closing(sqlite3.connect(f"file:{allocation.root / 'backups/synthetic-backup.sqlite3'}?mode=ro", uri=True)) as snapshot:
                uncommitted_rows_in_backup = snapshot.execute(
                    "SELECT count(*) FROM synthetic_parent WHERE parent_id=999").fetchone()[0]
                backup_inventory = {name: snapshot.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
                                    for name in before["logical_inventory"]}
            writer.rollback()
            source_after = capture_fixture_expectation(allocation, "fixture/source.sqlite3")
            backup_path = allocation.root / "backups/synthetic-backup.sqlite3"
            backup_identity_before = (backup_path.stat().st_size, _sha(backup_path.read_bytes()))
            restored = restore_database("backups/synthetic-backup.sqlite3", "restores/synthetic-restored.sqlite3",
                                        allocation, expected_metadata=backup["backup_metadata"])
            backup_identity_after = (backup_path.stat().st_size, _sha(backup_path.read_bytes()))
            raw_copy = allocation.root / "backups/raw-main-file-only.sqlite3"
            shutil.copyfile(source, raw_copy); raw_copy.chmod(0o600)
            try:
                raw_identity = capture_fixture_expectation(allocation, "backups/raw-main-file-only.sqlite3")
                raw_equivalent = raw_identity["logical_sha256"] == before["logical_sha256"]
                raw_result = "opened-but-logical-content-differs" if not raw_equivalent else "unexpectedly-equal"
            except Exception as exc:
                raw_equivalent = False
                raw_result = "rejected-by-schema-or-integrity-check:" + type(exc).__name__

            artifact_root = allocation.mkdir("release-fixture")
            for directory in ("bin", "contracts", "registry", "evidence"):
                allocation.mkdir("release-fixture/" + directory)
            payloads = {
                "bin/synthetic-app": b"synthetic executable only\n",
                "contracts/contracts.json": b'{"contract":"fixture-v1"}\n',
                "registry/registry.json": b'{"registry":"fixture-v1"}\n',
                "evidence/qualification.json": b'{"classification":"SYNTHETIC_FIXTURE_RESULT","result":"PASS"}\n',
            }
            for name, content in payloads.items():
                target = artifact_root / name; target.write_bytes(content); target.chmod(0o644)
            def record(name: str, evidence_id: str | None = None) -> dict:
                target = artifact_root / name; body = target.read_bytes()
                row = {"path": name, "bytes": len(body), "sha256": _sha(body),
                       "mode": f"{target.stat().st_mode & 0o7777:04o}", "type": "regular-file"}
                if evidence_id:
                    row.update({"evidence_id": evidence_id, "classification": "SYNTHETIC_FIXTURE_RESULT"})
                return row
            artifacts = [record("bin/synthetic-app"), record("contracts/contracts.json"), record("registry/registry.json")]
            evidence = [record("evidence/qualification.json", "fixture-qualification-01")]
            identity = {
                "schema_version": 2, "release_id": "synthetic-p8-cp03-r1-fixture",
                "release_version": "0.1.0-synthetic",
                "repository": {"name": "abdelrahmanmohamedhafez7-droid/Agrisence", "id": 1465939392},
                "executable": {"commit": "a" * 40, "tree": "b" * 40},
                "contract_sha256": artifacts[1]["sha256"], "registry_sha256": artifacts[2]["sha256"],
                "required_artifacts": artifacts, "required_qualification_evidence": evidence,
            }
            manifest = {"schema_version": 2, "release_id": identity["release_id"],
                        "release_version": identity["release_version"], "repository": identity["repository"],
                        "executable": identity["executable"], "contract_sha256": identity["contract_sha256"],
                        "registry_sha256": identity["registry_sha256"], "artifacts": artifacts,
                        "qualification_evidence": evidence}
            manifest_path = artifact_root / "release-manifest.json"
            manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8"); manifest_path.chmod(0o644)
            release_check = verify_release_candidate(artifact_root, trusted_expected_identity=identity)
            report = {
                "schema_version": 2, "state": "PASS" if (
                    backup["integrity_check"] == "ok" and backup["foreign_key_check"] == []
                    and restored["integrity_check"] == "ok" and restored["foreign_key_check"] == []
                    and restored["logical_sha256"] == before["logical_sha256"]
                    and source_after == before and uncommitted_rows_in_backup == 0
                    and wal_size_at_start > 0 and backup_identity_before == backup_identity_after
                    and not raw_equivalent and release_check["state"] == "PASS"
                    and release_check["release_qualified"] is False
                ) else "FAIL",
                "scope": "private disposable CP03-R1 synthetic fixtures only",
                "runtime": {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version},
                "fixture": {"schema_version": before["fixture_schema_version"],
                            "application_id": before["application_id"],
                            "table_row_inventory": before["logical_inventory"],
                            "wal_bytes_at_backup_start": wal_size_at_start,
                            "uncommitted_rows_in_backup": uncommitted_rows_in_backup,
                            "source_logical_state_preserved": source_after == before},
                "backup": {"method": backup["method"], "artifact_bytes": backup["artifact_bytes"],
                           "artifact_sha256": backup["artifact_sha256"],
                           "integrity_check": backup["integrity_check"],
                           "foreign_key_check": backup["foreign_key_check"],
                           "logical_sha256": backup["logical_sha256"],
                           "trusted_metadata": backup["backup_metadata"]},
                "restore": {"integrity_check": restored["integrity_check"],
                            "foreign_key_check": restored["foreign_key_check"],
                            "logical_sha256": restored["logical_sha256"],
                            "matches_trusted_source": restored["logical_sha256"] == before["logical_sha256"],
                            "backup_source_conserved": backup_identity_before == backup_identity_after},
                "raw_main_file_only_control": {"result": raw_result, "equivalent_to_wal_snapshot": raw_equivalent},
                "trusted_release_content_check": release_check,
                "authority": {"release_qualified": False, "release_authorized": False,
                              "deployment_authorized": False, "owner_database_access": False,
                              "network_access": False, "package_installation": False,
                              "production_write": False, "migration": False},
                "cleanup": "private TemporaryDirectory allocation removed after report construction",
            }
        finally:
            writer.close()
    return report


def main() -> int:
    report = run()
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
