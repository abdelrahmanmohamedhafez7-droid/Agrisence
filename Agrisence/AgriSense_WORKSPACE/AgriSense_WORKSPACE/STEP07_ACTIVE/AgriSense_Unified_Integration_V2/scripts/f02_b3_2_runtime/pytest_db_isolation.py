"""Pytest startup plug-in enforcing real application SQLite isolation.

The environment is checked at module import before ``api.app`` is imported.
The SQLite audit guard is installed next so an ignored/ineffective database
setting is blocked before any unexpected file-backed connection can open.
"""
from __future__ import annotations

from database_isolation import (
    install_sqlite_open_guard,
    validate_environment,
    verify_store_binding,
    write_isolation_report,
)

_CONFIG = validate_environment()
install_sqlite_open_guard(_CONFIG)

try:
    import api.app as _application
    _STORE_FACTS = verify_store_binding(_application.store, _application._db_path, _CONFIG)
    _REPORT = write_isolation_report(_CONFIG, _STORE_FACTS)
except Exception as exc:
    # Raising during -p plug-in loading aborts collection before tests execute.
    raise RuntimeError(
        "fail-closed SQLite isolation guard rejected application startup: "
        f"{type(exc).__name__}: {exc}"
    ) from exc
