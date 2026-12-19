"""G05 campaign tests.

The campaign modules are the only thing under test: every one of them drives the *accepted*
implementations (registries, lifecycle, graph, sensor authority, API, opener) from a private
allocation. These tests assert the shape and the negative controls, never that the campaign should
claim more than it recorded.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

LANE_ROOT = Path(__file__).resolve().parents[2]
if str(LANE_ROOT) not in sys.path:
    sys.path.insert(0, str(LANE_ROOT))


@pytest.fixture(scope="session", autouse=True)
def _offline_campaign_capability():
    """GC-G06-S01 CP01: registry mutations now demand operational authority.

    The campaign is an offline allocation harness, so it enables the *explicitly isolated* offline
    capability for the duration of the run. Nothing about the operational path is relaxed: without
    this switch the accepted registries refuse every unauthenticated mutation.
    """
    previous = os.environ.get("AGRISENSE_OFFLINE_MAINTENANCE")
    os.environ["AGRISENSE_OFFLINE_MAINTENANCE"] = "1"
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("AGRISENSE_OFFLINE_MAINTENANCE", None)
        else:
            os.environ["AGRISENSE_OFFLINE_MAINTENANCE"] = previous
