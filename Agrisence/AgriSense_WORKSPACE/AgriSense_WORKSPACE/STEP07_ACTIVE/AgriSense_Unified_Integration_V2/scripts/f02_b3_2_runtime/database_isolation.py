"""Fail-closed disposable SQLite isolation for S3 acceptance pytest processes.

This helper is test-runner infrastructure only. It does not alter production
persistence semantics; it validates the launch environment, blocks SQLite
connections outside the run's private temporary root, and verifies the real
``api.app.store`` connection before test collection.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
from urllib.parse import unquote, urlsplit

DATABASE_ENV = "AGRISENSE_DB_PATH"
MISSPELLED_DATABASE_ENV = "AGRISENCE_DB_PATH"
ASSIGNED_DATABASE_ENV = "AGRISENSE_ISOLATION_ASSIGNED_DB"
ISOLATION_ROOT_ENV = "AGRISENSE_ISOLATION_ROOT"
ISOLATION_REPORT_ENV = "AGRISENSE_ISOLATION_REPORT"
APPROVED_READONLY_FIXTURES = {
    "vent_legacy_v1_awaiting.sqlite3": "616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c",
    "vent_legacy_v1_moving.sqlite3": "fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8",
}


class DatabaseIsolationError(RuntimeError):
    """A test process is not bound to its private disposable SQLite database."""


@dataclass(frozen=True)
class IsolationConfig:
    root: Path
    assigned_database: Path
    report_path: Path
    tmpdir: Path


def _absolute_path(value: object, label: str) -> Path:
    if not isinstance(value, (str, os.PathLike)):
        raise DatabaseIsolationError(f"{label} must be an absolute filesystem path")
    raw = os.fspath(value)
    if isinstance(raw, bytes):
        raw = os.fsdecode(raw)
    if not raw or not Path(raw).is_absolute():
        raise DatabaseIsolationError(f"{label} must be an absolute filesystem path")
    path = Path(raw)
    if path.is_symlink():
        raise DatabaseIsolationError(f"{label} must not be a symlink")
    resolved = path.resolve(strict=False)
    if str(resolved) != raw:
        raise DatabaseIsolationError(f"{label} must use its canonical absolute path")
    return resolved


def _private_directory(path: Path, label: str) -> None:
    try:
        info = path.stat()
    except OSError as exc:
        raise DatabaseIsolationError(f"{label} is unavailable: {type(exc).__name__}") from exc
    if not stat.S_ISDIR(info.st_mode):
        raise DatabaseIsolationError(f"{label} is not a directory")
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise DatabaseIsolationError(f"{label} is not private and owned by this process")


def validate_environment(environ: dict[str, str] | None = None) -> IsolationConfig:
    """Validate all launch facts without importing the application."""
    env = os.environ if environ is None else environ
    if MISSPELLED_DATABASE_ENV in env:
        raise DatabaseIsolationError(
            f"{MISSPELLED_DATABASE_ENV} is forbidden; use {DATABASE_ENV}"
        )

    database_raw = env.get(DATABASE_ENV)
    assigned_raw = env.get(ASSIGNED_DATABASE_ENV)
    root_raw = env.get(ISOLATION_ROOT_ENV)
    report_raw = env.get(ISOLATION_REPORT_ENV)
    tmpdir_raw = env.get("TMPDIR")
    if not database_raw:
        raise DatabaseIsolationError(f"{DATABASE_ENV} is required before application import")
    if not assigned_raw or not root_raw or not report_raw or not tmpdir_raw:
        raise DatabaseIsolationError("assigned database, isolation root, report, and TMPDIR are required")

    root = _absolute_path(root_raw, ISOLATION_ROOT_ENV)
    database = _absolute_path(database_raw, DATABASE_ENV)
    assigned = _absolute_path(assigned_raw, ASSIGNED_DATABASE_ENV)
    report = _absolute_path(report_raw, ISOLATION_REPORT_ENV)
    tmpdir = _absolute_path(tmpdir_raw, "TMPDIR")
    _private_directory(root, "isolation root")
    _private_directory(tmpdir, "pytest temporary directory")
    if not tmpdir.is_relative_to(root):
        raise DatabaseIsolationError("TMPDIR must be below the private isolation root")
    if not database.is_relative_to(root) or not assigned.is_relative_to(root):
        raise DatabaseIsolationError("assigned database must be below the private isolation root")
    if database != assigned:
        raise DatabaseIsolationError(
            f"{DATABASE_ENV} does not match the assigned disposable database"
        )
    if not report.is_relative_to(root) or report == database:
        raise DatabaseIsolationError("isolation report must be a separate file below the private root")
    if report.exists() or report.is_symlink():
        raise DatabaseIsolationError("isolation report must not pre-exist")

    try:
        db_info = database.lstat()
    except OSError as exc:
        raise DatabaseIsolationError(
            f"assigned database must be pre-created exclusively: {type(exc).__name__}"
        ) from exc
    if not stat.S_ISREG(db_info.st_mode) or db_info.st_uid != os.getuid():
        raise DatabaseIsolationError("assigned database is not a regular file owned by this process")
    if stat.S_IMODE(db_info.st_mode) & 0o077:
        raise DatabaseIsolationError("assigned database permissions must be owner-only")
    return IsolationConfig(root=root, assigned_database=database, report_path=report, tmpdir=tmpdir)


def _sqlite_database_path(database: object) -> Path | None:
    """Resolve a sqlite3.connect argument; ``None`` denotes a safe memory DB."""
    if isinstance(database, bytes):
        raw = os.fsdecode(database)
    elif isinstance(database, os.PathLike):
        raw = os.fspath(database)
        if isinstance(raw, bytes):
            raw = os.fsdecode(raw)
    elif isinstance(database, str):
        raw = database
    else:
        raise DatabaseIsolationError("SQLite database argument is not a path")

    if raw in {"", ":memory:"}:
        return None
    if raw.startswith("file:"):
        parsed = urlsplit(raw)
        query = parsed.query.lower().split("&")
        if any(part == "mode=memory" for part in query) or parsed.path == ":memory:":
            return None
        if parsed.netloc not in {"", "localhost"}:
            raise DatabaseIsolationError("SQLite URI must not name a remote host")
        raw = unquote(parsed.path)
        if not raw:
            raise DatabaseIsolationError("SQLite file URI has no path")
    path = Path(raw)
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve(strict=False)


def _approved_immutable_fixture_uri(database: object, actual: Path) -> bool:
    """Permit only the two hash-pinned, read-only legacy fixture URI sources."""
    if not isinstance(database, str) or not database.startswith("file:"):
        return False
    parsed = urlsplit(database)
    query = parsed.query.lower().split("&")
    if (parsed.netloc not in {"", "localhost"} or parsed.fragment or
            sorted(query) != ["immutable=1", "mode=ro"]):
        return False
    raw_path = unquote(parsed.path)
    candidate = Path(raw_path)
    if not candidate.is_absolute() or candidate.is_symlink():
        return False
    fixture_root = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
    try:
        resolved = candidate.resolve(strict=True)
        if str(resolved) != raw_path or resolved != actual:
            return False
        if any(Path(str(resolved) + suffix).exists() for suffix in ("-wal", "-shm")):
            return False
        for name, expected_digest in APPROVED_READONLY_FIXTURES.items():
            expected_path = (fixture_root / name).resolve(strict=True)
            if resolved != expected_path:
                continue
            digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
            return digest == expected_digest
    except (OSError, RuntimeError):
        return False
    return False


def install_sqlite_open_guard(config: IsolationConfig) -> None:
    """Block external DB opens except exact pinned immutable read-only fixtures."""
    def audit(event: str, args: tuple[object, ...]) -> None:
        if event != "sqlite3.connect":
            return
        if not args:
            raise DatabaseIsolationError("SQLite connection omitted its database path")
        actual = _sqlite_database_path(args[0])
        if actual is None:  # in-memory SQLite is not an owner/repository database
            return
        if actual == config.assigned_database or actual.is_relative_to(config.root):
            return
        if _approved_immutable_fixture_uri(args[0], actual):
            return
        raise DatabaseIsolationError(
            "blocked SQLite connection outside the private acceptance root"
        )

    sys.addaudithook(audit)


def _canonical_store_path(value: object, label: str) -> Path:
    path = _absolute_path(value, label)
    return path


def verify_store_binding(store: object, configured_path: object, config: IsolationConfig) -> dict[str, object]:
    """Verify configured path, real store path, and its own SQLite connection."""
    configured = _canonical_store_path(configured_path, "api.app._db_path")
    store_path = _canonical_store_path(getattr(store, "db_path", None), "api.app.store.db_path")
    if configured != config.assigned_database:
        raise DatabaseIsolationError("api.app._db_path differs from the assigned disposable database")
    if store_path != config.assigned_database:
        raise DatabaseIsolationError("api.app.store.db_path differs from the assigned disposable database")

    connect = getattr(store, "_connect", None)
    if not callable(connect):
        raise DatabaseIsolationError("application store does not expose its real _connect method")
    connection = connect()
    try:
        rows = connection.execute("PRAGMA database_list").fetchall()
    finally:
        connection.close()
    main = [row for row in rows if str(row[1]) == "main"]
    if len(main) != 1:
        raise DatabaseIsolationError("application store connection did not report exactly one main database")
    pragma_path = _canonical_store_path(main[0][2], "application PRAGMA database_list main path")
    if pragma_path != config.assigned_database:
        raise DatabaseIsolationError(
            "application store connection PRAGMA database_list does not match the assigned database"
        )
    return {
        "application_db_path": str(configured),
        "store_db_path": str(store_path),
        "pragma_database_list": [
            {"seq": int(row[0]), "name": str(row[1]), "file": str(row[2])}
            for row in rows
        ],
        "pragma_main_path": str(pragma_path),
    }


def executable_sha256(executable: str | os.PathLike[str] | None = None) -> str:
    path = Path(executable or sys.executable).resolve(strict=True)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_isolation_report(config: IsolationConfig, store_facts: dict[str, object]) -> dict[str, object]:
    """Persist a child-process attestation after checking the actual app store."""
    report: dict[str, object] = {
        "status": "PASS",
        "assigned_database_path": str(config.assigned_database),
        "environment_database_path": str(_absolute_path(os.environ[DATABASE_ENV], DATABASE_ENV)),
        "isolation_root": str(config.root),
        "pytest_tmpdir": str(config.tmpdir),
        "misspelled_variable_present": MISSPELLED_DATABASE_ENV in os.environ,
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "executable": str(Path(sys.executable).resolve()),
        "executable_sha256": executable_sha256(),
        "uid": os.getuid(),
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        **store_facts,
    }
    payload = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode("utf-8")
    fd = os.open(config.report_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return report


def validate_report(
    payload: object,
    expected_database: str | os.PathLike[str],
    root: str | os.PathLike[str],
    *,
    expected_parent_pid: int | None = None,
    expected_executable: str | os.PathLike[str] | None = None,
    expected_executable_sha256: str | None = None,
    expected_uid: int | None = None,
) -> list[str]:
    """Parent-side path and process-identity checks for the pytest child report."""
    if not isinstance(payload, dict):
        return ["database isolation child report is not a JSON object"]
    expected = Path(expected_database).resolve(strict=False)
    private_root = Path(root).resolve(strict=False)
    issues: list[str] = []
    if payload.get("status") != "PASS":
        issues.append("child database isolation status is not PASS")
    for key in ("assigned_database_path", "environment_database_path", "application_db_path", "store_db_path", "pragma_main_path"):
        try:
            actual = Path(str(payload.get(key, ""))).resolve(strict=False)
        except (OSError, RuntimeError):
            actual = Path("/")
        if actual != expected:
            issues.append(f"child isolation report {key} does not match assigned database")
    try:
        if not expected.is_relative_to(private_root):
            issues.append("assigned child database is outside the private root")
    except (OSError, RuntimeError):
        issues.append("assigned child database path is invalid")
    report_rows = payload.get("pragma_database_list")
    if not isinstance(report_rows, list) or not any(
        isinstance(row, dict) and row.get("name") == "main" and
        Path(str(row.get("file", ""))).resolve(strict=False) == expected
        for row in report_rows
    ):
        issues.append("child report lacks an effective main database PRAGMA path")
    if payload.get("misspelled_variable_present") is not False:
        issues.append("misspelled database variable was present in the child")
    pid = payload.get("pid")
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        issues.append("child process identity is missing")
    elif expected_parent_pid is not None and pid == expected_parent_pid:
        issues.append("child process identity matches its launching process")
    ppid = payload.get("ppid")
    if isinstance(ppid, bool) or not isinstance(ppid, int) or ppid <= 0:
        issues.append("child parent process identity is missing")
    elif expected_parent_pid is not None and ppid != expected_parent_pid:
        issues.append("child parent process identity does not match the launching process")
    uid = payload.get("uid")
    if isinstance(uid, bool) or not isinstance(uid, int) or uid < 0:
        issues.append("child user identity is missing")
    elif expected_uid is not None and uid != expected_uid:
        issues.append("child user identity does not match the launching process")
    executable = payload.get("executable")
    if not isinstance(executable, str) or not Path(executable).is_absolute():
        issues.append("child executable identity is missing")
    elif expected_executable is not None:
        try:
            actual_executable = Path(executable).resolve(strict=True)
            required_executable = Path(expected_executable).resolve(strict=True)
        except (OSError, RuntimeError):
            actual_executable = required_executable = None
        if actual_executable != required_executable:
            issues.append("child executable does not match the launching runtime")
    digest = payload.get("executable_sha256")
    valid_digest = isinstance(digest, str) and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
    if not valid_digest:
        issues.append("child executable SHA-256 is invalid")
    elif expected_executable_sha256 is not None and digest != expected_executable_sha256:
        issues.append("child executable SHA-256 does not match the launching runtime")
    return issues


def prepare_isolated_environment(root: str | os.PathLike[str], environ: dict[str, str] | None = None) -> tuple[dict[str, str], Path, Path, Path]:
    """Create a unique DB/TMPDIR/report tuple and sanitized child environment."""
    private_root = _absolute_path(root, "isolation root")
    _private_directory(private_root, "isolation root")
    tmpdir = private_root / "pytest-tmp"
    tmpdir.mkdir(mode=0o700, exist_ok=False)
    os.chmod(tmpdir, 0o700)
    database = private_root / "app.sqlite3"
    fd = os.open(database, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    report = private_root / "database-isolation-report.json"

    env = (os.environ if environ is None else environ).copy()
    env.pop(MISSPELLED_DATABASE_ENV, None)
    env[DATABASE_ENV] = str(database)
    env[ASSIGNED_DATABASE_ENV] = str(database)
    env[ISOLATION_ROOT_ENV] = str(private_root)
    env[ISOLATION_REPORT_ENV] = str(report)
    env["TMPDIR"] = str(tmpdir)
    helper_dir = str(Path(__file__).resolve().parent)
    old_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join(part for part in (helper_dir, old_pythonpath) if part)
    return env, database, report, tmpdir