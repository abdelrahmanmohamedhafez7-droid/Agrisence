"""G05 campaign tests.

The campaign modules are the only thing under test: every one of them drives the *accepted*
implementations (registries, lifecycle, graph, sensor authority, API, opener) from a private
allocation. These tests assert the shape and the negative controls, never that the campaign should
claim more than it recorded.
"""
from __future__ import annotations

import sys
from pathlib import Path

LANE_ROOT = Path(__file__).resolve().parents[2]
if str(LANE_ROOT) not in sys.path:
    sys.path.insert(0, str(LANE_ROOT))
