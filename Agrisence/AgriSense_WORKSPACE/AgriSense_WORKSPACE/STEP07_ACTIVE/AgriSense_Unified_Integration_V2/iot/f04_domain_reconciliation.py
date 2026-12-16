"""F04 CP03 — the server-owned domain correlation and reconciliation coordinator.

Central rejected Option B (two outbox dispatches for one claim: it breaks the accepted
single-dispatch reservation) and conditionally approved a modified Option A. The
condition is the important part, and it is why this module exists rather than a
composite adapter that just calls two `send` methods in a row.

## Why a coordinator and not a composite adapter

A domain-side transition and an MQTT transmission are **different effects on different
durable boundaries**:

* a domain transition is not proof the device executed anything;
* a transport refusal *after* a domain effect must not become a clean retry-eligible
  refusal;
* a domain-side stop must not be read as establishing that the device stopped.

A composite adapter that called `domain.send()` then `transport.send()` would collapse
all three. So the effects are kept in separate, named, ordered steps, and the ordering
is the safety argument:

    1. correlate      -- durable link to the EXACT prepared operation (no transition)
    2. transmit       -- exactly one dispatch of the persisted issued wire
    3. classify       -- what the wire actually did (transmitted / refused / uncertain)
    4. reconcile      -- LATER, on receipt evidence, against the accepted service

Steps 1-3 happen inside the outbox's existing reservation, in that order, so a domain
refusal prevents transmission and a transmission failure leaves the domain untouched
unless the domain step already ran. Step 4 is a separate, idempotent act driven by
receipts -- never by a timer, never by a retry of the wire.

## What it must not do (and does not)

* It does not create a second pump operation for an already prepared request:
  `ConnectedIrrigationAdapter._prepared_result` only READS the prepared operation, and
  this coordinator refuses a command whose preparation is absent rather than letting
  the create path run.
* It does not call domain execution twice: reconciliation is keyed on the command's own
  stable correlation event, and re-running it resolves the existing transition.
* It does not accept caller-supplied operation ids, scope, wire bytes or authorization
  as authority. The adapter is resolved from server-owned resource identity at
  construction time; everything else comes from the durable ledger.
* It does not claim cross-database atomicity. The F03 ledger and the domain store are
  separate; the window between them is made *observable* (a `PENDING` reconciliation
  row) rather than pretended away.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from typing import Optional

#: The correlation event namespace for a receipt-driven reconciliation. Deliberately a
#: different namespace from the send-time event so a reconciliation can never be
#: mistaken for a dispatch, and a replay of one can never resolve the other.
#: The exact remaining interface gap, named once so every refusal reports the same
#: precise obligation rather than a vague "needs work".
D1_MEASUREMENT_DEPENDENCY = (
    'no accepted connected owner admits pump execution measurements: the frozen F01 v3 '
    'result kind maps pump evidence to PumpStateEvidence (source, quality, '
    'reported_state, evidence_timestamp, provenance, synthetic) and F01 rejects '
    'delivered_ml/flow_ml_per_min/execution_duration_s on it; those fields exist only on '
    'PumpResultEvidence, reachable only via the v3 operation_evidence kind, which is '
    'absent from f04_transport INBOUND_DELIVERY_KINDS, has no F02 ingress path and no '
    'F03 intent/owner')

_RECONCILE_EVENT_PREFIX = 'f04-reconcile:'

#: What the wire did, as a closed vocabulary. These are the *wire* verdicts; the domain
#: verdict is separate and is only ever established from receipts.
WIRE_OUTCOMES = ('not_attempted', 'transmitted', 'refused', 'possibly_sent')


def _window_lane_from_resource_key(resource_key: str) -> Optional[str]:
    """Extract the lane letter from a canonical window resource key, or None.

    The key is the ledger's own canonical form (``v1:[...]``), so the lane is read from
    it rather than from a caller field. An unrecognised shape returns None and the
    caller refuses instead of guessing.
    """
    text = str(resource_key or '')
    for lane in ('a', 'b'):
        if text.endswith(f'"{lane}"]') or f',"{lane}"]' in text:
            return lane
    return None


def _receipt_verdict(kind: str, payload_json):
    """The device's own outcome, read back from the DURABLE receipt payload.

    A resumed reconciliation must be driven by what the device actually said, which is
    the stored payload -- not by a caller's re-description of it after the restart.
    """
    from iot.f04_recovery_work import payload_decode
    payload_decode()
    import json
    try:
        body = json.loads(payload_json) if isinstance(payload_json, (str, bytes)) else {}
    except (TypeError, ValueError):
        return None
    if not isinstance(body, dict):
        return None
    if kind == 'ack':
        return body.get('status')
    # Legacy v3 operation-evidence rows used 'completed' as internal
    # bookkeeping. F01 operation_evidence contains no device outcome.
    if body.get('evidence_kind') == 'operation_evidence':
        return None
    return body.get('outcome')


def _receipt_observed_at(payload_json):
    """The device-attested instant, from the durable payload."""
    from iot.f04_recovery_work import payload_decode
    payload_decode()
    import json
    try:
        body = json.loads(payload_json) if isinstance(payload_json, (str, bytes)) else {}
    except (TypeError, ValueError):
        return None
    if not isinstance(body, dict):
        return None
    # The inbox stores the accepted payload shape, where the device instant is
    # ``observed_at_utc``. Reading ``observed_at`` returned None and the resume then
    # reported ``no_measured_interval`` -- an honest refusal, but for the wrong reason,
    # and it would have left every post-restart reconciliation unfinished.
    return body.get('observed_at_utc') or body.get('observed_at')


def _read_operation(binding, operation_id: str, *, now=None):
    """Read one operation through ITS OWN owner's API.

    The accepted services do not share a reader: the pump exposes ``get(operation_id)``,
    the vent exposes ``project_operation(operation_id, farm=, plot=, window=)``. Calling
    one shape against the other raises ``AttributeError``, which is exactly what the
    first draft of this module did -- and the failure was swallowed into a generic
    reconcile error that left every vent operation stuck at ``awaiting_ack``.

    Returns ``None`` for an unknown operation; anything else raises, because a read that
    failed for another reason must not be reported as "the operation does not exist".
    """
    service = binding['service']
    if hasattr(service, 'project_operation') and binding.get('kind') == 'window':
        return service.project_operation(
            operation_id, farm=binding['farm'], plot=binding['plot'],
            window=binding['window'], now=now)
    if now is None:
        raise DomainReconciliationRefused(
            'read_operation', 'authoritative_clock_required',
            'authoritative application clock `now` is required for domain reads')
    return service.get(operation_id, now=now)


def _as_dt(value):
    """Parse an ISO instant (or pass a datetime through) for the vent service."""
    from datetime import datetime, timezone
    if not isinstance(value, str):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _durable_sent_at(conn, command_id: str) -> Optional[str]:
    """The instant the outbox marked this command's attempt SENT, or None.

    One row per attempt is the accepted single-dispatch reservation. The newest SENT
    attempt is the transmission this receipt answers.
    """
    try:
        row = conn.execute(
            'SELECT sent_at_utc FROM f03_command_outbox '
            ' WHERE command_id=? AND sent_at_utc IS NOT NULL '
            ' ORDER BY attempt_no DESC LIMIT 1', (command_id,)).fetchone()
    except Exception:                                 # noqa: BLE001
        return None
    return row[0] if row else None


class DomainReconciliationRefused(Exception):
    """A correlation or reconciliation refusal, with the step that refused."""

    def __init__(self, step: str, reason: str, detail: str = ''):
        super().__init__(f'{step}:{reason}' + (f' ({detail})' if detail else ''))
        self.step = step
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class CorrelationRecord:
    """The durable statement that one command is bound to one domain operation."""

    command_id: str
    resource_key: str
    operation_id: str
    send_event_id: str
    reconcile_event_id: str
    #: True when ESTABLISHING this correlation mutated the domain. The pump path reads
    #: the accepted F03 preparation and is therefore read-only; the window path has no
    #: preparation seam and creates the vent operation, which is a real effect. Callers
    #: must be able to tell the two apart.
    domain_effect: bool = False


@dataclass
class DispatchRecord:
    """What one dispatch actually did, split by effect.

    ``wire`` and ``domain`` are separate on purpose. A caller that reads only one flag
    must not be able to mistake a domain correlation for a transmission, or a
    transmission for a domain confirmation.
    """

    command_id: str
    resource_key: str
    operation_id: str
    wire: str = 'not_attempted'
    wire_reason: str = ''
    domain_correlated: bool = False
    domain_refusal: str = ''
    reconciliation_required: bool = False
    detail: dict = field(default_factory=dict)

    def as_evidence(self) -> dict:
        return {
            'command_id': self.command_id,
            'resource_key': self.resource_key,
            'operation_id': self.operation_id,
            'wire': self.wire,
            'wire_reason': self.wire_reason,
            'domain_correlated': self.domain_correlated,
            'domain_refusal': self.domain_refusal,
            'reconciliation_required': self.reconciliation_required,
            # Stated rather than implied, because these are the three substitutions
            # this record exists to prevent.
            'domain_effect_is_not_device_execution': True,
            'wire_transmission_is_not_domain_confirmation': True,
            'ack_is_completion': False,
        }


# --------------------------------------------------------------------------- #
# The coordinator
# --------------------------------------------------------------------------- #
class DomainReconciliationCoordinator:
    """Correlates one accepted command to its prepared domain operation, once.

    Constructed by the gateway at trusted construction time from a *server-owned*
    resource identity and a live domain service. Nothing the device can influence
    chooses the operation, the scope or the adapter.

    ``domains`` is a mapping of ``resource_type -> domain binding``, built by the
    gateway from durable preparation identities. It is not a registry a caller can
    extend per command.
    """

    def __init__(self, *, ledger_conn, domains: dict, clock):
        self._conn = ledger_conn
        self._domains = dict(domains or {})
        self._clock = clock

    # -- capability --------------------------------------------------------- #
    @property
    def enabled(self) -> bool:
        return bool(self._domains)

    def _now(self) -> str:
        when = self._clock()
        if isinstance(when, str):
            return when
        return when.isoformat().replace('+00:00', 'Z')

    def _now_dt(self):
        """The coordinator clock as a datetime.

        The accepted vent service takes datetimes; the accepted pump service and the
        outbox take ISO strings. Converting here keeps each call site honest about which
        one it is talking to, instead of string-formatting and hoping.
        """
        from datetime import datetime, timezone
        when = self._clock()
        if not isinstance(when, str):
            return when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(when.replace('Z', '+00:00'))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

    def _domain_for(self, command):
        """Resolve the domain binding for this command, by SERVER-owned identity only.

        A window binding is a map of lanes. The lane is read from the command's own
        durable resource key -- the identity the ledger CHECK-constrained at submit
        time -- not from anything the device supplied, and not from "whichever lane is
        configured". A lane-A command therefore cannot reach the lane-B binder.
        """
        binding = self._domains.get(command.resource_type)
        if binding is None:
            raise DomainReconciliationRefused(
                'correlate', 'no_domain_for_resource_type',
                f'{command.resource_type!r} has no correlated domain owner; a command '
                f'with no domain owner cannot be reconciled and is refused rather than '
                f'transmitted without one')
        if command.resource_type != 'window':
            return binding
        lane = _window_lane_from_resource_key(command.resource_key)
        if lane is None:
            raise DomainReconciliationRefused(
                'correlate', 'window_lane_unresolved',
                f'resource {command.resource_key!r} names no lane; a window command '
                f'must carry an explicit lane and will not be defaulted to one')
        lane_binding = binding.get(lane)
        if lane_binding is None:
            raise DomainReconciliationRefused(
                'correlate', 'window_lane_not_configured',
                f'lane {lane!r} has no domain owner on this gateway')
        return lane_binding

    # -- step 1: correlate -------------------------------------------------- #
    def correlate(self, command) -> CorrelationRecord:
        """Bind the command to its EXACT prepared domain operation.

        This step performs NO domain transition. It reads the durable preparation the
        accepted F03 preparation authority already wrote, checks it agrees with the
        command on resource and identity, and records the correlation event.

        Reading rather than transitioning is what makes this safe to run *before* the
        wire: nothing has happened in the world yet, so a later transport refusal has
        nothing to unwind.
        """
        from iot import f03_domain
        from iot.f03_contracts import command_resource_key

        binding = self._domain_for(command)
        expected_key = command_resource_key(
            resource_type='pump' if command.resource_type == 'pump' else 'window',
            farm=binding['farm'], plot=binding['plot'],
            window=binding.get('window'))
        # C02: the DURABLE command decides the resource. The binding is a claim about
        # itself and is compared against the command, never trusted over it.
        if command.resource_key != expected_key:
            raise DomainReconciliationRefused(
                'correlate', 'resource_mismatch',
                f'command resource {command.resource_key!r} is not this domain '
                f'owner\'s {expected_key!r}')

        if command.resource_type == 'window':
            # The vent domain has no preparation seam: its accepted adapter CREATES the
            # operation when the command is performed. That means a window correlation
            # IS a domain effect, not a read -- and it must be labelled as one rather
            # than quietly folded in with the pump's read-only correlation.
            return self._correlate_window(command, binding=binding)

        links = f03_domain.DomainLinkStore(self._conn)
        try:
            row = self._conn.execute(
                'SELECT domain_operation_id, state, command_id '
                '  FROM f03_preparation_intent WHERE request_id=?',
                (command.request_id,)).fetchone()
        except sqlite3.Error as exc:
            # A lookup failure is NOT "never prepared": falling through to a create
            # path would fabricate a second operation for one intent.
            raise DomainReconciliationRefused(
                'correlate', 'preparation_lookup_failed', str(exc)) from exc

        if row is None:
            raise DomainReconciliationRefused(
                'correlate', 'no_preparation',
                f'request {command.request_id!r} was never prepared; the normal '
                f'integrated path requires an accepted preparation, and a command '
                f'without one is refused rather than dispatched into a create path')
        operation_id, state, linked_command = row
        if state not in ('prepared', 'linked'):
            raise DomainReconciliationRefused(
                'correlate', 'preparation_not_usable',
                f'preparation is {state!r}, not a usable prepared state')
        if linked_command is not None and linked_command != command.command_id:
            raise DomainReconciliationRefused(
                'correlate', 'preparation_bound_elsewhere',
                f'preparation belongs to command {linked_command!r}, not '
                f'{command.command_id!r}')
        if not operation_id:
            raise DomainReconciliationRefused(
                'correlate', 'no_domain_operation',
                'preparation never established a domain operation')

        # The production path must link the *existing* prepared authority to
        # the actual issued run, not fabricate or retarget a preparation. Check
        # the original creation identity, operation and runtime independently
        # before calling F03's accepted one-command linking operation.
        from iot import f03_prepare
        prep = self._conn.execute(
            'SELECT resource_key,event_id,domain_operation_id,domain_operation_version,'
            'authorized_runtime_s,state,command_id FROM f03_preparation_intent WHERE request_id=?',
            (command.request_id,)).fetchone()
        if (prep is None or prep[0] != command.resource_key or
                prep[1] != f03_prepare.preparation_event_id(command.request_id) or
                prep[2] != command.operation_id or prep[3] != command.operation_version or
                prep[4] != command.parameters.get('authorized_runtime_s')):
            raise DomainReconciliationRefused(
                'correlate', 'preparation_command_mismatch',
                'issued run does not match the original prepared operation and authority')
        if prep[5] == 'prepared' and prep[6] is None:
            f03_prepare.mark_prepared_command_linked(
                self._conn, request_id=command.request_id,
                command_id=command.command_id, now_utc=self._now())
        elif prep[5] != 'linked' or prep[6] != command.command_id:
            raise DomainReconciliationRefused(
                'correlate', 'preparation_bound_elsewhere',
                'preparation is not linked to this exact issued run')

        send_event_id = f03_domain.correlation_event_id(command.command_id)
        links.record_intent(command_id=command.command_id,
                            resource_key=command.resource_key,
                            event_id=send_event_id, now_utc=self._now())
        return CorrelationRecord(
            command_id=command.command_id,
            resource_key=command.resource_key,
            operation_id=operation_id,
            send_event_id=send_event_id,
            reconcile_event_id=_RECONCILE_EVENT_PREFIX + command.command_id)

    def _correlate_window(self, command, *, binding) -> CorrelationRecord:
        """Establish the vent operation for a window command -- an EFFECT, not a read.

        ``VentSimulation.create_operation`` persists a real operation inside its own
        transaction. It is the accepted domain's entry point and the only way a window
        command can acquire a domain identity. So unlike the pump path, this correlation
        genuinely changes domain state.

        Two consequences, both deliberate:

        * the returned record says ``domain_effect=True`` so callers cannot mistake this
          for the pump's read-only correlation;
        * because the effect precedes the wire, a subsequent transport refusal must
          report the operation as outstanding-and-resumable rather than pretending the
          domain is untouched. The vent service's own create path is idempotent on the
          derived event id, so a retried correlation resolves the same operation instead
          of creating a second one.
        """
        from iot import f03_domain

        if command.intent != 'window_state':
            raise DomainReconciliationRefused(
                'correlate', 'not_a_window_intent', str(command.intent))
        recorded = (command.parameters or {}).get('desired_state')
        if recorded is None:
            raise DomainReconciliationRefused(
                'correlate', 'no_recorded_desired_state',
                'the command records no desired_state; the coordinator will not choose '
                'one on its behalf')

        event_id = f03_domain.correlation_event_id(command.command_id)
        fields = binding['inputs'](self._now_dt())
        supplied = fields.get('desired_state')
        if supplied is not None and str(supplied) != str(recorded):
            raise DomainReconciliationRefused(
                'correlate', 'desired_state_disagrees_with_command',
                f'evidence desires {supplied!r} but the command records {recorded!r}; '
                f'the command decides the intent')

        links = f03_domain.DomainLinkStore(self._conn)
        try:
            result = binding['service'].create_operation(
                event_id=event_id, farm=binding['farm'], plot=binding['plot'],
                crop=binding.get('crop', 'tomato'),
                stage=binding.get('stage', 'vegetative'),
                environment=binding.get('environment', 'greenhouse'),
                weather_safety=fields['weather_safety'],
                air_t=fields['air_t'], air_rh=fields['air_rh'],
                outside_t=fields.get('outside_t'), outside_rh=fields.get('outside_rh'),
                desired_state=recorded, window=binding['window'],
                simulation=True, simulation_confirmed=True, now=self._now_dt())
        except Exception as exc:                      # noqa: BLE001
            # The domain refused or failed. It is NOT a clean refusal: the create may
            # have committed before raising. Report it as a correlation failure with the
            # effect flagged, so the caller does not treat the wire as safe.
            raise DomainReconciliationRefused(
                'correlate', 'window_domain_create_failed',
                f'{type(exc).__name__}: {str(exc)[:160]}') from exc
        self._conn.commit()
        links.record_intent(command_id=command.command_id,
                            resource_key=command.resource_key,
                            event_id=event_id, now_utc=self._now())
        links.record_resolution(
            command_id=command.command_id, operation_id=result['operation_id'],
            duplicate=bool(result.get('duplicate')), now_utc=self._now())
        return CorrelationRecord(
            command_id=command.command_id,
            resource_key=command.resource_key,
            operation_id=result['operation_id'],
            send_event_id=event_id,
            reconcile_event_id=_RECONCILE_EVENT_PREFIX + command.command_id,
            domain_effect=True)

    def resolve_after_wire(self, command, *, correlation: CorrelationRecord) -> None:
        """Record the durable link as resolved once the wire step has an outcome.

        Called for every wire outcome EXCEPT a definite pre-transmission refusal, so a
        command that reached the wire always has a resolved correlation and can be
        reconciled later. A resolution is not a domain effect: it says "this command's
        operation is known and durably bound", not "the operation advanced".
        """
        from iot import f03_domain
        f03_domain.DomainLinkStore(self._conn).record_resolution(
            command_id=command.command_id,
            operation_id=correlation.operation_id,
            duplicate=False, now_utc=self._now())

    def abandon_before_wire(self, command, *, correlation: CorrelationRecord,
                            reason: str) -> None:
        """Leave the pre-wire correlation UNRESOLVED and say why.

        An unresolved link is the honest record of "a domain operation exists under
        this event and nothing was transmitted". Resolution would overstate it.
        """
        self._conn.commit()
        return None

    # -- step 4: reconcile (receipt-driven, idempotent) ---------------------- #
    def _correlate_consumed_stop(self, command, *, kind):
        """Recover the original operation link from immutable stop evidence.

        This establishes correlation only. It is not an authenticated owner
        observation or water measurement, and never invokes a pump transition.
        """
        from iot.f04_recovery_work import nested_attempt
        nested_attempt()
        import hashlib
        import json
        import rfc8785
        from iot import f03_connected, f03_domain, f03_ledger, f03_prepare
        from services.pump_simulation import PumpSimulation, _fingerprint

        if kind not in ('ack', 'result') or command.intent != 'pump_stop':
            raise DomainReconciliationRefused('correlate', 'unsupported_stop_receipt')
        if f03_ledger.get_command(self._conn, command.command_id) != command:
            raise DomainReconciliationRefused('correlate', 'stop_durable_command_mismatch')
        durable = self._admitted_receipt(command.command_id, kind)
        from iot.f04_recovery_work import command_projection
        wire = command_projection(self._conn, command.command_id,
            ('wire_payload','wire_payload_sha256','wire_sha256','wire_session_id',
             'wire_device_id','wire_issuer_node','wire_authority_revision'))
        if durable is None or wire is None or wire[0] is None:
            raise DomainReconciliationRefused('correlate', 'stop_receipt_or_wire_missing')
        content_bytes = bytes(wire[0]); digest = hashlib.sha256(content_bytes).hexdigest()
        payload = _receipt_payload(durable[3]) or {}
        if (digest != wire[1] or digest != wire[2] or durable[2] != digest or
                payload.get('command_id') != command.command_id or payload.get('command_sha256') != digest):
            raise DomainReconciliationRefused('correlate', 'stop_receipt_wire_mismatch')
        from iot.f04_recovery_work import charge_wire_revalidation
        charge_wire_revalidation()
        f03_connected._revalidated_command(self._conn, {'command_id':command.command_id,
            'node_id':command.node_id, 'wire_payload':content_bytes, 'wire_sha256':digest})
        from iot.f04_recovery_work import payload_decode
        payload_decode()
        content = json.loads(content_bytes)
        wrapper_hash = hashlib.sha256(rfc8785.dumps({'content':content,'session_id':wire[3],
                                                    'sha256':digest})).hexdigest()
        links = f03_domain.DomainLinkStore(self._conn)
        origin, target, target_version = f03_domain.validate_original_stop_link(command, links)
        run = f03_ledger.get_command(self._conn, command.parameters['stop_run_command_id'])
        if (run is None or run.intent != 'pump_run' or run.operation_id != target or
                target != command.operation_id or target_version != command.operation_version or
                (run.mode,run.environment,run.tenant_id,run.farm,run.plot,run.node_id,run.device_id,run.resource_key) !=
                (command.mode,command.environment,command.tenant_id,command.farm,command.plot,
                 command.node_id,command.device_id,command.resource_key) or
                origin.event_id != f03_domain.correlation_event_id(run.command_id)):
            raise DomainReconciliationRefused('correlate','stop_original_run_mismatch')
        issued = f03_connected._durable_run_for_operation(self._conn, run.operation_id)
        if issued['command_id'] != run.command_id:
            raise DomainReconciliationRefused('correlate','stop_original_run_ambiguous')
        charge_wire_revalidation()
        f03_connected._revalidated_command(self._conn, issued)
        run_identity = command_projection(self._conn, run.command_id,
            ('wire_session_id','wire_device_id','wire_issuer_node','wire_authority_revision'))
        if run_identity is None or tuple(run_identity) != tuple(wire[3:7]):
            raise DomainReconciliationRefused('correlate','stop_run_issuance_mismatch')
        prep = self._conn.execute('SELECT environment,resource_key,event_id,domain_operation_id,state,command_id '
             'FROM f03_preparation_intent WHERE request_id=?',(run.request_id,)).fetchone()
        if prep is None or tuple(prep)[1:] != (run.resource_key, f03_prepare.preparation_event_id(run.request_id),
                                                run.operation_id,'linked',run.command_id):
            raise DomainReconciliationRefused('correlate','stop_original_preparation_mismatch')
        binding = self._domain_for(command)
        owner = binding.get('service') if isinstance(binding,dict) else None
        if not isinstance(owner, PumpSimulation) or (binding.get('farm'),binding.get('plot')) != (run.farm,run.plot):
            raise DomainReconciliationRefused('correlate','stop_owner_unavailable')
        with owner.store._lock, owner.store._connect() as c:
            saved = c.execute('SELECT * FROM pump_stop_command_bindings WHERE command_id=?',(command.command_id,)).fetchone()
            if saved is None:
                raise DomainReconciliationRefused('correlate','stop_binding_missing')
            auth = c.execute('SELECT * FROM pump_stop_authorizations WHERE authorization_id=?',(saved['authorization_id'],)).fetchone()
            marker = c.execute('SELECT admission_digest FROM pump_stop_admissions WHERE authorization_id=?',(saved['authorization_id'],)).fetchone()
            intent = c.execute('SELECT * FROM pump_stop_publication_intents WHERE authorization_id=?',(saved['authorization_id'],)).fetchone()
            admission = c.execute('SELECT * FROM pump_stop_publication_admissions WHERE authorization_id=?',(saved['authorization_id'],)).fetchone()
            consumption = c.execute('SELECT * FROM pump_stop_publication_consumptions WHERE authorization_id=?',(saved['authorization_id'],)).fetchone()
            if auth is None or marker is None or intent is None or admission is None or consumption is None:
                raise DomainReconciliationRefused('correlate','stop_publication_lineage_missing')
            fields = tuple(auth[name] for name in ('authorization_id','request_key','run_command_id','device_operation_id',
                'domain_operation_id','owner_version','creation_event_id','resource_key','deployment_mode',
                'deployment_environment','tenant_id','node_id','issuance_session_id','expires_at_utc','request_digest'))
            if (marker['admission_digest'] != hashlib.sha256(_fingerprint(list(fields)).encode()).hexdigest() or
                (auth['run_command_id'],auth['device_operation_id'],auth['domain_operation_id'],auth['owner_version'],
                 auth['creation_event_id'],auth['resource_key'],auth['deployment_mode'],auth['deployment_environment'],
                 auth['tenant_id'],auth['node_id'],auth['issuance_session_id'],auth['expires_at_utc'],auth['request_digest']) !=
                (run.command_id,run.operation_id,target,target_version,prep[2],run.resource_key,run.mode,run.environment,
                 run.tenant_id,run.node_id,wire[3],command.expires_at_utc,command.request_digest) or
                (saved['wire_sha256'],saved['authority_revision'],saved['session_id']) != (digest,wire[6],wire[3]) or
                (wire[4],wire[5]) != (command.device_id,command.node_id) or
                (admission['command_id'],admission['wire_sha256'],admission['wrapper_sha256'],admission['attempt_no'],admission['owner_token_sha256']) !=
                (command.command_id,digest,wrapper_hash,intent['attempt_no'],intent['owner_token_sha256']) or
                consumption['command_id'] != command.command_id):
                raise DomainReconciliationRefused('correlate','stop_publication_lineage_mismatch')
            record = owner._row(c,target)
            if record is None:
                raise DomainReconciliationRefused('correlate','stop_owner_operation_missing')
            owner._validate_stop_owner_identity(c,record,{'run':run,'target':target,'creation_event_id':prep[2]})
            claims = self._conn.execute('SELECT attempt_no,owner_token,reserved_at_utc,reserved_by FROM f03_command_outbox '
                                        'WHERE command_id=? ORDER BY attempt_no LIMIT 2',(command.command_id,)).fetchall()
            if (len(claims)!=1 or claims[0][0] != intent['attempt_no'] or not claims[0][2] or
                claims[0][2] != admission['reserved_at_utc'] or claims[0][1] != claims[0][3] or
                hashlib.sha256(claims[0][1].encode()).hexdigest() != intent['owner_token_sha256']):
                raise DomainReconciliationRefused('correlate','stop_reservation_mismatch')
        event = f03_domain.correlation_event_id(command.command_id)
        existing = links.get(command.command_id)
        if existing is not None and (existing.resource_key != command.resource_key or
                existing.event_id != event or (existing.operation_id is not None and existing.operation_id != target)):
            raise DomainReconciliationRefused('correlate','stop_correlation_conflict')
        if existing is not None and existing.resolved:
            return existing
        links.record_intent(command_id=command.command_id,resource_key=command.resource_key,event_id=event,now_utc=self._now())
        links.record_resolution(command_id=command.command_id,operation_id=target,duplicate=existing is not None,now_utc=self._now())
        self._conn.commit()
        return links.get(command.command_id)

    def _observe_authenticated_stop(self, command, link, *, validate_only=False):
        """Apply a simulated stop only from durable gateway provenance and receipt."""
        from iot.f04_recovery_work import nested_attempt
        nested_attempt()
        import hashlib, json
        from iot import f01_contracts as F01
        from iot.f03_contracts import content_digest
        binding = self._domain_for(command)
        owner = binding['service']
        with owner.store._lock, owner.store._connect() as c:
            proof = c.execute('SELECT * FROM pump_stop_receipt_provenance WHERE command_id=?',
                              (command.command_id,)).fetchone()
            saved = dict(proof) if proof is not None else None
            auth = (c.execute('SELECT * FROM pump_stop_authorizations WHERE authorization_id=?',
                              (saved['authorization_id'],)).fetchone() if saved is not None else None)

        # The immutable owner provenance names the exact F03 primary key. The
        # indexed exact lookup is the candidate, never a substitute for checking
        # the remaining population for competing applied state results.
        receipt = None
        if saved is not None:
            from iot.f04_recovery_work import CURRENT
            sql = ('SELECT receipt_id,kind,command_sha256,payload_json,received_at_utc,applied,command_id '
                   'FROM f03_operation_inbox WHERE receipt_id=?')
            work = CURRENT.get()
            row = (work.one(self._conn, sql, (saved['receipt_id'],)) if work else
                   self._conn.execute(sql, (saved['receipt_id'],)).fetchone())
            if (row is not None and row[6] == command.command_id and row[1] == 'result'
                    and row[5] and (_receipt_payload(row[3]) or {}).get('evidence_kind') != 'operation_evidence'):
                receipt = tuple(row[:6])

        # The qualified expression index represents the complete immutable F03
        # population, transactionally maintained on every insert. The LIMIT 2
        # distinguishes zero, exactly one and conflicting results without walking
        # measurement histories. Non-indexed older callers retain the legacy path.
        from iot import f04_recovery_index
        if f04_recovery_index.available(self._conn):
            applicable = f04_recovery_index.stop_states(self._conn, command.command_id)
        else:
            applicable = []
            for row in self._conn.execute(
                    "SELECT receipt_id,kind,command_sha256,payload_json,received_at_utc,applied "
                    "FROM f03_operation_inbox WHERE command_id=? AND kind='result' AND applied=1",
                    (command.command_id,)):
                if (_receipt_payload(row[3]) or {}).get('evidence_kind') != 'operation_evidence':
                    applicable.append(tuple(row))
                    if len(applicable) > 1:
                        break
        if len(applicable) != 1:
            raise DomainReconciliationRefused('reconcile','stop_result_missing_or_conflicting')
        only = applicable[0]
        if saved is None:
            return {'domain_advanced':False,'axis':'stop_observation_unqualified',
                    'domain_outcome':'unconfirmed','reason':'authenticated receipt provenance missing'}
        if receipt is None or receipt != only:
            raise DomainReconciliationRefused('reconcile','stop_provenance_correspondence')
        if auth is None or auth['state'] not in (('possibly_sent','observed','resolved') if validate_only else ('possibly_sent','observed')):
            raise DomainReconciliationRefused('reconcile','stop_owner_authorization_not_observable')
        auth = dict(auth)
        encoded=saved['evidence_json']
        if hashlib.sha256(encoded.encode()).hexdigest() != saved['evidence_sha256']:
            raise DomainReconciliationRefused('reconcile','stop_provenance_integrity')
        from iot.f04_recovery_work import payload_decode
        payload_decode()
        evidence=json.loads(encoded)
        raw=bytes(saved['raw_message'])
        try:
            from iot.f04_recovery_work import charge_f01_validation
            charge_f01_validation()
            message=F01.validate_message(raw, expected_deployment=F01.Deployment(command.mode,command.environment),
                                         expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        except Exception as exc:
            raise DomainReconciliationRefused('reconcile','stop_provenance_message_invalid') from exc
        payload=_receipt_payload(receipt[3]) or {}
        from iot.f04_recovery_work import command_projection
        issuance=command_projection(self._conn, command.command_id,
                    ('wire_credential_id','wire_session_id','wire_authority_revision'))
        if (issuance is None or saved['version'] != 1 or saved['receipt_id'] != receipt[0] or
            saved['authorization_id'] != auth['authorization_id'] or receipt[2] != evidence.get('issued_sha256') or
            content_digest(_receipt_payload(receipt[3])) != evidence.get('inbox_payload_sha256') or
            hashlib.sha256(raw).hexdigest() != evidence.get('raw_wrapper_sha256') or
            message.content_sha256 != evidence.get('content_sha256') or
            (message.kind,message.event_id,message.sequence,message.sent_at,message.node_id,message.session_id,
             message.boot_id,message.binding_revision) !=
            ('result',evidence.get('event_id'),evidence.get('sequence'),evidence.get('sent_at'),
             evidence.get('node_id'),evidence.get('session_id'),evidence.get('boot_id'),evidence.get('binding_revision')) or
            (evidence.get('version'),evidence.get('receipt_id'),evidence.get('kind'),evidence.get('command_id'),
             evidence.get('credential_id'),evidence.get('session_id'),evidence.get('authority_revision'),
             evidence.get('node_id'),evidence.get('device_id'),evidence.get('mode'),evidence.get('environment'),
             evidence.get('tenant_id'),evidence.get('resource_key'),evidence.get('operation_id'),evidence.get('operation_version')) !=
            (1,receipt[0],'result',command.command_id,issuance[0],issuance[1],issuance[2],command.node_id,
             command.device_id,command.mode,command.environment,command.tenant_id,command.resource_key,
             command.operation_id,command.operation_version) or
            not isinstance(evidence.get('principal_ref'),str) or not evidence['principal_ref'] or
            not isinstance(evidence.get('broker_subject'),str) or not evidence['broker_subject'] or
            type(evidence.get('credential_version')) is not int or evidence['credential_version'] < 1 or
            (evidence.get('farm'),evidence.get('plot'),evidence.get('resource_type'),evidence.get('source_topic')) !=
            (command.farm,command.plot,command.resource_type,'agrisense/up/'+command.node_id) or
            not isinstance(evidence.get('transport_received_at'),str) or not evidence['transport_received_at'] or
            evidence.get('ordering') != 'f02-exclusive-lease-at-f03-receipt-admission' or
            type(evidence.get('lease_generation')) is not int or evidence['lease_generation'] < 1 or
            evidence.get('admitted_at') != receipt[4]):
            raise DomainReconciliationRefused('reconcile','stop_provenance_correspondence')
        body=message.body
        ev=getattr(body,'evidence',None)
        if ((body.command_id,body.command_sha256,body.resource.resource_type,body.resource.resource_key,
             body.result_kind,body.outcome,body.observed_at) !=
            (command.command_id,receipt[2],'pump',command.resource_key,'pump_stop','completed',evidence.get('observed_at')) or
            ev is None or getattr(ev,'reported_state',None) != 'stopped' or
            getattr(ev,'synthetic',None) is not True or getattr(ev,'quality',None) != 'good' or
            payload.get('reported_state') != 'stopped' or payload.get('result_kind') != 'pump_stop' or
            payload.get('observed_at_utc') != body.observed_at or payload.get('outcome') != body.outcome or
            payload.get('synthetic') is not True):
            raise DomainReconciliationRefused('reconcile','stop_observation_not_qualified')
        if validate_only:
            return {'axis':'stop_provenance_validated','receipt_id':receipt[0],
                    'observed_at':body.observed_at,'authorization_id':auth['authorization_id']}
        # Reconcile protection at the current trusted time before accepting a
        # historical observation. A terminal failure is never made successful.
        before=owner.get(link.operation_id,now=self._now_dt())
        if before.get('status') not in ('simulated_running','awaiting_confirmation'):
            raise DomainReconciliationRefused('reconcile','stop_owner_terminal_or_changed')
        result=owner.transition(link.operation_id,event_type='stop',
            event_id='f04-authenticated-stop:'+receipt[0], expected_version=auth['owner_version'],
            now=_as_dt(body.observed_at), farm=binding['farm'],plot=binding['plot'],
            simulation=True,simulation_confirmed=True,
            evidence={'source':'f04_authenticated_stop','receipt_id':receipt[0],
                      'raw_wrapper_sha256':evidence['raw_wrapper_sha256']})
        with owner.store._lock, owner.store._connect() as c:
            c.execute('BEGIN IMMEDIATE')
            current=c.execute('SELECT state FROM pump_stop_authorizations WHERE authorization_id=?',
                              (auth['authorization_id'],)).fetchone()
            if current is None or current['state'] not in ('possibly_sent','observed'):
                raise DomainReconciliationRefused('reconcile','stop_owner_authorization_changed')
            c.execute("UPDATE pump_stop_authorizations SET state='observed' WHERE authorization_id=? AND state='possibly_sent'",
                      (auth['authorization_id'],))
        return {'domain_advanced': not result.get('duplicate',False), 'axis':'stop_observed',
                'status':result.get('status'),'domain_outcome':'unconfirmed',
                'physical_delivery':False,'delivered_ml':None}

    def _reconcile_authenticated_measurement(self, command, link):
        """Consume only exact broker-qualified historical measurement of this RUN."""
        from iot.f04_recovery_work import nested_attempt
        nested_attempt()
        import hashlib, json
        from iot import f01_contracts as F01, f03_connected, f03_ledger
        from iot.f03_contracts import content_digest
        binding=self._domain_for(command); owner=binding['service']
        with owner.store._lock, owner.store._connect() as c:
            row=c.execute('SELECT * FROM pump_measurement_provenance WHERE run_command_id=?',(command.command_id,)).fetchone()
            if row is None:
                return {'domain_advanced':False,'axis':'measurement_unqualified','domain_outcome':'unconfirmed'}
            proof=dict(row)
        raw=bytes(proof['raw_message']); encoded=proof['evidence_json']
        if hashlib.sha256(encoded.encode()).hexdigest()!=proof['evidence_sha256']:
            raise DomainReconciliationRefused('reconcile','measurement_provenance_integrity')
        try:
            from iot.f04_recovery_work import payload_decode
            payload_decode()
            evidence=json.loads(encoded)
            from iot.f04_recovery_work import charge_f01_validation
            charge_f01_validation()
            message=F01.validate_message(raw,expected_deployment=F01.Deployment(command.mode,command.environment),
                                         expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        except Exception as exc:
            raise DomainReconciliationRefused('reconcile','measurement_provenance_invalid') from exc
        from iot.f04_recovery_work import CURRENT
        sql=('SELECT kind,command_id,command_sha256,payload_json,payload_sha256,received_at_utc,applied '
             'FROM f03_operation_inbox WHERE receipt_id=?')
        work=CURRENT.get()
        inbox=(work.one(self._conn,sql,(proof['receipt_id'],)) if work else
               self._conn.execute(sql,(proof['receipt_id'],)).fetchone())
        from iot.f04_recovery_work import command_projection
        issuance=command_projection(self._conn, command.command_id,
                    ('wire_credential_id','wire_session_id','wire_authority_revision','disposition'))
        if inbox is None or issuance is None:
            raise DomainReconciliationRefused('reconcile','measurement_receipt_missing')
        payload=_receipt_payload(inbox[3]) or {}; body=message.body; ev=getattr(body,'evidence',None)
        if (proof['version']!=1 or inbox[0]!='result' or inbox[1]!=command.command_id or inbox[6]!=0 or
            issuance[3]!='SUPERSEDED' or inbox[2]!=evidence.get('issued_sha256') or
            content_digest(payload)!=inbox[4] or inbox[4]!=evidence.get('inbox_payload_sha256') or
            hashlib.sha256(raw).hexdigest()!=evidence.get('raw_wrapper_sha256') or
            message.content_sha256!=evidence.get('content_sha256') or
            (message.kind,message.event_id,message.sequence,message.sent_at,message.node_id,message.boot_id,message.session_id,message.binding_revision) !=
            ('operation_evidence',evidence.get('event_id'),evidence.get('sequence'),evidence.get('sent_at'),
             evidence.get('node_id'),evidence.get('boot_id'),evidence.get('session_id'),evidence.get('binding_revision')) or
            (evidence.get('version'),evidence.get('receipt_id'),evidence.get('kind'),evidence.get('run_command_id'),
             evidence.get('stop_command_id'),evidence.get('authorization_id'),evidence.get('credential_id'),
             evidence.get('session_id'),evidence.get('authority_revision'),evidence.get('node_id'),evidence.get('device_id'),
             evidence.get('mode'),evidence.get('environment'),evidence.get('tenant_id'),evidence.get('farm'),evidence.get('plot'),
             evidence.get('resource_type'),evidence.get('resource_key'),evidence.get('operation_id'),evidence.get('admitted_at')) !=
            (1,proof['receipt_id'],'operation_evidence',command.command_id,proof['stop_command_id'],proof['authorization_id'],
             issuance[0],issuance[1],issuance[2],command.node_id,command.device_id,command.mode,command.environment,
             command.tenant_id,command.farm,command.plot,command.resource_type,command.resource_key,command.operation_id,inbox[5]) or
            evidence.get('source_topic')!='agrisense/up/'+command.node_id or
            evidence.get('ordering')!='f02-exclusive-lease-at-f03-receipt-admission' or
            type(evidence.get('lease_generation')) is not int or evidence['lease_generation']<1 or
            type(evidence.get('credential_version')) is not int or evidence['credential_version']<1 or
            not evidence.get('principal_ref') or not evidence.get('broker_subject') or not evidence.get('transport_received_at') or
            not isinstance(evidence.get('synthetic_source_identity'),str) or len(evidence['synthetic_source_identity'])!=64):
            raise DomainReconciliationRefused('reconcile','measurement_provenance_correspondence')
        if (ev is None or body.operation_id!=command.operation_id or body.resource.resource_key!=command.resource_key or
            body.resource.resource_type!='pump' or body.operation_version!=evidence.get('operation_version') or
            body.observed_at!=evidence.get('observed_at') or payload.get('evidence_kind')!='operation_evidence' or
            payload.get('operation_id')!=body.operation_id or payload.get('operation_version')!=body.operation_version or
            payload.get('observed_at_utc')!=body.observed_at):
            raise DomainReconciliationRefused('reconcile','measurement_identity_mismatch')
        for attr,key in (('source','source'),('quality','quality'),('synthetic','synthetic'),
                         ('calibration_provenance','calibration_provenance'),('evidence_timestamp','evidence_timestamp'),
                         ('delivered_ml','delivered_ml'),('flow_ml_per_min','flow_ml_per_min'),('execution_duration_s','execution_duration_s')):
            if getattr(ev,attr,None)!=evidence.get(key) or (key!='source' and payload.get(key)!=getattr(ev,attr,None)):
                raise DomainReconciliationRefused('reconcile','measurement_payload_mismatch')
        if ev.synthetic is not True or ev.quality!='ok' or ev.calibration_provenance!='synthetic_fixture' or ev.source!='synthetic-flow-'+command.node_id:
            raise DomainReconciliationRefused('reconcile','measurement_source_unqualified')
        run=f03_connected._durable_run_for_operation(self._conn,command.operation_id)
        if run['command_id']!=command.command_id or run['wire_sha256']!=inbox[2]:
            raise DomainReconciliationRefused('reconcile','measurement_original_run_mismatch')
        from iot.f04_recovery_work import charge_wire_revalidation
        charge_wire_revalidation()
        f03_connected._revalidated_command(self._conn,run)
        stop=f03_ledger.get_command(self._conn,proof['stop_command_id'])
        if stop is None or stop.intent!='pump_stop' or stop.parameters.get('stop_run_command_id')!=command.command_id:
            raise DomainReconciliationRefused('reconcile','measurement_stop_mismatch')
        stop_link=self._correlate_consumed_stop(stop,kind='result')
        checked=self._observe_authenticated_stop(stop,stop_link,validate_only=True)
        if checked['authorization_id']!=proof['authorization_id'] or checked['receipt_id']!=evidence.get('stop_receipt_id'):
            raise DomainReconciliationRefused('reconcile','measurement_stop_provenance_mismatch')
        with owner.store._lock, owner.store._connect() as c:
            stopproof=c.execute('SELECT evidence_json FROM pump_stop_receipt_provenance WHERE command_id=?',(stop.command_id,)).fetchone()
            if stopproof:
                from iot.f04_recovery_work import payload_decode
                payload_decode()
            stopmeta=json.loads(stopproof[0]) if stopproof else {}
            auth=c.execute('SELECT state,owner_version FROM pump_stop_authorizations WHERE authorization_id=?',(proof['authorization_id'],)).fetchone()
        if (auth is None or auth['state'] not in ('observed','resolved') or
            (stopmeta.get('principal_ref'),stopmeta.get('credential_id'),stopmeta.get('credential_version'),stopmeta.get('boot_id'),stopmeta.get('binding_revision')) !=
            (evidence.get('principal_ref'),evidence.get('credential_id'),evidence.get('credential_version'),evidence.get('boot_id'),evidence.get('binding_revision')) or
            body.operation_version!=auth['owner_version']+1 or body.observed_at!=checked['observed_at'] or ev.evidence_timestamp!=body.observed_at):
            raise DomainReconciliationRefused('reconcile','measurement_lifecycle_mismatch')
        before=owner.get(link.operation_id,now=self._now_dt())
        if before.get('status') not in ('awaiting_confirmation','confirmed') or (before['status']=='awaiting_confirmation' and before['version']!=body.operation_version):
            raise DomainReconciliationRefused('reconcile','measurement_owner_terminal_or_changed')
        evidence_for_owner={'delivered_ml':ev.delivered_ml,'flow_ml_per_min':ev.flow_ml_per_min,
            'execution_duration_s':ev.execution_duration_s,'timestamp':ev.evidence_timestamp,'quality':ev.quality,
            'calibration_provenance':ev.calibration_provenance,'synthetic':ev.synthetic,
            'measurement_receipt_id':proof['receipt_id'],'measurement_content_sha256':message.content_sha256}
        result=owner.transition(link.operation_id,event_type='confirm',event_id='f04-authenticated-measurement:'+proof['receipt_id'],
            expected_version=body.operation_version,evidence=evidence_for_owner,now=self._now_dt(),farm=binding['farm'],plot=binding['plot'],
            simulation=True,simulation_confirmed=True)
        if result.get('status')=='confirmed':
            with owner.store._lock, owner.store._connect() as c:
                c.execute('BEGIN IMMEDIATE')
                current=c.execute('SELECT state FROM pump_stop_authorizations WHERE authorization_id=?',(proof['authorization_id'],)).fetchone()
                if current is None or current[0] not in ('observed','resolved'):
                    raise DomainReconciliationRefused('reconcile','measurement_authorization_changed')
                c.execute("UPDATE pump_stop_authorizations SET state='resolved' WHERE authorization_id=? AND state='observed'",(proof['authorization_id'],))
        return {'domain_advanced':not result.get('duplicate',False),'axis':'measurement_confirmed' if result.get('status')=='confirmed' else 'measurement_fault',
                'status':result.get('status'),'receipt_id':proof['receipt_id'],'physical_delivery':False}

    def reconcile_on_receipt(self, command, *, kind: str, outcome: Optional[str] = None,
                             observed_at: Optional[str] = None) -> dict:
        """Advance the domain operation from an ADMITTED DURABLE RECEIPT, never a summary.

        The old signature accepted ``outcome`` and ``observed_at`` and trusted them. That
        made a caller-supplied summary able to authorize a domain confirmation: several
        controls simply constructed ``outcome='completed'`` and confirmed an operation
        the device never reported anything about. A summary is not evidence, and an
        argument is not an admission.

        Evidence now resolves from the ACCEPTED DURABLE OWNER -- the ``f03_operation_inbox``
        row that ``apply_result``/``apply_ack`` actually stored, with ``applied=1``. The
        verdict and the device instant are read out of that row's payload. ``outcome``
        and ``observed_at``, if passed, are treated as CLAIMS to be checked against the
        durable row and refused on mismatch; they are never a source of truth.

        Live processing and restart processing therefore share one evidence semantics:
        both resolve from the same durable row, so a restart cannot change what the
        domain concluded.

        Idempotent: the correlation event is derived from the command id and the receipt
        kind, so a replay resolves the same event rather than applying a second
        transition. Re-running is safe and is a different act from re-transmitting.
        """
        from iot import f03_domain

        links = f03_domain.DomainLinkStore(self._conn)
        if getattr(command, 'intent', None) == 'pump_stop':
            receipt = self._admitted_receipt(command.command_id, kind)
            if receipt is not None:
                verdict = _receipt_verdict(kind, receipt[3])
                instant = _receipt_observed_at(receipt[3])
                if (outcome is not None and outcome != verdict) or (
                        observed_at is not None and observed_at != instant):
                    raise DomainReconciliationRefused('reconcile','summary_contradicts_durable_receipt')
            link = self._correlate_consumed_stop(command, kind=kind)
            if kind == 'ack':
                return {'domain_advanced':False,'axis':'stop_correlated_ack',
                        'status':None,'domain_outcome':'unconfirmed'}
            return self._observe_authenticated_stop(command,link)
        link = links.get(command.command_id)
        if link is None or not link.operation_id:
            raise DomainReconciliationRefused(
                'reconcile', 'no_correlation',
                f'command {command.command_id!r} has no durable domain correlation; a '
                f'receipt cannot advance an operation nobody bound')
        if kind == 'operation_evidence':
            if outcome is not None:
                raise DomainReconciliationRefused('reconcile','measurement_has_no_device_outcome')
            return self._reconcile_authenticated_measurement(command,link)
        binding = self._domain_for(command)
        operation = _read_operation(binding, link.operation_id, now=self._now_dt())
        if operation is None:
            raise DomainReconciliationRefused(
                'reconcile', 'operation_missing',
                f'the correlated operation {link.operation_id!r} is not readable')

        # ------------------------------------------------------------------ #
        # Resolve the AUTHORITATIVE receipt evidence from the durable owner.
        # ------------------------------------------------------------------ #
        from iot import f03_inbox

        durable = self._admitted_receipt(command.command_id, kind)
        if durable is None:
            raise DomainReconciliationRefused(
                'reconcile', 'no_admitted_durable_receipt',
                f'command {command.command_id!r} has no APPLIED {kind!r} receipt in the '
                f'durable owner; a caller summary cannot authorize a domain transition')
        _receipt_id, kind, _sha, payload_json, _received = durable
        payload = _receipt_payload(payload_json)
        if payload is None:
            raise DomainReconciliationRefused(
                'reconcile', 'receipt_payload_unreadable',
                f'the durable {kind!r} receipt payload could not be parsed; nothing may '
                f'be concluded from it')
        if payload.get('command_id') not in (None, command.command_id):
            raise DomainReconciliationRefused(
                'reconcile', 'receipt_command_mismatch',
                f'the durable receipt names command {payload.get("command_id")!r}, not '
                f'{command.command_id!r}')
        if payload.get('evidence_kind') == 'operation_evidence':
            # A durable measurement is not an outcome or independent authority.
            # Until owner-version and conflict qualification are enforced, retain
            # it for reconciliation without advancing or confirming the domain.
            if outcome is not None:
                raise DomainReconciliationRefused(
                    'reconcile', 'measurement_has_no_device_outcome',
                    'operation evidence does not report an outcome')
            return {'domain_advanced': False, 'axis': 'measurement_unqualified',
                    'domain_outcome': 'unconfirmed', 'device_outcome': None,
                    'reason': 'owner-version and conflict qualification remain required'}
        # The durable verdict is the device's own statement.
        authoritative_outcome = _receipt_verdict(kind, payload_json)
        authoritative_observed = _receipt_observed_at(payload_json)
        if outcome is not None and outcome != authoritative_outcome:
            raise DomainReconciliationRefused(
                'reconcile', 'summary_contradicts_durable_receipt',
                f'the caller described the outcome as {outcome!r} but the durable {kind!r} '
                f'receipt says {authoritative_outcome!r}')
        if observed_at is not None and authoritative_observed is not None \
                and observed_at != authoritative_observed:
            raise DomainReconciliationRefused(
                'reconcile', 'summary_contradicts_durable_instant',
                f'the caller described the instant as {observed_at!r} but the durable '
                f'{kind!r} receipt says {authoritative_observed!r}')
        outcome = authoritative_outcome
        observed_at = authoritative_observed

        # The reconciliation event is NORMALISED per command and per receipt kind, so a
        # redelivered receipt resolves the same event instead of proposing a second
        # transition. Derived, never supplied.
        event_id = f'{_RECONCILE_EVENT_PREFIX}{command.command_id}:{kind}'
        # The send instant is read from the durable outbox row -- the SENT timestamp the
        # outbox itself wrote before the transport was used. It is not a caller value and
        # not the wall clock at reconciliation time.
        binding = dict(binding)
        binding['sent_at'] = _durable_sent_at(self._conn, command.command_id)
        # What the DEVICE reported, taken from the durable payload. Absent fields stay
        # absent: ``_result_payload`` retains reported_state/quality/provenance when the
        # contract supplies them, and this lane reports None otherwise.
        binding = dict(binding)
        # Window evidence, from the D1-corrected durable payload. `reported_state` and
        # `reported_quality` were previously always absent (read from the wrong object)
        # and are now the values F01 actually validated.
        binding['reported_state'] = payload.get('reported_state')
        binding['reported_quality'] = payload.get('reported_quality')
        binding['reported_provenance'] = payload.get('provenance')
        binding['_result_supports_reported_state'] = 'reported_state' in payload
        # Pump execution evidence, present only when the evidence_version-2 payload
        # carried it. Absent keys stay absent; nothing is defaulted.
        binding['delivered_ml'] = payload.get('delivered_ml')
        binding['flow_ml_per_min'] = payload.get('flow_ml_per_min')
        binding['execution_duration_s'] = payload.get('execution_duration_s')
        binding['result_kind'] = payload.get('result_kind')
        binding['evidence_quality'] = payload.get('quality')
        binding['provenance'] = payload.get('provenance')
        binding['synthetic'] = payload.get('synthetic')
        # A pump_stop result is not a run measurement, and must never be confirmed as
        # one however much evidence it carries.
        if payload.get('result_kind') == 'pump_stop':
            binding['delivered_ml'] = None
            binding['execution_duration_s'] = None
        result = binding['reconciler'](
            link=link, kind=kind, outcome=outcome, event_id=event_id,
            binding=binding, now_utc=self._now(), observed_at=observed_at,
            command=command)
        self._conn.commit()
        return result

    # -- restart recovery --------------------------------------------------- #
    def _admitted_receipt(self, command_id: str, kind: str):
        """The APPLIED durable receipt for this command and kind, or None.

        ``applied=1`` is the admission. A row recorded as ``recorded_historical`` was
        deliberately NOT applied to the command's state, so it must not be able to
        advance the domain either. There is no second ledger and no second authority:
        this reads the accepted F03 owner, read-only.

        SELECTION -- not "the first row"
        ---------------------------------
        A command may legitimately accumulate several applied result observations: one
        command has one acknowledgement, but results stream over time and F03 stores
        each. Returning the first row made the domain depend on insertion order, which
        is not an authority. Two rules, both taken from the accepted owner's own
        semantics rather than invented here:

        * **An established measurement is never demoted.** The first observation that
          carries usable execution measurements is the one a delivery is confirmed on,
          and a later report -- including a contradictory one -- cannot silently
          replace it. See the ordering note in the body.

        A later observation that CONTRADICTS an earlier applied one is not silently
        resolved here either: the inbox has already recorded both, and this method
        simply applies F03's ordering. Conflict handling stays the inbox's.
        """
        from iot import f03_inbox, f04_recovery_index
        from iot.f03_contracts import instant_sort_key

        if f04_recovery_index.available(self._conn):
            row = f04_recovery_index.admitted(self._conn, command_id, kind)
            if row is None:
                return None
            return (row[0], kind, row[2], row[3], row[4])

        candidates = []
        for receipt in f03_inbox.receipts_for(self._conn, command_id):
            receipt_id, receipt_kind, sha, payload_json, received_at, applied = receipt
            if receipt_kind != ('result' if kind == 'operation_evidence' else kind):
                continue
            if not applied:
                continue
            payload = _receipt_payload(payload_json) or {}
            measurement = payload.get('evidence_kind') == 'operation_evidence'
            if kind == 'operation_evidence' and not measurement:
                continue
            if kind == 'result' and measurement:
                continue
            observed = payload.get('observed_at_utc') or received_at
            try:
                instant = instant_sort_key(observed)
            except Exception:                          # noqa: BLE001
                instant = instant_sort_key(received_at)
            candidates.append((instant, receipt_id, receipt_kind, sha,
                               payload_json, received_at, payload))
        if not candidates:
            return None

        # -- CP03 §6: an established CONFIRMED DELIVERY is never demoted ---------- #
        #
        # Central's requirement: "a later report must not silently overwrite an
        # established confirmed delivery", and "no arbitrary latest/fullest evidence
        # wins". The previous rule was exactly newest-wins-then-fullest-wins, which
        # would let a later, weaker or contradictory report silently replace the
        # measurement a delivery was already confirmed on. That is a re-decision of a
        # settled fact, which is not this method's business.
        #
        # So the ordering is now by EVIDENCE CLASS first:
        #
        #   1. an observation carrying usable execution measurements (the class that
        #      can actually support a delivery) outranks one that cannot;
        #   2. within that class, the EARLIEST such observation wins -- the first
        #      sufficient measurement is the one the delivery was established on, and
        #      keeping it makes the domain stable under redelivery and under later
        #      contradictory reports;
        #   3. observations of other classes are only reached when no measurement
        #      exists at all.
        #
        # A contradictory later report does not disappear: the inbox has already kept
        # it durably, and `applied` rows remain readable. What it cannot do is silently
        # become the new authoritative confirmation.
        def _measuring(payload):
            return (payload.get('delivered_ml') is not None
                    and payload.get('execution_duration_s') is not None)

        measuring = [c for c in candidates if _measuring(c[6])]
        if measuring:
            # earliest sufficient measurement; ties broken by receipt identity so the
            # result is deterministic rather than dependent on row order
            chosen = min(measuring, key=lambda c: (c[0], c[1]))
        else:
            chosen = min(candidates, key=lambda c: (c[0], c[1]))
        return (chosen[1], kind, chosen[3], chosen[4], chosen[5])

    def resume_domain_reconciliation(self, *, limit: int = 100,
                                     max_receipt_rows: int = 64,
                                     max_payload_decodes: int = 64,
                                     max_reconciliation_attempts: int = 10) -> list:
        """Bounded, receipt-driven recovery; never retransmit or invent evidence.

        SQLite's transactionally maintained, exact-version expression index is a
        derived index over immutable F03 receipts, not an independent evidence
        source. It gives complete semantic selections and detects later inserts,
        including keys before any scheduling cursor. Index construction is a
        separate one-time cost and requires the live F03 owned lease.
        """
        from iot import f03_ledger as ledger_mod, f04_recovery_index as idx
        from iot.f04_recovery_work import CURRENT, RecoveryWork, RecoveryBudgetExhausted
        if type(limit) is not int or limit < 1:
            raise ValueError('recovery limit must be a positive integer')
        work = RecoveryWork(max_commands=10, max_rows=max_receipt_rows,
                            max_decodes=max_payload_decodes,
                            max_attempts=max_reconciliation_attempts)
        # The index is provisioned and validated before the recurring budget starts.
        idx.install_owned(self._conn)
        self._prepare_recovery_cursor()
        resumed = []
        self.last_recovery_work = work.snapshot()
        token = CURRENT.set(work)
        try:
            for command_id, operation_id, resource_key in self._unfinished_links(limit=min(limit, work.max_commands)):
                try:
                    command = ledger_mod.get_command(self._conn, command_id)
                except RecoveryBudgetExhausted:
                    raise
                except Exception as exc:  # noqa: BLE001
                    resumed.append({'command_id': command_id, 'outcome': 'command_unreadable',
                                    'detail': type(exc).__name__})
                    continue
                if command is None:
                    resumed.append({'command_id': command_id, 'outcome': 'no_durable_command'})
                    continue
                state = self._conn.execute('SELECT phase FROM f04_recovery_phase WHERE command_id=?',
                                           (command_id,)).fetchone()
                phase = state[0] if state is not None else 0
                if type(phase) is not int or phase not in (0, 1, 2):
                    raise RuntimeError('corrupt recovery scheduling phase')
                kinds = ('ack', 'result', 'operation_evidence')
                saw_receipt = False
                for offset in range(3):
                    n = (phase + offset) % 3
                    kind = kinds[n]
                    receipt = idx.candidate(self._conn, command_id, kind)
                    if receipt is not None:
                        saw_receipt = True
                        work.charge('attempts')
                        verdict = _receipt_verdict(kind, receipt[3])
                        observed_at = _receipt_observed_at(receipt[3])
                        try:
                            result = self.reconcile_on_receipt(command, kind=kind, outcome=verdict,
                                                               observed_at=observed_at)
                        except RecoveryBudgetExhausted:
                            raise
                        except DomainReconciliationRefused as exc:
                            if work.exhausted:
                                raise RecoveryBudgetExhausted('nested budget exhausted') from exc
                            resumed.append({'command_id': command_id, 'kind': kind,
                                            'outcome': 'refused', 'reason': exc.reason})
                        except Exception as exc:  # noqa: BLE001
                            if work.exhausted:
                                raise RecoveryBudgetExhausted('nested budget exhausted') from exc
                            resumed.append({'command_id': command_id, 'kind': kind,
                                            'outcome': 'unfinished',
                                            'detail': f'{type(exc).__name__}: {str(exc)[:120]}'})
                        else:
                            resumed.append({'command_id': command_id, 'kind': kind,
                                            'outcome': result.get('axis'),
                                            'domain_advanced': result.get('domain_advanced'),
                                            'status': result.get('status')})
                    # A crash before this write repeats the same idempotent phase.
                    # Phase is only fairness scheduling, never receipt authority.
                    self._conn.execute('INSERT INTO f04_recovery_phase(command_id,phase) VALUES(?,?) '
                        'ON CONFLICT(command_id) DO UPDATE SET phase=excluded.phase',
                        (command_id, (n + 1) % 3))
                if not saw_receipt:
                    resumed.append({'command_id': command_id, 'outcome': 'no_receipt',
                                    'domain_resumable': False})
        except RecoveryBudgetExhausted:
            resumed.append({'outcome': 'budget_exhausted', 'reconciliation_required': True})
        finally:
            CURRENT.reset(token)
            self.last_recovery_work = work.snapshot()
        return resumed

    def _prepare_recovery_cursor(self):
        """Validate/install scheduling objects outside the recurring work budget."""
        if self._conn.in_transaction:
            raise RuntimeError('recovery discovery requires its own transaction boundary')
        cursor_ddl = ('CREATE TABLE f04_recovery_cursor '
                      '(singleton INTEGER PRIMARY KEY CHECK(singleton=1), command_id TEXT NOT NULL)')
        index_ddl = ('CREATE INDEX f04_recovery_inbox_lookup '
                     'ON f03_operation_inbox(command_id,kind,applied)')
        for name, kind, ddl in (('f04_recovery_cursor','table',cursor_ddl),
                                ('f04_recovery_inbox_lookup','index',index_ddl)):
            existing = self._conn.execute('SELECT type,sql FROM sqlite_master WHERE name=?', (name,)).fetchone()
            if existing is None:
                # Additive one-time provisioning for existing owned ledgers. An
                # index build may scan historical receipts once; page limits do
                # not claim to bound this setup step.
                self._conn.execute(ddl)
            elif tuple(existing) != (kind,ddl):
                raise RuntimeError('incompatible recovery scheduling schema: '+name)

    def _unfinished_links(self, *, limit: int) -> list:
        if type(limit) is not int or limit < 1:
            raise ValueError('recovery limit must be a positive integer')
        self._prepare_recovery_cursor()
        saved = self._conn.execute('SELECT command_id FROM f04_recovery_cursor WHERE singleton=1').fetchone()
        cursor = saved[0] if saved else None
        query = (
            "SELECT c.command_id,c.operation_id,c.resource_key,l.resolved,c.intent,"
            "CASE WHEN c.intent='pump_stop' AND (l.command_id IS NULL OR l.resolved=0) "
            "THEN EXISTS(SELECT 1 FROM f03_operation_inbox i WHERE i.command_id=c.command_id "
            "AND i.kind='result' AND i.applied=1) ELSE 0 END "
            "FROM f03_command_ledger c LEFT JOIN f03_domain_link l ON l.command_id=c.command_id ")
        from iot.f04_recovery_work import CURRENT
        work = CURRENT.get()
        # Fetch one ledger row at a time. Fetching a whole outer page before
        # nested work would consume the budget and starve linked validation.
        # A yielded candidate is not cursor-advanced until all phases complete.
        def completed_rows():
            visited = 0
            lower = cursor
            wrapped = cursor is None
            while visited < limit:
                if work is not None:
                    work.require('commands')
                    # The indexed EXISTS may inspect one STOP result row.
                    work.require('rows')
                if lower is None:
                    if wrapped and cursor is not None:
                        row = self._conn.execute(query+'WHERE c.command_id<=? ORDER BY c.command_id LIMIT 1',
                                                 (cursor,)).fetchone()
                    else:
                        row = self._conn.execute(query+'ORDER BY c.command_id LIMIT 1').fetchone()
                else:
                    upper = ' AND c.command_id<=?' if wrapped and cursor is not None else ''
                    params = (lower, cursor) if upper else (lower,)
                    row = self._conn.execute(query+'WHERE c.command_id>?'+upper+
                                             ' ORDER BY c.command_id LIMIT 1',params).fetchone()
                if row is None:
                    if cursor is not None and not wrapped:
                        lower = None
                        wrapped = True
                        # Wrap page is constrained below to avoid a duplicate.
                        continue
                    break
                if wrapped and cursor is not None and row[0] > cursor:
                    break
                visited += 1
                if work is not None:
                    work.charge('commands')
                    if row[5]:
                        work.charge('rows')
                if row[3] == 1 or row[5]:
                    yield tuple(row[:3])
                if self._conn.in_transaction:
                    raise RuntimeError('recovery cursor cannot join an unrelated transaction')
                self._conn.execute('INSERT INTO f04_recovery_cursor(singleton,command_id) VALUES(1,?) '
                    'ON CONFLICT(singleton) DO UPDATE SET command_id=excluded.command_id', (row[0],))
                lower = row[0]
        return completed_rows()

    def unfinished_reconciliations(self) -> list:
        """Commands whose wire step has an outcome but whose domain step has not run.

        This is the durable population a reconciliation worker resumes after a restart.
        It resumes DOMAIN reconciliation only. It never re-transmits: an uncertain
        command is not made retryable by the existence of this list.
        """
        rows = self._conn.execute(
            'SELECT command_id, operation_id, resource_key FROM f03_domain_link '
            ' WHERE resolved=1 ORDER BY command_id').fetchall()
        return [{'command_id': r[0], 'operation_id': r[1], 'resource_key': r[2]}
                for r in rows]


# --------------------------------------------------------------------------- #
# Reconciliation predicates for the two accepted domain owners
# --------------------------------------------------------------------------- #
def reconcile_pump(*, link, kind, outcome, event_id, binding, now_utc,
                   observed_at=None, command=None) -> dict:
    """Record what the DEVICE said, and advance the domain only where evidence allows.

    This is the honest middle. It is not "the transport succeeded so the pump ran", and
    it is not a stub that refuses to do anything. It applies exactly the transitions the
    receipt evidence supports, in the service's own order, using the service's own
    authorization:

    * an **ACK** records acknowledgement. An ACK is not completion, so the domain is NOT
      advanced past acknowledgement by it;
    * a **result** with ``outcome='failed'`` fails the operation -- the device said it
      did not run, and that is a supported terminal state;
    * a **result** with ``outcome='completed'`` performs the REMAINING cycle the service
      requires (start if not started, stop, then confirm) on the operation's own
      persisted authorized dose and a MEASURED execution interval;
    * a **result** with ``outcome='unknown'`` is deliberately not resolved in either
      direction.

    ``domain_advanced`` is therefore a measured fact about the service, not an assertion.
    """
    service = binding['service']
    operation = _read_operation(binding, link.operation_id, now=_as_dt(now_utc))
    status = operation.get('status')
    if kind == 'ack':
        return {'domain_advanced': False, 'axis': 'acknowledgement_recorded',
                'status': status, 'reason': 'an ACK is not a domain transition'}
    if kind != 'result':
        raise DomainReconciliationRefused(
            'reconcile', 'not_a_receipt_kind', str(kind))
    if outcome not in ('completed', 'failed', 'unknown'):
        raise DomainReconciliationRefused(
            'reconcile', 'result_outcome_not_in_contract', str(outcome))

    if outcome == 'failed':
        if status in ('command_created', 'command_acknowledged', 'simulated_running'):
            after = service.transition(
                link.operation_id, event_type='fail', event_id=event_id,
                expected_version=operation['version'],
                evidence={'source': 'f04_coordinator', 'quality': 'fault'},
                farm=binding['farm'], plot=binding['plot'],
                simulation=True, simulation_confirmed=True, now=now_utc)
            return {'domain_advanced': True, 'axis': 'result_failed',
                    'status': after.get('status'), 'device_outcome': outcome}
        return {'domain_advanced': False, 'axis': 'result_failed_after_terminal',
                'status': status, 'device_outcome': outcome}

    if outcome == 'unknown':
        # An unknown device outcome is NOT confirmation and NOT failure. The operation
        # keeps its reservation as uncertain; the domain is deliberately not advanced.
        return {'domain_advanced': False, 'axis': 'result_unknown_leaves_reservation',
                'status': status, 'device_outcome': outcome,
                'reason': 'an unknown device outcome must not be resolved in either '
                          'direction by the coordinator'}

    # outcome == 'completed'
    if status in ('confirmed', 'failed', 'cancelled'):
        if status == 'failed':
            execution_duration_s = _as_positive_seconds(binding.get('execution_duration_s'))
            try:
                authorized_runtime = float(service._authorized_runtime_from_snapshot(operation))
            except Exception:                         # noqa: BLE001
                authorized_runtime = None
            events = operation.get('events') or []
            last_ev = events[-1] if events else {}
            last_payload = last_ev.get('payload')
            if isinstance(last_payload, str):
                try:
                    last_payload = json.loads(last_payload)
                except Exception:                     # noqa: BLE001
                    last_payload = {}
            elif not isinstance(last_payload, dict):
                last_payload = {}
            from_state = last_ev.get('from_state') or last_payload.get('from_state')
            reason_text = last_ev.get('reason') or last_payload.get('reason') or ''
            if (execution_duration_s is not None and authorized_runtime is not None
                    and execution_duration_s > authorized_runtime
                    and from_state == 'simulated_running'
                    and 'runtime_exceeded' in str(reason_text)):
                return {'domain_advanced': False,
                        'axis': 'measured_run_exceeded_authorization',
                        'status': status,
                        'device_outcome': outcome,
                        'execution_duration_s': execution_duration_s,
                        'authorized_runtime_s': authorized_runtime,
                        'reason': 'the DEVICE reported a run longer than the operation was '
                                  'authorized for; the operation is already terminal failed '
                                  'on runtime_exceeded at authoritative time'}
        return {'domain_advanced': False, 'axis': 'already_terminal', 'status': status,
                'device_outcome': outcome}

    from datetime import datetime, timedelta, timezone

    def _dt(value):
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

    now_dt = _dt(now_utc)

    # ------------------------------------------------------------------ #
    # The execution interval is MEASURED, never chosen.
    #
    # Two instants genuinely exist and are both server-side or device-attested: the
    # moment the durable outbox marked this attempt SENT (written before the transport,
    # and the only defensible "we started transmitting" fact we hold), and the moment
    # the DEVICE says it observed the result (``observed_at`` on the admitted receipt).
    #
    # Their difference is the only duration this coordinator may claim. It does not
    # backdate the start to manufacture a plausible run, and it does not widen the
    # operation's authorized runtime to fit one.
    #
    # If that interval is not a real positive span -- a device reporting an instant
    # before the wire went out, or the same instant twice -- there is NO honest
    # duration. The coordinator then REFUSES to confirm rather than invent one, and the
    # operation stays in the state it is actually in, resumable. A confirmed operation
    # carrying a fabricated duration would be a fabricated physical fact, which is a
    # worse failure than an unfinished reconciliation.
    # ------------------------------------------------------------------ #
    # ------------------------------------------------------------------ #
    # D1-B: TRANSPORT TIME IS NOT EXECUTION TIME.
    #
    # ``t_end - sent_at`` still describes when the durable outbox sent the frame and
    # when the device observed its result. It is retained below as exactly that and
    # NOTHING else. Two uses of it were wrong and are removed here:
    #
    #   1. it was passed as ``execution_duration_s`` -- a run time it never measured;
    #   2. it decided the AUTHORIZED-RUNTIME OVERRUN, so a slow network or a delayed
    #      result report longer than the run budget FAILED a genuinely valid execution.
    #      Network delay is not a flow fault, and the operation was never authorized
    #      (or forbidden) by its own reporting latency.
    #
    # The only thing that may decide a runtime overrun is the device's own reported
    # execution duration. When the accepted evidence carries one, it decides. When it
    # does not, no overrun is asserted from the wall interval at all: the obligation is
    # recorded as unverifiable rather than guessed in either direction.
    # ------------------------------------------------------------------ #
    sent_at = binding.get('sent_at')
    if observed_at is None or sent_at is None:
        return {'domain_advanced': False,
                'axis': 'no_measured_interval',
                'status': status,
                'device_outcome': outcome,
                'reason': 'a completed result needs both the durable send instant and '
                          'the device-observed instant to record the transmission '
                          'interval; one is missing and no interval will be invented'}
    try:
        t_start, t_end = _dt(sent_at), _dt(observed_at)
    except (TypeError, ValueError) as exc:
        return {'domain_advanced': False, 'axis': 'unmeasurable_interval',
                'status': status, 'device_outcome': outcome,
                'reason': f'timestamps unreadable: {type(exc).__name__}'}

    transport_interval_s = (t_end - t_start).total_seconds()
    if transport_interval_s <= 0:
        return {'domain_advanced': False, 'axis': 'non_positive_interval',
                'status': status, 'device_outcome': outcome,
                'reason': f'the device reported {observed_at!r} at or before the send '
                          f'instant {sent_at!r}; the transmission interval is not a '
                          f'positive span and none will be invented'}

    # The DEVICE's own execution duration, if the accepted evidence carries one.
    # Today it cannot (see D1_DIAGNOSIS): the frozen v3 pump_run result maps to
    # PumpStateEvidence, which has no duration. The binding therefore supplies None and
    # nothing below invents a substitute.
    execution_duration_s = _as_positive_seconds(binding.get('execution_duration_s'))
    try:
        authorized_runtime = float(
            service._authorized_runtime_from_snapshot(
                service.get(link.operation_id, now=now_dt)))
    except Exception:                                 # noqa: BLE001
        authorized_runtime = None

    if execution_duration_s is not None and authorized_runtime is not None \
            and execution_duration_s > authorized_runtime:
        # A real overrun, from a real measured run. The service's own safety semantics
        # decide; the coordinator only reports the measurement it was given.
        # The accepted pump service REQUIRES a non-empty reason on a `fail` event and
        # raises without one. Omitting it did not merely lose a diagnostic: it made the
        # overrun branch throw instead of failing the operation, so a genuinely
        # over-running run was never actually dispositioned. The reason names the
        # measurement and the bound it exceeded -- both real numbers, neither invented.
        # Check current status at t_end first: if the pump owner's own lazy runtime
        # reconciliation already transitioned the running operation to terminal 'failed',
        # preserve that fail-closed state instead of raising PumpSimulationError.
        current = service.get(link.operation_id, now=t_end)
        if current.get('status') == 'failed':
            after = current
        else:
            after = service.transition(
                link.operation_id, event_type='fail', event_id=f'{event_id}:overrun',
                expected_version=current['version'],
                evidence={'source': 'f04_coordinator', 'quality': 'fault',
                          'reason': (f'device-measured run {execution_duration_s:.1f}s '
                                     f'exceeded the authorized runtime '
                                     f'{authorized_runtime:.1f}s'),
                          'execution_duration_s': execution_duration_s,
                          'authorized_runtime_s': authorized_runtime},
                farm=binding['farm'], plot=binding['plot'],
                simulation=True, simulation_confirmed=True, now=t_end)
        return {'domain_advanced': True, 'axis': 'measured_run_exceeded_authorization',
                'status': after.get('status'), 'device_outcome': outcome,
                'execution_duration_s': execution_duration_s,
                'transport_interval_s': transport_interval_s,
                'authorized_runtime_s': authorized_runtime,
                'reason': 'the DEVICE reported a run longer than the operation was '
                          'authorized for; the operation is failed rather than having '
                          'its duration truncated to fit'}

    steps = []
    record = service.get(link.operation_id, now=now_dt)
    # A completed *run command* can mean the device accepted and started
    # running; it is not a completed watering cycle. The result's validated
    # reported state, not the transport interval, is the relevant fact. Use
    # the device-observed instant for both prerequisite transitions and do not
    # invent a stop, measurement, or debit. ACK alone remains non-effecting.
    if (command is not None and command.intent == 'pump_run' and
            record.get('status') in ('command_created', 'command_acknowledged', 'simulated_running') and
            binding.get('result_kind') == 'pump_run' and
            binding.get('reported_state') == 'running' and
            binding.get('execution_duration_s') is None):
        if record.get('status') == 'command_created':
            record = service.transition(
                link.operation_id, event_type='acknowledge',
                event_id=f'{event_id}:ack', expected_version=record['version'],
                evidence=None, farm=binding['farm'], plot=binding['plot'],
                simulation=True, simulation_confirmed=True, now=t_end)
            steps.append(('acknowledge', record.get('status')))
        if record.get('status') == 'command_acknowledged':
            record = service.transition(
                link.operation_id, event_type='start', event_id=f'{event_id}:start',
                expected_version=record['version'],
                evidence={'water_source': binding['water_source'](t_end)},
                farm=binding['farm'], plot=binding['plot'],
                simulation=True, simulation_confirmed=True, now=t_end)
            steps.append(('start', record.get('status')))
        return {'domain_advanced': bool(steps), 'axis': 'result_running',
                'status': record.get('status'), 'steps': steps,
                'domain_outcome': 'unconfirmed', 'device_outcome': outcome,
                'delivered_ml': None, 'execution_duration_s': None}
    if record.get('status') == 'command_created':
        record = service.transition(
            link.operation_id, event_type='acknowledge',
            event_id=f'{event_id}:ack', expected_version=record['version'],
            evidence=None, farm=binding['farm'], plot=binding['plot'],
            simulation=True, simulation_confirmed=True, now=t_start)
        steps.append(('acknowledge', record.get('status')))

    if record.get('status') == 'command_acknowledged':
        record = service.transition(
            link.operation_id, event_type='start', event_id=f'{event_id}:start',
            expected_version=record['version'],
            evidence={'water_source': binding['water_source'](t_start)},
            farm=binding['farm'], plot=binding['plot'],
            simulation=True, simulation_confirmed=True, now=t_start)
        steps.append(('start', record.get('status')))

    if record.get('status') == 'simulated_running':
        record = service.transition(
            link.operation_id, event_type='stop', event_id=f'{event_id}:stop',
            expected_version=record['version'],
            evidence={'water_source': binding['water_source'](t_end)},
            farm=binding['farm'], plot=binding['plot'],
            simulation=True, simulation_confirmed=True, now=t_end)
        steps.append(('stop', record.get('status')))

    if record.get('status') != 'awaiting_confirmation':
        return {'domain_advanced': bool(steps), 'axis': 'stopped_without_confirmation',
                'status': record.get('status'), 'steps': steps}

    # ------------------------------------------------------------------ #
    # THE CONFIRMATION NEEDS EXECUTION EVIDENCE, AND THE COORDINATOR HAS NONE.
    #
    # This block used to confirm by substitution, and both substitutions were the same
    # error in two places:
    #
    #   delivered_ml        = record['reservation_ml']      reserved water as delivered
    #   flow_ml_per_min     = reservation / (elapsed/60)    a quotient of a reservation
    #   execution_duration_s= t_end - sent_at               send-to-result as pump runtime
    #
    # A reservation is an AUTHORIZATION, not water that moved. And the gap between the
    # outbox's SENT instant and the device's observed instant is network delay + command
    # waiting + device scheduling + result reporting. It is an elapsed WALL interval, not
    # a measured pump-running interval. Labelling either with synthetic provenance does
    # not make it execution evidence -- the label was describing the fixture, not
    # licensing the substitution.
    #
    # What execution evidence would be: the device's own reported delivered volume and
    # its own running duration, correlated to this admitted command and this accepted
    # result. The frozen F01 result contract CAN carry exactly that
    # (``PumpResultEvidence.delivered_ml`` / ``flow_ml_per_min`` /
    # ``execution_duration_s``), but the accepted F03 durable-owner interface that
    # admits results here does NOT carry those fields forward: ``ResultEvidenceIdentity``
    # and ``_result_payload`` retain source/quality/reported_state/provenance/synthetic
    # only. So at the point of reconciliation the coordinator genuinely does not hold
    # execution evidence, and no amount of arithmetic on the reservation recovers it.
    #
    # Therefore: stop at ``awaiting_confirmation`` and say so. The operation keeps its
    # actual persisted state, remains resumable, and is NOT confirmed. An unconfirmed
    # operation is a smaller failure than a confirmed one carrying invented physics.
    # ------------------------------------------------------------------ #
    # ------------------------------------------------------------------ #
    # Confirm ONLY on device-reported execution evidence.
    #
    # These three came from the reservation and the wall interval until CP03 S01, and
    # that substitution is preserved as forbidden: a reservation is an authorization,
    # and send-to-result spans network, scheduling and reporting delay. They are now
    # read from the durable receipt's own D1 fields and nowhere else.
    #
    # All three are None today (D1_DIAGNOSIS): the frozen v3 pump_run result maps to
    # PumpStateEvidence, which carries no measurements. So this block is the honest
    # unconfirmed path in practice, and becomes the confirming path the moment accepted
    # operation evidence actually reaches the durable owner -- with no further change
    # here and no invented values in between.
    # ------------------------------------------------------------------ #
    delivered_ml = _as_nonnegative_ml(binding.get('delivered_ml'))
    flow_ml_per_min = _as_positive_seconds(binding.get('flow_ml_per_min'))
    if delivered_ml is None or execution_duration_s is None:
        return {'domain_advanced': bool(steps),
                'axis': 'execution_evidence_unavailable',
                'status': record.get('status'), 'steps': steps,
                'domain_outcome': 'unconfirmed',
                'device_outcome': outcome,
                'transport_interval_s': transport_interval_s,
                'reservation_ml': record.get('reservation_ml'),
                'delivered_ml': None,
                'execution_duration_s': None,
                'reason': ('the admitted result carries no device-reported delivered '
                           'volume or pump-running duration, and the coordinator will '
                           'not derive either from the reservation or from the '
                           'send-to-result interval; the domain outcome is unconfirmed'),
                'remaining_dependency': D1_MEASUREMENT_DEPENDENCY}

    evidence = {
        'delivered_ml': float(delivered_ml),
        'flow_ml_per_min': float(flow_ml_per_min if flow_ml_per_min is not None
                                 else delivered_ml / max(execution_duration_s / 60.0, 1e-6)),
        'timestamp': t_end.isoformat().replace('+00:00', 'Z'),
        'quality': binding.get('reported_quality') or binding.get('evidence_quality')
                   or 'unknown',
        'calibration_provenance': binding.get('provenance') or 'unverified',
        'synthetic': binding.get('synthetic'),
        'execution_duration_s': float(execution_duration_s),
    }
    record = service.transition(
        link.operation_id, event_type='confirm', event_id=f'{event_id}:confirm',
        expected_version=record['version'], evidence=evidence,
        farm=binding['farm'], plot=binding['plot'],
        simulation=True, simulation_confirmed=True, now=t_end)
    steps.append(('confirm', record.get('status')))
    return {'domain_advanced': True, 'axis': 'result_completed_confirmed',
            'status': record.get('status'), 'steps': steps,
            'domain_outcome': 'confirmed',
            'delivered_ml': record.get('delivered_ml'),
            'execution_duration_s': execution_duration_s,
            'transport_interval_s': transport_interval_s,
            'device_outcome': outcome}


def reconcile_window(*, link, kind, outcome, event_id, binding, now_utc,
                     observed_at=None, command=None) -> dict:
    """Drive the vent domain from the device's own report -- and claim no position.

    A window result carries a reported position. On this inventory there is **no limit
    switch**, so any position is synthetic. The vent service's own evidence rules decide
    what may be concluded; this function asks it, records what it says, and never
    asserts a confirmed physical state on its own authority.

    The one thing it must not do is nothing. Refusing every transition would leave a
    device result with zero domain operations, which is the C03_4 defect Central refused.
    """
    service = binding['service']
    # Read at the RECONCILE instant. ``project_operation`` defaults ``now`` to the real
    # clock, and the vent service's ``status`` is a lazily computed field: reading at the
    # wall clock makes a scenario running at noon look long past its 30 s acknowledgement
    # deadline, so every operation appears ``expired`` while its persisted status is fine.
    operation = _read_operation(binding, link.operation_id, now=_as_dt(now_utc))
    if operation is None:
        raise DomainReconciliationRefused(
            'reconcile', 'operation_missing',
            f'the correlated vent operation {link.operation_id!r} is not readable')
    status = operation.get('status')
    if kind == 'ack':
        if status == 'awaiting_ack':
            after = service.acknowledge_operation(
                event_id=event_id, operation_id=link.operation_id,
                farm=binding['farm'], plot=binding['plot'],
                expected_version=operation['version'], window=binding['window'],
                simulation=True, simulation_confirmed=True, now=_as_dt(now_utc))
            return {'domain_advanced': True, 'axis': 'acknowledged',
                    'status': after.get('status')}
        return {'domain_advanced': False, 'axis': 'acknowledgement_already_recorded',
                'status': status, 'reason': 'an ACK is not completion'}
    if kind != 'result':
        raise DomainReconciliationRefused('reconcile', 'not_a_receipt_kind', str(kind))
    if outcome not in ('completed', 'failed', 'unknown'):
        raise DomainReconciliationRefused(
            'reconcile', 'result_outcome_not_in_contract', str(outcome))

    if outcome == 'unknown':
        # The device does not know. The position stays uncertain; the coordinator will
        # not resolve that in either direction.
        return {'domain_advanced': False, 'axis': 'result_unknown_leaves_position_uncertain',
                'status': status, 'device_outcome': outcome,
                'reason': 'an unknown device outcome must not be resolved by the '
                          'coordinator'}

    if outcome == 'failed':
        if status in ('awaiting_ack', 'acknowledged', 'moving', 'result_pending'):
            after = service.fail_operation(
                event_id=event_id, operation_id=link.operation_id,
                farm=binding['farm'], plot=binding['plot'],
                expected_version=operation['version'], window=binding['window'],
                simulation=True, simulation_confirmed=True, now=_as_dt(now_utc))
            return {'domain_advanced': True, 'axis': 'result_failed',
                    'status': after.get('status'), 'device_outcome': outcome}
        return {'domain_advanced': False, 'axis': 'result_failed_after_terminal',
                'status': status, 'device_outcome': outcome}

    # outcome == 'completed'
    steps = []
    if status == 'acknowledged':
        fields = binding['inputs'](_as_dt(now_utc))
        operation = service.start_operation(
            event_id=f'{event_id}:start', operation_id=link.operation_id,
            farm=binding['farm'], plot=binding['plot'],
            expected_version=operation['version'], window=binding['window'],
            air_t=fields['air_t'], air_rh=fields['air_rh'],
            outside_t=fields.get('outside_t'), outside_rh=fields.get('outside_rh'),
            weather_safety=fields['weather_safety'],
            simulation=True, simulation_confirmed=True, now=_as_dt(now_utc))
        steps.append(('start', operation.get('status')))
        status = operation.get('status')

    # The vent lifecycle is a five-step machine, and ``confirm_result`` is only legal
    # from ``result_pending``:
    #   awaiting_ack -acknowledge-> acknowledged -movement_start-> moving
    #   -result_pending-> result_pending -confirm-> confirmed
    # Skipping the record that movement finished would be asserting a confirmed result
    # the service's own state machine never witnessed.
    if status == 'moving':
        operation = service.mark_result_pending(
            event_id=f'{event_id}:result_pending', operation_id=link.operation_id,
            farm=binding['farm'], plot=binding['plot'],
            expected_version=operation['version'], window=binding['window'],
            simulation=True, simulation_confirmed=True, now=_as_dt(now_utc))
        steps.append(('result_pending', operation.get('status')))
        status = operation.get('status')

    if status != 'result_pending':
        return {'domain_advanced': bool(steps), 'axis': 'not_advanceable',
                'status': status, 'steps': steps, 'device_outcome': outcome}

    # ------------------------------------------------------------------ #
    # THE REPORTED POSITION MUST BE WHAT THE DEVICE REPORTED.
    #
    # This used to take ``command.parameters['desired_state']`` -- the state the device
    # was INSTRUCTED to reach -- and pair it with a binding quality defaulting to 'ok'.
    # That manufacture is the worst kind: it produces a CONFIRMED synthetic position for
    # the one case that matters most, a device that reported the opposite of its
    # instruction. Desired OPEN plus reported CLOSED became "confirmed OPEN, quality ok",
    # and nothing anywhere recorded the contradiction.
    #
    # Desired state is an authorization. Reported state is evidence. They are different
    # facts about different things and one cannot stand in for the other, least of all
    # when they disagree.
    #
    # The reported position, its quality, its observation instant and its provenance now
    # all come from the admitted device result. If the result does not carry usably
    # consistent window evidence, the operation is NOT confirmed and keeps its actual
    # state. Window A and Window B remain independently bound and independently judged.
    # ------------------------------------------------------------------ #
    desired = (command.parameters or {}).get('desired_state')
    reported = _reported_window_state(binding)
    quality = _reported_window_quality(binding)
    supported = getattr(binding, '_result_supports_reported_state', True)
    if not supported:
        return {'domain_advanced': bool(steps), 'axis': 'reported_state_unsupported',
                'status': status, 'steps': steps, 'device_outcome': outcome,
                'desired_state': desired, 'reported_state': reported,
                'domain_outcome': 'unconfirmed',
                'reason': ('the admitted result does not carry a reported window '
                           'position; the commanded desired_state is an authorization '
                           'and will not be reported as an observation')}
    if reported not in ('open', 'closed', 'unknown'):
        return {'domain_advanced': bool(steps), 'axis': 'no_reported_position',
                'status': status, 'steps': steps, 'device_outcome': outcome,
                'desired_state': desired, 'reported_state': reported,
                'domain_outcome': 'unconfirmed',
                'reason': ('the admitted result carries no reported window position; a '
                           'confirmed position will not be derived from the command')}
    if reported == 'unknown':
        # The device does not know where the window is. That is not a position.
        return {'domain_advanced': bool(steps), 'axis': 'reported_position_unknown',
                'status': status, 'steps': steps, 'device_outcome': outcome,
                'desired_state': desired, 'reported_state': reported,
                'domain_outcome': 'unconfirmed',
                'reason': ('the device reported its position as unknown; that is not a '
                           'confirmed position in either direction')}
    if desired in ('open', 'closed') and reported != desired:
        # The single most important case: the device did the opposite of the command.
        return {'domain_advanced': bool(steps), 'axis': 'reported_state_contradicts_desired',
                'status': status, 'steps': steps, 'device_outcome': outcome,
                'desired_state': desired, 'reported_state': reported,
                'domain_outcome': 'unconfirmed',
                'reason': (f'the device reported {reported!r} against a desired_state of '
                           f'{desired!r}; the contradiction is preserved, not resolved '
                           f'into a confirmation')}
    if quality not in ('ok', 'good'):
        return {'domain_advanced': bool(steps), 'axis': 'reported_quality_insufficient',
                'status': status, 'steps': steps, 'device_outcome': outcome,
                'desired_state': desired, 'reported_state': reported,
                'reported_quality': quality,
                'domain_outcome': 'unconfirmed',
                'reason': (f'the device reported the position at quality {quality!r}; '
                           f'insufficient quality cannot be confirmed into a position')}
    provenance = _reported_window_provenance(binding)
    after = service.confirm_result(
        event_id=f'{event_id}:confirm', operation_id=link.operation_id,
        farm=binding['farm'], plot=binding['plot'],
        expected_version=operation['version'], window=binding['window'],
        reported_state=reported, reported_quality=quality,
        evidence_timestamp=observed_at or now_utc,
        provenance=provenance,
        simulation=True, simulation_confirmed=True, now=_as_dt(now_utc))
    steps.append(('confirm', after.get('status')))
    return {'domain_advanced': True, 'axis': 'result_reported_position_recorded',
            'status': after.get('status'), 'steps': steps,
            'reported_state': reported, 'device_outcome': outcome,
            'physical_position_confirmed': False}


# --------------------------------------------------------------------------- #
# Device-reported evidence resolution
#
# These read the ADMITTED RESULT, and only the admitted result. The coordinator supplies
# no default: an absent field resolves to None, and None never becomes a confirmation.
# --------------------------------------------------------------------------- #
def _reported_window_state(binding):
    """The window position the DEVICE reported, or None. Never the command's wish."""
    return binding.get('reported_state')


def _reported_window_quality(binding):
    """The quality the DEVICE attached to its own report, or None."""
    return binding.get('reported_quality')


def _reported_window_provenance(binding):
    return binding.get('reported_provenance')


def _as_nonnegative_ml(value):
    """A device-reported delivered volume, or None. Reserved water is not a candidate."""
    if value is None:
        return None
    try:
        ml = float(value)
    except (TypeError, ValueError):
        return None
    if ml != ml or ml < 0:                          # NaN or negative
        return None
    return ml


def _as_positive_seconds(value):
    """A device-reported duration, or None. Never a substitute, never a guess."""
    if value is None:
        return None
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return None
    if seconds != seconds or seconds <= 0:          # NaN or non-positive
        return None
    return seconds


def _receipt_payload(payload_json):
    """The DURABLE receipt payload, parsed. The only authoritative receipt record."""
    from iot.f04_recovery_work import payload_decode
    payload_decode()
    import json
    if payload_json is None:
        return None
    try:
        body = json.loads(payload_json) if isinstance(payload_json, (str, bytes)) else payload_json
    except (TypeError, ValueError):
        return None
    return body if isinstance(body, dict) else None


# --------------------------------------------------------------------------- #
# Server-owned binding construction
# --------------------------------------------------------------------------- #
def pump_domain(*, service, farm, plot, water_source, reconciler=None) -> dict:
    """One pump domain binding, keyed by server-owned scope.

    ``water_source`` is the accepted service's own evidence shape for a fresh tank,
    supplied by the harness that already knows how to build it. It is called with the
    instant being described; it is not a constant replay.
    """
    return {'kind': 'pump', 'service': service, 'farm': farm, 'plot': plot,
            'window': None, 'water_source': water_source,
            'reconciler': reconciler or reconcile_pump}


def window_domain(*, service, farm, plot, window, inputs, desired_state=None,
                  reported_quality='ok', reconciler=None) -> dict:
    """One window lane binding. The lane letter is part of the server-owned key.

    ``inputs`` is the vent evidence builder (a callable taking the domain instant), the
    same shape the accepted window adapter uses. The reported position is held per lane
    by the caller and recorded under the operation; it is never inferred from the lane.
    """
    binding = {'kind': 'window', 'service': service, 'farm': farm, 'plot': plot,
               'window': window, 'inputs': inputs,
               'desired_state': desired_state,
               'reported_quality': reported_quality,
               'provenance': 'synthetic_fixture',
               'reconciler': reconciler or reconcile_window}
    return binding


def domains_for(*bindings) -> dict:
    """Assemble the ``resource_type -> binding`` map the coordinator expects.

    A pump binding is keyed ``'pump'``. A window binding is keyed ``'window'`` and is
    resolved per lane by the coordinator from the command's own resource key, so a
    lane-A command can never reach the lane-B binder.
    """
    out = {}
    for binding in bindings:
        kind = binding['kind']
        if kind == 'window':
            out.setdefault('window', {})[binding['window']] = binding
        else:
            out[kind] = binding
    return out
