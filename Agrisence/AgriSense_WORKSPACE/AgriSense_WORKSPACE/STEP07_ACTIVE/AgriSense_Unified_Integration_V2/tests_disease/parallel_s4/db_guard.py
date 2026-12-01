"""A2 lane-local pytest plugin: process-specific DB routing guard (R05/§11).

Activated for the final regression with:
    -p tests_disease.parallel_s4.db_guard

At pytest_configure (before any test executes / writes), verifies through the
ACTUAL application objects — no monkeypatching of DB routing:

  - incorrect AGRISENCE_DB_PATH is unset (must be absent, not empty string)
  - AGRISENSE_DB_PATH is set, absolute, outside the repository, under the
    A2 disposable root
  - api.app._db_path == AGRISENSE_DB_PATH
  - api.app.store.db_path == AGRISENSE_DB_PATH
  - PRAGMA database_list main == AGRISENSE_DB_PATH (via the real store
    connection, creating the disposable DB if not yet present)
  - diagnostic sitecustomize not loaded; A2 control file absent
  - repository default database and sidecars absent

Prints one DB_GUARD_JSON line to stdout (captured in the raw regression log)
and aborts the session (pytest.exit) on any mismatch.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO_DEFAULT = Path(
    "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2/data/agrisense_state.sqlite3"
)
ALLOWED_PREFIXES = ("/tmp/agrisence-a2-cp02", "/tmp/agrisence-a2")


def pytest_configure(config):  # noqa: ARG001 - pytest hook signature
    checks: dict[str, object] = {}
    fail: list[str] = []

    wrong = os.environ.get("AGRISENCE_DB_PATH")
    checks["wrong_var_unset"] = wrong is None
    if wrong is not None:
        fail.append(f"AGRISENCE_DB_PATH present (value length {len(wrong)})")

    expected = os.environ.get("AGRISENSE_DB_PATH")
    checks["db_path_env_set"] = bool(expected)
    if not expected:
        fail.append("AGRISENSE_DB_PATH not set")
        exp = None
    else:
        exp = Path(expected)
        checks["db_path_abs"] = exp.is_absolute()
        checks["db_path_outside_repo"] = not str(exp).startswith("/home/user/Agrisence")
        checks["db_path_allowed_root"] = str(exp).startswith(ALLOWED_PREFIXES)
        if not checks["db_path_abs"]:
            fail.append("AGRISENSE_DB_PATH not absolute")
        if not checks["db_path_outside_repo"]:
            fail.append("AGRISENSE_DB_PATH inside repository")
        if not checks["db_path_allowed_root"]:
            fail.append("AGRISENSE_DB_PATH outside A2 disposable root")

    checks["sitecustomize_absent"] = "sitecustomize" not in sys.modules
    if not checks["sitecustomize_absent"]:
        fail.append("sitecustomize imported")
    control = Path("/tmp/agrisence-a2/db_path_control")
    checks["control_file_absent"] = not control.exists()
    if not checks["control_file_absent"]:
        fail.append("diagnostic control file present")

    if exp is not None:
        # Import the real application and verify the effective routing.
        import api.app as app_module

        checks["app_db_path_match"] = Path(app_module._db_path) == exp
        checks["store_db_path_match"] = Path(app_module.store.db_path) == exp
        if not checks["app_db_path_match"]:
            fail.append(f"api.app._db_path={app_module._db_path} != {exp}")
        if not checks["store_db_path_match"]:
            fail.append(f"store.db_path={app_module.store.db_path} != {exp}")
        if checks["app_db_path_match"] and checks["store_db_path_match"]:
            with app_module.store._connect() as conn:
                rows = conn.execute("PRAGMA database_list").fetchall()
            main_file = [r[2] for r in rows if r[1] == "main"][0]
            checks["pragma_main_match"] = Path(main_file).resolve() == exp.resolve()
            if not checks["pragma_main_match"]:
                fail.append(f"PRAGMA main={main_file} != {exp}")
            checks["pragma_main_file"] = main_file

    for suffix in ("", "-wal", "-shm", "-journal"):
        present = Path(str(REPO_DEFAULT) + suffix).exists()
        checks[f"default{suffix or '_db'}_absent"] = not present
        if present:
            fail.append(f"repo default DB present: {REPO_DEFAULT}{suffix}")

    checks["executable"] = sys.executable
    checks["status"] = "PASS" if not fail else "FAIL"
    checks["failures"] = fail
    print("DB_GUARD_JSON=" + json.dumps(checks, sort_keys=True), flush=True)
    if fail:
        import pytest

        pytest.exit("DB_GUARD_FAIL: " + "; ".join(fail), returncode=4)
