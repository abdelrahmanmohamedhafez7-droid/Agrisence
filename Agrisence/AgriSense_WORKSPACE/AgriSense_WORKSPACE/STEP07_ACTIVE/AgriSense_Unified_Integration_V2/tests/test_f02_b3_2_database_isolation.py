from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import quote

import pytest

from database_isolation import (
    ASSIGNED_DATABASE_ENV,
    DATABASE_ENV,
    ISOLATION_REPORT_ENV,
    ISOLATION_ROOT_ENV,
    MISSPELLED_DATABASE_ENV,
    DatabaseIsolationError,
    executable_sha256,
    validate_report,
    verify_store_binding,
)


_GUARD_CHILD = r"""
import sys
from database_isolation import DatabaseIsolationError, validate_environment
try:
    validate_environment()
except DatabaseIsolationError as exc:
    print('GUARD_REJECTED=' + str(exc))
    print('APP_IMPORTED=' + str('api.app' in sys.modules))
    raise SystemExit(23)
raise SystemExit(0)
"""


def _child_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in (DATABASE_ENV, ASSIGNED_DATABASE_ENV, ISOLATION_ROOT_ENV,
                ISOLATION_REPORT_ENV, MISSPELLED_DATABASE_ENV):
        env.pop(key, None)
    return env


def _assert_rejected_before_app_import(env: dict[str, str], expected_text: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, "-c", _GUARD_CHILD],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    assert result.returncode == 23, result.stdout + result.stderr
    assert "GUARD_REJECTED=" + expected_text in result.stdout
    assert "APP_IMPORTED=False" in result.stdout
    return result


def _create_private_file(path: Path) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)


def test_missing_correct_database_configuration_fails_before_import(tmp_path):
    env = _child_env()
    env["TMPDIR"] = str(tmp_path)
    _assert_rejected_before_app_import(env, f"{DATABASE_ENV} is required before application import")


def test_misspelled_only_configuration_fails_without_opening_owner_sentinel(tmp_path):
    sentinel = tmp_path / "protected-owner-sentinel.sqlite3"
    original = b"sentinel bytes; not a SQLite database and must not be opened"
    sentinel.write_bytes(original)
    before = hashlib.sha256(sentinel.read_bytes()).hexdigest()

    env = _child_env()
    env["TMPDIR"] = str(tmp_path)
    env[MISSPELLED_DATABASE_ENV] = str(sentinel)
    _assert_rejected_before_app_import(env, f"{MISSPELLED_DATABASE_ENV} is forbidden; use {DATABASE_ENV}")
    assert hashlib.sha256(sentinel.read_bytes()).hexdigest() == before
    assert sentinel.read_bytes() == original


def test_correct_but_ineffective_assignment_mismatch_fails_before_import(tmp_path):
    root = tmp_path / "private-mismatch"
    root.mkdir(mode=0o700)
    os.chmod(root, 0o700)
    tmpdir = root / "pytest-tmp"
    tmpdir.mkdir(mode=0o700)
    assigned = root / "assigned.sqlite3"
    ineffective = root / "configured.sqlite3"
    _create_private_file(assigned)
    _create_private_file(ineffective)

    env = _child_env()
    env["TMPDIR"] = str(tmpdir)
    env[ISOLATION_ROOT_ENV] = str(root)
    env[ASSIGNED_DATABASE_ENV] = str(assigned)
    env[DATABASE_ENV] = str(ineffective)
    env[ISOLATION_REPORT_ENV] = str(root / "report.json")
    _assert_rejected_before_app_import(
        env,
        f"{DATABASE_ENV} does not match the assigned disposable database",
    )
    assert not (root / "report.json").exists()


def test_real_store_with_ineffective_path_is_rejected_without_identity_patching(tmp_path):
    from pytest_db_isolation import _CONFIG
    config = _CONFIG
    from services.persistence import GreenhouseStore

    wrong_store = GreenhouseStore(tmp_path / "wrong-but-private.sqlite3")
    with pytest.raises(DatabaseIsolationError, match="store.db_path differs"):
        verify_store_binding(wrong_store, config.assigned_database, config)


def test_child_attestation_rejects_parent_or_runtime_identity_mismatch():
    import api.app as application
    from pytest_db_isolation import _CONFIG

    config = _CONFIG
    facts = verify_store_binding(application.store, application._db_path, config)
    expected_parent = 31415
    expected_digest = executable_sha256(sys.executable)
    payload = {
        "status": "PASS",
        "assigned_database_path": str(config.assigned_database),
        "environment_database_path": str(config.assigned_database),
        "misspelled_variable_present": False,
        "pid": os.getpid() + 1,
        "ppid": expected_parent,
        "executable": str(Path(sys.executable).resolve()),
        "executable_sha256": expected_digest,
        "uid": os.getuid(),
        **facts,
    }
    checks = {
        "expected_parent_pid": expected_parent,
        "expected_executable": sys.executable,
        "expected_executable_sha256": expected_digest,
        "expected_uid": os.getuid(),
    }
    assert validate_report(payload, config.assigned_database, config.root, **checks) == []

    wrong_parent = dict(payload, ppid=expected_parent + 1)
    parent_issues = validate_report(wrong_parent, config.assigned_database, config.root, **checks)
    assert any("parent process identity" in issue for issue in parent_issues)

    wrong_executable = dict(payload, executable_sha256="0" * 64)
    executable_issues = validate_report(
        wrong_executable, config.assigned_database, config.root, **checks
    )
    assert any("SHA-256 does not match" in issue for issue in executable_issues)


def test_hash_pinned_immutable_fixture_uri_is_read_only_and_unchanged():
    fixture = Path(__file__).resolve().parent / "fixtures" / "vent_legacy_v1_moving.sqlite3"
    original = hashlib.sha256(fixture.read_bytes()).hexdigest()
    assert original == "fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8"
    uri = "file:" + quote(str(fixture), safe="/") + "?mode=ro&immutable=1"
    connection = sqlite3.connect(uri, uri=True)
    try:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 0
    finally:
        connection.close()
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == original


def test_hash_pinned_fixture_raw_writable_connection_is_blocked():
    fixture = Path(__file__).resolve().parent / "fixtures" / "vent_legacy_v1_moving.sqlite3"
    original = hashlib.sha256(fixture.read_bytes()).hexdigest()
    with pytest.raises(DatabaseIsolationError, match="blocked SQLite connection"):
        sqlite3.connect(str(fixture))
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == original


def test_sqlite_open_outside_private_root_is_blocked_before_file_mutation():
    from pytest_db_isolation import _CONFIG
    config = _CONFIG
    outside_root = Path(tempfile.mkdtemp(prefix="agrisense-isolation-negative-", dir=str(config.root.parent)))
    os.chmod(outside_root, 0o700)
    sentinel = outside_root / "outside-owner-sentinel.sqlite3"
    original = b"outside private root sentinel"
    sentinel.write_bytes(original)
    before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
    try:
        with pytest.raises(DatabaseIsolationError, match="blocked SQLite connection"):
            sqlite3.connect(str(sentinel))
        assert sentinel.read_bytes() == original
        assert hashlib.sha256(sentinel.read_bytes()).hexdigest() == before
    finally:
        shutil.rmtree(outside_root)
