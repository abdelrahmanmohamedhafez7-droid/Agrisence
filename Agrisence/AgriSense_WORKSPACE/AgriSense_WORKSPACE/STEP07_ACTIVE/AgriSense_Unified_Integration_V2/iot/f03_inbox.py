"""F03 durable inbox: idempotent, order-independent receipt of ACK and result evidence.

The inbox is where the transport's weaknesses stop being F03's problem. MQTT gives
at-least-once, so duplicates are expected; it does not guarantee ordering across
commands, so late and early receipts are expected too. Neither may change the ledger's
answer.

The rules, and why each is not merely defensive:

  **Duplicate identification is by content, not by arrival.** ``receipt_id`` is derived
  from what the receipt *says* (command, digest, status/outcome) rather than from when
  it arrived. Two identical redeliveries are one receipt; a second receipt that says
  something *different* about the same command is a contradiction, and treating it as a
  duplicate would silently discard the contradiction.

  **Conflicting content is refused, and the original is preserved.** The primary key
  alone would make a conflicting insert a no-op -- quietly keeping the first answer and
  reporting success. That is the wrong outcome: a device that reports ``failed`` after
  reporting ``accepted`` is a fact an operator needs, not an insert to ignore.

  **Late ACK never resurrects.** An ACK that arrives after the command expired is
  retained as historical evidence and changes nothing. There is no code path from the
  inbox back to a dispatch decision.

  **ACK is receipt, never completion.** ``apply_ack`` records that the device received
  the command. Physical outcome comes only from qualified result evidence, and even
  then the ledger records the *reported* state -- it never asserts the window moved.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from iot.f03_contracts import (
    AcknowledgementIdentity, F03ContractError, F03IdentityError,
    ResultEvidenceIdentity,
    content_digest, require_utc_instant,
)
from iot import f03_clock as _clock
from iot.f03_ledger import CommandRecord, get_command, transaction


# --------------------------------------------------------------------------- #
# Result application
# --------------------------------------------------------------------------- #

#: Ledger-visible result verdicts. Deliberately *not* 'CONFIRMED': the ledger records
#: what the evidence said. Whether that constitutes physical confirmation is a
#: connected-domain question this checkpoint cannot answer.
RESULT_VERDICTS = ('REPORTED_SUCCEEDED', 'REPORTED_FAILED', 'REPORTED_UNKNOWN')


@dataclass(frozen=True)
class Applied:
    """Outcome of ingesting one receipt.

    ``duplicate``    identical receipt already present; nothing changed
    ``conflict``     same receipt identity, different content; original preserved
    ``applied``      recorded and applied
    ``recorded_historical``
                     recorded but intentionally did not change current state
                     (late ACK after expiry, or result for a terminal command)
    """
    receipt_id: str
    kind: str
    outcome: str
    reason: str
    command_id: str


def _now(now_utc: str) -> str:
    return require_utc_instant(now_utc, name='now_utc')


def _store(conn: sqlite3.Connection, *, receipt_id: str, kind: str,
           command_id: str, command_sha256: str, payload: dict,
           now_utc: str, applied: bool) -> None:
    body = json.dumps(payload, sort_keys=True, separators=(',', ':'))
    conn.execute(
        'INSERT INTO f03_operation_inbox '
        '(receipt_id, kind, command_id, command_sha256, payload_json, '
        ' payload_sha256, received_at_utc, applied) VALUES (?,?,?,?,?,?,?,?)',
        (receipt_id, kind, command_id, command_sha256, body,
         content_digest(payload), now_utc, 1 if applied else 0))


def _existing(conn: sqlite3.Connection, receipt_id: str):
    return conn.execute(
        'SELECT kind, command_id, command_sha256, payload_json, applied '
        'FROM f03_operation_inbox WHERE receipt_id=?', (receipt_id,)).fetchone()


def _revalidate_authority(conn, command, now_utc: str) -> tuple[bool, str]:
    """Decide whether the command still holds operational authority *now*.

    The stored disposition is not sufficient. A command can be past its expiry while the
    stored row still reads AUTHORIZED, because reconciliation has not run yet. Trusting
    the stored value would let a late ACK or a late result be classified as a live
    acknowledgement of a live command, and would let evidence arrive with authority that
    the clock has already withdrawn.

    Revalidating here makes receipt classification independent of reconciliation
    ordering, which is what A03 asks for. When the clock has passed the expiry, the
    ledger is moved to EXPIRED as a side effect so the two views agree afterwards.
    """
    from iot.f03_contracts import compare_instants
    if command.disposition not in ('AUTHORIZED', 'DESIRED'):
        return False, f'COMMAND_{command.disposition}'
    if compare_instants(now_utc, command.expires_at_utc) >= 0:
        from iot.f03_ledger import _transition
        _transition(conn, command.command_id, 'EXPIRED')
        return False, 'COMMAND_EXPIRED'
    return True, 'AUTHORIZED'


def _verify_correlation(conn: sqlite3.Connection, *, command_id: str,
                        command_sha256: str) -> CommandRecord:
    """Resolve the command and check the receipt is about *that* command.

    The digest check is what stops a receipt for a superseded or unrelated payload
    being applied to the current one. Two commands can share an operation; they cannot
    share a digest unless they are byte-identically the same command, which the
    request-identity rule makes impossible.
    """
    command = get_command(conn, command_id)
    if command is None:
        raise F03IdentityError(f'receipt references an unknown command: {command_id!r}')

    # C01: when a command has been issued on the wire, the identity a receipt is
    # correlated against is the digest that actually went on the wire. Correlating against
    # ``command.command_sha256`` alone was the substitution the connected boundary exists to
    # refuse: the local command identity is a different identity, and a receipt carrying it
    # must not be accepted merely because both sides are F03's own.
    #
    # A command with NO wire binding is the fixture path that CP02's accepted isolated
    # controls use. It stays available -- deliberately, and only here -- so those controls
    # keep their meaning. It cannot be used to reach the connected boundary, because
    # ``f03_connected.admit_connected_receipt`` refuses an unbound command before the inbox
    # is involved at all. The distinction is therefore structural rather than a flag.
    issued = conn.execute(
        'SELECT wire_sha256 FROM f03_command_ledger WHERE command_id=?',
        (command_id,)).fetchone()
    bound = None if issued is None else issued[0]
    if bound is None:
        if command.command_sha256 != command_sha256:
            raise F03IdentityError(
                'receipt digest does not match the command it claims to be about')
        return command
    if bound != command_sha256:
        if command_sha256 in (command.command_sha256, command.request_digest):
            raise F03IdentityError(
                'receipt carries a LOCAL digest where the issued F01 wire digest is '
                'required; the local identity is a different identity, not an alias')
        raise F03IdentityError(
            'receipt digest does not match the issued wire message it claims to be about')
    return command


# --------------------------------------------------------------------------- #
# ACK
# --------------------------------------------------------------------------- #

#: The F01 wire verdicts for an acknowledgement. ``received`` says the device took the
#: message; ``rejected`` says it refused it. Nothing else is a verdict.
ACK_RECEIVED = 'received'
ACK_REJECTED = 'rejected'


def apply_ack(conn: sqlite3.Connection, ack: AcknowledgementIdentity, *,
              now_utc: str) -> Applied:
    """Record an acknowledgement. Idempotent; never completes a command.

    A03: the verdict decides the classification. CP03 returned ``ACKNOWLEDGED`` for any
    live acknowledgement, so a ``rejected`` ACK -- the device explicitly refusing the
    command -- was recorded as a successful acknowledgement. That inverts the meaning of
    the only negative signal in the protocol: an operator reading the ledger would see the
    device confirm the command it had just declined.

    ``received`` -> ACKNOWLEDGED (receipt only; still not physical completion)
    ``rejected`` -> ACK_REJECTED     (a refusal observation, never success)

    Neither claims the operation happened. And a refusal does not cancel the command
    either: an ACK is evidence about the device's handling of the message, not about the
    physical resource, so the ledger records it and leaves the disposition alone.
    """
    receipt_id = ack.receipt_id
    payload = {
        'kind': 'ack', 'command_id': ack.command_id,
        'command_sha256': ack.command_sha256, 'status': ack.status,
        'stable_receipt_id': ack.stable_receipt_id,
    }
    if ack.status not in (ACK_RECEIVED, ACK_REJECTED):
        raise F03ContractError(
            f'ack.status {ack.status!r} is not an F01 acknowledgement verdict')
    with transaction(conn):
        # A02: receipt classification compares the instant against expiry, so the
        # instant must be admitted first. Otherwise a regressed clock could classify
        # evidence against authority the ledger has already moved past.
        _clock.admit(conn, now_utc, operation='ack')
        prior = _existing(conn, receipt_id)
        if prior is not None:
            stored = json.loads(prior[3])
            if stored != payload:
                return Applied(receipt_id, 'ack', 'conflict',
                               'CONFLICTING_RECEIPT_CONTENT', ack.command_id)
            return Applied(receipt_id, 'ack', 'duplicate',
                           'IDENTICAL_REPLAY', ack.command_id)

        command = _verify_correlation(
            conn, command_id=ack.command_id,
            command_sha256=ack.command_sha256)

        # A receipt for a command that is already terminal is still evidence -- it
        # simply must not change anything. In particular an expired command stays
        # expired; this is the "late ACK must not resurrect" rule. Authority is
        # revalidated against the clock rather than read from the stored disposition,
        # so an ACK arriving before reconciliation still cannot count as live.
        live, authority = _revalidate_authority(conn, command, now_utc)
        _store(conn, receipt_id=receipt_id, kind='ack',
               command_id=ack.command_id, command_sha256=ack.command_sha256,
               payload=payload, now_utc=now_utc, applied=live)
        if not live:
            # Historical evidence keeps its own verdict: a late *rejection* is still a
            # rejection. A late receipt is never a live acknowledgement either way, which
            # is what ``recorded_historical`` already says -- so only the negative verdict
            # needs a distinguishing suffix, and the historical reason for an ordinary
            # late ACK stays exactly what CP02 published.
            reason = (authority if ack.status == ACK_RECEIVED
                      else f'{authority}_{_verdict_outcome(ack.status)}')
            return Applied(receipt_id, 'ack', 'recorded_historical', reason,
                           ack.command_id)
        return Applied(receipt_id, 'ack', 'applied',
                       _verdict_outcome(ack.status), ack.command_id)


def _verdict_outcome(status: str) -> str:
    """Map a verdict to the ledger outcome word, keeping refusals visibly refusals."""
    return 'ACKNOWLEDGED' if status == ACK_RECEIVED else 'ACK_REJECTED'


# --------------------------------------------------------------------------- #
# Result evidence
# --------------------------------------------------------------------------- #

def _result_payload(result: ResultEvidenceIdentity) -> dict:
    """The durable record of what the device said.

    Version aware, for the same reason ``receipt_id`` is. A version-1 identity stores
    exactly the keys it always stored, so an inbox row written before this amendment
    still compares equal to a redelivery of the same legacy evidence. Only a version-2
    identity adds the D1 keys -- and those keys are part of its digest, so two receipts
    that differ in execution evidence have different ids AND different payloads, which
    is what makes the difference a conflict rather than a silent replay.
    """
    payload = {
        'kind': 'result', 'command_id': result.command_id,
        'command_sha256': result.command_sha256, 'outcome': result.outcome,
        'observed_at_utc': result.observed_at_utc,
        'source': result.evidence_source, 'quality': result.evidence_quality,
        'reported_state': result.reported_state,
        'provenance': result.provenance, 'synthetic': result.synthetic,
    }
    if result.evidence_version in (2, 3):
        payload['evidence_version'] = result.evidence_version
        payload['reported_quality'] = result.reported_quality
        payload['result_kind'] = result.result_kind
        payload['delivered_ml'] = result.delivered_ml
        payload['flow_ml_per_min'] = result.flow_ml_per_min
        payload['execution_duration_s'] = result.execution_duration_s
    if result.evidence_version == 3:
        # CP03: the authenticated evidence-kind distinction lives HERE, inside the
        # versioned payload of an ordinary kind='result' row. The schema's
        # CHECK(kind IN ('ack','result')) is deliberately untouched -- an operation
        # measurement IS a result, it is simply not a STATE result, and that difference
        # is carried where every reader can see it without a migration.
        payload['evidence_kind'] = result.evidence_kind
        payload['operation_id'] = result.operation_id
        payload['operation_version'] = result.operation_version
        payload['calibration_provenance'] = result.calibration_provenance
        payload['evidence_timestamp'] = result.evidence_timestamp
    return payload


def _logical_observation_key(payload: dict):
    """The identity of ONE device account of ONE run at ONE instant.

    Central's correction, adopted exactly: ``apply_result`` used to compare only
    ``receipt_id``, and different measurement content produces a different id -- so a
    changed measurement looked like a brand-new observation and was stored as a second
    applied effect. Different id was never proof of a legitimate new observation.

    The logical observation is therefore keyed on what makes two reports the SAME
    account: the command, the evidence kind, the resolved run, and the device's own
    evidence instant. Two reports agreeing on all four are the same observation, and any
    disagreement in their content is a contradiction rather than a second fact.

    ``observed_at_utc`` is the device's F01-validated evidence instant. The receipt's
    arrival time is never substituted for it: if the payload has no usable instant the
    key falls back to the identity that has one, and a missing instant cannot be
    manufactured from the clock.
    """
    return (
        payload.get('command_id'),
        payload.get('evidence_kind') or 'state_result',
        payload.get('operation_id'),
        # The evidence CLASS must be part of the key. A state-only result and a
        # measurement can share a command and a device instant and still be two
        # different, legitimate accounts -- the state result says "it reported
        # running", the measurement says "it delivered 40 ml". Collapsing them made a
        # first-ever measurement look like a contradiction of the state result, which
        # is wrong: they are not competing accounts of the same quantity.
        payload.get('result_kind'),
        payload.get('observed_at_utc'),
    )


def apply_result(conn: sqlite3.Connection, result: ResultEvidenceIdentity, *,
                 now_utc: str) -> Applied:
    """Record qualified result evidence. Idempotent; records, does not confirm.

    Ordering: a result may arrive before its ACK, because the transport does not order
    across messages. It is accepted and recorded in that case -- refusing it would
    lose evidence the device genuinely produced -- but the ledger's disposition is not
    advanced past AUTHORIZED on result evidence alone.
    """
    receipt_id = result.receipt_id
    payload = _result_payload(result)
    with transaction(conn):
        _clock.admit(conn, now_utc, operation='result')
        prior = _existing(conn, receipt_id)
        if prior is not None:
            stored = json.loads(prior[3])
            if stored != payload:
                return Applied(receipt_id, 'result', 'conflict',
                               'CONFLICTING_RECEIPT_CONTENT', result.command_id)
            return Applied(receipt_id, 'result', 'duplicate',
                           'IDENTICAL_REPLAY', result.command_id)

        # CP03: different receipt_id is NOT proof of a new observation.
        #
        # Central's correction: content-keyed identity means altered measurement content
        # yields a DIFFERENT id, so the check above cannot see it and the altered report
        # would be stored as a second applied effect. The logical observation is what
        # decides. If this command already holds an account of the same run at the same
        # device instant with different content, that is a contradiction, and a
        # contradiction must stay visible rather than become a second fact.
        #
        # The earlier row is left exactly as it is. Nothing is overwritten, and no second
        # durable effect is created.
        observation = _logical_observation_key(payload)
        for row in conn.execute(
                'SELECT receipt_id, payload_json FROM f03_operation_inbox '
                ' WHERE command_id=? AND kind=? ORDER BY receipt_id',
                (result.command_id, 'result')).fetchall():
            stored = json.loads(row[1])
            if _logical_observation_key(stored) != observation:
                continue
            if stored != payload:
                return Applied(row[0], 'result', 'conflict',
                               'CONFLICTING_LOGICAL_OBSERVATION', result.command_id)
            return Applied(row[0], 'result', 'duplicate',
                           'IDENTICAL_REPLAY', result.command_id)

        command = _verify_correlation(
            conn, command_id=result.command_id,
            command_sha256=result.command_sha256)

        live, _authority = _revalidate_authority(conn, command, now_utc)
        _store(conn, receipt_id=receipt_id, kind='result',
               command_id=result.command_id,
               command_sha256=result.command_sha256,
               payload=payload, now_utc=now_utc, applied=live)
        if not live:
            return Applied(receipt_id, 'result', 'recorded_historical',
                           f'COMMAND_{command.disposition}', result.command_id)
        return Applied(receipt_id, 'result', 'applied',
                       _verdict_for(result), result.command_id)


def _verdict_for(result: ResultEvidenceIdentity) -> str:
    """Map a reported outcome to a ledger verdict without overclaiming.

    ``reported_state`` is echoed, never inferred. An evidence quality that does not
    qualify as independent leaves the verdict at REPORTED_UNKNOWN even when the device
    claims success -- CP01/D03's rule that an unqualified result is not promotion.
    """
    if result.evidence_quality != 'qualified':
        return 'REPORTED_UNKNOWN'
    # Preserve the receipt's raw outcome and identity.  F01 uses 'completed'
    # where F03's internal vocabulary uses 'succeeded'; interpret the wire
    # vocabulary only at the verdict boundary, not while storing or hashing it.
    from iot.f03_wire import RESULT_OUTCOME_FROM_WIRE
    outcome = RESULT_OUTCOME_FROM_WIRE.get(result.outcome, result.outcome)
    if outcome == 'succeeded':
        return 'REPORTED_SUCCEEDED'
    if outcome == 'failed':
        return 'REPORTED_FAILED'
    return 'REPORTED_UNKNOWN'


# --------------------------------------------------------------------------- #
# Reads
# --------------------------------------------------------------------------- #

def receipts_for(conn: sqlite3.Connection, command_id: str) -> list[tuple]:
    return [tuple(r) for r in conn.execute(
        'SELECT receipt_id, kind, command_sha256, payload_json, received_at_utc, '
        '       applied FROM f03_operation_inbox WHERE command_id=? '
        'ORDER BY kind, receipt_id', (command_id,)).fetchall()]


def receipt_count(conn: sqlite3.Connection, command_id: str) -> int:
    return int(conn.execute(
        'SELECT COUNT(*) FROM f03_operation_inbox WHERE command_id=?',
        (command_id,)).fetchone()[0])


def has_ack(conn: sqlite3.Connection, command_id: str) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM f03_operation_inbox WHERE command_id=? AND kind='ack' "
        "LIMIT 1", (command_id,)).fetchone())


def latest_result_verdict(conn: sqlite3.Connection, command_id: str) -> str | None:
    """Most recent applied result verdict, by observed instant.

    Deliberately by ``observed_at_utc`` from the payload rather than by arrival: a
    stale result that the transport delivered late must not override a newer
    observation, which is the same ordering error A02 fixed in the F02-C read path.
    """
    rows = conn.execute(
        "SELECT payload_json FROM f03_operation_inbox "
        "WHERE command_id=? AND kind='result' AND applied=1", (command_id,)).fetchall()
    if not rows:
        return None
    from iot.f03_contracts import instant_sort_key
    best = None
    for (body,) in rows:
        payload = json.loads(body)
        key = instant_sort_key(payload['observed_at_utc'])
        if best is None or key > best[0]:
            best = (key, payload)
    result = ResultEvidenceIdentity(
        command_id=best[1]['command_id'], command_sha256=best[1]['command_sha256'],
        outcome=best[1]['outcome'], observed_at_utc=best[1]['observed_at_utc'],
        evidence_source=best[1]['source'], evidence_quality=best[1]['quality'],
        reported_state=best[1].get('reported_state'),
        provenance=best[1]['provenance'], synthetic=best[1].get('synthetic'))
    return _verdict_for(result)
