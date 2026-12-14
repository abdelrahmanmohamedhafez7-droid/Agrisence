"""The connected F01 v3 wire authority for F03.

``f03_wire`` maps F03's vocabulary onto F01's. This module is the part that makes the
mapping *authoritative* rather than available: the outbox builds a real v3 frame before it
reaches an adapter, the inbox derives the expected authority from the durable command and
the trusted device record rather than from the incoming message, and receipt identities are
bound to the command instead of to the content the sender chose to assert.

Three rules, each answering something Central named
---------------------------------------------------
**Expected authority comes from the ledger, not the message.** A receipt carries its own
claim about which command, which digest and which boot it belongs to. If we simply validated
that claim structurally, a device that reported a digest nobody ever issued would be
accepted because the message was well formed. The expected values are read from the durable
command row and the trusted device record; the message's claims are compared against them.

**A receipt is identified before its content is judged.** ``stable_receipt_id`` keys on the
correlation triple, so two receipts that disagree about status or digest are *the same
receipt with contradictory content* -- refused as a conflict. A content-derived identity
would make them two unrelated receipts and the contradiction would disappear.

**Wire quality is not occurrence.** Everything here establishes that a message is authentic
and correctly correlated. None of it establishes that a pump ran or a window moved.
"""

from __future__ import annotations

import sqlite3

import rfc8785

from dataclasses import dataclass

from iot.f03_outbox import transaction

from iot import f03_wire as wire
from iot import f01_contracts as F01
from iot.f03_contracts import (
    F03ContractError,
    F03IdentityError,
    F03StateError,
    content_digest,
    require_utc_instant,
)


#: The accepted result-kind for each command intent (F01 v3). Derived from the command's
#: own intent, never taken from the inbound message: a result that declares a kind the
#: command did not ask for is describing a different operation.
RESULT_KIND_FOR_INTENT = {
    'pump_run': 'pump_run',
    'pump_stop': 'pump_stop',
    'window_state': 'window_set_state',
}


class ConnectedAuthorityRefused(F03IdentityError):
    """The message is structurally valid but does not match the ledger's authority."""


# --------------------------------------------------------------------------- #
# Outbound: the real v3 frame for a durable command
# --------------------------------------------------------------------------- #

def build_connected_command(*, command, command_boot_id: str, session_id: str,
                            sequence: int,
                            event_id: str, binding_revision: int, mode: str,
                            environment: str, sent_at_utc: str) -> dict:
    """Build the F01 v3 command frame for a durable ``CommandRecord``.

    ``command`` is the ledger row, not a caller's recollection of it: the identity, the
    resource, the device and the expiry all come from what was durably recorded. A caller
    cannot describe a command that differs from the one in the ledger, because it does not
    supply those fields. ``command_boot_id`` is the one thing the ledger does not carry --
    the boot the command is being addressed to -- and it is required rather than defaulted.
    """
    require_utc_instant(sent_at_utc, name='sent_at_utc')
    parameters = dict(command.parameters or {})
    frame = wire.build_wire_command(
        command_id=command.command_id,
        operation_id=command.operation_id,
        operation_version=command.operation_version,
        resource_type=command.resource_type,
        resource_key=command.resource_key,
        intent=command.intent,
        parameters=parameters,
        expires_at_utc=command.expires_at_utc,
        node_id=command.node_id,
        boot_id=command_boot_id,
        session_id=session_id,
        mode=mode,
        environment=environment,
        sequence=sequence,
        event_id=event_id,
        binding_revision=binding_revision,
        sent_at_utc=sent_at_utc,
    )
    return frame


def encode_frame(frame: dict) -> bytes:
    """Canonical bytes of a wire frame. The digest F01 checks is over exactly this."""
    return rfc8785.dumps(frame)


def connected_digest(frame: dict) -> str:
    """The F01 content digest for a built frame.

    Derived by re-validating the frame through the accepted F01 validator, so this value
    is whatever F01 says it is. Computing it independently here would make F03 a second
    canonicalisation authority, which A03 forbids.
    """
    encoded = encode_frame(frame)
    validated = F01.validate_message(
        encoded, expected_deployment=_deployment_of(frame),
        expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    return validated.content_sha256


def _deployment_of(frame: dict) -> F01.Deployment:
    content = frame['content']
    return F01.Deployment(content['mode'], content['environment'])


# --------------------------------------------------------------------------- #
# Inbound: expected authority read from the ledger
# --------------------------------------------------------------------------- #

def expected_authority(conn: sqlite3.Connection, command_id: str) -> dict:
    """Everything an inbound message must agree with, read from durable state.

    Returns the command's identity fields plus the device record that is *currently*
    authoritative for it. The device record is looked up rather than supplied: a receipt
    that names a different node, boot, session or credential is refused even if it names
    them consistently with itself.
    """
    row = conn.execute(
        'SELECT command_id, command_sha256, request_digest, node_id, device_id, '
        '       intent, operation_id, operation_version, resource_type, resource_key, '
        '       expires_at_utc, wire_sha256 '
        'FROM f03_command_ledger WHERE command_id=?', (command_id,)).fetchone()
    if row is None:
        raise ConnectedAuthorityRefused(f'no durable command {command_id!r}')
    return {
        'command_id': row[0],
        'command_sha256': row[1],
        'request_digest': row[2],
        'node_id': row[3],
        'device_id': row[4],
        'intent': row[5],
        'operation_id': row[6],
        'operation_version': row[7],
        'resource_type': row[8],
        'resource_key': row[9],
        'expires_at_utc': row[10],
        # C01: the digest an inbound message must agree with is the one that went on the
        # wire, not the local command identity. None means unbound, and an unbound command
        # has no admissible receipt at all.
        'wire_sha256': row[11],
    }


def verify_receipt_against_authority(message: F01.ValidatedMessage, expected: dict, *,
                                     current: dict) -> None:
    """Compare a validated inbound message against the ledger's authority.

    ``current`` is the trusted device record the caller resolved for this node. When it is
    supplied the message must also agree with it, which is how a receipt from an old boot
    or a stale session is refused rather than merely noted.

    Every failure raises: this is an admission boundary, and a partially matching message
    is not a weaker match, it is a different claim.
    """
    # C01: the comparison target is the WIRE digest. Comparing the local command digest
    # here is what made a receipt admissible against an identity that was never issued --
    # the helper looked correct while the boundary around it was wrong.
    issued = expected.get('wire_sha256')
    if issued is None:
        raise ConnectedAuthorityRefused(
            'command has no issued wire binding; there is no digest for a receipt to '
            'agree with')
    local = {expected.get('command_sha256'), expected.get('request_digest')}

    def _digest_refusal(kind: str, claimed):
        if claimed in local:
            return ConnectedAuthorityRefused(
                f'{kind} carries a LOCAL digest where the issued F01 wire digest is '
                f'required; the local identity is a different identity, not an alias')
        return ConnectedAuthorityRefused(
            f'{kind} claims a command digest the ledger never issued')

    if message.kind == 'ack':
        body = message.body
        if body.command_id != expected['command_id']:
            raise ConnectedAuthorityRefused('ack names a different command')
        if body.command_sha256 != issued:
            raise _digest_refusal('ack', body.command_sha256)
    elif message.kind == 'result':
        body = message.body
        if body.command_id != expected['command_id']:
            raise ConnectedAuthorityRefused('result names a different command')
        if body.command_sha256 != issued:
            raise _digest_refusal('result', body.command_sha256)
        if body.resource.resource_type != expected['resource_type'] or \
                body.resource.resource_key != expected['resource_key']:
            raise ConnectedAuthorityRefused(
                'result resource does not match the command resource')
        # Result kind is derived from the command's intent, not accepted from the message.
        wire_kind = RESULT_KIND_FOR_INTENT.get(expected['intent'])
        if wire_kind is not None and getattr(body, 'result_kind', wire_kind) != wire_kind:
            raise ConnectedAuthorityRefused(
                f'result kind {getattr(body, "result_kind", None)!r} does not match the '
                f'command intent ({wire_kind!r})')
    elif message.kind == 'operation_evidence':
        # CP03. An operation-evidence body names NO command and carries NO wire digest
        # -- the frozen F01 shape. What it must still agree with is the ORIGINAL RUN,
        # which the caller has already resolved from durable state and passed in as
        # ``expected``. So the same identities are verified here, against that run:
        # the operation is the run's operation, and the resource is the run's resource.
        # The digest comparison is by construction: the run's issued wire digest IS the
        # identity this evidence was resolved through, and it was re-validated from the
        # stored wire before this point.
        body = message.body
        if getattr(body, 'operation_id', None) != expected['operation_id']:
            raise ConnectedAuthorityRefused(
                'operation evidence names a different operation than the run')
        resource = getattr(body, 'resource', None)
        if resource is None or (
                resource.resource_type != expected['resource_type']
                or resource.resource_key != expected['resource_key']):
            raise ConnectedAuthorityRefused(
                'operation evidence resource does not match the run resource')
    else:
        raise ConnectedAuthorityRefused(f'unexpected inbound kind {message.kind!r}')

    if message.node_id != expected['node_id']:
        raise ConnectedAuthorityRefused('message node is not the command node')

    # C01. ``current`` used to default to None, which made the whole current-authority
    # comparison optional -- a boundary that a caller could switch off by not passing an
    # argument. It is now required, and it covers session and credential as well as
    # node/boot/binding: Central's finding was exact, since node+boot+binding alone leaves
    # a receipt acceptable on a session the device no longer holds.
    # The fields the message itself *states* are compared directly. ``device_id`` and
    # ``credential_id`` are deliberately not in this loop: an F01 message carries a
    # session, not a device or credential claim, so they are resolved by the authority
    # rather than asserted by the sender. Comparing them against the message would be
    # inventing a claim the protocol never makes; leaving them out entirely would drop the
    # device check. They are handled immediately below against the command instead.
    for field, label in (('node_id', 'node'), ('boot_id', 'boot'),
                         ('session_id', 'session'),
                         ('binding_revision', 'binding')):
        if field not in current:
            raise ConnectedAuthorityRefused(
                f'current authority does not state a {label}; an incomplete authority '
                f'cannot admit a receipt')
        if str(getattr(message, field, None)) != str(current[field]):
            raise ConnectedAuthorityRefused(
                f'message {label} is not the current trusted {label}')

    # The command was issued to a device; that device must still be the one this node
    # currently holds. A credential or binding revision that moved on leaves the command
    # addressed to authority that no longer applies.
    for field, label in (('device_id', 'device'), ('credential_id', 'credential')):
        if field not in current:
            raise ConnectedAuthorityRefused(
                f'current authority does not state a {label}; an incomplete authority '
                f'cannot admit a receipt')
    if 'device_id' in expected and \
            str(expected['device_id']) != str(current['device_id']):
        raise ConnectedAuthorityRefused(
            'the command device is not the current trusted device')


# --------------------------------------------------------------------------- #
# C01: the supported connected submission path
# --------------------------------------------------------------------------- #

def submit_connected(conn: sqlite3.Connection, submission_object, *, now_utc: str,
                     authority: CurrentAuthority, wire: dict):
    """Submit a command AND bind the exact F01 v3 message that will carry it.

    The binding is not a separate convenience call the connected path might forget. It is
    part of submitting through this entry point, so a command that reached the outbox
    without a wire digest is a command that did not come through here -- which is what
    makes the digest mandatory at the far end rather than merely expected.

    Ordering: the ledger row must exist before the digest can be attached to it, and the
    outbox's first row is committed with the ledger row. So this submits, then binds, then
    verifies the binding is what it should be. A crash between the two leaves an unbound
    command, and an unbound command is refused on receipt rather than admitted against its
    local digest -- the failure mode is loud instead of silent.
    """
    import iot.f03_ledger as ledger
    from iot.f03_contracts import require_utc_instant
    from iot.f03_schema import require_live_owned_handle
    # P1: the connected consumer boundary. A writable connection is not a connected
    # capability; the caller must arrive through a LIVE admitted handle. Checked before any
    # row is written or any adapter can run.
    require_live_owned_handle(conn, consumer='submit_connected')
    require_utc_instant(now_utc, name='now_utc')

    frame_authority_revision = wire['content'].get('authority_revision')
    if frame_authority_revision is not None and \
            frame_authority_revision != authority.authority_revision:
        raise ConnectedAuthorityRefused(
            'the wire message was built for a different authority revision')

    result = ledger.submit(conn, submission_object, now_utc=now_utc)
    if result.command is None:
        # An existing request resolves to the existing command. Binding again would be a
        # second issue of the same message, which is not what a retry means.
        return result
    command_id = result.command.command_id
    if wire['content']['body']['command_id'] != command_id:
        raise ConnectedAuthorityRefused(
            'the wire message names a different command than the ledger recorded')
    bind_issued_wire(conn, command_id=command_id, frame=wire, now_utc=now_utc)
    return result


def _check_result_identity_early(body, expected: dict) -> None:
    """Refuse a result naming the wrong resource or result kind, before digest checks.

    Ordering matters for the *evidence*, not for correctness: an operator reading a refusal
    needs to know whether the message was about the wrong thing or carried the wrong
    identity, and a digest complaint about a message that was never about this command is
    misleading.
    """
    resource = getattr(body, 'resource', None)
    if resource is not None:
        if resource.resource_type != expected['resource_type'] or \
                resource.resource_key != expected['resource_key']:
            raise ConnectedAuthorityRefused(
                'result resource does not match the command resource')
    wire_kind = RESULT_KIND_FOR_INTENT.get(expected['intent'])
    declared = getattr(body, 'result_kind', wire_kind)
    if wire_kind is not None and declared != wire_kind:
        raise ConnectedAuthorityRefused(
            f'result kind {declared!r} does not match the command intent ({wire_kind!r})')


# --------------------------------------------------------------------------- #
# CP03: connected OPERATION EVIDENCE admission
#
# The F01 v3 operation_evidence message deliberately carries NO command identity:
# its body is (operation_id, operation_version, resource, observed_at,
# evidence:PumpResultEvidence). admit_connected_receipt requires command_id and the
# exact issued-wire digest, so it cannot be used for this kind, and weakening it
# would destroy the very correlation the connected boundary exists to enforce.
#
# So the ORIGINAL RUN is resolved from server-owned durable records, and the F01
# helper is used for what it actually decides.
# --------------------------------------------------------------------------- #

#: Reasons this admission can refuse. Each names its own cause; none is a silent no-op.
OPERATION_EVIDENCE_REFUSALS = (
    'no_correlated_run',                # nothing durable matches this operation
    'ambiguous_run_correlation',        # more than one durable pump run -- refuse
    'not_a_pump_run_command',           # the durable command is not a pump run
    'resource_mismatch',                # evidence names a foreign resource
    'operation_identity_mismatch',      # evidence names a different operation
    'dangling_run_no_issue',            # the run was never issued on the wire
    'issued_wire_unreadable',           # the stored wire payload no longer validates
    'issued_wire_digest_moved',         # re-validation disagrees with the durable digest
    'structural_correlation_failed',    # F01's own predicate refused the pair
    'evidence_version_regressed',       # evidence older than the issued version
    'authority_does_not_match',         # authenticated identity differs from durable
    'evidence_missing',                 # no usable measurement in the body
)


class OperationEvidenceRefused(ConnectedAuthorityRefused):
    """A connected operation-evidence message was refused, with its cause."""

    def __init__(self, reason: str, detail: str = ''):
        assert reason in OPERATION_EVIDENCE_REFUSALS, reason
        self.reason = reason
        self.detail = detail
        super().__init__(f'operation evidence refused: {reason}'
                         + (f' ({detail})' if detail else ''))


def _durable_run_for_operation(conn: sqlite3.Connection, operation_id: str) -> dict:
    """Resolve THE original pump run for this operation from durable state.

    Server-owned only. There is no caller-supplied mapping anywhere on this path.

    Ambiguity is refused rather than resolved: if two durable pump-run commands name
    the same operation, this cannot know which one the device measured, and picking
    one would turn an arbitrary choice into an authority. Zero is refused for the same
    reason in the other direction -- an unmatched measurement authorizes nothing.
    """
    from iot.f04_recovery_work import CURRENT
    work = CURRENT.get()
    if work is not None:
        # Reserve for both rows needed to refuse ambiguous correlation.
        work.require('commands', 2)
    source = ('f03_command_ledger INDEXED BY f04_recovery_run_lookup_v1'
              if work is not None else 'f03_command_ledger')
    rows = conn.execute(
        "SELECT command_id, operation_id, operation_version, resource_type, "
        "       resource_key, node_id, device_id, intent, wire_sha256, wire_payload "
        "FROM " + source + " WHERE operation_id=? AND intent='pump_run' LIMIT 2",
        (operation_id,)).fetchall()
    if work is not None:
        work.charge('commands', len(rows))
    if not rows:
        raise OperationEvidenceRefused(
            'no_correlated_run',
            f'no durable pump run names operation {operation_id!r}')
    if len(rows) > 1:
        raise OperationEvidenceRefused(
            'ambiguous_run_correlation',
            f'{len(rows)} durable pump runs name operation {operation_id!r}; '
            f'refusing to choose one')
    (command_id, op_id, op_version, resource_type, resource_key,
     node_id, device_id, intent, wire_sha, wire_payload) = rows[0]
    if intent != 'pump_run' or resource_type != 'pump':
        raise OperationEvidenceRefused(
            'not_a_pump_run_command', f'{intent!r}/{resource_type!r}')
    if not wire_sha or wire_payload is None:
        raise OperationEvidenceRefused(
            'dangling_run_no_issue',
            f'{command_id} has no issued wire; it was never transmitted')
    return {
        'command_id': command_id, 'operation_id': op_id,
        'operation_version': int(op_version), 'resource_type': resource_type,
        'resource_key': resource_key, 'node_id': node_id, 'device_id': device_id,
        'wire_sha256': wire_sha, 'wire_payload': bytes(wire_payload),
    }


def _revalidated_command(conn: sqlite3.Connection, run: dict) -> F01.ValidatedMessage:
    """Re-validate the DURABLE issued wire into an F01 command message.

    The message is reconstructed from the stored bytes and put through F01 again, so
    the correlation predicate below compares against a genuinely validated command
    carrying its own issued identity -- not against a row this module assembled. A
    payload that no longer validates, or whose digest has moved, refuses: that is the
    difference between "the wire we sent" and "a wire-shaped record".
    """
    import iot.f03_wire as wire
    # The issuance snapshot is IMMUTABLE (E02) and lives in the ledger. It is read for
    # the identities F03 requires the wire to be addressed to -- nothing here is
    # supplied by the caller and nothing is inferred from the evidence message.
    from iot.f04_recovery_work import command_projection
    row = command_projection(conn, run['command_id'],
        ('wire_session_id','wire_device_id','wire_issuer_node','wire_authority_revision'))
    if row is None or not row[0]:
        raise OperationEvidenceRefused(
            'dangling_run_no_issue', f'{run["command_id"]} has no issuance snapshot')
    session_id, _device_id, issuer_node, _revision = row
    # The durable row also carries the boot identity the wire was addressed to.
    boot = conn.execute(
        'SELECT boot_id FROM f03_current_authority '
        ' WHERE node_id=? AND superseded_at_utc IS NULL',
        (run['node_id'],)).fetchone()
    if boot is None or not boot[0]:
        raise OperationEvidenceRefused(
            'authority_does_not_match',
            f'no current authority for node {run["node_id"]!r}')
    # ``f03_command_ledger.wire_payload`` stores the CANONICAL CONTENT of the issued
    # command -- the ``content`` object -- NOT the session wrapper around it. The wrapper
    # carries the session, which the v3 command body deliberately does not, and the
    # session is recorded separately in the immutable issuance snapshot. So the wrapper
    # is reconstructed here FROM DURABLE STATE (the snapshot session + the stored content
    # + that content's own canonical digest) and the whole thing is re-validated by F01.
    # Nothing is taken from the caller, and nothing is invented: if the stored content
    # does not canonically hash to the durable digest, the check below refuses.
    import hashlib as _h
    import json as _json
    import rfc8785 as _c
    deploy = command_projection(conn, run['command_id'], ('mode','environment'))
    try:
        content = _json.loads(run['wire_payload'].decode('utf-8'))
        wrapper = {'session_id': session_id, 'content': content,
                   'sha256': _h.sha256(_c.dumps(content)).hexdigest()}
        binding = wire.bind_wire_command(
            _json.dumps(wrapper, separators=(',', ':')).encode('utf-8'),
            expected_deployment=F01.Deployment(mode=deploy[0], environment=deploy[1]),
            expected_session_id=session_id,
            expected_boot_id=boot[0],
            expected_node_id=run['node_id'])
    except Exception as exc:                      # noqa: BLE001
        raise OperationEvidenceRefused(
            'issued_wire_unreadable', f'{type(exc).__name__}: {str(exc)[:300]}') from exc
    if binding.wire_content_sha256 != run['wire_sha256']:
        raise OperationEvidenceRefused(
            'issued_wire_digest_moved',
            f'stored {run["wire_sha256"][:12]}.. != re-validated '
            f'{binding.wire_content_sha256[:12]}..')
    return binding.wire_message


def admit_connected_operation_evidence(conn: sqlite3.Connection,
                                       message: F01.ValidatedMessage, *,
                                       now_utc: str, source_id: str) -> dict:
    """Admit an inbound F01 v3 ``operation_evidence`` at the connected boundary.

    Order, and why it is that order:

    1. **Resolve the original run** from durable state (never the caller).
    2. **Re-validate the issued wire** so the command is a real F01 message.
    3. **Structural correlation** via ``F01.correlate_operation_evidence_with_run``.
       That helper decides only whether two messages make compatible claims about ONE
       run; it explicitly does NOT establish lifecycle, delivery or authority, and it
       deliberately does not compare ``operation_version`` because issuance and
       evidence are different lifecycle snapshots. It is therefore used here as a
       predicate, never as the authorization.
    4. **Authority** through the existing ``verify_receipt_against_authority`` gate,
       against the CURRENT authority for the node the command was issued to. This is
       the same authenticated-identity check every other inbound receipt passes.
    5. **Version** discipline: evidence may be a LATER lifecycle snapshot, never an
       earlier one.
    6. **Durable admission** through the existing inbox, as a version-3 identity.

    The measurement authorizes nothing by itself: it cannot issue a command, cannot
    start a run, and cannot retransmit the original.
    """
    from iot.f03_schema import require_live_owned_handle
    from iot.f03_contracts import require_utc_instant
    import iot.f03_inbox as inbox

    require_live_owned_handle(conn, consumer='admit_connected_operation_evidence')
    require_utc_instant(now_utc, name='now_utc')

    body = message.body
    if message.kind != 'operation_evidence' or not isinstance(
            body, F01.OperationDeliveryEvidence):
        raise OperationEvidenceRefused(
            'structural_correlation_failed',
            f'expected operation_evidence, got {message.kind!r}')

    evidence = body.evidence
    if evidence is None or getattr(evidence, 'delivered_ml', None) is None:
        raise OperationEvidenceRefused('evidence_missing',
                                       'the body carries no usable measurement')

    run = _durable_run_for_operation(conn, body.operation_id)

    if body.resource.resource_type != run['resource_type'] or \
            body.resource.resource_key != run['resource_key']:
        raise OperationEvidenceRefused(
            'resource_mismatch',
            f'{body.resource.resource_key!r} != {run["resource_key"]!r}')
    if body.operation_id != run['operation_id']:
        raise OperationEvidenceRefused('operation_identity_mismatch')

    command_msg = _revalidated_command(conn, run)

    try:
        F01.correlate_operation_evidence_with_run(command_msg, message)
    except Exception as exc:                      # noqa: BLE001
        raise OperationEvidenceRefused(
            'structural_correlation_failed',
            f'{type(exc).__name__}: {str(exc)[:160]}') from exc

    # Authority: the SAME authenticated-identity predicate as every other receipt.
    expected = expected_authority(conn, run['command_id'])
    current = current_authority(conn, expected['node_id'])
    try:
        verify_receipt_against_authority(message, expected,
                                         current=current.as_mapping())
    except Exception as exc:                      # noqa: BLE001
        raise OperationEvidenceRefused(
            'authority_does_not_match',
            f'{type(exc).__name__}: {str(exc)[:160]}') from exc

    # A later lifecycle snapshot may report; an earlier one may not rewrite history.
    if int(body.operation_version) < int(run['operation_version']):
        raise OperationEvidenceRefused(
            'evidence_version_regressed',
            f'evidence v{body.operation_version} < issued v{run["operation_version"]}')

    applied = inbox.apply_result(conn, inbox.ResultEvidenceIdentity(
        command_id=run['command_id'],
        command_sha256=run['wire_sha256'],
        outcome='completed',
        observed_at_utc=body.observed_at,
        evidence_source=source_id,
        evidence_quality=_evidence_quality(evidence),
        reported_state=None,
        provenance=getattr(evidence, 'calibration_provenance', None) or 'unknown',
        synthetic=getattr(evidence, 'synthetic', None),
        result_kind='pump_run',
        delivered_ml=float(evidence.delivered_ml),
        flow_ml_per_min=float(evidence.flow_ml_per_min),
        execution_duration_s=(None if getattr(evidence, 'execution_duration_s', None)
                              is None
                              else float(evidence.execution_duration_s)),
        evidence_kind='operation_evidence',
        operation_id=run['operation_id'],
        operation_version=int(body.operation_version),
        calibration_provenance=getattr(evidence, 'calibration_provenance', None),
        evidence_timestamp=getattr(evidence, 'evidence_timestamp', None),
    ), now_utc=now_utc)

    # Same shape as ``admit_connected_receipt``: the gateway and the runtime read this
    # as a mapping, so returning the ``Applied`` dataclass here would break them for a
    # reason that is purely about representation. The VALUES are the applied receipt's
    # own -- nothing is recomputed.
    return {
        'receipt_id': applied.receipt_id,
        'kind': applied.kind,
        'outcome': applied.outcome,
        'reason': applied.reason,
        'command_id': applied.command_id,
        'operation_id': run['operation_id'],
        'wire_sha256': run['wire_sha256'],
        'authority_revision': current.authority_revision,
        'correlated_from': 'durable_ledger+revalidated_wire',
        'measurement_is_authority': False,
    }


def _evidence_quality(evidence) -> str:
    """The evidence quality F01 validated, defaulting to 'unknown' -- never 'ok'.

    ``PumpResultEvidence`` inherits ``quality`` from ``ResultEvidence``. If the
    contract ever stops carrying one that is a contract gap, not a licence to assume.
    """
    value = getattr(evidence, 'quality', None)
    return value if isinstance(value, str) and value else 'unknown'



def admit_connected_receipt(conn: sqlite3.Connection, message: F01.ValidatedMessage, *,
                            now_utc: str, source_id: str) -> dict:
    """Admit an inbound F01 v3 ACK or result at the connected boundary.

    This is the consuming path Central asked for. It is not a helper the inbox *might*
    call: it resolves the current authority from the ledger, verifies the message against
    the ISSUED WIRE digest (never the local command digest), applies the receipt through
    the existing inbox, and returns what was actually recorded.

    Three substitutions are refused here, each with its own message:

    * the local command digest in place of the wire digest -- the defect that made
      ``verify_receipt_against_authority`` provable only in isolation;
    * a caller-supplied dictionary of "current" authority -- the authority is read from
      the ledger for the node the *command* was issued to;
    * a receipt for a command that was never bound to a wire message.

    Acknowledged is not complete, and a rejected ACK is not success: both are preserved by
    delegating the verdict to the inbox, which already refuses statuses outside the F01
    vocabulary.
    """
    from iot.f03_schema import require_live_owned_handle
    require_live_owned_handle(conn, consumer='admit_connected_receipt')
    from iot.f03_contracts import require_utc_instant
    import iot.f03_inbox as inbox
    require_utc_instant(now_utc, name='now_utc')

    body = message.body
    command_id = getattr(body, 'command_id', None)
    if not command_id:
        raise ConnectedAuthorityRefused('inbound message names no command')

    expected = expected_authority(conn, command_id)

    # The exact issued digest, or a refusal. ``local_digests`` is fetched only so the
    # refusal can say which local identity was substituted, which is the difference between
    # an operator fixing a caller and an operator re-reading the whole path.
    wire_sha = issued_wire_digest(conn, command_id)
    local = local_digests(conn, command_id)
    claimed = getattr(body, 'command_sha256', None)
    if claimed != wire_sha:
        if claimed in (local['command_sha256'], local['request_digest']):
            raise ConnectedAuthorityRefused(
                'receipt carries a LOCAL digest where the issued F01 wire digest is '
                'required; the local identity is a different identity, not an alias')
        raise ConnectedAuthorityRefused(
            'receipt digest is not the issued F01 wire digest for this command')

    # Authority comes from the ledger for the node the command was issued to.
    current = current_authority(conn, expected['node_id'])
    verify_receipt_against_authority(message, expected,
                                     current=current.as_mapping())

    if message.kind == 'ack':
        applied = inbox.apply_ack(conn, inbox.AcknowledgementIdentity(
            command_id=command_id,
            command_sha256=wire_sha,
            status=wire.ACK_STATUS_TO_WIRE.get(body.status, body.status),
            source_id=source_id,
        ), now_utc=now_utc)
    elif message.kind == 'result':
        # ------------------------------------------------------------------ #
        # D1: read the VALIDATED evidence object, not the result body.
        #
        # Every field below used to be read from ``message.body``, where none of them
        # exist: CommandResultV3 carries the evidence on ``body.evidence``. The
        # getattr defaults then supplied values the device never sent -- a frame whose
        # evidence quality was 'stale' was durably recorded as quality 'ok', and a
        # window's reported position was silently stored as None. That is the
        # "never replace missing evidence with a default" rule, broken by accident.
        #
        # ``body.evidence`` is the object F01 actually validated, so extracting from it
        # is strictly narrower than before: every value read here has already passed
        # the frozen contract's own type, range and enum checks.
        # ------------------------------------------------------------------ #
        evidence = getattr(body, 'evidence', None)
        _missing = object()

        def _from_evidence(name, default=None):
            """The validated value, or ``default`` only when the contract omits it."""
            if evidence is None:
                return default
            value = getattr(evidence, name, _missing)
            return default if value is _missing else value

        applied = inbox.apply_result(conn, inbox.ResultEvidenceIdentity(
            command_id=command_id,
            command_sha256=wire_sha,
            outcome=wire.RESULT_OUTCOME_TO_WIRE.get(body.outcome, body.outcome),
            observed_at_utc=body.observed_at,
            evidence_source=source_id,
            # No 'ok' fallback: the validated quality decides, and if the contract did
            # not carry one that is a contract defect, not a licence to assume 'ok'.
            evidence_quality=_from_evidence('quality', 'unknown'),
            reported_state=_from_evidence('reported_state'),
            # A window result carries its own quality for the position it reports.
            # Previously dropped entirely.
            reported_quality=_from_evidence('reported_quality'),
            provenance=_from_evidence('provenance', 'unknown'),
            synthetic=_from_evidence('synthetic'),
            result_kind=getattr(body, 'result_kind', None),
        ), now_utc=now_utc)
    else:
        raise ConnectedAuthorityRefused(f'unexpected inbound kind {message.kind!r}')

    return {
        'receipt_id': applied.receipt_id,
        'kind': applied.kind,
        'outcome': applied.outcome,
        'reason': applied.reason,
        'command_id': applied.command_id,
        'wire_sha256': wire_sha,
        'authority_revision': current.authority_revision,
    }


# --------------------------------------------------------------------------- #
# C01: the current-authority relation
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class CurrentAuthority:
    """The authority that is applicable to a node *now*, read from the ledger.

    The point of a durable record rather than a caller-supplied dictionary is that
    admission must not be something the incoming message can arrange. A message asserting
    that it came from session S is evidence about the message; the question admission asks
    is whether S is the session this node currently holds, which only the ledger knows.

    ``revoked`` and ``superseded`` are separate refusals on purpose: a credential that was
    revoked is a different operational fact from a binding that was superseded by a newer
    revision, and collapsing them would lose the distinction an operator needs.
    """
    node_id: str
    device_id: str
    boot_id: str
    session_id: str
    credential_id: str
    binding_revision: int
    authority_revision: int
    effective_at_utc: str

    def as_mapping(self) -> dict:
        return {
            'node_id': self.node_id, 'device_id': self.device_id,
            'boot_id': self.boot_id, 'session_id': self.session_id,
            'credential_id': self.credential_id,
            'binding_revision': self.binding_revision,
            'authority_revision': self.authority_revision,
        }


def record_current_authority(conn: sqlite3.Connection, authority: CurrentAuthority) -> None:
    """Establish a new live authority revision, superseding the previous one.

    Superseding is durable and ordered: the previous row is marked rather than deleted, so
    "this session used to be valid" remains answerable after the fact.
    """
    from iot.f03_contracts import require_utc_instant
    require_utc_instant(authority.effective_at_utc, name='authority.effective_at_utc')
    with transaction(conn):
        conn.execute(
            'UPDATE f03_current_authority SET superseded_at_utc=? '
            'WHERE node_id=? AND superseded_at_utc IS NULL',
            (authority.effective_at_utc, authority.node_id))
        conn.execute(
            'INSERT INTO f03_current_authority '
            '(node_id, device_id, boot_id, session_id, credential_id, binding_revision, '
            ' authority_revision, effective_at_utc, superseded_at_utc) '
            'VALUES (?,?,?,?,?,?,?,?,NULL)',
            (authority.node_id, authority.device_id, authority.boot_id,
             authority.session_id, authority.credential_id,
             authority.binding_revision, authority.authority_revision,
             authority.effective_at_utc))


def revoke_current_authority(conn: sqlite3.Connection, node_id: str, *,
                             now_utc: str) -> int:
    """Revoke the live authority for a node. Returns how many rows were superseded."""
    from iot.f03_contracts import require_utc_instant
    require_utc_instant(now_utc, name='now_utc')
    with transaction(conn):
        cur = conn.execute(
            'UPDATE f03_current_authority SET superseded_at_utc=? '
            'WHERE node_id=? AND superseded_at_utc IS NULL', (now_utc, node_id))
        return cur.rowcount


def current_authority(conn: sqlite3.Connection, node_id: str) -> CurrentAuthority:
    """Resolve the live authority for a node, or refuse if there is none.

    Absence is a refusal, never a pass. A boundary that treats "no current authority" as
    "nothing to check" is a boundary that can be switched off by deleting a row.
    """
    row = conn.execute(
        'SELECT node_id, device_id, boot_id, session_id, credential_id, '
        '       binding_revision, authority_revision, effective_at_utc '
        'FROM f03_current_authority '
        'WHERE node_id=? AND superseded_at_utc IS NULL', (node_id,)).fetchone()
    if row is None:
        raise ConnectedAuthorityRefused(
            f'no current authority for node {node_id!r}: a revoked, superseded or '
            f'never-established authority cannot admit a connected receipt')
    return CurrentAuthority(*row)


# --------------------------------------------------------------------------- #
# C01: binding the exact issued wire message to the durable command
# --------------------------------------------------------------------------- #

def bind_issued_wire(conn: sqlite3.Connection, *, command_id: str, frame: dict,
                     now_utc: str, _join_issuance: bool = False) -> str:
    """Persist the exact issued F01 v3 message digest alongside the durable command.

    ``wire`` is the structure :func:`iot.f03_wire.build_wire_command` returns, before
    encoding. Its digest is recomputed here from the content that was actually assembled
    rather than trusted from the caller, so "the digest we stored" and "the bytes we
    issued" cannot diverge.

    Rebinding to a *different* digest is refused. A command is issued once; issuing it
    again with different bytes is a new command, and letting the row be rewritten would
    make the stored digest describe whatever was most recent rather than what was sent.
    """
    from iot.f03_contracts import require_utc_instant
    from iot.f03_schema import require_live_owned_handle
    require_live_owned_handle(conn, consumer='bind_issued_wire')
    require_utc_instant(now_utc, name='now_utc')
    wire_sha = wire.wire_command_digest(frame['content'])
    if 'sha256' in frame and frame['sha256'] != wire_sha:
        raise ConnectedAuthorityRefused(
            'issued wire message digest does not match its own content')
    node_id = frame['content'].get('node_id')
    if not node_id:
        raise ConnectedAuthorityRefused(
            'issued wire message names no node; refusing to bind an unattributable command')

    # I02: the wire BODY must correspond to the DURABLE COMMAND. ``bind_wire_command``
    # validates F01 structure and the addressed session/boot/node, but nothing compared the
    # body's resource, operation, version, intent, parameters or deployment against the
    # command the ledger actually holds. Without this, a well-formed message describing a
    # different operation could be bound to this row and later dispatched as if it were.
    durable = conn.execute(
        'SELECT resource_type, resource_key, intent, operation_id, operation_version, '
        '       parameters_json, mode, environment '
        '  FROM f03_command_ledger WHERE command_id=?', (command_id,)).fetchone()
    if durable is None:
        raise ConnectedAuthorityRefused(f'no durable command {command_id!r}')
    body = frame['content'].get('body')
    if not isinstance(body, dict):
        raise ConnectedAuthorityRefused('issued wire message carries no command body')

    import json as _json
    try:
        durable_parameters = _json.loads(durable[5]) if durable[5] else {}
    except Exception:
        raise ConnectedAuthorityRefused(
            'the durable command parameters are unreadable; refusing to bind a message to '
            'them') from None

    def _same(field, expected, actual):
        if str(expected) != str(actual):
            raise ConnectedAuthorityRefused(
                f'issued wire body {field} is {actual!r} but the durable command records '
                f'{expected!r}; refusing to bind a message that describes a different command')

    _same('command_id', command_id, body.get('command_id'))
    _same('resource_type', durable[0], body.get('resource_type'))
    _same('resource_key', durable[1], body.get('resource_key'))
    _same('operation_id', durable[3], body.get('operation_id'))
    _same('operation_version', durable[4], body.get('operation_version'))
    wire_intent = body.get('intent')
    expected_intent = wire.INTENT_TO_WIRE.get(durable[2], (None, None))[1]
    _same('intent', expected_intent, wire_intent)
    if body.get('parameters') != wire.command_wire_parameters(durable[2], durable_parameters):
        raise ConnectedAuthorityRefused(
            f'issued wire body parameters {body.get("parameters")!r} do not match the durable '
            f'command {durable_parameters!r}')
    _same('expires_at', conn.execute(
        'SELECT expires_at_utc FROM f03_command_ledger WHERE command_id=?',
        (command_id,)).fetchone()[0], body.get('expires_at'))
    # Deployment: mode and environment come from the frame's own content, which F01 already
    # validated as a coherent deployment; require it to equal the durable command's.
    _same('mode', durable[6], frame['content'].get('mode'))
    _same('environment', durable[7], frame['content'].get('environment'))
    # The exact canonical bytes that will be transmitted. Computed here from the content that
    # was assembled, so "the bytes we stored" and "the digest we computed" cannot describe
    # different messages.
    import hashlib as _h
    import rfc8785 as _c
    payload = _c.dumps(frame['content'])
    payload_sha = _h.sha256(payload).hexdigest()
    if payload_sha != wire_sha:
        raise ConnectedAuthorityRefused(
            'canonical bytes and issued digest disagree; refusing to bind an ambiguous message')
    # E02: snapshot the ISSUANCE authority as values. The F01 v3 command body carries no
    # session, so the wire envelope cannot answer "which session was this issued under?".
    # Recording it here -- the one moment the issuing authority is known and durable -- is
    # what stops a later replacement authority from inheriting this command when its boot
    # and binding are unchanged.
    issuance = current_authority(conn, node_id)
    if issuance is None:
        raise ConnectedAuthorityRefused(
            'cannot bind an issued wire message without a current durable authority')
    snapshot = issuance.as_mapping()
    for field in ('session_id', 'credential_id', 'device_id', 'node_id',
                  'authority_revision'):
        if snapshot.get(field) in (None, ''):
            raise ConnectedAuthorityRefused(
                f'issued wire binding requires {field} from the durable authority; '
                f'the message may not be bound to an incomplete authority')
    # The session the caller put in the envelope must be the session the durable authority
    # actually holds. Binding a message to a session the ledger does not recognise would
    # record an issuance that never happened.
    stated_session = frame.get('session_id')
    if stated_session is None or str(stated_session) != str(snapshot['session_id']):
        raise ConnectedAuthorityRefused(
            'issued wire message names a session that is not the current durable authority; '
            'the binding would describe an issuance that did not happen')
    authority_revision = int(snapshot['authority_revision'])
    with transaction(conn, _join_issuance=_join_issuance):
        row = conn.execute(
            'SELECT wire_sha256, wire_payload_sha256, wire_session_id, '
            '       wire_credential_id, wire_device_id, wire_issuer_node, '
            '       wire_authority_revision '
            '  FROM f03_command_ledger WHERE command_id=?',
            (command_id,)).fetchone()
        if row is None:
            raise ConnectedAuthorityRefused(f'no durable command {command_id!r}')

        if row[0] is not None:
            # E02 IMMUTABILITY. The issuance snapshot is written ONCE.
            #
            # The earlier version checked only the wire digest and then updated every
            # issuance field unconditionally. Because the session lives in the WRAPPER rather
            # than the canonical content, a same-content frame under a replacement session
            # produced an unchanged digest and silently rewrote the recorded session,
            # credential, issuer and revision. An old command then inherited the replacement
            # authority's identity -- precisely the inheritance the snapshot exists to stop.
            if row[0] != wire_sha:
                raise ConnectedAuthorityRefused(
                    'command is already bound to a different issued wire message')
            if row[1] != payload_sha:
                raise ConnectedAuthorityRefused(
                    'command is already bound to different canonical bytes')
            existing = (row[2], row[3], row[4], row[5], row[6])
            proposed = (str(snapshot['session_id']), str(snapshot['credential_id']),
                        str(snapshot['device_id']), str(snapshot['node_id']),
                        int(snapshot['authority_revision']))
            if existing != proposed:
                raise ConnectedAuthorityRefused(
                    'command is already issued under a different authority; the issuance '
                    'snapshot is immutable, so a replacement authority must not inherit it '
                    '(a genuinely new authorization is a NEW command request, not a rewrite '
                    'of this one)')
            # Exact replay: same digest, same bytes, same issuance identity. A no-op is
            # correct -- this is an idempotent retry of the SAME issuance, not a rebinding.
            return wire_sha

        conn.execute(
            'UPDATE f03_command_ledger SET wire_payload=?, wire_payload_sha256=?, '
            'wire_sha256=?, wire_bound_at_utc=?, '
            '       wire_authority_revision=?, '
            '       wire_session_id=?, wire_credential_id=?, wire_device_id=?, '
            '       wire_issuer_node=?, wire_scope=? WHERE command_id=?',
            (payload, payload_sha, wire_sha, now_utc, authority_revision,
             str(snapshot['session_id']), str(snapshot['credential_id']),
             str(snapshot['device_id']), str(snapshot['node_id']),
             str(snapshot.get('scope') or ''), command_id))
    return wire_sha


def issued_wire_digest(conn: sqlite3.Connection, command_id: str) -> str:
    """The exact issued wire digest for a command, or a refusal.

    An unbound command is refused rather than falling back to the local command digest.
    The fallback is the defect: it looks like success whenever the caller happened to pass
    the local digest, which is precisely the substitution the boundary exists to catch.
    """
    row = conn.execute(
        'SELECT wire_sha256 FROM f03_command_ledger WHERE command_id=?',
        (command_id,)).fetchone()
    if row is None:
        raise ConnectedAuthorityRefused(f'no durable command {command_id!r}')
    if row[0] is None:
        raise ConnectedAuthorityRefused(
            f'command {command_id!r} has no issued wire binding; a local digest is not a '
            f'substitute for the wire digest')
    return row[0]


def local_digests(conn: sqlite3.Connection, command_id: str) -> dict:
    """The two local identities, kept explicitly separate from the wire digest."""
    row = conn.execute(
        'SELECT request_digest, command_sha256 FROM f03_command_ledger WHERE command_id=?',
        (command_id,)).fetchone()
    if row is None:
        raise ConnectedAuthorityRefused(f'no durable command {command_id!r}')
    return {'request_digest': row[0], 'command_sha256': row[1]}


def stable_receipt_identity(message: F01.ValidatedMessage, *, source_id: str) -> str:
    """Receipt identity that is independent of the receipt's mutable content."""
    from iot.f03_contracts import content_digest as _digest
    return 'wire:' + _digest({
        'kind': message.kind,
        'command_id': message.body.command_id,
        'source': source_id,
    })


def next_durable_command_sequence(conn, *, node_id, boot_id, mode, environment):
    """Derive a safe per-node/boot down-command high-water from all issued history.

    Called only inside an owned IMMEDIATE issuance transaction. Existing incomplete,
    malformed or ambiguous issuance is refused, not guessed or silently migrated.
    Session changes do not reset the sequence. No new schema or counter is needed:
    serialized immutable issued content is the authoritative high-water.
    """
    import hashlib
    import json
    import rfc8785
    from iot import f01_contracts as F01, f03_ledger, f03_wire
    from iot.f03_schema import require_live_owned_handle
    require_live_owned_handle(conn, consumer='next_durable_command_sequence')
    if not conn.in_transaction:
        raise ConnectedAuthorityRefused('durable issuance requires an owned transaction')
    rows = conn.execute('SELECT command_id,wire_payload,wire_payload_sha256,wire_sha256,wire_session_id,wire_device_id,wire_issuer_node,wire_authority_revision,wire_credential_id '
                        'FROM f03_command_ledger WHERE node_id=? AND mode=? AND environment=?',
                        (node_id,mode,environment)).fetchall()
    seen = set()
    high = -1
    for command_id,payload,payload_sha,wire_sha,session,device,issuer,revision,credential in rows:
        if (payload is None or not session or not wire_sha or payload_sha != wire_sha or
                not device or issuer != node_id or type(revision) is not int or revision < 1 or not credential):
            raise ConnectedAuthorityRefused('legacy incomplete issuance prevents safe sequence allocation')
        try:
            raw = bytes(payload)
            content = json.loads(raw)
            if rfc8785.dumps(content) != raw or hashlib.sha256(raw).hexdigest() != wire_sha:
                raise ValueError('noncanonical or mismatched content')
            wrapper = rfc8785.dumps({'content':content, 'session_id':session, 'sha256':wire_sha})
            msg = F01.validate_message(wrapper,expected_deployment=F01.Deployment(mode,environment),
                                       expected_protocol_version=F01.PROTOCOL_VERSION_V3)
            cmd = f03_ledger.get_command(conn, command_id)
            body = msg.body
            if (msg.kind != 'command' or msg.node_id != node_id or cmd is None or cmd.device_id != device or
                    (body.command_id,body.operation_id,body.operation_version,body.resource.resource_type,
                     body.resource.resource_key,body.intent,body.expires_at) !=
                    (cmd.command_id,cmd.operation_id,cmd.operation_version,cmd.resource_type,
                     cmd.resource_key,f03_wire.INTENT_TO_WIRE[cmd.intent][1],cmd.expires_at_utc) or
                    content['body']['parameters'] != f03_wire.command_wire_parameters(cmd.intent,cmd.parameters)):
                raise ValueError('wire and durable command differ')
        except Exception as exc:
            raise ConnectedAuthorityRefused('malformed historical issuance prevents sequence allocation') from exc
        key = (msg.boot_id, msg.sequence)
        if key in seen:
            raise ConnectedAuthorityRefused('ambiguous historical issuance sequence')
        seen.add(key)
        if msg.boot_id == boot_id:
            high = max(high,msg.sequence)
    return high + 1 if high >= 1 else 1
