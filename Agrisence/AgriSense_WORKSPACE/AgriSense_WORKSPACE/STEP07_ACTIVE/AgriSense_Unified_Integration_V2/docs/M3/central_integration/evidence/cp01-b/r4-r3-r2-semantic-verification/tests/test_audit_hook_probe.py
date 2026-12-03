"""F04 probe: prove the audit hook is really installed inside the composed child.

This runs under the real A3 launcher, so the environment is the genuine composed one
rather than a hand-rebuilt imitation.  It asserts behaviour, not an environment marker:

  * a connection to the assigned database is allowed and reports the assigned path;
  * an in-memory database is allowed;
  * a connection to a path outside the private isolation root is refused;
  * a connection to a path inside the private TMPDIR is allowed (that is the
    sanctioned scratch area, and it is where pytest's own tmp_path lives).

The hook is the one installed by `database_isolation.install_a3_sqlite_guard()` before
pytest imports, so a passing assertion here cannot be satisfied by an environment
variable alone.
"""
from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import tempfile

import pytest

from database_isolation import DatabaseIsolationError


def test_audit_hook_is_active_and_blocks_outside_root():
    assigned = Path(os.environ["AGRISENSE_DB_PATH"]).resolve(strict=True)
    isolation_root = Path(os.environ["AGRISENSE_ISOLATION_ROOT"]).resolve(strict=True)
    tmpdir = Path(os.environ["TMPDIR"]).resolve(strict=True)

    # The active hook must be the A3-installed one, announced by the helper itself.
    assert os.environ.get("AGRISENSE_R4_ISOLATION_ACTIVE") == "1"
    assert isolation_root.is_dir() and tmpdir.is_dir()
    assert tmpdir.is_relative_to(isolation_root)
    assert assigned.is_relative_to(isolation_root)

    # 1. Assigned database opens.
    with sqlite3.connect(str(assigned)) as conn:
        assert conn.execute("PRAGMA database_list").fetchone()[2] == str(assigned)

    # 2. In-memory opens.
    sqlite3.connect(":memory:").close()

    # 3. A path inside the sanctioned TMPDIR opens.
    inside = Path(tempfile.mkdtemp(dir=str(tmpdir))) / "scratch.sqlite3"
    conn = sqlite3.connect(str(inside))
    conn.close()

    # 4. A path outside the private isolation root is refused by the hook.
    outside = Path("/tmp") / f"r4f-outside-probe-{os.getpid()}.sqlite3"
    assert not outside.exists()
    with pytest.raises(DatabaseIsolationError, match="blocked SQLite connection"):
        sqlite3.connect(str(outside))
    # The refusal must not have created the file.
    assert not outside.exists()
