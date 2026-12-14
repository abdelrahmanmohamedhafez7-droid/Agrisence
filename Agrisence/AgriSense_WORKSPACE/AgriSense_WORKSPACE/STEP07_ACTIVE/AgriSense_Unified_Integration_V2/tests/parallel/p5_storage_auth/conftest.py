"""P5 G01 CP01 test-local path setup.

This conftest exists only for the P5 CP01 harness tests. The repository's shared
``tests/conftest.py`` (F04 broker controls) still applies to this directory; it
exports no autouse behaviour for non-F04 modules, so these synthetic tests are
unaffected by it. Nothing here changes shared test configuration.
"""
from __future__ import annotations

from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[3]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
