"""Release native XGBoost handles before interpreter module teardown."""
from __future__ import annotations

import atexit
import weakref

_TRACKED_BOOSTERS = weakref.WeakSet()


def track_booster(booster):
    _TRACKED_BOOSTERS.add(booster)
    return booster


def _release_boosters():
    # XGBoost's Booster.__del__ references its C-library module global. Releasing
    # handles in atexit avoids destructor calls after that global is torn down.
    for booster in list(_TRACKED_BOOSTERS):
        try:
            if getattr(booster, "handle", None) is not None:
                booster.__del__()
        except Exception:
            # Shutdown must not mask the application's real exit status.
            pass


atexit.register(_release_boosters)
