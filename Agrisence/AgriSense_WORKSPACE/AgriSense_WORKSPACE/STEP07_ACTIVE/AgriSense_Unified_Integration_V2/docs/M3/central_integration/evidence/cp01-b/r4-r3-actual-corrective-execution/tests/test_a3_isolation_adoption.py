"""Host-only controls for the adopted A3/isolation boundary; no app imports."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

BACKEND = Path(__file__).resolve().parents[7]
HELPER = BACKEND / "scripts/f02_b3_2_runtime/database_isolation.py"
LAUNCHER = BACKEND / "scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py"
WRAPPER = BACKEND / "scripts/f02_b3_2_runtime/parallel_a3/a3_run.py"
PLUGIN = BACKEND / "scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py"


def load_helper():
    spec = importlib.util.spec_from_file_location("database_isolation", HELPER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def make_layout(root: Path) -> dict[str, str]:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    a3 = root / "a3-runtime"
    assignment_root = a3 / "db-assignments"
    assignment = assignment_root / "a3-test-0001"
    tmp_parent = a3 / "tmp"
    tmpdir = tmp_parent / "pytest-a3-test-0001"
    postdir = a3 / "evidence" / "poststate"
    for path in (a3, assignment_root, assignment, tmp_parent, tmpdir, postdir):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path, 0o700)
    database = assignment / "state.sqlite3"
    fd = os.open(database, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    os.close(fd)
    post_state = postdir / "a3-test-0001.json"
    return {
        "A3_ROOT": str(a3),
        "A3_DB_ASSIGNMENT_ROOT": str(assignment_root),
        "A3_LANE_PROCESS_DIR": str(assignment),
        "AGRISENSE_DB_PATH": str(database),
        "AGRISENSE_ISOLATION_ASSIGNED_DB": str(database),
        "AGRISENSE_ISOLATION_ROOT": str(root),
        "AGRISENSE_ISOLATION_REPORT": str(post_state.with_suffix(".isolation.json")),
        "TMPDIR": str(tmpdir),
        "A3_POST_STATE_PATH": str(post_state),
    }


class A3IsolationAdoptionTests(unittest.TestCase):
    def test_a3_layout_uses_one_authoritative_assignment(self):
        helper = load_helper()
        with tempfile.TemporaryDirectory() as td:
            env = make_layout(Path(td))
            cfg = helper.validate_a3_assignment(env)
            self.assertEqual(cfg.assigned_database, Path(env["AGRISENSE_DB_PATH"]))
            self.assertEqual(cfg.root, Path(env["A3_DB_ASSIGNMENT_ROOT"]))
            self.assertEqual(cfg.report_path, Path(env["A3_POST_STATE_PATH"]).with_suffix(".isolation.json"))
            self.assertFalse(cfg.report_path.exists())
            self.assertEqual({p.name for p in Path(env["A3_LANE_PROCESS_DIR"]).iterdir()}, {"state.sqlite3"})

    def test_forbidden_variable_and_assignment_substitution_fail_closed(self):
        helper = load_helper()
        with tempfile.TemporaryDirectory() as td:
            env = make_layout(Path(td))
            with self.assertRaises(helper.DatabaseIsolationError):
                helper.validate_a3_assignment({**env, "AGRISENCE_DB_PATH": "/tmp/forbidden.sqlite3"})
            with self.assertRaises(helper.DatabaseIsolationError):
                helper.validate_a3_assignment({**env, "AGRISENSE_DB_PATH": str(Path(td) / "elsewhere.sqlite3")})

    def test_nonempty_assignment_and_preexisting_report_are_rejected(self):
        helper = load_helper()
        with tempfile.TemporaryDirectory() as td:
            env = make_layout(Path(td))
            (Path(env["A3_LANE_PROCESS_DIR"]) / "unexpected.txt").write_text("x")
            with self.assertRaises(helper.DatabaseIsolationError):
                helper.validate_a3_assignment(env)
        with tempfile.TemporaryDirectory() as td:
            env = make_layout(Path(td))
            report = Path(env["A3_POST_STATE_PATH"]).with_suffix(".isolation.json")
            report.write_text("{}"); os.chmod(report, 0o600)
            with self.assertRaises(helper.DatabaseIsolationError):
                helper.validate_a3_assignment(env)

    def test_post_import_revalidation_accepts_only_private_sqlite_sidecars(self):
        helper = load_helper()
        with tempfile.TemporaryDirectory() as td:
            env = make_layout(Path(td))
            assigned = Path(env["A3_LANE_PROCESS_DIR"])
            sidecar = assigned / "state.sqlite3-wal"
            sidecar.write_bytes(b"synthetic wal")
            os.chmod(sidecar, 0o600)
            self.assertEqual(helper.validate_a3_assignment(env, pre_import=False).assigned_database,
                             Path(env["AGRISENSE_DB_PATH"]))
            with self.assertRaises(helper.DatabaseIsolationError):
                helper.validate_a3_assignment(env, pre_import=True)
            unexpected = assigned / "unsafe.txt"
            unexpected.write_text("x")
            with self.assertRaises(helper.DatabaseIsolationError):
                helper.validate_a3_assignment(env, pre_import=False)

    def test_real_audit_hook_allows_assignment_and_tmp_blocks_outside(self):
        script = r'''import os,sqlite3,sys
from pathlib import Path
helper=Path(sys.argv[1]);sys.path.insert(0,str(helper.parent))
import database_isolation as d
from pathlib import Path
cfg=d.install_a3_sqlite_guard()
assert os.environ['AGRISENSE_R4_ISOLATION_ACTIVE']=='1'
with sqlite3.connect(os.environ['AGRISENSE_DB_PATH']) as c:c.execute('create table assigned(x)')
with sqlite3.connect(str(Path(os.environ['TMPDIR'])/'test-owned.sqlite3')) as c:c.execute('create table temp_owned(x)')
try: sqlite3.connect(str(Path(os.environ['A3_ROOT']).parent/'outside.sqlite3'))
except d.DatabaseIsolationError: print('OUTSIDE_BLOCKED')
else: raise AssertionError('outside-root sqlite open allowed')
print('A3_ASSIGNMENT_AND_TEST_TMP_ALLOWED')'''
        with tempfile.TemporaryDirectory() as td:
            layout = make_layout(Path(td) / "layout")
            env = {**os.environ, **layout}
            cp = subprocess.run(
                [sys.executable, "-I", "-c", script, str(HELPER)],
                env=env, text=True, capture_output=True, timeout=15, check=False)
            self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
            self.assertIn("OUTSIDE_BLOCKED", cp.stdout)
            self.assertIn("A3_ASSIGNMENT_AND_TEST_TMP_ALLOWED", cp.stdout)

    def test_child_report_binds_a3_run_and_actual_store_pragmas(self):
        helper = load_helper()
        with tempfile.TemporaryDirectory() as td:
            env = make_layout(Path(td))
            cfg = helper.validate_a3_assignment(env)
            with sqlite3.connect(env["AGRISENSE_DB_PATH"]) as conn:
                conn.execute("create table actual(x)")
            class Store:
                db_path = Path(env["AGRISENSE_DB_PATH"])
                def _connect(self):
                    return sqlite3.connect(str(self.db_path))
            run_id = "r4-host-control-run-1"
            old = os.environ.copy()
            try:
                os.environ.update(env)
                os.environ["A3_RUN_ID"] = run_id
                report = helper.write_a3_isolation_report(
                    cfg, Store(), env["AGRISENSE_DB_PATH"], run_id=run_id)
            finally:
                os.environ.clear(); os.environ.update(old)
            saved = json.loads(cfg.report_path.read_text())
            self.assertEqual(saved, report)
            self.assertEqual(saved["run_id"], run_id)
            self.assertEqual(saved["assignment_id"], "a3-test-0001")
            self.assertTrue(saved["audit_hook_installed"])
            self.assertEqual(saved["pragma_main_path"], env["AGRISENSE_DB_PATH"])
            self.assertEqual(cfg.report_path.stat().st_mode & 0o777, 0o600)

    def test_launch_installs_exact_helper_before_pytest_and_plugin_attests_after_gate(self):
        launch = LAUNCHER.read_text()
        plugin = PLUGIN.read_text()
        install = launch.index("database_isolation.install_a3_sqlite_guard()")
        pytest_import = launch.index("import pytest", install)
        self.assertLess(install, pytest_import)
        self.assertIn("helper_dir = HERE.parent.resolve(strict=True)", launch)
        self.assertIn("A3_ISOLATION_HELPER_PRELOADED", launch)
        gate = plugin.index("a3_bootstrap.enter_guarded_context")
        configure = plugin.index("def pytest_configure")
        app_import = plugin.index("import api.app", configure)
        self.assertLess(gate, configure)
        self.assertLess(configure, app_import)
        self.assertIn("write_a3_isolation_report", plugin)

    def test_bounded_r4_dispatch_is_finite_and_rejects_command_tail(self):
        spec = importlib.util.spec_from_file_location("a3_run_controls", WRAPPER)
        wrapper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wrapper)
        label = "r4-r3-r4a-same-day-" + "a" * 32
        parsed = wrapper.parse_args(["--mode", "bounded-r4", "--case", "r4a-same-day", "--label", label])
        self.assertEqual(parsed[0], "bounded-r4")
        self.assertEqual(parsed[4], "r4a-same-day")
        with self.assertRaises(SystemExit):
            wrapper.parse_args(["--mode", "bounded-r4", "--case", "r4a-same-day",
                                "--label", label, "--", "-k", "caller-defined"])
        command = wrapper.child_command("bounded-r4", [], "r4a-same-day")
        self.assertTrue(any("test_actual_accounting.py::test_same_day" in arg for arg in command))
        self.assertNotIn("caller-defined", command)
        self.assertEqual(set(wrapper.R4_R3_BOUNDED_CASES), {"r4a-same-day", "r4a-midnight", "r4b-seven"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
