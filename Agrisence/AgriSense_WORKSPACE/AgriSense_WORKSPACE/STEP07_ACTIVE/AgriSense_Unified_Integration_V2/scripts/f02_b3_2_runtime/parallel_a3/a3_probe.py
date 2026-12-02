"""Minimal guarded child used by the A3 control suite.

Runs the real gate, imports the real application for attestation and exits 0, so a
control can distinguish "the boundary held and the run was fine" from "the boundary
rejected the configuration".  It deliberately does no work of its own: any side
effect observed after a probe run therefore came from injected startup code, not
from this driver.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import a3_bootstrap  # noqa: E402

if __name__ == '__main__':
    raise SystemExit(a3_bootstrap.guarded_main(lambda report: 0, extra={'driver': 'a3_probe'}))
