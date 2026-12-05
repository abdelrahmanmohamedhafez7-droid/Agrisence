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
        '       domain_operation_version, authorized_runtime_s, authorization_json, state '
        '  FROM f03_preparation_intent WHERE request_id=?', (request_id,)).fetchone()


def prepare_pump_request(*, conn: sqlite3.Connection, request_id: str, pump, farm: str,
                         plot: str, crop: str, stage: str, environment: str,
                         decision_inputs, now_utc: str) -> dict:
    """Create-or-resolve the domain operation for a stable request, return its authority.

    Safe to call twice for the same ``request_id``: the intent row prevents duplicate
    preparation, and the accepted service's idempotent replay resolves the same operation if
    the first attempt died between creation and linking.
    """
    from iot.f03_contracts import command_resource_key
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
                resource_key=resource_key, resolved_prior=True,
                recorded_runtime=float(prior[6]))

    # Step 2: durable intent, committed BEFORE the domain call. A crash between this commit
    # and the service call leaves a visible ``preparing`` row rather than an invisible effect.
    if prior is None:
        conn.execute(
            'INSERT INTO f03_preparation_intent '
            '(request_id, environment, resource_key, event_id, state, created_at_utc, '
            ' updated_at_utc) VALUES (?,?,?,?,\'preparing\',?,?)',
            (request_id, environment, resource_key, event_id, now_utc, now_utc))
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
        resource_key=resource_key, resolved_prior=False, recorded_runtime=None)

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
    conn.execute(
        'UPDATE f03_preparation_intent SET state=\'linked\', updated_at_utc=? '
        'WHERE request_id=?', (now_utc, request_id))
    conn.commit()


def _authority_from_service(pump, operation_id: str, *, now_utc: str, request_id: str,
                            event_id: str, resource_key: str, resolved_prior: bool,
                            recorded_runtime: float | None) -> dict:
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
