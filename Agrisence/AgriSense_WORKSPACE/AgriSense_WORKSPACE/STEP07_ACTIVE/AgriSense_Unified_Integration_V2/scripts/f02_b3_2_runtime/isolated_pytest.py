#!/usr/bin/env python3
"""Run one pytest process with a new private SQLite DB and in-child attestation.

Usage: ``python scripts/f02_b3_2_runtime/isolated_pytest.py [pytest args...]``.
The pytest plug-in validates the environment before importing ``api.app``, then
verifies the actual application's store and its own ``PRAGMA database_list``.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from database_isolation import executable_sha256, prepare_isolated_environment, validate_report


def main(argv: list[str]) -> int:
    if not argv or argv == ["--help"]:
        print(__doc__.strip())
        return 0 if argv else 2

    with tempfile.TemporaryDirectory(prefix="agrisense-pytest-isolation-") as directory:
        root = Path(directory).resolve()
        os.chmod(root, 0o700)
        env, database, report_path, tmpdir = prepare_isolated_environment(root)
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "pytest_db_isolation",
            "--basetemp",
            str(tmpdir / "basetemp"),
            *argv,
        ]
        print(f"ISOLATION_ASSIGNED_DATABASE={database}", flush=True)
        print(f"ISOLATION_ROOT={root}", flush=True)
        print(f"ISOLATION_PYTEST_COMMAND={' '.join(command)}", flush=True)
        result = subprocess.run(command, env=env, check=False)

        isolation_issues: list[str] = []
        try:
            payload = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            payload = None
            isolation_issues.append(f"child isolation report missing or invalid: {type(exc).__name__}")
        if payload is not None:
            isolation_issues.extend(
                validate_report(
                    payload,
                    database,
                    root,
                    expected_parent_pid=os.getpid(),
                    expected_executable=sys.executable,
                    expected_executable_sha256=executable_sha256(sys.executable),
                    expected_uid=os.getuid(),
                )
            )
            print("ISOLATION_CHILD_REPORT=" + json.dumps(payload, sort_keys=True), flush=True)
        for issue in isolation_issues:
            print(f"ISOLATION_FAILURE={issue}", file=sys.stderr, flush=True)
        if isolation_issues:
            return 125
        print("ISOLATION_CHILD_STATUS=PASS", flush=True)
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
