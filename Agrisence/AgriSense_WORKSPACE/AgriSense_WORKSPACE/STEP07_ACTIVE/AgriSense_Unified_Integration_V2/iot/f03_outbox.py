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
from iot import f03_clock as _clock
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
    if not owner_token:
        raise ValueError('owner_token is required')
    with transaction(conn):
        _clock.admit(conn, now_utc, operation='claim')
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


@dataclass(frozen=True)
class _Reservation:
    """Outcome of the pre-send gate: either a reserved command, or a refusal."""
    command: CommandRecord | None = None
    refusal: DispatchOutcome | None = None


def _record_decision(conn: sqlite3.Connection, command_id: str, attempt_no: int,
                     now_utc: str, decision: str, reason_code: str,
                     *, history: str | None = None) -> None:
    """Append one dispatch decision. Must be called inside a transaction.

    ``seq`` is assigned here rather than by the caller so two decisions inside the same
    second are both recorded; the instant alone is not unique.
    """
    row = conn.execute(
        'SELECT COALESCE(MAX(seq), 0) FROM f03_dispatch_attempt '
        'WHERE command_id=? AND attempt_no=?', (command_id, attempt_no)).fetchone()
    conn.execute(
        'INSERT INTO f03_dispatch_attempt '
        '(command_id, attempt_no, seq, decided_at_utc, decision, reason_code, history) '
        'VALUES (?,?,?,?,?,?,?)',
        (command_id, attempt_no, int(row[0]) + 1, now_utc, decision,
         reason_code, history))


def _authority_refusal(conn: sqlite3.Connection, command, now_utc: str):
    """Why this command may not be dispatched under the current authority, or None.

    Resolved from the durable authority relation, never from an argument. The rule is the
    same one the connected receipt boundary applies, and it is applied here because a check
    that only runs after the operation describes what happened instead of gating it.

    The comparison reuses ``verify_receipt_against_authority``'s field set rather than
    restating it. A second, slightly different copy of an authority rule is how the two
    boundaries drift apart.
    """
    from iot import f03_connected as _connected

    try:
        current = _connected.current_authority(conn, command.node_id)
    except Exception:
        # An authority relation that cannot be read is not evidence that this may proceed.
        return 'NO_CURRENT_AUTHORITY'
    if current is None:
        return 'NO_CURRENT_AUTHORITY'

    expected = _connected.expected_authority(conn, command.command_id)
    if not expected.get('wire_sha256'):
        return 'NO_ISSUED_WIRE_BINDING'

    mapping = current.as_mapping()
    for field, label in (('node_id', 'node'), ('boot_id', 'boot'),
                         ('session_id', 'session'), ('binding_revision', 'binding'),
                         ('device_id', 'device'), ('credential_id', 'credential')):
        if field not in mapping:
            return f'CURRENT_AUTHORITY_INCOMPLETE_{label.upper()}'

    # The command row carries the device it was issued to. The session, boot and binding it
    # was issued under live in the ISSUED WIRE MESSAGE, not on the row -- which is the
    # practical reason the exact bytes are persisted. Comparing against a value the command
    # does not carry would be checking a different question.
    import json as _json
    payload_row = conn.execute(
        'SELECT wire_payload FROM f03_command_ledger WHERE command_id=?',
        (command.command_id,)).fetchone()
    if payload_row is None or payload_row[0] is None:
        return 'NO_ISSUED_WIRE_BINDING'
    issued = _json.loads(bytes(payload_row[0]).decode('utf-8'))
    if not isinstance(issued, dict):
        return 'ISSUED_WIRE_BINDING_INCONSISTENT'

    if str(mapping['node_id']) != str(command.node_id):
        return 'CURRENT_AUTHORITY_NODE_MISMATCH'
    if str(mapping['device_id']) != str(command.device_id):
        return 'CURRENT_AUTHORITY_DEVICE_MISMATCH'

    # F01 v3 puts node, boot and binding in the message envelope, not the command body. An
    # F01 command does not carry a session at all, so session is checked where the protocol
    # actually states it (the receipt), and the dispatch gate checks what the issued message
    # says: the node, boot and binding it was issued under.
    for wire_field, current_field, label in (
            ('node_id', 'node_id', 'NODE'),
            ('boot_id', 'boot_id', 'BOOT'),
            ('binding_revision', 'binding_revision', 'BINDING')):
        stated = issued.get(wire_field)
        if stated is None:
            return f'ISSUED_WIRE_MISSING_{label}'
        if str(stated) != str(mapping[current_field]):
            return f'CURRENT_AUTHORITY_{label}_SUPERSEDED'

    # E02: the fields above all live in the F01 v3 envelope, and every one of them can be
    # UNCHANGED while the authority underneath is replaced -- a new session on the same boot,
    # or a new credential on the same binding. Comparing only the envelope let a live
    # replacement authority inherit an outstanding command; that was the reproduced defect.
    #
    # The issuance snapshot records the authority the command was actually issued against, so
    # the comparison is now against what was issued rather than only against what the wire
    # happens to restate. A NULL snapshot is refused: it means the command predates the
    # binding, and "no evidence" is not "matches".
    snapshot_row = conn.execute(
        'SELECT wire_session_id, wire_credential_id, wire_device_id, '
        '       wire_issuer_node, wire_authority_revision '
        '  FROM f03_command_ledger WHERE command_id=?',
        (command.command_id,)).fetchone()
    if snapshot_row is None or snapshot_row[0] is None:
        return 'NO_ISSUED_AUTHORITY_SNAPSHOT'
    issued_session, issued_credential, issued_device, issued_node, issued_revision = snapshot_row
    for stated, current_field, label in (
            (issued_session, 'session_id', 'SESSION'),
            (issued_credential, 'credential_id', 'CREDENTIAL'),
            (issued_device, 'device_id', 'DEVICE'),
            (issued_node, 'node_id', 'ISSUER_NODE')):
        if stated is None:
            return f'ISSUED_AUTHORITY_SNAPSHOT_INCOMPLETE_{label}'
        if str(stated) != str(mapping[current_field]):
            return f'CURRENT_AUTHORITY_{label}_SUPERSEDED'
    if issued_revision is None or int(issued_revision) != int(mapping['authority_revision']):
        return 'CURRENT_AUTHORITY_REVISION_SUPERSEDED'
    return None


def _reserve_for_send(conn: sqlite3.Connection, claim: Claim, now_utc: str
                      ) -> _Reservation:
    """Establish ownership, current authority and exclusion, then reserve.

    Runs inside one IMMEDIATE transaction so the checks and the reservation cannot be
    separated by another process. Every refusal path records an append-only
    ``f03_dispatch_attempt`` row, because a refused dispatch is evidence too.
    """
    command_id, attempt_no = claim.command.command_id, claim.attempt_no

    def refuse(reason: str, *, abandon: bool = False) -> _Reservation:
        _record_decision(conn, command_id, attempt_no, now_utc, 'REFUSED', reason)
        if abandon:
            conn.execute(
                "UPDATE f03_command_outbox SET state='ABANDONED', failure_reason=? "
                "WHERE command_id=? AND attempt_no=? AND state IN ('PENDING','CLAIMED')",
                (reason, command_id, attempt_no))
        return _Reservation(refusal=DispatchOutcome(
            command_id, attempt_no, 'refused', reason))

    with transaction(conn):
        # A02: the dispatch instant is admitted before any check runs, so a regressed
        # clock cannot make an expired command look current at the moment of sending.
        # It is inside this transaction, so the high-water advances atomically with the
        # reservation -- a rolled-back dispatch does not move the clock either.
        _clock.admit(conn, now_utc, operation='dispatch')
        fresh = get_command(conn, command_id)
        if fresh is None:
            return refuse('UNKNOWN_COMMAND')

        row = conn.execute(
            'SELECT state, owner_token, reserved_at_utc, sent_at_utc '
            'FROM f03_command_outbox WHERE command_id=? AND attempt_no=?',
            (command_id, attempt_no)).fetchone()
        if row is None:
            return refuse('UNKNOWN_ATTEMPT')

        state, owner, reserved_at, sent_at = row[0], row[1], row[2], row[3]

        # 1. Ownership, verified rather than assumed. The caller's token must be the
        #    token the durable row actually holds; a stale or forged claim dies here.
        if owner is None or owner != claim.owner_token:
            return refuse('CLAIM_OWNER_MISMATCH')

        # 2. The attempt must still be CLAIMED. SENT means it already left; ABANDONED
        #    means it was closed. PENDING means nobody holds it -- claiming is the
        #    caller's job, not dispatch's.
        if state != 'CLAIMED':
            return refuse(f'ATTEMPT_STATE_{state}')

        # 3. Not already reserved. This is the duplicate guard that survives an
        #    interrupted send: the reservation is durable and was written before the
        #    adapter ran, so a second dispatch of the same attempt is refused even
        #    though the row still reads CLAIMED.
        if reserved_at is not None:
            return refuse('ATTEMPT_ALREADY_RESERVED')
        if sent_at is not None:
            return refuse('ATTEMPT_ALREADY_SENT')

        # 4. Current authority, revalidated here and not inherited from claim time.
        if fresh.disposition != 'AUTHORIZED':
            return refuse(f'DISPOSITION_{fresh.disposition}')

        # 4a. The issued wire message, at the moment of sending.
        #
        # A command is not dispatchable because it reached the outbox; it is dispatchable
        # because a specific, validated F01 v3 message was issued for it and is still the
        # message that would be sent. Digest and bytes are both required, and the bytes are
        # re-hashed here rather than trusted: a digest column that can disagree with the
        # stored payload is a column that will eventually disagree with it.
        #
        # This is the CONNECTED boundary. The fixture environment is the accepted isolated
        # test lane and ``admit`` refuses it outright, so no connected command can exist
        # there; CP02's accepted controls dispatch through it deliberately. Requiring a wire
        # binding in the fixture lane would not add safety, it would only break the lane that
        # proves the outbox itself.
        #
        # The lane is decided by the LEDGER's recorded environment, not by the command's
        # ``environment`` column: the column describes the simulation context a command
        # targets, and it reads ``sim`` in fixture-provisioned ledgers too. ``admit`` binds
        # the ledger's environment, so that is the value that says whether this database is
        # a connected one.
        from iot.f03_schema import FIXTURE_ENVIRONMENT as _FIXTURE
        _ledger_env = conn.execute(
            "SELECT environment FROM f03_ledger_meta WHERE component='f03_command_ledger'"
        ).fetchone()
        _connected_lane = _ledger_env is not None and _ledger_env[0] != _FIXTURE
        if _connected_lane:
            bound = conn.execute(
            'SELECT wire_sha256, wire_payload_sha256, wire_payload '
                'FROM f03_command_ledger WHERE command_id=?', (command_id,)).fetchone()
            if bound is None or bound[2] is None or bound[1] is None:
                return refuse('NO_ISSUED_WIRE_BINDING')
            import hashlib as _hashlib
            actual = _hashlib.sha256(bytes(bound[2])).hexdigest()
            if actual != bound[1] or bound[1] != bound[0]:
                return refuse('ISSUED_WIRE_BINDING_INCONSISTENT')

            # 4b. Current device authority for the node this command was issued to.
            #
            # The receipt path already refuses a receipt without current authority. Without
            # the same check here, a command whose session or credential was revoked between
            # submit and send would still reach the adapter, and its receipt would be refused
            # afterwards -- the operation would have happened, and the refusal would describe
            # history rather than prevent it.
            authority_refusal = _authority_refusal(conn, fresh, now_utc)
            if authority_refusal is not None:
                return refuse(authority_refusal)

        # 5. Expiry, at the moment of sending. ``_transition`` is used directly rather
        #    than ``expire_command`` because the latter opens its own transaction and
        #    this reservation must commit atomically with the refusal.
        if compare_instants(now_utc, fresh.expires_at_utc) >= 0:
            from iot.f03_ledger import _transition
            _transition(conn, command_id, 'EXPIRED')
            return refuse('EXPIRED', abandon=True)

        # 6. The reservation itself. Written now, committed with all of the above.
        cur = conn.execute(
            "UPDATE f03_command_outbox SET reserved_at_utc=?, reserved_by=? "
            "WHERE command_id=? AND attempt_no=? AND state='CLAIMED' "
            "  AND owner_token=? AND reserved_at_utc IS NULL",
            (now_utc, claim.owner_token, command_id, attempt_no, claim.owner_token))
        if cur.rowcount != 1:
            # Lost the race to another process between the read and the write. The
            # transaction rolls back, so nothing half-reserved survives.
            raise ClaimRefused(
                f'attempt {attempt_no} of {command_id!r} was reserved concurrently')

    return _Reservation(command=fresh)


def dispatch(conn: sqlite3.Connection, claim: Claim, adapter, *, now_utc: str
             ) -> DispatchOutcome:
    """Send one claimed attempt, applying expiry and disposition gates first.

    The expiry gate runs *here*, at dispatch, against the server clock -- not at
    submission and not by the device. A command that expired while it sat in the
    outbox must never leave: the world it was authorized for no longer exists.
    """
    require_utc_instant(now_utc, name='now_utc')
    command = claim.command

    # The caller's claim is only a snapshot. Resolve the durable command before
    # choosing a stop-adapter policy; a missing or contradictory environment
    # must not turn a connected stop into a weaker fixture/simulation lane.
    durable = get_command(conn, command.command_id)
    if durable is not None and durable.intent == 'pump_stop':
        from iot import f03_schema
        meta = conn.execute("SELECT environment FROM f03_ledger_meta "
                            "WHERE component='f03_command_ledger'").fetchone()
        env = meta[0] if meta else None
        if env not in ('fixture', 'sim', 'broker') or (
                env == 'fixture' and durable.environment != 'sim') or (
                env != 'fixture' and env != durable.environment):
            raise DispatchInterrupted('stop ledger deployment is missing or contradictory')
        # The isolated fixture is intentionally usable without a connected
        # lease. If an owned handle exists even there, check its assignment;
        # all non-fixture stop ledgers must have a live owned assignment.
        is_owned = (isinstance(conn, f03_schema.AdmittedLedger) or
                    id(conn) in f03_schema._LIVE_HANDLES)
        if env != 'fixture' or is_owned:
            try:
                holder = f03_schema.require_live_owned_handle(conn, consumer='stop dispatch')
            except Exception as exc:
                raise DispatchInterrupted('stop dispatch requires a live owned assignment') from exc
            if holder.assignment.environment != env:
                raise DispatchInterrupted('stop assignment contradicts durable ledger deployment')

    # --- Everything below up to the reservation is ONE transaction. ---------------
    #
    # The claim object is a caller-held snapshot, so nothing about it is trustworthy:
    # the owner token may be forged, the attempt may already have been sent, and an
    # earlier dispatch may have died after the adapter returned. All of that is
    # established here, against the durable row, BEFORE the adapter is reachable.
    #
    # A post-send UPDATE cannot serve this purpose. An interrupted send leaves the
    # attempt CLAIMED and indistinguishable from a fresh claim, so "mark SENT
    # afterwards" would happily send the same attempt twice.
    reservation = _reserve_for_send(conn, claim, now_utc)
    fresh = reservation.command
    if reservation.refusal is not None:
        return reservation.refusal

    try:
        # The broker-connected stop lane must not hand a reserved attempt to
        # an arbitrary caller-supplied effecting adapter. The only production
        # transport consumer is the F04 adapter, which still has its own closed
        # stop guard. Preserve the historical, inert F03 simulation sink by
        # invoking its concrete implementation, not an instance override.
        # Other environments retain their separately qualified F03 semantics.
        ledger_env = conn.execute(
            "SELECT environment FROM f03_ledger_meta WHERE component='f03_command_ledger'"
        ).fetchone()
        if fresh.intent == 'pump_stop' and ledger_env is not None and ledger_env[0] == 'broker':
            from iot.f04_gateway import _OutboxTransportAdapter
            if type(adapter) is SimulationDispatchAdapter:
                if (type(adapter.sent) is not list or type(adapter.attempts) is not int or
                        type(adapter.fail_next) is not int or type(adapter._crash_after_send) is not bool):
                    raise DispatchInterrupted('broker stop simulation sink is not inert')
                SimulationDispatchAdapter.send(adapter, command=fresh,
                                               attempt_no=claim.attempt_no, now_utc=now_utc)
            elif type(adapter) is _OutboxTransportAdapter:
                _OutboxTransportAdapter.send(adapter, command=fresh,
                                             attempt_no=claim.attempt_no, now_utc=now_utc)
            else:
                raise DispatchInterrupted('broker stop adapter is not an authorized consumer')
        else:
            adapter.send(command=fresh, attempt_no=claim.attempt_no, now_utc=now_utc)
    except DispatchInterrupted:
        # Adapter accepted, process "died". The attempt stays CLAIMED and no SENT
        # write happens: on restart this is reported as possibly-sent, never resent
        # automatically. We do not catch-and-continue; the caller must observe this.
        raise
    except DispatchFailure as exc:
        # The durable reason is the CATEGORY, not the exception text. Retry eligibility
        # is decided from this value, so it must be a code that means exactly one thing;
        # free-form prose is for the operator, and it lives in the dispatch history.
        # C03: an adapter may report that the outcome is UNKNOWN rather than refused. A
        # refusal positively establishes that nothing was transmitted; an unknown outcome
        # does not, so it must not inherit the refusal's retry eligibility by being
        # written under the refusal's reason code.
        reason = getattr(exc, 'reason_code', 'TRANSPORT_REFUSED')
        with transaction(conn):
            conn.execute(
                "UPDATE f03_command_outbox SET state='ABANDONED', "
                "failure_reason=? WHERE command_id=? AND attempt_no=? "
                "AND state='CLAIMED'",
                (reason, fresh.command_id, claim.attempt_no))
            _record_decision(conn, fresh.command_id, claim.attempt_no, now_utc,
                             'ABANDONED', reason, history=f'{reason}: {exc}')
        return DispatchOutcome(fresh.command_id, claim.attempt_no, 'failed', reason)

    # Adapter returned. Only now is SENT durable.
    with transaction(conn):
        cur = conn.execute(
            "UPDATE f03_command_outbox SET state='SENT', sent_at_utc=? "
            "WHERE command_id=? AND attempt_no=? AND state='CLAIMED'",
            (now_utc, fresh.command_id, claim.attempt_no))
        if cur.rowcount != 1:
            raise F03StateError('attempt was not claimed when marking SENT')
        _record_decision(conn, fresh.command_id, claim.attempt_no, now_utc,
                         'DISPATCH', 'SENT')
    return DispatchOutcome(fresh.command_id, claim.attempt_no, 'dispatched',
                           'SENT', sent_at_utc=now_utc)


def _abandon(conn, command_id, attempt_no, now_utc, reason):
    with transaction(conn):
        conn.execute(
            "UPDATE f03_command_outbox SET state='ABANDONED', failure_reason=? "
            "WHERE command_id=? AND attempt_no=? AND state IN ('PENDING','CLAIMED')",
            (reason, command_id, attempt_no))
        _record_decision(conn, command_id, attempt_no, now_utc, 'REFUSED', reason)


def _expire_and_abandon(conn, command_id, attempt_no, now_utc):
    from iot.f03_ledger import expire_command
    expire_command(conn, command_id, now_utc=now_utc)
    with transaction(conn):
        conn.execute(
            "UPDATE f03_command_outbox SET state='ABANDONED', "
            "failure_reason=COALESCE(failure_reason,'EXPIRED') "
            "WHERE command_id=? AND attempt_no=?", (command_id, attempt_no))
        _record_decision(conn, command_id, attempt_no, now_utc, 'REFUSED', 'EXPIRED')


# --------------------------------------------------------------------------- #
# Retry (an explicit decision, never automatic)
# --------------------------------------------------------------------------- #

#: Abandonment reasons that positively establish the send did not happen.
#:
#: ``TRANSPORT_REFUSED`` is set by ``dispatch`` only when the adapter raised
#: ``DispatchFailure`` -- the adapter is telling us it did not transmit. Every other
#: removal reason, including the reconciler's ``UNCERTAIN_RESOLVED_AS_ABANDONED``, is an
#: administrative close and proves nothing about delivery, so it is not eligible.
SAFE_RETRY_REASONS = frozenset({'TRANSPORT_REFUSED'})

#: Reasons an attempt was abandoned while its DOMAIN outcome is unresolved. These are
#: deliberately disjoint from ``SAFE_RETRY_REASONS``: a retry re-dispatches, and
#: re-dispatching a possibly-committed domain operation is the duplicate this whole path
#: exists to prevent. Resolution reads the domain's own durable event identity instead.
UNRESOLVED_REASONS = frozenset({'DOMAIN_OUTCOME_UNKNOWN'})

#: A command whose authorised runtime disagrees with the operation the domain actually
#: prepared. NOT retry-eligible, and deliberately not ``TRANSPORT_REFUSED``.
#:
#: The refusal is issued after the domain created an operation RECORD, so nothing was
#: transmitted only because the adapter declined to transmit it. Calling that
#: ``TRANSPORT_REFUSED`` would promise a safe retry that does not exist: the prepared
#: operation still holds the resource, and an honest retry with the corrected duration is
#: refused for holding one. Automating that retry would manufacture the duplicate this path
#: exists to prevent, so it stays a manual decision.
RUNTIME_AUTHORITY_MISMATCH = 'RUNTIME_AUTHORITY_MISMATCH'


def retry_attempt(conn: sqlite3.Connection, command_id: str, *, now_utc: str,
                  owner_token: str = 'retry') -> int:
    """Queue a NEW attempt for a command whose previous attempt did not send.

    Refused when the previous attempt is ``CLAIMED``: that is a *possibly sent*
    attempt, and queueing a second send without resolving it is exactly how an
    irreversible effect happens twice. The reconciler must decide, explicitly.
    """
    with transaction(conn):
        _clock.admit(conn, now_utc, operation='retry')
        command = get_command(conn, command_id)
        if command is None:
            raise F03StateError(f'unknown command: {command_id!r}')
        if command.disposition != 'AUTHORIZED':
            raise F03StateError(
                f'cannot retry a {command.disposition} command')
        # F04 simulation-stop policy permits no replacement or repeated send.
        # F03 cannot inspect the separate owner uncertainty store; even a
        # transport refusal must not manufacture a new stop attempt here.
        if command.intent == 'pump_stop':
            raise F03StateError('pump stop retry is not authorized')
        # ... and not an expired one: authority that lapsed does not come back by
        # queueing another send.
        if compare_instants(now_utc, command.expires_at_utc) >= 0:
            raise F03StateError('cannot retry after expiry')
        last = conn.execute(
            'SELECT attempt_no, state, reserved_at_utc, sent_at_utc, failure_reason '
            'FROM f03_command_outbox WHERE command_id=? '
            'ORDER BY attempt_no DESC LIMIT 1', (command_id,)).fetchone()

        if last is not None:
            attempt, state, reserved_at, sent_at, reason = last
            # Eligibility is a POSITIVE property, not the absence of one. The previous
            # version refused CLAIMED and allowed everything else, which quietly treated
            # administrative abandonment as proof that nothing was delivered. It is not:
            # an attempt can be abandoned *because* an uncertain result was closed by
            # hand, and re-sending it is how one effect becomes two.
            if sent_at is not None:
                raise F03StateError(
                    f'attempt {attempt} was sent; retrying would duplicate the effect')
            # A reservation means "we were about to send", not "we sent". The outcome
            # decides: an ABANDONED attempt whose reason positively establishes that the
            # adapter did not transmit is retryable even though it was reserved -- that
            # is the transport-failure path. Everything else that was reserved is
            # possibly sent. The order of these two checks is the whole distinction.
            if (reserved_at is not None and state != 'ABANDONED') or \
                    (reserved_at is not None
                     and last[4] not in SAFE_RETRY_REASONS):
                raise F03StateError(
                    f'attempt {attempt} carries a pre-send reservation and is possibly '
                    f'sent; resolve it explicitly before retrying')
            if state == 'CLAIMED':
                raise F03StateError(
                    f'attempt {attempt} is CLAIMED and possibly sent; '
                    f'resolve it before retrying')
            if state == 'SENT':
                raise F03StateError(
                    f'attempt {attempt} is SENT and awaiting evidence; '
                    f'retrying would duplicate the effect')
            if state == 'PENDING':
                raise F03StateError(
                    f'attempt {attempt} is PENDING and already carries a dispatch '
                    f'intent; dispatching it is the action, not queueing another')
            # The only state left is ABANDONED. Whether that is safe to retry depends on
            # WHY it was abandoned, which the reason code records.
            if reason not in SAFE_RETRY_REASONS:
                raise F03StateError(
                    f'attempt {attempt} was abandoned as {reason!r}, which does not '
                    f'establish that it did not send; retry is refused')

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
