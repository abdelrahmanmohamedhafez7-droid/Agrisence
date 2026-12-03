"""Pytest startup plug-in enforcing real application SQLite isolation.

The environment is checked at plugin import before ``api.app`` is imported, and the
SQLite audit guard is installed next so an ignored/ineffective database setting is
blocked before any unexpected file-backed connection can open.  In composed A3 mode
the configuration object is *bound by measurement* during ``pytest_configure`` (see
``_resolve``), so no attribute of this module is ever lazily faked.
"""
from __future__ import annotations

import os

from database_isolation import (
    install_sqlite_open_guard,
    validate_a3_assignment,
    validate_environment,
    verify_store_binding,
    write_isolation_report,
)

# --------------------------------------------------------------------------- #
# Two supported execution modes.
#
# STANDALONE (``-p pytest_db_isolation`` with no A3 launcher): unchanged behavior.
# The environment is validated, the guard installed, the application imported, the
# store binding verified and the isolation report written here, exclusively.
#
# COMPOSED (the adopted A3 launcher already did all of that): the launcher has
# already validated the environment, installed its Central guard, created the
# assignment exclusively, imported ``api.app`` and written the correlated A3
# attestation.  Repeating those steps would either collide with the existing
# report (its creation is O_EXCL) or, worse, rewrite authoritative evidence.
#
# In composed mode this module therefore *adopts* the already validated
# configuration through the required legacy name ``_CONFIG``, but only after
# establishing, in this same process, that the A3 state really is authoritative:
# the bootstrap gate actually passed, the guard is actually installed, the report
# was actually written by this process, and the live store still agrees with the
# assigned database.  Any disagreement re-runs the full standalone path, which
# will then fail closed on its own terms rather than silently accepting a
# half-formed composition.
# --------------------------------------------------------------------------- #
_COMPOSED = os.environ.get("AGRISENSE_R4_ISOLATION_ACTIVE") == "1"


def _adopt_composed_configuration():
    """Return the launcher-validated config, or None to fall back to standalone."""
    if not _COMPOSED:
        return None
    import json  # noqa: PLC0415

    import a3_bootstrap  # noqa: PLC0415 - sibling module, loaded by the launcher

    if not a3_bootstrap._state.get("gate_passed"):
        return None
    if a3_bootstrap._state.get("gate") is None:
        return None
    config = validate_a3_assignment(pre_import=False)

    # One authoritative report lifecycle: the A3 attestation is the only report,
    # and it must already exist, already be this process's, and already belong to
    # this assignment.  Adopting a missing or foreign report would fabricate
    # evidence, so it is a fallback (and therefore a fail-closed rejection).
    if not config.report_path.is_file() or config.report_path.is_symlink():
        return None
    try:
        payload = json.loads(config.report_path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("allocator") != "A3_ONLY":
        return None
    if payload.get("pid") != os.getpid() or payload.get("ppid") != os.getppid():
        return None
    if payload.get("assigned_database_path") != str(config.assigned_database):
        return None
    if payload.get("audit_hook_installed") is not True:
        return None

    import api.app as _application  # noqa: PLC0415
    facts = verify_store_binding(_application.store, _application._db_path, config)
    if facts.get("store_db_path") != str(config.assigned_database):
        return None
    return config, facts, payload


_COMPOSED_STATE = None          # resolved during pytest_configure, never lazily
_CONFIG = None
_STORE_FACTS = None
_REPORT = None
COMPOSED_MODE = None


def _resolve():
    """Materialise the module-level configuration exactly once.

    Called from ``pytest_configure``, which is the earliest moment at which the
    composed A3 attestation can legitimately exist (the ``-p`` import happens
    first; ``a3_pytest_plugin.pytest_configure`` -- registered ahead of this one
    -- writes the report).  Resolution is therefore *real work at a defined hook*,
    not a deferred attribute lookup: after ``pytest_configure`` returns, every
    name below holds a value that was actually measured.
    """
    global _CONFIG, _STORE_FACTS, _REPORT, COMPOSED_MODE, _COMPOSED_STATE
    if _COMPOSED_STATE is not None:
        return _COMPOSED_STATE
    adopted = _adopt_composed_configuration()
    if adopted is not None:
        _CONFIG, _STORE_FACTS, _REPORT = adopted
        COMPOSED_MODE = True
        _COMPOSED_STATE = {"mode": "composed", "report_written_here": False}
        return _COMPOSED_STATE
    _CONFIG = validate_environment()
    install_sqlite_open_guard(_CONFIG)
    COMPOSED_MODE = False
    try:
        import api.app as _application  # noqa: PLC0415

        _STORE_FACTS = verify_store_binding(
            _application.store, _application._db_path, _CONFIG
        )
        _REPORT = write_isolation_report(_CONFIG, _STORE_FACTS)
    except Exception as exc:
        # Rejecting here aborts the session before any test executes.
        raise RuntimeError(
            "fail-closed SQLite isolation guard rejected application startup: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    _COMPOSED_STATE = {"mode": "standalone", "report_written_here": True}
    return _COMPOSED_STATE


def pytest_configure(config):  # noqa: ANN001
    """Bind the isolation configuration for real, before collection.

    Ordering is guaranteed by the launcher: ``a3_pytest_plugin`` is registered
    ahead of this module, so its ``pytest_configure`` has already written the A3
    attestation by the time this runs.  That makes composed adoption verifiable
    here at full strength rather than being postponed to an attribute access.
    """
    _resolve()
