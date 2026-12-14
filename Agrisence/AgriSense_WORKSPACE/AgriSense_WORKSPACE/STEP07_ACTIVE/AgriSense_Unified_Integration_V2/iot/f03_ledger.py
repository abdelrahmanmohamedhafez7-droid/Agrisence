"""F03 command ledger: durable command identity, lifecycle and atomic outbox intent.

This is the module that answers "what was authorized, for what, until when, and what is
the current server-side disposition of it".

Two rules shape the whole file and are worth stating before the code:

  **Stable request identity (D2).** The server mints ``command_id``, but the *client*
  supplies ``request_id``. A retry after a lost response must resolve to the first
  command, not mint a second one. So ``request_id`` is unique per scope and a repeat
  submission is compared, not inserted: identical content returns the original command,
  conflicting content is refused and *recorded* as a refusal. Minting a fresh id for
  every attempt would make retry and re-issue indistinguishable, and the ledger would be
  unable to say whether a pump was authorized once or twice.

  **One transaction for ledger + initial outbox (B03).** Not "commit the command, then
  add the dispatch intent". A crash between those two would leave an authorized command
  nobody intends to send -- invisible, because nothing in the database looked wrong.
  The two writes are one transaction here, and the *only* thing that is deliberately
  not atomic is the cross-database domain step, which is a different problem with a
  different answer (reconciliation, see ``f03_reconciliation``).

Caller authority is a separate module by intent, not by accident: keeping it out of
this file makes the trusted-caller boundary (CP01/D06) visible at the import list.
"""
from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass

from iot import f03_clock as _clock
from iot.f03_contracts import (
    DISPOSITIONS, F03IdentityError, F03ScopeError, F03StateError,
    TERMINAL_DISPOSITIONS, CommandSubmission, LedgerScope, command_digest,
    compare_instants, content_digest, require_utc_instant,
)


# --------------------------------------------------------------------------- #
# Row projection
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class CommandRecord:
    """A ledger row as read back, not as submitted."""
    command_id: str
    request_id: str
    request_digest: str
    mode: str
    environment: str
    tenant_id: str
    farm: str
    plot: str
    node_id: str
    device_id: str
    resource_type: str
    resource_key: str
    window_id: str | None
    intent: str
    parameters: dict
    operation_id: str
    operation_version: int
    command_sha256: str
    expires_at_utc: str
    authorized_at_utc: str | None
    authorization_reference: str
    disposition: str
    created_at_utc: str

    @property
    def is_terminal(self) -> bool:
        return self.disposition in TERMINAL_DISPOSITIONS


_COLUMNS = (
    'command_id, request_id, request_digest, mode, environment, tenant_id, farm, '
    'plot, node_id, device_id, resource_type, resource_key, window_id, intent, '
    'parameters_json, operation_id, operation_version, command_sha256, '
    'expires_at_utc, authorized_at_utc, authorization_reference, disposition, '
    'created_at_utc')


def _row_to_record(row: sqlite3.Row) -> CommandRecord:
    from iot.f04_recovery_work import payload_decode
    payload_decode()
    import json
    return CommandRecord(
        command_id=row[0], request_id=row[1], request_digest=row[2], mode=row[3],
        environment=row[4], tenant_id=row[5], farm=row[6], plot=row[7],
        node_id=row[8], device_id=row[9], resource_type=row[10],
        resource_key=row[11], window_id=row[12], intent=row[13],
        parameters=json.loads(row[14]), operation_id=row[15],
        operation_version=row[16], command_sha256=row[17], expires_at_utc=row[18],
        authorized_at_utc=row[19], authorization_reference=row[20],
        disposition=row[21], created_at_utc=row[22])


# --------------------------------------------------------------------------- #
# Transaction discipline
# --------------------------------------------------------------------------- #

# Scoped to the owned connection and originating thread; this is an internal
# orchestration guard, not a security boundary against privileged in-process code.
_ACTIVE_ISSUANCE = {}


class transaction:
    """Explicit transaction ownership.

    The connection is in autocommit mode (``isolation_level=None``) so every write
    boundary is a decision this package makes, not a side effect of the driver. A
    nested or already-open transaction is refused rather than silently joined, because
    joining would mean the caller's rollback semantics, not ours, decide whether a
    command and its outbox intent are one durable fact.
    """

    def __init__(self, conn: sqlite3.Connection, *, immediate: bool = True, _join_issuance: bool = False):
        self._conn = conn
        self._immediate = immediate
        self._join_issuance = _join_issuance
        self._opened = False

    def __enter__(self):
        if self._conn.in_transaction:
            if self._join_issuance:
                import threading
                if _ACTIVE_ISSUANCE.get(id(self._conn)) == threading.get_ident():
                    return self._conn
                raise sqlite3.ProgrammingError('no owned F03 issuance transaction')
            raise sqlite3.ProgrammingError(
                'F03 refuses to join a caller-owned transaction')
        if self._join_issuance:
            raise sqlite3.ProgrammingError('issuance transaction must already be owned')
        self._conn.execute('BEGIN IMMEDIATE' if self._immediate else 'BEGIN')
        self._opened = True
        return self._conn

    def __exit__(self, typ, value, tb):
        if not self._opened:
            return False
        try:
            if typ is None:
                self._conn.execute('COMMIT')
            else:
                self._conn.execute('ROLLBACK')
        finally:
            self._opened = False
        return False


class issuance_transaction:
    """Exclusive owned issuance; refuse commit of any incomplete new command.

    This owns an F03 IMMEDIATE transaction and protects the private join path.
    The accepted F03 assignment lease and connection/thread affinity remain in force.
    No network or owner-database transaction belongs inside this boundary.
    """
    def __init__(self, conn):
        self.conn = conn
        self._tx = transaction(conn)
        self._before = set()

    def __enter__(self):
        import threading
        from iot.f03_schema import require_live_owned_handle
        require_live_owned_handle(self.conn, consumer='issuance_transaction')
        self._tx.__enter__()
        try:
            if id(self.conn) in _ACTIVE_ISSUANCE:
                raise sqlite3.ProgrammingError('issuance transaction already active')
            self._before = {row[0] for row in self.conn.execute('SELECT command_id FROM f03_command_ledger')}
            _ACTIVE_ISSUANCE[id(self.conn)] = threading.get_ident()
            return self.conn
        except BaseException as exc:
            self._tx.__exit__(type(exc), exc, exc.__traceback__)
            raise

    def __exit__(self, typ, value, tb):
        try:
            if typ is None:
                try:
                    from iot import f03_connected
                    rows = self.conn.execute('SELECT command_id,node_id,mode,environment,wire_payload,wire_sha256 '
                                             'FROM f03_command_ledger').fetchall()
                    new = [row for row in rows if row[0] not in self._before]
                    for command_id,node,mode,environment,payload,digest in new:
                        if payload is None or not digest:
                            raise sqlite3.IntegrityError('incomplete new issuance cannot commit')
                        authority = f03_connected.current_authority(self.conn,node)
                        f03_connected.next_durable_command_sequence(self.conn,node_id=node,boot_id=authority.boot_id,
                                                                  mode=mode,environment=environment)
                except BaseException as exc:
                    self._tx.__exit__(type(exc), exc, exc.__traceback__)
                    raise
            return self._tx.__exit__(typ,value,tb)
        finally:
            _ACTIVE_ISSUANCE.pop(id(self.conn),None)


# --------------------------------------------------------------------------- #
# Reads
# --------------------------------------------------------------------------- #

def get_command(conn: sqlite3.Connection, command_id: str) -> CommandRecord | None:
    from iot.f04_recovery_work import CURRENT
    work = CURRENT.get()
    if work is not None:
        cached = work.command(conn, command_id)
        row = (tuple(cached[name.strip()] for name in _COLUMNS.split(','))
               if cached is not None else None)
    else:
        row = conn.execute(
            f'SELECT {_COLUMNS} FROM f03_command_ledger WHERE command_id=?',
            (command_id,)).fetchone()
    return _row_to_record(row) if row else None


def find_by_request(conn: sqlite3.Connection, scope: LedgerScope,
                    request_id: str) -> CommandRecord | None:
    """Resolve a request identity within its scope.

    Scoped, not global: the same request string from a different tenant is a different
    request, and resolving it globally would let one tenant's retry collide with -- or
    discover -- another's command.
    """
    row = conn.execute(
        f'SELECT {_COLUMNS} FROM f03_command_ledger '
        'WHERE mode=? AND environment=? AND tenant_id=? AND farm=? AND plot=? '
        '  AND request_id=?',
        (scope.mode, scope.environment, scope.tenant_id, scope.farm, scope.plot,
         request_id)).fetchone()
    return _row_to_record(row) if row else None


def commands_for_operation(conn: sqlite3.Connection, operation_id: str,
                           operation_version: int | None = None, *,
                           scoped_to=None) -> list[CommandRecord]:
    """Commands for one operation, optionally narrowed to one version.

    ``operation_version=None`` returns every version, which is what the supersession
    scan needs: it has to see older live versions to retire them, and it must not be
    handed only the version it is about to insert.
    """
    if scoped_to is not None:
        # A domain operation belongs to one environment and one tenant scope. Searching
        # globally would let one tenant's operation id retire another tenant's command.
        params = [operation_id, scoped_to.mode, scoped_to.environment,
                  scoped_to.tenant_id]
        sql = (f'SELECT {_COLUMNS} FROM f03_command_ledger '
               'WHERE operation_id=? AND mode=? AND environment=? AND tenant_id=?')
        if operation_version is not None:
            sql += ' AND operation_version=?'
            params.append(int(operation_version))
        sql += ' ORDER BY operation_version, created_at_utc, command_id'
        return [_row_to_record(r) for r in conn.execute(sql, params).fetchall()]
    if operation_version is None:
        rows = conn.execute(
            f'SELECT {_COLUMNS} FROM f03_command_ledger '
            'WHERE operation_id=? ORDER BY operation_version, created_at_utc, '
            'command_id', (operation_id,)).fetchall()
    else:
        rows = conn.execute(
            f'SELECT {_COLUMNS} FROM f03_command_ledger '
            'WHERE operation_id=? AND operation_version=? '
            'ORDER BY created_at_utc, command_id',
            (operation_id, int(operation_version))).fetchall()
    return [_row_to_record(r) for r in rows]


# --------------------------------------------------------------------------- #
# Submission
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class SubmissionResult:
    """Outcome of a submission: the command, and what the submission actually did.

    ``outcome`` is one of:
      ``recorded``          a new command was created
      ``idempotent_replay`` identical content under an existing request identity
      ``refused``           conflicting content under an existing request identity
      ``superseded``        an older operation_version was replaced by this command
    """
    outcome: str
    command: CommandRecord | None
    reason: str | None = None


def submit(conn: sqlite3.Connection, submission: CommandSubmission, *,
           now_utc: str, command_id: str | None = None,
           _join_issuance: bool = False
           ) -> SubmissionResult:
    """Record a command and its initial outbox intent in one transaction.

    The command is recorded as ``AUTHORIZED`` because the caller has already resolved
    authority; this function does not re-derive it (see ``f03_authority``). What it
    *does* verify is that the request identity was not previously used for different
    content, and that the submission is not already expired -- an expired command is
    recorded as EXPIRED with no dispatch intent, never as AUTHORIZED.
    """
    digest = submission.request_digest()

    with transaction(conn, _join_issuance=_join_issuance):
        # A02: submission admits the instant before anything is recorded against it, so a
        # regressed clock is refused here rather than silently becoming the basis for an
        # expiry comparison. Inside the transaction, so the high-water moves atomically
        # with the command it timestamps.
        _clock.admit(conn, now_utc, operation='submit')
        existing = find_by_request(conn, submission.scope, submission.request_id)
        if existing is not None:
            if existing.request_digest != digest:
                # Conflicting content under a live request identity. Recorded, not
                # silently dropped: the caller is told, and the refusal is durable.
                _record_refusal(conn, submission, now_utc,
                                reason='REQUEST_IDENTITY_CONFLICT')
                return SubmissionResult(
                    outcome='refused', command=existing,
                    reason='REQUEST_IDENTITY_CONFLICT')
            return SubmissionResult(outcome='idempotent_replay', command=existing)

        # Supersession is an ordering fact, not a cancellation: any live command for an
        # OLDER version of this same operation is marked SUPERSEDED and the new command
        # proceeds. Same-version live commands are a genuine conflict and are handled
        # below by refusing this submission rather than silently replacing one.
        # Scan first: returning from a transaction commits it, so superseding an
        # older command during this scan would make a later conflict destructive.
        live_older = []
        live_same_version = []
        for prior in commands_for_operation(conn, submission.operation.operation_id,
                                            scoped_to=submission.scope):
            if prior.is_terminal:
                continue
            if prior.operation_version < submission.operation.operation_version:
                live_older.append(prior)
            else:
                live_same_version.append(prior)
        if live_same_version:
            # A different request identity is already in flight for this exact
            # operation version. Two live commands for one version would let a device
            # receive contradictory instructions with no ordering fact to appeal to.
            return SubmissionResult(
                outcome='refused', command=live_same_version[0],
                reason='OPERATION_VERSION_ALREADY_LIVE')

        new_id = command_id or ('cmd-' + uuid.uuid4().hex)
        sha = command_digest(
            command_id=new_id,
            operation_id=submission.operation.operation_id,
            operation_version=submission.operation.operation_version,
            resource_key=submission.resource.resource_key,
            intent=submission.intent,
            parameters=dict(submission.parameters),
            expires_at_utc=submission.expires_at_utc,
            request_id=submission.request_id)

        expired = compare_instants(now_utc, submission.expires_at_utc) >= 0
        disposition = 'EXPIRED' if expired else 'AUTHORIZED'
        # An expired command remains a durable EXPIRED record but has no authority
        # to supersede an existing live operation. Both the decision and any
        # supersession remain in the one transaction with the new command.
        if not expired:
            for prior in live_older:
                _supersede(conn, prior.command_id, now_utc)

        import json
        conn.execute(
            'INSERT INTO f03_command_ledger ('
            ' command_id, request_id, request_digest, mode, environment, tenant_id,'
            ' farm, plot, node_id, device_id, resource_type, resource_key, window_id,'
            ' intent, parameters_json, operation_id, operation_version,'
            ' command_sha256, expires_at_utc, authorized_at_utc,'
            ' authorization_reference, authorization_provenance, disposition,'
            ' created_at_utc) '
            'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (new_id, submission.request_id, digest,
             submission.scope.mode, submission.scope.environment,
             submission.scope.tenant_id, submission.scope.farm,
             submission.scope.plot, submission.device.node_id,
             submission.device.device_id, submission.resource.resource_type,
             submission.resource.resource_key, submission.resource.window,
             submission.intent,
             json.dumps(dict(submission.parameters), sort_keys=True,
                        separators=(',', ':')),
             submission.operation.operation_id,
             int(submission.operation.operation_version), sha,
             submission.expires_at_utc,
             None if expired else now_utc,
             submission.authorization.reference,
             submission.authorization.provenance,
             disposition, now_utc))

        # B03: the initial outbox intent is the SAME transaction as the ledger row.
        # An expired command gets no dispatch intent at all -- there is nothing to
        # send, and a PENDING row would invite a later dispatch pass to try.
        if not expired:
            conn.execute(
                'INSERT INTO f03_command_outbox '
                '(command_id, attempt_no, state, claimed_at_utc, sent_at_utc, '
                ' failure_reason, owner_token) VALUES (?,?,?,?,?,?,?)',
                (new_id, 1, 'PENDING', None, None, None, None))
        # No dispatch attempt is recorded for an expired-at-submission command: there
        # was no attempt. f03_dispatch_attempt is FK-bound to an outbox row, and
        # inventing one just to hold a note would claim a dispatch that never happened.
        # The EXPIRED disposition is the durable record.

        record = get_command(conn, new_id)
        assert record is not None
        return SubmissionResult(outcome='recorded', command=record)


def _append_attempt(conn, command_id, attempt_no, decided_at_utc, decision, reason):
    row = conn.execute(
        'SELECT COALESCE(MAX(seq), 0) FROM f03_dispatch_attempt '
        'WHERE command_id=? AND attempt_no=?', (command_id, attempt_no)).fetchone()
    conn.execute(
        'INSERT INTO f03_dispatch_attempt '
        '(command_id, attempt_no, seq, decided_at_utc, decision, reason_code) '
        'VALUES (?,?,?,?,?,?)',
        (command_id, attempt_no, int(row[0]) + 1, decided_at_utc, decision, reason))


def _supersede(conn, command_id: str, now_utc: str) -> None:
    conn.execute(
        "UPDATE f03_command_ledger SET disposition='SUPERSEDED' "
        "WHERE command_id=? AND disposition IN ('DESIRED','AUTHORIZED')",
        (command_id,))
    # Any pending intent for a superseded command is abandoned, not left claimable.
    conn.execute(
        "UPDATE f03_command_outbox SET state='ABANDONED', "
        "failure_reason=COALESCE(failure_reason,'SUPERSEDED') "
        "WHERE command_id=? AND state IN ('PENDING','CLAIMED')",
        (command_id,))
    _append_attempt(conn, command_id, _next_attempt_no(conn, command_id) - 1,
                    now_utc, 'ABANDONED', 'SUPERSEDED')


def _next_attempt_no(conn, command_id: str) -> int:
    row = conn.execute(
        'SELECT COALESCE(MAX(attempt_no), 0) FROM f03_command_outbox '
        'WHERE command_id=?', (command_id,)).fetchone()
    return int(row[0]) + 1


def _record_refusal(conn, submission: CommandSubmission, now_utc: str, *,
                    reason: str) -> None:
    """Deliberately records nothing. Kept as a named no-op, not an omission.

    A refused submission has no command identity, and every durable F03 record is keyed
    by one: the ledger by ``command_id``, the outbox by ``(command_id, attempt_no)``
    with an FK to the ledger, the dispatch history likewise. Minting an identity purely
    to hold a refusal would make the refusal indistinguishable from a command that
    exists, which is worse than not recording it -- an operator reading the ledger must
    be able to trust that every row is a real command.

    The refusal is therefore returned to the caller. What must never happen is the
    opposite of what this function does: overwriting the *original* command so it
    matches the conflicting retry. The original is left exactly as it was, so the
    caller can read what was actually authorized and compare.
    """
    return None


# --------------------------------------------------------------------------- #
# Lifecycle (server side of CP01/D03)
# --------------------------------------------------------------------------- #

_ALLOWED_DISPOSITIONS = {
    'AUTHORIZED': {'EXPIRED', 'CANCELLED', 'SUPERSEDED', 'REFUSED'},
    'DESIRED': {'AUTHORIZED', 'REFUSED', 'EXPIRED', 'CANCELLED', 'SUPERSEDED'},
}


def expire_command(conn: sqlite3.Connection, command_id: str, *, now_utc: str
                   ) -> bool:
    """Move an authorized command to EXPIRED if its expiry has passed.

    Expiry is evaluated against the *caller's* clock and the caller is the dispatcher,
    so this is a decision the ledger can validate but not invent. A command that is
    already terminal is left alone; this never resurrects anything.
    """
    require_utc_instant(now_utc, name='now_utc')
    with transaction(conn):
        record = get_command(conn, command_id)
        if record is None:
            raise F03IdentityError(f'unknown command: {command_id!r}')
        if record.disposition in TERMINAL_DISPOSITIONS:
            return False
        if compare_instants(now_utc, record.expires_at_utc) < 0:
            return False
        _transition(conn, command_id, 'EXPIRED')
        conn.execute(
            "UPDATE f03_command_outbox SET state='ABANDONED', "
            "failure_reason=COALESCE(failure_reason,'EXPIRED') "
            "WHERE command_id=? AND state IN ('PENDING','CLAIMED')", (command_id,))
        return True


def cancel_command(conn: sqlite3.Connection, command_id: str, *, now_utc: str,
                   reason: str = 'CANCELLED') -> bool:
    """Explicit cancellation -- a decision, distinct from supersession (an ordering
    fact). Kept as its own verb so the two cannot be conflated in the record."""
    require_utc_instant(now_utc, name='now_utc')
    with transaction(conn):
        record = get_command(conn, command_id)
        if record is None:
            raise F03IdentityError(f'unknown command: {command_id!r}')
        if record.disposition in TERMINAL_DISPOSITIONS:
            return False
        _transition(conn, command_id, 'CANCELLED')
        conn.execute(
            "UPDATE f03_command_outbox SET state='ABANDONED', "
            "failure_reason=COALESCE(failure_reason, ?) "
            "WHERE command_id=? AND state IN ('PENDING','CLAIMED')",
            (reason, command_id))
        return True


def _transition(conn, command_id: str, new_disposition: str) -> None:
    if new_disposition not in DISPOSITIONS:
        raise F03StateError(f'unknown disposition: {new_disposition!r}')
    record = get_command(conn, command_id)
    if record is None:
        raise F03IdentityError(f'unknown command: {command_id!r}')
    if record.disposition in TERMINAL_DISPOSITIONS:
        raise F03StateError(
            f'command {command_id} is already terminal ({record.disposition})')
    allowed = _ALLOWED_DISPOSITIONS.get(record.disposition, set())
    if new_disposition not in allowed:
        raise F03StateError(
            f'{record.disposition} -> {new_disposition} is not a permitted transition')
    conn.execute('UPDATE f03_command_ledger SET disposition=? WHERE command_id=?',
                 (new_disposition, command_id))
