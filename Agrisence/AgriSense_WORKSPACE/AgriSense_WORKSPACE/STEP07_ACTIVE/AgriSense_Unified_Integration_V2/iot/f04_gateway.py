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

The two stores are distinct and there is no cross-store transaction. CP01-R1
detected a change between the F02 check and F03 consumption; CP02 *orders* the two
operations instead. The receipt is admitted only inside an exclusive per-node
authority lease, held across the F02 read, the F03 consumption and the re-read, so
a revocation cannot commit in that window at all. The ordering is recorded in the
result and no atomicity across stores is claimed.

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
from iot.f04_principal import BROKER_ENVIRONMENT, derive_f02_principal
#: GC-S16 §2: the gate's own correspondence requirement and its refusal type, imported
#: here (module scope) so a refactor of the gate signature fails at import, not at runtime.
from services.g01.connected_ingress import (
    ConnectedIngressRefused,
    require_authoritative_correspondence,
)
from iot.f02_g01_authorization import (
    AuthorizationRefused,
    seal_from_receipt,
)
from iot.f04_stages import (
    F02_REASON_TO_STAGE,
    GatewayRefused,
    GatewayRefusal,
    PreflightObservation,
    StartupRefused,
)
from iot.f04_connected_authority import (
    ReconciliationRequired,
)
from iot.f04_transport import (
    AuthenticatedPrincipalContext,
    OutboundFrame,
    TransportDelivery,
    TransportError,
    TransportPort,
    TransportRefused,
)



def _resolve_operation_command_id(conn, operation_id: str) -> str:
    """THE durable pump-run command for this operation, or a refusal.

    Mirrors ``f03_connected._durable_run_for_operation`` deliberately: ambiguity is
    refused rather than resolved, because choosing one of two runs would turn an
    arbitrary pick into an authority. Kept here as a read-only projection lookup so the
    gateway can obtain the identity it needs before the F03 owner performs the real,
    fully-authenticated admission.
    """
    if conn is None:
        raise GatewayRefused(GatewayRefusal(
            'bridge', 'no_admitted_ledger', boundary='f04_gateway'))
    rows = conn.execute(
        "SELECT command_id FROM f03_command_ledger "
        " WHERE operation_id=? AND intent='pump_run'", (operation_id,)).fetchall()
    if not rows:
        raise GatewayRefused(GatewayRefusal(
            'authority', 'no_correlated_run', boundary='f03_connected',
            detail=f'no durable pump run names operation {operation_id!r}'))
    if len(rows) > 1:
        raise GatewayRefused(GatewayRefusal(
            'authority', 'ambiguous_run_correlation', boundary='f03_connected',
            detail=f'{len(rows)} durable pump runs name operation {operation_id!r}'))
    return rows[0][0]


class _ConsumptionRefused(Exception):
    """Carries a gateway refusal out of the coordinator's consume callback."""

    def __init__(self, refusal):
        super().__init__(refusal.reason)
        self.refusal = refusal


class _CorrespondenceRefused(_ConsumptionRefused):
    """The receipt did not correspond to the command's established authority."""


class _FrameCommand:
    """The minimal command view ``build_connected_command`` needs, from a submission.

    Deliberately NOT a ledger row and not a stand-in for one: it exists only between
    minting a command id and that row being created, so the issued frame can be built
    before the row exists without the caller supplying a command id. Every field is
    copied from the caller's submission, and the command id is the gateway's own --
    a caller cannot choose it.
    """

    __slots__ = ('command_id', 'operation_id', 'operation_version', 'resource_type',
                 'resource_key', 'intent', 'parameters', 'expires_at_utc', 'node_id')

    def __init__(self, *, command_id, operation_id, operation_version, resource_type,
                 resource_key, intent, parameters, expires_at_utc, node_id):
        self.command_id = command_id
        self.operation_id = operation_id
        self.operation_version = operation_version
        self.resource_type = resource_type
        self.resource_key = resource_key
        self.intent = intent
        self.parameters = parameters
        self.expires_at_utc = expires_at_utc
        self.node_id = node_id


#: GC-S15 §3: the G01 gate's four refusal stages mapped into F04's closed stage
#: vocabulary, so an operational refusal stays attributable but is never a new stage.
G01_STAGE_TO_STAGE = {
    'transport': 'transport',
    'authorization': 'authority',
    'enrollment': 'authority',
    'scope': 'authority',
    'correspondence': 'authority',
    'consumer': 'authority',
}

#: The profile the domain layer needs in order to produce any scientific verdict.
#: A transport negative must never pass because this file failed to load.
REQUIRED_PROFILE = 'profiles_dynamic_draft.json'


# --------------------------------------------------------------------------- #
# C1: F02 receipt-authority revalidation (the CP01-R1 correction)
# --------------------------------------------------------------------------- #
#: Every field of the F02 session-authority snapshot that the ledger's expectation
#: for a command must agree with. Named once and reused, because a second slightly
#: different copy of an authority rule is how two boundaries drift apart.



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
                 enforce_preflight: bool = True, domain_domains=None,
                 ingress_authorizer=None):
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
        # GC-S15 §3: the operational ingress authorization gate.
        #
        # When supplied, this gateway does NOT derive the principal itself: the gate
        # derives it (redeeming the broker's single-use attestation exactly once) and
        # returns the principal the delivery was authorized as. A gateway that derived
        # as well would redeem a consumed attestation -- a replay -- so the two paths
        # are mutually exclusive by construction rather than by convention.
        #
        # ``None`` keeps the accepted F04 boundary behaviour for in-process controls
        # that construct a gateway directly; the OPERATIONAL entry
        # (``iot.f04_supervised_gateway.run``) always supplies the G01 gate and refuses
        # to run without it, which is where 'no operational ingress path may bypass
        # G01 authorization' is enforced.
        if ingress_authorizer is not None and not callable(ingress_authorizer):
            raise GatewayRefused(GatewayRefusal(
                'startup', 'ingress_authorizer_not_callable', boundary='f04_gateway',
                detail=type(ingress_authorizer).__name__))
        self._ingress_authorizer = ingress_authorizer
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
        # CP02 A1: the server-owned ordering coordinator. Constructed here, by the
        # gateway, and by nothing else -- a transport or an adapter has no business
        # holding an authority lease. It owns no durable state and decides no
        # authority; it orders admission against revocation so that an admitted
        # receipt provably cannot have been revoked between the authority read and
        # F03 consumption.
        # CP03 correlation/reconciliation: the server-owned domain seam. The domain
        # bindings are supplied at TRUSTED CONSTRUCTION TIME and are resolved by
        # server-owned resource identity -- never per command, never by the device.
        # ``None`` means this gateway owns no domain effect, which is the correct
        # configuration for an isolated F02-only ingress control and is recorded as
        # such rather than silently disabling correlation on an integrated path.
        from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
        self._domain_coordinator = DomainReconciliationCoordinator(
            ledger_conn=ledger_conn, domains=domain_domains or {}, clock=clock)
        #: Recorded, not inferred: whether this gateway is required to correlate a
        #: dispatch to a domain operation.
        self._domain_correlation_required = bool(domain_domains)
        from iot.f04_connected_authority import ConnectedAuthorityCoordinator
        self._coordinator = ConnectedAuthorityCoordinator(
            executor=executor, clock=clock, ledger_conn=ledger_conn,
            # The complete projection replaces the incomplete one. Narrow on
            # purpose: only receipts consult it.
        )
        self._active_stop_adapter = None
        self._active_outbox_adapter = None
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

        # CP03: the CP01-era guard admitted only the isolated simulation environment,
        # because CP01 shipped no network authenticator. CP02 supplied one (broker-
        # origin publisher identity) and CP03 consumes it, so the BROKER environment
        # is now legitimately servable -- but only under a STRICTER condition than
        # 'sim' carries: the transport must actually be network-facing. A gateway
        # running in the broker environment over a non-network transport would be
        # claiming network identity for a synthetic double, which is precisely the
        # confusion this boundary exists to prevent. Any other environment is still
        # refused, unchanged.
        if environment not in ('sim', BROKER_ENVIRONMENT):
            raise StartupRefused(GatewayRefusal(
                'startup', 'environment_not_isolated', boundary='f04_gateway',
                detail=environment))
        if environment == BROKER_ENVIRONMENT and not bool(
                getattr(transport, 'is_network_facing', False)):
            raise StartupRefused(GatewayRefusal(
                'startup', 'broker_environment_requires_network_transport',
                boundary='f04_gateway',
                detail=f'transport={getattr(transport, "name", type(transport).__name__)!r} '
                       f'reports is_network_facing=False: the broker environment '
                       f'cannot be served by a non-network transport'))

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

        # 1. Identity. Either the operational G01 gate authorizes the delivery and
        #    tells us which principal it authorized, or -- for an in-process control
        #    with no gate installed -- the accepted F04 derivation runs unchanged.
        receipt = None
        gate_principal = None
        if self._ingress_authorizer is not None:
            try:
                receipt = self._ingress_authorizer(delivery)
            except Exception as exc:          # noqa: BLE001 - typed by the gate
                stage = getattr(exc, 'stage', 'authorization')
                return self._refusal(GatewayRefusal(
                    G01_STAGE_TO_STAGE.get(stage, 'authority'),
                    f'g01_{stage}', boundary='g01_connected_ingress',
                    detail=str(exc)[:200], side_effect_attempted=False,
                    context={'g01_stage': stage,
                             'g01_reason': getattr(exc, 'reason', '')}))
            admission = (receipt or {}).get('admission') or {}
            try:
                derived = admission['derived']
                gate_principal = admission['derived_principal']
            except (KeyError, TypeError) as exc:
                return self._refusal(GatewayRefusal(
                    'authority', 'g01_receipt_without_principal',
                    boundary='g01_connected_ingress',
                    detail=f'the gate returned an unusable receipt: {exc}'[:200]))
        else:
            try:
                derived = derive_f02_principal(delivery.principal_context,
                                               environment=self._environment,
                                               delivery=delivery)
            except TransportRefused as exc:
                return self._refusal(GatewayRefusal(
                    'principal', 'principal_not_derivable', boundary='f04_principal',
                    detail=str(exc)))

        # 2. Structural validation *before* the executor, so a malformed frame never
        #    occupies the owner thread and never opens write authority. This is a
        #    pre-check of the same validator F02 will run; it does not replace it.
        try:
            message = F01.validate_message(
                delivery.raw_payload,
                expected_deployment=F01.Deployment('simulation', self._environment),
                expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        except F01.ContractRejected as exc:
            return self._refusal(GatewayRefusal(
                'structure', 'f01_validation_failed', boundary='f01_contracts',
                detail=str(exc)[:200], side_effect_attempted=False))

        # 2b. GC-S16 §2: one accepted delivery must name ONE authorized operation. The
        #     frame's node/binding revision/boot/session claims are compared with the
        #     authorization G01 just issued AND with F02's own transactional authority
        #     (read through the accepted `authorize_session`, which reads and commits
        #     nothing). This runs before the consumer boundary: a contradiction is
        #     refused while no protected effect exists, instead of being discovered by a
        #     later authority that only compares its own counters.
        correspondence = None
        authorization = None
        if receipt is not None:
            # The frame against the authorization G01 just issued: a cheap early refusal
            # that costs no owner-thread work.
            try:
                correspondence = require_authoritative_correspondence(receipt, message)
            except ConnectedIngressRefused as exc:
                return self._correspondence_refusal(exc, message)

            # The authoritative form of the same statement. The trusted G01 authorization
            # is SEALED to these exact bytes and travels with the delivery into F02's own
            # write transaction, where it is compared against the authority, channel scope
            # and heartbeat scope F02 resolves there, plus a durable G01 re-read at the
            # mutation boundary. GC-S17 removed the previous separate read: a check that
            # happens before the transaction is a check-to-use window, and its failure must
            # never fall through to an unconstrained write.
            if not getattr(self._executor, 'requires_g01_authorization', False):
                # A gate-authorized delivery must be enforceable by the boundary that
                # commits it. An executor that cannot enforce the sealed authorization
                # would be authorization theatre, so the delivery is refused here rather
                # than submitted with a check that nothing downstream honours.
                return self._refusal(GatewayRefusal(
                    'authority', 'g01_authorization_unenforceable',
                    boundary='f02_b23_executor', side_effect_attempted=False,
                    detail='the ingress executor does not enforce the G01 authorization'))
            try:
                authorization = seal_from_receipt(
                    receipt, environment=self._environment,
                    raw=delivery.raw_payload, resource_kind=message.kind)
            except AuthorizationRefused as exc:
                return self._authorization_refusal(exc, message)

        # 3. The actual durable F02 boundary.
        try:
            # The gate derived the principal ONCE (that is what redeemed the broker's
            # single-use attestation); the durable boundary must receive exactly it.
            principal = gate_principal if gate_principal is not None else derived.principal
            handle = self._executor.submit_ingest(
                IngressBytes(delivery.raw_payload), principal=principal,
                authorization=authorization)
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
        result = self._classify_ingress_outcome(outcome, derived=derived,
                                                delivery=delivery)
        if receipt is not None:
            # The gate's own receipt is attached to what the durable boundary said, so
            # the effect and the authorization that permitted it are reported together
            # rather than reconstructed later from two places.
            result = {**result, 'g01_authorization': {
                'node_id': receipt.get('node_id'),
                'device_id': receipt.get('device_id'),
                'principal_ref': receipt.get('principal_ref'),
                'credential_id': receipt.get('credential_id'),
                'credential_version': receipt.get('credential_version'),
                'authority_revision': receipt.get('authority_revision'),
                'binding_revision': receipt.get('binding_revision'),
                'farm': receipt.get('farm'),
                'plot': receipt.get('plot'),
                'tls_peer_subject': receipt.get('tls_peer_subject'),
                'verifier_attestation_id': receipt.get('verifier_attestation_id'),
                'assertion_source': receipt.get('assertion_source'),
                'topic': (receipt.get('delivery') or {}).get('topic'),
            }}
        return result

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
        if delivery.delivery_kind not in ('ack', 'result', 'operation_evidence'):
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
                                           environment=self._environment,
                                           delivery=delivery)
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

        # 4. CP02 A1: the authority ordering boundary. The complete projection is
        #    read first (it refuses rather than omitting a field), then the node's
        #    exclusive lease is taken, and the authority read + F03 consumption +
        #    authority re-read all happen *inside* it. A revocation for this node
        #    cannot commit between the read and the consumption, which is what turns
        #    "detected afterwards" into "excluded during".
        try:
            if message.kind == 'operation_evidence':
                # CP03: an operation-evidence body carries NO command_id -- that is the
                # frozen F01 shape, not an omission. The original run is resolved from
                # server-owned durable records inside the F03 owner, which is the only
                # place that can do it without inventing a caller-supplied mapping. The
                # projection is therefore taken for the run the DURABLE LEDGER resolves,
                # and a body that resolves to nothing refuses before any authority is
                # consulted.
                command_id = _resolve_operation_command_id(
                    self._ledger_conn, message.body.operation_id)
            else:
                command_id = message.body.command_id
            projection = self._coordinator.expected_authority(command_id)
            return self._admit_receipt_ordered(
                derived=derived, message=message, delivery=delivery,
                projection=projection, source_id=source_id)
        except ReconciliationRequired as exc:
            return self._reconciliation_refusal(exc.charge)

    def _stop_receipt_enrollment(self, *, derived, projection):
        """Resolve only a redeemed broker-forward enrollment, never context labels."""
        from iot.f04_broker_verifier import EnrollmentMapping
        from iot.f04_mqtt_adapter import MqttTransport
        from iot.f04_principal import _attestation_verifier
        mapping = derived.verified_enrollment
        verifier = _attestation_verifier()
        if (type(self._transport) is not MqttTransport or self._transport._verifier is not verifier or
                type(mapping) is not EnrollmentMapping or verifier._mappings.get(mapping.tls_subject) is not mapping or
                (mapping.principal_ref,mapping.credential_version,mapping.environment,mapping.node_id,mapping.device_id,mapping.credential_id) !=
                (derived.principal.principal_ref,derived.principal.credential_version,self._environment,
                 projection.get('node_id'),projection.get('device_id'),projection.get('credential_id')) or
                not mapping.credential_id):
            raise ValueError('authenticated inbound enrollment does not match issued credential and device')
        return mapping

    def _persist_stop_receipt_provenance(self, *, owner, command, applied, message,
                                         delivery, projection, authority, mapping):
        """Write a supplementary owner record after F03 committed; never upgrade legacy rows."""
        import hashlib, json
        from iot import f03_schema
        from iot.f03_contracts import content_digest
        f03_schema.require_live_owned_handle(self._ledger_conn, consumer='stop receipt provenance')
        if (authority.node_id,authority.session_id,authority.boot_id,authority.binding_revision,
            authority.principal_ref,authority.credential_version) != (
            projection['node_id'],projection['session_id'],projection['boot_id'],projection['binding_revision'],
            mapping.principal_ref,mapping.credential_version):
            raise ValueError('in-lease authority does not match authenticated enrollment')
        row = self._ledger_conn.execute('SELECT kind,command_id,command_sha256,payload_json,payload_sha256,received_at_utc,applied '
             'FROM f03_operation_inbox WHERE receipt_id=?',(applied['receipt_id'],)).fetchone()
        if (row is None or row[0] != 'result' or row[1] != command.command_id or row[2] != applied['wire_sha256'] or
                row[6] != 1 or content_digest(json.loads(row[3])) != row[4]):
            raise ValueError('applied durable receipt does not match provenance')
        with owner.store._lock, owner.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            binding=conn.execute('SELECT authorization_id FROM pump_stop_command_bindings WHERE command_id=?',
                                 (command.command_id,)).fetchone()
            if binding is None or conn.execute('SELECT 1 FROM pump_stop_publication_consumptions WHERE authorization_id=? AND command_id=?',
                                               (binding[0],command.command_id)).fetchone() is None:
                raise ValueError('stop consumption lineage is missing')
            existing=conn.execute('SELECT * FROM pump_stop_receipt_provenance WHERE command_id=?',
                                  (command.command_id,)).fetchone()
            if existing is not None:
                saved=json.loads(existing['evidence_json'])
                if (existing['receipt_id'] != applied['receipt_id'] or bytes(existing['raw_message']) != delivery.raw_payload or
                    hashlib.sha256(existing['evidence_json'].encode()).hexdigest() != existing['evidence_sha256'] or
                    saved.get('inbox_payload_sha256') != row[4] or saved.get('principal_ref') != mapping.principal_ref or
                    saved.get('credential_id') != mapping.credential_id or saved.get('credential_version') != mapping.credential_version):
                    raise ValueError('conflicting stop provenance')
                return
            if applied['outcome'] != 'applied':
                # Redelivery cannot upgrade a legacy or interrupted unqualified row.
                raise ValueError('previously admitted receipt lacks authenticated provenance')
            evidence={'version':1,'receipt_id':applied['receipt_id'],'kind':'result',
                'command_id':command.command_id,'issued_sha256':applied['wire_sha256'],
                'inbox_payload_sha256':row[4],'raw_wrapper_sha256':hashlib.sha256(delivery.raw_payload).hexdigest(),
                'content_sha256':message.content_sha256,'event_id':message.event_id,'sequence':message.sequence,
                'sent_at':message.sent_at,'principal_ref':mapping.principal_ref,'credential_id':mapping.credential_id,
                'credential_version':mapping.credential_version,'broker_subject':mapping.tls_subject,
                'node_id':command.node_id,'device_id':command.device_id,'session_id':authority.session_id,
                'boot_id':authority.boot_id,'binding_revision':authority.binding_revision,
                'authority_revision':projection['authority_revision'],'mode':command.mode,
                'environment':command.environment,'tenant_id':command.tenant_id,
                'farm':command.farm,'plot':command.plot,'resource_type':command.resource_type,
                'source_topic':delivery.observed_topic,'transport_received_at':delivery.delivered_at_utc,
                'resource_key':command.resource_key,'operation_id':command.operation_id,
                'operation_version':command.operation_version,'observed_at':message.body.observed_at,
                'admitted_at':row[5],'ordering':'f02-exclusive-lease-at-f03-receipt-admission',
                'lease_generation':authority.generation}
            encoded=json.dumps(evidence,sort_keys=True,separators=(',',':'))
            conn.execute('INSERT INTO pump_stop_receipt_provenance VALUES (?,?,?,?,?,?,?)',
                (applied['receipt_id'],command.command_id,1,delivery.raw_payload,encoded,
                 hashlib.sha256(encoded.encode()).hexdigest(),binding[0]))

    def _persist_measurement_provenance(self, *, owner, command, applied, message,
                                        delivery, projection, authority, mapping, stop, source_identity):
        """Bind the actual broker enrollment and exact historical receipt, fail closed."""
        import hashlib, json
        from iot.f03_contracts import content_digest
        from iot import f03_schema
        f03_schema.require_live_owned_handle(self._ledger_conn, consumer='measurement provenance')
        if (authority.node_id,authority.session_id,authority.boot_id,authority.binding_revision,
            authority.principal_ref,authority.credential_version) != (
            projection['node_id'],projection['session_id'],projection['boot_id'],projection['binding_revision'],
            mapping.principal_ref,mapping.credential_version):
            raise ValueError('in-lease authority does not match authenticated enrollment')
        row=self._ledger_conn.execute('SELECT kind,command_id,command_sha256,payload_json,payload_sha256,received_at_utc,applied '
              'FROM f03_operation_inbox WHERE receipt_id=?',(applied['receipt_id'],)).fetchone()
        if (row is None or row[0]!='result' or row[1]!=command.command_id or row[2]!=applied['wire_sha256'] or
            row[6]!=0 or content_digest(json.loads(row[3]))!=row[4] or
            json.loads(row[3]).get('evidence_kind')!='operation_evidence'):
            raise ValueError('historical measurement receipt mismatch')
        body=message.body; ev=body.evidence
        with owner.store._lock, owner.store._connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            current=conn.execute('SELECT state FROM pump_stop_authorizations WHERE authorization_id=?',(stop['authorization_id'],)).fetchone()
            proof=conn.execute('SELECT receipt_id FROM pump_stop_receipt_provenance WHERE command_id=? AND authorization_id=?',
                               (stop['command_id'],stop['authorization_id'])).fetchone()
            if current is None or current[0] not in ('observed','resolved') or proof is None:
                raise ValueError('observed authenticated stop lineage missing')
            existing=conn.execute('SELECT * FROM pump_measurement_provenance WHERE run_command_id=?',(command.command_id,)).fetchone()
            if existing is not None:
                saved=json.loads(existing['evidence_json'])
                if (existing['receipt_id']!=applied['receipt_id'] or bytes(existing['raw_message'])!=delivery.raw_payload or
                    existing['stop_command_id']!=stop['command_id'] or existing['authorization_id']!=stop['authorization_id'] or
                    hashlib.sha256(existing['evidence_json'].encode()).hexdigest()!=existing['evidence_sha256'] or
                    saved.get('inbox_payload_sha256')!=row[4] or saved.get('principal_ref')!=mapping.principal_ref or
                    saved.get('credential_id')!=mapping.credential_id or saved.get('credential_version')!=mapping.credential_version):
                    raise ValueError('conflicting measurement provenance')
                return
            if applied['outcome']!='recorded_historical' or not source_identity:
                raise ValueError('previously admitted measurement lacks authenticated provenance')
            evidence={'version':1,'receipt_id':applied['receipt_id'],'kind':'operation_evidence',
                'run_command_id':command.command_id,'issued_sha256':applied['wire_sha256'],
                'stop_command_id':stop['command_id'],'stop_receipt_id':proof[0],'authorization_id':stop['authorization_id'],
                'inbox_payload_sha256':row[4],'raw_wrapper_sha256':hashlib.sha256(delivery.raw_payload).hexdigest(),
                'content_sha256':message.content_sha256,'event_id':message.event_id,'sequence':message.sequence,
                'sent_at':message.sent_at,'principal_ref':mapping.principal_ref,'credential_id':mapping.credential_id,
                'credential_version':mapping.credential_version,'broker_subject':mapping.tls_subject,
                'node_id':command.node_id,'device_id':command.device_id,'session_id':authority.session_id,
                'boot_id':authority.boot_id,'binding_revision':authority.binding_revision,
                'authority_revision':projection['authority_revision'],'mode':command.mode,'environment':command.environment,
                'tenant_id':command.tenant_id,'farm':command.farm,'plot':command.plot,'resource_type':command.resource_type,
                'source_topic':delivery.observed_topic,'transport_received_at':delivery.delivered_at_utc,
                'resource_key':command.resource_key,'operation_id':command.operation_id,'operation_version':body.operation_version,
                'observed_at':body.observed_at,'source':ev.source,'quality':ev.quality,'synthetic':ev.synthetic,
                'calibration_provenance':ev.calibration_provenance,'evidence_timestamp':ev.evidence_timestamp,
                'synthetic_source_identity':source_identity,
                'delivered_ml':ev.delivered_ml,'flow_ml_per_min':ev.flow_ml_per_min,
                'execution_duration_s':ev.execution_duration_s,'admitted_at':row[5],
                'ordering':'f02-exclusive-lease-at-f03-receipt-admission','lease_generation':authority.generation}
            encoded=json.dumps(evidence,sort_keys=True,separators=(',',':'),allow_nan=False)
            conn.execute('INSERT INTO pump_measurement_provenance VALUES (?,?,?,?,?,?,?,?)',
                (applied['receipt_id'],command.command_id,stop['command_id'],stop['authorization_id'],1,
                 delivery.raw_payload,encoded,hashlib.sha256(encoded.encode()).hexdigest()))

    def _admit_receipt_ordered(self, *, derived, message, delivery, projection,
                               source_id):
        """The ordered admission body. Runs entirely inside the node's lease."""
        from iot import f03_connected as connected
        from iot.f04_connected_authority import (OrderingRefused,
                                                 ReconciliationRequired)

        node_id = projection.get('node_id') or getattr(message, 'node_id', '')
        state = {'applied': None}

        def _consume(authority_state):
            # CP02 A1 also closes the correspondence gap: the receipt must agree with
            # the COMPLETE projection, and a projection field with no value refuses
            # rather than being skipped.
            self._require_correspondence(state={'authority': authority_state},
                                         message=message, projection=projection)
            from iot import f03_ledger as _ledger
            command = _ledger.get_command(self._ledger_conn, projection['command_id'])
            stop_result = command is not None and command.intent == 'pump_stop' and message.kind == 'result'
            mapping = None
            owner = None
            measurement_stop = None
            measurement_source_identity = None
            if message.kind == 'operation_evidence' and command is not None and command.intent == 'pump_run':
                from services.pump_simulation import PumpSimulation
                binding = self._domain_coordinator._domains.get('pump')
                if isinstance(binding,dict) and isinstance(binding.get('service'),PumpSimulation) and (binding.get('farm'),binding.get('plot')) == (command.farm,command.plot):
                    candidate=binding['service']
                    with candidate.store._lock, candidate.store._connect() as c:
                        matches=c.execute("SELECT a.authorization_id,b.command_id FROM pump_stop_authorizations a "
                            "JOIN pump_stop_command_bindings b ON b.authorization_id=a.authorization_id "
                            "WHERE a.run_command_id=? AND a.state IN ('observed','resolved')",(command.command_id,)).fetchall()
                    if len(matches)>1:
                        raise _ConsumptionRefused(GatewayRefusal('authority','measurement_stop_ambiguous',boundary='pump_simulation'))
                    if matches:
                        measurement_stop=dict(matches[0]); owner=candidate
                        try:
                            mapping=self._stop_receipt_enrollment(derived=derived,projection=projection)
                        except Exception as exc:
                            raise _ConsumptionRefused(GatewayRefusal('authority','measurement_inbound_credential_refused',
                                boundary='f04_broker_verifier',detail=f'{type(exc).__name__}: {str(exc)[:180]}')) from exc
                        try:
                            from iot.f04_main_node import SyntheticMeasurementSource
                            source=mapping.synthetic_measurement_source
                            if type(source) is not SyntheticMeasurementSource:
                                raise ValueError('enrolled synthetic measurement source required')
                            # An established identity may receive a conflicting later
                            # report; F03 must classify that conflict without re-debit.
                            with owner.store._lock, owner.store._connect() as c:
                                established=c.execute('SELECT raw_message FROM pump_measurement_provenance WHERE run_command_id=?',
                                                      (command.command_id,)).fetchone()
                            if established is None or bytes(established[0]) == delivery.raw_payload:
                                measurement_source_identity=source.verify(node_id=command.node_id,environment=command.environment,
                                    resource_key=command.resource_key,operation_id=command.operation_id,
                                    run_command_id=command.command_id,stop_command_id=measurement_stop['command_id'],
                                    version=message.body.operation_version,raw=delivery.raw_payload)
                        except Exception as exc:
                            raise _ConsumptionRefused(GatewayRefusal('authority','measurement_source_unverified',
                                boundary='synthetic_measurement_source',detail=f'{type(exc).__name__}: {str(exc)[:180]}')) from exc
            if stop_result:
                try:
                    mapping = self._stop_receipt_enrollment(derived=derived, projection=projection)
                    binding = self._domain_coordinator._domains.get('pump')
                    from services.pump_simulation import PumpSimulation
                    if (not isinstance(binding,dict) or not isinstance(binding.get('service'),PumpSimulation) or
                            (binding.get('farm'),binding.get('plot')) != (command.farm,command.plot)):
                        raise ValueError('trusted stop owner unavailable')
                    owner = binding['service']
                except Exception as exc:
                    raise _ConsumptionRefused(GatewayRefusal('authority','stop_inbound_credential_refused',
                        boundary='f04_broker_verifier',detail=f'{type(exc).__name__}: {str(exc)[:180]}')) from exc
            try:
                if message.kind == 'operation_evidence':
                    # CP03: operation evidence carries no command identity, so it cannot
                    # go through admit_connected_receipt (which requires the command_id
                    # and the exact issued-wire digest). The ORIGINAL RUN is resolved
                    # from durable state inside this call, the issued wire is
                    # re-validated, F01's structural predicate runs, and the SAME
                    # authenticated-authority gate is applied -- nothing is bypassed.
                    applied = connected.admit_connected_operation_evidence(
                        self._ledger_conn, message, now_utc=self._now(),
                        source_id=source_id)
                else:
                    applied = connected.admit_connected_receipt(
                        self._ledger_conn, message, now_utc=self._now(),
                        source_id=source_id)
            except Exception as exc:              # noqa: BLE001
                raise _ConsumptionRefused(
                    GatewayRefusal(
                        'domain', 'connected_receipt_refused',
                        boundary='f03_connected',
                        detail=f'{type(exc).__name__}: {str(exc)[:400]}',
                        side_effect_attempted=True)) from exc
            state['applied'] = applied
            if stop_result and applied['outcome'] in ('applied','duplicate'):
                try:
                    self._persist_stop_receipt_provenance(owner=owner,command=command,applied=applied,
                        message=message,delivery=delivery,projection=projection,authority=authority_state,mapping=mapping)
                except Exception as exc:
                    # F03 may already have committed. Do not treat this as a clean
                    # receipt refusal or promote the incomplete evidence on replay.
                    raise _ConsumptionRefused(GatewayRefusal('domain','stop_provenance_incomplete',
                        boundary='pump_simulation',detail=f'{type(exc).__name__}: {str(exc)[:180]}',
                        side_effect_attempted=True)) from exc
            if measurement_stop is not None and applied['outcome'] in ('recorded_historical','duplicate'):
                try:
                    self._persist_measurement_provenance(owner=owner,command=command,applied=applied,message=message,
                        delivery=delivery,projection=projection,authority=authority_state,mapping=mapping,stop=measurement_stop,source_identity=measurement_source_identity)
                except Exception as exc:
                    raise _ConsumptionRefused(GatewayRefusal('domain','measurement_provenance_incomplete',
                        boundary='pump_simulation',detail=f'{type(exc).__name__}: {str(exc)[:180]}',
                        side_effect_attempted=True)) from exc
            # Re-read inside the lease: the receipt must be seen to be a fact before
            # the authority that permitted it can move.
            return applied

        try:
            ordered = self._coordinator.admit_under_lease(
                node_id=node_id, principal=derived.principal,
                session_id=getattr(message, 'session_id', None),
                message=message, consume=_consume)
        except _ConsumptionRefused as exc:
            result = self._refusal(exc.refusal)
            if exc.refusal.reason in ('stop_provenance_incomplete','measurement_provenance_incomplete'):
                result.update({'receipt_may_be_recorded': True,
                               'reconciliation_required': True, 'retry_eligible': False})
            return result
        except OrderingRefused as exc:
            # The supported F02 boundary refused this principal. That is an authority
            # refusal with a reason, not an ambiguous state -- and the durable effect
            # it would have permitted never happened, because consumption never ran.
            return self._refusal(GatewayRefusal(
                'authority', 'f02_receipt_authority_refused',
                boundary='f02_sessions',
                detail=f'{str(exc)[:200]}',
                context={'linearization': 'pre_admission_authority_refused',
                         'consumption_ran': False}))

        # ------------------------------------------------------------------ #
        # CP03: the SECOND effect. The receipt is durably applied; now the DOMAIN
        # may advance. This is a separate act with a separate verdict, and it is
        # driven by what the DEVICE said -- never by the fact that a wire was used.
        #
        # Idempotent: the reconciliation event is derived from the command identity
        # and receipt kind, so a redelivered receipt resolves the same event. A
        # failure here does NOT un-apply the receipt: the receipt is a durable fact
        # and the reconciliation is resumable, which is why it is reported as
        # outstanding rather than rolled back.
        # ------------------------------------------------------------------ #
        domain = {'domain_reconciled': False, 'domain_reconciliation': 'not_configured'}
        if message.kind == 'operation_evidence' and ordered['applied'].get('outcome') == 'conflict':
            domain = {'domain_reconciled':False,'domain_reconciliation':'measurement_conflict',
                      'domain_retry_eligible':False}
        elif self._domain_correlation_required:
            domain = self._reconcile_receipt_effect(
                message=message, applied=ordered['applied'])

        return {'outcome': 'acknowledged' if message.kind == 'ack' else 'recorded',
                'stage': None, 'reason': '', 'applied': ordered['applied'],
                'ack_is_completion': False,
                **domain,
                'f02_receipt_authority': ordered['authority'],
                'authority_corroborated_pre_and_post': True,
                'authority_linearization': ordered['ordering'],
                'authority_ordering': {
                    'ordering': ordered['ordering'],
                    'lease_generation': ordered['lease_generation'],
                    'revocation_excluded_during_admission':
                        ordered['revocation_excluded_during_admission'],
                    'cross_store_atomicity': ordered['cross_store_atomicity'],
                    'linearization_point': ordered['linearization_point'],
                },
                'superseded_by_concurrent_change': False,
                'wire_bytes_sha256': _sha256(delivery.raw_payload)}

    def _reconcile_receipt_effect(self, *, message, applied):
        """Advance the domain from an ADMITTED receipt, or report the work outstanding.

        Separated from admission on purpose. Admission answers "is this a true
        statement by the device about this command?"; reconciliation answers "what may
        the domain now do about it?". Collapsing them would let a receipt boundary
        silently become an execution authority.

        A refusal here is NOT a receipt refusal. The receipt is already durable, and
        reporting failure as though the receipt had been rejected would invite a
        redelivery that the inbox would (correctly) classify as a duplicate -- losing
        the distinction between "we could not advance" and "the device lied".
        """
        from iot import f03_ledger as ledger_mod

        # The command identity comes from the ADMITTED message body -- the value the
        # receipt boundary already verified to bind this receipt to an issued wire.
        # ``applied`` is the inbox's own record and does not necessarily carry it, so
        # reading it first produced an empty id and silently reported
        # 'no_durable_command' -- a false negative that would leave every reconciled
        # operation stranded. Read the body first; fall back to the inbox record only
        # if the body genuinely has no identity.
        command_id = getattr(message.body, 'command_id', None)
        if not command_id and isinstance(applied, dict):
            command_id = applied.get('command_id')
        if not command_id:
            command_id = getattr(applied, 'command_id', None)
        if not command_id:
            return {'domain_reconciled': False,
                    'domain_reconciliation': 'no_command_identity'}
        try:
            command = ledger_mod.get_command(self._ledger_conn, command_id)
        except Exception as exc:                      # noqa: BLE001
            return {'domain_reconciled': False,
                    'domain_reconciliation': 'command_unreadable',
                    'domain_detail': f'{type(exc).__name__}: {exc}'[:160]}
        if command is None:
            return {'domain_reconciled': False,
                    'domain_reconciliation': 'no_durable_command'}

        # NO summary is forwarded from here. The body's outcome and observed_at are
        # claims from this call site; the coordinator resolves the authoritative values
        # from the APPLIED durable receipt row in the accepted F03 owner. Passing them
        # along would make this boundary a second, weaker receipt authority, and a live
        # path that disagrees with the restart path about what the device said.
        try:
            result = self._domain_coordinator.reconcile_on_receipt(
                command, kind=message.kind)
        except Exception as exc:                      # noqa: BLE001
            # Outstanding work, resumable by a reconciliation worker, and it must not
            # be retried on the wire.
            return {'domain_reconciled': False,
                    'domain_reconciliation': 'unfinished',
                    'domain_retry_eligible': False,
                    'domain_resumable': True,
                    'domain_detail': f'{type(exc).__name__}: {exc}'[:200]}
        return {'domain_reconciled': bool(result.get('domain_advanced')),
                'domain_reconciliation': result.get('axis'),
                'domain_status': result.get('status'),
                'domain_effect_is_not_device_execution': True,
                'wire_transmission_is_not_domain_confirmation': True,
                'domain_retry_eligible': False,
                'domain_resumable': not result.get('domain_advanced')}

    def _reconciliation_refusal(self, charge):
        """An authority state that cannot be established. Deliberately NOT retryable."""
        self._refused += 1
        self._stage_counts['reconciliation'] = \
            self._stage_counts.get('reconciliation', 0) + 1
        return {'outcome': 'reconciliation_required', 'stage': 'reconciliation',
                'reason': charge.subject, 'detail': charge.detail,
                'boundary': 'f04_connected_authority',
                'retry_eligible': False,
                'established_disposition': False,
                'ack_is_completion': False,
                'charge': charge.as_evidence()}

    def _require_correspondence(self, *, state, message, projection):
        """The receipt must agree with the COMPLETE projection, field by field.

        A projection field with no value refuses. CP01-R1's loop skipped a missing
        expectation (``if theirs is None: continue``), which meant an incomplete
        projection silently satisfied correspondence for every field it did not
        carry -- the loop looked like an enforcement and behaved like an absence.
        """
        from iot.f04_connected_authority import ReconciliationCharge

        authority = state['authority']
        observed = {
            'node_id': authority.node_id,
            'session_id': authority.session_id,
            'boot_id': authority.boot_id,
            'credential_version': authority.credential_version,
            'binding_revision': authority.binding_revision,
        }
        # Fields F02 owns are compared to the F02 read; fields the ledger owns are
        # compared to the ledger projection. Both halves are required.
        for field in ('node_id', 'session_id', 'boot_id', 'binding_revision'):
            expected_value = projection.get(field)
            if expected_value is None:
                raise ReconciliationRequired(ReconciliationCharge(
                    node_id=str(projection.get('node_id') or ''),
                    subject=f'{field}_missing_from_projection',
                    detail=f'the command projection carries no {field}; a receipt '
                           f'cannot be shown to correspond to a command whose {field} '
                           f'was never established',
                    observed={'projection': dict(projection)}))
            if str(observed[field]) != str(expected_value):
                raise _CorrespondenceRefused(GatewayRefusal(
                    'authority', f'receipt_{field}_not_the_command_{field}',
                    boundary='f02_sessions',
                    detail=f'F02 current {field} is {observed[field]!r} but the '
                           f'command was issued under {expected_value!r}'))
        # The message's own claim must also agree with the current F02 authority.
        for field in ('node_id', 'boot_id', 'session_id', 'binding_revision'):
            if str(getattr(message, field, None)) != str(observed[field]):
                raise _CorrespondenceRefused(GatewayRefusal(
                    'authority', f'receipt_{field}_not_current_in_f02',
                    boundary='f02_sessions',
                    detail=f'message {field} contradicts the current F02 {field}'))


    # ------------------------------------------------------------------ #
    # Outbound: F03 command bridge
    # ------------------------------------------------------------------ #
    def issue_command(self, *, submission, wire_frame: dict | None = None,
                      authority=None):
        """Issue ONE command end to end from a submission that names no command.

        CP02 A3. CP01 exposed ``submit_connected(submission, wire_frame=...)``, which
        required the caller to supply a frame *naming a command id that did not exist
        yet*. Every caller therefore had to pre-create the command through
        ``ledger.submit`` and hand the frame back in -- which is exactly what the CP01
        "gateway integration" test did. It proved that a replay could re-resolve an
        existing row. It did not prove that a command could be created, prepared,
        bound and queued, and its own name said otherwise.

        This is the real orchestration, in this order:

        1. refuse if the ledger is not admitted;
        2. refuse a caller-supplied frame -- accepting one would let a command id or a
           body be smuggled back in, restoring the defect;
        3. read the *current* F03 authority for the submission's node from durable
           state and refuse if there is none: a command cannot be issued to a
           connection the ledger does not currently consider authorized, and the
           authority is never taken from a caller argument;
        4. mint the command id **here** and build the exact F01 frame from the
           submission and that identity -- so the frame is derived, not supplied;
        5. submit with that explicit id, which records the ledger row and its outbox
           intent in ONE transaction;
        6. verify the durable row is the command that was framed, and that the issued
           wire binding is exactly the bytes that were built.

        A residue cannot dispatch. If step 5 succeeds and step 6 fails, the command
        exists with no issued wire; both ``f03_outbox``'s issued-wire gate and the
        adapter's own re-read refuse it, and that is asserted rather than assumed.

        Repetition is idempotent and creates nothing new: the same request resolves to
        the same command, and ``bind_issued_wire`` refuses a second, different
        binding.
        """
        if self._ledger_conn is None:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'no_admitted_ledger', boundary='f03_connected'))
        if wire_frame is not None:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'caller_supplied_wire_frame', boundary='f03_connected',
                detail='issue_command derives the issued frame from the submission and '
                       'the durable command; a caller-supplied frame would let a '
                       'command id or a body bypass that derivation'))
        if submission is None:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'submission_required', boundary='f03_connected'))
        # Submission is distinct from publication: resolve the pump owner only from
        # trusted gateway construction, and commit its exact original-run admission
        # before F03 can supersede anything. Dispatch and the transport consumer
        # remain fail-closed until the consuming publication fence is qualified.
        stop_owner = None
        if getattr(submission, 'intent', None) == 'pump_stop':
            from services.pump_simulation import PumpSimulation
            binding = self._domain_coordinator._domains.get('pump')
            if (not isinstance(binding, dict) or not isinstance(binding.get('service'), PumpSimulation)
                    or submission.resource.resource_type != 'pump'
                    or submission.scope.mode != 'simulation'
                    or submission.scope.environment != self._environment
                    or (binding.get('farm'), binding.get('plot')) !=
                       (submission.scope.farm, submission.scope.plot)):
                raise GatewayRefused(GatewayRefusal(
                    'domain', 'stop_original_run_gate_unavailable',
                    boundary='f04_domain_reconciliation', side_effect_attempted=False))
            stop_owner = binding['service']
            try:
                admitted = stop_owner.authorize_stop(ledger=self._ledger_conn,
                                                       submission=submission, now=self._clock())
                if admitted['state'] == 'authorized':
                    stop_owner.validate_stop_authorization(ledger=self._ledger_conn,
                                                           submission=submission, now=self._clock())
                elif admitted['state'] != 'queued':
                    raise ValueError('stop has unresolved or terminal publication state')
            except Exception as exc:              # noqa: BLE001
                raise GatewayRefused(GatewayRefusal(
                    'domain', 'stop_owner_admission_refused', boundary='pump_simulation',
                    detail=f'{type(exc).__name__}: {str(exc)[:180]}',
                    side_effect_attempted=False)) from exc

        import uuid

        from iot import f03_connected as connected
        from iot import f03_ledger as ledger

        node_id = getattr(getattr(submission, 'device', None), 'node_id', None)
        if not node_id:
            raise GatewayRefused(GatewayRefusal(
                'bridge', 'submission_names_no_node', boundary='f03_connected'))

        # One F03 IMMEDIATE transaction serializes history validation, exact
        # request identity, submission/supersession, F01 construction and binding.
        # Owner admission/binding remains in its separate store outside this lock.
        now = self._now()
        command_id = 'cmd-' + uuid.uuid4().hex
        try:
            with ledger.issuance_transaction(self._ledger_conn):
                current = connected.current_authority(self._ledger_conn, node_id)
                if (current.device_id != submission.device.device_id or
                        submission.scope.mode != 'simulation' or submission.scope.environment != self._environment):
                    raise ValueError('submission does not match current issuance authority or deployment')
                if authority is not None and getattr(authority, 'authority_revision', None) != current.authority_revision:
                    raise ValueError('caller authority is not current')
                existing = ledger.find_by_request(self._ledger_conn, submission.scope, submission.request_id)
                # Validate every persisted issuance, including immutable snapshots,
                # before allocating or claiming an idempotent replay is qualified.
                seq = connected.next_durable_command_sequence(self._ledger_conn, node_id=node_id,
                    boot_id=current.boot_id, mode=submission.scope.mode, environment=self._environment)
                if existing is not None:
                    result = ledger.submit(self._ledger_conn, submission, now_utc=now,
                                           command_id=command_id, _join_issuance=True)
                    if result.outcome == 'idempotent_replay':
                        # A legacy missing-wire record is not reconstructible. Never
                        # mint a replacement or report an incomplete issuance as success.
                        row = self._ledger_conn.execute(
                            'SELECT wire_payload,wire_sha256,wire_session_id FROM f03_command_ledger WHERE command_id=?',
                            (existing.command_id,)).fetchone()
                        if row is None or row[0] is None or not row[1] or not row[2]:
                            raise ValueError('legacy incomplete issuance cannot be recovered')
                        snapshot = self._ledger_conn.execute(
                            'SELECT wire_session_id,wire_credential_id,wire_device_id,wire_issuer_node,wire_authority_revision '
                            'FROM f03_command_ledger WHERE command_id=?',(existing.command_id,)).fetchone()
                        if tuple(snapshot) != (current.session_id,current.credential_id,current.device_id,
                                                current.node_id,current.authority_revision):
                            raise ValueError('issued authority no longer current')
                        replay_wire = connected._revalidated_command(self._ledger_conn, {'command_id':existing.command_id,
                            'node_id':existing.node_id,'wire_payload':bytes(row[0]),'wire_sha256':row[1]})
                        if replay_wire.binding_revision != current.binding_revision:
                            raise ValueError('issued binding revision is no longer current')
                else:
                    frame = connected.build_connected_command(
                        command=_FrameCommand(command_id=command_id,
                            operation_id=submission.operation.operation_id,
                            operation_version=_require_operation_version(submission.operation),
                            resource_type=submission.resource.resource_type,
                            resource_key=submission.resource.resource_key,intent=submission.intent,
                            parameters=dict(submission.parameters or {}),expires_at_utc=submission.expires_at_utc,
                            node_id=node_id), command_boot_id=current.boot_id,session_id=current.session_id,
                        sequence=seq,event_id=f'ev-out-{command_id}',binding_revision=current.binding_revision,
                        mode='simulation',environment=self._environment,sent_at_utc=now)
                    result = ledger.submit(self._ledger_conn,submission,now_utc=now,command_id=command_id,
                                           _join_issuance=True)
                    if result.command is not None and result.command.command_id == command_id:
                        digest = connected.bind_issued_wire(self._ledger_conn,command_id=command_id,
                                                           frame=frame,now_utc=now,_join_issuance=True)
                        if connected.current_authority(self._ledger_conn,node_id) != current:
                            raise ValueError('authority changed during issuance')
                        if connected.issued_wire_digest(self._ledger_conn,command_id) != digest:
                            raise ValueError('issued wire binding is not durable')
        except Exception as exc:                  # noqa: BLE001
            raise GatewayRefused(GatewayRefusal(
                'domain','durable_issuance_refused',boundary='f03_connected',
                detail=f'{type(exc).__name__}: {str(exc)[:180]}',side_effect_attempted=False)) from exc

        if stop_owner is not None and result.command is not None and result.outcome in ('recorded','idempotent_replay'):
            try:
                stop_owner.bind_stop_command(ledger=self._ledger_conn, submission=submission,
                                             command_id=result.command.command_id, now=self._clock())
            except Exception as exc:              # noqa: BLE001
                # Owner binding remains a separate transaction. An issued F03
                # residue cannot reach transport while the stop guards stay closed.
                raise GatewayRefused(GatewayRefusal(
                    'domain', 'stop_owner_binding_refused', boundary='pump_simulation',
                    detail=f'{type(exc).__name__}: {str(exc)[:180]}',side_effect_attempted=True)) from exc
        return result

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

        # ------------------------------------------------------------------ #
        # CP03: correlate BEFORE the wire, as a separate named effect.
        #
        # The correlation step performs NO domain transition -- it reads the
        # accepted F03 preparation and records the durable link. So a transport
        # refusal that follows it has nothing to unwind, which is exactly why the
        # ordering is correlate-then-transmit and not the reverse.
        # ------------------------------------------------------------------ #
        from iot import f03_ledger as ledger_mod
        durable_command = ledger_mod.get_command(self._ledger_conn, claim.command.command_id)
        if durable_command is None:
            raise GatewayRefused(GatewayRefusal('bridge', 'durable_command_missing',
                                                boundary='f03_ledger'))
        correlation = None
        stop_context = None
        # The wire projection now makes stops structurally buildable. Do not widen
        # network authority until the original-run owner/version check is integrated.
        if durable_command.intent == 'pump_stop':
            # Reconstitute the request from F03's durable command, never the
            # caller-held Claim.command or a caller-supplied publication permit.
            # This consumes the owner pre-reservation check but does not confer
            # dispatch permission or manufacture a possibly-sent event.
            binding = self._domain_coordinator._domains.get('pump')
            if isinstance(binding, dict) and binding.get('service') is not None:
                try:
                    from types import SimpleNamespace
                    from services.pump_simulation import PumpSimulation
                    from iot.f03_contracts import (CommandSubmission, LedgerScope, DeviceIdentity,
                                                   ResourceIdentity, OperationIdentity)
                    owner = binding['service']
                    c = durable_command
                    if (not isinstance(owner, PumpSimulation) or
                            (binding.get('farm'), binding.get('plot')) != (c.farm, c.plot) or
                            c.environment != self._environment):
                        raise ValueError('pump owner scope mismatch')
                    submission = CommandSubmission(
                        scope=LedgerScope(c.mode,c.environment,c.tenant_id,c.farm,c.plot),
                        request_id=c.request_id, device=DeviceIdentity(c.node_id,c.device_id),
                        resource=ResourceIdentity(c.resource_type,c.farm,c.plot,c.window_id,c.resource_key),
                        operation=OperationIdentity(c.operation_id,c.operation_version),
                        intent=c.intent, parameters=c.parameters, expires_at_utc=c.expires_at_utc,
                        authorization=SimpleNamespace(reference=c.authorization_reference))
                    if submission.request_digest() != c.request_digest:
                        raise ValueError('durable request digest mismatch')
                    owner.validate_queued_stop_claim(ledger=self._ledger_conn,submission=submission,
                        command_id=c.command_id,attempt_no=claim.attempt_no,owner_token=owner_token,
                        now=self._clock())
                    # Persist uncertainty before the F03 reservation. This is
                    # not itself a dispatch permit; the transport guard remains
                    # closed until the full consumer is qualified.
                    owner.record_stop_publication_intent(ledger=self._ledger_conn,submission=submission,
                        command_id=c.command_id,attempt_no=claim.attempt_no,owner_token=owner_token,
                        now=self._clock())
                    stop_context = (owner,submission,owner_token)
                except Exception as exc:          # noqa: BLE001
                    return {**self._refusal(GatewayRefusal(
                        'domain', 'stop_owner_claim_refused', boundary='pump_simulation',
                        detail=f'{type(exc).__name__}: {str(exc)[:180]}')),
                        'domain_correlated':False, 'wire':'not_attempted',
                        'delivery_state': DELIVERY_STATE_DEFINITELY_NOT_INVOKED}
            if stop_context is None:
                return {**self._refusal(GatewayRefusal(
                    'domain', 'stop_original_run_gate_unavailable', boundary='f04_domain_reconciliation',
                    detail='stop publication remains disabled pending the consuming fence')),
                    'domain_correlated': False, 'wire': 'not_attempted',
                    'delivery_state': DELIVERY_STATE_DEFINITELY_NOT_INVOKED}
        if self._domain_correlation_required and stop_context is None:
            try:
                correlation = self._domain_coordinator.correlate(durable_command)
            except Exception as exc:                  # noqa: BLE001
                # A correlation refusal happens BEFORE any transmission, so it is a
                # clean refusal: nothing left the host and nothing moved in the
                # domain. It must never be reported as safely retryable on a wire
                # that was never used.
                return {**self._refusal(GatewayRefusal(
                    'domain', 'domain_correlation_refused',
                    boundary='f04_domain_reconciliation',
                    detail=f'{type(exc).__name__}: {exc}'[:200],
                    side_effect_attempted=False)),
                    'domain_correlated': False,
                    'wire': 'not_attempted',
                    'delivery_state': DELIVERY_STATE_DEFINITELY_NOT_INVOKED,
                    'domain_effect_is_not_device_execution': True,
                    'ack_is_completion': False}

        adapter = _OutboxTransportAdapter(
            transport=self._transport, conn=self._ledger_conn,
            command_id=claim.command.command_id, attempt_no=claim.attempt_no,
            topic_for=self._down_topic_for(claim.command),
            gateway=self, stop_context=stop_context)

        try:
            if self._active_outbox_adapter is not None:
                raise outbox.DispatchInterrupted('gateway dispatch already active')
            if stop_context is not None:
                if self._active_stop_adapter is not None:
                    raise outbox.DispatchInterrupted('stop dispatch already active')
                self._active_stop_adapter = adapter
            self._active_outbox_adapter = adapter
            try:
                outcome = outbox.dispatch(self._ledger_conn, claim, adapter,
                                          now_utc=self._now())
            finally:
                if self._active_stop_adapter is adapter:
                    self._active_stop_adapter = None
                if self._active_outbox_adapter is adapter:
                    self._active_outbox_adapter = None
        except (outbox.DispatchInterrupted, Exception) as exc:  # noqa: BLE001
            # Once transport invocation is entered, even an unexpected exception or
            # a failure persisting SENT cannot prove non-transmission. The durable
            # reservation remains the no-replay boundary. Do not mask programming
            # errors that occurred before that boundary, except the outbox's explicit
            # conservative interruption.
            if not isinstance(exc, outbox.DispatchInterrupted) and not adapter.transport_entered:
                raise
            if stop_context is not None and not adapter.transport_entered:
                return {'outcome':'refused','reason':'stop_publication_gate_closed',
                        'wire':'not_attempted','retry_eligible':False,'domain_correlated':False,
                        'admission_observed':adapter.admission_observed,
                        'delivery_state': (
                            DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND
                            if adapter.refused_before_send
                            else DELIVERY_STATE_DEFINITELY_NOT_INVOKED),
                        'ack_is_completion':False,'physical_delivery':False}
            # The adapter reported that it may have transmitted. The attempt stays
            # CLAIMED and is never resent automatically. This must NOT be reported as a
            # refusal: that would invite a retry of a possibly-delivered command.
            if correlation is not None:
                # Possibly-sent is exactly the state the durable link must describe:
                # the domain operation is known and bound, the wire outcome is unknown,
                # and the command is NOT retryable merely because the link resolved.
                self._domain_coordinator.resolve_after_wire(
                    claim.command, correlation=correlation)
            interrupted_state = (
                DELIVERY_STATE_UNKNOWN_AFTER_INTERRUPTION
                if adapter.transport_reported_dispatched
                else DELIVERY_STATE_POSSIBLY_SENT)
            return {'outcome': 'possibly_sent', 'verdict_class': 'uncertain',
                    'retry_eligible': False, 'physical_delivery': False,
                    'ack_is_completion': False,
                    'wire': 'possibly_sent',
                    'delivery_state': interrupted_state,
                    'transport_entered': adapter.transport_entered,
                    'transport_reported_dispatched': adapter.transport_reported_dispatched,
                    'admission_observed': adapter.admission_observed,
                    'domain_correlated': bool(correlation is not None),
                    'domain_effect_is_not_device_execution': True,
                    'wire_transmission_is_not_domain_confirmation': True,
                    'reason': 'dispatch interrupted after possible transmission',
                    'durable_state': 'CLAIMED (reservation retained)'}

        # The wire step has an outcome. Record the correlation as resolved ONLY for a
        # command that actually reached the wire, so the durable link describes what
        # happened rather than what was attempted.
        wire_verdict = ('transmitted' if outcome.outcome in ('dispatched', 'sent')
                        else 'refused')
        if wire_verdict == 'transmitted':
            delivery_state = DELIVERY_STATE_ACKNOWLEDGED
        elif adapter.refused_before_send:
            delivery_state = DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND
        else:
            delivery_state = DELIVERY_STATE_DEFINITELY_NOT_INVOKED
        if correlation is not None:
            if wire_verdict == 'transmitted':
                self._domain_coordinator.resolve_after_wire(
                    claim.command, correlation=correlation)
            else:
                self._domain_coordinator.abandon_before_wire(
                    claim.command, correlation=correlation, reason=outcome.reason)

        return {
            'outcome': outcome.outcome,
            'reason': outcome.reason,
            # The two effects, named separately. A caller reading only one must not be
            # able to mistake a wire result for a domain result.
            'wire': wire_verdict,
            'delivery_state': delivery_state,
            'domain_correlated': bool(correlation is not None),
            # Correlating a WINDOW command creates the vent operation -- a real domain
            # effect that precedes the wire. It is still not device execution, and it
            # still does not confirm anything about position.
            'correlation_had_domain_effect': bool(
                correlation is not None
                and getattr(correlation, 'domain_effect', False)),
            'domain_effect_is_not_device_execution': True,
            'wire_transmission_is_not_domain_confirmation': True,
            'ack_is_completion': False,
            # A definite transport refusal reaches us as outcome='failed' with reason
            # TRANSPORT_REFUSED -- it is a TRANSPORT verdict, never a domain one. Any
            # other non-dispatched outcome is an outbox/domain gate and stays 'domain'.
            'verdict_class': ('transport'
                              if (outcome.outcome == 'refused'
                                  or outcome.reason in outbox.SAFE_RETRY_REASONS)
                              else 'domain'),
            'command_id': outcome.command_id,
            'attempt_no': outcome.attempt_no,
            'retry_eligible': (durable_command.intent != 'pump_stop'
                               and outcome.reason in outbox.SAFE_RETRY_REASONS),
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
    def _authorization_refusal(self, exc, message) -> dict:
        """Refuse when a sealed G01 authorization cannot be built. Nothing was written."""
        return self._refusal(GatewayRefusal(
            'authority', 'g01_authorization_unavailable',
            boundary='g01_connected_ingress', side_effect_attempted=False,
            detail=f'{exc.field}: {exc.detail}'[:200],
            context={'g01_field': exc.field,
                     'node_id': getattr(message, 'node_id', None),
                     'kind': getattr(message, 'kind', None)}))

    def _correspondence_refusal(self, exc, message) -> dict:
        """Refuse a delivery whose wire claim is not the authorized operation."""
        return self._refusal(GatewayRefusal(
            G01_STAGE_TO_STAGE.get(exc.stage, 'authority'),
            f'g01_{exc.stage}', boundary='g01_connected_ingress',
            detail=str(exc)[:200], side_effect_attempted=False,
            context={'g01_stage': exc.stage, 'g01_reason': exc.reason,
                     'node_id': getattr(message, 'node_id', None),
                     'binding_revision': getattr(message, 'binding_revision', None)}))

    def _refusal(self, refusal: GatewayRefusal) -> dict:
        self._count(refusal)
        return {'outcome': 'refused', 'stage': refusal.stage,
                'reason': refusal.reason, 'detail': refusal.detail,
                'boundary': refusal.boundary,
                # CP02: a refusal is NEVER a completion, and it says so explicitly
                # rather than by omission. A caller reading only for the absence of a
                # success flag must not be able to mistake silence for acceptance;
                # and a receipt refused after the ordering boundary saw authority
                # move must not be retried as if nothing had happened.
                'ack_is_completion': False,
                'established_disposition': False,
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
def _require_operation_version(operation):
    """Read the operation version from the domain operation, refusing to invent one.

    SC02. The real field is ``OperationIdentity.operation_version``. A ``getattr`` with
    a default could not distinguish "the submission says version 1" from "the
    submission says nothing", and the wrong field name made every operation version 1
    while still looking successful. Both failures are closed here: the field is read by
    its real name, and a missing, absent or non-positive value is a definite refusal.
    """
    version = getattr(operation, 'operation_version', None)
    if version is None:
        raise ValueError(
            'the submission operation does not state an operation_version; a command '
            'must not be issued at an invented version')
    if type(version) is not int or version < 1:
        raise ValueError(
            f'operation_version {version!r} is not a positive integer')
    return version


DELIVERY_STATE_DEFINITELY_NOT_INVOKED = 'DEFINITELY_NOT_INVOKED'
DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND = 'DEFINITELY_REFUSED_BEFORE_SEND'
DELIVERY_STATE_POSSIBLY_SENT = 'POSSIBLY_SENT'
DELIVERY_STATE_ACKNOWLEDGED = 'ACKNOWLEDGED'
DELIVERY_STATE_UNKNOWN_AFTER_INTERRUPTION = 'UNKNOWN_AFTER_INTERRUPTION'

DELIVERY_STATES = (
    DELIVERY_STATE_DEFINITELY_NOT_INVOKED,
    DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND,
    DELIVERY_STATE_POSSIBLY_SENT,
    DELIVERY_STATE_ACKNOWLEDGED,
    DELIVERY_STATE_UNKNOWN_AFTER_INTERRUPTION,
)


def classify_durable_delivery_state(conn, command_id: str, attempt_no: int, *,
                                    interrupted_owner: bool = False) -> str:
    """Classify the durable F03 outbox attempt state without conflating uncertainty."""
    row = conn.execute(
        'SELECT state, reserved_at_utc, sent_at_utc, failure_reason '
        'FROM f03_command_outbox WHERE command_id=? AND attempt_no=?',
        (command_id, attempt_no)).fetchone()
    if row is None:
        return DELIVERY_STATE_DEFINITELY_NOT_INVOKED
    state, reserved_at, sent_at, failure_reason = row
    if state == 'SENT' and sent_at is not None:
        return DELIVERY_STATE_ACKNOWLEDGED
    if state == 'CLAIMED' and reserved_at is not None and sent_at is None:
        return (DELIVERY_STATE_UNKNOWN_AFTER_INTERRUPTION
                if interrupted_owner else DELIVERY_STATE_POSSIBLY_SENT)
    if state == 'ABANDONED' and reserved_at is not None and sent_at is None:
        reason = failure_reason or ''
        if (reason == 'TRANSPORT_REFUSED' or
                reason.startswith('pre_publish_refused') or
                reason.startswith('command_expired_before_dispatch')):
            return DELIVERY_STATE_DEFINITELY_REFUSED_BEFORE_SEND
    if reserved_at is None and sent_at is None:
        return DELIVERY_STATE_DEFINITELY_NOT_INVOKED
    return DELIVERY_STATE_UNKNOWN_AFTER_INTERRUPTION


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

    def __init__(self, *, transport, conn, command_id, attempt_no, topic_for, gateway, stop_context=None):
        self._transport = transport
        self._conn = conn
        self._command_id = command_id
        self._attempt_no = attempt_no
        self._topic = topic_for
        self._gateway = gateway
        self._stop_context = stop_context
        self._effecting_frame = None
        # Process-local observations, not reusable authority or durable receipts.
        self.admission_observed = False
        self.transport_entered = False
        self.refused_before_send = False
        self.transport_reported_dispatched = False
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
            "SELECT wire_payload, wire_payload_sha256, wire_sha256, expires_at_utc, "
            "       wire_session_id, mode, environment, wire_issuer_node "
            "FROM f03_command_ledger WHERE command_id=?", (self._command_id,)).fetchone()
        if row is None or row[0] is None:
            raise outbox.DispatchInterrupted(
                'persisted issued wire is absent; refusing to transmit anything else')

        # SC01. ``wire_payload`` is the RFC 8785 canonicalisation of the F01 **content**
        # envelope -- the issuance record, not the transmitted message. F01's own
        # ``validate_message`` only ever accepts the complete wrapper
        # ``{session_id, content, sha256}``. Handing the bare content to
        # ``OutboundFrame.for_command`` therefore put on the wire something no conforming
        # F01 peer would validate. The wrapper is reconstructed here, from the durable
        # issuance snapshot and nothing else: no current session is read, and no caller
        # argument contributes, so a replacement authority cannot change what this
        # command's bytes mean.
        content_bytes = bytes(row[0])
        content_sha = _sha256(content_bytes)
        if content_sha != row[1] or row[1] != row[2]:
            raise outbox.DispatchInterrupted(
                'persisted issued wire is internally inconsistent')

        import json as _json

        import rfc8785 as _rfc8785

        from iot import f01_contracts as _F01
        from iot import f03_wire as _wire

        try:
            content = _json.loads(content_bytes.decode('utf-8'))
        except Exception as exc:              # noqa: BLE001
            raise outbox.DispatchInterrupted(
                'persisted issuance snapshot is unreadable; refusing to transmit a '
                'message whose wrapper cannot be reconstructed') from exc
        if not isinstance(content, dict):
            raise outbox.DispatchInterrupted(
                'persisted issuance snapshot is not an F01 content envelope')

        # Re-derive the digest and canonical bytes to detect inconsistencies.  This
        # is not protection against coordinated changes to both payload and digest;
        # independent durable deployment and authority checks remain necessary.
        try:
            recomputed = _wire.wire_command_digest(content)
            canonical = _rfc8785.dumps(content)
        except Exception as exc:              # noqa: BLE001
            raise outbox.DispatchInterrupted(
                'persisted issuance snapshot is not canonically encodable') from exc
        if recomputed != row[2] or canonical != content_bytes:
            raise outbox.DispatchInterrupted(
                'persisted issuance snapshot does not re-derive to its recorded digest; '
                'the wrapper it implies is not the message that was issued')

        session_id = row[4]
        if not session_id:
            raise outbox.DispatchInterrupted(
                'the durable issuance snapshot names no session; a command that cannot '
                'state the authority it was issued under must not be transmitted')

        wrapper = {'session_id': str(session_id), 'content': content,
                   'sha256': recomputed}
        try:
            transmitted = _rfc8785.dumps(wrapper)
        except Exception as exc:              # noqa: BLE001
            raise outbox.DispatchInterrupted(
                'the reconstructed wrapper is not canonically encodable') from exc

        # Deployment comes from the durable command and the configured gateway,
        # never from the message being checked.  Neither the digest nor the
        # content's own mode is an independent deployment authorization.
        if self._gateway is not None and row[6] != self._gateway._environment:
            raise outbox.DispatchInterrupted('durable deployment differs from gateway')
        try:
            validated = _F01.validate_message(
                transmitted,
                expected_deployment=_F01.Deployment(row[5], row[6]),
                expected_protocol_version=_F01.PROTOCOL_VERSION_V3)
        except Exception as exc:              # noqa: BLE001
            raise outbox.DispatchInterrupted(
                f'the reconstructed F01 wrapper does not validate: '
                f'{type(exc).__name__}: {str(exc)[:160]}') from exc
        if validated.kind != 'command' or validated.content_sha256 != recomputed:
            raise outbox.DispatchInterrupted(
                'the validated wrapper is not this command\'s F01 v3 command message')

        # Re-read the independent durable command owner: digest agreement alone
        # cannot establish that a rehashed body still names the issued operation.
        from iot import f03_ledger as _ledger
        durable = _ledger.get_command(self._conn, self._command_id)
        body = content.get('body', {})
        expected_intent = _wire.INTENT_TO_WIRE.get(durable.intent, (None, None))[1] if durable else None
        if durable is None or (
                validated.node_id != durable.node_id or row[7] != durable.node_id
                or body.get('command_id') != durable.command_id
                or body.get('operation_id') != durable.operation_id
                or body.get('operation_version') != durable.operation_version
                or body.get('resource_type') != durable.resource_type
                or body.get('resource_key') != durable.resource_key
                or body.get('intent') != expected_intent
                or body.get('parameters') != _wire.command_wire_parameters(
                    durable.intent, durable.parameters)
                or body.get('expires_at') != durable.expires_at_utc):
            raise outbox.DispatchInterrupted(
                'issued wrapper contradicts the durable command identity')

        # Defence in depth at the actual effecting transport consumer. The
        # gateway issue/dispatch gates are still closed, but a pre-existing F03
        # stop could otherwise reach this adapter via a direct outbox call.
        # Owner and F03 checks are separate transactions and the simulator has
        # no qualified active-run target fence; do not infer safety from an
        # earlier owner check. Keep the reserved attempt conservative rather
        # than classifying this as a retryable transport refusal.
        if durable.intent == 'pump_stop':
            # Only the adapter actually registered by this gateway's dispatch may
            # consume. Neither a caller-constructed adapter nor stop_context itself
            # is authority; resolve all owner/transport/routing from the gateway.
            from iot.f04_mqtt_adapter import MqttTransport, MQTT_VERSION_5
            from iot.f04_broker_verifier import BrokerVerifier
            from iot.f02_sessions import SyntheticPrincipal
            from iot import f03_connected
            gateway = self._gateway
            binding = (gateway._domain_coordinator._domains.get('pump')
                       if gateway is not None else None)
            if (gateway is None or gateway._active_stop_adapter is not self or
                self._conn is not gateway._ledger_conn or self._transport is not gateway._transport or
                not isinstance(binding, dict) or self._stop_context is None):
                raise outbox.DispatchInterrupted('owner-to-device fence: trusted stop consumer unavailable')
            owner, submission, token = self._stop_context
            if (owner is not binding.get('service') or
                (binding.get('farm'), binding.get('plot')) != (durable.farm, durable.plot)):
                raise outbox.DispatchInterrupted('owner-to-device fence: trusted stop owner mismatch')
            try:
                owner.admit_reserved_stop_publication(ledger=self._conn, submission=submission,
                    command_id=self._command_id, attempt_no=attempt_no, owner_token=token,
                    now=gateway._clock())
                self.admission_observed = True
            except Exception as exc:
                raise outbox.DispatchInterrupted('stop final admission refused') from exc
            if (type(self._transport) is not MqttTransport or
                self._transport._config.protocol != MQTT_VERSION_5 or
                not self._transport._config.require_trusted_forwarding or
                type(self._transport._verifier) is not BrokerVerifier or
                self._topic != gateway._down_topic_for(durable) or
                self._topic != 'agrisense/down/' + durable.node_id):
                raise outbox.DispatchInterrupted('owner-to-device fence: trusted transport unavailable')
            try:
                current = f03_connected.current_authority(self._conn, durable.node_id)
                # This mapping is server-owned verifier enrollment, never F03 wire.
                mappings = [m for m in self._transport._verifier._mappings.values()
                            if m.node_id == durable.node_id and m.device_id == durable.device_id
                            and m.environment == gateway._environment
                            and m.credential_id is not None
                            and current is not None and m.credential_id == current.credential_id]
                if len(mappings) != 1:
                    raise ValueError('unique credential enrollment required')
                mapping = mappings[0]
                principal = SyntheticPrincipal(mapping.environment, mapping.principal_ref,
                                               mapping.credential_version)
                with gateway._coordinator.leases.acquire(durable.node_id, purpose='publication') as lease:
                    state = gateway._coordinator._read_authority(
                        principal, current.session_id, durable.node_id, generation=lease.generation)
                    if (state.node_id, state.session_id, state.boot_id, state.binding_revision,
                        state.credential_version) != (current.node_id, current.session_id,
                        current.boot_id, current.binding_revision, mapping.credential_version):
                        raise ValueError('F02 and F03 authority do not correspond')
                    fresh = gateway._clock()
                    consumed = owner.consume_reserved_stop_publication(ledger=self._conn, submission=submission,
                        command_id=self._command_id, attempt_no=attempt_no, owner_token=token,
                        wrapper_sha256=_sha256(transmitted), now=fresh)
                    # Consume is the bounded in-flight ordering point. This lease
                    # orders supported in-process revocation, not external writers.
                    now_utc = gateway._now()
                    from iot import f03_clock
                    from iot.f03_contracts import compare_instants
                    high_water = f03_clock.high_water(self._conn)
                    if (high_water is None or compare_instants(now_utc, high_water) < 0 or
                        compare_instants(now_utc, consumed['consumed_at_utc']) < 0):
                        raise ValueError('clock regressed after stop consumption')
            except Exception as exc:
                raise outbox.DispatchInterrupted('stop consuming handoff refused') from exc

        handoff_context = None
        if durable.intent == 'pump_stop':
            from contextlib import contextmanager
            from iot.f04_mqtt_adapter import MqttPrePublishRefused
            from iot import f03_outbox as _outbox, f03_ledger as _ledger, f03_clock as _clock
            from iot.f03_contracts import compare_instants

            @contextmanager
            def _ordered_handoff():
                # Linearization is the call to paho publish while this lease is
                # held. Consumption alone is not handoff. No DB transaction is
                # held here, and the lease exits before waiting for PUBACK.
                with gateway._coordinator.leases.acquire(durable.node_id, purpose='publication') as lease:
                    try:
                        latest = f03_connected.current_authority(self._conn, durable.node_id)
                        state = gateway._coordinator._read_authority(
                            principal, current.session_id, durable.node_id, generation=lease.generation)
                        if latest != current or (state.node_id, state.session_id, state.boot_id,
                                state.binding_revision, state.credential_version) != (
                                current.node_id, current.session_id, current.boot_id,
                                current.binding_revision, mapping.credential_version):
                            raise ValueError('authority changed before handoff')
                        live = _ledger.get_command(self._conn, self._command_id)
                        # Observe protective owner transitions again at handoff;
                        # this is a separate owner transaction, not an atomic
                        # cross-store or network-held lock.
                        owner_state = owner.get(durable.operation_id, now=gateway._clock())
                        claim = self._conn.execute(
                            'SELECT attempt_no,state,owner_token,reserved_at_utc,reserved_by,sent_at_utc '
                            'FROM f03_command_outbox WHERE command_id=? ORDER BY attempt_no',
                            (self._command_id,)).fetchall()
                        now = gateway._now()
                        high = _clock.high_water(self._conn)
                        if (high is None or compare_instants(now, high) < 0 or
                            compare_instants(now, consumed['consumed_at_utc']) < 0 or
                            live is None or live.disposition != 'AUTHORIZED' or
                            owner_state.get('status') != 'simulated_running' or
                            owner_state.get('version') != submission.operation.operation_version or
                            owner_state.get('resource_key') != durable.resource_key or
                            _outbox._authority_refusal(self._conn, live, now) is not None or
                            compare_instants(now, live.expires_at_utc) >= 0 or len(claim) != 1 or
                            claim[0][0:3] != (attempt_no, 'CLAIMED', token) or
                            not claim[0][3] or claim[0][4] != token or claim[0][5] is not None):
                            raise ValueError('reservation, authority, clock or expiry changed before handoff')
                    except Exception as exc:
                        raise MqttPrePublishRefused('stop authority refused before handoff') from exc
                    yield
            handoff_context = _ordered_handoff()

        payload = transmitted
        digest = _sha256(payload)

        # CP02 A4, two corrections at the same site:
        #
        # 1. The frame is a COMMAND, not telemetry. Reporting ``telemetry`` made the
        #    transport's own statement about what it carried false, which is how a
        #    command came to be auditable only by inference.
        # 2. The expiry is the command's REMAINING legitimate lifetime, from its own
        #    durable ``expires_at_utc`` and the server clock -- not the original
        #    lifetime, and not a constant. A command that expired in the outbox has no
        #    positive remainder, and ``OutboundFrame.for_command`` refuses to build a
        #    frame for it. That is a definite refusal, not an interruption: nothing
        #    was transmitted and nothing may be.
        try:
            frame = OutboundFrame.for_command(
                raw_payload=payload, topic=self._topic,
                expires_at_utc=row[3], now_utc=now_utc)
        except TransportRefused as exc:
            self.refused_before_send = True
            if durable.intent == 'pump_stop':
                raise outbox.DispatchInterrupted('consumed stop cannot be retried after frame refusal') from exc
            raise outbox.DispatchFailure(
                f'command_expired_before_dispatch: {exc}') from exc

        from iot.f04_mqtt_adapter import MqttPrePublishRefused
        try:
            self.transport_entered = True
            from iot.f04_mqtt_adapter import MqttTransport
            if type(self._transport) is MqttTransport:
                # The frame and adapter are checked again at actual publication.
                self._effecting_frame = frame
                try:
                    result = MqttTransport.dispatch(self._transport, frame,
                        handoff_context=handoff_context, _sender_adapter=self)
                finally:
                    self._effecting_frame = None
            else:
                # Broker-connected command dispatch has exactly one supported
                # effecting carrier. An arbitrary TransportPort cannot assert
                # equivalent publication-boundary authority merely by exposing
                # dispatch() or claiming a trusted forwarding configuration.
                # Keep the existing non-network unavailable port, and preserve
                # alternate in-process transports for the simulation environment.
                from iot.f04_transport import UnavailableTransport
                if (self._gateway is not None and
                        self._gateway._environment == 'broker' and
                        type(self._transport) is not UnavailableTransport):
                    self.transport_entered = False
                    self.refused_before_send = True
                    raise MqttPrePublishRefused('unsupported broker command transport')
                result = self._transport.dispatch(frame)
        except MqttPrePublishRefused as exc:
            # A consumed stop is never automatically replaced even when the
            # transport knows publication had not begun.
            self.refused_before_send = True
            if durable.intent == 'pump_stop':
                self.transport_entered = False  # transport proved publish was not invoked
                raise outbox.DispatchInterrupted('consumed stop pre-publish refusal') from exc
            raise outbox.DispatchFailure(f'pre_publish_refused: {exc}') from exc
        except TransportError as exc:
            # The adapter raised before establishing whether anything left. Treated as
            # UNKNOWN, not as a clean refusal.
            raise outbox.DispatchInterrupted(
                f'transport raised without a definite verdict: {type(exc).__name__}') from exc

        if result.outcome == 'refused':
            # Even a definite refusal cannot make a consumed stop retryable.
            self.refused_before_send = True
            if durable.intent == 'pump_stop':
                raise outbox.DispatchInterrupted('consumed stop transport refusal')
            raise outbox.DispatchFailure(result.reason or 'transport refused')
        if result.outcome != 'dispatched':
            raise outbox.DispatchInterrupted(
                f'transport reported an indeterminate outcome {result.outcome!r}')

        self.transport_reported_dispatched = True
        # ``content_sha256`` is the F01 digest of the **content** envelope; it is what
        # the ledger records and what receipts correlate on. ``transmitted_bytes_sha256``
        # is the digest of the bytes that actually left, which is the **wrapper**. They
        # cover different preimages and are never interchangeable, so neither is
        # reported under the other's name.
        self.sent.append({'command_id': self._command_id, 'attempt_no': attempt_no,
                          'content_sha256': row[2],
                          'transmitted_bytes_sha256': digest,
                          'topic': self._topic})
        return None
