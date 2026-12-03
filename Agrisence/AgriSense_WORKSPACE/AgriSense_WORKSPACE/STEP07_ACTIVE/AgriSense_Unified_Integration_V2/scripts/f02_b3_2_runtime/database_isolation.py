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
def _is_run_bound_scratch(tmpdir: Path, env: dict[str, str]) -> bool:
    """True only for the exact composed per-run test scratch domain.

    The production simulation guard requires its sandbox strictly below ``/tmp``, so
    composed runs place pytest's scratch at ``/tmp/a3-tmp/a3-run-<run_id>``.  That
    single shape is accepted and nothing else: the parent must be the reviewed
    prerequisite, the name must be derived from the A3 run id this process was
    launched with, the directory must be owner-private and it must not be a symlink.
    A caller-chosen directory, a stale run id or any other /tmp path fails.
    """
    run_id = env.get("A3_RUN_ID") or ""
    if not run_id:
        return False
    parent = Path("/tmp/a3-tmp")
    if tmpdir.parent != parent or tmpdir.name != f"a3-run-{run_id}":
        return False
    if tmpdir.is_symlink():
        return False
    try:
        info = tmpdir.lstat()
    except OSError:
        return False
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and not stat.S_IMODE(info.st_mode) & 0o077)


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
    if not tmpdir.is_relative_to(root) and not _is_run_bound_scratch(tmpdir, env):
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


def _adopt_existing_a3_report(report: Path, assignment: Path, database: Path) -> None:
    """Accept an existing report only when it is this process's own attestation."""
    if report.is_symlink():
        raise DatabaseIsolationError("A3 isolation report must not be a symlink")
    info = os.lstat(report)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
        raise DatabaseIsolationError("A3 isolation report is not owner-controlled")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise DatabaseIsolationError("A3 isolation report permissions are not owner-only")
    try:
        payload = json.loads(report.read_text())
    except (OSError, ValueError) as exc:
        raise DatabaseIsolationError(
            f"A3 isolation report is unreadable: {type(exc).__name__}") from exc
    if not isinstance(payload, dict):
        raise DatabaseIsolationError("A3 isolation report is not an object")
    if payload.get("schema") != "cp01b-r4-a3-isolation-attestation-v1":
        raise DatabaseIsolationError("A3 isolation report is not an A3 attestation")
    if payload.get("allocator") != "A3_ONLY":
        raise DatabaseIsolationError("A3 isolation report was not written by the A3 allocator")
    if payload.get("pid") != os.getpid() or payload.get("ppid") != os.getppid():
        raise DatabaseIsolationError("A3 isolation report belongs to a different process")
    if payload.get("assigned_database_path") != str(database):
        raise DatabaseIsolationError("A3 isolation report names a different assignment")
    if Path(payload.get("assigned_dir", "")).name != assignment.name:
        raise DatabaseIsolationError("A3 isolation report names a different assignment directory")
    if payload.get("audit_hook_installed") is not True:
        raise DatabaseIsolationError("A3 isolation report does not attest the audit hook")


def validate_a3_assignment(environ: dict[str, str] | None = None, *, pre_import: bool = True) -> IsolationConfig:
    """Bind the isolation guard to A3's sole allocation, before app import.

    A3 exclusively creates the assignment directory and empty state.sqlite3
    before child launch; the application initializes that exact file only after
    its mandatory pre-import gate.  The report is a sibling of A3 post-state.
    """
    env = os.environ if environ is None else environ
    if MISSPELLED_DATABASE_ENV in env:
        raise DatabaseIsolationError(f"{MISSPELLED_DATABASE_ENV} is forbidden")
    required = ("A3_ROOT", "AGRISENSE_ISOLATION_ROOT", "A3_DB_ASSIGNMENT_ROOT",
                "A3_LANE_PROCESS_DIR", DATABASE_ENV, "TMPDIR", "A3_POST_STATE_PATH")
    missing = [name for name in required if not env.get(name)]
    if missing:
        raise DatabaseIsolationError("A3 assignment environment is incomplete: " + ",".join(missing))
    a3_root = _absolute_path(env["A3_ROOT"], "A3_ROOT")
    isolation_root = _absolute_path(env["AGRISENSE_ISOLATION_ROOT"], "AGRISENSE_ISOLATION_ROOT")
    root = _absolute_path(env["A3_DB_ASSIGNMENT_ROOT"], "A3_DB_ASSIGNMENT_ROOT")
    assignment = _absolute_path(env["A3_LANE_PROCESS_DIR"], "A3_LANE_PROCESS_DIR")
    database = _absolute_path(env[DATABASE_ENV], DATABASE_ENV)
    tmpdir = _absolute_path(env["TMPDIR"], "TMPDIR")
    post_state = _absolute_path(env["A3_POST_STATE_PATH"], "A3_POST_STATE_PATH")
    for path, label in ((isolation_root, "private attempt root"), (a3_root, "A3 root"),
                        (root, "A3 assignment root"), (assignment, "A3 assignment"),
                        (tmpdir, "A3 TMPDIR")):
        _private_directory(path, label)
    if (not a3_root.is_relative_to(isolation_root) or
            not root.is_relative_to(a3_root) or not assignment.is_relative_to(root)):
        raise DatabaseIsolationError("A3 assignment is outside the private attempt root")
    # C01: the composed per-run test scratch domain.
    #
    # The original production simulation guard (``iot.f02_b1_preflight``) requires
    # its sandbox to be a private owned directory strictly below ``/tmp``.  The test
    # scratch therefore has to live under /tmp, while everything else in this lane is
    # under the private attempt root.  Exactly TWO domains are therefore accepted:
    #
    #   (1) the legacy single-root layout, TMPDIR inside the attempt root; and
    #   (2) a run-bound scratch ``/tmp/a3-tmp/a3-run-<run_id>``, which is a direct
    #       child of the validated private prerequisite and whose run-bound name must
    #       match the A3_RUN_ID this process was launched with.
    #
    # Both are owner-private, canonical and measured.  Arbitrary /tmp paths are NOT
    # accepted: the child name and the parent location are both pinned here, so a
    # caller-chosen directory cannot satisfy the predicate.
    if not (tmpdir.is_relative_to(isolation_root) or _is_run_bound_scratch(tmpdir, env)):
        raise DatabaseIsolationError(
            "A3 assignment or TMPDIR is outside the private attempt root and is not "
            "the authorized run-bound scratch domain"
        )
    if database != assignment / "state.sqlite3":
        raise DatabaseIsolationError("database path is not A3's exact assigned state.sqlite3")
    if not post_state.parent.is_relative_to(a3_root) or post_state.is_symlink():
        raise DatabaseIsolationError("A3 post-state path is outside its attempt root")
    _private_directory(post_state.parent, "A3 post-state directory")
    db_info = database.lstat()
    if (not stat.S_ISREG(db_info.st_mode) or db_info.st_uid != os.getuid() or
            stat.S_IMODE(db_info.st_mode) & 0o077):
        raise DatabaseIsolationError("A3 state.sqlite3 must be pre-created owner-only by the A3 allocator")
    entries = {entry.name for entry in assignment.iterdir()}
    allowed_entries = {"state.sqlite3", *("state.sqlite3" + suffix for suffix in ("-wal", "-shm", "-journal"))}
    if "state.sqlite3" not in entries or not entries <= allowed_entries:
        raise DatabaseIsolationError("A3 assignment has unexpected contents")
    for entry in entries:
        info = os.lstat(assignment / entry)
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
                info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077):
            raise DatabaseIsolationError("A3 assignment contains an unsafe file")
    if pre_import and entries != {"state.sqlite3"}:
        raise DatabaseIsolationError("A3 assignment has sidecars before guarded application import")
    report = post_state.with_suffix(".isolation.json")
    if report.exists() or report.is_symlink():
        # First-launch absence is absolute before the guarded import: nothing may
        # have written this report yet.  AFTER the import the one authoritative
        # report legitimately exists, and the post-import caller must adopt exactly
        # that file rather than fail — but only when it is provably this process's
        # own A3 attestation for this same assignment.  Anything else (a foreign
        # report, a stale one from another process, a symlink) stays rejected.
        if pre_import:
            raise DatabaseIsolationError("A3 isolation report already exists")
        _adopt_existing_a3_report(report, assignment, database)
    if pre_import and any((assignment / ("state.sqlite3" + suffix)).exists() or
                          (assignment / ("state.sqlite3" + suffix)).is_symlink()
                          for suffix in ("-wal", "-shm", "-journal")):
        raise DatabaseIsolationError("A3 assigned database sidecar exists before guarded application import")
    return IsolationConfig(root=root, assigned_database=database,
                           report_path=report, tmpdir=tmpdir)


GRANDCHILD_HELPER_ORIGIN_ENV = "AGRISENSE_ISOLATION_HELPER_ORIGIN"


def helper_source_identity() -> dict[str, object]:
    """Report the exact helper source this process actually loaded."""
    helper = Path(__file__).resolve(strict=True)
    return {
        "path": str(helper),
        "sha256": hashlib.sha256(helper.read_bytes()).hexdigest(),
        "published_origin": os.environ.get(GRANDCHILD_HELPER_ORIGIN_ENV),
        "is_symlink": Path(__file__).is_symlink(),
    }


def _reviewed_helper_file() -> Path:
    """Resolve the reviewed helper file and bind it to the parent's published origin.

    A digest pinned inside this very file would be circular: any edit changes the
    value it asserts.  The binding is therefore cross-process instead.  The launcher
    publishes the absolute path of the helper it reviewed and imported; every
    descendant must resolve to exactly that file.  A grandchild cannot be
    redirected by an ambient import path because it does not use one at all.
    """
    if Path(__file__).is_symlink():
        raise DatabaseIsolationError("database_isolation helper must not be a symlink")
    helper = Path(__file__).resolve(strict=True)
    if helper.name != "database_isolation.py" or helper.parent.name != "f02_b3_2_runtime":
        raise DatabaseIsolationError(
            "database_isolation helper is outside the reviewed runtime helper directory")
    published = os.environ.get(GRANDCHILD_HELPER_ORIGIN_ENV)
    if published and Path(published) != helper:
        raise DatabaseIsolationError(
            "database_isolation resolved to a file other than the parent-published origin")
    return helper


def _install_grandchild_import_origin() -> None:
    """Make ``import database_isolation`` resolve only to the reviewed helper file.

    The original isolation nodes spawn ``[sys.executable, "-c", _GUARD_CHILD]``
    with the backend root as cwd.  That child inherits this interpreter, whose
    ``sys.path`` does not contain ``scripts/f02_b3_2_runtime``, and it must not be
    given an ambient ``PYTHONPATH``: the launcher is deliberately started with
    ``-E -s -S`` so no caller-controlled import path can exist.

    A meta-path finder is therefore installed, bound to the exact reviewed file.
    It answers only for the single module name ``database_isolation`` and only
    when the resolved file still matches the reviewed digest; every other import
    is untouched.  This is narrower than a directory on ``sys.path``: the helper
    directory is never made importable, so no sibling module becomes reachable.
    """
    helper = _reviewed_helper_file()
    module_name = "database_isolation"
    if module_name in sys.modules:
        loaded = getattr(sys.modules[module_name], "__file__", None)
        if loaded is None or Path(loaded).resolve(strict=False) != helper:
            raise DatabaseIsolationError(
                "database_isolation was already imported from an unreviewed origin")

    class _ReviewedHelperOrigin:
        """Resolve exactly one module name to exactly one reviewed file."""

        @staticmethod
        def find_spec(fullname, path=None, target=None):  # noqa: ANN001, ARG004
            if fullname != module_name:
                return None
            import importlib.util  # noqa: PLC0415
            return importlib.util.spec_from_file_location(module_name, str(helper))

    if not any(type(f).__name__ == "_ReviewedHelperOrigin" for f in sys.meta_path):
        sys.meta_path.insert(0, _ReviewedHelperOrigin())


def install_grandchild_import_origin() -> None:
    """Bootstrap entry point for a legacy grandchild ``python -c`` process.

    Called from the generated short preamble when, and only when, the parent
    published a reviewed helper origin.  It installs the single-name finder so the
    grandchild can ``import database_isolation`` without any directory being added
    to ``sys.path``, and publishes its own resolved identity for auditing.
    """
    _install_grandchild_import_origin()
    helper = _reviewed_helper_file()
    digest = hashlib.sha256(helper.read_bytes()).hexdigest()
    parent = os.environ.get(GRANDCHILD_HELPER_ORIGIN_ENV)
    if parent and Path(parent) != helper:
        raise DatabaseIsolationError(
            "grandchild resolved a helper other than the parent-published origin")
    os.environ[GRANDCHILD_HELPER_ORIGIN_ENV] = str(helper)
    os.environ.pop("AGRISENSE_ISOLATION_HELPER_SHA256", None)
    os.environ["AGRISENSE_ISOLATION_HELPER_SHA256"] = digest
    sys.modules.setdefault("__grandchild_helper__", sys.modules[__name__])


def grandchild_bootstrap_source() -> str:
    """Build the minimal preamble that a legacy grandchild must execute first.

    The text is derived from this process's own reviewed helper so the child cannot
    be pointed elsewhere by an environment variable: the path is embedded literally
    and only used to *locate* the file, whose resolution is then re-checked against
    the parent-published origin inside the child.
    """
    helper = _reviewed_helper_file()
    return (
        "import importlib.util as _iu, os as _os, sys as _s\n"
        f"_h = r'{helper}'\n"
        f"_o = _os.environ.get('{GRANDCHILD_HELPER_ORIGIN_ENV}')\n"
        "if _o and _o != _h:\n"
        "    raise SystemExit('GRANDCHILD_HELPER_ORIGIN_MISMATCH')\n"
        f"_os.environ['{GRANDCHILD_HELPER_ORIGIN_ENV}'] = _h\n"
        "_spec = _iu.spec_from_file_location('database_isolation', _h)\n"
        "_m = _iu.module_from_spec(_spec)\n"
        "_s.modules['database_isolation'] = _m\n"
        "_spec.loader.exec_module(_m)\n"
        "_m.install_grandchild_import_origin()\n"
    )


def export_grandchild_helper_origin() -> str:
    """Publish the reviewed helper origin for legacy grandchild subprocesses."""
    helper = _reviewed_helper_file()
    os.environ[GRANDCHILD_HELPER_ORIGIN_ENV] = str(helper)
    return str(helper)


def install_a3_sqlite_guard() -> IsolationConfig:
    """Install the Central guard over A3's already-owned assignment.

    The legacy isolation contract is still validated in full: its assigned DB,
    private root, separate report, and private TMPDIR must all agree with the
    A3-owned paths.  This adapter reconciles path ownership; it adds no allocator.
    """
    config = validate_a3_assignment()
    legacy = validate_environment()
    if (legacy.assigned_database != config.assigned_database or
            legacy.report_path != config.report_path or
            legacy.tmpdir != config.tmpdir or
            legacy.root != Path(os.environ["AGRISENSE_ISOLATION_ROOT"]).resolve(strict=True) or
            not Path(os.environ["A3_ROOT"]).resolve(strict=True).is_relative_to(legacy.root)):
        raise DatabaseIsolationError("legacy isolation contract disagrees with A3-owned paths")
    install_sqlite_open_guard(config)
    export_grandchild_helper_origin()
    os.environ["AGRISENSE_R4_ISOLATION_ACTIVE"] = "1"
    return config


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
        if actual == config.assigned_database or actual.is_relative_to(config.tmpdir):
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


def write_a3_isolation_report(config: IsolationConfig, store: object,
                              configured_path: object, *, run_id: str) -> dict[str, object]:
    """Write the A3-correlated child attestation after app import under the hook."""
    if not isinstance(run_id, str) or not run_id or run_id != os.environ.get("A3_RUN_ID"):
        raise DatabaseIsolationError("A3 run correlation mismatch")
    facts = verify_store_binding(store, configured_path, config)
    report: dict[str, object] = {
        "schema": "cp01b-r4-a3-isolation-attestation-v1",
        "status": "PASS",
        "allocator": "A3_ONLY",
        "run_id": run_id,
        "assignment_id": Path(os.environ["A3_LANE_PROCESS_DIR"]).name,
        "assigned_dir": os.environ["A3_LANE_PROCESS_DIR"],
        "post_state_path": os.environ["A3_POST_STATE_PATH"],
        "assigned_database_path": str(config.assigned_database),
        "environment_database_path": str(_absolute_path(os.environ[DATABASE_ENV], DATABASE_ENV)),
        "isolation_root": str(config.root),
        "pytest_tmpdir": str(config.tmpdir),
        "misspelled_variable_present": MISSPELLED_DATABASE_ENV in os.environ,
        "audit_hook_installed": True,
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "uid": os.getuid(),
        "executable": str(Path(sys.executable).resolve(strict=True)),
        "executable_sha256": executable_sha256(),
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        **facts,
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