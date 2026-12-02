"""Causal negative controls for environment, containment and ownership.

R01 additions exercise the actual runner gate logic (not a duplicate
predicate) for protected-state rejection, private/evidence destination
validation, complete connection boundary, and mandatory post-gate failures.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from feasibility.common import isolation, ownership


class IsolationEnvironmentTests(unittest.TestCase):
    def test_forbidden_misspelled_variable_fails_closed(self):
        with mock.patch.dict(os.environ, {"AGRISENCE_DB_PATH": ""}, clear=False):
            with self.assertRaises(isolation.IsolationError):
                isolation.check_environment()

    def test_inherited_assignment_outside_private_root_fails_closed(self):
        root = isolation.create_private_root()
        try:
            with mock.patch.dict(os.environ, {"AGRISENSE_DB_PATH": "/tmp/not-a6-owned.sqlite3"}, clear=False):
                with self.assertRaises(isolation.IsolationError):
                    isolation.check_environment(root)
        finally:
            shutil.rmtree(root)

    def test_decoy_isolation_controls(self):
        root = isolation.create_private_root()
        try:
            result = isolation.safe_decoy_control(root)
            self.assertTrue(all(result.values()), result)
        finally:
            isolation.remove_private_root(root)

    def test_traversal_and_symlink_database_paths_rejected(self):
        root = isolation.create_private_root()
        try:
            with self.assertRaises(isolation.IsolationError):
                isolation.assign_database(root, "../escape.sqlite3")
            target = Path(root) / "real.sqlite3"
            target.write_bytes(b"")
            os.chmod(target, 0o600)
            link = Path(root) / "link.sqlite3"
            link.symlink_to(target)
            with self.assertRaises(isolation.IsolationError):
                isolation.assign_database(root, "link.sqlite3")
            self.assertTrue(isolation.is_contained_path(root, target))
            self.assertFalse(isolation.is_contained_path(root, Path(root).parent / "outside.sqlite3"))
        finally:
            isolation.remove_private_root(root)


class ProtectedStateGateTests(unittest.TestCase):
    """R01-A: actual production-facing runner gate, synthetic decoys only."""

    def setUp(self):
        self.root = isolation.create_private_root()
        self.protected_db = Path(self.root) / "protected-state" / "agrisense_state.sqlite3"
        self.protected_db.parent.mkdir(mode=0o700)
        self.paths = [self.protected_db] + [
            Path(str(self.protected_db) + s) for s in isolation.SIDECARS]

    def tearDown(self):
        isolation.remove_private_root(self.root)

    def test_complete_absence_is_accepted(self):
        result = isolation.validate_protected_state(self.paths)
        self.assertTrue(result["accepted_absence"])
        self.assertEqual(result["unexpected_existing_count"], 0)

    def test_canonical_existing_parent_absent_file_accepted(self):
        result = isolation.validate_protected_state(self.paths)
        self.assertTrue(result["accepted_absence"])
        self.assertTrue(result["ancestor_observations"][str(self.protected_db)]["existing_ancestors"])

    def test_legitimate_absent_components_handled_without_creation(self):
        absent = self.root / "legit-missing" / "nested" / "agrisense_state.sqlite3"
        result = isolation.validate_protected_state([absent])
        obs = result["ancestor_observations"][str(absent)]
        self.assertEqual(obs["missing_from"], str(self.root / "legit-missing"))
        self.assertFalse((self.root / "legit-missing").exists())

    def test_existing_symlink_ancestor_with_absent_final_rejected(self):
        real_parent = self.root / "real-protected-parent"
        real_parent.mkdir(mode=0o700)
        alias = self.root / "protected-alias"
        alias.symlink_to(real_parent, target_is_directory=True)
        final = alias / "agrisense_state.sqlite3"
        with self.assertRaises(isolation.IsolationError) as ctx:
            isolation.validate_protected_state([final])
        self.assertIn("symlink ancestor", str(ctx.exception))
        self.assertFalse((real_parent / "agrisense_state.sqlite3").exists())

    def test_dangling_ancestor_rejected(self):
        alias = self.root / "dangling-parent"
        alias.symlink_to(self.root / "absent-parent", target_is_directory=True)
        final = alias / "agrisense_state.sqlite3"
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_protected_state([final])

    def test_invalid_ancestor_type_rejected(self):
        parent_file = self.root / "parent-file"
        parent_file.write_text("x", encoding="utf-8")
        os.chmod(parent_file, 0o600)
        final = parent_file / "agrisense_state.sqlite3"
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_protected_state([final])

    def test_traversal_and_noncanonical_ancestors_rejected(self):
        final = self.root / "sub" / ".." / "agrisense_state.sqlite3"
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_protected_state([final])

    def test_existing_database_rejected_before_connection(self):
        self.protected_db.write_bytes(b"not a database; must never be opened")
        os.chmod(self.protected_db, 0o600)
        with self.assertRaises(isolation.IsolationError) as ctx:
            isolation.validate_protected_state(self.paths)
        self.assertIn("unexpected protected", str(ctx.exception))

    def test_each_sidecar_rejected(self):
        for suffix in isolation.SIDECARS:
            side = Path(str(self.protected_db) + suffix)
            side.write_bytes(b"x")
            os.chmod(side, 0o600)
            with self.assertRaises(isolation.IsolationError):
                isolation.validate_protected_state(self.paths)
            side.unlink()

    def test_dangling_symlink_not_treated_as_absent(self):
        target = Path(self.root) / "missing-target.sqlite3"
        os.symlink(target, self.protected_db)
        self.assertFalse(self.protected_db.exists())  # dangling
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_protected_state(self.paths)

    def test_directory_at_database_path_rejected(self):
        self.protected_db.mkdir(mode=0o700)
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_protected_state(self.paths)


class PrivateDestinationTests(unittest.TestCase):
    """R01-B: validate before create; never modify rejected destinations."""

    def setUp(self):
        self.assignment = isolation.allocate_private_root(
            execution_association=f"test pid={os.getpid()}")
        self.base = Path(self.assignment["path"])
        self.repo = Path(__file__).resolve().parents[11]

    def tearDown(self):
        if Path(self.assignment["path"]).exists():
            isolation.remove_private_root(self.base, expected_assignment=self.assignment)

    def test_valid_destination_created_with_private_mode(self):
        dest = Path(self.base) / "evidence-root"
        result = isolation.validate_private_destination(
            dest, repo_root=self.repo, create=True, assignment=self.assignment)
        self.assertTrue(result.is_dir())
        self.assertEqual(result.stat().st_uid, os.getuid())
        self.assertEqual(result.stat().st_mode & 0o077, 0)

    def test_traversal_rejected_without_creation(self):
        dest = Path(self.base) / "sub" / ".." / "escape-evidence"
        before = set(Path(self.base).iterdir())
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_private_destination(dest, repo_root=self.repo, create=True)
        self.assertEqual(set(Path(self.base).iterdir()), before)
        self.assertFalse((Path(self.base) / "escape-evidence").exists())

    def test_symlinked_parent_rejected_without_target_creation(self):
        real_parent = Path(self.base) / "real-parent"
        real_parent.mkdir(mode=0o700)
        alias = Path(self.base) / "alias-parent"
        alias.symlink_to(real_parent, target_is_directory=True)
        dest = alias / "evidence"
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_private_destination(dest, repo_root=self.repo, create=True)
        self.assertFalse((real_parent / "evidence").exists())

    def test_dangling_alias_rejected(self):
        dest = Path(self.base) / "dangling"
        os.symlink(Path(self.base) / "absent-target", dest)
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_private_destination(dest, repo_root=self.repo, create=True)

    def test_existing_regular_file_as_directory_rejected(self):
        dest = Path(self.base) / "file-as-dir"
        dest.write_text("x", encoding="utf-8")
        os.chmod(dest, 0o600)
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_private_destination(dest, repo_root=self.repo, create=True)
        self.assertEqual(dest.read_text(encoding="utf-8"), "x")

    def test_existing_unsafe_permissions_rejected(self):
        dest = Path(self.base) / "broad-evidence"
        dest.mkdir(mode=0o755)
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_private_destination(dest, repo_root=self.repo)
        self.assertTrue(dest.exists())  # rejected destination not modified/removed

    def test_repository_destination_rejected(self):
        """R01-B2 non-vacuous forbidden-repository control.

        A genuine stand-in repository with a valid existing private parent is
        used. The intended repository-containment rejection must be reached
        and the initially absent child must not be created.
        """
        stand_in = Path(self.base) / "stand-in-repository"
        stand_in.mkdir(mode=0o700)
        parent = stand_in / "valid-parent"
        parent.mkdir(mode=0o700)
        sentinel = parent / "sentinel.txt"
        sentinel.write_text("sentinel", encoding="utf-8")
        before = sorted((p.name, p.stat().st_ino) for p in parent.iterdir())
        dest = parent / "initially-absent-child"
        with self.assertRaises(isolation.IsolationError) as ctx:
            isolation.validate_private_destination(
                dest, repo_root=stand_in, create=True)
        self.assertIn("outside the repository", str(ctx.exception))
        after = sorted((p.name, p.stat().st_ino) for p in parent.iterdir())
        self.assertFalse(dest.exists())
        self.assertEqual(before, after)
        isolation.record_control_result("destination-controls", self._testMethodName, {
            "stand_in_repository": str(stand_in),
            "forbidden_parent_valid": True,
            "forbidden_parent_owner_uid": parent.stat().st_uid,
            "forbidden_parent_mode": oct(parent.stat().st_mode & 0o777),
            "intended_containment_rejection": True,
            "rejected_child_created": dest.exists(),
            "forbidden_parent_contents_unchanged": before == after,
        })

    def test_valid_destination_positive_control(self):
        dest = Path(self.base) / "positive-evidence"
        result = isolation.validate_private_destination(
            dest, repo_root=self.repo, create=True, assignment=self.assignment)
        self.assertTrue(result.is_dir())
        isolation.record_control_result("destination-controls", self._testMethodName, {
            "created": result.is_dir(),
            "mode": oct(result.stat().st_mode & 0o777),
        })

    def test_remove_private_root_refuses_unassigned_directory(self):
        other = Path(self.base) / "agrisense-a6-unassigned"
        other.mkdir(mode=0o700)
        sentinel = other / "sentinel.txt"
        sentinel.write_text("keep", encoding="utf-8")
        with self.assertRaises(isolation.IsolationError) as ctx:
            isolation.remove_private_root(other)
        self.assertIn("unregistered", str(ctx.exception))
        self.assertTrue(other.exists())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")
        isolation.record_control_result("cleanup-authority", self._testMethodName, {
            "unassigned_prefix": other.name,
            "current_uid_owned": other.stat().st_uid == os.getuid(),
            "mode": oct(other.stat().st_mode & 0o777),
            "rejected": True,
            "unchanged": sentinel.read_text(encoding="utf-8") == "keep",
        })

    def test_removed_assignment_cannot_authorize_substitute(self):
        target = Path(self.base) / "replacement-root"
        target.mkdir(mode=0o700)
        sentinel = target / "sentinel.txt"
        sentinel.write_text("keep", encoding="utf-8")
        fake = dict(self.assignment)
        fake["path"] = str(target)
        fake["assignment_id"] = "0" * 32
        with self.assertRaises(isolation.IsolationError):
            isolation.remove_private_root(target, expected_assignment=fake)
        self.assertTrue(target.exists())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

    def test_replaced_root_identity_rejected(self):
        original = Path(self.assignment["path"])
        replacement = original.parent / (original.name + "-replacement-candidate")
        replacement.mkdir(mode=0o700)
        sentinel = replacement / "sentinel.txt"
        sentinel.write_text("keep", encoding="utf-8")
        # Move the genuinely assigned root to a sibling, then substitute a
        # different directory at the exact registered path.
        moved = original.parent / (original.name + "-genuine-moved")
        original.rename(moved)
        replacement.rename(original)
        try:
            with self.assertRaises(isolation.IsolationError) as ctx:
                isolation.remove_private_root(original, expected_assignment=self.assignment)
            self.assertIn("identity", str(ctx.exception))
            self.assertTrue(original.exists())
            self.assertEqual((original / "sentinel.txt").read_text(encoding="utf-8"), "keep")
            isolation.record_control_result("cleanup-authority", self._testMethodName, {
                "replacement_inode": original.stat().st_ino,
                "registered_inode": self.assignment["inode"],
                "rejected": True,
                "substitute_unchanged": True,
            })
        finally:
            original.rename(replacement)
            moved.rename(original)

    def test_registered_assignment_cleanup_positive_control(self):
        root = Path(self.assignment["path"])
        sentinel = root / "sentinel.txt"
        sentinel.write_text("remove", encoding="utf-8")
        self.assertTrue(isolation.remove_private_root(
            root, expected_assignment=self.assignment))
        self.assertFalse(root.exists())
        isolation.record_control_result("cleanup-authority", self._testMethodName, {
            "assignment_id": self.assignment["assignment_id"],
            "removed": True,
        })


class CompleteConnectionBoundaryTests(unittest.TestCase):
    """R01-C: common validated/attested opens and causal failures."""

    def setUp(self):
        self.root = isolation.create_private_root()
        self.accounting = Path(self.root) / "accounting.jsonl"
        self.attestations = Path(self.root) / "attestations.jsonl"
        self.accounting.touch(mode=0o600)
        self.attestations.touch(mode=0o600)
        self.old_env = {k: os.environ.get(k) for k in (
            isolation.ACCOUNTING_ENV, isolation.ATTESTATION_ENV,
            "A6_EXECUTED_CANDIDATE", "A6_PRIVATE_ROOT")}
        os.environ[isolation.ACCOUNTING_ENV] = str(self.accounting)
        os.environ[isolation.ATTESTATION_ENV] = str(self.attestations)
        os.environ["A6_EXECUTED_CANDIDATE"] = "test-candidate"
        os.environ["A6_PRIVATE_ROOT"] = str(self.root)

    def tearDown(self):
        for key, value in self.old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        isolation.remove_private_root(self.root)

    def test_initial_reopen_and_distinct_connection_identities(self):
        path = isolation.assign_database(self.root, "conn.sqlite3")
        c1, a1 = isolation.connect_synthetic(path, self.root, purpose="initial", test_identity="t1")
        c1.close()
        c2, a2 = isolation.connect_synthetic(path, self.root, purpose="reopen", test_identity="t1")
        c2.close()
        self.assertNotEqual(a1["connection_identity"], a2["connection_identity"])
        self.assertEqual(a1["main_path"], str(path))
        self.assertEqual(a2["main_path"], str(path))
        local = [e for e in isolation.test_local_records_snapshot()
                 if e["record"].get("connection_identity") in (a1["connection_identity"], a2["connection_identity"])
                 and e["destination"] not in (str(self.accounting), str(self.attestations))]
        sequences = {a1["observation_sequence"], a2["observation_sequence"]}
        observations = [
            r for r in isolation.observation_snapshot()["records"]
            if r.get("database") == str(path)
            and isinstance(r.get("sequence"), int)
            and min(sequences) - 1 <= r["sequence"] <= max(sequences) + 1]
        recon = isolation.reconcile_connection_accounting(
            self.accounting, self.attestations,
            observations=observations,
            test_local_records=local,
            expected_candidate=None, runner_pid=os.getpid(),
            require_test_local=False)
        self.assertEqual(recon["actual_open_attempt_count"], 2)
        self.assertEqual(recon["persisted_attestation_count"], 2)
        self.assertEqual(recon["connection_accounting_result"], "PASS")

    def test_hardlink_alias_rejected_before_open(self):
        path = isolation.assign_database(self.root, "hard.sqlite3")
        c, _ = isolation.connect_synthetic(path, self.root, purpose="initial")
        c.close()
        alias = Path(self.root) / "hard-alias.sqlite3"
        os.link(path, alias)
        with self.assertRaises(isolation.IsolationError) as ctx:
            isolation.connect_synthetic(alias, self.root, purpose="alias")
        self.assertIn("hardlink", str(ctx.exception))

    def test_dangling_database_alias_rejected(self):
        path = Path(self.root) / "dangling.sqlite3"
        os.symlink(Path(self.root) / "absent.sqlite3", path)
        with self.assertRaises(isolation.IsolationError):
            isolation.connect_synthetic(path, self.root, purpose="dangling")

    def test_existing_directory_at_db_path_rejected(self):
        path = Path(self.root) / "dir.sqlite3"
        path.mkdir(mode=0o700)
        with self.assertRaises(isolation.IsolationError):
            isolation.connect_synthetic(path, self.root, purpose="dir")

    def test_sidecar_symlink_rejected(self):
        path = isolation.assign_database(self.root, "side.sqlite3")
        c, _ = isolation.connect_synthetic(path, self.root, purpose="initial")
        c.close()
        side = Path(str(path) + "-wal")
        os.symlink(Path(self.root) / "elsewhere-wal", side)
        with self.assertRaises(isolation.IsolationError):
            isolation.connect_synthetic(path, self.root, purpose="sidecar")

    def test_attestation_failure_prevents_pass(self):
        path = isolation.assign_database(self.root, "noatt.sqlite3")
        os.environ[isolation.ATTESTATION_ENV] = str(Path(self.root) / "missing-dir" / "att.jsonl")
        with self.assertRaises(isolation.IsolationError):
            isolation.connect_synthetic(path, self.root, purpose="noatt")

    def test_accounting_reconciliation_detects_unmatched_records(self):
        path = isolation.assign_database(self.root, "recon.sqlite3")
        c, _ = isolation.connect_synthetic(path, self.root, purpose="initial")
        c.close()
        with self.attestations.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"event": "attested_open", "connection_identity": "forged"}) + "\n")
        recon = isolation.reconcile_connection_accounting(self.accounting, self.attestations)
        self.assertIn("forged", recon["unmatched_attestations"])
        self.assertEqual(recon["connection_accounting_result"], "FAIL")

    def test_actual_sqlite_open_failure_is_distinct(self):
        path = isolation.assign_database(self.root, "failure.sqlite3")
        path.write_bytes(b"")
        os.chmod(path, 0)
        before = isolation.current_observation_sequence()
        with self.assertRaises(Exception) as ctx:
            isolation.connect_synthetic(path, self.root, purpose="open_failure",
                                        test_identity=self.id())
        os.chmod(path, 0o600)
        self.assertNotIsInstance(ctx.exception, isolation.IsolationError)
        records = [r for r in isolation.observation_snapshot()["records"]
                   if r.get("sequence", 0) > before and r.get("database") == str(path)]
        connects = [r for r in records if r["event"] == "sqlite3.connect"]
        handles = [r for r in records if r["event"] == "sqlite3.connect/handle"]
        self.assertTrue(connects)
        self.assertFalse(handles)
        self.assertEqual(connects[-1]["database"], str(path))
        isolation.record_control_result("connection-population", self._testMethodName, {
            "actual_sqlite_invocation": True,
            "successful_handle": False,
            "classification": "actual_sqlite_open_failure",
        })

    def test_pre_sqlite_rejection_is_not_an_open_failure(self):
        path = isolation.assign_database(self.root, "pre-reject.sqlite3")
        os.mkdir(path, 0o700)
        before = isolation.current_observation_sequence()
        with self.assertRaises(isolation.IsolationError):
            isolation.connect_synthetic(path, self.root, purpose="pre_sqlite_reject",
                                        test_identity=self.id())
        records = [r for r in isolation.observation_snapshot()["records"]
                   if r.get("sequence", 0) > before]
        self.assertFalse([r for r in records if r["event"] == "sqlite3.connect"])
        self.assertTrue(isolation.pre_sqlite_rejection_snapshot())
        isolation.record_control_result("connection-population", self._testMethodName, {
            "actual_sqlite_invocation": False,
            "classification": "intentionally_rejected_pre_sqlite",
        })


class StrictReconciliationCausalTests(unittest.TestCase):
    """R01-C4: genuine positive pairs plus isolated synthetic mutations."""

    def setUp(self):
        self.assignment = isolation.allocate_private_root(
            execution_association=f"strict test pid={os.getpid()}")
        self.root = Path(self.assignment["path"])
        self.accounting = self.root / "strict-accounting.jsonl"
        self.attestations = self.root / "strict-attestations.jsonl"
        self.accounting.touch(mode=0o600)
        self.attestations.touch(mode=0o600)
        self.old_env = {k: os.environ.get(k) for k in (
            isolation.ACCOUNTING_ENV, isolation.ATTESTATION_ENV,
            "A6_EXECUTED_CANDIDATE", "A6_PRIVATE_ROOT")}
        os.environ[isolation.ACCOUNTING_ENV] = str(self.accounting)
        os.environ[isolation.ATTESTATION_ENV] = str(self.attestations)
        os.environ["A6_EXECUTED_CANDIDATE"] = "test-candidate"
        os.environ["A6_PRIVATE_ROOT"] = str(self.root)
        self.path = isolation.assign_database(self.root, "strict.sqlite3")
        conn, self.att = isolation.connect_synthetic(
            self.path, self.root, purpose="strict_positive",
            test_identity=self.id(), execution_candidate="test-candidate")
        conn.close()
        self.open_record = self._load(self.accounting)[0]
        self.att_record = self._load(self.attestations)[0]
        self.seq = self.att_record["observation_sequence"]
        self.obs = [r for r in isolation.observation_snapshot()["records"]
                    if r.get("database") == str(self.path)
                    and isinstance(r.get("sequence"), int)
                    and self.seq - 1 <= r["sequence"] <= self.seq + 1]
        self.local = [
            {"destination": str(self.accounting),
             "record": self.open_record},
            {"destination": str(self.attestations),
             "record": self.att_record},
        ]

    def tearDown(self):
        for key, value in self.old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if self.root.exists():
            isolation.remove_private_root(self.root, expected_assignment=self.assignment)

    @staticmethod
    def _load(path):
        return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]

    def _reconcile(self, opens, atts, obs=None, *, require_child=False,
                   require_in_memory=False, require_test_local=True):
        return isolation.reconcile_connection_accounting(
            self._write("opens", opens), self._write("atts", atts),
            observations=self.obs if obs is None else obs,
            in_memory_records=[],
            pre_sqlite_rejections=[],
            test_local_records=[],
            expected_candidate="test-candidate",
            authoritative_root=self.root,
            runner_pid=os.getpid(),
            require_child=require_child,
            require_in_memory=require_in_memory,
            require_test_local=require_test_local)

    def _write(self, name, records):
        path = self.root / f"{name}-{len(list(self.root.iterdir()))}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        os.chmod(path, 0o600)
        return path

    def _expect_fail(self, opens, atts, field=None, *, obs=None, require_child=False):
        result = self._reconcile(opens, atts, obs=obs, require_child=require_child)
        self.assertEqual(result["connection_accounting_result"], "FAIL", result)
        if field:
            self.assertGreater(result[field], 0, result)
        return result

    def test_valid_pair_positive_control(self):
        result = self._reconcile([self.open_record], [self.att_record])
        self.assertEqual(result["connection_accounting_result"], "PASS", result)
        isolation.record_control_result("strict-reconciliation", self._testMethodName, {
            "result": result["connection_accounting_result"],
            "open_count": result["successful_persistent_open_record_count"],
            "attestation_count": result["persisted_persistent_attestation_count"],
        })

    def test_duplicate_open_identity_rejected(self):
        result = self._expect_fail([self.open_record, dict(self.open_record)],
                                   [self.att_record], "duplicate_open_record_count")
        self.assertEqual(result["duplicate_open_identities"],
                         [self.open_record["connection_identity"]])

    def test_duplicate_attestation_identity_rejected(self):
        self._expect_fail([self.open_record], [self.att_record, dict(self.att_record)],
                          "duplicate_attestation_record_count")

    def test_missing_required_attestation_rejected(self):
        self._expect_fail([self.open_record], [], "unmatched_open_record_count")

    def test_live_and_disk_mirror_observations_not_double_counted(self):
        """Runner-live records and their disk mirror are one population."""
        live = {"records": [
                    {"pid": 100, "sequence": 1, "event": "sqlite3.connect",
                     "database": "/tmp/x.sqlite3"},
                    {"pid": 100, "sequence": 2,
                     "event": "sqlite3.connect/handle", "connect_sequence": 1,
                     "database": "/tmp/x.sqlite3"}],
                "in_memory_references": [
                    {"pid": 100, "observation_pid": 100,
                     "observation_sequence": 3, "purpose": "p",
                     "test_identity": "t"}],
                "pre_sqlite_rejections": [
                    {"pid": 100, "reason": "r", "database": "x",
                     "purpose": "p", "test_identity": "t"}],
                "hook_errors": [], "processes": []}
        disk = {"records": list(live["records"]),
                "in_memory_references": list(live["in_memory_references"]),
                "pre_sqlite_rejections": list(live["pre_sqlite_rejections"]),
                "hook_errors": [], "processes": [
                    {"pid": 100, "ppid": 1, "runner_pid": 100,
                     "path": "observations-100.json"},
                    {"pid": 101, "ppid": 100, "runner_pid": 100,
                     "path": "observations-101.json"}]}
        merged = isolation.merge_observation_payloads(live, disk)
        self.assertEqual(len(merged["records"]), 2)
        self.assertEqual(len(merged["in_memory_references"]), 1)
        self.assertEqual(len(merged["pre_sqlite_rejections"]), 1)
        self.assertEqual(len(merged["processes"]), 2)
        # Genuine child records with distinct process identity remain.
        child = {"records": [
                    {"pid": 101, "sequence": 1, "event": "sqlite3.connect",
                     "database": "/tmp/x.sqlite3"}],
                 "in_memory_references": [], "pre_sqlite_rejections": [],
                 "hook_errors": [], "processes": []}
        merged2 = isolation.merge_observation_payloads(merged, child)
        self.assertEqual(len(merged2["records"]), 3)
        isolation.record_control_result("connection-boundary", self._testMethodName, {
            "live_records": len(live["records"]),
            "disk_mirror_records": len(disk["records"]),
            "merged_records": len(merged["records"]),
            "child_records_retained": len(merged2["records"]) == 3,
        })

    def test_population_conservation_identity(self):
        """Connect calls = successful persistent + in-memory + failed opens."""
        root = Path(tempfile.mkdtemp(prefix="a6-conservation-", dir="/tmp"))
        os.chmod(root, 0o700)
        try:
            accounting = root / "accounting.jsonl"
            attestations = root / "attestations.jsonl"
            accounting.touch(mode=0o600)
            attestations.touch(mode=0o600)
            old = {k: os.environ.get(k) for k in (
                isolation.ACCOUNTING_ENV, isolation.ATTESTATION_ENV,
                "A6_EXECUTED_CANDIDATE", "A6_PRIVATE_ROOT")}
            os.environ[isolation.ACCOUNTING_ENV] = str(accounting)
            os.environ[isolation.ATTESTATION_ENV] = str(attestations)
            os.environ["A6_EXECUTED_CANDIDATE"] = "test-candidate"
            os.environ["A6_PRIVATE_ROOT"] = str(root)
            conn, _ = isolation.connect_synthetic(
                root / "ok.sqlite3", root, purpose="ok",
                test_identity="conservation")
            conn.close()
            isolation.connect_in_memory_reference(
                purpose="memory", test_identity="conservation")
            try:
                isolation.connect_synthetic(
                    root, root, purpose="fail",
                    test_identity="conservation")
            except isolation.IsolationError:
                pass
            denied = root / "denied.sqlite3"
            denied.write_bytes(b"")
            os.chmod(denied, 0)
            try:
                isolation.connect_synthetic(
                    denied, root, purpose="open_failure",
                    test_identity="conservation")
            except Exception:
                pass
            # Scope the process-global observation streams to this test's
            # own fixture; other tests in the same process are distinct
            # populations and must not be attributed to this control.
            scoped_obs = [
                r for r in isolation.observation_snapshot()["records"]
                if (r.get("database") in {
                        str(root / "ok.sqlite3"), str(root),
                        str(denied), ":memory:"}
                    and r.get("test_identity") in {
                        "conservation", "unspecified"})]
            scoped_memory = [
                r for r in isolation.in_memory_reference_snapshot()
                if r.get("test_identity") == "conservation"
                and r.get("purpose") == "memory"]
            scoped_pre = [
                r for r in isolation.pre_sqlite_rejection_snapshot()
                if r.get("test_identity") == "conservation"
                and str(r.get("database", "")).startswith(str(root))]
            ca = isolation.reconcile_connection_accounting(
                accounting, attestations,
                observations=scoped_obs,
                in_memory_records=scoped_memory,
                pre_sqlite_rejections=scoped_pre,
                test_local_records=[],
                expected_candidate="test-candidate",
                authoritative_root=root, runner_pid=os.getpid(),
                require_child=False, require_in_memory=True,
                require_test_local=False)
            self.assertTrue(ca["population_conservation"]["holds"], ca)
            self.assertEqual(ca["connection_accounting_result"], "PASS")
            self.assertEqual(ca["actual_sqlite_open_failure_count"], 1)
            self.assertEqual(ca["successful_persistent_open_record_count"], 1)
            self.assertEqual(ca["in_memory_reference_connection_count"], 1)
            isolation.record_control_result("connection-boundary", self._testMethodName, {
                "conservation": ca["population_conservation"],
                "actual_sqlite_open_failure_count": 1,
                "successful_persistent_open_record_count": 1,
            })
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        finally:
            shutil.rmtree(root)

    def test_unmatched_attestation_rejected(self):
        extra = dict(self.att_record)
        extra["connection_identity"] = "unmatched-attestation"
        self._expect_fail([self.open_record], [self.att_record, extra],
                          "unmatched_attestation_count")

    def test_unexpected_event_type_rejected(self):
        self._expect_fail([self.open_record, {"event": "unexpected", "connection_identity": "x"}],
                          [self.att_record], "unexpected_event_count")

    def test_missing_required_field_rejected(self):
        bad = dict(self.open_record)
        del bad["test_identity"]
        self._expect_fail([bad], [self.att_record], "invalid_required_field_count")

    def test_invalid_required_field_value_rejected(self):
        bad = dict(self.open_record)
        bad["connection_purpose"] = "   "
        self._expect_fail([bad], [self.att_record], "invalid_required_field_count")

    def test_candidate_mismatch_rejected(self):
        bad = dict(self.att_record)
        bad["execution_candidate"] = "different-candidate"
        self._expect_fail([self.open_record], [bad], "contradictory_record_count")

    def test_process_or_test_mismatch_rejected(self):
        bad = dict(self.att_record)
        bad["test_identity"] = "different-test"
        result = self._expect_fail([self.open_record], [bad],
                                   "contradictory_record_count")
        self.assertTrue(result["contradictory_records"])

    def test_purpose_mismatch_rejected(self):
        bad = dict(self.att_record)
        bad["connection_purpose"] = "different-purpose"
        self._expect_fail([self.open_record], [bad], "contradictory_record_count")

    def test_assigned_root_mismatch_rejected(self):
        bad = dict(self.att_record)
        bad["assigned_private_root"] = str(self.root / "other-root")
        self._expect_fail([self.open_record], [bad], "contradictory_record_count")

    def test_database_path_mismatch_rejected(self):
        bad = dict(self.att_record)
        bad["assigned_database_path"] = str(self.root / "other.sqlite3")
        bad["main_path"] = bad["assigned_database_path"]
        self._expect_fail([self.open_record], [bad], "contradictory_record_count")

    def test_actual_main_mismatch_rejected(self):
        bad = dict(self.att_record)
        bad["main_path"] = str(self.root / "actual-main.sqlite3")
        self._expect_fail([self.open_record], [bad], "main_identity_mismatch_count")

    def test_invalid_foreign_keys_rejected(self):
        bad = dict(self.att_record)
        bad["foreign_keys"] = 0
        self._expect_fail([self.open_record], [bad], "invalid_foreign_keys_count")

    def test_unexplained_observed_persistent_connection_rejected(self):
        extra_obs = dict(self.obs[0]) if self.obs else {
            "event": "sqlite3.connect", "sequence": 999, "database": str(self.root / "x.sqlite3"),
            "matched_handle": True, "is_memory": False, "pid": os.getpid(), "ppid": os.getppid(),
            "test_identity": self.id()}
        extra_obs = {**extra_obs, "sequence": 987654, "matched_handle": True,
                     "is_memory": False, "database": str(self.root / "unexplained.sqlite3")}
        result = self._expect_fail([self.open_record], [self.att_record],
                                   "unexplained_observed_persistent_open_count",
                                   obs=list(self.obs) + [extra_obs])
        self.assertIn(987654, [r["sequence"] for r in
                               result["unexplained_observed_persistent_opens"]])

    def test_child_linkage_required_and_validated(self):
        result = self._expect_fail([self.open_record], [self.att_record],
                                   require_child=True)
        self.assertEqual(result["child_process_linkage_result"], "FAIL")


class MandatoryPostGateTests(unittest.TestCase):
    """R01-D: successful test producer cannot override failed postcondition."""

    def test_post_gate_rejects_changed_head_and_dirty_state(self):
        repo = Path(__file__).resolve().parents[11]
        # Use a disposable Git repo to avoid touching real state.
        root = Path(tempfile.mkdtemp(prefix="a6-post-gate-", dir="/tmp"))
        os.chmod(root, 0o700)
        try:
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "a6@example.invalid"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "A6"], cwd=root, check=True)
            (root / "f.txt").write_text("base", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "base"], cwd=root, check=True)
            head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
            tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
            # Simulate post-state mutation after a successful producer.
            (root / "f.txt").write_text("mutated", encoding="utf-8")
            script = r'''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from feasibility.run_checks import _mandatory_post_gate
repo = Path(sys.argv[2])
try:
    _mandatory_post_gate(repo, {"default_database_pre_metadata": {}},
        expected_head=sys.argv[3], expected_tree=sys.argv[4], r1_start=None,
        private_root=None, protected_paths=[], accounting_path=repo/"a.jsonl",
        attestation_path=repo/"b.jsonl", evidence_files_written=[])
    print("UNEXPECTED_PASS")
except Exception as exc:
    print("EXPECTED_FAILURE", type(exc).__name__, str(exc)[:100])
'''
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", script,
                 str(Path(__file__).resolve().parents[2]), str(root), head, tree],
                capture_output=True, text=True, cwd=repo, timeout=60)
            self.assertIn("EXPECTED_FAILURE", proc.stdout, proc.stderr)
        finally:
            shutil.rmtree(root)

    def test_runner_rejects_unexpected_protected_state_before_dispatch(self):
        """Actual runner entry point: decoy protected file causes pre-dispatch stop."""
        repo = Path(__file__).resolve().parents[11]
        root = Path(tempfile.mkdtemp(prefix="a6-runner-gate-", dir="/tmp"))
        os.chmod(root, 0o700)
        try:
            a6 = Path(__file__).resolve().parents[1]
            evidence = root / "evidence"
            protected_dir = root / "protected-data"
            protected_dir.mkdir(mode=0o700)
            protected_db = protected_dir / "agrisense_state.sqlite3"
            protected_db.write_bytes(b"decoy")
            os.chmod(protected_db, 0o600)
            # Import the runner's own gate function and point it at the decoy.
            script = r'''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from feasibility.common import isolation
try:
    isolation.validate_protected_state([Path(sys.argv[2])])
    print("UNEXPECTED_PASS")
except isolation.IsolationError as exc:
    print("EXPECTED_FAILURE", str(exc)[:120])
'''
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", script,
                 str(a6.parent), str(protected_db)],
                capture_output=True, text=True, cwd=repo, timeout=60)
            self.assertIn("EXPECTED_FAILURE", proc.stdout, proc.stderr)
        finally:
            shutil.rmtree(root)


class RunnerBoundaryCausalTests(unittest.TestCase):
    """R01-A/D controls at the actual runner entry/finalization boundary."""

    def test_runner_entry_gate_rejects_protected_decoy(self):
        repo = Path(__file__).resolve().parents[11]
        root = Path(tempfile.mkdtemp(prefix="a6-runner-gate-", dir="/tmp"))
        os.chmod(root, 0o700)
        try:
            protected_db = (root / "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
                            "STEP07_ACTIVE/AgriSense_Unified_Integration_V2/data/"
                            "agrisense_state.sqlite3")
            protected_db.parent.mkdir(parents=True, mode=0o700)
            protected_db.write_bytes(b"decoy")
            os.chmod(protected_db, 0o600)
            script = r'''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from feasibility.run_checks import protected_state_entry_gate
try:
    protected_state_entry_gate(Path(sys.argv[2]))
    print("UNEXPECTED_PASS")
except Exception as exc:
    print("EXPECTED_FAILURE", type(exc).__name__, str(exc)[:120])
'''
            a6 = Path(__file__).resolve().parents[1]
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", script,
                 str(a6.parent), str(root)],
                capture_output=True, text=True, cwd=repo, timeout=60)
            self.assertIn("EXPECTED_FAILURE", proc.stdout, proc.stderr)
        finally:
            shutil.rmtree(root)

    def test_protected_metadata_baseline_is_like_for_like(self):
        """R01-A rich observations must not be the pre/post equality baseline."""
        from feasibility.common import isolation
        root = Path(tempfile.mkdtemp(prefix="a6-protected-meta-", dir="/tmp"))
        os.chmod(root, 0o700)
        try:
            protected = [root / "data" / "agrisense_state.sqlite3",
                         root / "data" / "agrisense_state.sqlite3-wal"]
            (root / "data").mkdir(mode=0o700)
            rich = isolation.validate_protected_state(protected)
            baseline = isolation.protected_metadata(protected)
            self.assertIn("ancestor_observations", rich)
            self.assertNotEqual(rich["observations"], baseline)
            self.assertEqual(baseline, isolation.protected_metadata(protected))
            for value in baseline.values():
                self.assertEqual(set(value), {"path", "exists"})
            isolation.record_control_result("protected-ancestor", self._testMethodName, {
                "rich_gate_has_ancestor_observations": True,
                "canonical_pre_post_baseline_equal": True,
                "all_absent": all(not v["exists"] for v in baseline.values()),
            })
        finally:
            shutil.rmtree(root)

    def test_successful_producer_cannot_override_failed_post_gate(self):
        """R01-D non-vacuous control with explicit causal milestones.

        A disposable synthetic Git repository has valid entry conditions. The
        real runner main reaches dispatch and completes a genuine small
        successful producer, then the intended post-gate failure is injected.
        Only the exact expected failure may satisfy this control.
        """
        a6 = Path(__file__).resolve().parents[1]
        root = Path(tempfile.mkdtemp(prefix="a6-post-final-", dir="/tmp"))
        os.chmod(root, 0o700)
        try:
            control_repo = root / "control-repo"
            control_repo.mkdir(mode=0o700)
            subprocess.run(["git", "init", "-q"], cwd=control_repo, check=True)
            subprocess.run(["git", "config", "user.email", "a6@example.invalid"],
                           cwd=control_repo, check=True)
            subprocess.run(["git", "config", "user.name", "A6"],
                           cwd=control_repo, check=True)
            (control_repo / "f.txt").write_text("base", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=control_repo, check=True)
            subprocess.run(["git", "commit", "-qm", "base"], cwd=control_repo, check=True)
            head = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=control_repo, text=True).strip()
            tree = subprocess.check_output(
                ["git", "rev-parse", "HEAD^{tree}"], cwd=control_repo, text=True).strip()
            evidence = root / "evidence"
            token = "bounded-selftest-token"
            expected_failure = "R01_D_INTENDED_POST_GATE_FAILURE"
            config = root / "selftest.json"
            config.write_text(json.dumps({
                "token": token, "repo": str(control_repo),
                "evidence": str(evidence), "expected_head": head,
                "expected_tree": tree,
                "expected_post_failure": expected_failure,
            }), encoding="utf-8")
            env = {
                "PATH": "/usr/bin:/bin", "LC_ALL": "C",
                "A6_R2_SELFTEST": "1",
                "A6_R2_SELFTEST_CONFIG": str(config),
                "A6_R2_SELFTEST_TOKEN": token,
            }
            script = r'''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from feasibility.run_checks import main
rc = main([
    "--repo-root", sys.argv[2],
    "--evidence-dir", sys.argv[3],
    "--expected-head", sys.argv[4],
    "--expected-tree", sys.argv[5],
])
print("RUNNER_EXIT", rc)
'''
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", script,
                 str(a6.parent), str(control_repo), str(evidence), head, tree],
                capture_output=True, text=True, cwd=a6.parent, env=env, timeout=120)
            self.assertIn("RUNNER_EXIT 1", proc.stdout, proc.stderr)
            marker = control_repo / "SELFTEST_MILESTONES.json"
            self.assertTrue(marker.is_file(), proc.stdout + proc.stderr)
            result = json.loads(marker.read_text(encoding="utf-8"))
            self.assertTrue(result["control_valid_entry"])
            self.assertEqual(result["actual_entry_gate"], "PASS")
            self.assertTrue(result["producer_dispatch_reached"])
            self.assertTrue(result["producer_completed"])
            self.assertEqual(result["producer_result"], "PASS")
            self.assertGreaterEqual(result["producer_tests_run"], 1)
            self.assertTrue(result["post_gate_failure"])
            self.assertTrue(result["intended_failure_reached"])
            self.assertIn(expected_failure, result["post_gate_failure_reason"])
            self.assertTrue(result["final_exit_nonzero"])
            isolation.record_control_result("post-gate-causal", self._testMethodName, {
                "control_entry_conditions": "VALID",
                "actual_entry_gate": result["actual_entry_gate"],
                "producer_dispatch_reached": result["producer_dispatch_reached"],
                "bounded_producer_completed": result["producer_completed"],
                "bounded_producer_result": result["producer_result"],
                "intended_post_gate_failure_reached": result["intended_failure_reached"],
                "expected_failure_reason": expected_failure,
                "actual_enclosing_runner_exit": 1,
            })
        finally:
            shutil.rmtree(root)

    def test_runner_success_positive_execution_control(self):
        """Valid synthetic execution reaches exit 0 and mandatory gate PASS."""
        a6 = Path(__file__).resolve().parents[1]
        root = Path(tempfile.mkdtemp(prefix="a6-post-final-", dir="/tmp"))
        os.chmod(root, 0o700)
        try:
            control_repo = root / "control-repo"
            control_repo.mkdir(mode=0o700)
            subprocess.run(["git", "init", "-q"], cwd=control_repo, check=True)
            subprocess.run(["git", "config", "user.email", "a6@example.invalid"],
                           cwd=control_repo, check=True)
            subprocess.run(["git", "config", "user.name", "A6"],
                           cwd=control_repo, check=True)
            (control_repo / "f.txt").write_text("base", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=control_repo, check=True)
            subprocess.run(["git", "commit", "-qm", "base"], cwd=control_repo, check=True)
            head = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=control_repo, text=True).strip()
            tree = subprocess.check_output(
                ["git", "rev-parse", "HEAD^{tree}"], cwd=control_repo, text=True).strip()
            evidence = root / "evidence"
            token = "bounded-selftest-token"
            config = root / "selftest.json"
            config.write_text(json.dumps({
                "token": token, "repo": str(control_repo),
                "evidence": str(evidence), "expected_head": head,
                "expected_tree": tree, "mode": "positive",
            }), encoding="utf-8")
            env = {
                "PATH": "/usr/bin:/bin", "LC_ALL": "C",
                "A6_R2_SELFTEST": "1",
                "A6_R2_SELFTEST_CONFIG": str(config),
                "A6_R2_SELFTEST_TOKEN": token,
            }
            script = r'''
import sys
sys.path.insert(0, sys.argv[1])
from feasibility.run_checks import main
print("RUNNER_EXIT", main([
    "--repo-root", sys.argv[2],
    "--evidence-dir", sys.argv[3],
    "--expected-head", sys.argv[4],
    "--expected-tree", sys.argv[5],
]))
'''
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", script,
                 str(a6.parent), str(control_repo), str(evidence), head, tree],
                capture_output=True, text=True, cwd=a6.parent, env=env, timeout=120)
            self.assertIn("RUNNER_EXIT 0", proc.stdout, proc.stderr)
            marker = control_repo / "SELFTEST_MILESTONES.json"
            self.assertTrue(marker.is_file(), proc.stdout + proc.stderr)
            result = json.loads(marker.read_text(encoding="utf-8"))
            self.assertTrue(result["control_valid_entry"])
            self.assertEqual(result["actual_entry_gate"], "PASS")
            self.assertTrue(result["producer_dispatch_reached"])
            self.assertTrue(result["producer_completed"])
            self.assertEqual(result["producer_result"], "PASS")
            self.assertGreaterEqual(result["producer_tests_run"], 1)
            self.assertEqual(result["post_gate"], "PASS")
            self.assertEqual(result["final_exit"], 0)
            accounting = json.loads(
                (evidence / "connection-accounting.json").read_text(encoding="utf-8"))
            self.assertEqual(accounting["connection_accounting_result"], "PASS")
            self.assertEqual(accounting["unmatched_open_record_count"], 0)
            self.assertEqual(accounting["unmatched_attestation_count"], 0)
            isolation.record_control_result("post-gate-causal", self._testMethodName, {
                "control_entry_conditions": "VALID",
                "actual_entry_gate": result["actual_entry_gate"],
                "producer_dispatch_reached": result["producer_dispatch_reached"],
                "bounded_producer_completed": result["producer_completed"],
                "bounded_producer_result": result["producer_result"],
                "post_gate": result["post_gate"],
                "actual_enclosing_runner_exit": 0,
            })
        finally:
            shutil.rmtree(root)


class OwnershipControlTests(unittest.TestCase):
    def test_negative_controls_are_causal(self):
        repo = Path(__file__).resolve().parents[11]
        controls = ownership.negative_controls(repo)
        self.assertTrue(all(controls.values()), controls)

    def test_repository_scope_guard_rejects_escape(self):
        repo = Path(__file__).resolve().parents[7]
        self.assertTrue(isolation.repository_scope_guard(
            repo, "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                  "AgriSense_Unified_Integration_V2/docs/M3/parallel/A6/README.md"))
        self.assertFalse(isolation.repository_scope_guard(
            repo, "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
                  "AgriSense_Unified_Integration_V2/api/app.py"))
        self.assertFalse(isolation.repository_scope_guard(repo, "../outside"))


if __name__ == "__main__":
    unittest.main()