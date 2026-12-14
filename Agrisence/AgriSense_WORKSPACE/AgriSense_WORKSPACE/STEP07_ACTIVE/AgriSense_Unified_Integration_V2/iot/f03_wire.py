"""F03 ↔ F01 contract bridge (A03).

F03 speaks an internal fixture vocabulary. F01 speaks an accepted wire vocabulary. They
are not the same words, and CP02 described the internal one as if it were the wire
contract without ever validating a mapping. This module is that mapping, and it exists
so the difference is explicit rather than assumed.

The vocabulary gap, concretely:

===========  =====================  ==================
concept      F03 internal           F01 wire (v2/v3)
===========  =====================  ==================
ACK status   ``accepted``/``failed``  ``received``/``rejected``
result       ``succeeded``           ``completed``
intent       ``pump_run``/``window_state``  ``run``/``set_state``
quality      ``qualified``/``unverified``  ``ok``/``good``/``fault``/``stale``/``unknown``
===========  =====================  ==================

Two rules this module follows, both from A03:

**F01 is not modified and not reimplemented.** Every wire message is validated by
``f01_contracts.validate_message`` and correlated by
``f01_contracts.correlate_command_claims``. Nothing here re-implements a parser, a
canonicaliser or a digest.

**The F01 content digest is the authority.** ``f03_contracts.command_digest`` hashes F03's
own submission record. That is a *different object* from the F01 wrapper digest, and CP02
was wrong to let the two be conflated. :func:`wire_command_digest` computes the F01
digest from validated wire bytes, and :func:`bind_wire_command` refuses unless the
correlation validator accepts the pair.
"""
from __future__ import annotations

from dataclasses import dataclass

import rfc8785

from iot import f01_contracts as F01
from iot.f03_contracts import F03ContractError, F03IdentityError

#: F03 internal ACK status -> F01 wire ACK status.
#:
#: A ``rejected`` ACK is NOT a successful acknowledgement. It is a receipt that says the
#: device refused the command, and it must not be classified as acceptance anywhere.
ACK_STATUS_TO_WIRE = {
    'accepted': 'received',
    'failed': 'rejected',
}
ACK_STATUS_FROM_WIRE = {v: k for k, v in ACK_STATUS_TO_WIRE.items()}

#: F03 internal result outcome -> F01 wire outcome.
RESULT_OUTCOME_TO_WIRE = {
    'succeeded': 'completed',
    'failed': 'failed',
    'unknown': 'unknown',
}
RESULT_OUTCOME_FROM_WIRE = {v: k for k, v in RESULT_OUTCOME_TO_WIRE.items()}

#: F03 intent -> (F01 resource_type, F01 wire intent).
INTENT_TO_WIRE = {
    'pump_run': ('pump', 'run'),
    'pump_stop': ('pump', 'stop'),
    'window_state': ('window', 'set_state'),
}
INTENT_FROM_WIRE = {(rt, wi): k for k, (rt, wi) in INTENT_TO_WIRE.items()}

#: F03 evidence quality -> F01 wire quality.
#:
#: Only ``ok`` and ``good`` count as qualified evidence. ``fault``, ``stale`` and
#: ``unknown`` are all unqualified, so they degrade the result verdict to
#: ``REPORTED_UNKNOWN`` rather than being promoted to a physical confirmation.
QUALITY_TO_WIRE = {
    'qualified': 'good',
    'unverified': 'unknown',
}
QUALIFIED_WIRE_QUALITIES = frozenset({'ok', 'good'})


class F03WireContractError(F03ContractError):
    """A wire message is valid F01 but not acceptable as F03 command evidence."""


def _reject(message: str) -> None:
    raise F03WireContractError(message)


def wire_command_digest(content: dict) -> str:
    """The F01 message content digest, computed exactly as F01 computes it.

    ``validate_message`` recomputes this over the RFC 8785 canonicalisation of
    ``content`` and compares it with the wrapper's ``sha256``. F03 must therefore never
    treat its own ``command_digest`` as this value.
    """
    import hashlib

    return hashlib.sha256(rfc8785.dumps(content)).hexdigest()


def command_wire_parameters(intent: str, parameters: dict) -> dict:
    """Project validated durable F03 parameters into the frozen F01 shape.

    Stop-target metadata is server-owned correlation, not a device parameter.
    Validate the entire durable shape before projecting so unknown fields never
    disappear silently. Other intents retain their strict parameter comparison.
    """
    from iot.f03_contracts import _require_parameters
    _require_parameters(intent, parameters)
    return {} if intent == 'pump_stop' else dict(parameters)


def build_wire_command(*, command_id: str, operation_id: str, operation_version: int,
                       resource_type: str, resource_key: str, intent: str,
                       parameters: dict, expires_at_utc: str, node_id: str,
                       boot_id: str, session_id: str, mode: str, environment: str,
                       sequence: int, event_id: str, binding_revision: int,
                       sent_at_utc: str,
                       protocol_version: str = F01.PROTOCOL_VERSION_V3) -> dict:
    """Assemble a complete F01 command message (wrapper + content).

    Defaults to **v3**, the controlling accepted integration contract. CP03 built v2 here,
    and Central's correction is right: v2 compatibility evidence is real but it is not v3
    integration, and a bridge defaulting to the older version silently pins every caller
    to it.

    The command bodies are byte-identical between v2 and v3 (``_body_v3`` delegates to
    ``_body_v2`` for ``kind='command'``), so what differs is the selected contract --
    which is exactly why the selection must be explicit and default to the controlling
    one rather than to whichever version happened to be written first.

    The wire intent comes from :data:`INTENT_TO_WIRE`, so an F03 intent that has no wire
    equivalent is refused here instead of being written as an unknown string that F01
    would later reject for a reason nobody can read.
    """
    if protocol_version not in (F01.PROTOCOL_VERSION_V2, F01.PROTOCOL_VERSION_V3):
        _reject(f'protocol_version {protocol_version!r} has no F01 command body')
    if intent not in INTENT_TO_WIRE:
        _reject(f'intent {intent!r} has no F01 wire equivalent')
    wire_type, wire_intent = INTENT_TO_WIRE[intent]
    if wire_type != resource_type:
        _reject(f'intent {intent!r} targets {wire_type}, not {resource_type!r}')
    content = {
        'protocol_version': protocol_version,
        'mode': mode,
        'environment': environment,
        'node_id': node_id,
        'boot_id': boot_id,
        'direction': 'down',
        'stream': 'command',
        'sequence': sequence,
        'event_id': event_id,
        'kind': 'command',
        'binding_revision': binding_revision,
        'sent_at': sent_at_utc,
        'body': {
            'command_id': command_id,
            'operation_id': operation_id,
            'operation_version': operation_version,
            'resource_type': resource_type,
            'resource_key': resource_key,
            'intent': wire_intent,
            'parameters': command_wire_parameters(intent, parameters),
            'expires_at': expires_at_utc,
        },
    }
    return {'session_id': session_id, 'content': content,
            'sha256': wire_command_digest(content)}


@dataclass(frozen=True)
class WireBinding:
    """What a validated wire command proves, and what it does not.

    ``wire_content_sha256`` is the F01 digest. ``f03_command_digest`` is F03's own
    submission digest. Keeping both on one object is deliberate: every caller has to
    choose, so the conflation CP02 made cannot recur silently.
    """
    wire_message: F01.ValidatedMessage
    wire_content_sha256: str
    command_id: str
    operation_id: str
    operation_version: int
    resource_type: str
    resource_key: str
    f03_intent: str

    @property
    def is_f03_digest_equivalent(self) -> bool:
        """Always False, structurally.

        F03's digest covers its submission record; F01's covers the wire wrapper. They
        are different preimages, so byte-equivalence is not claimed and no caller can
        accidentally read this property as permission to substitute one for the other.
        """
        return False


def bind_wire_command(raw: str | bytes, *, expected_deployment: F01.Deployment,
                      expected_session_id: str, expected_boot_id: str,
                      expected_node_id: str,
                      expected_protocol_version: str = F01.PROTOCOL_VERSION_V3
                      ) -> WireBinding:
    """Validate one F01 command and bind it to the identities F03 requires.

    Everything F01 itself establishes is delegated to F01: structural validity, the
    canonical digest, deployment and directional consistency. What is checked *here* is
    only the part F01 deliberately does not decide -- that this message is addressed to
    the session, boot and node F03 believes it is talking to.
    """
    try:
        message = F01.validate_message(
            raw, expected_deployment=expected_deployment,
            expected_protocol_version=expected_protocol_version)
    except F01.ContractRejected as exc:
        _reject(f'F01 rejected the command: {exc}')

    if message.kind != 'command':
        _reject(f'expected a command, got {message.kind!r}')
    if message.session_id != expected_session_id:
        _reject('command arrived on a different session than the command authority')
    if message.boot_id != expected_boot_id:
        _reject('command was addressed to a different device boot')
    if message.node_id != expected_node_id:
        _reject('command was addressed to a different node')

    body = message.body
    if not isinstance(body, F01.Command):
        _reject('validated command body is not a Command')
    wire_key = (body.resource.resource_type, body.intent)
    if wire_key not in INTENT_FROM_WIRE:
        _reject(f'unsupported wire intent {body.intent!r} for '
                f'{body.resource.resource_type!r}')
    return WireBinding(
        wire_message=message,
        wire_content_sha256=message.content_sha256,
        command_id=body.command_id,
        operation_id=body.operation_id,
        operation_version=body.operation_version,
        resource_type=body.resource.resource_type,
        resource_key=body.resource.resource_key,
        f03_intent=INTENT_FROM_WIRE[wire_key],
    )


def correlate_wire_ack(command_raw: str | bytes, ack_raw: str | bytes, *,
                       expected_deployment: F01.Deployment,
                       expected_protocol_version: str = F01.PROTOCOL_VERSION_V3
                       ) -> tuple[str, str, bool]:
    """Correlate an ACK to its command using F01's own validator.

    Returns ``(command_id, f03_status, is_success)``. ``is_success`` is True only for a
    ``received`` ACK; a ``rejected`` ACK is a receipt of refusal and is returned as
    ``failed`` with ``is_success=False`` so no caller can read it as acceptance.
    """
    try:
        command = F01.validate_message(
            command_raw, expected_deployment=expected_deployment,
            expected_protocol_version=expected_protocol_version)
        ack = F01.validate_message(
            ack_raw, expected_deployment=expected_deployment,
            expected_protocol_version=expected_protocol_version)
        F01.correlate_command_claims(command, ack)
    except F01.ContractRejected as exc:
        _reject(f'ACK does not correlate to the command: {exc}')

    body = ack.body
    if not isinstance(body, F01.CommandAck):
        _reject('validated ACK body is not a CommandAck')
    f03_status = ACK_STATUS_FROM_WIRE.get(body.status)
    if f03_status is None:
        _reject(f'unknown wire ACK status {body.status!r}')
    return body.command_id, f03_status, body.status == 'received'


def correlate_wire_result(command_raw: str | bytes, result_raw: str | bytes, *,
                          expected_deployment: F01.Deployment,
                          expected_protocol_version: str = F01.PROTOCOL_VERSION_V3
                          ) -> tuple[str, str, str]:
    """Correlate a result to its command using F01's own validator.

    Returns ``(command_id, f03_outcome, wire_quality)``. F01 also checks that the result
    resource matches the command resource and, on v3, that ``result_kind`` matches the
    command intent -- so cross-resource attribution is refused by F01 rather than by a
    rule re-implemented here.
    """
    try:
        command = F01.validate_message(
            command_raw, expected_deployment=expected_deployment,
            expected_protocol_version=expected_protocol_version)
        result = F01.validate_message(
            result_raw, expected_deployment=expected_deployment,
            expected_protocol_version=expected_protocol_version)
        F01.correlate_command_claims(command, result)
    except F01.ContractRejected as exc:
        _reject(f'result does not correlate to the command: {exc}')

    body = result.body
    if not isinstance(body, F01.CommandResult):
        _reject('validated result body is not a CommandResult')
    f03_outcome = RESULT_OUTCOME_FROM_WIRE.get(body.outcome)
    if f03_outcome is None:
        _reject(f'unknown wire outcome {body.outcome!r}')
    wire_quality = body.evidence.quality
    if wire_quality not in ('ok', 'good', 'fault', 'stale', 'unknown'):
        _reject(f'unknown wire evidence quality {wire_quality!r}')
    return body.command_id, f03_outcome, wire_quality


def is_qualified_wire_quality(wire_quality: str) -> bool:
    """Only ``ok`` and ``good`` count. Everything else degrades to REPORTED_UNKNOWN."""
    return wire_quality in QUALIFIED_WIRE_QUALITIES
