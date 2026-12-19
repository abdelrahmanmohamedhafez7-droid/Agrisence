"""The protected-effect ordering boundary: G01's own writer exclusion, held across a commit.

A G03 transaction on ``g03.sqlite3`` excludes writers to ``g03.sqlite3``. It says nothing about
the *separate* G01 authority store, so the G03 CP01 boundary had an interval it could not close:
authority was read, the read authorized the capture, and a revocation could commit in another
process before the receipt (or the inference result) committed. A second unprotected read cannot
close that interval -- it merely moves the boundary.

G03 does not invent a mechanism for this. The accepted G01 mechanism is
``device_authority.binding_ordering_guard``: it takes the allocation's shared admission (a
cross-process POSIX lock held for the whole connection lifetime) and then ``BEGIN IMMEDIATE`` on
the G01 authority database -- exactly the lock every G01 mutation must take. While it is held, no
G01 write can commit in *any* process, so a revocation either committed before the guard (and the
revalidation performed inside it observes it) or cannot commit inside it. This module wraps that
guard so G03 can hold it, record how long it took to acquire, and report the interval honestly.

A guard that cannot be acquired is a refusal, never a bypass: the caller may not create a
protected effect on the strength of a read whose exclusion it does not hold.
"""
from __future__ import annotations

import contextlib
import os
import sqlite3
import time
from dataclasses import dataclass, field

from services.g03.constants import GUARD_NOT_ACQUIRED
from services.g03.errors import G03Refused

#: The operation id G03 uses for the ordering guard's own managed open.
GUARD_OPERATION_ID = "g03-authority-ordering-guard"


@dataclass
class ExclusionRecord:
    """What actually happened while the exclusion was held -- observed, not asserted."""

    database: str
    timeout_s: float
    caller: str
    wait_seconds: float = 0.0
    acquired: bool = False
    released: bool = False
    revalidations: int = 0
    effects_committed: int = 0
    events: list = field(default_factory=list)

    def note(self, event: str) -> None:
        self.events.append(event)

    def describe(self) -> dict:
        return {"database_basename": os.path.basename(self.database),
                "caller": self.caller, "timeout_s": self.timeout_s,
                "wait_seconds": round(self.wait_seconds, 4), "acquired": self.acquired,
                "released": self.released, "revalidations": self.revalidations,
                "effects_committed": self.effects_committed,
                "mechanism": "g01 binding_ordering_guard (allocation admission + BEGIN IMMEDIATE)",
                "events": list(self.events)}


@contextlib.contextmanager
def authority_exclusion(*, db_path: str | None = None, timeout_s: float = 5.0,
                        opener=None, caller: str = "g03-protected-effect"):
    """Hold the G01 authority store's writer exclusion for the duration of a protected commit."""
    from services.g01.device_authority import binding_ordering_guard

    path = _resolve_authority_path(db_path)
    record = ExclusionRecord(database=path, timeout_s=float(timeout_s), caller=caller)
    started = time.monotonic()
    try:
        with binding_ordering_guard(timeout_s=float(timeout_s), db_path=path, opener=opener) \
                as connection:
            record.wait_seconds = time.monotonic() - started
            record.acquired = True
            # the accepted revalidation entry point reads rows by name on this connection
            connection.row_factory = sqlite3.Row
            record.note("acquired")
            try:
                yield record, connection
            finally:
                record.note("released")
    except G03Refused:
        raise
    except Exception as exc:  # noqa: BLE001 - the G01 refusal is translated, not swallowed
        if record.acquired:
            raise
        name = type(exc).__name__
        if name in ("DeviceAuthorityRefused", "G01PolicyError", "PolicyRefusal"):
            raise G03Refused(
                GUARD_NOT_ACQUIRED,
                f"the G01 authority store could not be excluded for {caller!r}: {exc}") from exc
        raise
    finally:
        record.released = record.acquired


def _resolve_authority_path(db_path: str | None) -> str:
    if db_path:
        return os.path.abspath(str(db_path))
    from services.g01.api_scope import authority as g01_authority

    resolved = getattr(g01_authority(), "db_path", None)
    if not resolved:
        raise G03Refused(GUARD_NOT_ACQUIRED,
                         "no G01 authority store is composed, so no writer exclusion exists "
                         "to hold")
    return os.path.abspath(str(resolved))


__all__ = ["GUARD_OPERATION_ID", "ExclusionRecord", "authority_exclusion"]
