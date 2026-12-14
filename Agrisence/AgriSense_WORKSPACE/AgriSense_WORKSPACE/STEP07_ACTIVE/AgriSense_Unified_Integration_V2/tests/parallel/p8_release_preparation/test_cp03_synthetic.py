"""CP03 baseline plus R1 synthetic backup and trusted release-verification controls."""
from __future__ import annotations

from contextlib import closing
import copy
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.parallel.p8_release_preparation import synthetic_sqlite_rehearsal as sr
from scripts.parallel.p8_release_preparation.release_artifact_verifier import (
    ArtifactVerificationError,
    inspect_release_content,
    verify_release_artifact,
    verify_release_candidate,
)
from scripts.parallel.p8_release_preparation.synthetic_sqlite_rehearsal import (
    BACKUP_FORMAT,
    CampaignAllocation,
    RehearsalError,
    backup_database,
    campaign_allocation,
    capture_fixture_expectation,
    create_supported_fixture,
    restore_database,
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_row(root: Path, name: str, *, evidence_id: str | None = None, classification: str | None = None) -> dict:
    path = root / name
    data = path.read_bytes()
    row = {"path": name, "bytes": len(data), "sha256": sha(data),
           "mode": f"{path.stat().st_mode & 0o7777:04o}", "type": "regular-file"}
    if evidence_id is not None:
        row.update({"evidence_id": evidence_id, "classification": classification})
    return row


class CampaignTestCase(unittest.TestCase):
    def setUp(self):
        self._allocation_context = campaign_allocation()
        self.allocation = self._allocation_context.__enter__()
        self.addCleanup(self._allocation_context.__exit__, None, None, None)
        self.allocation.mkdir("backups")
        self.allocation.mkdir("restores")

    def make_source(self):
        path, writer = create_supported_fixture(self.allocation)
        self.addCleanup(writer.close)
        wal = Path(str(path) + "-wal")
        self.assertTrue(wal.is_file())
        self.assertGreater(wal.stat().st_size, 0)
        expected = capture_fixture_expectation(self.allocation, "fixture/source.sqlite3")
        return path, writer, expected

    def make_backup(self):
        source, writer, expected = self.make_source()
        result = backup_database("fixture/source.sqlite3", "backups/backup.sqlite3", self.allocation,
                                 expected_fixture=expected)
        return source, writer, expected, result

    def stage_files(self):
        return [p.name for p in self.allocation.root.glob(".p8cp03-stage-*")]


class SyntheticSqliteRehearsalTests(CampaignTestCase):
    # Retain the exact four Directive 06 CP03 node identities while strengthening their assertions.
    def test_online_backup_captures_committed_wal_content_without_copying_sidecars(self):
        source, _, expected = self.make_source()
        result = backup_database("fixture/source.sqlite3", "backups/backup.sqlite3", self.allocation,
                                 expected_fixture=expected)
        self.assertEqual(result["method"], "sqlite3.Connection.backup")
        self.assertEqual(result["source_open_mode"], "read-only")
        self.assertEqual(result["integrity_check"], "ok")
        self.assertEqual(result["foreign_key_check"], [])
        self.assertEqual(result["logical_sha256"], expected["logical_sha256"])
        self.assertTrue((self.allocation.root / "backups/backup.sqlite3").is_file())
        self.assertTrue(Path(str(source) + "-wal").exists(), "source WAL remains intact")
        self.assertTrue(result["source_preserved"])
        with closing(sqlite3.connect(f"file:{self.allocation.root / 'backups/backup.sqlite3'}?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM synthetic_child").fetchone(), (3,))

    def test_restore_creates_new_database_with_matching_logical_digest(self):
        _, _, expected, backup = self.make_backup()
        restored = restore_database("backups/backup.sqlite3", "restores/restored.sqlite3", self.allocation,
                                    expected_metadata=backup["backup_metadata"])
        self.assertEqual(restored["operation"], "restore")
        self.assertEqual(restored["logical_sha256"], expected["logical_sha256"])
        self.assertEqual(restored["foreign_key_check"], [])
        self.assertEqual(restored["integrity_check"], "ok")
        self.assertEqual(restored["logical_inventory"], expected["logical_inventory"])
        with closing(sqlite3.connect(f"file:{self.allocation.root / 'restores/restored.sqlite3'}?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_existing_destination_is_never_overwritten(self):
        self.make_source()
        target = self.allocation.root / "backups/backup.sqlite3"
        target.write_bytes(b"keep-existing-synthetic-file")
        target.chmod(0o600)
        with self.assertRaises(RehearsalError):
            backup_database("fixture/source.sqlite3", "backups/backup.sqlite3", self.allocation,
                            expected_fixture=capture_fixture_expectation(self.allocation, "fixture/source.sqlite3"))
        self.assertEqual(target.read_bytes(), b"keep-existing-synthetic-file")

    def test_traversal_and_outside_root_sources_are_rejected(self):
        self.make_source()
        expected = capture_fixture_expectation(self.allocation, "fixture/source.sqlite3")
        with self.assertRaises(RehearsalError):
            backup_database("../fixture/source.sqlite3", "backups/backup.sqlite3", self.allocation,
                            expected_fixture=expected)
        with self.assertRaises(RehearsalError):
            backup_database(str(self.allocation.root / "fixture/source.sqlite3"), "backups/backup.sqlite3",
                            self.allocation, expected_fixture=expected)

    def test_missing_backup_is_refused_without_creating_restore_destination(self):
        _, _, _, backup = self.make_backup()
        (self.allocation.root / "backups/backup.sqlite3").unlink()
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "restores/missing.sqlite3", self.allocation,
                             expected_metadata=backup["backup_metadata"])
        self.assertFalse((self.allocation.root / "restores/missing.sqlite3").exists())

    def test_missing_trusted_backup_metadata_is_refused(self):
        self.make_backup()
        with self.assertRaises(TypeError):
            restore_database("backups/backup.sqlite3", "restores/no-metadata.sqlite3", self.allocation)
        self.assertFalse((self.allocation.root / "restores/no-metadata.sqlite3").exists())

    def test_malformed_trusted_backup_metadata_is_refused(self):
        _, _, _, backup = self.make_backup()
        malformed_values = [{}, {"metadata_schema_version": True}, {"backup_format": BACKUP_FORMAT}]
        boolean_version = dict(backup["backup_metadata"]); boolean_version["metadata_schema_version"] = True
        boolean_bytes = dict(backup["backup_metadata"]); boolean_bytes["artifact_bytes"] = True
        malformed_values.extend([boolean_version, boolean_bytes])
        for malformed in malformed_values:
            with self.subTest(malformed=malformed), self.assertRaises(RehearsalError):
                restore_database("backups/backup.sqlite3", "restores/malformed.sqlite3", self.allocation,
                                 expected_metadata=malformed)
        self.assertFalse((self.allocation.root / "restores/malformed.sqlite3").exists())

    def test_wrong_expected_backup_sha256_fails_before_sqlite_or_destination(self):
        _, _, _, backup = self.make_backup()
        metadata = dict(backup["backup_metadata"]); metadata["artifact_sha256"] = "0" * 64
        with mock.patch.object(sr, "_inspect_database", side_effect=AssertionError("SQLite opened before hash gate")):
            with self.assertRaisesRegex(RehearsalError, "SHA256"):
                restore_database("backups/backup.sqlite3", "restores/wrong-hash.sqlite3", self.allocation,
                                 expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/wrong-hash.sqlite3").exists())

    def test_wrong_expected_backup_byte_length_fails_before_sqlite_or_destination(self):
        _, _, _, backup = self.make_backup()
        metadata = dict(backup["backup_metadata"]); metadata["artifact_bytes"] += 1
        with mock.patch.object(sr, "_inspect_database", side_effect=AssertionError("SQLite opened before length gate")):
            with self.assertRaisesRegex(RehearsalError, "byte length"):
                restore_database("backups/backup.sqlite3", "restores/wrong-length.sqlite3", self.allocation,
                                 expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/wrong-length.sqlite3").exists())

    def test_corruption_truncation_fails_from_trusted_length_and_hash(self):
        _, _, _, backup = self.make_backup()
        source = self.allocation.root / "backups/backup.sqlite3"
        source.write_bytes(source.read_bytes()[:-128]); source.chmod(0o600)
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "restores/truncated.sqlite3", self.allocation,
                             expected_metadata=backup["backup_metadata"])
        self.assertFalse((self.allocation.root / "restores/truncated.sqlite3").exists())

    def test_recomputed_outer_hash_does_not_hide_logical_corruption(self):
        _, _, _, backup = self.make_backup()
        path = self.allocation.root / "backups/backup.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            db.execute("UPDATE synthetic_child SET value='tampered' WHERE child_id=101"); db.commit()
        metadata = dict(backup["backup_metadata"]); metadata["artifact_bytes"] = path.stat().st_size
        metadata["artifact_sha256"] = sha(path.read_bytes())
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "restores/logical-tamper.sqlite3", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/logical-tamper.sqlite3").exists())
        self.assertEqual(self.stage_files(), [])

    def test_foreign_key_inconsistency_fails_even_when_integrity_and_outer_hash_are_valid(self):
        _, _, _, backup = self.make_backup()
        path = self.allocation.root / "backups/backup.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("INSERT INTO synthetic_child VALUES (991,999,'orphan-child','invalid')")
            db.commit()
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertTrue(db.execute("PRAGMA foreign_key_check").fetchall())
        metadata = dict(backup["backup_metadata"]); metadata["artifact_bytes"] = path.stat().st_size
        metadata["artifact_sha256"] = sha(path.read_bytes())
        with self.assertRaisesRegex(RehearsalError, "foreign_key_check"):
            restore_database("backups/backup.sqlite3", "restores/orphan.sqlite3", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/orphan.sqlite3").exists())

    def test_unsupported_schema_version_is_rejected_before_restore_publication(self):
        _, _, _, backup = self.make_backup()
        path = self.allocation.root / "backups/backup.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA user_version=999"); db.commit()
        metadata = dict(backup["backup_metadata"]); metadata["artifact_bytes"] = path.stat().st_size
        metadata["artifact_sha256"] = sha(path.read_bytes())
        with self.assertRaisesRegex(RehearsalError, "schema/application"):
            restore_database("backups/backup.sqlite3", "restores/schema999.sqlite3", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/schema999.sqlite3").exists())

    def test_trusted_logical_inventory_mismatch_is_rejected(self):
        _, _, _, backup = self.make_backup()
        metadata = copy.deepcopy(backup["backup_metadata"])
        metadata["logical_inventory"]["synthetic_child"]["row_count"] += 1
        with self.assertRaisesRegex(RehearsalError, "logical_inventory"):
            restore_database("backups/backup.sqlite3", "restores/inventory-mismatch.sqlite3", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/inventory-mismatch.sqlite3").exists())

    def test_existing_restore_destination_is_unchanged(self):
        _, _, _, backup = self.make_backup()
        target = self.allocation.root / "restores/existing.sqlite3"
        target.write_bytes(b"owner-material-never-touch"); target.chmod(0o600)
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "restores/existing.sqlite3", self.allocation,
                             expected_metadata=backup["backup_metadata"])
        self.assertEqual(target.read_bytes(), b"owner-material-never-touch")

    def test_outside_root_restore_destination_is_rejected(self):
        _, _, _, backup = self.make_backup()
        outside = tempfile.mktemp(prefix="p8-cp03-outside-")
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", outside, self.allocation,
                             expected_metadata=backup["backup_metadata"])
        self.assertFalse(Path(outside).exists())

    def test_symlinked_destination_and_traversal_are_rejected(self):
        _, _, _, backup = self.make_backup()
        target = self.allocation.root / "restores/link.sqlite3"
        target.symlink_to(self.allocation.root / "backups/backup.sqlite3")
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "restores/link.sqlite3", self.allocation,
                             expected_metadata=backup["backup_metadata"])
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "../escape.sqlite3", self.allocation,
                             expected_metadata=backup["backup_metadata"])
        self.assertTrue(target.is_symlink())

    def test_controlled_restore_interruption_cleans_only_owned_stage(self):
        _, _, _, backup = self.make_backup()
        real_copy = sr._online_backup_to_reserved_stage
        def interrupted(source, stage, identity):
            real_copy(source, stage, identity)
            raise RehearsalError("controlled synthetic interruption after staging")
        with mock.patch.object(sr, "_online_backup_to_reserved_stage", side_effect=interrupted):
            with self.assertRaisesRegex(RehearsalError, "no restore destination was published"):
                restore_database("backups/backup.sqlite3", "restores/interrupted.sqlite3", self.allocation,
                                 expected_metadata=backup["backup_metadata"])
        self.assertFalse((self.allocation.root / "restores/interrupted.sqlite3").exists())
        self.assertEqual(self.stage_files(), [])
        self.assertTrue((self.allocation.root / "backups/backup.sqlite3").is_file())

    def test_non_sqlite_input_leaves_no_failed_destination_or_stage(self):
        _, _, _, backup = self.make_backup()
        bad = self.allocation.root / "backups/not-sqlite.db"
        bad.write_bytes(b"not a sqlite database"); bad.chmod(0o600)
        metadata = dict(backup["backup_metadata"]); metadata["artifact_bytes"] = bad.stat().st_size
        metadata["artifact_sha256"] = sha(bad.read_bytes())
        with self.assertRaises(RehearsalError):
            restore_database("backups/not-sqlite.db", "restores/not-sqlite.db", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/not-sqlite.db").exists())
        self.assertEqual(self.stage_files(), [])
        self.assertTrue((self.allocation.root / "backups/not-sqlite.db").is_file())

    def test_committed_wal_is_captured_uncommitted_record_is_excluded_and_source_preserved(self):
        source, writer, expected = self.make_source()
        wal = Path(str(source) + "-wal")
        self.assertGreater(wal.stat().st_size, 0)
        writer.execute("BEGIN")
        writer.execute("INSERT INTO synthetic_parent VALUES (99,'uncommitted-parent','2030-02-01T00:00:00Z')")
        backup = backup_database("fixture/source.sqlite3", "backups/backup.sqlite3", self.allocation,
                                 expected_fixture=expected)
        with closing(sqlite3.connect(f"file:{self.allocation.root / 'backups/backup.sqlite3'}?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM synthetic_parent WHERE parent_id=99").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT count(*) FROM synthetic_child").fetchone(), (3,))
        writer.rollback()
        after = capture_fixture_expectation(self.allocation, "fixture/source.sqlite3")
        self.assertEqual(after, expected)
        self.assertTrue(backup["source_preserved"])
        self.assertEqual(backup["backup_metadata"]["logical_sha256"], expected["logical_sha256"])

    def test_raw_main_file_only_copy_is_not_equivalent_to_wal_aware_snapshot(self):
        source, _, expected = self.make_source()
        backup = backup_database("fixture/source.sqlite3", "backups/backup.sqlite3", self.allocation,
                                 expected_fixture=expected)
        raw = self.allocation.root / "backups/raw-main-only.sqlite3"
        shutil.copyfile(source, raw); raw.chmod(0o600)
        try:
            raw_expectation = capture_fixture_expectation(self.allocation, "backups/raw-main-only.sqlite3")
        except RehearsalError:
            raw_expectation = None
        self.assertTrue(raw_expectation is None or raw_expectation["logical_sha256"] != expected["logical_sha256"])
        self.assertNotEqual(sha(raw.read_bytes()), backup["artifact_sha256"])

    def test_supported_fixture_has_related_constraints_and_expected_inventory(self):
        _, writer, expected = self.make_source()
        self.assertEqual(writer.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(writer.execute("PRAGMA user_version").fetchone(), (sr.FIXTURE_SCHEMA_VERSION,))
        self.assertEqual(set(expected["logical_inventory"]), set(sr.FIXTURE_TABLES))
        self.assertEqual(expected["logical_inventory"]["synthetic_parent"]["row_count"], 2)
        self.assertEqual(expected["logical_inventory"]["synthetic_child"]["row_count"], 3)
        before = writer.execute("SELECT count(*) FROM synthetic_child").fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            writer.execute("INSERT INTO synthetic_child VALUES (103,1,'fixture-child-a','duplicate key')")
        self.assertEqual(writer.execute("SELECT count(*) FROM synthetic_child").fetchone()[0], before)

    def test_arbitrary_existing_root_is_not_an_authorized_campaign_allocation(self):
        self.make_source()
        expected = capture_fixture_expectation(self.allocation, "fixture/source.sqlite3")
        with self.assertRaisesRegex(RehearsalError, "campaign_allocation"):
            backup_database("fixture/source.sqlite3", "backups/arbitrary-root.sqlite3", self.allocation.root,
                            expected_fixture=expected)

    def test_source_and_backup_files_are_conserved_across_restore(self):
        source, _, expected, backup = self.make_backup()
        source_before = (source.stat().st_size, sha(source.read_bytes()))
        backup_path = self.allocation.root / "backups/backup.sqlite3"
        backup_before = (backup_path.stat().st_size, sha(backup_path.read_bytes()))
        restored = restore_database("backups/backup.sqlite3", "restores/conserved.sqlite3", self.allocation,
                                    expected_metadata=backup["backup_metadata"])
        self.assertEqual(source_before, (source.stat().st_size, sha(source.read_bytes())))
        self.assertEqual(backup_before, (backup_path.stat().st_size, sha(backup_path.read_bytes())))
        self.assertEqual(restored["logical_sha256"], expected["logical_sha256"])

    def test_wrong_fixture_schema_version_is_rejected_before_backup_destination(self):
        source, writer, expected = self.make_source()
        writer.execute("PRAGMA user_version=999"); writer.commit()
        with self.assertRaises(RehearsalError):
            backup_database("fixture/source.sqlite3", "backups/wrong-version.sqlite3", self.allocation,
                            expected_fixture=expected)
        self.assertFalse((self.allocation.root / "backups/wrong-version.sqlite3").exists())


class BoundedReleaseArtifactVerifierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p8-cp03-artifact-r1-")
        self.root = Path(self.temp.name)
        self.write_release_fixture()

    def tearDown(self):
        self.temp.cleanup()

    def write_release_fixture(self):
        for directory in ("bin", "contracts", "registry", "evidence"):
            (self.root / directory).mkdir(exist_ok=True)
        payloads = {
            "bin/synthetic-app": b"synthetic executable bytes\n",
            "contracts/contracts.json": b'{"contract":"synthetic-v1"}\n',
            "registry/registry.json": b'{"registry":"synthetic-v1"}\n',
            "evidence/fixture-qualification.json": b'{"classification":"SYNTHETIC_FIXTURE_RESULT","result":"PASS"}\n',
        }
        for name, data in payloads.items():
            (self.root / name).write_bytes(data); (self.root / name).chmod(0o644)
        artifacts = [file_row(self.root, p) for p in list(payloads)[:3]]
        evidence = [file_row(self.root, "evidence/fixture-qualification.json",
                             evidence_id="synthetic-fixture-check-01", classification="SYNTHETIC_FIXTURE_RESULT")]
        self.expected = {
            "schema_version": 2,
            "release_id": "synthetic-p8-r1-fixture",
            "release_version": "1.2.3-synthetic",
            "repository": {"name": "abdelrahmanmohamedhafez7-droid/Agrisence", "id": 1465939392},
            "executable": {"commit": "a" * 40, "tree": "b" * 40},
            "contract_sha256": sha(payloads["contracts/contracts.json"]),
            "registry_sha256": sha(payloads["registry/registry.json"]),
            "required_artifacts": artifacts,
            "required_qualification_evidence": evidence,
        }
        self.manifest = {
            "schema_version": 2,
            "release_id": self.expected["release_id"],
            "release_version": self.expected["release_version"],
            "repository": dict(self.expected["repository"]),
            "executable": dict(self.expected["executable"]),
            "contract_sha256": self.expected["contract_sha256"],
            "registry_sha256": self.expected["registry_sha256"],
            "artifacts": copy.deepcopy(artifacts),
            "qualification_evidence": copy.deepcopy(evidence),
        }
        self.write_manifest()

    def write_manifest(self):
        (self.root / "release-manifest.json").write_text(json.dumps(self.manifest, sort_keys=True), encoding="utf-8")
        (self.root / "release-manifest.json").chmod(0o644)

    def verify(self, expected=None):
        return verify_release_candidate(self.root, trusted_expected_identity=self.expected if expected is None else expected)

    # Keep all original Directive 06 content-only node identities.
    def test_exact_manifest_and_artifact_are_accepted_read_only(self):
        content_root = Path(self.temp.name) / "content-only"
        content_root.mkdir()
        (content_root / "payload.bin").write_bytes(b"synthetic-release-payload\x00")
        payload = (content_root / "payload.bin").read_bytes()
        (content_root / "release-manifest.json").write_text(json.dumps({"schema_version": 1, "files": [
            {"path": "payload.bin", "bytes": len(payload), "sha256": sha(payload)}]}))
        before = sorted(p.relative_to(content_root).as_posix() for p in content_root.rglob("*"))
        result = inspect_release_content(content_root)
        after = sorted(p.relative_to(content_root).as_posix() for p in content_root.rglob("*"))
        self.assertEqual(result["state"], "PASS")
        self.assertFalse(result["release_qualified"])
        self.assertEqual(before, after)

    def test_modified_file_fails_digest_check(self):
        root = Path(self.temp.name) / "content-tamper"; root.mkdir()
        target = root / "payload.bin"; target.write_bytes(b"original")
        (root / "release-manifest.json").write_text(json.dumps({"schema_version": 1, "files": [
            {"path": "payload.bin", "bytes": 8, "sha256": sha(b"original")}]}))
        target.write_bytes(b"changed")
        with self.assertRaises(ArtifactVerificationError):
            inspect_release_content(root)

    def test_unlisted_file_fails_exact_membership(self):
        (self.root / "extra.txt").write_text("not listed", encoding="utf-8")
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_traversal_path_is_rejected(self):
        self.manifest["artifacts"][0]["path"] = "../escape"
        self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_symlink_anywhere_in_artifact_tree_is_rejected(self):
        path = self.root / "bin/synthetic-app"; path.unlink(); path.symlink_to(self.root / "contracts/contracts.json")
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_total_byte_bound_is_enforced(self):
        with self.assertRaises(ArtifactVerificationError):
            verify_release_candidate(self.root, trusted_expected_identity=self.expected, max_total_bytes=3)

    def test_duplicate_manifest_entries_are_rejected(self):
        self.manifest["artifacts"].append(copy.deepcopy(self.manifest["artifacts"][0])); self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_noncanonical_path_alias_is_rejected(self):
        self.manifest["artifacts"][0]["path"] = "bin//synthetic-app"; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_valid_explicitly_bound_synthetic_release_identity_is_verified(self):
        result = self.verify()
        self.assertEqual(result["state"], "PASS")
        self.assertEqual(result["classification"], "TRUSTED_EXPECTED_IDENTITY_AND_CONTENT_VERIFIED")
        self.assertEqual(result["verified_artifacts"], 3)
        self.assertEqual(result["verified_qualification_evidence"], 1)
        self.assertFalse(result["release_qualified"])
        self.assertFalse(result["release_authorized"])

    def test_incomplete_trusted_expectations_fail_closed(self):
        with self.assertRaises(ArtifactVerificationError):
            verify_release_candidate(self.root, trusted_expected_identity={})

    def test_missing_required_artifact_is_rejected(self):
        (self.root / "bin/synthetic-app").unlink()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_manifest_self_declared_reduced_artifact_set_is_rejected(self):
        self.manifest["artifacts"] = self.manifest["artifacts"][:-1]; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_duplicate_json_keys_are_rejected(self):
        (self.root / "release-manifest.json").write_text('{"schema_version":2,"schema_version":2}')
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_unexpected_artifact_is_rejected(self):
        (self.root / "unexpected.bin").write_bytes(b"unexpected")
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_wrong_artifact_length_is_rejected(self):
        self.manifest["artifacts"][0]["bytes"] += 1; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_wrong_artifact_sha256_is_rejected(self):
        self.manifest["artifacts"][0]["sha256"] = "0" * 64; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_wrong_source_commit_or_tree_is_rejected(self):
        for key in ("commit", "tree"):
            with self.subTest(key=key):
                self.manifest["executable"][key] = "c" * 40; self.write_manifest()
                with self.assertRaises(ArtifactVerificationError):
                    self.verify()
                self.manifest["executable"][key] = self.expected["executable"][key]
        self.write_manifest()

    def test_wrong_release_manifest_schema_version_is_rejected(self):
        self.manifest["schema_version"] = 3; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_boolean_schema_version_is_not_accepted_as_integer(self):
        self.manifest["schema_version"] = True; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_wrong_release_identifier_is_rejected(self):
        self.manifest["release_id"] = "different-synthetic-release"; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_wrong_repository_identity_is_rejected(self):
        self.manifest["repository"]["id"] += 1; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_boolean_repository_id_is_rejected_even_when_equal_to_integer(self):
        self.manifest["repository"]["id"] = True; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_wrong_release_version_is_rejected(self):
        self.manifest["release_version"] = "9.9.9"; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_wrong_contract_or_registry_identity_is_rejected(self):
        for key in ("contract_sha256", "registry_sha256"):
            with self.subTest(key=key):
                self.manifest[key] = "0" * 64; self.write_manifest()
                with self.assertRaises(ArtifactVerificationError):
                    self.verify()
                self.manifest[key] = self.expected[key]
        self.write_manifest()

    def test_wrong_artifact_mode_or_type_is_rejected(self):
        self.manifest["artifacts"][0]["mode"] = "0755"; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()
        self.manifest["artifacts"][0]["mode"] = "0644"; self.write_manifest()
        (self.root / "bin/synthetic-app").chmod(0o755)
        with self.assertRaises(ArtifactVerificationError):
            self.verify()
        (self.root / "bin/synthetic-app").chmod(0o644)
        self.manifest["artifacts"][0]["type"] = "symlink"; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_absolute_artifact_path_is_rejected(self):
        self.manifest["artifacts"][0]["path"] = "/tmp/payload"; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_missing_qualification_evidence_prevents_verified_release_identity(self):
        self.manifest["qualification_evidence"] = []; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()
        self.manifest["qualification_evidence"] = copy.deepcopy(self.expected["required_qualification_evidence"])
        self.write_manifest()
        (self.root / "evidence/fixture-qualification.json").unlink()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()

    def test_caller_authorization_flag_cannot_promote_release_or_deployment(self):
        self.manifest["owner_release_authorized"] = True; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()
        self.manifest.pop("owner_release_authorized"); self.write_manifest()
        result = verify_release_candidate(self.root, trusted_expected_identity=self.expected)
        self.assertFalse(result["release_authorized"])
        self.assertFalse(result["deployment_authorized"])

    def test_valid_file_hashes_and_synthetic_evidence_do_not_qualify_release(self):
        result = self.verify()
        self.assertEqual(result["state"], "PASS")
        self.assertTrue(result["verified_qualification_evidence"])
        self.assertFalse(result["qualification_evidence_classified_as_acceptance"])
        self.assertFalse(result["release_qualified"])

    def test_unsafe_relative_path_is_rejected(self):
        self.manifest["artifacts"][0]["path"] = "bin/../../escape"; self.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            self.verify()


class BackupNegativeControlTests(CampaignTestCase):
    """Individually named negative and causal controls; all inputs are disposable fixtures."""
    def test_causal_trusted_artifact_digest_gate_detects_mutated_expectation(self):
        _, _, _, backup = self.make_backup()
        metadata = dict(backup["backup_metadata"]); metadata["artifact_sha256"] = "f" * 64
        with self.assertRaisesRegex(RehearsalError, "SHA256"):
            restore_database("backups/backup.sqlite3", "restores/digest-causal.sqlite3", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/digest-causal.sqlite3").exists())

    def test_causal_trusted_byte_length_gate_detects_mutated_expectation(self):
        _, _, _, backup = self.make_backup()
        metadata = dict(backup["backup_metadata"]); metadata["artifact_bytes"] += 37
        with self.assertRaisesRegex(RehearsalError, "byte length"):
            restore_database("backups/backup.sqlite3", "restores/length-causal.sqlite3", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/length-causal.sqlite3").exists())

    def test_causal_schema_contract_version_gate_detects_mutated_identity(self):
        _, _, _, backup = self.make_backup()
        metadata = dict(backup["backup_metadata"]); metadata["fixture_schema_version"] = 999
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "restores/schema-causal.sqlite3", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/schema-causal.sqlite3").exists())

    def test_causal_expected_artifact_set_gate_detects_manifest_reduction(self):
        case = BoundedReleaseArtifactVerifierTests()
        case.setUp(); self.addCleanup(case.tearDown)
        case.manifest["artifacts"] = case.manifest["artifacts"][:-1]; case.write_manifest()
        with self.assertRaises(ArtifactVerificationError):
            case.verify()

    def test_causal_destination_containment_and_no_overwrite_gate(self):
        _, _, _, backup = self.make_backup()
        target = self.allocation.root / "restores/owner-file.sqlite3"
        target.write_bytes(b"untouched"); target.chmod(0o600)
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "restores/owner-file.sqlite3", self.allocation,
                             expected_metadata=backup["backup_metadata"])
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "../owner-file.sqlite3", self.allocation,
                             expected_metadata=backup["backup_metadata"])
        self.assertEqual(target.read_bytes(), b"untouched")

    def test_causal_relational_logical_verification_rejects_valid_outer_hash_orphan(self):
        _, _, _, backup = self.make_backup()
        path = self.allocation.root / "backups/backup.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("INSERT INTO synthetic_child VALUES(887,876,'causal-orphan','bad')"); db.commit()
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        metadata = dict(backup["backup_metadata"]); metadata["artifact_bytes"] = path.stat().st_size
        metadata["artifact_sha256"] = sha(path.read_bytes())
        with self.assertRaises(RehearsalError):
            restore_database("backups/backup.sqlite3", "restores/fk-causal.sqlite3", self.allocation,
                             expected_metadata=metadata)
        self.assertFalse((self.allocation.root / "restores/fk-causal.sqlite3").exists())

    def test_causal_wal_snapshot_gate_differs_from_raw_main_copy(self):
        source, _, expected = self.make_source()
        online = backup_database("fixture/source.sqlite3", "backups/online.sqlite3", self.allocation,
                                 expected_fixture=expected)
        raw = self.allocation.root / "backups/raw.sqlite3"; shutil.copyfile(source, raw); raw.chmod(0o600)
        self.assertGreater(Path(str(source) + "-wal").stat().st_size, 0)
        self.assertNotEqual(sha(raw.read_bytes()), online["artifact_sha256"])
        with self.assertRaises(RehearsalError):
            capture_fixture_expectation(self.allocation, "backups/raw.sqlite3")


if __name__ == "__main__":
    unittest.main(verbosity=2)
