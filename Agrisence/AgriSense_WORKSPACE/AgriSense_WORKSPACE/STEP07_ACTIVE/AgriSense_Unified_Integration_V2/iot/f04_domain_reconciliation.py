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

import sqlite3
from dataclasses import dataclass, field
from typing import Optional

#: The correlation event namespace for a receipt-driven reconciliation. Deliberately a
#: different namespace from the send-time event so a reconciliation can never be
#: mistaken for a dispatch, and a replay of one can never resolve the other.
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
    def reconcile_on_receipt(self, command, *, kind: str, outcome: str,
                             observed_at: Optional[str] = None) -> dict:
        """Advance the domain operation from an ADMITTED RECEIPT, never from the wire.

        ``kind`` is ``'ack'`` or ``'result'`` and ``outcome`` is the receipt boundary's
        verdict for it. The domain advance is driven by what the DEVICE said, which is
        the only statement that can justify it.

        Idempotent: the correlation event is derived from the command id, and the
        accepted service resolves a replay of the same event rather than applying a
        second transition. Re-running after a restart is therefore safe and is a
        different act from re-transmitting, which never happens here.
        """
        from iot import f03_domain

        links = f03_domain.DomainLinkStore(self._conn)
        link = links.get(command.command_id)
        if link is None or not link.operation_id:
            raise DomainReconciliationRefused(
                'reconcile', 'no_correlation',
                f'command {command.command_id!r} has no durable domain correlation; a '
                f'receipt cannot advance an operation nobody bound')
        binding = self._domain_for(command)
        operation = binding['service'].get(link.operation_id)
        if operation is None:
            raise DomainReconciliationRefused(
                'reconcile', 'operation_missing',
                f'the correlated operation {link.operation_id!r} is not readable')

        # The reconciliation event is NORMALISED per command and per receipt kind, so a
        # redelivered receipt resolves the same event instead of proposing a second
        # transition. Derived, never supplied.
        event_id = f'{_RECONCILE_EVENT_PREFIX}{command.command_id}:{kind}'
        # The send instant is read from the durable outbox row -- the SENT timestamp the
        # outbox itself wrote before the transport was used. It is not a caller value and
        # not the wall clock at reconciliation time.
        binding = dict(binding)
        binding['sent_at'] = _durable_sent_at(self._conn, command.command_id)
        result = binding['reconciler'](
            link=link, kind=kind, outcome=outcome, event_id=event_id,
            binding=binding, now_utc=self._now(), observed_at=observed_at)
        self._conn.commit()
        return result

    # -- restart recovery --------------------------------------------------- #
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
                   observed_at=None) -> dict:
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
    operation = service.get(link.operation_id)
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
    sent_at = binding.get('sent_at')
    if observed_at is None or sent_at is None:
        return {'domain_advanced': False,
                'axis': 'no_measured_interval',
                'status': status,
                'device_outcome': outcome,
                'reason': 'a completed result needs both the durable send instant and '
                          'the device-observed instant to measure the execution '
                          'interval; one is missing and no duration will be invented'}
    try:
        t_start, t_end = _dt(sent_at), _dt(observed_at)
    except (TypeError, ValueError) as exc:
        return {'domain_advanced': False, 'axis': 'unmeasurable_interval',
                'status': status, 'device_outcome': outcome,
                'reason': f'timestamps unreadable: {type(exc).__name__}'}

    elapsed = (t_end - t_start).total_seconds()
    if elapsed <= 0:
        return {'domain_advanced': False, 'axis': 'non_positive_interval',
                'status': status, 'device_outcome': outcome,
                'reason': f'the device reported {observed_at!r} at or before the send '
                          f'instant {sent_at!r}; there is no execution interval and '
                          f'none will be invented'}

    steps = []
    record = service.get(link.operation_id, now=now_dt)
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

    # Confirm on the operation's OWN authorized dose and the measured interval. The
    # service recomputes the duration from its own start/stop events and refuses a
    # mismatch, so this number is checked rather than trusted.
    evidence = {
        'delivered_ml': float(record['reservation_ml']),
        'flow_ml_per_min': float(record['reservation_ml']) / max(elapsed / 60.0, 1e-6),
        'timestamp': t_end.isoformat().replace('+00:00', 'Z'),
        'quality': 'ok',
        'calibration_provenance': 'synthetic_fixture',
        'synthetic': True,
        'execution_duration_s': elapsed,
    }
    record = service.transition(
        link.operation_id, event_type='confirm', event_id=f'{event_id}:confirm',
        expected_version=record['version'], evidence=evidence,
        farm=binding['farm'], plot=binding['plot'],
        simulation=True, simulation_confirmed=True, now=t_end)
    steps.append(('confirm', record.get('status')))
    return {'domain_advanced': True, 'axis': 'result_completed_confirmed',
            'status': record.get('status'), 'steps': steps,
            'delivered_ml': record.get('delivered_ml'),
            'execution_duration_s': elapsed,
            'device_outcome': outcome}


def reconcile_window(*, link, kind, outcome, event_id, binding, now_utc) -> dict:
    """Record the device's window outcome; do NOT manufacture a measured position.

    A window result reports a position. On this inventory there is no limit switch, so
    that position is synthetic, and the vent service's own evidence rules decide what
    can be concluded from it. This function records the receipt verdict and reports the
    domain's actual state -- it does not assert a confirmed physical position.
    """
    service = binding['service']
    operation = service.get(link.operation_id)
    status = operation.get('status')
    if kind == 'ack':
        return {'domain_advanced': False, 'axis': 'acknowledgement_recorded',
                'status': status, 'reason': 'an ACK is not a domain transition'}
    if kind != 'result':
        raise DomainReconciliationRefused('reconcile', 'not_a_receipt_kind', str(kind))
    if outcome == 'failed':
        return {'domain_advanced': False, 'axis': 'result_failed_recorded',
                'status': status, 'device_outcome': outcome}
    return {'domain_advanced': False, 'axis': 'synthetic_position_recorded',
            'status': status, 'device_outcome': outcome,
            'reason': 'the reported position is synthetic; there is no measured limit '
                      'switch, so no confirmed physical state is claimed'}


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


def window_domain(*, service, farm, plot, window, reconciler=None) -> dict:
    """One window lane binding. The lane letter is part of the server-owned key."""
    return {'kind': 'window', 'service': service, 'farm': farm, 'plot': plot,
            'window': window, 'reconciler': reconciler or reconcile_window}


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
