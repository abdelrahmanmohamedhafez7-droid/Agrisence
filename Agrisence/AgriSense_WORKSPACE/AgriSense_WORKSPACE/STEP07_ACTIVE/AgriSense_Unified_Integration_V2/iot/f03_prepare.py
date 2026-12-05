"""F03-A: domain-authoritative preparation BEFORE an executable wire command exists.

The defect this closes
----------------------
The previous flow submitted a command carrying a caller-chosen ``authorized_runtime_s`` and
only afterwards asked the domain what it would actually authorise. If the two disagreed, the
command had already been issued and the disagreement could only be discovered as a refusal
*after* a domain operation record existed. The fixtures then worked around this by
pre-computing the expected runtime -- which made the correspondence check partly circular,
because the test supplied the very number the check compared against.

The corrected order
-------------------
1. Derive the stable correlation ``event_id`` from the STABLE REQUEST identity.
2. Persist the preparation intent in F03's own ledger and COMMIT -- before any domain effect.
3. Call the accepted ``PumpSimulation.create_operation``.
4. Read the operation's own persisted ``authorized_runtime_s`` back out of the service.
5. Only now submit the F03 command, carrying THAT value.

The runtime on the wire is therefore the domain's own persisted authority. Nothing in the
caller chooses it. This module adds no decision engine, no Rule 4 copy and no fabricated
database rows: it calls the protected service and reads back what the service stored.

What preparation is not
-----------------------
A created operation is a ``command_created`` reservation. It is NOT sent, acknowledged,
running or confirmed delivery. Only the connected dispatch path may advance it, and only when
every authority, correlation, wire-binding and clock predicate passes.

No cross-database atomicity is claimed. F03's ledger and the domain store are separate
databases. A crash may leave an intent recorded with no operation, or an operation present
with the link unresolved. Both are defined, recoverable states and neither is reported as
success.
"""

from __future__ import annotations

import sqlite3

from iot import f03_domain as domain
from iot.f03_contracts import F03ContractError


class PreparationRefused(F03ContractError):
    """Preparation could not establish a safe, correlated, domain-authorised operation."""


def preparation_event_id(request_id: str) -> str:
    """The domain ``event_id`` for a stable request identity.

    Derived from the request alone -- not the clock, not the attempt -- so that a restart
    reproduces the same value and the accepted service's idempotent replay resolves the SAME
    operation instead of creating a second one.
    """
    if not request_id or not isinstance(request_id, str):
        raise PreparationRefused('a stable request identity is required for preparation')
    return domain.correlation_event_id('prepare:' + request_id)


def _load_intent(conn: sqlite3.Connection, request_id: str):
    return conn.execute(
        'SELECT request_id, environment, resource_key, event_id, domain_operation_id, '
        '       domain_operation_version, authorized_runtime_s, authorization_json, state, '
        '       created_at_utc, command_id, expires_at_utc, abandoned_at_utc '
        '  FROM f03_preparation_intent WHERE request_id=?', (request_id,)).fetchone()


def prepare_pump_request(*, conn: sqlite3.Connection, request_id: str, pump, farm: str,
                         plot: str, crop: str, stage: str, environment: str,
                         decision_inputs, now_utc: str, expires_at_utc: str | None = None) -> dict:
    """Create-or-resolve the domain operation for a stable request, return its authority.

    Safe to call twice for the same ``request_id``: the intent row prevents duplicate
    preparation, and the accepted service's idempotent replay resolves the same operation if
    the first attempt died between creation and linking.
    """
    from iot.f03_contracts import command_resource_key
    from iot.f03_schema import require_live_owned_handle
    require_live_owned_handle(conn, consumer='prepare_pump_request')
    event_id = preparation_event_id(request_id)
    resource_key = command_resource_key(resource_type='pump', farm=farm, plot=plot)

    prior = _load_intent(conn, request_id)
    if prior is not None:
        recorded_resource, recorded_event = prior[2], prior[3]
        if recorded_resource != resource_key or recorded_event != event_id:
            raise PreparationRefused(
                'this request identity was already prepared against a different resource; '
                'a preparation intent is not transferable between resources')
        if prior[4] and prior[6] is not None:
            # Already prepared. Read the authority again from the service rather than
            # trusting the copy in F03's ledger: the domain remains the authority of record.
            return _authority_from_service(
                pump, prior[4], now_utc=now_utc, request_id=request_id, event_id=event_id,
                resource_key=resource_key, environment=environment, resolved_prior=True,
                recorded_runtime=float(prior[6]))

    # Step 2: durable intent, committed BEFORE the domain call. A crash between this commit
    # and the service call leaves a visible ``preparing`` row rather than an invisible effect.
    if prior is None:
        conn.execute(
            'INSERT INTO f03_preparation_intent '
            '(request_id, environment, resource_key, event_id, state, created_at_utc, '
            ' updated_at_utc, expires_at_utc) VALUES (?,?,?,?,\'preparing\',?,?,?)',
            (request_id, environment, resource_key, event_id, now_utc, now_utc,
             expires_at_utc))
        conn.commit()

    # Step 3: the accepted service creates the record.
    try:
        created = pump.create_operation(
            event_id=event_id, farm=farm, plot=plot, crop=crop, stage=stage,
            environment=environment, irrigation=decision_inputs,
            simulation=True, simulation_confirmed=True, now=domain._domain_now(now_utc))
    except Exception as exc:  # noqa: BLE001 - classified by the caller
        raise PreparationRefused(
            f'the domain refused to prepare an operation: {exc}') from exc

    operation_id = created.get('operation_id')
    if not operation_id:
        raise PreparationRefused('the domain returned no operation identity')

    # Step 4: the authority of record is what the SERVICE persisted, re-read.
    authority = _authority_from_service(
        pump, operation_id, now_utc=now_utc, request_id=request_id, event_id=event_id,
        resource_key=resource_key, environment=environment, resolved_prior=False,
        recorded_runtime=None)

    import json as _json
    conn.execute(
        'UPDATE f03_preparation_intent SET domain_operation_id=?, domain_operation_version=?,'
        '       authorized_runtime_s=?, authorization_json=?, state=\'prepared\', '
        '       updated_at_utc=? WHERE request_id=?',
        (operation_id, authority['operation_version'], authority['authorized_runtime_s'],
         _json.dumps(authority['authorization'], default=str, sort_keys=True),
         now_utc, request_id))
    conn.commit()
    return authority


def mark_prepared_command_linked(conn: sqlite3.Connection, *, request_id: str,
                                 command_id: str, now_utc: str) -> None:
    """Record that the prepared authority has been submitted as a durable command."""
    row = _load_intent(conn, request_id)
    if row is None:
        raise PreparationRefused(
            f'no preparation intent for request {request_id!r}; a command must not be issued '
            'from an unprepared or unknown request')
    if not row[4] or row[6] is None:
        raise PreparationRefused(
            f'preparation for request {request_id!r} did not complete; refusing to link a '
            'command to an authority that was never established')
    # The command identity is part of the LINK, not a label on it. The earlier version ignored
    # ``command_id`` entirely, so the row could claim a link without recording WHICH command
    # consumed the authority -- and a different command could then present the same request.
    existing = conn.execute(
        'SELECT command_id FROM f03_preparation_intent WHERE request_id=?',
        (request_id,)).fetchone()[0]
    if existing is not None and existing != command_id:
        raise PreparationRefused(
            f'request {request_id!r} is already linked to command {existing!r}; a preparation '
            f'authorises exactly one command, not {command_id!r}')
    cursor = conn.execute(
        'UPDATE f03_preparation_intent SET state=\'linked\', command_id=?, updated_at_utc=? '
        'WHERE request_id=? AND (command_id IS NULL OR command_id=?)',
        (command_id, now_utc, request_id, command_id))
    if cursor.rowcount != 1:
        conn.rollback()
        raise PreparationRefused(
            f'request {request_id!r} could not be linked to {command_id!r}; refusing to '
            'record a link that does not describe what happened')
    conn.commit()


def _authority_from_service(pump, operation_id: str, *, now_utc: str, request_id: str,
                            event_id: str, resource_key: str, environment: str,
                            resolved_prior: bool, recorded_runtime: float | None) -> dict:
    """Read the operation's persisted authority. Refuse if absent, malformed or inconsistent."""
    record = pump.get(operation_id, now=domain._domain_now(now_utc))
    if record is None:
        raise PreparationRefused(f'domain operation {operation_id!r} could not be read back')
    if record.get('operation_id') != operation_id:
        raise PreparationRefused(
            'the domain returned a different operation than the one requested')
    runtime = record.get('authorized_runtime_s')
    if runtime is None:
        # Missing authority must REFUSE. Skipping the comparison and recording SENT is the
        # defect: "no value to compare with" is not "everything agreed".
        raise PreparationRefused(
            f'domain operation {operation_id!r} carries no authorized_runtime_s; there is no '
            'authority to put on the wire')
    if isinstance(runtime, bool) or not isinstance(runtime, (int, float)) or runtime <= 0:
        raise PreparationRefused(
            f'domain operation {operation_id!r} authorized_runtime_s is not a positive number '
            f'({runtime!r}); refusing to issue an unauthorised runtime')
    # Verify the RECORD's own scope, not the caller's request echoed back. A preparation
    # dictionary built from the caller's arguments would "confirm" scope without the service
    # ever having agreed to it.
    expected_resource = record.get('resource_key')
    if expected_resource != resource_key:
        raise PreparationRefused(
            f'domain operation {operation_id!r} belongs to resource {expected_resource!r}, not '
            f'the requested {resource_key!r}; refusing a foreign operation')
    if record.get('environment') != environment:
        raise PreparationRefused(
            f'domain operation {operation_id!r} belongs to environment '
            f'{record.get("environment")!r}, not {environment!r}')
    if recorded_runtime is not None and float(runtime) != float(recorded_runtime):
        raise PreparationRefused(
            f'the domain authority for {operation_id!r} changed from {recorded_runtime!r} to '
            f'{runtime!r} since preparation; an operation authority is fixed at creation, so '
            'this is inconsistent and must be reviewed rather than dispatched')
    return {
        'request_id': request_id,
        'event_id': event_id,
        'operation_id': operation_id,
        'operation_version': record.get('version'),
        'authorized_runtime_s': float(runtime),
        'status': record.get('status'),
        'resource_key': resource_key,
        'resolved_prior': resolved_prior,
        'authorization': record.get('authorization'),
    }


def record_abandonment(*, conn: sqlite3.Connection, request_id: str, reason: str,
                       now_utc: str) -> None:
    """Record an explicit, durable decision that a preparation was abandoned.

    This is the authorisation for cancelling a never-dispatched residue. Without it -- or an
    assigned expiry that has actually passed -- absence of a command is NOT abandonment, and
    the residue keeps its uncertainty.
    """
    from iot.f03_contracts import require_utc_instant
    require_utc_instant(now_utc, name='now_utc')
    if not isinstance(reason, str) or not reason.strip():
        raise PreparationRefused('an abandonment must state its reason')
    row = _load_intent(conn, request_id)
    if row is None:
        raise PreparationRefused(f'no preparation intent for request {request_id!r}')
    conn.execute(
        "UPDATE f03_preparation_intent SET abandoned_at_utc=?, updated_at_utc=? "
        "WHERE request_id=?", (now_utc, now_utc, request_id))
    conn.commit()


def reconcile_abandoned_preparation(*, conn: sqlite3.Connection, request_id: str, pump,
                                    links, farm: str, plot: str, now_utc: str) -> dict:
    """Bounded reconciliation of a PREPARED, never-dispatched residue.

    R2 is deliberately narrow. A residue is eligible ONLY when every one of these is proven
    from durable state rather than assumed:

    1. the intent is ``prepared`` -- a ``linked`` intent had a command and is not "never
       dispatched";
    2. no durable command exists that consumed this request (F03's own ledger check);
    3. the domain operation is still in a prepared, unstarted state.

    Anything else returns ``reconciled: False`` with the reason, and NOTHING is changed. There
    is no timer, no reaper and no deletion: an unproven residue keeps its uncertainty, which is
    the correct final disposition for R5.

    R1 accounting is untouched: the accepted service moves the reservation into
    ``uncertain_ml`` on cancel, and this function does not adjust any volume.
    """
    row = _load_intent(conn, request_id)
    if row is None:
        return {'reconciled': False, 'reason': 'no_such_preparation'}
    operation_id, state = row[4], row[8]
    if state == 'cancelled':
        return {'reconciled': False, 'reason': 'already_cancelled'}
    if state == 'linked':
        # A command consumed this authority. Whether it was dispatched is a different question
        # and is NOT answerable by "never dispatched", so refuse.
        return {'reconciled': False, 'reason': 'already_linked'}
    if state != 'prepared':
        return {'reconciled': False, 'reason': 'not_prepared_state'}
    if not operation_id:
        return {'reconciled': False, 'reason': 'no_domain_operation'}

    # (2) No durable command may reference this request. This is the positive non-dispatch
    # proof; a command present means the authority was consumed.
    consumed = conn.execute(
        'SELECT COUNT(*) FROM f03_command_ledger WHERE request_id=?', (request_id,)).fetchone()[0]
    if consumed:
        return {'reconciled': False, 'reason': 'not_never_dispatched'}

    # (2b) P3. THERE MUST BE POSITIVE AUTHORISATION TO ABANDON. Absence of a command is not
    # abandonment by itself: an operator may still be about to dispatch it. Either an explicit
    # abandonment decision is recorded, or the preparation's OWN assigned expiry has passed.
    # No new threshold is introduced here -- the expiry used is the one assigned and stored
    # when the preparation was created.
    from iot.f03_contracts import compare_instants
    expires_at = row[11] if len(row) > 11 else None
    abandoned_at = row[12] if len(row) > 12 else None
    expired = (expires_at is not None and
               compare_instants(now_utc, expires_at) >= 0)
    if abandoned_at is None and not expired:
        return {'reconciled': False, 'reason': 'no_abandonment_or_expiry',
                'detail': 'a fresh, unexpired preparation is not residue; absence of a command '
                          'does not authorise cancelling it'}

    # (3) The domain must still be in a prepared, unstarted state. ``cancel`` is only legal
    # from command_created / command_acknowledged, and a started operation keeps uncertainty.
    record = pump.get(operation_id, now=domain._domain_now(now_utc))
    if record.get('status') not in ('command_created', 'command_acknowledged'):
        return {'reconciled': False, 'reason': 'not_prepared_state'}
    if record.get('simulated_started_at') is not None:
        return {'reconciled': False, 'reason': 'possibly_started'}

    # Idempotent event identity: derived from the request, so a repeated reconciliation asks
    # the service about the SAME event rather than proposing a new transition.
    event_id = 'reconcile:' + preparation_event_id(request_id)
    adapter_link = domain.DomainLink(
        command_id='prepare-reconcile:' + request_id, operation_id=operation_id,
        resource_key=row[2], event_id=event_id, resolved=True, duplicate=False)
    from iot.f03_domain import ConnectedIrrigationAdapter
    canceller = ConnectedIrrigationAdapter(
        pump=pump, links=links, decision_inputs={}, farm=farm, plot=plot)
    canceller.cancel_prepared_operation(link=adapter_link, event_id=event_id, now_utc=now_utc)

    conn.execute(
        "UPDATE f03_preparation_intent SET state='cancelled', updated_at_utc=? "
        "WHERE request_id=? AND state='prepared'", (now_utc, request_id))
    conn.commit()
    return {'reconciled': True, 'reason': 'cancelled_never_dispatched',
            'operation_id': operation_id, 'event_id': event_id}
