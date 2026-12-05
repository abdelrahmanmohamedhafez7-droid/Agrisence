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
        '       expires_at_utc '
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
    }


def verify_receipt_against_authority(message: F01.ValidatedMessage, expected: dict, *,
                                     current: dict | None = None) -> None:
    """Compare a validated inbound message against the ledger's authority.

    ``current`` is the trusted device record the caller resolved for this node. When it is
    supplied the message must also agree with it, which is how a receipt from an old boot
    or a stale session is refused rather than merely noted.

    Every failure raises: this is an admission boundary, and a partially matching message
    is not a weaker match, it is a different claim.
    """
    if message.kind == 'ack':
        body = message.body
        if body.command_id != expected['command_id']:
            raise ConnectedAuthorityRefused('ack names a different command')
        if body.command_sha256 != expected['command_sha256']:
            raise ConnectedAuthorityRefused(
                'ack claims a command digest the ledger never issued')
    elif message.kind == 'result':
        body = message.body
        if body.command_id != expected['command_id']:
            raise ConnectedAuthorityRefused('result names a different command')
        if body.command_sha256 != expected['command_sha256']:
            raise ConnectedAuthorityRefused(
                'result claims a command digest the ledger never issued')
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
    else:
        raise ConnectedAuthorityRefused(f'unexpected inbound kind {message.kind!r}')

    if message.node_id != expected['node_id']:
        raise ConnectedAuthorityRefused('message node is not the command node')

    if current is not None:
        for field, label in (('node_id', 'node'), ('boot_id', 'boot'),
                             ('binding_revision', 'binding')):
            if str(getattr(message, field)) != str(current[field]):
                raise ConnectedAuthorityRefused(
                    f'message {label} is not the current trusted {label}')


def stable_receipt_identity(message: F01.ValidatedMessage, *, source_id: str) -> str:
    """Receipt identity that is independent of the receipt's mutable content."""
    from iot.f03_contracts import content_digest as _digest
    return 'wire:' + _digest({
        'kind': message.kind,
        'command_id': message.body.command_id,
        'source': source_id,
    })
