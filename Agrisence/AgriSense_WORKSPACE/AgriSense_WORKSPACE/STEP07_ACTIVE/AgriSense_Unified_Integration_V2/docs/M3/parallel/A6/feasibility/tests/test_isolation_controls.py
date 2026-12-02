"""Causal negative controls for environment, containment and ownership."""
from __future__ import annotations

import os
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
            import shutil
            shutil.rmtree(root)

    def test_decoy_isolation_controls(self):
        root = isolation.create_private_root()
        try:
            result = isolation.safe_decoy_control(root)
            self.assertTrue(all(result.values()), result)
        finally:
            import shutil
            shutil.rmtree(root)

    def test_traversal_and_symlink_database_paths_rejected(self):
        root = isolation.create_private_root()
        try:
            with self.assertRaises(isolation.IsolationError):
                isolation.assign_database(root, "../escape.sqlite3")
            target = Path(root) / "real.sqlite3"
            target.write_bytes(b"")
            link = Path(root) / "link.sqlite3"
            link.symlink_to(target)
            with self.assertRaises(isolation.IsolationError):
                isolation.assign_database(root, "link.sqlite3")
            self.assertTrue(isolation.is_contained_path(root, target))
            self.assertFalse(isolation.is_contained_path(root, Path(root).parent / "outside.sqlite3"))
        finally:
            import shutil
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
        self.assertFalse(isolation.repository_scope_guard(
            repo, "../outside"))


if __name__ == "__main__":
    unittest.main()
