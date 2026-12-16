"""The durable trusted-time boundary for F03.

Why this module exists
----------------------
CP03 validated the *shape* of instants and made terminal states non-resurrecting, which
refused ``2026-02-31`` and stopped EXPIRED commands from coming back. Neither of those is a
clock. Every entry point still accepted the ``now_utc`` the caller supplied and compared it
against stored expiries, so a caller that simply handed in an earlier instant moved the
whole system back in time. The command was still ``AUTHORIZED``, its expiry had not passed
*according to the supplied instant*, and it could be dispatched.

An expiry comparison against a caller-supplied clock is not an expiry rule. It is a
comparison against whatever the caller felt like saying.

What this module does
---------------------
It keeps a single durable high-water instant in ``f03_ledger_meta`` and admits a supplied
instant only if it is **not earlier** than that high-water; admitting an instant moves the
high-water forward. Together those two rules make the clock monotone for the life of the
ledger and make the record of it survive process death, which is the only reason the
boundary is worth anything: an in-memory high-water is forgotten by exactly the restart that
would otherwise let a regressed clock back in.

The instant is still *supplied*. F03 does not read the system clock, and that is deliberate:

* the tests and the connected simulation run on synthetic time, and inventing a
  production wall-clock read here would make every control depend on the host;
* the property that actually matters is not "where did the instant come from" but "can the
  ledger be talked into going backwards". A durable, monotone high-water answers that
  question regardless of who supplies the number.

The seam is therefore explicit and narrow. A caller that supplies an instant is making a
claim about the time; this module decides whether the ledger may accept that claim.

What it deliberately does not do
--------------------------------
There is no tolerance window. It is tempting to allow "small" regressions because real
clocks jitter, but any epsilon is an invented operational threshold and, more importantly, a
backwards step of any size is the thing being refused. Equal is allowed -- two operations in
the same second are ordinary -- and earlier is refused. Catch-up is not a special case: a
later instant is simply admitted and moves the high-water on, so a clock that fell behind
and then recovered behaves like any other forward step.

Single writer
-------------
``admit`` writes, so it runs inside the caller's transaction and never opens one of its own.
That keeps the high-water update atomic with the state transition it accompanies: a command
cannot be dispatched while the clock moves forward in a transaction that later rolls back.
"""

from __future__ import annotations

import sqlite3

from iot.f03_contracts import F03ClockError, compare_instants, require_utc_instant

#: Column holding the high-water. Kept as a constant so the mutation register can
#: name the single place the value is read and written.
HIGH_WATER_COLUMN = 'trusted_high_water_utc'


def high_water(conn: sqlite3.Connection) -> str | None:
    """The durable high-water instant, or ``None`` before any instant was admitted.

    Read-only: this is safe to call from inside or outside a transaction.
    """
    row = conn.execute(
        f'SELECT {HIGH_WATER_COLUMN} FROM f03_ledger_meta '
        "WHERE component='f03_command_ledger'").fetchone()
    if row is None:
        return None
    return row[0]


def admit(conn: sqlite3.Connection, now_utc: str, *, operation: str) -> str:
    """Admit ``now_utc`` and move the durable high-water to it. Returns the instant.

    ``operation`` only names the caller in the refusal, so an operator can see which
    boundary refused rather than being told that "something" did.

    Refuses when the supplied instant is earlier than the high-water. Accepted when it is
    equal (ordinary same-second activity) or later (advance, including catch-up).
    """
    if not isinstance(now_utc, str):
        raise F03ClockError(f'{operation}: a UTC instant is required')

    # Validity before comparison. A malformed instant must not be allowed to reach the
    # comparison, where its lexical ordering would silently decide the outcome.
    require_utc_instant(now_utc, name='now_utc')

    rows = conn.execute(
        f'SELECT {HIGH_WATER_COLUMN} FROM f03_ledger_meta '
        "WHERE component='f03_command_ledger'").fetchall()
    if len(rows) != 1:
        raise F03ClockError(
            f'{operation}: expected exactly 1 f03_ledger_meta row for '
            f"'f03_command_ledger', found {len(rows)}")
    current = rows[0][0]
    if current is not None:
        if not isinstance(current, str):
            raise F03ClockError(
                f'{operation}: invalid durable trusted-time high-water {current!r}')
        require_utc_instant(current, name='trusted_high_water_utc')
        if compare_instants(now_utc, current) < 0:
            raise F03ClockError(
                f'{operation}: supplied instant {now_utc!r} is earlier than the durable '
                f'trusted-time high-water {current!r}; the ledger will not move backwards')

    cur = conn.execute(
        f'UPDATE f03_ledger_meta SET {HIGH_WATER_COLUMN}=? '
        "WHERE component='f03_command_ledger' "
        f'AND {HIGH_WATER_COLUMN} IS ?',
        (now_utc, current))
    if cur.rowcount != 1:
        raise F03ClockError(
            f'{operation}: failed to persist durable trusted-time high-water '
            f'(expected {current!r}, rowcount={cur.rowcount})')

    after = conn.execute(
        f'SELECT {HIGH_WATER_COLUMN} FROM f03_ledger_meta '
        "WHERE component='f03_command_ledger'").fetchall()
    if len(after) != 1 or after[0][0] != now_utc:
        raise F03ClockError(
            f'{operation}: durable trusted-time high-water post-state mismatch '
            f'({after!r} != {now_utc!r})')
    return now_utc


def admit_outside_transaction(conn: sqlite3.Connection, now_utc: str, *,
                              operation: str) -> str:
    """``admit`` for entry points that do not own a transaction.

    Only for boundaries whose first durable act is the admission itself (for example
    submission, which has no prior state to move atomically with). Boundaries that
    accompany a transition use :func:`admit` inside their own transaction.
    """
    from iot.f03_ledger import transaction

    with transaction(conn):
        return admit(conn, now_utc, operation=operation)
