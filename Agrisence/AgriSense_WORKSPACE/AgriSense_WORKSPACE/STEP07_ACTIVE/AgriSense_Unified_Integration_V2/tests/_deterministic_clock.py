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


class _PinnedClockMeta(type):
    """Make the pinned clock a drop-in for ``datetime`` in isinstance checks.

    Consumers do ``isinstance(value, datetime)``.  A plain subclass would reject
    ordinary ``datetime`` values (a base instance is not an instance of its
    subclass), so the metaclass widens the check to accept real datetimes.  No
    consumer uses ``type(x) is datetime``, and nothing else about the type changes.
    """

    def __instancecheck__(cls, instance):  # noqa: N805
        return isinstance(instance, _dt.datetime)

    def __subclasscheck__(cls, subclass):  # noqa: N805
        return issubclass(subclass, _dt.datetime)


class _PinnedClock(_dt.datetime, metaclass=_PinnedClockMeta):
    """Subclass whose only difference is that it never reads the wall clock."""

    @classmethod
    def now(cls, tz=None):
        if tz is None:
            return FIXTURE_NOW_UTC.replace(tzinfo=None)
        return FIXTURE_NOW_UTC.astimezone(tz)

    @classmethod
    def utcnow(cls):
        return FIXTURE_NOW_UTC.replace(tzinfo=None)

    @classmethod
    def today(cls):
        return cls.now()


def install(monkeypatch) -> _dt.datetime:
    """Pin the production decision clocks to the fixture instant.

    Both consumers do ``from datetime import datetime`` and both reuse that same
    local name in ``isinstance(value, datetime)`` checks, so the name must stay
    usable as a type.  Rebinding it to a subclass that rejects real datetimes
    would break those checks and mask the very behaviour under test, which is why
    the subclass carries ``_PinnedClockMeta``.

    Only two module-level names are rebound, both through ``monkeypatch`` so the
    restoration happens even when a test fails.  Production source is not edited
    and the system clock is never touched.
    """
    import api.unified_workflow as unified_workflow
    import services.pump_simulation as pump_simulation

    monkeypatch.setattr(unified_workflow, 'datetime', _PinnedClock, raising=True)
    monkeypatch.setattr(pump_simulation, 'datetime', _PinnedClock, raising=True)

    # The pin is really in effect...
    assert unified_workflow.datetime.now(_dt.timezone.utc) == FIXTURE_NOW_UTC
    assert pump_simulation.datetime.now(_dt.timezone.utc) == FIXTURE_NOW_UTC
    # ...and a genuine datetime still satisfies the consumers' isinstance checks
    # in both directions.
    assert isinstance(FIXTURE_NOW_UTC, pump_simulation.datetime)
    assert isinstance(_PinnedClock.now(_dt.timezone.utc), _dt.datetime)
    assert issubclass(_PinnedClock, _dt.datetime)
    return FIXTURE_NOW_UTC
