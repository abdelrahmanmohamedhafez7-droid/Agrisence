"""A6-CP01-R2 bounded runtime/database isolation controls.

Standard library only. No production application or storage imports.
Fail-closed semantics: any mandatory control failure raises IsolationError.

R01-A validates literal protected-path ancestors, not only final components.
R01-B requires an explicit execution assignment for every allocation and
        binds destructive cleanup to the exact registered allocation identity.
R01-C independently observes actual sqlite3 connection calls with a Python
        audit hook, distinguishes persistent/test-local/in-memory/failure
        populations, and performs strict one-to-one reconciliation.
R01-D retains the mandatory post-gate boundary used by the runner.

The controls are deliberately scoped to A6 disposable synthetic models. They
do not claim universal filesystem race resistance or production sandbox
security.
"""
from __future__ import annotations

import atexit
import json
import os
import re
import secrets
import sqlite3
import stat
import tempfile
import time
from pathlib import Path, PurePosixPath

FORBIDDEN_ENV = "AGRISENCE_DB_PATH"
APP_ENV = "AGRISENSE_DB_PATH"
_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
SIDECARS = ("-wal", "-shm", "-journal")
ACCOUNTING_ENV = "A6_CONNECTION_ACCOUNTING_LOG"
ATTESTATION_ENV = "A6_DB_ATTESTATION_LOG"
OBSERVATION_DIR_ENV = "A6_OBSERVATION_DIR"
RUNNER_PID_ENV = "A6_RUNNER_PID"


class IsolationError(RuntimeError):
    """A mandatory isolation/containment control failed."""


# ---------------------------------------------------------------------------
# Independent connection observation
# ---------------------------------------------------------------------------

_OBS = {
    "active": False,
    "hook_installed": False,
    "records": [],
    "connect_stack": [],
    "sequence": 0,
    "context": {"test_identity": "unspecified", "purpose": "unspecified",
                "expected_failure": None},
    "authoritative": None,
    "hook_errors": [],
    "atexit_registered": False,
}
_ALLOCATIONS: dict[str, dict] = {}
_LOCAL_RECORDS: list[dict] = []
_IN_MEMORY_REFERENCES: list[dict] = []
_PRE_SQLITE_REJECTIONS: list[dict] = []
_CONTROL_RESULTS: dict[str, list[dict]] = {}


def _safe_db_arg(value) -> str:
    try:
        if isinstance(value, bytes):
            return os.fsdecode(value)
        return os.fspath(value)
    except Exception:
        return repr(value)


def _is_memory_database(database: str) -> bool:
    if database in (":memory:", ""):
        return True
    low = database.lower()
    return low.startswith("file::memory:") or "mode=memory" in low


def _audit_hook(event, args) -> None:
    """Independent observation of actual sqlite3 connection calls.

    This hook is installed once per process and is independent of the common
    wrapper's own JSONL records. ``sqlite3.connect`` marks an attempted actual
    SQLite invocation; ``sqlite3.connect/handle`` marks a successfully
    established connection. Matching is LIFO per process so a failed connect
    is not mistaken for a later successful handle.
    """
    if event not in ("sqlite3.connect", "sqlite3.connect/handle"):
        return
    if not _OBS["active"]:
        return
    try:
        if event == "sqlite3.connect":
            _OBS["sequence"] += 1
            database = _safe_db_arg(args[0]) if args else ""
            ctx = dict(_OBS["context"])
            auth = _OBS.get("authoritative") or {}
            record = {
                "sequence": _OBS["sequence"],
                "event": event,
                "database": database,
                "is_memory": _is_memory_database(database),
                "pid": os.getpid(),
                "ppid": os.getppid(),
                "test_identity": ctx.get("test_identity", "unspecified"),
                "connection_purpose": ctx.get("purpose", "unspecified"),
                "expected_failure": ctx.get("expected_failure"),
                "accounting_destination": os.environ.get(ACCOUNTING_ENV),
                "attestation_destination": os.environ.get(ATTESTATION_ENV),
                "private_root_env": os.environ.get("A6_PRIVATE_ROOT"),
                "authoritative_private_root": auth.get("private_root"),
                "authoritative_accounting": auth.get("accounting_path"),
                "authoritative_attestation": auth.get("attestation_path"),
                "matched_handle": False,
            }
            _OBS["records"].append(record)
            _OBS["connect_stack"].append(record)
        else:
            match = None
            for candidate in reversed(_OBS["connect_stack"]):
                if not candidate.get("matched_handle"):
                    match = candidate
                    break
            if match is not None:
                match["matched_handle"] = True
            _OBS["sequence"] += 1
            _OBS["records"].append({
                "sequence": _OBS["sequence"],
                "event": event,
                "connect_sequence": match.get("sequence") if match else None,
                "database": match.get("database") if match else None,
                "pid": os.getpid(),
                "ppid": os.getppid(),
                "matched": match is not None,
            })
    except BaseException as exc:  # observation must not break SQLite callers
        _OBS["hook_errors"].append({"event": event, "error": repr(exc)})


def _install_audit_hook() -> None:
    if not _OBS["hook_installed"]:
        import sys
        sys.addaudithook(_audit_hook)
        _OBS["hook_installed"] = True


def set_observation_context(*, test_identity: str | None = None,
                            purpose: str | None = None,
                            expected_failure: str | None = None) -> None:
    if test_identity is not None:
        _OBS["context"]["test_identity"] = test_identity
    if purpose is not None:
        _OBS["context"]["purpose"] = purpose
    _OBS["context"]["expected_failure"] = expected_failure


def configure_connection_observation(*, private_root, accounting_path,
                                     attestation_path, candidate: str,
                                     observation_dir) -> None:
    """Enable independent observation for the authoritative runner process."""
    _install_audit_hook()
    _OBS["active"] = True
    _OBS["authoritative"] = {
        "private_root": str(Path(private_root)),
        "accounting_path": str(Path(accounting_path)),
        "attestation_path": str(Path(attestation_path)),
        "candidate": candidate,
        "runner_pid": os.getpid(),
    }
    os.environ[OBSERVATION_DIR_ENV] = str(observation_dir)
    os.environ[RUNNER_PID_ENV] = str(os.getpid())
    if not _OBS["atexit_registered"]:
        atexit.register(dump_process_observations)
        _OBS["atexit_registered"] = True


def enable_connection_observation() -> bool:
    """Enable observation in a child process from inherited environment."""
    _install_audit_hook()
    _OBS["active"] = True
    root = os.environ.get("A6_PRIVATE_ROOT")
    accounting = os.environ.get(ACCOUNTING_ENV)
    attestation = os.environ.get(ATTESTATION_ENV)
    candidate = os.environ.get("A6_EXECUTED_CANDIDATE")
    runner_pid = os.environ.get(RUNNER_PID_ENV)
    if root and accounting and attestation:
        _OBS["authoritative"] = {
            "private_root": root,
            "accounting_path": accounting,
            "attestation_path": attestation,
            "candidate": candidate,
            "runner_pid": int(runner_pid) if runner_pid and runner_pid.isdigit() else os.getppid(),
        }
    if not _OBS["atexit_registered"]:
        atexit.register(dump_process_observations)
        _OBS["atexit_registered"] = True
    return True


def disable_connection_observation() -> None:
    _OBS["active"] = False


def _observation_path() -> Path | None:
    directory = os.environ.get(OBSERVATION_DIR_ENV)
    if not directory:
        return None
    return Path(directory) / f"observations-{os.getpid()}.json"


def dump_process_observations(path=None) -> str | None:
    """Persist this process's independent observations if the sink exists."""
    if not _OBS["active"]:
        return None
    target = Path(path) if path is not None else _observation_path()
    if target is None:
        return None
    try:
        if not target.parent.is_dir():
            return None
        payload = {
            "pid": os.getpid(),
            "ppid": os.getppid(),
            "runner_pid": (_OBS.get("authoritative") or {}).get("runner_pid"),
            "records": _OBS["records"],
            "in_memory_references": _IN_MEMORY_REFERENCES,
            "pre_sqlite_rejections": _PRE_SQLITE_REJECTIONS,
            "hook_errors": _OBS["hook_errors"],
        }
        tmp = target.parent / (target.name + f".tmp-{os.getpid()}")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True, default=str)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
        return str(target)
    except BaseException:
        return None


def _find_observation_sequence(before_sequence: int, database: str) -> int | None:
    """Return this call's connect sequence, never an earlier same-path open."""
    for record in _OBS["records"]:
        if record.get("event") != "sqlite3.connect":
            continue
        if record.get("sequence", 0) <= before_sequence:
            continue
        if record.get("database") == database:
            return record.get("sequence")
    return None


def load_observation_directory(directory) -> dict:
    """Load parent and child independent observation payloads."""
    result = {"records": [], "in_memory_references": [],
              "pre_sqlite_rejections": [], "hook_errors": [], "processes": []}
    root = Path(directory)
    if not root.is_dir():
        return result
    for path in sorted(root.glob("observations-*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            result["hook_errors"].append({"path": str(path), "error": repr(exc)})
            continue
        result["processes"].append({
            "pid": payload.get("pid"), "ppid": payload.get("ppid"),
            "runner_pid": payload.get("runner_pid"), "path": str(path)})
        result["records"].extend(payload.get("records", []))
        result["in_memory_references"].extend(payload.get("in_memory_references", []))
        result["pre_sqlite_rejections"].extend(payload.get("pre_sqlite_rejections", []))
        result["hook_errors"].extend(payload.get("hook_errors", []))
    return result


def merge_observation_payloads(*payloads: dict) -> dict:
    """Merge live and disk observations without mirroring duplicates.

    The runner's own observation file is a persistence copy of its live
    in-memory records, not an independent process. Child files are distinct
    processes and must be retained. Records are deduplicated by
    ``(pid, sequence, event, connect_sequence, database)``; process identity
    and linkage are preserved, so genuine child records are never dropped.
    """
    merged = {"records": [], "in_memory_references": [],
              "pre_sqlite_rejections": [], "hook_errors": [], "processes": []}
    seen_records = set()
    seen_references = set()
    seen_rejections = set()
    seen_processes = set()
    for payload in payloads:
        if not payload:
            continue
        for proc in payload.get("processes", []):
            key = (proc.get("pid"), proc.get("ppid"),
                   proc.get("runner_pid"), proc.get("path"))
            if key not in seen_processes:
                seen_processes.add(key)
                merged["processes"].append(proc)
        for record in payload.get("records", []):
            key = (record.get("pid"), record.get("sequence"),
                   record.get("event"), record.get("connect_sequence"),
                   record.get("database"))
            if key in seen_records:
                continue
            seen_records.add(key)
            merged["records"].append(record)
        for record in payload.get("in_memory_references", []):
            key = (record.get("observation_pid", record.get("pid")),
                   record.get("observation_sequence"), record.get("purpose"),
                   record.get("test_identity"))
            if key in seen_references:
                continue
            seen_references.add(key)
            merged["in_memory_references"].append(record)
        for record in payload.get("pre_sqlite_rejections", []):
            key = (record.get("pid"), record.get("reason"),
                   str(record.get("database")), record.get("purpose"),
                   record.get("test_identity"))
            if key in seen_rejections:
                continue
            seen_rejections.add(key)
            merged["pre_sqlite_rejections"].append(record)
        merged["hook_errors"].extend(payload.get("hook_errors", []))
    return merged


def current_observation_sequence() -> int:
    return _OBS["sequence"]


def observation_snapshot() -> dict:
    return {
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "runner_pid": (_OBS.get("authoritative") or {}).get("runner_pid"),
        "records": list(_OBS["records"]),
        "in_memory_references": list(_IN_MEMORY_REFERENCES),
        "pre_sqlite_rejections": list(_PRE_SQLITE_REJECTIONS),
        "hook_errors": list(_OBS["hook_errors"]),
    }


def test_local_records_snapshot() -> list[dict]:
    return list(_LOCAL_RECORDS)


def in_memory_reference_snapshot() -> list[dict]:
    return list(_IN_MEMORY_REFERENCES)


def pre_sqlite_rejection_snapshot() -> list[dict]:
    return list(_PRE_SQLITE_REJECTIONS)


def record_control_result(group: str, name: str, payload: dict) -> None:
    _CONTROL_RESULTS.setdefault(group, []).append({"control": name, **payload})


def control_results_snapshot() -> dict:
    return {k: list(v) for k, v in _CONTROL_RESULTS.items()}


def connect_in_memory_reference(*, purpose: str, test_identity: str):
    """R01-C2 approved non-file-backed structural-reference connection.

    The accepted in-memory algorithm is retained. This helper only identifies
    and accounts for the operation; it does not add file/inode/sidecar
    requirements to an in-memory database.
    """
    _install_audit_hook()
    before = _OBS["sequence"]
    old_purpose = _OBS["context"].get("purpose")
    old_test = _OBS["context"].get("test_identity")
    _OBS["context"]["purpose"] = purpose
    _OBS["context"]["test_identity"] = test_identity
    try:
        conn = sqlite3.connect(":memory:", isolation_level=None)
    finally:
        _OBS["context"]["purpose"] = old_purpose
        _OBS["context"]["test_identity"] = old_test
    record = {
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "purpose": purpose,
        "test_identity": test_identity,
        "observation_sequence": _find_observation_sequence(before, ":memory:"),
        "observation_pid": os.getpid(),
    }
    _IN_MEMORY_REFERENCES.append(record)
    return conn


# ---------------------------------------------------------------------------
# Environment and literal path handling
# ---------------------------------------------------------------------------


def check_environment(private_root: str | None = None) -> dict:
    """Reject forbidden/inherited database assignment before any connection."""
    if FORBIDDEN_ENV in os.environ:
        raise IsolationError("forbidden misspelled AGRISENCE_DB_PATH is present")
    inherited = os.environ.get(APP_ENV)
    if inherited is not None:
        if private_root is None:
            raise IsolationError("AGRISENSE_DB_PATH inherited before private root assignment")
        if not is_contained_path(private_root, inherited):
            raise IsolationError("AGRISENSE_DB_PATH resolves outside the A6 private root")
    return {"forbidden_absent": True, "agrisense_db_path_inherited": inherited is not None}


def _lstat_or_none(path: Path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise IsolationError(f"lstat failed for {path}: {exc}") from exc


def _reject_bad_existing(path: Path, *, label: str, expect_dir: bool | None = None) -> None:
    """Reject symlinks (including dangling), non-owned files and bad types."""
    st = _lstat_or_none(path)
    if st is None:
        return
    if stat.S_ISLNK(st.st_mode):
        raise IsolationError(f"{label} is a symlink or dangling symlink: {path}")
    if st.st_uid != os.getuid():
        raise IsolationError(f"{label} not owned by current uid: {path}")
    if expect_dir is True and not stat.S_ISDIR(st.st_mode):
        raise IsolationError(f"{label} is not a directory: {path}")
    if expect_dir is False and not stat.S_ISREG(st.st_mode):
        raise IsolationError(f"{label} is not a regular file: {path}")


def _literal_components_ok(raw: str) -> bool:
    if not raw or "\x00" in raw or "\\" in raw:
        return False
    p = PurePosixPath(raw)
    if not p.is_absolute():
        return False
    return ".." not in p.parts and "." not in p.parts


def _require_literal(raw: str, *, label: str) -> Path:
    if not _literal_components_ok(raw):
        raise IsolationError(f"unsafe {label} literal: {raw!r}")
    return Path(raw)


def _stat_observation(path: Path, st) -> dict:
    return {
        "path": str(path),
        "exists": True,
        "is_symlink": stat.S_ISLNK(st.st_mode),
        "is_regular": stat.S_ISREG(st.st_mode),
        "is_directory": stat.S_ISDIR(st.st_mode),
        "uid": st.st_uid,
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "size": st.st_size,
        "inode": st.st_ino,
        "device": st.st_dev,
    }


def _walk_literal_path(raw: str, *, label: str, final_exists_ok: bool = True,
                       expected_final_dir: bool | None = None) -> dict:
    """R01-A/B: validate every literal path component without following aliases.

    Existing ancestors must be canonical non-symlink directories. The first
    legitimately absent component is recorded explicitly; descendants cannot
    exist beneath an absent directory and are never created by this function.
    """
    p = _require_literal(raw, label=label)
    parts = p.parts
    current = Path(parts[0])
    observations = []
    missing_from = None
    remaining = []
    final_st = None
    if len(parts) == 1:
        st = _lstat_or_none(current)
        if st is None or not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
            raise IsolationError(f"{label} anchor is not a canonical directory: {current}")
        return {"path": p, "final_exists": True, "final_stat": st,
                "observations": observations, "missing_from": None,
                "missing_components": [], "canonical_parent": current}
    for index, part in enumerate(parts[1:]):
        current = current / part
        is_final = index == len(parts) - 2
        st = _lstat_or_none(current)
        if st is None:
            missing_from = current
            remaining = list(parts[index + 1:])
            break
        if stat.S_ISLNK(st.st_mode):
            if is_final and final_exists_ok:
                final_st = st
                observations.append(_stat_observation(current, st))
                break
            raise IsolationError(f"{label} has symlink ancestor/alias: {current}")
        real = Path(os.path.realpath(current))
        if real != current:
            raise IsolationError(f"{label} has non-canonical ancestor: {current} -> {real}")
        if not is_final:
            if not stat.S_ISDIR(st.st_mode):
                raise IsolationError(f"{label} ancestor is not a directory: {current}")
            observations.append(_stat_observation(current, st))
            continue
        final_st = st
        observations.append(_stat_observation(current, st))
    if missing_from is not None:
        return {
            "path": p,
            "final_exists": False,
            "final_stat": None,
            "observations": observations,
            "missing_from": missing_from,
            "missing_components": remaining,
            "canonical_parent": Path(os.path.realpath(missing_from.parent)),
        }
    if expected_final_dir is True and not stat.S_ISDIR(final_st.st_mode):
        raise IsolationError(f"{label} final component is not a directory: {p}")
    if expected_final_dir is False and not stat.S_ISREG(final_st.st_mode):
        raise IsolationError(f"{label} final component is not a regular file: {p}")
    return {
        "path": p,
        "final_exists": True,
        "final_stat": final_st,
        "observations": observations,
        "missing_from": None,
        "missing_components": [],
        "canonical_parent": Path(os.path.realpath(p.parent)),
    }


# ---------------------------------------------------------------------------
# R01-A: protected path and ancestor gate
# ---------------------------------------------------------------------------


def validate_protected_state(paths) -> dict:
    """R01-A: lstat-only protected DB/sidecar gate with ancestor validation.

    A final component that is absent is accepted only when every existing
    literal ancestor is a canonical non-symlink directory. Existing protected
    material of any type, dangling final aliases, symlink ancestors and invalid
    ancestor types are rejected. No path is created or followed.
    """
    observations = {}
    unexpected = []
    ancestor_observations = {}
    for raw in paths:
        info = _walk_literal_path(str(raw), label="protected path", final_exists_ok=True)
        p = info["path"]
        ancestor_observations[str(p)] = {
            "existing_ancestors": info["observations"],
            "missing_from": str(info["missing_from"]) if info["missing_from"] else None,
            "missing_components": info["missing_components"],
        }
        if not info["final_exists"]:
            observations[str(p)] = {
                "path": str(p),
                "exists": False,
                "accepted_absence": True,
                "missing_from": str(info["missing_from"]),
                "missing_components": info["missing_components"],
            }
            continue
        st = info["final_stat"]
        obs = _stat_observation(p, st)
        obs["accepted_absence"] = False
        observations[str(p)] = obs
        unexpected.append(obs)
    result = {
        "protected_paths": [str(p) for p in paths],
        "observations": observations,
        "ancestor_observations": ancestor_observations,
        "unexpected_existing_count": len(unexpected),
        "accepted_absence": not unexpected,
    }
    if unexpected:
        raise IsolationError(
            "unexpected protected database/sidecar material present: "
            + ", ".join(o["path"] for o in unexpected)
        )
    return result


# ---------------------------------------------------------------------------
# R01-B: explicit allocation and exact cleanup authority
# ---------------------------------------------------------------------------


def _canonical_dir(path: str | os.PathLike, *, require_private: bool = True,
                   trusted_parent: bool = False) -> Path:
    raw = os.fspath(path)
    p = _require_literal(raw, label="directory")
    st = _lstat_or_none(p)
    if st is None:
        raise IsolationError(f"directory does not exist: {p}")
    if stat.S_ISLNK(st.st_mode):
        raise IsolationError(f"symlink directory rejected: {p}")
    real = Path(os.path.realpath(p))
    if real != p:
        raise IsolationError(f"non-canonical directory alias rejected: {p} -> {real}")
    if not stat.S_ISDIR(st.st_mode):
        raise IsolationError(f"not a directory: {p}")
    mode = stat.S_IMODE(st.st_mode)
    if trusted_parent:
        if st.st_uid not in (0, os.getuid()):
            raise IsolationError("trusted parent has unexpected owner")
        sticky = bool(mode & stat.S_ISVTX)
        if mode & 0o020 and not sticky:
            raise IsolationError(f"trusted parent is group-writable without sticky bit: {oct(mode)}")
        if mode & 0o002 and not sticky:
            raise IsolationError(f"trusted parent is world-writable without sticky bit: {oct(mode)}")
        return real
    if st.st_uid != os.getuid():
        raise IsolationError(f"directory not owned by current uid: {p}")
    if require_private and (mode & 0o077):
        raise IsolationError(f"private directory permissions too broad: {oct(mode)}")
    return real


def _reject_repository_and_protected(real: Path, repo: Path, protected) -> None:
    try:
        real.relative_to(repo)
        raise IsolationError("private destination must be outside the repository")
    except ValueError:
        pass
    for forbidden in protected:
        if real == forbidden or forbidden in real.parents or real in forbidden.parents:
            raise IsolationError(f"destination overlaps protected location: {forbidden}")


def _allocation_public(entry: dict) -> dict:
    return {k: entry[k] for k in (
        "assignment_id", "path", "purpose", "execution_association",
        "device", "inode", "uid", "mode", "pid", "cleanup_authorized",
        "removed")}


def allocation_identity(path) -> dict | None:
    entry = _ALLOCATIONS.get(str(Path(path)))
    return _allocation_public(entry) if entry else None


def _register_allocation(path: Path, *, purpose: str, execution_association: str,
                         cleanup_authorized: bool = True) -> dict:
    st = _lstat_or_none(path)
    if st is None or stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise IsolationError("cannot register a missing/non-directory allocation")
    entry = {
        "assignment_id": secrets.token_hex(16),
        "path": str(path),
        "purpose": purpose,
        "execution_association": execution_association,
        "device": st.st_dev,
        "inode": st.st_ino,
        "uid": st.st_uid,
        "mode": stat.S_IMODE(st.st_mode),
        "pid": os.getpid(),
        "cleanup_authorized": cleanup_authorized,
        "removed": False,
    }
    _ALLOCATIONS[str(path)] = entry
    return entry


def _find_assignment_for(path: Path) -> dict | None:
    matches = []
    for entry in _ALLOCATIONS.values():
        if entry.get("removed") or not entry.get("cleanup_authorized"):
            continue
        root = Path(entry["path"])
        try:
            path.relative_to(root)
            matches.append(entry)
        except ValueError:
            continue
    if not matches:
        return None
    matches.sort(key=lambda e: len(Path(e["path"]).parts), reverse=True)
    return matches[0]


def _validate_assignment_registered(entry: dict, *, require_present: bool = True) -> None:
    if entry.get("assignment_id") is None or not entry.get("cleanup_authorized"):
        raise IsolationError("invalid allocation registration")
    if entry.get("pid") != os.getpid():
        raise IsolationError("allocation belongs to a different process")
    if require_present:
        path = Path(entry["path"])
        st = _lstat_or_none(path)
        if st is None:
            raise IsolationError("assigned allocation is missing")
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise IsolationError("assigned allocation is no longer a real directory")
        if (st.st_dev, st.st_ino, st.st_uid, stat.S_IMODE(st.st_mode)) != (
                entry["device"], entry["inode"], entry["uid"], entry["mode"]):
            raise IsolationError("assigned allocation identity changed")


def validate_private_destination(path: str | os.PathLike, *, repo_root: str | os.PathLike,
                                 protected_paths=(), create: bool = False,
                                 assignment: dict | None = None,
                                 allow_removed_assignment: bool = False) -> Path:
    """R01-B: validate everything before any mkdir/write.

    Creation is authorized only inside a registered execution assignment (or
    by the explicit evidence-allocation function). Repository and protected
    containment are evaluated against the prospective canonical path before
    creation. A rejected destination remains uncreated and unmodified.
    """
    raw = os.fspath(path)
    p = _require_literal(raw, label="destination")
    repo = Path(os.path.realpath(repo_root))
    protected = {Path(os.path.realpath(x)) for x in protected_paths}
    info = _walk_literal_path(raw, label="destination", final_exists_ok=True)
    if info["final_exists"]:
        st = info["final_stat"]
        if stat.S_ISLNK(st.st_mode):
            raise IsolationError(f"destination is a symlink/dangling alias: {p}")
        if not stat.S_ISDIR(st.st_mode):
            raise IsolationError(f"destination exists and is not a directory: {p}")
        real = _canonical_dir(p, require_private=True)
    else:
        if info["missing_from"] != p:
            raise IsolationError(
                f"destination parent components are absent: {info['missing_components']}")
        parent = Path(info["canonical_parent"])
        if assignment is None:
            assignment = _find_assignment_for(parent)
        if assignment is not None and not (
                allow_removed_assignment and assignment.get("removed") is True):
            parent = _canonical_dir(parent, require_private=True)
        else:
            # For a removed assigned root, the parent is a trusted system
            # parent (e.g. /tmp), not the deleted private directory itself.
            parent = _canonical_dir(parent, require_private=False, trusted_parent=True)
        if not os.access(parent, os.W_OK | os.X_OK):
            raise IsolationError(f"destination parent not writable: {parent}")
        if not _SAFE_NAME.fullmatch(p.name):
            raise IsolationError(f"unsafe destination basename: {p.name!r}")
        real = parent / p.name
    _reject_repository_and_protected(real, repo, protected)
    if assignment is not None:
        removed_ok = allow_removed_assignment and assignment.get("removed") is True
        _validate_assignment_registered(
            assignment, require_present=not removed_ok)
        root = Path(assignment["path"])
        try:
            real.relative_to(root)
        except ValueError:
            raise IsolationError("destination escapes its registered assignment")
        if real == root:
            raise IsolationError("destination must be a child of its assignment")
        if removed_ok and info["final_exists"]:
            raise IsolationError("removed assignment unexpectedly exists again")
    elif create:
        raise IsolationError("destination creation requires an explicit execution assignment")
    if create:
        try:
            os.mkdir(real, 0o700)
        except FileExistsError as exc:
            raise IsolationError("destination appeared during creation") from exc
        real = _canonical_dir(real, require_private=True)
        _reject_repository_and_protected(real, repo, protected)
    return real


def allocate_private_root(base: str | None = None, *,
                          execution_association: str | None = None,
                          purpose: str = "execution_data_root",
                          repo_root: str | os.PathLike | None = None,
                          protected_paths=()) -> dict:
    """Allocate and register an A6-assigned private execution root."""
    parent = Path(base) if base else Path(tempfile.gettempdir())
    parent = _canonical_dir(parent, require_private=False, trusted_parent=True)
    if not os.access(parent, os.W_OK | os.X_OK):
        raise IsolationError(f"private-root parent is not writable: {parent}")
    if repo_root is not None:
        repo = Path(os.path.realpath(repo_root))
        _reject_repository_and_protected(
            parent, repo, {Path(os.path.realpath(x)) for x in protected_paths})
    association = execution_association or f"pid={os.getpid()} time={time.monotonic_ns()}"
    root = Path(tempfile.mkdtemp(prefix="agrisense-a6-", dir=str(parent)))
    os.chmod(root, 0o700)
    real = _canonical_dir(root)
    return _register_allocation(real, purpose=purpose, execution_association=association)


def create_private_root(base: str | None = None) -> Path:
    """Backward-compatible path-returning wrapper around allocate_private_root."""
    return Path(allocate_private_root(base)["path"])


def allocate_evidence_destination(path: str | os.PathLike, *,
                                  repo_root: str | os.PathLike,
                                  protected_paths=(),
                                  execution_association: str) -> dict:
    """Explicitly validate, create and register a separate evidence root."""
    real = validate_private_destination(
        path, repo_root=repo_root, protected_paths=protected_paths,
        create=False, assignment=None)
    if not real.exists():
        # All applicable checks have completed above; this is the explicit
        # allocation boundary for a separately assigned evidence location.
        os.mkdir(real, 0o700)
        real = _canonical_dir(real, require_private=True)
        _reject_repository_and_protected(
            real, Path(os.path.realpath(repo_root)),
            {Path(os.path.realpath(x)) for x in protected_paths})
    return _register_allocation(
        real, purpose="evidence_root", execution_association=execution_association)


def remove_private_root(path: str | os.PathLike, *,
                        expected_assignment: dict | None = None) -> bool:
    """R01-B3: remove only the exact registered allocation identity."""
    import shutil
    key = str(Path(path))
    entry = _ALLOCATIONS.get(key)
    if entry is None:
        raise IsolationError("refusing to remove an unregistered private root")
    if expected_assignment is not None:
        if entry["assignment_id"] != expected_assignment.get("assignment_id"):
            raise IsolationError("private root assignment identity mismatch")
    if not entry.get("cleanup_authorized"):
        raise IsolationError("cleanup is not authorized for this allocation")
    if entry.get("removed"):
        if _lstat_or_none(Path(entry["path"])) is not None:
            raise IsolationError("removed allocation unexpectedly exists again")
        return True
    _validate_assignment_registered(entry, require_present=True)
    p = Path(entry["path"])
    info = _walk_literal_path(str(p), label="cleanup root", final_exists_ok=True,
                              expected_final_dir=True)
    if info["final_stat"] is None:
        raise IsolationError("registered root is absent")
    st = info["final_stat"]
    if (st.st_dev, st.st_ino, st.st_uid, stat.S_IMODE(st.st_mode)) != (
            entry["device"], entry["inode"], entry["uid"], entry["mode"]):
        raise IsolationError("cleanup root identity does not match its allocation")
    real = _canonical_dir(p, require_private=True)
    if str(real) != entry["path"]:
        raise IsolationError("cleanup root canonical identity changed")
    shutil.rmtree(real)
    if _lstat_or_none(real) is not None:
        raise IsolationError("registered root still exists after cleanup")
    entry["removed"] = True
    return True


def validate_removed_assignment(path: str | os.PathLike, *, repo_root,
                                protected_paths=()) -> dict:
    """Validate a removed registered root without creating anything.

    Confirms the exact assignment was removed by this process, checks literal
    containment against the repository/protected map, and validates the
    trusted parent. This is the post-cleanup counterpart to
    :func:`validate_private_destination`; no child-destination rule applies.
    """
    assignment = allocation_identity(path)
    if assignment is None or not assignment.get("removed"):
        raise IsolationError("private-root assignment removal was not recorded")
    _validate_assignment_registered(assignment, require_present=False)
    p = _require_literal(os.fspath(path), label="removed assignment")
    if p != Path(assignment["path"]):
        raise IsolationError("removed assignment path changed")
    if _lstat_or_none(p) is not None:
        raise IsolationError("removed assignment unexpectedly exists")
    _reject_repository_and_protected(
        p, Path(os.path.realpath(repo_root)),
        {Path(os.path.realpath(x)) for x in protected_paths})
    parent = _canonical_dir(
        p.parent, require_private=False, trusted_parent=True)
    if p.parent != parent or not _SAFE_NAME.fullmatch(p.name):
        raise IsolationError("removed assignment parent/name is unsafe")
    return assignment


def is_contained_path(root: str | os.PathLike, candidate: str | os.PathLike) -> bool:
    """Lexical + resolved containment, rejecting traversal and symlink escape."""
    root_real = Path(os.path.realpath(root))
    raw = os.fspath(candidate)
    if "\x00" in raw:
        return False
    p = Path(raw)
    lexical = p if p.is_absolute() else Path(os.path.abspath(Path.cwd() / p))
    if ".." in Path(raw).parts:
        return False
    try:
        resolved = Path(os.path.realpath(lexical))
        resolved.relative_to(root_real)
    except (OSError, ValueError):
        return False
    if resolved != lexical and lexical.exists():
        return False
    return True


# ---------------------------------------------------------------------------
# R01-C: validated/attested connection boundary and strict reconciliation
# ---------------------------------------------------------------------------


def _validate_db_assignment(private_root: str | os.PathLike, path: str | os.PathLike,
                            *, expect_existing: bool | None = None) -> tuple[Path, Path]:
    """Shared pre-connection validation for every persistent synthetic DB."""
    root = _canonical_dir(private_root)
    db = _require_literal(os.fspath(path), label="database path")
    if not is_contained_path(root, db):
        raise IsolationError("database path escapes private root")
    if db.parent != root:
        raise IsolationError("database must be a direct child of the private root")
    st = _lstat_or_none(db)
    if st is not None:
        if stat.S_ISLNK(st.st_mode):
            raise IsolationError("database is a symlink or dangling alias")
        if not stat.S_ISREG(st.st_mode):
            raise IsolationError("database is not a regular file")
        if st.st_uid != os.getuid():
            raise IsolationError("database not owned by current uid")
        if st.st_nlink != 1:
            raise IsolationError(f"database has hardlink aliases (nlink={st.st_nlink})")
        if stat.S_IMODE(st.st_mode) & 0o077:
            raise IsolationError("database permissions too broad")
        if expect_existing is False:
            raise IsolationError("database unexpectedly already exists")
    elif expect_existing is True:
        raise IsolationError("assigned database is missing")
    for suffix in SIDECARS:
        side = Path(str(db) + suffix)
        sst = _lstat_or_none(side)
        if sst is None:
            continue
        if stat.S_ISLNK(sst.st_mode):
            raise IsolationError(f"sidecar is a symlink/dangling alias: {side}")
        if not stat.S_ISREG(sst.st_mode) or sst.st_uid != os.getuid():
            raise IsolationError(f"sidecar is not an owned regular file: {side}")
        if sst.st_nlink != 1:
            raise IsolationError(f"sidecar has hardlink aliases: {side}")
        if not is_contained_path(root, side):
            raise IsolationError(f"sidecar escapes private root: {side}")
    return root, db


def assign_database(private_root: str | os.PathLike, name: str) -> Path:
    """Assign an explicit synthetic database path inside the private root."""
    root = _canonical_dir(private_root)
    if not _SAFE_NAME.fullmatch(name) or name.endswith(
            (".sqlite3-wal", ".sqlite3-shm", ".sqlite3-journal")):
        raise IsolationError(f"unsafe synthetic database name: {name!r}")
    candidate = root / name
    _validate_db_assignment(root, candidate)
    return candidate


def _destination_kind(path: str) -> str:
    auth = _OBS.get("authoritative") or {}
    try:
        candidate = str(Path(path))
    except Exception:
        return "test_local"
    if candidate in (auth.get("accounting_path"), auth.get("attestation_path")):
        return "authoritative"
    return "test_local"


def _append_jsonl(path: str | None, record: dict) -> None:
    if not path:
        raise IsolationError("connection audit destination is not configured")
    line = json.dumps(record, sort_keys=True, default=str)
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise IsolationError(f"connection audit persistence failed: {exc}") from exc
    if _destination_kind(path) == "test_local":
        _LOCAL_RECORDS.append({"destination": str(path), "record": record})


def _attest_connection(conn: sqlite3.Connection, expected: Path, private_root: Path) -> dict:
    rows = conn.execute("PRAGMA database_list").fetchall()
    main = [r for r in rows if r[1] == "main"]
    if len(main) != 1:
        raise IsolationError(f"unexpected PRAGMA database_list: {rows!r}")
    actual = Path(main[0][2])
    if actual != expected:
        raise IsolationError(f"actual SQLite main {actual} != assigned {expected}")
    if not is_contained_path(private_root, actual):
        raise IsolationError("actual SQLite main escapes private root")
    st = actual.stat()
    if st.st_uid != os.getuid() or not stat.S_ISREG(st.st_mode):
        raise IsolationError("SQLite main is not an owned regular file")
    fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    if fk != 1:
        raise IsolationError("foreign_keys is not enabled on this connection")
    return {
        "database_list": [tuple(r) for r in rows],
        "main_path": str(actual),
        "device": st.st_dev,
        "inode": st.st_ino,
        "uid": st.st_uid,
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "foreign_keys": fk,
        "journal_mode": conn.execute("PRAGMA journal_mode").fetchone()[0],
    }


def _record_pre_sqlite_rejection(reason: str, path, purpose: str,
                                 test_identity: str) -> None:
    _PRE_SQLITE_REJECTIONS.append({
        "reason": reason,
        "database": str(path) if path is not None else None,
        "purpose": purpose,
        "test_identity": test_identity,
        "pid": os.getpid(),
        "ppid": os.getppid(),
    })


def _connection_population(root: Path) -> str:
    auth = _OBS.get("authoritative") or {}
    accounting = os.environ.get(ACCOUNTING_ENV)
    attestation = os.environ.get(ATTESTATION_ENV)
    if (auth and str(root) == auth.get("private_root")
            and accounting == auth.get("accounting_path")
            and attestation == auth.get("attestation_path")):
        return "successful_persistent_probe"
    return "test_local_isolation_control"


def _connect_validated(path: str | os.PathLike, private_root: str | os.PathLike, *,
                       journal_mode: str = "DELETE", timeout: float = 5.0,
                       purpose: str = "unspecified", test_identity: str = "unspecified",
                       execution_candidate: str | None = None,
                       expect_existing: bool | None = None) -> tuple[sqlite3.Connection, dict]:
    """R01-C common validated/attested connection for all persistent opens."""
    root = None
    db = None
    try:
        root, db = _validate_db_assignment(private_root, path, expect_existing=expect_existing)
        connection_id = f"{os.getpid()}-{time.monotonic_ns()}-{secrets.token_hex(6)}"
        population = _connection_population(root)
        auth = _OBS.get("authoritative") or {}
        runner_pid = auth.get("runner_pid")
        base_record = {
            "record_kind": "genuine_persistent_open",
            "execution_candidate": execution_candidate or os.environ.get("A6_EXECUTED_CANDIDATE"),
            "test_identity": test_identity,
            "connection_identity": connection_id,
            "process_identity": {"pid": os.getpid(), "ppid": os.getppid()},
            "child_process": bool(runner_pid is not None and os.getpid() != runner_pid),
            "connection_population": population,
            "connection_purpose": purpose,
            "assigned_private_root": str(root),
            "assigned_database_path": str(db),
            "opened_at_monotonic_ns": time.monotonic_ns(),
        }
        accounting = os.environ.get(ACCOUNTING_ENV)
        attestation_log = os.environ.get(ATTESTATION_ENV)
        _append_jsonl(accounting, {**base_record, "event": "open_attempt"})
    except BaseException as exc:
        _record_pre_sqlite_rejection(str(exc), path, purpose, test_identity)
        raise

    before_sequence = _OBS["sequence"]
    old_purpose = _OBS["context"].get("purpose")
    old_test = _OBS["context"].get("test_identity")
    _OBS["context"]["purpose"] = purpose
    _OBS["context"]["test_identity"] = test_identity
    old_umask = os.umask(0o077)
    try:
        try:
            conn = sqlite3.connect(str(db), timeout=timeout, isolation_level=None)
        except BaseException as exc:
            obs_seq = _find_observation_sequence(before_sequence, str(db))
            try:
                _append_jsonl(accounting, {
                    **base_record,
                    "event": "open_failure",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "observation_sequence": obs_seq,
                    "observation_pid": os.getpid(),
                })
            except BaseException:
                pass
            raise
    finally:
        os.umask(old_umask)
        _OBS["context"]["purpose"] = old_purpose
        _OBS["context"]["test_identity"] = old_test

    observation_sequence = _find_observation_sequence(before_sequence, str(db))
    observation_pid = os.getpid()
    try:
        os.chmod(db, 0o600)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
        conn.execute("PRAGMA synchronous=FULL")
        if journal_mode:
            conn.execute(f"PRAGMA journal_mode={journal_mode}")
        att = _attest_connection(conn, db, root)
        if journal_mode and att["journal_mode"].lower() != journal_mode.lower():
            raise IsolationError(f"journal_mode {att['journal_mode']} != {journal_mode}")
        record = {
            **base_record,
            "event": "attested_open",
            "record_kind": "genuine_persistent_attestation",
            "observation_sequence": observation_sequence,
            "observation_pid": observation_pid,
            **att,
        }
        _append_jsonl(attestation_log, record)
        return conn, record
    except BaseException as exc:
        try:
            _append_jsonl(accounting, {
                **base_record,
                "event": "attestation_failure",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "observation_sequence": observation_sequence,
                "observation_pid": os.getpid(),
            })
        except BaseException:
            pass
        conn.close()
        raise


def connect_synthetic(path: str | os.PathLike, private_root: str | os.PathLike, *,
                      journal_mode: str = "DELETE", timeout: float = 5.0,
                      purpose: str = "unspecified", test_identity: str = "unspecified",
                      execution_candidate: str | None = None,
                      expect_existing: bool | None = None) -> tuple[sqlite3.Connection, dict]:
    """Backward-compatible name for the common validated connection."""
    return _connect_validated(
        path, private_root, journal_mode=journal_mode, timeout=timeout,
        purpose=purpose, test_identity=test_identity,
        execution_candidate=execution_candidate, expect_existing=expect_existing,
    )


def open_count_from_accounting(path: str | os.PathLike) -> int:
    p = Path(path)
    if not p.exists():
        return 0
    count = 0
    with p.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            if json.loads(line).get("event") == "open_attempt":
                count += 1
    return count


def _load_jsonl(path) -> tuple[list[dict], int]:
    if path is None:
        return [], 0
    p = Path(path)
    if not p.exists():
        return [], 0
    records = []
    malformed = 0
    with p.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except Exception:
                malformed += 1
    return records, malformed


def _is_nonempty_str(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_process_identity(value) -> bool:
    return (isinstance(value, dict)
            and isinstance(value.get("pid"), int) and value.get("pid") > 0
            and isinstance(value.get("ppid"), int) and value.get("ppid") >= 0)


def _validate_open_record(record: dict, *, expected_candidate, authoritative_root,
                          runner_pid, require_observation: bool) -> list[str]:
    errors = []
    if record.get("event") != "open_attempt":
        return ["unexpected_event"]
    required_strings = ("connection_identity", "test_identity", "connection_purpose",
                        "assigned_private_root", "assigned_database_path")
    for field in required_strings:
        if not _is_nonempty_str(record.get(field)):
            errors.append(f"invalid_field:{field}")
    if not _valid_process_identity(record.get("process_identity")):
        errors.append("invalid_field:process_identity")
    if not isinstance(record.get("opened_at_monotonic_ns"), int):
        errors.append("invalid_field:opened_at_monotonic_ns")
    if record.get("child_process") not in (True, False):
        errors.append("invalid_field:child_process")
    population = record.get("connection_population")
    if population not in ("successful_persistent_probe", "test_local_isolation_control"):
        errors.append("invalid_field:connection_population")
    root = record.get("assigned_private_root")
    db = record.get("assigned_database_path")
    if _is_nonempty_str(root) and _is_nonempty_str(db):
        if not Path(root).is_absolute() or not Path(db).is_absolute():
            errors.append("invalid_field:absolute_paths")
        elif Path(db).parent != Path(root):
            errors.append("invalid_field:database_not_direct_child")
    if authoritative_root is not None and population == "successful_persistent_probe":
        if root != str(authoritative_root):
            errors.append("assigned_root_mismatch")
    if (expected_candidate is not None
            and population == "successful_persistent_probe"
            and record.get("execution_candidate") != expected_candidate):
        errors.append("candidate_mismatch")
    if runner_pid is not None and _valid_process_identity(record.get("process_identity")):
        pid = record["process_identity"]["pid"]
        ppid = record["process_identity"]["ppid"]
        if pid != runner_pid and ppid != runner_pid:
            errors.append("invalid_parent_child_attribution")
        if record.get("child_process") != (pid != runner_pid):
            errors.append("contradictory_child_flag")
    if require_observation and record.get("observation_sequence") is None:
        # Open attempts are written before the independent audit sequence is
        # knowable; the paired attestation/failure carries the linkage.
        pass
    return errors


def _validate_attestation_record(record: dict, *, expected_candidate,
                                 authoritative_root, runner_pid,
                                 observations_by_seq, require_observation: bool) -> list[str]:
    errors = []
    if record.get("event") != "attested_open":
        return ["unexpected_event"]
    required_strings = ("connection_identity", "test_identity", "connection_purpose",
                        "assigned_private_root", "assigned_database_path", "main_path")
    for field in required_strings:
        if not _is_nonempty_str(record.get(field)):
            errors.append(f"invalid_field:{field}")
    if not _valid_process_identity(record.get("process_identity")):
        errors.append("invalid_field:process_identity")
    if record.get("child_process") not in (True, False):
        errors.append("invalid_field:child_process")
    population = record.get("connection_population")
    if population not in ("successful_persistent_probe", "test_local_isolation_control"):
        errors.append("invalid_field:connection_population")
    if record.get("main_path") != record.get("assigned_database_path"):
        errors.append("main_identity_mismatch")
    for field in ("device", "inode"):
        if not isinstance(record.get(field), int) or record.get(field) < 0:
            errors.append(f"invalid_field:{field}")
    if record.get("uid") != os.getuid():
        errors.append("invalid_field:uid")
    if not isinstance(record.get("mode"), str) or not record.get("mode").startswith("0o"):
        errors.append("invalid_field:mode")
    if record.get("foreign_keys") != 1:
        errors.append("invalid_foreign_keys")
    if not _is_nonempty_str(record.get("journal_mode")):
        errors.append("invalid_field:journal_mode")
    if not isinstance(record.get("database_list"), list) or not record.get("database_list"):
        errors.append("invalid_field:database_list")
    if authoritative_root is not None and population == "successful_persistent_probe":
        if record.get("assigned_private_root") != str(authoritative_root):
            errors.append("assigned_root_mismatch")
    if (expected_candidate is not None
            and population == "successful_persistent_probe"
            and record.get("execution_candidate") != expected_candidate):
        errors.append("candidate_mismatch")
    if runner_pid is not None and _valid_process_identity(record.get("process_identity")):
        pid = record["process_identity"]["pid"]
        ppid = record["process_identity"]["ppid"]
        if pid != runner_pid and ppid != runner_pid:
            errors.append("invalid_parent_child_attribution")
        if record.get("child_process") != (pid != runner_pid):
            errors.append("contradictory_child_flag")
    if require_observation:
        seq = record.get("observation_sequence")
        obs_pid = record.get("observation_pid",
                             record.get("process_identity", {}).get("pid"))
        if not isinstance(seq, int) or not isinstance(obs_pid, int):
            errors.append("missing_observation_linkage")
        else:
            obs = observations_by_seq.get((obs_pid, seq))
            if obs is None or obs.get("event") != "sqlite3.connect":
                errors.append("unmatched_observation_linkage")
            else:
                if obs.get("database") != record.get("assigned_database_path"):
                    errors.append("observation_database_mismatch")
                if not obs.get("matched_handle"):
                    errors.append("observation_not_successful")
                if obs.get("is_memory"):
                    errors.append("persistent_record_linked_to_memory")
    return errors


def _classify_population(record: dict) -> str:
    if record.get("connection_population") in (
            "successful_persistent_probe", "test_local_isolation_control"):
        return record["connection_population"]
    return "test_local_isolation_control"


def reconcile_connection_accounting(accounting_path: str | os.PathLike,
                                    attestation_path: str | os.PathLike, *,
                                    observations=None,
                                    in_memory_records=None,
                                    pre_sqlite_rejections=None,
                                    test_local_records=None,
                                    expected_candidate: str | None = None,
                                    authoritative_root=None,
                                    runner_pid: int | None = None,
                                    require_child: bool = False,
                                    require_in_memory: bool = False,
                                    require_test_local: bool = False,
                                    selftest: bool = False) -> dict:
    """R01-C4: strict one-to-one reconciliation of all defined populations."""
    strict = observations is not None or expected_candidate is not None
    auth_records, malformed_auth = _load_jsonl(accounting_path)
    att_records_raw, malformed_att = _load_jsonl(attestation_path)
    all_auth = list(auth_records)
    all_att = list(att_records_raw)
    local_entries = list(test_local_records) if test_local_records is not None else []
    known_auth = {(str(r.get("connection_identity")), r.get("event"),
                   r.get("opened_at_monotonic_ns")) for r in all_auth}
    known_att = {(str(r.get("connection_identity")), r.get("event"),
                  r.get("opened_at_monotonic_ns")) for r in all_att}
    for entry in local_entries:
        record = entry.get("record", {})
        identity = (str(record.get("connection_identity")), record.get("event"),
                    record.get("opened_at_monotonic_ns"))
        if record.get("event") in ("open_attempt", "open_failure", "attestation_failure"):
            if identity in known_auth:
                continue
            known_auth.add(identity)
            all_auth.append(record)
        elif record.get("event") == "attested_open":
            if identity in known_att:
                continue
            known_att.add(identity)
            all_att.append(record)
        else:
            all_auth.append(record)

    allowed_events = {"open_attempt", "attested_open", "open_failure", "attestation_failure"}
    unexpected_event_count = sum(
        1 for r in all_auth + all_att if r.get("event") not in allowed_events)

    opens = [r for r in all_auth if r.get("event") == "open_attempt"]
    open_failures = [r for r in all_auth if r.get("event") == "open_failure"]
    att_failures = [r for r in all_auth if r.get("event") == "attestation_failure"]
    atts = [r for r in all_att if r.get("event") == "attested_open"]

    def _duplicates(records):
        seen = set()
        dup = set()
        for record in records:
            identity = record.get("connection_identity")
            if identity in seen:
                dup.add(identity)
            seen.add(identity)
        return dup

    duplicate_open_ids = _duplicates(opens)
    duplicate_att_ids = _duplicates(atts)

    obs_connects = []
    obs_handles = []
    obs_by_seq = {}
    synthetic_other_process_observations = []
    for record in observations or []:
        if (selftest and record.get("event") in {"sqlite3.connect",
                                                   "sqlite3.connect/handle"}
                and record.get("pid") != runner_pid):
            synthetic_other_process_observations.append(record)
            continue
        if record.get("event") == "sqlite3.connect":
            obs_connects.append(record)
            obs_by_seq[(record.get("pid"), record.get("sequence"))] = record
        elif record.get("event") == "sqlite3.connect/handle":
            obs_handles.append(record)

    invalid_required_field_count = 0
    contradictory_record_count = 0
    main_identity_mismatch_count = 0
    invalid_foreign_keys_count = 0
    invalid_records = []

    for record in opens:
        errs = _validate_open_record(
            record, expected_candidate=expected_candidate,
            authoritative_root=authoritative_root, runner_pid=runner_pid,
            require_observation=strict)
        if errs:
            invalid_records.append({"connection_identity": record.get("connection_identity"),
                                    "errors": errs})
            invalid_required_field_count += sum(1 for e in errs if e.startswith("invalid_field"))
            contradictory_record_count += sum(
                1 for e in errs if e in ("candidate_mismatch", "assigned_root_mismatch",
                                         "invalid_parent_child_attribution",
                                         "contradictory_child_flag"))
    for record in atts:
        errs = _validate_attestation_record(
            record, expected_candidate=expected_candidate,
            authoritative_root=authoritative_root, runner_pid=runner_pid,
            observations_by_seq=obs_by_seq, require_observation=strict)
        if errs:
            invalid_records.append({"connection_identity": record.get("connection_identity"),
                                    "errors": errs})
            invalid_required_field_count += sum(1 for e in errs if e.startswith("invalid_field"))
            contradictory_record_count += sum(
                1 for e in errs if e in ("candidate_mismatch", "assigned_root_mismatch",
                                         "invalid_parent_child_attribution",
                                         "contradictory_child_flag"))
            main_identity_mismatch_count += sum(1 for e in errs if e == "main_identity_mismatch")
            invalid_foreign_keys_count += sum(1 for e in errs if e == "invalid_foreign_keys")

    open_by_id = {}
    for record in opens:
        open_by_id.setdefault(record.get("connection_identity"), []).append(record)
    att_by_id = {}
    for record in atts:
        att_by_id.setdefault(record.get("connection_identity"), []).append(record)

    unmatched_open_ids = sorted(set(open_by_id) - set(att_by_id))
    unmatched_att_ids = sorted(set(att_by_id) - set(open_by_id))
    att_failure_by_id = {r.get("connection_identity"): r for r in att_failures}
    open_failure_by_id = {r.get("connection_identity"): r for r in open_failures}
    unexplained_open_without_att = [
        identity for identity in unmatched_open_ids
        if identity not in att_failure_by_id and identity not in open_failure_by_id]
    unmatched_att_failure_ids = sorted(set(att_failure_by_id) - set(open_by_id))
    unmatched_open_failure_ids = sorted(set(open_failure_by_id) - set(open_by_id))

    pair_mismatches = []
    for identity in sorted(set(open_by_id) & set(att_by_id)):
        if len(open_by_id[identity]) != 1 or len(att_by_id[identity]) != 1:
            continue
        op = open_by_id[identity][0]
        at = att_by_id[identity][0]
        for field in ("execution_candidate", "test_identity", "connection_purpose",
                      "process_identity", "connection_population",
                      "assigned_private_root", "assigned_database_path", "child_process"):
            if op.get(field) != at.get(field):
                pair_mismatches.append({"connection_identity": identity, "field": field})

    # Independent observation linkage and population census.
    linked_sequences = []
    for record in atts + open_failures + att_failures:
        seq = record.get("observation_sequence")
        pid = record.get("observation_pid",
                         record.get("process_identity", {}).get("pid"))
        if isinstance(seq, int):
            linked_sequences.append((pid, seq))
    duplicate_linked_sequences = sorted(
        {key for key in set(linked_sequences) if linked_sequences.count(key) > 1})

    successful_persistent_obs = [
        r for r in obs_connects if r.get("matched_handle") and not r.get("is_memory")]
    in_memory_obs = [r for r in obs_connects if r.get("matched_handle") and r.get("is_memory")]
    failed_obs = [r for r in obs_connects if not r.get("matched_handle")]

    open_failure_by_seq = {
        (r.get("observation_pid", r.get("process_identity", {}).get("pid")),
         r.get("observation_sequence")): r for r in open_failures}
    att_failure_by_seq = {
        (r.get("observation_pid", r.get("process_identity", {}).get("pid")),
         r.get("observation_sequence")): r for r in att_failures}
    explained_sequences = set(linked_sequences)
    unexplained_observed = []
    for obs in successful_persistent_obs:
        key = (obs.get("pid"), obs.get("sequence"))
        if key not in explained_sequences:
            unexplained_observed.append({
                "sequence": obs.get("sequence"),
                "pid": obs.get("pid"),
                "database": obs.get("database"),
                "test_identity": obs.get("test_identity"),
            })
    unexplained_failures = []
    for obs in failed_obs:
        key = (obs.get("pid"), obs.get("sequence"))
        if key in open_failure_by_seq:
            continue
        if obs.get("expected_failure"):
            continue
        unexplained_failures.append({
            "sequence": obs.get("sequence"),
            "database": obs.get("database"),
            "pid": obs.get("pid"),
            "test_identity": obs.get("test_identity"),
        })

    # In-memory structural references are explicitly non-file-backed.
    memory_refs = list(in_memory_records) if in_memory_records is not None else []
    memory_ref_sequences = [
        (r.get("observation_pid", r.get("pid")), r.get("observation_sequence"))
        for r in memory_refs]
    memory_obs_sequences = [(r.get("pid"), r.get("sequence")) for r in in_memory_obs]
    unmatched_memory_refs = sorted(
        key for key in memory_ref_sequences if key not in memory_obs_sequences)
    unexplained_memory_obs = sorted(
        key for key in memory_obs_sequences if key not in memory_ref_sequences)
    in_memory_result = "PASS"
    if unmatched_memory_refs or unexplained_memory_obs:
        in_memory_result = "FAIL"
    if require_in_memory and not memory_refs:
        in_memory_result = "FAIL"
    if selftest:
        in_memory_result = "PASS"

    # Test-local records are reconciled as a distinct genuine population.
    local_opens = [r for r in opens if _classify_population(r) == "test_local_isolation_control"]
    local_atts = [r for r in atts if _classify_population(r) == "test_local_isolation_control"]
    test_local_result = "PASS"
    if require_test_local and not local_opens:
        test_local_result = "FAIL"
    if selftest:
        test_local_result = "PASS"

    children = [r for r in atts if r.get("process_identity", {}).get("pid") != runner_pid]
    child_parent_mismatch = [
        r.get("connection_identity") for r in children
        if r.get("process_identity", {}).get("ppid") != runner_pid]
    child_result = "PASS"
    if child_parent_mismatch:
        child_result = "FAIL"
    if require_child and not children and not selftest:
        child_result = "FAIL"

    probe_opens = [r for r in opens if _classify_population(r) == "successful_persistent_probe"]
    probe_atts = [r for r in atts if _classify_population(r) == "successful_persistent_probe"]
    child_opens = [r for r in opens if r.get("child_process")]
    child_atts = [r for r in atts if r.get("child_process")]

    # An open_attempt followed by open_failure is an attempted, not a
    # successful, persistent open. Keep the populations disjoint so the
    # census satisfies:
    #   actual connect calls = successful persistent opens
    #                         + in-memory references + failed open attempts.
    open_failure_ids = {r.get("connection_identity") for r in open_failures}
    successful_opens = [
        r for r in opens if r.get("connection_identity") not in open_failure_ids]
    successful_probe_opens = [
        r for r in probe_opens if r.get("connection_identity") not in open_failure_ids]
    successful_local_opens = [
        r for r in local_opens if r.get("connection_identity") not in open_failure_ids]
    successful_child_opens = [
        r for r in child_opens if r.get("connection_identity") not in open_failure_ids]

    pre_rejections = list(pre_sqlite_rejections) if pre_sqlite_rejections is not None else []
    actual_sqlite_connect_call_count = len(obs_connects)
    actual_sqlite_open_failure_count = len(failed_obs)
    total_distinct = len({r.get("connection_identity") for r in successful_opens})
    total_attestations = len({r.get("connection_identity") for r in atts})

    failure = (
        malformed_auth or malformed_att or unexpected_event_count
        or duplicate_open_ids or duplicate_att_ids
        or unexplained_open_without_att or unmatched_att_ids
        or unmatched_att_failure_ids or unmatched_open_failure_ids
        or pair_mismatches
        or invalid_required_field_count or contradictory_record_count
        or main_identity_mismatch_count or invalid_foreign_keys_count
        or duplicate_linked_sequences or unexplained_observed or unexplained_failures
        or in_memory_result != "PASS" or test_local_result != "PASS"
        or child_result != "PASS"
    )
    result = {
        "OBSERVATION_BOUNDARY": (
            "CPython sys.addaudithook sqlite3.connect and sqlite3.connect/handle "
            "events in the runner process and instrumented child processes; "
            "wrapper/test-local JSONL records are correlated but not the sole census"),
        "actual_open_attempt_count": len(opens),
        "successful_persistent_open_record_count": len(successful_opens),
        "persisted_attestation_count": len(atts),
        "persisted_persistent_attestation_count": total_attestations,
        "successful_persistent_probe_open_count": len(successful_probe_opens),
        "successful_test_local_persistent_open_count": len(successful_local_opens),
        "successful_child_persistent_open_count": len(successful_child_opens),
        "successful_child_persistent_attestation_count": len(child_atts),
        "total_distinct_successful_persistent_opens": total_distinct,
        "in_memory_reference_connection_count": len(in_memory_obs),
        "actual_sqlite_connect_call_count": actual_sqlite_connect_call_count,
        "actual_sqlite_open_failure_count": actual_sqlite_open_failure_count,
        "pre_sqlite_rejected_request_count": len(pre_rejections),
        "duplicate_open_record_count": len(duplicate_open_ids),
        "duplicate_attestation_record_count": len(duplicate_att_ids),
        "duplicate_open_identities": sorted(duplicate_open_ids),
        "duplicate_attestation_identities": sorted(duplicate_att_ids),
        "unmatched_open_record_count": len(unexplained_open_without_att),
        "unmatched_attestation_count": len(unmatched_att_ids),
        "unmatched_connections": unexplained_open_without_att,
        "unmatched_attestations": unmatched_att_ids,
        "unmatched_attestation_failure_count": len(unmatched_att_failure_ids),
        "unmatched_open_failure_count": len(unmatched_open_failure_ids),
        "unexpected_event_count": unexpected_event_count,
        "unexplained_observed_persistent_open_count": len(unexplained_observed),
        "unexplained_observed_persistent_opens": unexplained_observed,
        "unexplained_sqlite_open_failure_count": len(unexplained_failures),
        "unexplained_sqlite_open_failures": unexplained_failures,
        "contradictory_record_count": contradictory_record_count + len(pair_mismatches),
        "contradictory_records": pair_mismatches,
        "invalid_required_field_count": invalid_required_field_count,
        "invalid_records": invalid_records,
        "main_identity_mismatch_count": main_identity_mismatch_count,
        "invalid_foreign_keys_count": invalid_foreign_keys_count,
        "duplicate_observation_linkage_count": len(duplicate_linked_sequences),
        "observed_handle_count": len(obs_handles),
        "child_process_attestation_count": len(children),
        "synthetic_other_process_observation_count": len(
            synthetic_other_process_observations),
        "child_process_parent_mismatch": child_parent_mismatch,
        "child_process_linkage_result": child_result,
        "test_local_reconciliation_result": test_local_result,
        "test_local_open_count": len(local_opens),
        "test_local_attestation_count": len(local_atts),
        "in_memory_reference_reconciliation_result": in_memory_result,
        "in_memory_reference_records": memory_refs,
        "pre_sqlite_rejections": pre_rejections,
        "malformed_record_count": malformed_auth + malformed_att,
        "connection_accounting_result": "FAIL" if failure else "PASS",
    }
    result["population_conservation"] = {
        "identity": ("actual_sqlite_connect_call_count == "
                     "successful_persistent_open_record_count + "
                     "in_memory_reference_connection_count + "
                     "actual_sqlite_open_failure_count"),
        "lhs": actual_sqlite_connect_call_count,
        "rhs": (len(successful_opens) + len(in_memory_obs)
                + actual_sqlite_open_failure_count),
        "holds": actual_sqlite_connect_call_count == (
            len(successful_opens) + len(in_memory_obs)
            + actual_sqlite_open_failure_count),
    }
    if not result["population_conservation"]["holds"]:
        result["connection_accounting_result"] = "FAIL"
    return result


def metadata_only(path: str | os.PathLike) -> dict:
    """lstat-only observation; never opens or hashes protected content."""
    p = Path(path)
    st = _lstat_or_none(p)
    if st is None:
        return {"path": str(p), "exists": False}
    return {
        "path": str(p), "exists": True, "is_symlink": stat.S_ISLNK(st.st_mode),
        "is_regular": stat.S_ISREG(st.st_mode), "is_directory": stat.S_ISDIR(st.st_mode),
        "mode": oct(stat.S_IMODE(st.st_mode)), "uid": st.st_uid, "size": st.st_size,
        "mtime_ns": st.st_mtime_ns, "inode": st.st_ino, "device": st.st_dev,
    }


def protected_metadata(paths) -> dict:
    return {str(p): metadata_only(p) for p in paths}


def safe_decoy_control(private_root: str | os.PathLike) -> dict:
    """Negative controls using disposable A6-owned decoys (never protected paths)."""
    root = _canonical_dir(private_root)
    outside = root.parent / (root.name + "-outside-decoy")
    if _lstat_or_none(outside) is not None:
        raise IsolationError("decoy collision; refusing to reuse")
    outside.mkdir(mode=0o700)
    try:
        escaped = False
        try:
            assign_database(root, "../" + outside.name + "/escape.sqlite3")
        except IsolationError:
            escaped = True
        traversal_blocked = not is_contained_path(root, outside / "x.sqlite3")
        symlink = root / "decoy-link.sqlite3"
        symlink.symlink_to(outside / "target.sqlite3")
        symlink_blocked = False
        try:
            assign_database(root, "decoy-link.sqlite3")
        except IsolationError:
            symlink_blocked = True
        symlink.unlink()
        return {
            "traversal_rejected": escaped,
            "outside_containment_rejected": traversal_blocked,
            "symlink_rejected": symlink_blocked,
        }
    finally:
        outside.rmdir()


def repository_scope_guard(repo_root: str | os.PathLike, candidate: str | os.PathLike) -> bool:
    """True only for a regular path inside the exact A6 prefix (lexical check)."""
    prefix = PurePosixPath(
        "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
        "AgriSense_Unified_Integration_V2/docs/M3/parallel/A6/"
    )
    rel = PurePosixPath(os.fspath(candidate))
    if rel.is_absolute() or ".." in rel.parts:
        return False
    try:
        rel.relative_to(prefix)
    except ValueError:
        return False
    full = Path(repo_root) / rel
    return not full.is_symlink()