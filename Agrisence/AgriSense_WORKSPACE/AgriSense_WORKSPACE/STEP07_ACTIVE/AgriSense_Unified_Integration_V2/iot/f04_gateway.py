"""F04 gateway core: the boundary between a transport and the frozen F02/F03 work.

WHAT THIS MODULE DOES NOT DO
----------------------------
It does not authorize anything. It does not own durable state. It does not
implement a second ledger, a second rule engine or a second domain state machine.
It does not write to an F02- or F03-owned table.

Every message it accepts goes through the *actual* frozen boundary:

* inbound telemetry/heartbeat -> ``SimulationExecutor.submit_ingest`` ->
  ``IngressSession.accept`` -> ``f02_ingest._consume`` (durable authority, replay,
  scope, persistence), all inside the managed lease owned by that executor;
* inbound ACK/result -> F02 receipt authority (below), then
  ``f03_connected.admit_connected_receipt`` on a live admitted F03 handle;
* outbound command -> ``f03_connected.submit_connected`` / ``build_connected_command``
  / ``bind_issued_wire``, then ``f03_outbox`` claims and dispatches through the
  transport port.

WHERE THE AUTHORITY ACTUALLY LIVES
----------------------------------
F02 authority is resolved by ``f02_ingest._load_authority`` inside the ingress
transaction, against the durable session/boot/credential/binding/node/tenant/
deployment rows, using the principal this gateway derived from the transport's
authenticated channel. The gateway cannot see, supply or override that verdict.

F03 authority is resolved by ``f03_connected.current_authority`` from the ledger.
The gateway records it with ``record_current_authority`` when F02 tells it the
session is current; it never passes a caller-supplied authority dictionary.

RECEIPT AUTHORITY (CP01-R1 correction)
--------------------------------------
The F03 ledger's current authority is necessary but NOT sufficient for an inbound
receipt. It says which device the *command* was issued to; it does not say who is
speaking now. Before CP01-R1 the gateway admitted any ACK whose wire digest matched,
regardless of which principal delivered it -- so a principal with no F02 authority
over the command's node could acknowledge another device's command, durably.

``_revalidate_receipt_authority`` closes that with the supported F02 entry points
only (``SimulationExecutor.authorize_session`` -> ``Sessions.authorize_session``),
which resolve, inside their own managed transaction, the principal -> active
credential -> active node -> tenant -> deployment -> active binding -> active
session chain and return a ``SessionAuthority``. The gateway then requires that
snapshot to agree, field by field, with the ledger's expectation for the command.

The two stores are distinct and there is no cross-store transaction. The
linearization boundary is stated in ``_revalidate_receipt_authority``: the F02
snapshot is taken before F03 consumption, a *second* F02 snapshot is taken after,
and the receipt is refused unless both agree. That turns "authority changed
between check and consumption" from an unobservable race into a refuseable one.

CROSS-STORE HONESTY
-------------------
The F02 managed database and the F03 ledger are separately owned stores. There is
no atomic transaction spanning them and this module does not pretend otherwise.
What it does instead:

1. F02 admission happens first and is the *only* way a session becomes current;
2. the F03 authority record is written afterwards, and if that write fails the
   message is reported refused with the F03 stage — the F02 side already happened
   and is reported as having happened;
3. the gateway never infers an F03 fact from an F02 fact or vice versa.

That is explicit revalidation plus fail-closed refusal, not distributed atomicity.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from iot import f01_contracts as F01
from iot.f02_b23_executor import IngressBytes, SimulationExecutor
from iot.f04_principal import derive_f02_principal
from iot.f04_stages import (
    F02_REASON_TO_STAGE,
    GatewayRefused,
    GatewayRefusal,
    PreflightObservation,
    StartupRefused,
)
from iot.f04_transport import (
    AuthenticatedPrincipalContext,
    OutboundFrame,
    TransportDelivery,
    TransportError,
    TransportPort,
    TransportRefused,
)


#: The profile the domain layer needs in order to produce any scientific verdict.
#: A transport negative must never pass because this file failed to load.
REQUIRED_PROFILE = 'profiles_dynamic_draft.json'


# --------------------------------------------------------------------------- #
# C1: F02 receipt-authority revalidation (the CP01-R1 correction)
# --------------------------------------------------------------------------- #
#: Every field of the F02 session-authority snapshot that the ledger's expectation
#: for a command must agree with. Named once and reused, because a second slightly
#: different copy of an authority rule is how two boundaries drift apart.
_RECEIPT_AUTHORITY_FIELDS = (
    ('node_id', 'node_id', 'node'),
    ('session_id', 'session_id', 'session'),
    ('boot_id', 'boot_id', 'boot'),
    ('binding_revision', 'binding_revision', 'binding'),
)


@dataclass(frozen=True)
class ReceiptAuthoritySnapshot:
    """The F02 authority facts the gateway established for one receipt.

    Deliberately only what the supported F02 boundary actually returned. There is no
    invented field and no caller-supplied value; ``evidence()`` is what a control
    asserts against.
    """

    node_id: str
    session_id: str
    boot_id: str
    credential_version: int
    binding_revision: int
    principal_ref: str

    def evidence(self) -> dict:
        return {
            'node_id': self.node_id,
            'session_id': self.session_id,
            'boot_id': self.boot_id,
            'credential_version': self.credential_version,
            'binding_revision': self.binding_revision,
            'principal_ref': self.principal_ref,
        }


class ReceiptAuthorityRefused(GatewayRefused):
    """The receipt's transport principal holds no current F02 authority for it."""


class Gateway:
    """One gateway over one managed F02 executor and one admitted F03 handle.

    Construction is deliberately explicit: the caller must already own a live F02
    executor (which owns the managed lease and its owner thread) and a live
    admitted F03 handle. The gateway cannot open either on its own, so it can never
    become a second owner of a store.
    """

    def __init__(self, *, executor: SimulationExecutor, environment: str,
                 transport: TransportPort, clock,
                 ledger_conn=None, node_topics=None, backend_root=None,
                 enforce_preflight: bool = True):
        if not isinstance(environment, str) or not environment:
            raise GatewayRefused(GatewayRefusal('startup', 'environment_required',
                                                boundary='f04_gateway'))
        if not isinstance(transport, TransportPort) and not hasattr(transport, 'receive'):
            raise GatewayRefused(GatewayRefusal(
                'startup', 'transport_port_required', boundary='f04_gateway',
                detail=type(transport).__name__))
        if not callable(clock):
            raise GatewayRefused(GatewayRefusal(
                'startup', 'clock_required', boundary='f04_gateway'))
        self._executor = executor
        self._environment = environment
        self._transport = transport
        self._clock = clock
        self._ledger_conn = ledger_conn
        #: Server-owned routing state: {'up': 'agrisense/up/{node_id}', ...}. Never
        #: derived from anything a device supplied.
        self._node_topics = dict(node_topics or {})
        # C3: the preflight is enforced at the EXECUTION boundary, not offered as a
        # static helper a caller may or may not have used. A standalone
        # ``Gateway.preflight(...)`` proves nothing about a gateway that was never
        # asked to run it, so construction runs it unless a control explicitly opts
        # out -- and opting out is recorded, not silent.
        self._preflight = None
        if enforce_preflight:
            self._preflight = Gateway.preflight(
                backend_root=backend_root or _default_backend_root(),
                environment=environment, transport=transport, clock=clock)
        self._received = 0
        self._refused = 0
        self._stage_counts: dict[str, int] = {}

    # -- introspection for evidence ------------------------------------------ #
    @property
    def counts(self) -> dict:
        return {'received': self._received, 'refused': self._refused,
                'by_stage': dict(self._stage_counts),
                'preflight_enforced': self._preflight is not None,
                'preflight': (self._preflight.as_evidence()
                              if self._preflight is not None else None)}

    def _count(self, refusal: GatewayRefusal) -> None:
        self._refused += 1
        self._stage_counts[refusal.stage] = self._stage_counts.get(refusal.stage, 0) + 1

    def _now(self) -> str:
        value = self._clock()
        if isinstance(value, datetime):
            if value.tzinfo is None:
                raise GatewayRefused(GatewayRefusal(
                    'startup', 'clock_not_utc', boundary='f04_gateway'))
            return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
        if isinstance(value, str) and value:
            return value
        raise GatewayRefused(GatewayRefusal('startup', 'clock_returned_invalid',
                                            boundary='f04_gateway'))

    # ------------------------------------------------------------------ #
    # Preflight
    # ------------------------------------------------------------------ #
    @staticmethod
    def preflight(*, backend_root: str | Path, environment: str,
                  transport: TransportPort, clock) -> PreflightObservation:
        """Fail closed before any message is handled.

        Establishes, in order: the backend root exists and is the canonical one
        (contains the registry and the API module); the scientific profile *loads*;
        the environment is the isolated simulation environment; the transport
        reports whether it is network-facing; the clock resolves to a UTC instant.

        The profile check is the important one. ``rules/common.py::load_json``
        resolves relative names against the process working directory, so a harness
        started elsewhere gets a silent domain ``blocked``. Without this preflight a
        transport negative control could "pass" for the wrong reason.
        """
        root = Path(backend_root)
        if not root.is_dir():
            raise StartupRefused(GatewayRefusal(
                'startup', 'backend_root_missing', boundary='f04_gateway',
                detail=str(root)))
        for required in ('component_registry.json', 'agrisense/api.py', 'config'):
            if not (root / required).exists():
                raise StartupRefused(GatewayRefusal(
                    'startup', 'backend_root_incomplete', boundary='f04_gateway',
                    detail=f'missing {required}'))

        cwd = os.getcwd()
        profile_ok = False
        profile_error = ''
        try:
            if Path(cwd).resolve() != root.resolve():
                raise StartupRefused(GatewayRefusal(
                    'startup', 'working_directory_not_backend_root',
                    boundary='f04_gateway',
                    detail=f'cwd={cwd!r} root={str(root)!r}: rules.common.load_json '
                           f'resolves relative profile names against cwd'))
            from rules.common import load_json
            loaded = load_json(REQUIRED_PROFILE)
            profile_ok = isinstance(loaded, dict) and bool(loaded)
            if not profile_ok:
                profile_error = 'profile did not load as a non-empty dict'
        except StartupRefused:
            raise
        except Exception as exc:              # noqa: BLE001 - surfaced, not swallowed
            profile_error = f'{type(exc).__name__}: {exc}'
        if not profile_ok:
            raise StartupRefused(GatewayRefusal(
                'startup', 'profile_unresolved', boundary='f04_gateway',
                detail=profile_error or 'unknown'))

        if environment != 'sim':
            raise StartupRefused(GatewayRefusal(
                'startup', 'environment_not_isolated', boundary='f04_gateway',
                detail=environment))

        if not callable(clock):
            raise StartupRefused(GatewayRefusal(
                'startup', 'clock_required', boundary='f04_gateway'))
        value = clock()
        if not isinstance(value, datetime) or value.tzinfo is None:
            raise StartupRefused(GatewayRefusal(
                'startup', 'clock_not_utc', boundary='f04_gateway'))

        return PreflightObservation(
            backend_root=str(root),
            profile_resolved=True,
            profile_name=REQUIRED_PROFILE,
            environment=environment,
            transport_name=getattr(transport, 'name', type(transport).__name__),
            transport_is_network_facing=bool(
                getattr(transport, 'is_network_facing', False)),
            clock_utc=value.astimezone(timezone.utc).isoformat(),
        )

    # ------------------------------------------------------------------ #
    # Inbound: F02 ingress (telemetry / heartbeat)
    # ------------------------------------------------------------------ #
    def ingest(self, delivery: TransportDelivery):
        """Admit one telemetry/heartbeat delivery through the real F02 boundary.

        Returns a dict describing what happened. Refusals are *returned* with their
        attributable stage rather than raised, because a refusal is a normal,
        evidence-bearing outcome at an ingress boundary — and because raising across
        the managed lease would leave it uncertain by design.
        """
        if not isinstance(delivery, TransportDelivery):
            raise GatewayRefused(GatewayRefusal(
                'transport', 'not_a_transport_delivery', boundary='f04_gateway'))
        if delivery.delivery_kind not in ('telemetry', 'heartbeat'):
            self._count(GatewayRefusal('bridge', 'wrong_boundary', boundary='f04_gateway'))
            return self._refusal(GatewayRefusal(
                'bridge', 'wrong_boundary', boundary='f04_gateway',
                detail=f'{delivery.delivery_kind} is not an F02 ingress kind',
                context={'delivery_kind': delivery.delivery_kind}))

        self._received += 1

        # 1. Principal: the only trusted identity input.
        try:
            derived = derive_f02_principal(delivery.principal_context,
                                           environment=self._environment)
        except TransportRefused as exc:
            return self._refusal(GatewayRefusal(
                'principal', 'principal_not_derivable', boundary='f04_principal',
                detail=str(exc)))

        # 2. Structural validation *before* the executor, so a malformed frame never
        #    occupies the owner thread and never opens write authority. This is a
        #    pre-check of the same validator F02 will run; it does not replace it.
        try:
            F01.validate_message(delivery.raw_payload,
                                 expected_deployment=F01.Deployment('simulation',
                                                                    self._environment),
                                 expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        except F01.ContractRejected as exc:
            return self._refusal(GatewayRefusal(
                'structure', 'f01_validation_failed', boundary='f01_contracts',
                detail=str(exc)[:200], side_effect_attempted=False))

        # 3. The actual durable F02 boundary.
        try:
            handle = self._executor.submit_ingest(
                IngressBytes(delivery.raw_payload), principal=derived.principal)
            outcome = handle.result(timeout=30)
        except Exception as exc:              # noqa: BLE001
            return self._refusal(GatewayRefusal(
                'authority', 'ingress_executor_failed', boundary='f02_b23_executor',
                detail=f'{type(exc).__name__}: {exc}'[:200],
                side_effect_attempted=True))

        # C3: only established dispositions with the required durable receipt count as
        # acceptance. CP01 accepted anything that was not literally 'rejected' and then
        # reported `receipt: None` for a missing receipt -- an unknown or partial
        # executor outcome would have been presented to the caller as accepted.
        return self._classify_ingress_outcome(outcome, derived=derived, delivery=delivery)

    def _classify_ingress_outcome(self, outcome, *, derived, delivery):
        """Map an F02 ingress outcome onto the gateway's closed vocabulary.

        The accepted dispositions are ``accepted`` and ``duplicate`` -- and the second
        only when it carries the durable receipt of the original. ``rejected`` maps to a
        refusal with the stage F02's own reason implies. Anything else, including a
        missing receipt on an accepted disposition, is reported as an *incomplete*
        outcome and is NOT acceptance.
        """
        disposition = getattr(outcome, 'disposition', None)
        receipt = getattr(outcome, 'receipt', None)

        if disposition == 'rejected':
            reason = getattr(outcome, 'reason', '') or 'not_authorized'
            stage = F02_REASON_TO_STAGE.get(reason, 'authority')
            return self._refusal(GatewayRefusal(
                stage, reason or 'not_authorized', boundary='f02_ingest',
                detail='durable F02 authority refused the frame',
                side_effect_attempted=False,
                context={'disposition': disposition}))

        if disposition not in ('accepted', 'duplicate'):
            return {**self._refusal(GatewayRefusal(
                'authority', 'ingress_outcome_unknown', boundary='f02_ingest',
                detail=f'F02 returned no established disposition (got '
                       f'{disposition!r}); an unknown outcome is not an acceptance',
                side_effect_attempted=True)),
                'disposition': disposition,
                'established_disposition': False}

        if receipt is None:
            return {**self._refusal(GatewayRefusal(
                'authority', 'accepted_outcome_without_receipt',
                boundary='f02_ingest',
                detail=f'F02 reported {disposition!r} with no durable receipt; a '
                       f'receipt is required for an established acceptance',
                side_effect_attempted=True)),
                'disposition': disposition,
                'established_disposition': False}

        # The required fields are the FROZEN ``DurableReceipt`` fields -- no more, no
        # less. There is deliberately no ``session_id`` here: the contract does not
        # carry one, and inventing a required field would be an incompatible change to
        # a frozen interface disguised as a stricter check.
        missing = [name for name in ('event_id', 'mode', 'environment', 'node_id',
                                     'boot_id', 'stream', 'sequence',
                                     'content_sha256', 'received_at_utc')
                   if getattr(receipt, name, None) is None]
        if missing:
            return {**self._refusal(GatewayRefusal(
                'authority', 'receipt_incomplete', boundary='f02_ingest',
                detail=f'the durable receipt is missing {missing}',
                side_effect_attempted=True)),
                'disposition': disposition,
                'established_disposition': False}

        return {
            'outcome': 'accepted',
            'disposition': disposition,
            'established_disposition': True,
            'stage': None,
            'reason': '',
            'principal': derived.as_evidence(),
            'transport': delivery.principal_context.as_evidence(),
            'receipt': {
                'node_id': receipt.node_id,
                'boot_id': receipt.boot_id,
                'stream': receipt.stream,
                'sequence': receipt.sequence,
                'event_id': receipt.event_id,
                'content_sha256': receipt.content_sha256,
                'received_at_utc': receipt.received_at_utc,
            },
            'wire_bytes_sha256': _sha256(delivery.raw_payload),
        }

    # ------------------------------------------------------------------ #
    # C1: routing correspondence and F02 receipt authority
    # ------------------------------------------------------------------ #
    def _receipt_routing_refusal(self, delivery, message):
        """Refuse a receipt whose transport channel contradicts its own message.

        The gateway does not invent a topic grammar: the topic is compared only
        against the *server-owned* routing value this gateway was configured with for
        the message's own node, and only when such a value exists. The delivery kind,
        by contrast, is checked unconditionally, because a validated ACK arriving as
        telemetry is a mismatch no configuration can make acceptable.
        """
        expected_kind = message.kind
        if delivery.delivery_kind != expected_kind:
            return GatewayRefusal(
                'bridge', 'delivery_kind_contradicts_message',
                boundary='f04_gateway',
                detail=f'channel kind {delivery.delivery_kind!r} but the message is '
                       f'{expected_kind!r}')
        expected_topic = self._up_topic_for(message.node_id)
        if expected_topic is not None and delivery.observed_topic != expected_topic:
            return GatewayRefusal(
                'bridge', 'topic_contradicts_message', boundary='f04_gateway',
                detail=f'observed {delivery.observed_topic!r} but this node publishes '
                       f'on {expected_topic!r}')
        return None

    def _up_topic_for(self, node_id: str):
        """The server-owned up-channel for a node, or None when none is configured.

        None means "this gateway was not given a topic expectation", not "any topic is
        acceptable": the caller opted out of topic checking by not supplying routing
        state, and the delivery-kind check still applies.
        """
        if not self._node_topics:
            return None
        template = self._node_topics.get('up')
        if template is None:
            return None
        return template.format(node_id=node_id)

    def _revalidate_receipt_authority(self, derived, *, message,
                                      phase: str) -> ReceiptAuthoritySnapshot:
        """Establish that the transport principal holds current F02 authority here.

        Uses the supported F02 entry point and nothing else:
        ``SimulationExecutor.authorize_session(principal, session_id, claimed_node=)``
        runs ``Sessions.authorize_session`` on the executor's owner thread inside the
        managed lease, in its own transaction, validating extension/boundary/replay
        and then resolving node + binding revision from the principal, the session row
        from the node, and the credential version and binding revision the session was
        opened under. No private transaction helper is called through an unowned
        connection and no authorization SQL is written here.

        The snapshot must then agree with the ledger's expectation for the command.
        That is the correspondence Central required: F03 says which device the command
        belongs to, F02 says whether this speaker currently is that device.

        Raises ``ReceiptAuthorityRefused`` carrying an attributable refusal.
        """
        body = message.body
        command_id = getattr(body, 'command_id', None)
        if not command_id:
            raise ReceiptAuthorityRefused(GatewayRefusal(
                'structure', 'receipt_names_no_command', boundary='f01_contracts'))

        # The command's expectation is read from the durable ledger, never supplied.
        from iot import f03_connected as connected
        try:
            expected = connected.expected_authority(self._ledger_conn, command_id)
        except Exception as exc:              # noqa: BLE001
            raise ReceiptAuthorityRefused(GatewayRefusal(
                'authority', 'no_durable_command', boundary='f03_connected',
                detail=f'{type(exc).__name__}: {str(exc)[:160]}'))

        if self._executor is None:
            # Without an executor there is no F02 lease to ask, and "cannot establish"
            # must never be rounded to "established".
            raise ReceiptAuthorityRefused(GatewayRefusal(
                'authority', 'f02_authority_unavailable', boundary='f02_sessions',
                detail='the gateway was constructed without an F02 executor; receipt '
                       'authority cannot be established and is refused'))

        try:
            handle = self._executor.authorize_session(
                derived.principal, getattr(message, 'session_id', None),
                claimed_node=expected['node_id'])
            authority = handle.result(timeout=30)
        except Exception as exc:              # noqa: BLE001
            # The F02 boundary refuses an inactive/revoked/superseded identity with one
            # uniform reason, by design. The gateway reports that it was F02 that
            # refused, which is what a control asserts.
            raise ReceiptAuthorityRefused(GatewayRefusal(
                'authority', 'f02_receipt_authority_refused', boundary='f02_sessions',
                detail=f'{type(exc).__name__}: {str(exc)[:160]}',
                context={'phase': phase}))

        snapshot = ReceiptAuthoritySnapshot(
            node_id=authority.node_id,
            session_id=authority.session_id,
            boot_id=authority.boot_id,
            credential_version=authority.credential_version,
            binding_revision=authority.binding_revision,
            principal_ref=derived.principal.principal_ref,
        )

        # Correspondence with the durable command. A snapshot that is internally valid
        # but describes a different session/boot/binding than the command was issued
        # under is not authority for THIS command.
        for field, expected_key, label in _RECEIPT_AUTHORITY_FIELDS:
            mine = getattr(snapshot, field)
            theirs = expected.get(expected_key)
            if theirs is None:
                continue          # the ledger does not state it; nothing to contradict
            if str(mine) != str(theirs):
                raise ReceiptAuthorityRefused(GatewayRefusal(
                    'authority', f'receipt_{label}_not_the_command_{label}',
                    boundary='f02_sessions',
                    detail=f'F02 current {label} is {mine!r} but the command was '
                           f'issued under {theirs!r}',
                    context={'phase': phase}))

        # The message must also agree, which catches an F01 frame naming a session the
        # principal is not currently on even when the ledger row is stale.
        for field, label in (('node_id', 'node'), ('boot_id', 'boot'),
                             ('session_id', 'session'), ('binding_revision', 'binding')):
            if str(getattr(message, field, None)) != str(getattr(snapshot, field)):
                raise ReceiptAuthorityRefused(GatewayRefusal(
                    'authority', f'receipt_{label}_not_current_in_f02',
                    boundary='f02_sessions',
                    detail=f'message {label} contradicts the current F02 {label}',
                    context={'phase': phase}))

        return snapshot

    # ------------------------------------------------------------------ #
    # Inbound: F03 connected receipts (ack / result)
    # ------------------------------------------------------------------ #
    def admit_receipt(self, delivery: TransportDelivery, *, source_id: str):
        """Admit an ACK or result through the real F03 connected boundary.

        The F01-validated message is handed to
        ``admit_connected_receipt``, which resolves current authority from the
        ledger, verifies the issued-wire digest, and applies the receipt through the
        inbox. An ACK admitted here is *not* a completed operation; the returned
        outcome preserves exactly what F03 recorded.
        """
        if not isinstance(delivery, TransportDelivery):
            raise GatewayRefused(GatewayRefusal(
                'transport', 'not_a_transport_delivery', boundary='f04_gateway'))
        if delivery.delivery_kind not in ('ack', 'result'):
            # Recorded as a channel/message contradiction rather than a vague boundary
            # error: the transport says this is not a receipt channel, and that is a
            # statement about the channel, not about the message's kind.
            return self._refusal(GatewayRefusal(
                'bridge', 'delivery_kind_contradicts_message', boundary='f04_gateway',
                detail=f'channel kind {delivery.delivery_kind!r} cannot carry an F03 '
                       f'receipt'))

        if self._ledger_conn is None:
            return self._refusal(GatewayRefusal(
                'bridge', 'no_admitted_ledger', boundary='f03_connected',
                detail='the gateway was constructed without an admitted ledger handle'))

        # 1. Principal derivation. The RESULT is kept now: CP01 discarded it, which is
        #    the defect Central identified -- the principal was checked for being
        #    well-formed and then never used to establish authority.
        try:
            derived = derive_f02_principal(delivery.principal_context,
                                           environment=self._environment)
        except TransportRefused as exc:
            return self._refusal(GatewayRefusal(
                'principal', 'principal_not_derivable', boundary='f04_principal',
                detail=str(exc)))

        # 2. Exact F01 validation against the frozen contract.
        try:
            message = F01.validate_message(
                delivery.raw_payload,
                expected_deployment=F01.Deployment('simulation', self._environment),
                expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        except F01.ContractRejected as exc:
            return self._refusal(GatewayRefusal(
                'structure', 'f01_validation_failed', boundary='f01_contracts',
                detail=str(exc)[:200]))

        # 3. The receipt must arrive on a transport channel consistent with the message
        #    it carries. A validated ACK delivered as telemetry (or on a topic that is
        #    not this deployment's up-channel for this node) is a mismatch between the
        #    bytes and the channel, whatever the bytes say.
        routing = self._receipt_routing_refusal(delivery, message)
        if routing is not None:
            return self._refusal(routing)

        self._received += 1

        # 4. F02 authority for THIS principal and THIS command. Establishes who is
        #    speaking before F03 decides whether what they said is applicable.
        try:
            before = self._revalidate_receipt_authority(derived, message=message,
                                                        phase='pre_consumption')
        except ReceiptAuthorityRefused as exc:
            return self._refusal(exc.refusal)

        from iot import f03_connected as connected
        try:
            applied = connected.admit_connected_receipt(
                self._ledger_conn, message, now_utc=self._now(), source_id=source_id)
        except Exception as exc:              # noqa: BLE001
            return self._refusal(GatewayRefusal(
                'domain', 'connected_receipt_refused', boundary='f03_connected',
                detail=f'{type(exc).__name__}: {str(exc)[:180]}',
                side_effect_attempted=True))

        # 5. Linearization boundary. The F02 store cannot be locked together with the
        #    F03 store, so the honest guarantee is not atomicity but *detectability*:
        #    re-read F02 after consumption and refuse unless nothing moved. A receipt
        #    that was authorized at step 4 and observed to be revoked at step 5 is
        #    reported as refused, and the caller is told the two stores disagreed
        #    rather than being told the ACK succeeded.
        try:
            after = self._revalidate_receipt_authority(derived, message=message,
                                                       phase='post_consumption')
        except ReceiptAuthorityRefused as exc:
            return {**self._refusal(exc.refusal),
                    'superseded_by_concurrent_change': True,
                    'authority_linearization': 'f02_moved_during_f03_consumption',
                    'applied_before_detection': applied}

        if before.evidence() != after.evidence():
            return {**self._refusal(GatewayRefusal(
                'authority', 'authority_changed_during_consumption',
                boundary='f02_sessions',
                detail='F02 authority differed before and after F03 consumption; the '
                       'two snapshots must agree for the receipt to be admissible',
                side_effect_attempted=True)),
                'superseded_by_concurrent_change': True,
                'authority_linearization': 'f02_moved_during_f03_consumption',
                'applied_before_detection': applied}

        return {'outcome': 'acknowledged' if message.kind == 'ack' else 'recorded',
                'stage': None, 'reason': '', 'applied': applied,
                'ack_is_completion': False,
                'f02_receipt_authority': before.evidence(),
                'authority_corroborated_pre_and_post': True,
                'wire_bytes_sha256': _sha256(delivery.raw_payload)}


    # ------------------------------------------------------------------ #
    # Outbound: F03 command bridge
    # ------------------------------------------------------------------ #
    def issue_command(self, *, submission, wire_frame: dict, authority):
        """Submit and bind one command through the real F03 connected path.

        ``submit_connected`` both records the ledger row and binds the exact issued
        wire message, so a command that reached the outbox without a wire digest did
        not come through here.
        """
        if self._ledger_conn is None:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'no_admitted_ledger', boundary='f03_connected'))
        from iot import f03_connected as connected
        try:
            return connected.submit_connected(
                self._ledger_conn, submission, now_utc=self._now(),
                authority=authority, wire=wire_frame)
        except Exception as exc:              # noqa: BLE001
            raise GatewayRefused(GatewayRefusal(
                'domain', 'submit_connected_refused', boundary='f03_connected',
                detail=f'{type(exc).__name__}: {str(exc)[:180]}',
                side_effect_attempted=True)) from exc

    def dispatch_claimed(self, claim, *, owner_token: str):
        """Dispatch one claimed attempt through the REAL durable F03 outbox path.

        CP01 exposed ``dispatch_claimed(claim, encoded_wire=..., topic=...)`` and never
        used ``claim``: it handed caller-supplied bytes straight to the transport. That
        bypassed ``f03_outbox.dispatch``, and with it the send reservation, the expiry
        gate, the current-authority check and the issued-wire binding check. Central
        was right that this must not remain an independently reachable path.

        This method therefore has exactly one way to reach the transport: it builds the
        adapter that ``f03_outbox.dispatch`` will call, and lets the outbox call it. The
        bytes the adapter sends are the **persisted issued wire**, read from the durable
        ledger inside the outbox's own reservation -- never an argument.

        What the gateway contributes:
          * the adapter closure, which re-checks that the bytes it is about to transmit
            are the persisted issued wire for this exact command and attempt;
          * the server-owned destination, computed from routing state;
          * honest mapping of adapter failures onto the outbox's own vocabulary, so a
            definite refusal stays ``DispatchFailure`` (retry-eligible) and a possible
            transmission becomes ``DispatchInterrupted`` (never auto-retried).
        """
        if not isinstance(owner_token, str) or not owner_token:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'owner_token_required', boundary='f04_gateway'))
        if self._ledger_conn is None:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'no_admitted_ledger', boundary='f03_outbox',
                detail='durable dispatch requires the admitted F03 ledger'))
        if not hasattr(claim, 'command') or not hasattr(claim, 'attempt_no'):
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'not_an_outbox_claim', boundary='f03_outbox',
                detail=type(claim).__name__))
        # The claim object is a caller-held snapshot and is not trusted; the outbox
        # verifies its owner token against the durable row before anything is sent.
        if claim.owner_token != owner_token:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'claim_owner_token_mismatch', boundary='f03_outbox',
                detail='the supplied durable claim belongs to a different owner'))

        from iot import f03_outbox as outbox

        adapter = _OutboxTransportAdapter(
            transport=self._transport, conn=self._ledger_conn,
            command_id=claim.command.command_id, attempt_no=claim.attempt_no,
            topic_for=self._down_topic_for(claim.command),
            gateway=self)

        try:
            outcome = outbox.dispatch(self._ledger_conn, claim, adapter,
                                      now_utc=self._now())
        except outbox.DispatchInterrupted:
            # The adapter reported that it may have transmitted. The attempt stays
            # CLAIMED and is never resent automatically. This must NOT be reported as a
            # refusal: that would invite a retry of a possibly-delivered command.
            return {'outcome': 'possibly_sent', 'verdict_class': 'uncertain',
                    'retry_eligible': False, 'physical_delivery': False,
                    'ack_is_completion': False,
                    'reason': 'dispatch interrupted after possible transmission',
                    'durable_state': 'CLAIMED (reservation retained)'}

        return {
            'outcome': outcome.outcome,
            'reason': outcome.reason,
            # A definite transport refusal reaches us as outcome='failed' with reason
            # TRANSPORT_REFUSED -- it is a TRANSPORT verdict, never a domain one. Any
            # other non-dispatched outcome is an outbox/domain gate and stays 'domain'.
            'verdict_class': ('transport'
                              if (outcome.outcome == 'refused'
                                  or outcome.reason in outbox.SAFE_RETRY_REASONS)
                              else 'domain'),
            'command_id': outcome.command_id,
            'attempt_no': outcome.attempt_no,
            'retry_eligible': outcome.reason in outbox.SAFE_RETRY_REASONS,
            'possibly_sent': outcome.reason not in outbox.SAFE_RETRY_REASONS
                             and outcome.outcome != 'dispatched',
            'physical_delivery': False,
            'ack_is_completion': False,
        }

    def claim_next(self, *, owner_token: str):
        """Claim the next pending attempt from the real outbox. Thin by design."""
        if self._ledger_conn is None:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'no_admitted_ledger', boundary='f03_outbox'))
        from iot import f03_outbox as outbox
        return outbox.claim_next(self._ledger_conn, owner_token=owner_token,
                                 now_utc=self._now())

    def _down_topic_for(self, command):
        """Server-owned destination for a command, or a refusal.

        The topic is computed from routing state and the command's own resource, never
        from a caller argument and never from anything the device supplied.
        """
        template = self._node_topics.get('down')
        if template is None:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'no_server_owned_destination', boundary='f04_gateway',
                detail='no down-channel routing is configured for this gateway; a '
                       'destination cannot be derived and will not be invented'))
        return template.format(node_id=command.node_id)

    # ------------------------------------------------------------------ #
    def _refusal(self, refusal: GatewayRefusal) -> dict:
        self._count(refusal)
        return {'outcome': 'refused', 'stage': refusal.stage,
                'reason': refusal.reason, 'detail': refusal.detail,
                'boundary': refusal.boundary,
                'refusal': refusal.as_evidence()}


def _default_backend_root() -> Path:
    """The backend root this module actually lives in.

    Derived from the module's own location rather than from cwd, because cwd is the
    thing ``rules.common.load_json`` gets wrong and is therefore a value the preflight
    must compare against, not one it may inherit.
    """
    return Path(__file__).resolve().parent.parent


def _sha256(payload: bytes) -> str:
    import hashlib
    return hashlib.sha256(payload).hexdigest()


# --------------------------------------------------------------------------- #
# C2: the transport adapter the REAL outbox calls
# --------------------------------------------------------------------------- #
class _OutboxTransportAdapter:
    """Adapts ``TransportPort`` to the adapter contract ``f03_outbox.dispatch`` wants.

    Constructed only by ``Gateway.dispatch_claimed`` and reached only from inside the
    outbox's reservation, after ownership, attempt state, expiry, disposition,
    issued-wire and current-authority gates have all passed.

    Two obligations it must not blur:

    * ``send`` transmits the **persisted** issued wire for this command and attempt. It
      re-reads it and refuses if it is absent or changed, so "the bytes we sent" and
      "the bytes the ledger issued" cannot drift apart.
    * A definite transport refusal raises ``DispatchFailure`` (retry-eligible). A
      possible transmission -- an exception, a timeout, an ambiguous reply -- raises
      ``DispatchInterrupted``, which the outbox treats as possibly-sent and never
      retries automatically. Rounding the second into the first is how a command gets
      physically executed twice.
    """

    def __init__(self, *, transport, conn, command_id, attempt_no, topic_for, gateway):
        self._transport = transport
        self._conn = conn
        self._command_id = command_id
        self._attempt_no = attempt_no
        self._topic = topic_for
        self._gateway = gateway
        self.sent: list[dict] = []

    def send(self, *, command, attempt_no, now_utc):
        from iot import f03_outbox as outbox
        if attempt_no != self._attempt_no:
            raise outbox.DispatchInterrupted(
                'adapter asked to send an attempt it was not bound to')
        if command.command_id != self._command_id:
            raise outbox.DispatchInterrupted(
                'adapter asked to send a different command than its claim')

        row = self._conn.execute(
            "SELECT wire_payload, wire_payload_sha256, wire_sha256 "
            "FROM f03_command_ledger WHERE command_id=?", (self._command_id,)).fetchone()
        if row is None or row[0] is None:
            raise outbox.DispatchInterrupted(
                'persisted issued wire is absent; refusing to transmit anything else')

        payload = bytes(row[0])
        digest = _sha256(payload)
        if digest != row[1] or row[1] != row[2]:
            raise outbox.DispatchInterrupted(
                'persisted issued wire is internally inconsistent')

        frame = OutboundFrame(raw_payload=payload, topic=self._topic,
                              delivery_kind='telemetry')
        try:
            result = self._transport.dispatch(frame)
        except TransportError as exc:
            # The adapter raised before establishing whether anything left. Treated as
            # UNKNOWN, not as a clean refusal.
            raise outbox.DispatchInterrupted(
                f'transport raised without a definite verdict: {type(exc).__name__}') from exc

        if result.outcome == 'refused':
            # The transport positively states nothing was transmitted.
            raise outbox.DispatchFailure(result.reason or 'transport refused')
        if result.outcome != 'dispatched':
            raise outbox.DispatchInterrupted(
                f'transport reported an indeterminate outcome {result.outcome!r}')

        self.sent.append({'command_id': self._command_id, 'attempt_no': attempt_no,
                          'wire_sha256': digest, 'topic': self._topic})
        return None
