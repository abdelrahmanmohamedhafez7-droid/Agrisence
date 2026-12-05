"""F03 transactional outbox: claim exclusion, dispatch states and uncertain sends.

The outbox exists so that "we intend to send this" is a durable fact separate from "it
left". Those are different, and collapsing them is how a system duplicates a physical
effect: if ``SENT`` meant "delivered", a crash after send would look like not-sent and
the retry would run the pump twice.

The three claim properties this module is built to guarantee:

  **Exclusive claim.** Two workers must not both claim the same attempt. The claim is a
  conditional ``UPDATE ... WHERE state='PENDING'`` and the winner is decided by
  ``rowcount``, not by a read-then-write. A read-then-write would be correct single
  threaded and wrong exactly when it matters.

  **Visible attempts.** Every claim, dispatch, refusal and abandonment appends to
  ``f03_dispatch_attempt``. The attempt counter is durable, so "were we at attempt 1 or
  2 when the process died" is answerable by reading, not by inferring from logs.

  **Uncertainty retained.** ``SENT`` is set only after the adapter returns. A crash
  between the adapter call and the state write leaves ``CLAIMED``, which the reconciler
  reports as possibly-sent rather than resending. CP02 never claims exactly-once; it
  claims that a duplicate is *detectable* and that re-dispatch requires an explicit,
  recorded decision.

The adapter is deterministic and isolated: it has no network, GPIO, relay, pump or
servo path, and cannot acquire one by import -- the only dispatch target it accepts is
an in-process simulation sink.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from iot.f03_contracts import (
    F03StateError, compare_instants, require_utc_instant,
)
from iot.f03_ledger import CommandRecord, get_command, transaction


# --------------------------------------------------------------------------- #
# Adapter boundary
# --------------------------------------------------------------------------- #

class SimulationDispatchAdapter:
    """Deterministic in-process dispatch sink. The ONLY authorised adapter in CP02.

    It records what it was handed and returns; it does not reach hardware. The class
    deliberately has no seam for a "real" transport: adding one would turn an isolated
    simulation package into a device-dispatch path, which is not authorised.

    ``fail_next`` and ``crash_after_send`` are fault injectors for the restart controls.
    ``crash_after_send`` is the interesting one: it simulates the process dying between
    the adapter returning and the ``SENT`` write, which is the exact window where a
    naive design duplicates an irreversible effect.
    """

    def __init__(self):
        self.sent: list[dict] = []
        self.attempts: int = 0
        self.fail_next: int = 0
        self._crash_after_send: bool = False

    def arm_crash_after_send(self) -> None:
        self._crash_after_send = True

    def send(self, *, command: CommandRecord, attempt_no: int, now_utc: str) -> None:
        self.attempts += 1
        if self.fail_next > 0:
            self.fail_next -= 1
            raise DispatchFailure('transport refused the command (injected)')
        self.sent.append({
            'command_id': command.command_id,
            'command_sha256': command.command_sha256,
            'attempt_no': attempt_no,
            'at': now_utc,
        })
        if self._crash_after_send:
            self._crash_after_send = False
            raise DispatchInterrupted(
                'process interrupted after the adapter accepted the command')


class DispatchFailure(RuntimeError):
    """The adapter refused or failed. The command is NOT sent."""


class DispatchInterrupted(BaseException):
    """The process died after the adapter accepted the command.

    Derives from ``BaseException`` on purpose: a ``except Exception`` handler must not
    be able to swallow a simulated crash and let the caller continue as if the send had
    not happened. That is precisely the mistake this control exists to catch.
    """


# --------------------------------------------------------------------------- #
# Claiming
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Claim:
    command: CommandRecord
    attempt_no: int
    owner_token: str


class ClaimRefused(F03StateError):
    """No claimable attempt, or the attempt was already claimed."""


def _next_attempt_no(conn: sqlite3.Connection, command_id: str) -> int:
    row = conn.execute(
        'SELECT COALESCE(MAX(attempt_no), 0) FROM f03_command_outbox '
        'WHERE command_id=?', (command_id,)).fetchone()
    return int(row[0]) + 1


def claim_next(conn: sqlite3.Connection, *, owner_token: str, now_utc: str
               ) -> Claim | None:
    """Claim the oldest PENDING attempt, or return None.

    The claim is a single conditional UPDATE inside an IMMEDIATE transaction. ``BEGIN
    IMMEDIATE`` takes the write lock before the read, so two concurrent claimers
    serialise and the loser's ``rowcount`` is 0 -- it observes "someone else got it"
    rather than claiming the same row twice.
    """
    require_utc_instant(now_utc, name='now_utc')
    if not owner_token:
        raise ValueError('owner_token is required')
    with transaction(conn):
        row = conn.execute(
            "SELECT command_id, attempt_no FROM f03_command_outbox "
            "WHERE state='PENDING' ORDER BY command_id, attempt_no LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        command_id, attempt_no = row[0], int(row[1])
        cur = conn.execute(
            "UPDATE f03_command_outbox SET state='CLAIMED', claimed_at_utc=?, "
            "owner_token=? WHERE command_id=? AND attempt_no=? AND state='PENDING'",
            (now_utc, owner_token, command_id, attempt_no))
        if cur.rowcount != 1:
            # Lost the race between the SELECT and the UPDATE.
            return None
        command = get_command(conn, command_id)
        if command is None:
            raise F03StateError(
                f'outbox references a missing command: {command_id!r}')
        return Claim(command=command, attempt_no=attempt_no, owner_token=owner_token)


def claim_specific(conn: sqlite3.Connection, command_id: str, attempt_no: int, *,
                   owner_token: str, now_utc: str) -> Claim:
    """Claim one identified attempt. Used by the restart controls."""
    require_utc_instant(now_utc, name='now_utc')
    with transaction(conn):
        cur = conn.execute(
            "UPDATE f03_command_outbox SET state='CLAIMED', claimed_at_utc=?, "
            "owner_token=? WHERE command_id=? AND attempt_no=? AND state='PENDING'",
            (now_utc, owner_token, command_id, attempt_no))
        if cur.rowcount != 1:
            raise ClaimRefused(
                f'attempt {attempt_no} of {command_id!r} is not claimable')
        command = get_command(conn, command_id)
        assert command is not None
        return Claim(command=command, attempt_no=attempt_no, owner_token=owner_token)


# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class DispatchOutcome:
    """What actually happened, in the outbox's own vocabulary.

    ``dispatched``   handed to the adapter and recorded as SENT
    ``refused``      not sent, and why (expired, superseded, authority withdrawn)
    ``failed``       the adapter refused; the attempt is abandoned, command untouched
    ``uncertain``    the adapter accepted but the state write did not happen
    """
    command_id: str
    attempt_no: int
    outcome: str
    reason: str
    sent_at_utc: str | None = None


def dispatch(conn: sqlite3.Connection, claim: Claim, adapter, *, now_utc: str
             ) -> DispatchOutcome:
    """Send one claimed attempt, applying expiry and disposition gates first.

    The expiry gate runs *here*, at dispatch, against the server clock -- not at
    submission and not by the device. A command that expired while it sat in the
    outbox must never leave: the world it was authorized for no longer exists.
    """
    require_utc_instant(now_utc, name='now_utc')
    command = claim.command

    # Re-read: the claim object is a snapshot, and the world may have moved.
    fresh = get_command(conn, command.command_id)
    if fresh is None:
        raise F03StateError(f'command vanished: {command.command_id!r}')

    if fresh.disposition != 'AUTHORIZED':
        _abandon(conn, fresh.command_id, claim.attempt_no, now_utc,
                 f'NOT_AUTHORIZED_{fresh.disposition}')
        return DispatchOutcome(fresh.command_id, claim.attempt_no, 'refused',
                               f'DISPOSITION_{fresh.disposition}')

    if compare_instants(now_utc, fresh.expires_at_utc) >= 0:
        _expire_and_abandon(conn, fresh.command_id, claim.attempt_no, now_utc)
        return DispatchOutcome(fresh.command_id, claim.attempt_no, 'refused',
                               'EXPIRED')

    try:
        adapter.send(command=fresh, attempt_no=claim.attempt_no, now_utc=now_utc)
    except DispatchInterrupted:
        # Adapter accepted, process "died". The attempt stays CLAIMED and no SENT
        # write happens: on restart this is reported as possibly-sent, never resent
        # automatically. We do not catch-and-continue; the caller must observe this.
        raise
    except DispatchFailure as exc:
        with transaction(conn):
            conn.execute(
                "UPDATE f03_command_outbox SET state='ABANDONED', "
                "failure_reason=? WHERE command_id=? AND attempt_no=? "
                "AND state='CLAIMED'",
                (str(exc), fresh.command_id, claim.attempt_no))
            conn.execute(
                'INSERT INTO f03_dispatch_attempt '
                '(command_id, attempt_no, decided_at_utc, decision, reason_code) '
                'VALUES (?,?,?,?,?)',
                (fresh.command_id, claim.attempt_no, now_utc, 'ABANDONED',
                 'TRANSPORT_REFUSED'))
        return DispatchOutcome(fresh.command_id, claim.attempt_no, 'failed',
                               'TRANSPORT_REFUSED')

    # Adapter returned. Only now is SENT durable.
    with transaction(conn):
        cur = conn.execute(
            "UPDATE f03_command_outbox SET state='SENT', sent_at_utc=? "
            "WHERE command_id=? AND attempt_no=? AND state='CLAIMED'",
            (now_utc, fresh.command_id, claim.attempt_no))
        if cur.rowcount != 1:
            raise F03StateError('attempt was not claimed when marking SENT')
        conn.execute(
            'INSERT INTO f03_dispatch_attempt '
            '(command_id, attempt_no, decided_at_utc, decision, reason_code) '
            'VALUES (?,?,?,?,?)',
            (fresh.command_id, claim.attempt_no, now_utc, 'DISPATCH', 'SENT'))
    return DispatchOutcome(fresh.command_id, claim.attempt_no, 'dispatched',
                           'SENT', sent_at_utc=now_utc)


def _abandon(conn, command_id, attempt_no, now_utc, reason):
    with transaction(conn):
        conn.execute(
            "UPDATE f03_command_outbox SET state='ABANDONED', failure_reason=? "
            "WHERE command_id=? AND attempt_no=? AND state IN ('PENDING','CLAIMED')",
            (reason, command_id, attempt_no))
        conn.execute(
            'INSERT INTO f03_dispatch_attempt '
            '(command_id, attempt_no, decided_at_utc, decision, reason_code) '
            'VALUES (?,?,?,?,?)',
            (command_id, attempt_no, now_utc, 'REFUSED', reason))


def _expire_and_abandon(conn, command_id, attempt_no, now_utc):
    from iot.f03_ledger import expire_command
    expire_command(conn, command_id, now_utc=now_utc)
    with transaction(conn):
        conn.execute(
            "UPDATE f03_command_outbox SET state='ABANDONED', "
            "failure_reason=COALESCE(failure_reason,'EXPIRED') "
            "WHERE command_id=? AND attempt_no=?", (command_id, attempt_no))
        conn.execute(
            'INSERT INTO f03_dispatch_attempt '
            '(command_id, attempt_no, decided_at_utc, decision, reason_code) '
            'VALUES (?,?,?,?,?)',
            (command_id, attempt_no, now_utc, 'REFUSED', 'EXPIRED'))


# --------------------------------------------------------------------------- #
# Retry (an explicit decision, never automatic)
# --------------------------------------------------------------------------- #

def retry_attempt(conn: sqlite3.Connection, command_id: str, *, now_utc: str,
                  owner_token: str = 'retry') -> int:
    """Queue a NEW attempt for a command whose previous attempt did not send.

    Refused when the previous attempt is ``CLAIMED``: that is a *possibly sent*
    attempt, and queueing a second send without resolving it is exactly how an
    irreversible effect happens twice. The reconciler must decide, explicitly.
    """
    require_utc_instant(now_utc, name='now_utc')
    with transaction(conn):
        command = get_command(conn, command_id)
        if command is None:
            raise F03StateError(f'unknown command: {command_id!r}')
        if command.disposition != 'AUTHORIZED':
            raise F03StateError(
                f'cannot retry a {command.disposition} command')
        last = conn.execute(
            'SELECT attempt_no, state FROM f03_command_outbox '
            'WHERE command_id=? ORDER BY attempt_no DESC LIMIT 1',
            (command_id,)).fetchone()
        if last is not None and last[1] == 'CLAIMED':
            raise F03StateError(
                'the most recent attempt is CLAIMED and possibly sent; '
                'resolve it before retrying')
        attempt_no = _next_attempt_no(conn, command_id)
        conn.execute(
            'INSERT INTO f03_command_outbox '
            '(command_id, attempt_no, state, claimed_at_utc, sent_at_utc, '
            ' failure_reason, owner_token) VALUES (?,?,?,?,?,?,?)',
            (command_id, attempt_no, 'PENDING', None, None,
             f'retry_of_attempt_{last[0] if last else 0}', owner_token))
        return attempt_no


# --------------------------------------------------------------------------- #
# Reads (for reconciliation and tests)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class OutboxRow:
    command_id: str
    attempt_no: int
    state: str
    claimed_at_utc: str | None
    sent_at_utc: str | None
    failure_reason: str | None
    owner_token: str | None


def outbox_rows(conn: sqlite3.Connection, command_id: str) -> list[OutboxRow]:
    rows = conn.execute(
        'SELECT command_id, attempt_no, state, claimed_at_utc, sent_at_utc, '
        '       failure_reason, owner_token FROM f03_command_outbox '
        'WHERE command_id=? ORDER BY attempt_no', (command_id,)).fetchall()
    return [OutboxRow(*tuple(r)) for r in rows]


def claimed_attempts(conn: sqlite3.Connection) -> list[OutboxRow]:
    rows = conn.execute(
        "SELECT command_id, attempt_no, state, claimed_at_utc, sent_at_utc, "
        "       failure_reason, owner_token FROM f03_command_outbox "
        "WHERE state='CLAIMED' ORDER BY command_id, attempt_no").fetchall()
    return [OutboxRow(*tuple(r)) for r in rows]


def dispatch_history(conn: sqlite3.Connection, command_id: str) -> list[tuple]:
    return [tuple(r) for r in conn.execute(
        'SELECT attempt_no, decided_at_utc, decision, reason_code '
        'FROM f03_dispatch_attempt WHERE command_id=? '
        'ORDER BY attempt_no, decided_at_utc', (command_id,)).fetchall()]
