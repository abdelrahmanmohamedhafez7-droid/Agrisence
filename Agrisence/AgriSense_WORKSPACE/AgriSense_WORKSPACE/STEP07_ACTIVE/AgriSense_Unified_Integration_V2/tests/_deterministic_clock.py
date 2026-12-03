"""Test-only deterministic clock shared by the accounting proof modules.

WHY THIS EXISTS
---------------
The canonical accounting proofs used ``datetime.now(timezone.utc)`` to both
*create* their fixtures and to drive the production decision path, which reads
its own ``datetime.now(timezone.utc)``.  Two independently sampled wall clocks
are only equal by luck, and a run that straddles a trusted local midnight can
move a confirmation into the next day, changing daily usage and therefore the
recommended dose.  The proofs would then pass or fail depending on when they ran.

WHAT THIS DOES
--------------
It pins ONE instant and makes every consumer of "now" agree with it:

* the fixture instant used by the tests, and
* the production clock in ``api.unified_workflow`` and
  ``services.pump_simulation`` — patched through ``monkeypatch`` so it is
  restored automatically at teardown.

It never touches the system clock, never changes a freshness threshold, and
never modifies production source on disk.

SCOPE DISCIPLINE
----------------
The instant is 12:00 UTC on a fixed date, i.e. exactly mid-day in UTC and far
from midnight in ``Africa/Cairo`` (UTC+2) as well.  Modules that deliberately
test midnight behaviour keep their own explicit boundary instants and must NOT
use this fixture: their meaning depends on crossing a real day boundary.
"""
from __future__ import annotations

import datetime as _dt

# 2026-06-02 12:00 UTC.  Mid-day in UTC; 14:00 in Africa/Cairo (UTC+2).
# Both are as far from a local midnight as the hour allows, and the fixture
# dates in the suite are already anchored to this day.
FIXTURE_NOW_UTC = _dt.datetime(2026, 6, 2, 12, 0, 0, tzinfo=_dt.timezone.utc)

_MINUTES_FROM_MIDNIGHT = min(
    (FIXTURE_NOW_UTC.hour * 60 + FIXTURE_NOW_UTC.minute),
    24 * 60 - (FIXTURE_NOW_UTC.hour * 60 + FIXTURE_NOW_UTC.minute),
)
assert _MINUTES_FROM_MIDNIGHT >= 60, 'fixture instant is too close to a local midnight'


class PinnedDatetime(_dt.datetime):
    """``datetime`` whose ``now``/``utcnow`` always return the pinned instant."""

    @classmethod
    def now(cls, tz=None):  # noqa: D102
        if tz is None:
            return FIXTURE_NOW_UTC.replace(tzinfo=None)
        return FIXTURE_NOW_UTC.astimezone(tz)

    @classmethod
    def utcnow(cls):  # noqa: D102
        return FIXTURE_NOW_UTC.replace(tzinfo=None)

    @classmethod
    def today(cls):  # noqa: D102
        return cls.now()


def install(monkeypatch) -> _dt.datetime:
    """Bind the production decision clocks to the fixture instant.

    Returns the pinned instant so a caller can use exactly the value the
    production path will see.
    """
    import api.unified_workflow as unified_workflow
    import services.pump_simulation as pump_simulation

    monkeypatch.setattr(unified_workflow, 'datetime', PinnedDatetime, raising=True)
    monkeypatch.setattr(pump_simulation, 'datetime', PinnedDatetime, raising=True)
    return FIXTURE_NOW_UTC
