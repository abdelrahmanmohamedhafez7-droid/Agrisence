"""The connected simulation adapter: F03 commands driving actual domain services.

This is the one new module Package B authorizes. It is an *adapter*, not a domain
implementation: every authorization decision below is made by the accepted irrigation and
ventilation services. Nothing here recomputes a dose, a threshold, a window position or a
safety verdict, and nothing here can authorize an operation the domain would refuse.

The correlation problem, and why it is the hard part
----------------------------------------------------
F03 and the domain services keep separate durable records. A pump operation exists in the
domain's SQLite database; the command that caused it exists in F03's ledger. There is no
shared transaction between the two, and Claiming otherwise would be a lie: if the process
dies between "domain operation created" and "ledger linked", the two databases genuinely
disagree for a while.

So the adapter does not claim atomicity. It claims **create-or-resolve by stable request
identity**, which is what makes interruption survivable:

* the domain services already implement idempotent create keyed on ``event_id`` with a
  fingerprint mismatch refusal (measured, not assumed -- see ``PumpSimulation.create_operation``
  and ``VentSimulation.create_operation``);
* the adapter derives ``event_id`` deterministically from the F03 command identity, so a
  restart after a crash resolves to the *same* domain operation rather than creating a
  second one;
* the link back into F03 is written after the domain call and is itself idempotent, so a
  crash before the link is repaired on the next attempt without touching the domain.

That is a real recovery property with a real window, and the window is reported rather than
papered over.

Duplicate-effect prevention is the union of two mechanisms
----------------------------------------------------------
F03's durable pre-send reservation stops the *same attempt* being dispatched twice. The
domain's ``event_id`` idempotency stops the same *command* creating two operations even if
a later attempt is legitimately allowed. Neither substitutes for the other: the reservation
cannot see across processes that lost the ledger, and the domain cannot see F03's attempts.

What this adapter refuses to do
-------------------------------
It never treats an ACK as completion, never treats a reported pump operation as delivered
water, and never upgrades a fixture posture into connected authority. ``simulation`` and
``simulation_confirmed`` are passed as literal ``True`` because that is what the domain
requires for a software-only operation -- and that requirement is itself the guarantee that
nothing physical is being asked for.
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone

from iot.f03_contracts import F03StateError

#: The accepted canonical resource identities (Central's Section 11, verbatim).
PUMP_PREFIX = 'v1:'
WINDOW_PREFIX = 'vent_v1:'

#: Non-terminal domain states. Used only to read the domain's own answer back; the adapter
#: does not decide what the states are.
PENDING_STATUSES = ('created', 'acknowledged', 'running', 'started', 'result_pending')


class ConnectedDomainError(F03StateError):
    """The domain refused, or the correlation could not be established."""


@dataclass(frozen=True)
class DomainLink:
    """The durable correlation between one F03 command and one domain operation.

    ``event_id`` is the correlation key and is a pure function of the command identity, so
    it is reproducible by a process that has lost everything except the ledger row. The
    remaining fields describe what was actually created, and are filled in on resolve.
    """

    command_id: str
    operation_id: str
    resource_key: str
    event_id: str
    resolved: bool = False
    duplicate: bool = False

    @property
    def is_complete(self) -> bool:
        return self.resolved


def _domain_now(now_utc: str) -> datetime:
    """F03 stores instants as text; the domain services take aware datetimes.

    Conversion is explicit rather than letting each call site guess, and a value that is
    not a UTC instant raises instead of being silently coerced.
    """
    if not isinstance(now_utc, str) or not now_utc.endswith('Z'):
        raise ConnectedDomainError(f'{now_utc!r} is not a UTC instant')
    parsed = datetime.fromisoformat(now_utc.replace('Z', '+00:00'))
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(None):
        raise ConnectedDomainError(f'{now_utc!r} is not a UTC instant')
    return parsed.astimezone(timezone.utc)


def correlation_event_id(command_id: str) -> str:
    """The deterministic domain ``event_id`` for an F03 command.

    Deliberately a function of the command identity alone. It must not depend on the
    attempt number, the clock or any other value that a restart could produce differently,
    because its whole purpose is to be the same value after a crash.
    """
    if not command_id or not isinstance(command_id, str):
        raise ConnectedDomainError('a command identity is required for correlation')
    return 'f03-' + hashlib.sha256(command_id.encode()).hexdigest()[:32]


def validate_original_stop_link(command, links):
    """Read-only original-run link validation shared by both stop paths."""
    parameters = command.parameters or {}
    target = parameters.get('stop_operation_id')
    target_version = parameters.get('stop_operation_version')
    run_command_id = parameters.get('stop_run_command_id')
    target_event_id = parameters.get('stop_target_event_id')
    if not target or target_version is None:
        raise _refusal_before_effect(
            'a pump_stop command must name its target operation and version; refusing to '
            'stop by selection rather than by identity')
    if not run_command_id or not target_event_id:
        raise _refusal_before_effect(
            'a pump_stop must name the ORIGINAL run command and its creation event; a '
            'caller-supplied target that is not tied to an authorised run is not authority '
            'to stop it')

    # P2. The target is not accepted because the caller named it. It must equal the
    # PERSISTED domain link of the original run command -- same environment, same resource,
    # same domain operation -- and that link must be resolved. A same-scope operation the
    # caller merely names is refused, which is what prevents stopping an unrelated run.
    origin = links.get(run_command_id)
    if origin is None:
        raise _refusal_before_effect(
            f'no durable domain link exists for the named original run {run_command_id!r}; '
            'a stop cannot inherit authority from a run this ledger never dispatched')
    if not getattr(origin, 'resolved', False) or not origin.operation_id:
        raise _refusal_before_effect(
            f'the original run {run_command_id!r} has no RESOLVED domain operation; a stop '
            'whose target nobody established is not a stop')
    if origin.operation_id != target:
        raise _refusal_before_effect(
            f'the stop names {target!r} but the original run {run_command_id!r} resolved to '
            f'{origin.operation_id!r}; refusing to stop an operation that run never created')
    if origin.resource_key != command.resource_key:
        raise _refusal_before_effect(
            f'the original run belongs to {origin.resource_key!r}, not to '
            f'{command.resource_key!r}; refusing a cross-resource stop')
    if origin.event_id != target_event_id:
        raise _refusal_before_effect(
            f'the stop names creation event {target_event_id!r} but the original run '
            f'{run_command_id!r} was created under {origin.event_id!r}; refusing a stop '
            'that attributes itself to a transition that never happened')

    return origin, target, target_version


@dataclass
class DomainLinkStore:
    """Durable correlation rows, kept in F03's own ledger database.

    A separate table rather than a column on the command: the correlation describes a
    *different* database's object, and keeping it apart makes it obvious that the two are
    not one transaction.
    """

    conn: sqlite3.Connection

    def ensure(self) -> None:
        """The table is provisioned, not created here.

        It used to be created lazily on first use, which meant a healthy ledger acquired a
        table the schema did not know about and then failed its own shape validation on the
        next open. Shape is the schema's business; this class only reads and writes rows.
        """
        if self.conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='f03_domain_link'"
        ).fetchone() is None:
            from iot.f03_contracts import F03SchemaError
            raise F03SchemaError(
                'f03_domain_link is missing; this ledger was not provisioned')

    def get(self, command_id: str) -> DomainLink | None:
        self.ensure()
        row = self.conn.execute(
            'SELECT command_id, operation_id, resource_key, event_id, resolved, duplicate '
            'FROM f03_domain_link WHERE command_id=?', (command_id,)).fetchone()
        if row is None:
            return None
        return DomainLink(command_id=row[0], operation_id=row[1], resource_key=row[2],
                          event_id=row[3], resolved=bool(row[4]), duplicate=bool(row[5]))

    def record_intent(self, *, command_id: str, resource_key: str, event_id: str,
                      now_utc: str) -> None:
        """Record that a domain call is about to be attempted. Committed BEFORE the call.

        This is the write that makes the window observable: after a crash, a row with
        ``resolved=0`` says "a domain operation may or may not exist under this event_id",
        which is precisely the uncertainty the restart must resolve rather than assume.
        """
        self.ensure()
        self.conn.execute(
            'INSERT INTO f03_domain_link '
            '(command_id, resource_key, event_id, resolved, duplicate, linked_at_utc) '
            'VALUES (?,?,?,0,0,?) ON CONFLICT(command_id) DO NOTHING',
            (command_id, resource_key, event_id, now_utc))

    def record_resolution(self, *, command_id: str, operation_id: str, duplicate: bool,
                          now_utc: str) -> None:
        self.ensure()
        self.conn.execute(
            'UPDATE f03_domain_link SET operation_id=?, resolved=1, duplicate=?, '
            'linked_at_utc=? WHERE command_id=?',
            (operation_id, 1 if duplicate else 0, now_utc, command_id))


# --------------------------------------------------------------------------- #
# C02: exact resource and intent reconciliation, before any domain effect
# --------------------------------------------------------------------------- #

def _runtime_authority_refusal(message: str):
    """The command's runtime and the operation's authority disagree.

    Distinct from ``_refusal_before_effect``: by the time this is raised the domain has
    already created an operation record, so the resource is held even though nothing was
    transmitted. Reporting it as a transport refusal would advertise a safe retry that the
    held operation makes false.
    """
    from iot.f03_outbox import DispatchFailure, RUNTIME_AUTHORITY_MISMATCH
    failure = DispatchFailure(f'runtime authority refused: {message}')
    failure.reason_code = RUNTIME_AUTHORITY_MISMATCH
    return failure


def _refusal_before_effect(message: str):
  """A refusal raised BEFORE anything durable happened.

  Distinct from a domain refusal on purpose: this one is F03 declining to ask the
  domain a question about somebody else's resource, so there is no domain operation to
  resolve afterwards and retrying with corrected wiring cannot duplicate anything.
  """
  from iot.f03_outbox import DispatchFailure
  return DispatchFailure(f'resource refused: {message}')


def _check_command_resource(command, *, expected_type: str, expected_key: str,
                          farm: str, plot: str) -> None:
  """Refuse a command whose durable resource is not this adapter's resource.

  Central's finding was exact: the adapter used its own ``farm``/``plot``/``window``
  when creating the domain operation, and nothing reconciled that against the command.
  Two adapters for two windows made cross-routing less likely, not impossible.

  The identity that decides is the command's ``resource_key``, which the ledger
  CHECK-constrained at submit time. The adapter's own fields are a claim about itself,
  and they are compared against it rather than trusted.

  Runs before ``record_intent``, so a refusal leaves no F03 link and no domain effect.
  """
  if command.resource_type != expected_type:
      raise _refusal_before_effect(
          f'command resource_type {command.resource_type!r} is not {expected_type!r}')
  if command.resource_key != expected_key:
      raise _refusal_before_effect(
          f'command resource_key {command.resource_key!r} is not this adapter\'s '
          f'{expected_key!r}')
  if (command.farm, command.plot) != (farm, plot):
      raise _refusal_before_effect(
          f'command scope {command.farm!r}/{command.plot!r} is not this adapter\'s '
          f'{farm!r}/{plot!r}')



@dataclass
class ConnectedIrrigationAdapter:
    """Drives the accepted pump simulation service from an F03 command.

    Implements F03's adapter protocol (``send``) so it can be passed to ``dispatch``
    unchanged. The reservation, ownership and duplicate checks have already run by the time
    ``send`` is reached; this class is the part that talks to the domain.
    """

    pump: object                      # services.pump_simulation.PumpSimulation
    links: DomainLinkStore
    decision_inputs: object           # dict, or a callable taking the domain datetime
    farm: str
    plot: str
    crop: str = 'tomato'
    stage: str = 'vegetative'
    environment: str = 'greenhouse'
    calls: list = field(default_factory=list)

    def send(self, *, command, attempt_no: int, now_utc: str) -> None:
        from iot.f03_contracts import command_resource_key
        # P1: the dispatch boundary. The link store carries the connection this adapter writes
        # through, so it must be a LIVE owned handle before any domain call.
        from iot.f03_schema import require_live_owned_handle
        require_live_owned_handle(self.links.conn, consumer='ConnectedIrrigationAdapter.send')
        # C02: the durable command decides the resource, not this instance's fields.
        _check_command_resource(
            command, expected_type='pump',
            expected_key=command_resource_key(resource_type='pump',
                                              farm=self.farm, plot=self.plot),
            farm=self.farm, plot=self.plot)
        if command.intent not in ('pump_run', 'pump_stop'):
            raise _refusal_before_effect(
                f'intent {command.intent!r} is not an irrigation intent')

        # D03. ``create_operation`` creates a RUN. Accepting ``pump_stop`` here and calling
        # it anyway performed the opposite of the command: the durable intent said stop and
        # the domain started watering. The accepted service has no "a stop creates an
        # operation" interface -- stopping is a transition on an existing operation -- so a
        # stop arriving at this adapter is an unsupported intent and is refused before any
        # effect rather than silently reinterpreted.
        # I03. A pump_stop is now a SUPPORTED connected command, but it must never travel the
        # creation path. Its target comes from the DURABLE domain link of the operation this
        # stop addresses, recorded on the command at submission -- not chosen here, and never
        # "whichever operation is active".
        if command.intent == 'pump_stop':
            self._send_stop(command, attempt_no=attempt_no, now_utc=now_utc)
            return
        if command.intent != 'pump_run':
            raise _refusal_before_effect(
                f'intent {command.intent!r} is not a supported pump intent')

        event_id = correlation_event_id(command.command_id)
        self.calls.append({'command_id': command.command_id, 'event_id': event_id,
                           'attempt_no': attempt_no})
        self.links.record_intent(command_id=command.command_id,
                                 resource_key=command.resource_key,
                                 event_id=event_id, now_utc=now_utc)
        # D03. The accepted service DERIVES the runtime from its own recomputation of the
        # decision; ``create_operation`` takes no runtime argument and must not, because
        # "the operation is never created from caller-supplied dose, limits, runtime, flow or
        # tolerance". So the adapter cannot impose the command's runtime on the service, and
        # attempting to would be re-implementing the service's authority. What the adapter
        # can and does do is refuse a command that carries no runtime at all, so a command
        # with missing authority is never dispatched into a service that would invent one.
        commanded_runtime = (command.parameters or {}).get('authorized_runtime_s')
        if commanded_runtime is None:
            raise _refusal_before_effect(
                'the command does not authorise a runtime; refusing to let the domain '
                'choose one on its behalf')

        # F03-A. If this command came from a PREPARED request, dispatch must CONSUME the
        # prepared operation rather than create a second one. Re-creating would reserve twice
        # for a single intent -- the duplicate this whole path exists to prevent -- and would
        # yield a runtime the caller never saw.
        result = self._prepared_result(command, now_utc)
        if result is None:
            try:
                result = self.pump.create_operation(
                    event_id=event_id, farm=self.farm, plot=self.plot,
                    crop=self.crop, stage=self.stage, environment=self.environment,
                    irrigation=self._inputs_at(_domain_now(now_utc)),
                    simulation=True, simulation_confirmed=True, now=_domain_now(now_utc))
            except Exception as exc:
                # C03: a domain exception is not automatically proof that nothing happened.
                # The accepted services raise their own *Error types from validation that runs
                # BEFORE their transaction opens, so those establish non-execution. Anything
                # else is an unknown outcome, and an unknown outcome must not become a
                # safe-retry reason just because it arrived as an exception.
                if _is_known_refusal(exc):
                    raise _domain_refusal(exc) from exc
                raise _domain_uncertain(exc) from exc
            # E03. EXACT RUNTIME CORRESPONDENCE, before the command can be recorded as SENT.
        #
        # Applies to BOTH paths. On a prepared request the comparison is the whole point: the
        # command's runtime was taken from this very operation's authority, so a disagreement
        # here means the authority changed underneath, which must refuse rather than send.
        #
        # Exact, with no tolerance: a tolerance would widen the command's authority, which is
        # precisely what must not happen. Disagreement refuses BEFORE the run.
        prepared = self._row(result['operation_id']) if result.get('operation_id') else None
        if prepared is None:
            raise _runtime_authority_refusal(
                'the domain operation could not be read back; there is no authority to '
                'compare the command against, and recording SENT would be unsupported')
        derived = prepared.get('authorized_runtime_s')
        if derived is None:
            raise _runtime_authority_refusal(
                'the domain operation carries no authorised runtime; there is nothing to '
                'compare the command against')
        if float(derived) != float(commanded_runtime):
            raise _runtime_authority_refusal(
                f'the command authorises a runtime of {float(commanded_runtime):g}s but the '
                f'operation authority is {float(derived):g}s; refusing to record an intent '
                'the domain did not authorise (no substitution, no widening)')

        self.links.record_resolution(
            command_id=command.command_id,
            operation_id=result['operation_id'],
            duplicate=bool(result.get('duplicate')),
            now_utc=now_utc)

    def _inputs_at(self, when) -> dict:
        """The decision inputs, built at send time when a callable was given.

        Irrigation evidence is freshness-checked by the domain against the observation
        timestamps, so inputs captured when the adapter was constructed are stale by the
        time a command is actually dispatched. Building them from the dispatch instant is
        not a convenience: evidence stamped an hour ago is exactly what ``blocked_sensor``
        is for, and a fixture that re-dates its evidence to bypass that would be pretending
        the domain authorized something it did not.
        """
        if callable(self.decision_inputs):
            return self.decision_inputs(when)
        return self.decision_inputs

    def _prepared_result(self, command, now_utc: str):
        """The already-prepared operation for this command's request, or ``None``.

        Preparation happens BEFORE the command exists (the contract requires a runtime at
        submission, and preparation is how that runtime is obtained), so the correlation is
        keyed on the STABLE REQUEST identity rather than the command. This is the consuming
        half: dispatch reuses the prepared operation instead of creating a second one.

        Returns ``None`` when the request was never prepared, so the ordinary create path is
        unchanged and the isolated fixtures keep working. A request that WAS prepared must
        resolve to a readable operation; anything else refuses rather than silently falling
        back to creating a duplicate.
        """
        # A lookup FAILURE must not be read as "never prepared". Swallowing the exception and
        # returning None would drop dispatch into the create path and fabricate a SECOND
        # domain operation for one intent -- the duplicate this whole path exists to prevent.
        # Only an unambiguous absence of the row means "not prepared".
        try:
            row = self.links.conn.execute(
                'SELECT domain_operation_id, authorized_runtime_s, state, command_id '
                '  FROM f03_preparation_intent WHERE request_id=?',
                (command.request_id,)).fetchone()
        except sqlite3.Error as exc:
            raise _refusal_before_effect(
                f'preparation lookup for request {command.request_id!r} failed ({exc}); '
                'refusing to fall back to creating a new operation') from exc
        if row is None:
            return None
        operation_id, recorded_runtime, state, linked_command = row
        # A preparation that never completed, or was abandoned, is not a licence to create a
        # replacement operation under the same request.
        if state not in ('prepared', 'linked'):
            raise _refusal_before_effect(
                f'preparation for request {command.request_id!r} is in state {state!r}, not a '
                'usable prepared state; refusing to create a replacement operation')
        if linked_command is not None and linked_command != command.command_id:
            raise _refusal_before_effect(
                f'preparation for request {command.request_id!r} is linked to command '
                f'{linked_command!r}, not {command.command_id!r}')
        if not operation_id:
            raise _refusal_before_effect(
                f'request {command.request_id!r} was prepared but never established a domain '
                'operation; refusing to create a second one under the same intent')
        record = self.pump.get(operation_id, now=_domain_now(now_utc))
        return {'operation_id': record['operation_id'], 'version': record.get('version'),
                'duplicate': False, 'status': record.get('status'),
                'authorized_runtime_s': record.get('authorized_runtime_s')}

    # ----------------------------------------------------------------------- #
    # F03-B: connected stop / cancel by EXPLICIT domain target
    # ----------------------------------------------------------------------- #

    def _send_stop(self, command, *, attempt_no: int, now_utc: str) -> None:
        """Send a durable ``pump_stop`` command as an accepted-service transition.

        The target is the EXACT domain operation recorded on the command at submission, with
        the version recorded there. No creation call is made, no operation is selected by
        status, and the stable stop event identity comes from the command itself so a replay
        resolves the same event rather than applying a second transition.
        """
        origin, target, target_version = validate_original_stop_link(command, self.links)

        event_id = correlation_event_id(command.command_id)
        self.calls.append({'command_id': command.command_id, 'event_id': event_id,
                           'attempt_no': attempt_no, 'intent': 'pump_stop'})
        link = DomainLink(command_id=command.command_id, operation_id=target,
                          resource_key=command.resource_key, event_id=event_id,
                          resolved=True, duplicate=False)
        self.links.record_intent(command_id=command.command_id,
                                 resource_key=command.resource_key,
                                 event_id=event_id, now_utc=now_utc)
        self.links.conn.commit()
        self.stop_correlated_operation(link=link, event_id=event_id, now_utc=now_utc,
                                       expected_version=int(target_version))
        self.links.record_resolution(command_id=command.command_id, operation_id=target,
                                     duplicate=False, now_utc=now_utc)
        self.links.conn.commit()

    def stop_correlated_operation(self, *, link, event_id: str, now_utc: str,
                                  expected_version: int | None = None) -> dict:
        """Stop the EXACT domain operation this command is correlated with.

        The earlier disposition was ``STOP_CONNECTED_UNSUPPORTED``, and that was correct at
        the time: the command carries F03's own ``op-*`` identity while the domain issues
        ``sim-f03-*``, so there was no way to name the target. The durable domain link now
        supplies it, which is the missing interface.

        The target is NEVER chosen by "whichever operation is active on this resource" -- that
        would stop an operation this command never addressed. It comes from the immutable
        durable link, and every precondition is checked before the service is called:

        * the link must be RESOLVED with a domain operation identity;
        * the operation must be readable from the service;
        * the version must match the caller's expectation when one is given;
        * the scope must be the operation's own scope.

        ``transition`` is the accepted service call. ``create_operation`` is never used here:
        creating a run is the opposite of stopping one.
        """
        from iot.f03_schema import require_live_owned_handle
        require_live_owned_handle(self.links.conn,
                                  consumer='ConnectedIrrigationAdapter.stop_correlated_operation')
        if link is None or not link.resolved or not link.operation_id:
            raise _refusal_before_effect(
                'no resolved domain operation is correlated with this command; a stop that '
                'does not name its target is not a stop')

        operation_id = link.operation_id
        record = self.pump.get(operation_id, now=_domain_now(now_utc))

        if record.get('resource_key') != link.resource_key:
            raise _refusal_before_effect(
                f'the correlated operation belongs to {record.get("resource_key")!r}, not to '
                f'{link.resource_key!r}; refusing to stop a foreign target')
        # Replay reconciliation comes BEFORE the version veto, and that ordering is the whole
        # point. Once a stop has been applied the operation's version moves, so a replay of the
        # SAME stop would look stale and be rejected -- reporting an error for a transition that
        # genuinely happened. The service's own durable events are the authority on whether this
        # event already occurred, so they are consulted first.
        #
        # This does NOT authorise a stale NEW transition: the committed event must match the
        # original target, this command and the stop type. Anything else falls through to the
        # version veto below.
        for event in record.get('events') or []:
            if event.get('event_id') == event_id:
                if event.get('event_type') != 'stop':
                    raise _refusal_before_effect(
                        f'event {event_id!r} is already recorded as '
                        f'{event.get("event_type")!r}, not a stop; refusing to reinterpret it')
                recorded_target = event.get('operation_id', operation_id)
                if recorded_target != operation_id:
                    raise _refusal_before_effect(
                        f'event {event_id!r} was recorded against {recorded_target!r}, not '
                        f'{operation_id!r}; refusing to attribute a foreign transition')
                # The stop already happened, at the version the replay named. Report the same
                # outcome without a second transition -- a duplicate resolution, not an effect.
                return {**record, 'duplicate': True, 'reconciled_event_id': event_id}

        if expected_version is not None and int(record.get('version') or 0) != int(expected_version):
            raise _refusal_before_effect(
                f'the correlated operation is at version {record.get("version")!r}, not the '
                f'expected {expected_version!r}; a stale target is not a stop')

        try:
            return self.pump.transition(
                operation_id, event_type='stop', event_id=event_id,
                expected_version=int(record['version']), now=_domain_now(now_utc),
                evidence=None, farm=self.farm, plot=self.plot,
                simulation=True, simulation_confirmed=True)
        except Exception as exc:  # noqa: BLE001
            if _is_known_refusal(exc):
                raise _domain_refusal(exc) from exc
            # An ambiguous post-call error must NOT become a safe retry: the transition may
            # have committed. Uncertainty is preserved rather than resolved by assumption.
            raise _domain_uncertain(exc) from exc

    def cancel_prepared_operation(self, *, link, event_id: str, now_utc: str) -> dict:
        """Cancel a PREPARED, never-dispatched operation via the accepted cancel transition.

        Used for F03-C residue: an operation created during preparation whose command was
        never sent. Only safe when the operation is still in a prepared state -- a possibly
        started operation is NOT cancellable by this path, because cancelling something that
        may be running would convert uncertainty into a false claim of disposal.
        """
        from iot.f03_schema import require_live_owned_handle
        require_live_owned_handle(self.links.conn,
                                  consumer='ConnectedIrrigationAdapter.cancel_prepared_operation')
        if link is None or not link.resolved or not link.operation_id:
            raise _refusal_before_effect(
                'no resolved domain operation is correlated with this residue')
        record = self.pump.get(link.operation_id, now=_domain_now(now_utc))
        status = record.get('status')
        if status not in ('command_created', 'command_acknowledged'):
            raise _refusal_before_effect(
                f'operation {link.operation_id!r} is in state {status!r}; only a prepared, '
                'unstarted operation may be cancelled, and a possibly-started one must keep '
                'its uncertainty')
        try:
            return self.pump.transition(
                link.operation_id, event_type='cancel', event_id=event_id,
                expected_version=int(record['version']), now=_domain_now(now_utc),
                farm=self.farm, plot=self.plot,
                simulation=True, simulation_confirmed=True)
        except Exception as exc:  # noqa: BLE001
            if _is_known_refusal(exc):
                raise _domain_refusal(exc) from exc
            raise _domain_uncertain(exc) from exc

    def operation_for(self, command_id: str) -> dict | None:
        """Read the domain's own record for this command's operation."""
        link = self.links.get(command_id)
        if link is None or not link.resolved or not link.operation_id:
            return None
        return self.pump.store and self._row(link.operation_id)

    def _row(self, operation_id: str):
        with self.pump.store._connect() as conn:
            return self.pump._dict(self.pump._row(conn, operation_id))

    def resolve_by_event_id(self, command_id: str):
        """Ask the DOMAIN whether this command already has an operation.

        This is the resolution path for an uncertain dispatch. It reads the domain's own
        durable record rather than guessing, and it is keyed on the deterministic
        ``event_id`` -- the one value that survives a restart precisely so that this
        question can be asked afterwards.

        Returns the operation dict, or ``None`` when the domain holds nothing for this
        command. ``None`` is the only basis on which "not executed" may be concluded.
        """
        event_id = correlation_event_id(command_id)
        resource = self.pump_resource_key()
        for record in self.pump.list_operations(resource):
            if record.get('created_by_event_id') == event_id:
                return record
        return None

    def pump_resource_key(self) -> str:
        from iot.f03_contracts import command_resource_key
        return command_resource_key(resource_type='pump', farm=self.farm, plot=self.plot)


@dataclass
class ConnectedWindowAdapter:
    """Drives the accepted ventilation service for ONE window lane.

    Window A and Window B are separate resources with separate operations. The adapter
    holds exactly one lane, so a single instance cannot attribute a Window A result to
    Window B -- the separation is structural rather than a checked invariant.

    The unknown-position refusal is the domain's: ``VentSimulation.create_operation``
    refuses when the persisted ``reported_state`` is not a known position, and that check
    happens inside its own transaction against its own durable state. This class does not
    reproduce it.
    """

    vent: object
    links: DomainLinkStore
    farm: str
    plot: str
    window: str                       # 'a' or 'b'
    inputs: object                    # dict, or a callable taking the domain datetime
    crop: str = 'tomato'
    stage: str = 'vegetative'
    environment: str = 'greenhouse'
    calls: list = field(default_factory=list)

    def __post_init__(self):
        if self.window not in ('a', 'b'):
            raise ConnectedDomainError(
                f'window must be "a" or "b"; {self.window!r} would authorize no window')

    @property
    def resource_key(self) -> str:
        return f'{WINDOW_PREFIX}{_compact([self.farm, self.plot, self.window])}'

    def _inputs_at(self, when) -> dict:
        """Vent evidence, built at send time when a callable was given.

        The controller freshness-checks every reading against its reference instant, so
        evidence captured at construction is stale by the time a command is sent --
        and stale evidence is exactly what produces a ``blocked`` verdict.
        """
        if callable(self.inputs):
            return self.inputs(when)
        return self.inputs

    def send(self, *, command, attempt_no: int, now_utc: str) -> None:
        # C02: this adapter holds one lane, and the durable command must be for exactly
        # that lane. The comparison is against resource_key rather than the window letter
        # because resource_key is the identity the ledger constrained at submit time; the
        # window letter here is a claim about the instance.
        _check_command_resource(
            command, expected_type='window', expected_key=self.resource_key,
            farm=self.farm, plot=self.plot)
        if command.intent != 'window_state':
            raise _refusal_before_effect(
                f'intent {command.intent!r} is not a window intent')

        # D03. The durable command states the desired state; the adapter's inputs are
        # evidence about the world, not a second opinion about the intent. Taking
        # ``desired_state`` from the inputs meant a command recorded as ``open`` could be
        # performed as ``closed`` -- the resource matched and the intent did not, and only
        # the resource was compared.
        recorded = (command.parameters or {}).get('desired_state')
        if recorded is None:
            raise _refusal_before_effect(
                'the command does not record a desired_state; the adapter will not choose '
                'one on its behalf')
        event_id = correlation_event_id(command.command_id)
        self.calls.append({'command_id': command.command_id, 'event_id': event_id,
                           'window': self.window, 'attempt_no': attempt_no})
        self.links.record_intent(command_id=command.command_id,
                                 resource_key=command.resource_key,
                                 event_id=event_id, now_utc=now_utc)
        try:
            fields = self._inputs_at(_domain_now(now_utc))
            # The command decides; the inputs may only disagree, and disagreement is a
            # refusal rather than something to reconcile in the adapter's favour.
            supplied = fields.get('desired_state')
            if supplied is not None and str(supplied) != str(recorded):
                raise _refusal_before_effect(
                    f'adapter inputs desire {supplied!r} but the command records '
                    f'{recorded!r}; the command decides the intent')
            result = self.vent.create_operation(
                event_id=event_id, farm=self.farm, plot=self.plot,
                crop=self.crop, stage=self.stage, environment=self.environment,
                weather_safety=fields['weather_safety'],
                air_t=fields['air_t'], air_rh=fields['air_rh'],
                outside_t=fields.get('outside_t'),
                outside_rh=fields.get('outside_rh'),
                desired_state=recorded,
                window=self.window,
                now=_domain_now(now_utc), simulation=True, simulation_confirmed=True)
        except Exception as exc:
            if _is_known_refusal(exc):
                raise _domain_refusal(exc) from exc
            raise _domain_uncertain(exc) from exc
        self.links.record_resolution(
            command_id=command.command_id,
            operation_id=result['operation_id'],
            duplicate=bool(result.get('duplicate')),
            now_utc=now_utc)


def _compact(parts) -> str:
    """The accepted compact resource-key encoding (matches F01's canonical check)."""
    import json
    return json.dumps(parts, ensure_ascii=False, separators=(',', ':'))


def _is_known_refusal(exc: Exception) -> bool:
    """Whether the domain's own validation refused, i.e. nothing durable happened.

    The accepted services raise ``PumpSimulationError`` / ``VentSimulationError`` from
    argument validation and from their pre-transaction gates. Those establish
    non-execution. A different exception type -- an encoding error, a driver error, a
    transport-ish failure -- proves nothing about whether a commit happened, so it must
    not be classified as a refusal.
    """
    from services.pump_simulation import PumpSimulationError
    from services.vent_simulation import VentSimulationError
    return isinstance(exc, (PumpSimulationError, VentSimulationError))


def _domain_uncertain(exc: Exception):
    """An exception that does not establish non-execution.

    ``DispatchFailure`` would be recorded as TRANSPORT_REFUSED, which is in
    ``SAFE_RETRY_REASONS`` -- so wrapping an unknown exception that way asserts "the
    domain definitely did not run", which is exactly what an unknown exception fails to
    establish. This subclass carries its own durable code so retry eligibility is decided
    from the uncertainty rather than from the transport classification.
    """
    from iot.f03_outbox import DispatchFailure
    failure = DispatchFailure(f'domain outcome unknown: {exc}')
    failure.reason_code = 'DOMAIN_OUTCOME_UNKNOWN'
    return failure


def _domain_refusal(exc: Exception):
    """Wrap a domain refusal so F03 records it as a refusal rather than a send."""
    from iot.f03_outbox import DispatchFailure
    return DispatchFailure(f'domain refused: {exc}')
