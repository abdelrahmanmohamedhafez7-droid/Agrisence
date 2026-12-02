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
            shutil.rmtree(root)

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
            shutil.rmtree(root)


class ProtectedStateGateTests(unittest.TestCase):
    """R01-A: actual production-facing runner gate, synthetic decoys only."""

    def setUp(self):
        self.root = isolation.create_private_root()
        self.protected_db = Path(self.root) / "protected-state" / "agrisense_state.sqlite3"
        self.protected_db.parent.mkdir(mode=0o700)
        self.paths = [self.protected_db] + [
            Path(str(self.protected_db) + s) for s in isolation.SIDECARS]

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_complete_absence_is_accepted(self):
        result = isolation.validate_protected_state(self.paths)
        self.assertTrue(result["accepted_absence"])
        self.assertEqual(result["unexpected_existing_count"], 0)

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
        self.base = isolation.create_private_root()
        self.repo = Path(__file__).resolve().parents[11]

    def tearDown(self):
        shutil.rmtree(self.base)

    def test_valid_destination_created_with_private_mode(self):
        dest = Path(self.base) / "evidence-root"
        result = isolation.validate_private_destination(
            dest, repo_root=self.repo, create=True)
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
        dest = self.repo / "Acrisence" / "should-not-exist"
        with self.assertRaises(isolation.IsolationError):
            isolation.validate_private_destination(dest, repo_root=self.repo, create=True)
        self.assertFalse(dest.exists())

    def test_remove_private_root_refuses_unassigned_directory(self):
        other = Path(self.base) / "not-assigned"
        other.mkdir(mode=0o700)
        with self.assertRaises(isolation.IsolationError):
            isolation.remove_private_root(other)
        self.assertTrue(other.exists())


class CompleteConnectionBoundaryTests(unittest.TestCase):
    """R01-C: common validated/attested opens and causal failures."""

    def setUp(self):
        self.root = isolation.create_private_root()
        self.accounting = Path(self.root) / "accounting.jsonl"
        self.attestations = Path(self.root) / "attestations.jsonl"
        self.accounting.touch(mode=0o600)
        self.attestations.touch(mode=0o600)
        self.old_env = {k: os.environ.get(k) for k in (
            isolation.ACCOUNTING_ENV, isolation.ATTESTATION_ENV, "A6_EXECUTED_CANDIDATE")}
        os.environ[isolation.ACCOUNTING_ENV] = str(self.accounting)
        os.environ[isolation.ATTESTATION_ENV] = str(self.attestations)
        os.environ["A6_EXECUTED_CANDIDATE"] = "test-candidate"

    def tearDown(self):
        for key, value in self.old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.root)

    def test_initial_reopen_and_distinct_connection_identities(self):
        path = isolation.assign_database(self.root, "conn.sqlite3")
        c1, a1 = isolation.connect_synthetic(path, self.root, purpose="initial", test_identity="t1")
        c1.close()
        c2, a2 = isolation.connect_synthetic(path, self.root, purpose="reopen", test_identity="t1")
        c2.close()
        self.assertNotEqual(a1["connection_identity"], a2["connection_identity"])
        self.assertEqual(a1["main_path"], str(path))
        self.assertEqual(a2["main_path"], str(path))
        recon = isolation.reconcile_connection_accounting(self.accounting, self.attestations)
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

    def test_successful_producer_cannot_override_failed_post_gate(self):
        """Run the real runner main with an empty passing suite and force the
        mandatory post gate to fail. Final exit must be nonzero."""
        a6 = Path(__file__).resolve().parents[1]
        root = Path(tempfile.mkdtemp(prefix="a6-post-final-", dir="/tmp"))
        os.chmod(root, 0o700)
        try:
            evidence = root / "evidence"
            script = r'''
import sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, sys.argv[1])
import feasibility.run_checks as rc
repo = Path(sys.argv[2])
evidence = Path(sys.argv[3])
# Replace the suite with an empty successful producer while keeping the real
# main entry, evidence handling and mandatory finalization boundary.
class EmptyLoader:
    def loadTestsFromName(self, name):
        return unittest.TestSuite()
with mock.patch.object(rc.unittest, "TestLoader", return_value=EmptyLoader()), \
     mock.patch.object(rc, "_mandatory_post_gate",
                       side_effect=RuntimeError("INJECTED_POST_FAILURE")):
    rc_code = rc.main([
        "--repo-root", str(repo), "--evidence-dir", str(evidence),
        "--expected-head", __import__("subprocess").check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip(),
        "--expected-tree", __import__("subprocess").check_output(
            ["git", "rev-parse", "HEAD^{tree}"], cwd=repo, text=True).strip(),
        "--r1-start-head", "1aefcfe501144747d8398ad5823c914509f907f8",
    ])
print("RUNNER_EXIT", rc_code)
'''
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", script,
                 str(a6.parent), str(Path(__file__).resolve().parents[11]), str(evidence)],
                capture_output=True, text=True, cwd=Path(__file__).resolve().parents[11],
                timeout=120)
            self.assertIn("RUNNER_EXIT 1", proc.stdout, proc.stderr)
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