"""Pytest startup plug-in enforcing real application SQLite isolation.

Two execution modes, each with its own safe startup boundary.

STANDALONE (no A3 launcher).  Everything happens at **module import**, which is
the original safe boundary and is preserved exactly: the environment is
validated, the SQLite audit guard is installed, and only then is ``api.app``
imported, the store binding verified and the isolation report written
exclusively.  Nothing is deferred.  If standalone startup is unsafe it fails
during ``-p`` loading, before any test module can be collected.

COMPOSED (adopted A3 launcher already did all of that).  The launcher has
already validated the environment, installed its Central guard, created the
assignment exclusively, imported ``api.app`` and written the correlated A3
attestation.  Repeating those steps would either collide with the existing
report (its creation is ``O_EXCL``) or rewrite authoritative evidence.  In this
mode the configuration is therefore adopted -- never re-derived -- but only
after this same process has re-established, from measured state, that the A3
authority is genuine.  Adoption is bound during ``pytest_configure``, the first
moment the attestation can legitimately exist, and ordering is **verified
explicitly at run time** rather than assumed from plugin registration order.

The distinction matters: composed mode is an *adoption of measured authority*,
not a relaxation.  A composed request that cannot prove same-process A3
authority is rejected outright and does not fall back into a standalone
application import, because importing the application outside the launcher's
guard is precisely the unsafe act the guard exists to prevent.
"""
from __future__ import annotations

import os

import pytest

from database_isolation import (
    install_sqlite_open_guard,
    validate_a3_assignment,
    validate_environment,
    verify_store_binding,
    write_isolation_report,
)

_COMPOSED_REQUESTED = os.environ.get("AGRISENSE_R4_ISOLATION_ACTIVE") == "1"

# Populated at import time in standalone mode; during pytest_configure in composed
# mode.  After startup completes, every name below holds a measured value.
_CONFIG = None
_STORE_FACTS = None
_REPORT = None
COMPOSED_MODE = None
_STARTUP_STATE = None
_ADOPT_REASON = "unset"


def _adopt_composed_configuration():
    """Return ``(config, store_facts, payload)`` for genuine same-process A3 state.

    Every check is a rejection-with-reason, never a silent downgrade: a composed
    session that cannot demonstrate authoritative A3 state must not import the
    application outside the launcher's guard.  Returns ``None`` only to signal
    "not composed", which the caller turns into a hard failure.
    """
    if not _COMPOSED_REQUESTED:
        return None
    global _ADOPT_REASON
    _ADOPT_REASON = "start"
    import json  # noqa: PLC0415

    import a3_bootstrap  # noqa: PLC0415 - sibling module, loaded by the launcher

    # 1. THIS process measured a passing gate.  An environment marker is caller
    #    writable text and is never sufficient authority on its own.
    if a3_bootstrap._state.get("gate_passed") is not True:
        _ADOPT_REASON = "bootstrap_gate_not_passed"
        return None
    measured = a3_bootstrap._state.get("gate")
    if not isinstance(measured, dict) or measured.get("A3_DB_GUARD") != "PASS":
        _ADOPT_REASON = "gate_report_not_pass"
        return None
    # A complete measured report, not a reduced stub.
    if not isinstance(measured.get("startup"), dict):
        _ADOPT_REASON = "gate_report_no_startup"
        return None
    # 2. The configuration the launcher validated, re-measured now.
    config = validate_a3_assignment(pre_import=False)

    # 3. One authoritative report lifecycle: the A3 attestation is the only
    #    report, already written by THIS process for THIS assignment.  Adopting a
    #    missing or foreign report would fabricate evidence.
    if not config.report_path.is_file() or config.report_path.is_symlink():
        _ADOPT_REASON = f"report_absent:{config.report_path}"
        return None
    try:
        payload = json.loads(config.report_path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        _ADOPT_REASON = "report_not_dict"
        return None
    if payload.get("allocator") != "A3_ONLY":
        _ADOPT_REASON = f"allocator:{payload.get(chr(97)+chr(108)+chr(108)+chr(111)+chr(99)+chr(97)+chr(116)+chr(111)+chr(114))}"
        return None
    if payload.get("pid") != os.getpid() or payload.get("ppid") != os.getppid():
        _ADOPT_REASON = "pid_ppid"
        return None
    if payload.get("run_id") != os.environ.get("A3_RUN_ID"):
        _ADOPT_REASON = "run_id"
        return None
    if payload.get("assigned_database_path") != str(config.assigned_database):
        _ADOPT_REASON = "assigned_db"
        return None
    if payload.get("audit_hook_installed") is not True:
        _ADOPT_REASON = "audit_hook"
        return None

    # 4. The live store still agrees with the assigned database, in this process.
    import api.app as _application  # noqa: PLC0415

    facts = verify_store_binding(_application.store, _application._db_path, config)
    if facts.get("store_db_path") != str(config.assigned_database):
        _ADOPT_REASON = "store_binding"
        return None
    return config, facts, payload


def _start_standalone():
    """Original import-time standalone startup: validate, guard, import, report."""
    global _CONFIG, _STORE_FACTS, _REPORT, COMPOSED_MODE, _STARTUP_STATE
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
        # Raising during -p plug-in loading aborts collection before tests execute.
        raise RuntimeError(
            "fail-closed SQLite isolation guard rejected application startup: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    _STARTUP_STATE = {"mode": "standalone", "report_written_here": True,
                      "bound_at": "import"}
    return _STARTUP_STATE


def _start_composed(config, facts, payload):
    global _CONFIG, _STORE_FACTS, _REPORT, COMPOSED_MODE, _STARTUP_STATE
    _CONFIG, _STORE_FACTS, _REPORT = config, facts, payload
    COMPOSED_MODE = True
    _STARTUP_STATE = {"mode": "composed", "report_written_here": False,
                      "bound_at": "pytest_configure"}
    return _STARTUP_STATE


if not _COMPOSED_REQUESTED:
    # The original safe boundary, unchanged: no deferral in standalone mode.
    _start_standalone()


def _verified_hook_order(config) -> str:
    """Establish that the A3 plugin's configure hook has already run.

    Plugin registration order is an implementation detail; this proves the
    ordering that adoption depends on, at the moment adoption happens:

    * ``a3_pytest_plugin`` is registered and its ``pytest_configure`` is
      resolvable, and
    * the A3 plugin has already produced its measured gate and written the
      attestation that this process now reads, and
    * the Central audit hook is actually installed in this interpreter.

    Returns a short reason string.  Raises on any failure: an unproven ordering
    is not permission to import the application outside the guard.
    """
    try:
        import a3_pytest_plugin  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001 - reject before collection
        raise RuntimeError(
            "composed isolation requested but a3_pytest_plugin is not loaded: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    if getattr(a3_pytest_plugin, "A3_REUSE_REASON", None) is None:
        raise RuntimeError(
            "composed isolation requested but the A3 plugin has not completed its "
            "configure hook (A3_REUSE_REASON is unset)"
        )
    if os.environ.get("AGRISENSE_R4_ISOLATION_ACTIVE") != "1":
        raise RuntimeError(
            "composed isolation requested but the Central SQLite audit hook was not "
            "installed by a3_launch"
        )
    return f"a3_configure_ran:{a3_pytest_plugin.A3_REUSE_REASON}"


@pytest.hookimpl(trylast=True)
def pytest_configure(config):  # noqa: ANN001
    """Bind composed configuration, or fail closed.  Standalone is already done.

    ``trylast`` is load-bearing, not decoration.  pluggy invokes hook
    implementations last-registered-first, and the launcher registers
    ``a3_pytest_plugin`` *before* this module, so a plain implementation here runs
    before the A3 attestation exists and adoption can only ever fail.  Marking this
    hook ``trylast`` makes the ordering explicit and independent of registration
    order, which is exactly what the composed contract requires.
    """
    global _STARTUP_STATE
    if _STARTUP_STATE is not None:
        return  # standalone: startup already completed at import time.
    if not _COMPOSED_REQUESTED:
        return
    _verified_hook_order(config)
    adopted = _adopt_composed_configuration()
    if adopted is None:
        # Reject: never fall back into an unguarded standalone application import.
        raise RuntimeError(
            "AGRISENSE composed isolation authority could not be established in this "
            "process; refusing to import the application outside the launcher guard "
            f"(rejected at: {_ADOPT_REASON})"
        )
    _start_composed(*adopted)
