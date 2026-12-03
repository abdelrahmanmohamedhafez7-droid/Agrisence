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


def install(monkeypatch) -> _dt.datetime:
    """Pin the production decision clocks to the fixture instant.

    Two consumers read the clock: ``api.unified_workflow`` and
    ``services.pump_simulation``.  Both do ``from datetime import datetime`` and
    both also use that same name in ``isinstance(value, datetime)`` checks, so
    rebinding it to a subclass would make every legitimate timestamp look foreign
    and break the paths under test.

    The ``datetime`` C type does not accept attribute assignment, so the clock is
    pinned the only safe way available: each consumer module gets a thin subclass
    that is *only* used to answer ``now()``/``utcnow()``, while the timestamps it
    returns are constructed by the real class.  ``isinstance`` in a consumer then
    sees its own local subclass, and every timestamp it is given is a real
    ``datetime`` (the subclass is a subclass of it), so both directions hold.

    Restoration is delegated to ``monkeypatch`` and therefore happens even on
    failure.
    """
    import api.unified_workflow as unified_workflow
    import services.pump_simulation as pump_simulation

    class _PinnedClock(_dt.datetime):
        """Subclass whose only difference is that it never reads the wall clock."""

        @classmethod
        def now(cls, tz=None):
            return _dt.datetime.fromtimestamp(FIXTURE_NOW_UTC.timestamp(), tz or _dt.timezone.utc)

        @classmethod
        def utcnow(cls):
            return _dt.datetime.fromtimestamp(FIXTURE_NOW_UTC.timestamp(), _dt.timezone.utc).replace(tzinfo=None)

        @classmethod
        def today(cls):
            return cls.now()

    monkeypatch.setattr(unified_workflow, 'datetime', _PinnedClock, raising=True)
    monkeypatch.setattr(pump_simulation, 'datetime', _PinnedClock, raising=True)

    # The pinned clock must actually be in effect for both consumers.
    assert unified_workflow.datetime.now(_dt.timezone.utc) == FIXTURE_NOW_UTC
    assert pump_simulation.datetime.now(_dt.timezone.utc) == FIXTURE_NOW_UTC
    # ...and every value it produces must still be a genuine datetime for the
    # strict isinstance checks in _parse_time.
    assert isinstance(FIXTURE_NOW_UTC, pump_simulation.datetime)
    return FIXTURE_NOW_UTC
