"""F03 reconciliation: restart and reconnect recovery for the isolated ledger.

D5's decision was "startup and reconnect, plus a pre-dispatch check" and explicitly
*not* a periodic sweep. The reasoning is recorded in CP01/D08 and still holds: a cadence
is an operational parameter this checkpoint has no authority to invent, and a sweep
overlapping a dispatch pass reintroduces exactly the concurrency the rest of the design
avoids.

What reconciliation must be able to say, after reading only durable state:

  * A ``PENDING`` attempt is not sent. It is safe to claim and dispatch.
  * A ``CLAIMED`` attempt is **possibly sent**. It is NOT safe to resend. It needs an
    explicit decision, and the decision is recorded.
  * A ``SENT`` attempt is handed to the transport. Whether the device got it is a
    question for receipts, not for the outbox.
  * A command whose expiry passed while the process was down is ``EXPIRED``. It never
    becomes dispatchable again, however it was queued.

The distinction between "not sent" and "possibly sent" is the whole value here. Every
recovery action below is idempotent, so a crash *during* recovery is survivable without
needing a separate recovery-of-recovery.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from iot.f03_contracts import compare_instants, require_utc_instant
from iot import f03_clock as _clock
from iot.f03_ledger import CommandRecord, get_command, transaction


@dataclass(frozen=True)
class ReconciliationReport:
    """Everything recovery found, as facts rather than as actions taken.

    Reporting is separated from acting so a caller (or a control) can assert on what
    was *found* independently of what was *done*.
    """
    expired: list[str] = field(default_factory=list)
    abandoned_pending: list[tuple[str, int]] = field(default_factory=list)
    uncertain: list[tuple[str, int]] = field(default_factory=list)
    still_pending: list[tuple[str, int]] = field(default_factory=list)
    sent_awaiting_receipt: list[tuple[str, int]] = field(default_factory=list)
    # Domain links whose intent was recorded and whose resolution never was. Reported
    # whether or not a resolver was supplied, so a caller can see the uncertainty even
    # when this pass is not asked to act on it.
    unresolved_links: list[str] = field(default_factory=list)
    settled_links: list[tuple[str, str]] = field(default_factory=list)
    absent_in_domain: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            'expired': list(self.expired),
            'abandoned_pending': [list(x) for x in self.abandoned_pending],
            'uncertain': [list(x) for x in self.uncertain],
            'still_pending': [list(x) for x in self.still_pending],
            'sent_awaiting_receipt': [list(x) for x in self.sent_awaiting_receipt],
            'unresolved_links': list(self.unresolved_links),
            'settled_links': [list(x) for x in self.settled_links],
            'absent_in_domain': list(self.absent_in_domain),
        }



def _correlation_event_id(command_id: str) -> str:
    """The domain event identity F03 derives from a command, without importing the adapter.

    Kept as a local function rather than an import so reconciliation stays usable without a
    domain service -- it must be able to report an interrupted link in a process that has no
    adapter, which is exactly the restart it exists for.
    """
    import hashlib
    return 'f03-' + hashlib.sha256(command_id.encode()).hexdigest()[:32]

def reconcile(conn: sqlite3.Connection, *, now_utc: str,
              resolve_uncertain: bool = False,
              resolve_links=None) -> ReconciliationReport:
    """Bring the ledger back to a state that is safe to continue from.

    ``resolve_uncertain`` defaults to False, which means uncertain attempts are
    *reported* and left alone. Setting it True abandons them -- an explicit operator
    decision, recorded with its reason. There is deliberately no "retry the uncertain
    one" option: re-dispatching a possibly-sent command is not a recovery action, it is
    a new decision that must be taken knowingly.
    ``resolve_links`` is the domain resolver for interrupted domain calls: a callable
    taking a command id and returning the domain's own operation record, or ``None``. It
    is how a link whose intent was committed and whose resolution was not gets settled
    after a restart. Without it the links are only reported -- the same posture as
    ``resolve_uncertain``, because deciding an interrupted domain call is an explicit
    decision and not something a restart should perform silently.

    A resolver returning ``None`` means the domain holds nothing for that command, and the
    link is reported as absent rather than resolved: absence is the domain's answer, and
    writing ``resolved=1`` for it would record a resolution that does not exist.
    """
    expired: list[str] = []
    abandoned: list[tuple[str, int]] = []
    uncertain: list[tuple[str, int]] = []
    pending: list[tuple[str, int]] = []
    sent: list[tuple[str, int]] = []
    unresolved: list[str] = []
    settled: list[tuple[str, str]] = []
    absent: list[str] = []

    with transaction(conn):
        # A02: reconciliation computes expiry from the supplied instant, so the instant
        # is admitted before any expiry decision. A regressed clock could otherwise
        # *revive* a command by making its expiry look unlapsed -- and reconciliation is
        # exactly where that comparison is made in bulk.
        _clock.admit(conn, now_utc, operation='reconcile')
        # 1. Expiry first. Abandon-before-dispatch ordering matters: a reconnect burst
        #    must not deliver a command that expired while the process was away.
        live = conn.execute(
            "SELECT command_id, expires_at_utc FROM f03_command_ledger "
            "WHERE disposition IN ('DESIRED','AUTHORIZED')").fetchall()
        for command_id, expires_at in live:
            if compare_instants(now_utc, expires_at) >= 0:
                conn.execute(
                    "UPDATE f03_command_ledger SET disposition='EXPIRED' "
                    "WHERE command_id=? AND disposition IN ('DESIRED','AUTHORIZED')",
                    (command_id,))
                conn.execute(
                    "UPDATE f03_command_outbox SET state='ABANDONED', "
                    "failure_reason=COALESCE(failure_reason,'EXPIRED_ON_RECONCILE') "
                    "WHERE command_id=? AND state IN ('PENDING','CLAIMED')",
                    (command_id,))
                expired.append(command_id)

        # 2. Classify the remaining attempts.
        rows = conn.execute(
            'SELECT command_id, attempt_no, state FROM f03_command_outbox '
            'ORDER BY command_id, attempt_no').fetchall()
        for command_id, attempt_no, state in rows:
            pair = (command_id, int(attempt_no))
            if state == 'PENDING':
                pending.append(pair)
            elif state == 'CLAIMED':
                if resolve_uncertain:
                    conn.execute(
                        "UPDATE f03_command_outbox SET state='ABANDONED', "
                        "failure_reason=COALESCE(failure_reason,"
                        "'UNCERTAIN_RESOLVED_AS_ABANDONED') "
                        "WHERE command_id=? AND attempt_no=? AND state='CLAIMED'",
                        pair)
                    seq = conn.execute(
                        'SELECT COALESCE(MAX(seq), 0) FROM f03_dispatch_attempt '
                        'WHERE command_id=? AND attempt_no=?',
                        (command_id, attempt_no)).fetchone()[0]
                    conn.execute(
                        'INSERT INTO f03_dispatch_attempt '
                        '(command_id, attempt_no, seq, decided_at_utc, decision, '
                        ' reason_code) VALUES (?,?,?,?,?,?)',
                        (command_id, attempt_no, int(seq) + 1, now_utc, 'ABANDONED',
                         'UNCERTAIN_RESOLVED_AS_ABANDONED'))
                    abandoned.append(pair)
                else:
                    uncertain.append(pair)
            elif state == 'SENT':
                sent.append(pair)

        # 3. A command with no remaining live attempt and no sent attempt cannot make
        #    progress; mark it so it is not silently re-claimable later. Only commands
        #    that are still AUTHORIZED are affected.
        for command_id, in conn.execute(
                "SELECT command_id FROM f03_command_ledger "
                "WHERE disposition='AUTHORIZED'").fetchall():
            counts = conn.execute(
                "SELECT "
                "  SUM(state='PENDING'), SUM(state='CLAIMED'), SUM(state='SENT') "
                "FROM f03_command_outbox WHERE command_id=?",
                (command_id,)).fetchone()
            live_attempts = (counts[0] or 0) + (counts[1] or 0) + (counts[2] or 0)
            if live_attempts == 0:
                conn.execute(
                    "UPDATE f03_command_ledger SET disposition='REFUSED' "
                    "WHERE command_id=? AND disposition='AUTHORIZED'",
                    (command_id,))

        # 4. Interrupted domain calls. ``record_intent`` commits before the domain is
        #    called and ``record_resolution`` after it returns, so a crash in between
        #    leaves a row saying "an operation may or may not exist". That is the one
        #    piece of durable state that can answer the question, and the domain is the
        #    only thing that can answer it.
        if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='f03_domain_link'").fetchone():
            for command_id, in conn.execute(
                    'SELECT command_id FROM f03_domain_link WHERE resolved=0 '
                    'ORDER BY command_id').fetchall():
                unresolved.append(command_id)
                if resolve_links is None:
                    continue
                record = resolve_links(command_id)
                if record is None:
                    absent.append(command_id)
                    continue
                # D03. A resolver returning AN operation is not the same as returning THIS
                # command's operation. The correlation is the deterministic event identity
                # F03 derived from the command; anything else is somebody else's operation,
                # and settling the link on it would record that this command produced an
                # effect it never produced.
                expected_event = _correlation_event_id(command_id)
                stated_event = (record.get('created_by_event_id')
                                if isinstance(record, dict) else None)
                if stated_event is None:
                    absent.append(command_id)
                    continue
                if str(stated_event) != str(expected_event):
                    absent.append(command_id)
                    continue
                settled_value = record['operation_id']
                conn.execute(
                    'UPDATE f03_domain_link SET operation_id=?, resolved=1, duplicate=0, '
                    'linked_at_utc=? WHERE command_id=? AND resolved=0',
                    (settled_value, now_utc, command_id))
                settled.append((command_id, settled_value))

    return ReconciliationReport(expired=expired, abandoned_pending=abandoned,
                                uncertain=uncertain, still_pending=pending,
                                sent_awaiting_receipt=sent, unresolved_links=unresolved,
                                settled_links=settled, absent_in_domain=absent)


def pending_commands(conn: sqlite3.Connection, *, now_utc: str) -> list[CommandRecord]:
    """Commands that may still be dispatched. Excludes anything expired right now.

    Read-only: this is a *view* of what is dispatchable, so it does not admit the clock.
    The admission happens at ``dispatch``, which is the boundary that actually acts on the
    answer. Advancing the high-water on a read would let a query change what later
    operations are allowed to do.
    """
    from iot.f03_contracts import compare_instants as _cmp
    out = []
    for (command_id,) in conn.execute(
            "SELECT command_id FROM f03_command_ledger "
            "WHERE disposition='AUTHORIZED' ORDER BY created_at_utc, command_id"):
        record = get_command(conn, command_id)
        if record is None:
            continue
        if _cmp(now_utc, record.expires_at_utc) >= 0:
            continue
        if not conn.execute(
                "SELECT 1 FROM f03_command_outbox WHERE command_id=? "
                "AND state='PENDING' LIMIT 1", (command_id,)).fetchone():
            continue
        out.append(record)
    return out
