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
* inbound ACK/result -> ``f03_connected.admit_connected_receipt`` on a live
  admitted F03 handle;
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


class Gateway:
    """One gateway over one managed F02 executor and one admitted F03 handle.

    Construction is deliberately explicit: the caller must already own a live F02
    executor (which owns the managed lease and its owner thread) and a live
    admitted F03 handle. The gateway cannot open either on its own, so it can never
    become a second owner of a store.
    """

    def __init__(self, *, executor: SimulationExecutor, environment: str,
                 transport: TransportPort, clock,
                 ledger_conn=None):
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
        self._received = 0
        self._refused = 0
        self._stage_counts: dict[str, int] = {}

    # -- introspection for evidence ------------------------------------------ #
    @property
    def counts(self) -> dict:
        return {'received': self._received, 'refused': self._refused,
                'by_stage': dict(self._stage_counts)}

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

        disposition = getattr(outcome, 'disposition', 'unknown')
        if disposition == 'rejected':
            reason = getattr(outcome, 'reason', '') or 'not_authorized'
            stage = F02_REASON_TO_STAGE.get(reason, 'authority')
            return self._refusal(GatewayRefusal(
                stage, reason or 'not_authorized', boundary='f02_ingest',
                detail='durable F02 authority refused the frame',
                side_effect_attempted=False,
                context={'disposition': disposition}))

        receipt = getattr(outcome, 'receipt', None)
        return {
            'outcome': 'accepted',
            'disposition': disposition,
            'stage': None,
            'reason': '',
            'principal': derived.as_evidence(),
            'transport': delivery.principal_context.as_evidence(),
            'receipt': {
                'node_id': getattr(receipt, 'node_id', None),
                'session_id': getattr(receipt, 'session_id', None),
                'boot_id': getattr(receipt, 'boot_id', None),
                'stream': getattr(receipt, 'stream', None),
                'sequence': getattr(receipt, 'sequence', None),
                'event_id': getattr(receipt, 'event_id', None),
                'received_at_utc': getattr(receipt, 'received_at_utc', None),
            } if receipt is not None else None,
            'wire_bytes_sha256': _sha256(delivery.raw_payload),
        }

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
            self._count(GatewayRefusal('bridge', 'wrong_boundary', boundary='f04_gateway'))
            return self._refusal(GatewayRefusal(
                'bridge', 'wrong_boundary', boundary='f04_gateway',
                detail=f'{delivery.delivery_kind} is not an F03 receipt kind'))

        if self._ledger_conn is None:
            return self._refusal(GatewayRefusal(
                'bridge', 'no_admitted_ledger', boundary='f03_connected',
                detail='the gateway was constructed without an admitted ledger handle'))

        try:
            derive_f02_principal(delivery.principal_context,
                                 environment=self._environment)
        except TransportRefused as exc:
            return self._refusal(GatewayRefusal(
                'principal', 'principal_not_derivable', boundary='f04_principal',
                detail=str(exc)))

        self._received += 1

        try:
            message = F01.validate_message(
                delivery.raw_payload,
                expected_deployment=F01.Deployment('simulation', self._environment),
                expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        except F01.ContractRejected as exc:
            return self._refusal(GatewayRefusal(
                'structure', 'f01_validation_failed', boundary='f01_contracts',
                detail=str(exc)[:200]))

        from iot import f03_connected as connected
        try:
            applied = connected.admit_connected_receipt(
                self._ledger_conn, message, now_utc=self._now(), source_id=source_id)
        except Exception as exc:              # noqa: BLE001
            return self._refusal(GatewayRefusal(
                'domain', 'connected_receipt_refused', boundary='f03_connected',
                detail=f'{type(exc).__name__}: {str(exc)[:180]}',
                side_effect_attempted=True))

        return {'outcome': 'acknowledged' if message.kind == 'ack' else 'recorded',
                'stage': None, 'reason': '', 'applied': applied,
                'ack_is_completion': False,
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

    def dispatch_claimed(self, claim, *, encoded_wire: bytes, topic: str,
                         delivery_kind: str = 'telemetry',
                         message_expiry_s: int | None = None):
        """Hand an outbox claim's exact bytes to the transport.

        The outbox owns the claim and the durability of the attempt; this method owns
        only the transport call. If the transport refuses, that is a **transport**
        verdict and is reported as such — it must never be recorded as a domain
        success, and a transport refusal is not a licence to retry outside the outbox.
        """
        frame = OutboundFrame(raw_payload=encoded_wire, topic=topic,
                             delivery_kind=delivery_kind,
                             message_expiry_s=message_expiry_s)
        try:
            result = self._transport.dispatch(frame)
        except TransportError as exc:
            return {'outcome': 'unavailable', 'reason': str(exc)[:200],
                    'verdict_class': 'transport', 'physical_delivery': False}
        return {'outcome': result.outcome, 'reason': result.reason,
                'verdict_class': 'transport',
                'transport_reference': result.transport_reference,
                'physical_delivery': False,
                'ack_is_completion': False}

    # ------------------------------------------------------------------ #
    def _refusal(self, refusal: GatewayRefusal) -> dict:
        self._count(refusal)
        return {'outcome': 'refused', 'stage': refusal.stage,
                'reason': refusal.reason, 'detail': refusal.detail,
                'boundary': refusal.boundary,
                'refusal': refusal.as_evidence()}


def _sha256(payload: bytes) -> str:
    import hashlib
    return hashlib.sha256(payload).hexdigest()
