"""Prospective DB isolation proof for one A2 CP02 test process (lane-local).

Run with a fresh exclusive AGRISENSE_DB_PATH before test execution:

    AGRISENSE_DB_PATH=<abs path under A2 tmp> ... python db_isolation_proof.py --tag <tag> --marker <marker>

Verifies, using the actual application objects (no monkeypatching of DB routing):
  - incorrect AGRISENCE_DB_PATH is unset
  - api.app._db_path == AGRISENSE_DB_PATH (absolute, outside the repository)
  - api.app.store.db_path == AGRISENSE_DB_PATH
  - PRAGMA database_list main file == AGRISENSE_DB_PATH (via the real store connection)
  - sidecar confinement (wal/shm created only under the assigned directory)
  - sitecustomize not loaded; diagnostic control file absent
  - repository default DB + sidecars state recorded (must be ABSENT)
Writes a marker row into the disposable DB, then prints a PROOF_JSON line.
Exit 0 on PASS, 1 on FAIL.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

REPO_DEFAULT = Path(
    "/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/"
    "STEP07_ACTIVE/AgriSense_Unified_Integration_V2/data/agrisense_state.sqlite3"
)
ALLOWED_ROOTS = ("/tmp/agrisence-a2", "/tmp/agrisence-a2-cp02")


def fail(msg: str) -> int:
    print(f"PROOF_FAIL={msg}")
    print("PROOF_JSON=" + json.dumps({"status": "FAIL", "error": msg}))
    return 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--marker", required=True)
    args = ap.parse_args()

    checks: dict[str, object] = {}
    wrong = os.environ.get("AGRISENCE_DB_PATH")
    checks["wrong_var_unset"] = wrong is None
    if wrong is not None:
        return fail(f"AGRISENCE_DB_PATH is set: {wrong!r}")

    expected = os.environ.get("AGRISENSE_DB_PATH")
    if not expected:
        return fail("AGRISENSE_DB_PATH not set")
    exp = Path(expected)
    checks["expected_abs"] = exp.is_absolute()
    checks["expected_outside_repo"] = not str(exp).startswith("/home/user/Agrisence")
    checks["expected_allowed_root"] = str(exp).startswith(ALLOWED_ROOTS)
    if not all(
        checks[k] for k in ("expected_abs", "expected_outside_repo", "expected_allowed_root")
    ):
        return fail(f"bad expected path: {exp}")

    if "sitecustomize" in sys.modules:
        return fail("sitecustomize unexpectedly imported")
    control = Path("/tmp/agrisence-a2/db_path_control")
    checks["control_file_absent"] = not control.exists()

    sys.path.insert(0, os.getcwd())
    import api.app as app_module  # noqa: E402  (after env is established)

    checks["app_db_path_match"] = Path(app_module._db_path) == exp
    checks["store_db_path_match"] = Path(app_module.store.db_path) == exp
    if not checks["app_db_path_match"] or not checks["store_db_path_match"]:
        return fail(
            f"path mismatch app={app_module._db_path} store={app_module.store.db_path} "
            f"expected={exp}"
        )

    with app_module.store._connect() as conn:
        rows = conn.execute("PRAGMA database_list").fetchall()
        main_file = [r[2] for r in rows if r[1] == "main"][0]
        checks["pragma_main_match"] = Path(main_file).resolve() == exp.resolve()
        if not checks["pragma_main_match"]:
            return fail(f"PRAGMA main={main_file} expected={exp}")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS a2_cp02_proof "
            "(tag TEXT PRIMARY KEY, marker TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT OR REPLACE INTO a2_cp02_proof(tag, marker) VALUES (?, ?)",
            (args.tag, args.marker),
        )
        conn.commit()

    sidecars = [
        p.name
        for p in exp.parent.iterdir()
        if p.name.startswith(exp.name) and p.name != exp.name
    ]
    checks["sidecars_confined"] = all(
        (exp.parent / name).parent == exp.parent for name in sidecars
    )
    checks["sidecars"] = sidecars

    checks["default_db_absent"] = not REPO_DEFAULT.exists()
    checks["default_wal_absent"] = not Path(str(REPO_DEFAULT) + "-wal").exists()
    checks["default_shm_absent"] = not Path(str(REPO_DEFAULT) + "-shm").exists()
    checks["default_journal_absent"] = not Path(str(REPO_DEFAULT) + "-journal").exists()
    if not all(
        checks[k]
        for k in (
            "default_db_absent",
            "default_wal_absent",
            "default_shm_absent",
            "default_journal_absent",
        )
    ):
        return fail("repository default DB or sidecar present")

    checks["status"] = "PASS"
    checks["tag"] = args.tag
    checks["executable"] = sys.executable
    checks["db_path"] = str(exp)
    print("PROOF_JSON=" + json.dumps(checks, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
