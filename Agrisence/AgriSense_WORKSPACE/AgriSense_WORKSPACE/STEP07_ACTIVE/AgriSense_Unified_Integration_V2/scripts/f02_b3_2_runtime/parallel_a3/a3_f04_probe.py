"""Probe used by the F04 controls: exercise ``a3_run.ensure_tmpdir`` on a path.

Kept separate so the control can assert the *real* validator's behaviour (including
that it never repairs an unsafe destination) without the control process having to
import the wrapper itself.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import a3_run  # noqa: E402

if __name__ == '__main__':
    info = a3_run.ensure_tmpdir(Path(sys.argv[1]))
    print(json.dumps({'A3_F04_PROBE': 'OK', **info}, sort_keys=True, default=str), flush=True)
    raise SystemExit(0)
