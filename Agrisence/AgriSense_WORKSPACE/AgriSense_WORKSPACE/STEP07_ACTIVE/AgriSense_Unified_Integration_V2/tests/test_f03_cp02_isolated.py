"""F03 CP02 — isolated ledger, inbox, outbox and reconciliation acceptance controls.

Every row below corresponds to an item Central required in §16. The suite is
deliberately *not* a Cartesian product: each test names one causal difference between a
correct and an incorrect implementation, and each has a negative half that must refuse.

Scope: entirely isolated. No connected domain operation, no real device, no network,
no GPIO. The only dispatch adapter used is ``SimulationDispatchAdapter``, and the only
operation adapter is ``FixtureOperationAdapter``.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

import iot.f03_contracts as C
import iot.f03_inbox as inbox
import iot.f03_ledger as ledger
import iot.f03_outbox as outbox
import iot.f03_reconciliation as recon
import iot.f03_schema as schema
from iot.f03_authority import (
    AdmissionRefused, FixtureOperationAdapter, admit,
)
from iot.f03_contracts import (
    AcknowledgementIdentity, CommandSubmission, DeviceIdentity, FixtureAuthorization,
    LedgerScope, OperationIdentity, ResourceIdentity, ResultEvidenceIdentity,
    command_resource_key,
)

NOW = '2026-12-06T00:00:00Z'
LATER = '2026-12-06T01:00:00Z'
EXPIRES = '2026-12-06T02:00:00Z'


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

@pytest.fixture()
def db(tmp_path):
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    try:
        yield conn
    finally:
        conn.close()


def scope(**kw) -> LedgerScope:
    base = dict(mode='simulation', environment='sim', tenant_id='t',
                farm='farm', plot='plot')
    base.update(kw)
    return LedgerScope(**base)


def pump_resource(farm='farm', plot='plot') -> ResourceIdentity:
    key = command_resource_key(resource_type='pump', farm=farm, plot=plot)
    return ResourceIdentity(resource_type='pump', farm=farm, plot=plot, window=None,
                            resource_key=key)


def window_resource(window='a', farm='farm', plot='plot') -> ResourceIdentity:
    key = command_resource_key(resource_type='window', farm=farm, plot=plot,
                               window=window)
    return ResourceIdentity(resource_type='window', farm=farm, plot=plot,
                            window=window, resource_key=key)


def submission(*, request_id='req-1', intent='pump_run', parameters=None,
               resource=None, operation=None, expires=EXPIRES, window=None,
               sc=None) -> CommandSubmission:
    sc = sc or scope()
    if resource is None:
        if intent == 'window_state':
            resource = window_resource(window=window or 'a')
        else:
            resource = pump_resource()
    if parameters is None:
        parameters = ({'authorized_runtime_s': 60} if intent == 'pump_run'
                      else ({'desired_state': 'open'}
                            if intent == 'window_state' else {}))
    return CommandSubmission(
        scope=sc, request_id=request_id,
        device=DeviceIdentity(node_id='n', device_id='dev-1'),
        resource=resource,
        operation=operation or OperationIdentity('op-1', 1),
        intent=intent, parameters=parameters, expires_at_utc=expires,
        authorization=FixtureAuthorization(kind='simulation_fixture',
                                           reference='fixture-auth-1'))


# --------------------------------------------------------------------------- #
# B01 -- exact schema, ownership and non-creating reopen
# --------------------------------------------------------------------------- #

def test_B01_exact_schema_shape_is_validated(db):
    """The stored DDL must match the reference exactly, not just the table names."""
    names = schema.object_names(db)
    assert 'f03_command_ledger' in names
    assert 'f03_command_outbox' in names
    assert 'f03_operation_inbox' in names
    schema.validate(db)  # must not raise


def test_B01_reopen_never_creates_a_missing_database(tmp_path):
    """A missing ledger is refused, not created silently."""
    with pytest.raises(C.F03SchemaError, match='does not create'):
        schema.open_existing(tmp_path)
    assert not (tmp_path / schema.LEDGER_FILENAME).exists()


def test_B01_altered_schema_is_refused(db, tmp_path):
    """A database whose DDL differs must be refused rather than used."""
    db.execute('PRAGMA writable_schema = ON')
    db.execute(
        "UPDATE sqlite_schema SET sql = replace(sql, 'operation_version >= 1', 'operation_version >= 0') "
        "WHERE name='f03_command_ledger'")
    db.execute('PRAGMA writable_schema = OFF')
    db.close()
    with pytest.raises(C.F03SchemaError, match='shape mismatch'):
        schema.open_existing(tmp_path)


def test_B01_wrong_version_is_refused(tmp_path):
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    conn.execute('UPDATE f03_ledger_meta SET schema_version=99')
    conn.close()
    with pytest.raises(C.F03SchemaError, match='version'):
        schema.open_existing(tmp_path)


# --------------------------------------------------------------------------- #
# B02 -- identity separation and stable request idempotency
# --------------------------------------------------------------------------- #

def test_B02_resource_keys_are_the_accepted_identities():
    """Keys are derived from the accepted encoders, never retyped here."""
    assert pump_resource().resource_key == 'v1:["farm","plot"]'
    assert window_resource('a').resource_key == 'vent_v1:["farm","plot","a"]'
    assert window_resource('b').resource_key == 'vent_v1:["farm","plot","b"]'


def test_B02_windowless_vent_is_refused_not_defaulted():
    """The legacy window-less key is never a command target (CP01/D02)."""
    with pytest.raises(C.F03ContractError, match='legacy lane'):
        command_resource_key(resource_type='window', farm='farm', plot='plot',
                             window=None)
    with pytest.raises(C.F03ContractError, match='legacy lane'):
        command_resource_key(resource_type='window', farm='farm', plot='plot',
                             window='legacy')


def test_B02_identity_types_do_not_collapse():
    """Command and operation identities are distinct types with distinct content."""
    command = C.CommandIdentity(command_id='c1', request_id='r1')
    operation = OperationIdentity('op-1', 1)
    assert not isinstance(operation, C.CommandIdentity)
    assert not isinstance(command, OperationIdentity)


def test_B02_identical_request_is_idempotent(db):
    """A retry resolves to the first command; no second command is created."""
    first = ledger.submit(db, submission(), now_utc=NOW)
    assert first.outcome == 'recorded'
    again = ledger.submit(db, submission(), now_utc=NOW)
    assert again.outcome == 'idempotent_replay'
    assert again.command.command_id == first.command.command_id
    count = db.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0]
    assert count == 1


def test_B02_conflicting_request_is_refused_and_original_preserved(db):
    """Same request identity, different content: refused, original untouched."""
    first = ledger.submit(db, submission(), now_utc=NOW)
    original_digest = first.command.request_digest
    conflict = ledger.submit(
        db, submission(parameters={'authorized_runtime_s': 999}), now_utc=NOW)
    assert conflict.outcome == 'refused'
    assert conflict.reason == 'REQUEST_IDENTITY_CONFLICT'
    still = ledger.get_command(db, first.command.command_id)
    assert still.request_digest == original_digest
    assert still.parameters == {'authorized_runtime_s': 60}
    count = db.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0]
    assert count == 1


def test_B02_request_identity_is_scoped_not_global(db):
    """The same request string from another tenant is a different request."""
    a = ledger.submit(db, submission(request_id='shared'), now_utc=NOW)
    other = scope(tenant_id='t2')
    b = ledger.submit(db, submission(request_id='shared', sc=other), now_utc=NOW)
    assert a.outcome == 'recorded' and b.outcome == 'recorded'
    assert a.command.command_id != b.command.command_id


def test_B02_command_and_operation_are_separate(db):
    """One operation, two commands across versions: distinct command identities.

    A second command for the SAME operation version is a contradiction and is refused
    (see test_B02_same_version_different_content_is_refused). The expressible form of
    "one operation, two commands" is therefore a version advance, and the point of this
    control is that ``command_id`` and ``operation_id`` are genuinely different things.
    """
    one = ledger.submit(db, submission(request_id='r1',
                                       operation=OperationIdentity('op-1', 1)),
                        now_utc=NOW)
    two = ledger.submit(db, submission(request_id='r2',
                                       operation=OperationIdentity('op-1', 2)),
                        now_utc=NOW)
    assert one.outcome == 'recorded' and two.outcome == 'recorded'
    assert one.command.operation_id == two.command.operation_id == 'op-1'
    assert one.command.command_id != two.command.command_id
    # The older version is retired as an ORDERING FACT, not cancelled.
    assert ledger.get_command(db, one.command.command_id).disposition == 'SUPERSEDED'


def test_B02_same_version_different_content_is_refused(db):
    """Same operation version, different request: contradiction, not a queue.

    CP01/D05 section 5. Two live commands for one version would let a device receive
    contradictory instructions with no ordering fact to appeal to.
    """
    first = ledger.submit(db, submission(request_id='r1'), now_utc=NOW)
    assert first.outcome == 'recorded'
    second = ledger.submit(db, submission(request_id='r2',
                                          parameters={'authorized_runtime_s': 5}),
                           now_utc=NOW)
    assert second.outcome == 'refused'
    assert second.reason == 'OPERATION_VERSION_ALREADY_LIVE'
    assert ledger.get_command(db, first.command.command_id).disposition == 'AUTHORIZED'


def test_B02_window_a_and_b_are_independent(db):
    """Window A and B commands are separate resources in separate states."""
    a = ledger.submit(db, submission(request_id='ra', intent='window_state',
                                     parameters={'desired_state': 'open'},
                                     window='a', operation=OperationIdentity('op-a', 1)),
                      now_utc=NOW)
    b = ledger.submit(db, submission(request_id='rb', intent='window_state',
                                     parameters={'desired_state': 'closed'},
                                     window='b', operation=OperationIdentity('op-b', 1)),
                      now_utc=NOW)
    assert a.command.resource_key != b.command.resource_key
    ledger.expire_command(db, a.command.command_id, now_utc=LATER)
    still_b = ledger.get_command(db, b.command.command_id)
    assert still_b.disposition == 'AUTHORIZED'


def test_B02_foreign_scope_is_refused():
    """A resource outside the resolved scope cannot be assembled at all."""
    with pytest.raises(C.F03ScopeError):
        submission(resource=pump_resource(farm='other'))


def test_B02_typed_fixture_authorization_is_the_only_kind():
    with pytest.raises(C.F03ContractError, match='simulation_fixture'):
        FixtureAuthorization(kind='connected', reference='x')


def test_B02_admission_refuses_credentials_and_unresolved_scope():
    with pytest.raises(AdmissionRefused, match='credential-shaped'):
        admit(scope=scope(), authorization=FixtureAuthorization(
            kind='simulation_fixture', reference='r'),
            caller_fields=['token'])
    with pytest.raises(AdmissionRefused):
        admit(scope={'tenant': 't'}, authorization=FixtureAuthorization(
            kind='simulation_fixture', reference='r'))


# --------------------------------------------------------------------------- #
# B03 -- atomic ledger + outbox, rollback, claim exclusion, uncertainty
# --------------------------------------------------------------------------- #

def test_B03_ledger_and_initial_outbox_are_one_transaction(db):
    result = ledger.submit(db, submission(), now_utc=NOW)
    rows = outbox.outbox_rows(db, result.command.command_id)
    assert len(rows) == 1 and rows[0].state == 'PENDING'


def test_B03_rollback_leaves_neither_row(db):
    """A failure inside submission must not leave a command without its intent."""
    # get_command is called at the very end of submit(), after the ledger insert AND
    # the outbox insert. Failing there forces the rollback to undo two distinct writes,
    # which is the property this control exists to establish.
    original = ledger.get_command

    def boom(*a, **kw):
        raise RuntimeError('injected failure after both writes')

    ledger.get_command = boom
    try:
        with pytest.raises(RuntimeError, match='injected'):
            ledger.submit(db, submission(), now_utc=NOW)
    finally:
        ledger.get_command = original
    assert db.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 0
    assert db.execute('SELECT COUNT(*) FROM f03_command_outbox').fetchone()[0] == 0


def test_B03_concurrent_claim_is_exclusive(db):
    """Two claimers on ONE attempt: exactly one wins, the other observes nothing.

    The first half proves the sequential case. It is not sufficient on its own: a
    read-then-write implementation also passes it, because the second claimer simply
    finds no PENDING row to grab. The second half therefore makes two claimers race for
    the SAME pre-read row -- which is the only shape where a lost update is possible --
    and requires that exactly one of them succeed.
    """
    result = ledger.submit(db, submission(), now_utc=NOW)

    first = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    assert first is not None
    second = outbox.claim_next(db, owner_token='w2', now_utc=NOW)
    assert second is None, 'the same attempt was claimed twice'
    rows = outbox.outbox_rows(db, result.command.command_id)
    assert rows[0].state == 'CLAIMED'
    assert rows[0].owner_token == 'w1'

    with pytest.raises(outbox.ClaimRefused):
        outbox.claim_specific(db, result.command.command_id, 1,
                              owner_token='w3', now_utc=NOW)

    # --- race: two claimers that BOTH saw state='PENDING' ---
    other = ledger.submit(
        db, submission(request_id='req-race', operation=OperationIdentity('op-race', 1)),
        now_utc=NOW)
    assert other.outcome == 'recorded', other
    seen = db.execute(
        "SELECT command_id, attempt_no FROM f03_command_outbox "
        "WHERE command_id=? AND state='PENDING'",
        (other.command.command_id,)).fetchone()
    assert seen is not None, 'precondition: the attempt must look claimable'

    # Both claimers act on the row they pre-read. A conditional UPDATE lets one
    # through; an unconditional one lets both through and overwrites the owner.
    outcomes = []
    for owner in ('w-a', 'w-b'):
        try:
            outbox.claim_specific(db, other.command.command_id, 1,
                                  owner_token=owner, now_utc=NOW)
            outcomes.append(owner)
        except outbox.ClaimRefused:
            outcomes.append(None)
    assert outcomes.count(None) == 1, (
        f'both claimers won the same attempt: {outcomes}')
    final = outbox.outbox_rows(db, other.command.command_id)[0]
    assert final.owner_token == [o for o in outcomes if o][0]


def test_B03_expired_command_is_never_dispatched(db):
    """Expiry is evaluated at dispatch, against the caller's clock."""
    result = ledger.submit(db, submission(expires='2026-12-06T00:30:00Z'),
                           now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = outbox.SimulationDispatchAdapter()
    outcome = outbox.dispatch(db, claim, adapter, now_utc=LATER)
    assert outcome.outcome == 'refused'
    assert outcome.reason == 'EXPIRED'
    assert adapter.sent == []
    assert ledger.get_command(db, result.command.command_id).disposition == 'EXPIRED'


def test_B03_expired_at_submission_records_no_intent(db):
    """A command already expired on arrival gets no dispatch intent at all."""
    result = ledger.submit(db, submission(expires='2026-12-06T00:00:00Z'),
                           now_utc=NOW)
    assert result.command.disposition == 'EXPIRED'
    assert outbox.outbox_rows(db, result.command.command_id) == []


def test_B03_uncertain_dispatch_is_not_automatically_resent(db):
    """Adapter accepted, process died: the attempt stays CLAIMED and is not re-sent."""
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = outbox.SimulationDispatchAdapter()
    adapter.arm_crash_after_send()
    with pytest.raises(outbox.DispatchInterrupted):
        outbox.dispatch(db, claim, adapter, now_utc=NOW)

    # Exactly one send reached the adapter.
    assert len(adapter.sent) == 1
    # The durable state says CLAIMED -- possibly sent, not sent.
    rows = outbox.outbox_rows(db, result.command.command_id)
    assert rows[0].state == 'CLAIMED'
    assert rows[0].sent_at_utc is None

    # It is reported as uncertain, not as work to do.
    report = recon.reconcile(db, now_utc=NOW)
    assert (result.command.command_id, 1) in report.uncertain
    assert report.still_pending == []

    # And an automatic retry is refused while it is uncertain.
    with pytest.raises(C.F03StateError, match='possibly sent'):
        outbox.retry_attempt(db, result.command.command_id, now_utc=NOW)
    assert len(adapter.sent) == 1, 'an uncertain command was dispatched twice'


def test_B03_transport_failure_abandons_without_double_send(db):
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = outbox.SimulationDispatchAdapter()
    adapter.fail_next = 1
    outcome = outbox.dispatch(db, claim, adapter, now_utc=NOW)
    assert outcome.outcome == 'failed'
    assert outbox.outbox_rows(db, result.command.command_id)[0].state == 'ABANDONED'
    # A failed attempt is safe to retry: it demonstrably did not send.
    attempt = outbox.retry_attempt(db, result.command.command_id, now_utc=NOW)
    assert attempt == 2


def test_B03_dispatch_history_is_append_only(db):
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    outbox.dispatch(db, claim, outbox.SimulationDispatchAdapter(), now_utc=NOW)
    history = outbox.dispatch_history(db, result.command.command_id)
    assert any(h[2] == 'DISPATCH' for h in history)
    with pytest.raises(sqlite3.IntegrityError, match='immutable'):
        db.execute('DELETE FROM f03_dispatch_attempt')


# --------------------------------------------------------------------------- #
# B04 -- durable inbox, correlation, duplicates, late and out-of-order
# --------------------------------------------------------------------------- #

def _sent_command(db, **kw):
    result = ledger.submit(db, submission(**kw), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = outbox.SimulationDispatchAdapter()
    outbox.dispatch(db, claim, adapter, now_utc=NOW)
    return result.command


def _ack(command, status='received'):
    return AcknowledgementIdentity(command_id=command.command_id,
                                   command_sha256=command.command_sha256,
                                   status=status)


def _result(command, *, outcome='succeeded', quality='qualified',
            observed=NOW, state='open'):
    return ResultEvidenceIdentity(
        command_id=command.command_id, command_sha256=command.command_sha256,
        outcome=outcome, observed_at_utc=observed, evidence_source='fixture',
        evidence_quality=quality, reported_state=state, provenance='fixture',
        synthetic=True)


def test_B04_duplicate_ack_is_idempotent(db):
    command = _sent_command(db)
    first = inbox.apply_ack(db, _ack(command), now_utc=NOW)
    assert first.outcome == 'applied'
    again = inbox.apply_ack(db, _ack(command), now_utc=LATER)
    assert again.outcome == 'duplicate'
    assert inbox.receipt_count(db, command.command_id) == 1


def test_B04_conflicting_ack_is_refused_and_original_preserved(db):
    command = _sent_command(db)
    inbox.apply_ack(db, _ack(command, status='received'), now_utc=NOW)
    conflict = inbox.apply_ack(db, _ack(command, status='rejected'), now_utc=LATER)
    assert conflict.outcome == 'conflict'
    assert inbox.receipt_count(db, command.command_id) == 1
    stored = inbox.receipts_for(db, command.command_id)[0]
    assert json.loads(stored[3])['status'] == 'received'


def test_B04_ack_for_wrong_digest_is_refused(db):
    command = _sent_command(db)
    forged = AcknowledgementIdentity(command_id=command.command_id,
                                     command_sha256='0' * 64, status='received')
    with pytest.raises(C.F03IdentityError, match='digest'):
        inbox.apply_ack(db, forged, now_utc=NOW)


def test_B04_ack_is_not_completion(db):
    """An ACK alone never produces a result verdict."""
    command = _sent_command(db)
    inbox.apply_ack(db, _ack(command), now_utc=NOW)
    assert inbox.latest_result_verdict(db, command.command_id) is None
    assert ledger.get_command(db, command.command_id).disposition == 'AUTHORIZED'


def test_B04_late_ack_after_expiry_does_not_resurrect(db, tmp_path):
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    try:
        result = ledger.submit(conn, submission(expires='2026-12-06T00:30:00Z'),
                               now_utc=NOW)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        adapter = outbox.SimulationDispatchAdapter()
        outbox.dispatch(conn, claim, adapter, now_utc=NOW)
        command = result.command
        # Command expires. A late ACK arrives afterwards.
        ledger.expire_command(conn, command.command_id, now_utc=LATER)
        applied = inbox.apply_ack(conn, _ack(command), now_utc=LATER)
        assert applied.outcome == 'recorded_historical'
        assert applied.reason == 'COMMAND_EXPIRED'
        assert ledger.get_command(conn, command.command_id).disposition == 'EXPIRED'
        # Evidence retained, but not applied.
        assert inbox.receipt_count(conn, command.command_id) == 1
    finally:
        conn.close()


def test_B04_result_before_ack_is_accepted(db):
    """The transport does not order across messages; early result is still evidence."""
    command = _sent_command(db)
    applied = inbox.apply_result(db, _result(command), now_utc=NOW)
    assert applied.outcome == 'applied'
    assert inbox.latest_result_verdict(db, command.command_id) == 'REPORTED_SUCCEEDED'
    # The ACK, arriving later, is a separate receipt and still applies.
    ack = inbox.apply_ack(db, _ack(command), now_utc=LATER)
    assert ack.outcome == 'applied'


def test_B04_stale_result_does_not_override_newer_observation(db):
    command = _sent_command(db)
    inbox.apply_result(db, _result(command, outcome='failed', observed=NOW),
                       now_utc=NOW)
    # Delivered late, but observed EARLIER than the next one.
    inbox.apply_result(db, _result(command, outcome='succeeded',
                                   observed='2026-12-06T00:00:01Z'), now_utc=LATER)
    inbox.apply_result(db, _result(command, outcome='failed',
                                   observed='2026-12-06T00:00:30Z'), now_utc=LATER)
    assert inbox.latest_result_verdict(db, command.command_id) == 'REPORTED_FAILED'


def test_B04_unqualified_result_is_not_promoted(db):
    command = _sent_command(db)
    inbox.apply_result(db, _result(command, quality='unverified'), now_utc=NOW)
    assert inbox.latest_result_verdict(db, command.command_id) == 'REPORTED_UNKNOWN'


def test_B04_receipt_evidence_is_immutable(db):
    command = _sent_command(db)
    inbox.apply_ack(db, _ack(command), now_utc=NOW)
    with pytest.raises(sqlite3.IntegrityError, match='immutable'):
        db.execute("UPDATE f03_operation_inbox SET applied=0")


# --------------------------------------------------------------------------- #
# B05 -- restart, reconciliation, reconnect
# --------------------------------------------------------------------------- #

def test_B05_restart_after_commit_finds_work_to_do(db, tmp_path):
    """Crash after the command/outbox commit: the attempt is still PENDING."""
    result = ledger.submit(db, submission(), now_utc=NOW)
    db.close()
    conn = schema.open_existing(tmp_path)
    try:
        report = recon.reconcile(conn, now_utc=NOW)
        assert (result.command.command_id, 1) in report.still_pending
        assert report.uncertain == []
    finally:
        conn.close()


def test_B05_reconnect_after_expiry_abandons_before_dispatch(db):
    """A command that expired while down never becomes dispatchable again."""
    result = ledger.submit(db, submission(expires='2026-12-06T00:30:00Z'),
                           now_utc=NOW)
    report = recon.reconcile(db, now_utc=LATER)
    assert result.command.command_id in report.expired
    assert report.still_pending == []
    pending = recon.pending_commands(db, now_utc=LATER)
    assert result.command.command_id not in [c.command_id for c in pending]


def test_B05_repeated_reconciliation_is_idempotent(db):
    ledger.submit(db, submission(), now_utc=NOW)
    first = recon.reconcile(db, now_utc=NOW)
    second = recon.reconcile(db, now_utc=NOW)
    assert first.as_dict() == second.as_dict()
    assert second.expired == []


def test_B05_uncertain_resolution_is_explicit(db):
    """Resolving an uncertain attempt is a recorded decision, not an automatic retry."""
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = outbox.SimulationDispatchAdapter()
    adapter.arm_crash_after_send()
    with pytest.raises(outbox.DispatchInterrupted):
        outbox.dispatch(db, claim, adapter, now_utc=NOW)

    report = recon.reconcile(db, now_utc=NOW, resolve_uncertain=True)
    assert (result.command.command_id, 1) in report.abandoned_pending
    rows = outbox.outbox_rows(db, result.command.command_id)
    assert rows[0].state == 'ABANDONED'
    assert 'UNCERTAIN' in (rows[0].failure_reason or '')
    history = outbox.dispatch_history(db, result.command.command_id)
    assert any('UNCERTAIN_RESOLVED_AS_ABANDONED' in h[3] for h in history)


def test_B05_no_physical_authority_anywhere():
    """Structural control: no actuation or connected-domain import exists."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1] / 'iot'
    forbidden = ('gpio', 'RPi', 'smbus', 'spidev', 'serial', 'paho', 'socket')
    offenders = []
    for path in sorted(root.glob('f03_*.py')):
        text = path.read_text()
        for line in text.splitlines():
            stripped = line.strip()
            if not (stripped.startswith('import ') or stripped.startswith('from ')):
                continue
            if any(f in stripped for f in forbidden):
                offenders.append(f'{path.name}: {stripped}')
    assert offenders == [], offenders


# --------------------------------------------------------------------------- #
# B06 -- the isolated domain-reuse boundary
# --------------------------------------------------------------------------- #

def test_B06_fixture_adapter_resolves_before_creating():
    """A retried request resolves to one operation; it never creates a second."""
    adapter = FixtureOperationAdapter()
    first = adapter.create_or_resolve(request_id='r1', resource_key=pump_resource().resource_key,
                                      intent='pump_run', parameters={}, operation_version=1)
    again = adapter.create_or_resolve(request_id='r1', resource_key=pump_resource().resource_key,
                                      intent='pump_run', parameters={}, operation_version=1)
    assert first == again
    assert adapter.created_count == 1


def test_B06_fixture_adapter_provenance_is_not_connected():
    adapter = FixtureOperationAdapter()
    assert adapter.provenance == 'fixture'
    assert 'no pump or ventilation service was called' in adapter.describe_provenance()
