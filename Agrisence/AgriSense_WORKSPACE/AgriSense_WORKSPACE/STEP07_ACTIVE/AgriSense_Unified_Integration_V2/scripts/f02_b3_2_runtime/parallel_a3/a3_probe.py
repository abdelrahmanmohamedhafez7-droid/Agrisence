"""Minimal guarded child used by the A3 control suite.

Runs the real gate, then a real workload write into the assigned database, and exits
0. A control can therefore distinguish "the boundary held and the run was fine" from
"the boundary rejected the configuration".

Any side effect observed *outside* the assigned database after a probe run came from
injected startup code, not from this driver: this driver touches only the assignment
it was handed.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import a3_bootstrap  # noqa: E402


def _work() -> int:
    """The legitimate workload: initialize the assigned database."""
    db = os.environ['AGRISENSE_DB_PATH']
    conn = sqlite3.connect(db)
    try:
        conn.execute('CREATE TABLE IF NOT EXISTS probe (x INTEGER)')
        conn.execute('INSERT INTO probe VALUES (1)')
        conn.commit()
    finally:
        conn.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(a3_bootstrap.guarded_main(lambda report: _work(),
                                              extra={'driver': 'a3_probe'}))
