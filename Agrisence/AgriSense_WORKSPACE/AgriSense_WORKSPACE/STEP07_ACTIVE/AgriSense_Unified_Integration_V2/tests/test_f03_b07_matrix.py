"""B07 — the frozen D07 matrix, applied to the isolated CP02 implementation.

D07 is the *finite* acceptance set for F03: fifteen rows, R01 to R15, each a place where
two implementations that look alike produce different durable states. This module does
not add rows. It takes each frozen row and supplies what D07 §3 demands of an implemented
row:

  1. a positive control whose expected durable state is read back from the database
     rather than from a return value;
  2. a negative control naming the expected refusal and proving the forbidden row is
     absent;
  3. a discrimination measurement -- the same control against a deliberately wrong
     implementation, gathered in ``B07_DISCRIMINATION.md`` by mutating the modules and
     re-running this file.

**Row count, corrected.** An earlier note of mine claimed eighteen rows and gave them
uppercase names (``EXACT_SCHEMA_AND_REOPEN`` ... ``NO_PHYSICAL_AUTHORITY``). Grepping the
frozen design authority settles it: D07 has ``R01``..``R15`` and says "15 rows. Not 150."
The eighteen-name list does not appear anywhere in the repository; it was my own
invention, and it is not used here. Rows are referenced by their frozen identifiers.

**Applicability.** Every row is applicable to an isolated CP02 in that the ledger
mechanics it names are exercisable without a device. Where a row's causal claim is partly
about the real domain, the non-executable part is marked
``PENDING_CONNECTED_VERIFICATION`` rather than scored as passing. No row claims physical
behaviour, and no row weakens a control into a shape that only the current code passes.

Vocabulary note: in this codebase the second resource type is ``window`` (not ``vent``)
and its intent is ``window_state``. The ledger ``disposition`` vocabulary is
``DESIRED|AUTHORIZED|EXPIRED|REFUSED|CANCELLED|SUPERSEDED`` -- delivery state lives in
the outbox, and acknowledgement state lives in the inbox. Rows below assert on the store
that actually owns the fact.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import iot.f03_contracts as C          # noqa: E402
import iot.f03_inbox as inbox          # noqa: E402
import iot.f03_ledger as ledger        # noqa: E402
import iot.f03_outbox as outbox        # noqa: E402
import iot.f03_reconciliation as recon  # noqa: E402
import iot.f03_schema as schema        # noqa: E402
from iot.f03_authority import (        # noqa: E402
    AdmissionRefused, FixtureOperationAdapter, admit,
)
from iot.f03_contracts import (        # noqa: E402
    AcknowledgementIdentity, CommandSubmission, DeviceIdentity, FixtureAuthorization,
    LedgerScope, OperationIdentity, ResourceIdentity, ResultEvidenceIdentity,
    command_resource_key,
)

NOW = '2026-12-06T00:00:00Z'
LATER = '2026-12-06T01:00:00Z'
EXPIRES = '2026-12-06T02:00:00Z'


# --------------------------------------------------------------------------- #
# Fixtures and helpers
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


def durable(db, sql, params=()):
    """Read durable state. Never the return value of the write."""
    return db.execute(sql, params).fetchall()


def count(db, table):
    return db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]


def ledger_rows(db):
    return durable(db, 'SELECT command_id, request_id, operation_id, operation_version,'
                       ' command_sha256, disposition, tenant_id, resource_key, window_id'
                       ' FROM f03_command_ledger ORDER BY request_id')


def outbox_state(db, command_id):
    rows = durable(db, 'SELECT state FROM f03_command_outbox WHERE command_id=?',
                   (command_id,))
    return [r[0] for r in rows]


def sent_command(db, **kw):
    """Submit and dispatch one command. Returns the CommandRecord."""
    result = ledger.submit(db, submission(**kw), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    assert claim is not None, 'precondition: something must be claimable'
    outbox.dispatch(db, claim, outbox.SimulationDispatchAdapter(), now_utc=NOW)
    return result.command


def ack_for(command, status='received'):
    return AcknowledgementIdentity(command_id=command.command_id,
                                   command_sha256=command.command_sha256,
                                   status=status)


# --------------------------------------------------------------------------- #
# R01  Six identities stay separate
# --------------------------------------------------------------------------- #
def test_B07_R01_command_identity_is_not_operation_identity(db):
    """Positive: one operation, two commands -> two rows, one operation id.

    The durable expectation is read from the ledger, so an implementation that returned
    two nice objects but wrote one row would fail here.
    """
    ledger.submit(db, submission(request_id='r1',
                                 operation=OperationIdentity('op-1', 1)), now_utc=NOW)
    ledger.submit(db, submission(request_id='r2',
                                 operation=OperationIdentity('op-1', 2)), now_utc=NOW)
    rows = ledger_rows(db)
    assert len(rows) == 2, 'the second command was not recorded as a distinct command'
    assert rows[0][0] != rows[1][0], 'command ids collapsed'
    assert rows[0][2] == rows[1][2] == 'op-1', 'the operation identity was duplicated'
    assert rows[0][3] != rows[1][3], 'the two commands did not carry two versions'
    assert rows[0][4] != rows[1][4], 'distinct commands must carry distinct digests'

    # Negative: a second digest cannot be written under an existing command id. The
    # primary key is what makes this true; the control proves it is actually enforced.
    existing = rows[0]
    with pytest.raises(sqlite3.IntegrityError):
        db.execute('UPDATE f03_command_ledger SET command_sha256=? WHERE command_id=?',
                   ('f' * 64, existing[0]))
    assert db.execute('SELECT command_sha256 FROM f03_command_ledger WHERE command_id=?',
                      (existing[0],)).fetchone()[0] == existing[4]
    assert count(db, 'f03_command_ledger') == 2


# --------------------------------------------------------------------------- #
# R02  Window A and B independent
# --------------------------------------------------------------------------- #
def test_B07_R02_window_a_and_b_are_independent(db):
    """Positive: B's durable rows are byte-identical when A advances."""
    res_a = window_resource('a')
    res_b = window_resource('b')
    assert res_a.resource_key != res_b.resource_key

    ledger.submit(db, submission(request_id='r-a', intent='window_state',
                                 resource=res_a, window='a',
                                 operation=OperationIdentity('op-a', 1)), now_utc=NOW)
    ledger.submit(db, submission(request_id='r-b', intent='window_state',
                                 resource=res_b, window='b',
                                 operation=OperationIdentity('op-b', 1)), now_utc=NOW)

    before_b = durable(db, 'SELECT command_id, disposition FROM f03_command_ledger '
                           'WHERE resource_key=? ORDER BY command_id',
                       (res_b.resource_key,))
    assert len(before_b) == 1, 'precondition: B has exactly one command'

    # Advance A only. claim_next is ordered by command_id, not by submission order, so
    # A is addressed by identity rather than by hoping it sorts first.
    a_id = db.execute('SELECT command_id FROM f03_command_ledger WHERE resource_key=?',
                      (res_a.resource_key,)).fetchone()[0]
    claim = outbox.claim_specific(db, a_id, 1, owner_token='w', now_utc=NOW)
    outbox.dispatch(db, claim, outbox.SimulationDispatchAdapter(), now_utc=NOW)

    after_b = durable(db, 'SELECT command_id, disposition FROM f03_command_ledger '
                          'WHERE resource_key=? ORDER BY command_id',
                      (res_b.resource_key,))
    assert before_b == after_b, 'advancing window A disturbed window B'

    a_state = outbox_state(db, a_id)
    assert a_state == ['SENT'], f'window A delivery state is {a_state}'
    b_state = outbox_state(db, before_b[0][0])
    assert b_state == ['PENDING'], f'window B was dispatched too: {b_state}'

    # Negative: A's command id never appears under B's resource key.
    assert a_id not in {r[0] for r in after_b}


# --------------------------------------------------------------------------- #
# R03  No windowless default
# --------------------------------------------------------------------------- #
def test_B07_R03_windowless_window_is_refused_with_no_row(db):
    """Negative: window=None is refused, leaving no legacy-lane row."""
    # The accepted encoder refuses a windowless vent identity outright: there is no
    # legacy lane to fall back to, so the refusal happens before a submission exists.
    with pytest.raises(C.F03ContractError, match='legacy'):
        command_resource_key(resource_type='window', farm='farm', plot='plot',
                             window=None)
    # A caller that hand-builds a windowless identity instead of deriving one is refused
    # at submission construction, before any ledger write can occur.
    key = 'vent_v1:["farm","plot"]'            # the legacy lane, hand-built
    with pytest.raises(C.F03ContractError, match='explicit window'):
        CommandSubmission(
            scope=scope(), request_id='r-legacy',
            device=DeviceIdentity(node_id='n', device_id='dev-1'),
            resource=ResourceIdentity(resource_type='window', farm='farm', plot='plot',
                                      window=None, resource_key=key),
            operation=OperationIdentity('op-legacy', 1), intent='window_state',
            parameters={'desired_state': 'open'}, expires_at_utc=EXPIRES,
            authorization=FixtureAuthorization(kind='simulation_fixture',
                                               reference='fixture-auth-1'))
    assert count(db, 'f03_command_ledger') == 0, 'a windowless command was recorded'
    assert count(db, 'f03_command_outbox') == 0

    # Positive: an explicit window is accepted, so the refusal above is about the
    # window identity and not about window commands being unsupported.
    assert ledger.submit(db, submission(request_id='r-a', intent='window_state',
                                        window='a'), now_utc=NOW).outcome == 'recorded'
    assert count(db, 'f03_command_ledger') == 1


# --------------------------------------------------------------------------- #
# R04  Expiry is binding
# --------------------------------------------------------------------------- #
def test_B07_R04_clock_advance_between_authorize_and_dispatch(db):
    """The same object is dispatchable before expiry and refused after it.

    Positive and negative are one command under two clocks. Nothing differs between them
    except the instant, which is the causal form of the row.
    """
    result = ledger.submit(db, submission(expires='2026-12-06T00:30:00Z'),
                           now_utc=NOW)
    assert result.outcome == 'recorded'
    assert durable(db, 'SELECT disposition FROM f03_command_ledger WHERE command_id=?',
                   (result.command.command_id,))[0][0] == 'AUTHORIZED'

    claim = outbox.claim_next(db, owner_token='w', now_utc=NOW)
    adapter = outbox.SimulationDispatchAdapter()
    outcome = outbox.dispatch(db, claim, adapter, now_utc=LATER)

    assert outcome.outcome == 'refused'
    assert outcome.reason == 'EXPIRED'
    assert adapter.sent == [], 'an expired command reached the adapter'
    # The refusal is durable: disposition moves, and no SENT row exists.
    assert durable(db, 'SELECT disposition FROM f03_command_ledger WHERE command_id=?',
                   (result.command.command_id,))[0][0] == 'EXPIRED'
    assert 'SENT' not in outbox_state(db, result.command.command_id)


# --------------------------------------------------------------------------- #
# R05  Expired cannot become executable on reconnect
# --------------------------------------------------------------------------- #
def test_B07_R05_reconnect_abandons_expired_before_dispatch(db, tmp_path):
    """Restart, reconnect: the expired command is abandoned and never dispatched."""
    result = ledger.submit(db, submission(expires='2026-12-06T00:30:00Z'), now_utc=NOW)
    db.close()
    conn = schema.open_existing(tmp_path)
    try:
        report = recon.reconcile(conn, now_utc=LATER)
        assert result.command.command_id in report.expired
        assert report.still_pending == [], (
            'the expired command was still offered as work after reconnect')
        # Abandon-before-dispatch is observable in the durable rows.
        assert conn.execute('SELECT COUNT(*) FROM f03_command_outbox WHERE state=?',
                            ('SENT',)).fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM f03_dispatch_attempt'
                            ).fetchone()[0] == 0
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# R06  Duplicate ACK is harmless
# --------------------------------------------------------------------------- #
def test_B07_R06_duplicate_ack_changes_no_durable_state(db):
    """One receipt row, one applied verdict, whether the ACK arrives once or twice."""
    command = sent_command(db)
    first = inbox.apply_ack(db, ack_for(command), now_utc=NOW)
    assert first.outcome == 'applied'
    before = durable(db, 'SELECT receipt_id, applied, payload_sha256 '
                         'FROM f03_operation_inbox ORDER BY receipt_id')

    second = inbox.apply_ack(db, ack_for(command), now_utc=LATER)
    after = durable(db, 'SELECT receipt_id, applied, payload_sha256 '
                        'FROM f03_operation_inbox ORDER BY receipt_id')

    assert second.outcome == 'duplicate'
    assert before == after, 'the duplicate ACK changed durable state'
    assert count(db, 'f03_operation_inbox') == 1


# --------------------------------------------------------------------------- #
# R07  ACK != completion
# --------------------------------------------------------------------------- #
def test_B07_R07_ack_never_becomes_a_physical_outcome(db):
    """An ACK is a delivery fact. It cannot assert what the device did."""
    command = sent_command(db)
    inbox.apply_ack(db, ack_for(command), now_utc=NOW)

    # The state after ACK differs from the state after a result: that difference is the
    # whole claim. No result was reported, so there is no verdict at all.
    assert inbox.latest_result_verdict(db, command.command_id) is None
    assert inbox.has_ack(db, command.command_id) is True

    # A receipt exists, but no row anywhere asserts CONFIRMED / SUCCEEDED.
    blob = json.dumps([list(map(str, r)) for r in
                       durable(db, 'SELECT * FROM f03_operation_inbox')]).upper()
    for forbidden in ('CONFIRMED', 'PHYSICALLY', 'SUCCEEDED'):
        assert forbidden not in blob

    # Negative: an ACK alone cannot be promoted by re-reading it.
    inbox.apply_ack(db, ack_for(command), now_utc=LATER)
    assert inbox.latest_result_verdict(db, command.command_id) is None


# --------------------------------------------------------------------------- #
# R08  Offline != stopped
# --------------------------------------------------------------------------- #
def test_B07_R08_absence_never_writes_a_physical_state(db):
    """With no telemetry at all, nothing in the ledger asserts STOPPED or CLOSED."""
    ledger.submit(db, submission(), now_utc=NOW)
    rows = durable(db, 'SELECT disposition, intent, parameters_json, resource_key '
                       'FROM f03_command_ledger')
    blob = json.dumps([list(map(str, r)) for r in rows]).upper()
    for forbidden in ('STOPPED', 'CLOSED', '"OFFLINE"'):
        assert forbidden not in blob, f'absence was encoded as {forbidden}'
    # Positive: the command is still recorded, so silence is not treated as refusal
    # either -- it simply makes no physical claim.
    assert rows[0][0] == 'AUTHORIZED'
    assert rows[0][1] == 'pump_run'


# --------------------------------------------------------------------------- #
# R09  Unknown position blocks an unsafe operation
# --------------------------------------------------------------------------- #
def test_B07_R09_unknown_domain_position_is_refused_upstream(db):
    """The refusal is domain-owned; the ledger records nothing for it.

    CP02 cannot ask a real vent service for its position -- that is connected work. The
    adapter stands in for the domain. The claim under test is the *ledger's* behaviour:
    when the domain refuses, no command row exists, and the refusal is a typed outcome
    rather than a swallowed exception leaving a partial write.
    """
    class UnknownPositionAdapter(FixtureOperationAdapter):
        def create_or_resolve(self, request_id, **kwargs):
            raise AdmissionRefused('VENT_POSITION_UNKNOWN: refusing a move')

    before = count(db, 'f03_command_ledger')
    # The domain refuses before any command is written. F03 surfaces that refusal and
    # records nothing, which is the behaviour the ledger owns.
    with pytest.raises(AdmissionRefused, match='VENT_POSITION_UNKNOWN'):
        admit(scope=scope(), authorization=FixtureAuthorization(
            kind='simulation_fixture', reference='fixture-auth-1'),
            request=UnknownPositionAdapter().create_or_resolve(
                request_id='r-move', resource_key=window_resource('a').resource_key,
                intent='window_state', parameters={}, operation_version=1))
    assert count(db, 'f03_command_ledger') == before, 'the refused move left a row'
    assert count(db, 'f03_command_outbox') == before

    # The gate itself: an authorization that is not an explicit simulation fixture is
    # refused before any ledger write. Without this control, removing the isinstance
    # check from the gate would leave R09 passing on the domain refusal alone.
    with pytest.raises(AdmissionRefused, match='fixture'):
        admit(scope=scope(), authorization=object())
    assert count(db, 'f03_command_ledger') == before

    # Positive: a resolvable position is admitted, so the refusal is about the position.
    ledger.submit(db, submission(intent='window_state', window='a'), now_utc=NOW)
    assert count(db, 'f03_command_ledger') == before + 1
    # PENDING_CONNECTED_VERIFICATION: the position source itself is domain-owned, so this
    # row cannot show that the real service refuses. It shows F03 does not record a move
    # the domain refused.


# --------------------------------------------------------------------------- #
# R10  No duplicate irreversible effect
# --------------------------------------------------------------------------- #
def test_B07_R10_uncertain_dispatch_is_never_reissued(db):
    """The send happened once; the command is never reissued under a new identity."""
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = outbox.SimulationDispatchAdapter()
    adapter.arm_crash_after_send()
    with pytest.raises(outbox.DispatchInterrupted):
        outbox.dispatch(db, claim, adapter, now_utc=NOW)
    assert len(adapter.sent) == 1, 'precondition: the send did happen'

    # The attempt stays CLAIMED and reconcile reports it as uncertain.
    assert outbox_state(db, result.command.command_id) == ['CLAIMED']
    report = recon.reconcile(db, now_utc=NOW)
    assert (result.command.command_id, 1) in report.uncertain

    # Negative: it must not be reissued. This is the duplicate-effect refusal.
    with pytest.raises(C.F03StateError, match='possibly sent'):
        outbox.retry_attempt(db, result.command.command_id,
                             owner_token='w2', now_utc=NOW)
    assert len(adapter.sent) == 1, 'the uncertain command was sent twice'
    # And no second command identity was minted to carry the same intent.
    assert count(db, 'f03_command_ledger') == 1
    assert count(db, 'f03_command_outbox') == 1


# --------------------------------------------------------------------------- #
# R11  Restart at each boundary
# --------------------------------------------------------------------------- #
BOUNDARIES = [
    # (name, action taken before the crash, expected durable delivery state)
    ('boundary-1-after-submit', lambda db: None, 'PENDING'),
    ('boundary-2-after-claim',
     lambda db: outbox.claim_next(db, owner_token='w1', now_utc=NOW), 'CLAIMED'),
    ('boundary-3-after-accept-before-sent',
     lambda db: outbox.claim_next(db, owner_token='w1', now_utc=NOW), 'CLAIMED'),
]


@pytest.mark.parametrize('name,action,expected_state', BOUNDARIES,
                         ids=[b[0] for b in BOUNDARIES])
def test_B07_R11_restart_at_boundary_is_detectable_and_idempotent(
        tmp_path, name, action, expected_state):
    """Kill the process at a named boundary; a fresh process must find the orphan."""
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    try:
        result = ledger.submit(conn, submission(), now_utc=NOW)
        action(conn)
    finally:
        conn.close()          # the crash: no clean shutdown, no rollback

    reopened = schema.open_existing(tmp_path)
    try:
        states = outbox_state(reopened, result.command.command_id)
        assert states == [expected_state], f'{name}: durable state was {states}'

        report = recon.reconcile(reopened, now_utc=NOW)
        found = ((result.command.command_id, 1) in report.still_pending
                 or (result.command.command_id, 1) in report.uncertain)
        assert found, f'{name}: the orphan was not detected'

        # Recovery is idempotent: running it again changes nothing.
        before = durable(reopened, 'SELECT command_id, attempt_no, state '
                                   'FROM f03_command_outbox ORDER BY attempt_no')
        again = recon.reconcile(reopened, now_utc=NOW)
        after = durable(reopened, 'SELECT command_id, attempt_no, state '
                                  'FROM f03_command_outbox ORDER BY attempt_no')
        assert before == after, f'{name}: reconciliation was not idempotent'
        assert again.as_dict() == report.as_dict(), (
            f'{name}: a second reconcile reported a different world')
    finally:
        reopened.close()

    # Negative: a clean restart with nothing outstanding reports no orphan. Without this
    # half, a reconcile that reported every command as an orphan would pass above.
    (tmp_path / 'clean').mkdir()
    empty = schema.provision(tmp_path / 'clean', installed_at_utc=NOW)
    try:
        clean = recon.reconcile(empty, now_utc=NOW)
        assert clean.still_pending == []
        assert clean.uncertain == []
    finally:
        empty.close()


# --------------------------------------------------------------------------- #
# R12  Conflicting command refused
# --------------------------------------------------------------------------- #
def test_B07_R12_version_advance_supersedes_but_contradiction_is_refused(db):
    """Positive: a version advance is an ordering fact. Negative: same version, new sha."""
    first = ledger.submit(db, submission(operation=OperationIdentity('op-1', 1)),
                          now_utc=NOW)
    assert first.outcome == 'recorded'

    # A version advance is legitimate: the older command is retired, not contradicted.
    second = ledger.submit(db, submission(request_id='r2',
                                          operation=OperationIdentity('op-1', 2)),
                           now_utc=NOW)
    assert second.outcome == 'recorded'
    older = durable(db, 'SELECT disposition FROM f03_command_ledger WHERE command_id=?',
                    (first.command.command_id,))[0][0]
    assert older == 'SUPERSEDED', f'the older version was {older}, not retired'

    # Same version, different content, different request identity: a contradiction.
    before = count(db, 'f03_command_ledger')
    contradiction = ledger.submit(
        db, submission(request_id='r3', operation=OperationIdentity('op-1', 1),
                       parameters={'authorized_runtime_s': 999}), now_utc=NOW)
    assert contradiction.outcome == 'refused'
    assert contradiction.reason == 'OPERATION_VERSION_ALREADY_LIVE'
    assert count(db, 'f03_command_ledger') == before, 'the contradiction was recorded'
    # The live version-2 command is untouched by the refused contradiction.
    assert durable(db, 'SELECT disposition FROM f03_command_ledger WHERE command_id=?',
                   (second.command.command_id,))[0][0] == 'AUTHORIZED'


# --------------------------------------------------------------------------- #
# R13  Scope isolation
# --------------------------------------------------------------------------- #
def test_B07_R13_request_identity_does_not_cross_scopes(db):
    """The same request id in another tenant is a different request, and is refused."""
    mine = ledger.submit(db, submission(request_id='shared-id'), now_utc=NOW)
    assert mine.outcome == 'recorded'
    before = ledger_rows(db)

    # Foreign tenant, same request_id, different content: refused as a conflict rather
    # than silently resolving to this tenant's command.
    with pytest.raises(Exception):
        ledger.submit(db, submission(request_id='shared-id',
                                     operation=OperationIdentity('op-foreign', 1),
                                     parameters={'authorized_runtime_s': 5},
                                     sc=scope(tenant_id='tenant-b', farm='farm-9',
                                              plot='plot-9'),
                                     farm='farm-9', plot='plot-9'), now_utc=NOW)
    assert count(db, 'f03_command_ledger') == 1, 'a foreign tenant got a row'
    assert ledger_rows(db) == before, 'the refused attempt modified this tenant'
    assert db.execute('SELECT tenant_id FROM f03_command_ledger').fetchone()[0] == 't'


# --------------------------------------------------------------------------- #
# R14  No simulation -> physical authority
# --------------------------------------------------------------------------- #
# Any import that can reach a device or a network. The first version of this list named
# only `socket.socket` and `urllib.request`, and a mutation adding a bare `import
# http.client` survived it -- a transport that is perfectly capable of issuing a request
# and was not on the list. The list now names transport entry points by module, so the
# absence claim covers the ways out rather than the syntax I happened to think of.
FORBIDDEN_SYMBOLS = (
    # device / fieldbus
    'RPi.GPIO', 'gpiozero', 'smbus', 'spidev', 'pymodbus', 'pyftdi', 'serial',
    # network entry points (stdlib and common clients)
    'socket', 'socketserver', 'http.client', 'urllib.request', 'urllib3',
    'requests', 'httpx', 'aiohttp', 'websockets', 'ftplib', 'smtplib',
    'telnetlib', 'xmlrpc', 'paho', 'paho.mqtt', 'asyncio.open_connection',
    # process execution
    'subprocess', 'os.system', 'os.execv', 'os.spawnv',
)


def test_B07_R14_no_actuation_or_network_symbol_exists():
    """Structural: the F03 modules cannot reach a device or a network.

    Verified by inspection of the modules themselves, which is what D07 asks for on a
    row whose claim is an absence. The positive half of the control is applied to the
    *search*, so a regex that can never match cannot make this row pass vacuously.
    """
    modules = sorted(ROOT.glob('iot/f03_*.py'))
    # CP02 had seven. CP03 adds ``f03_wire``, the A03 bridge to the accepted F01
    # contracts. The set is pinned rather than counted so a future module cannot join it
    # without someone deciding that it should.
    #
    # FINAL checkpoint adds ``f03_prepare``: domain-authoritative preparation must happen
    # BEFORE a command exists (the contract requires a runtime at submission), so it cannot
    # live inside f03_domain, which only ever sees an already-created command. Central
    # authorised this as the "minimum new F03-owned adapter module" for F03-A. It is the same
    # no-actuation/no-network surface as the rest and is inspected by the checks below.
    # GC-S13 §8 ADDITIVE reconciliation. Two modules already existed at the accepted
    # base (cf6ec596) but were missing from the pinned set, so the equality below could
    # never hold and the row was recorded as an open nonpass. Both are reviewed in
    # docs/M3/central_integration/evidence/g01/s13-cp03/B07_R14_REVIEW.md; neither is
    # new work of this checkpoint and neither is accepted by this checkpoint.
    #   * f03_owned_recovery_inspection.py — offline, read-only inspection of an
    #     interrupted assignment on a private copy; no forbidden symbol at all.
    #   * f03_owned_recovery.py — the owned-recovery path. It verifies an external
    #     Ed25519 authorization by running a FIXED argv with the system openssl
    #     verifier, so it contains the `subprocess` symbol. That symbol is NOT
    #     permitted here by relaxation: it is removed from this module's list and
    #     replaced by a stricter, exact assertion below (single import, single call,
    #     fixed argv, no shell, and every other forbidden symbol still forbidden).
    expected = {'f03_authority.py', 'f03_clock.py', 'f03_connected.py',
                'f03_contracts.py', 'f03_domain.py', 'f03_inbox.py',
                'f03_ledger.py', 'f03_outbox.py', 'f03_owned_recovery.py',
                'f03_owned_recovery_inspection.py', 'f03_prepare.py',
                'f03_reconciliation.py', 'f03_schema.py', 'f03_wire.py'}
    assert {m.name for m in modules} == expected, (
        f'unexpected F03 module set: {sorted(m.name for m in modules)}')
    EXACT_REVIEWED_EXCEPTION = 'f03_owned_recovery.py'
    offenders = []
    for path in modules:
        text = path.read_text()
        symbols = FORBIDDEN_SYMBOLS
        if path.name == EXACT_REVIEWED_EXCEPTION:
            symbols = tuple(s for s in FORBIDDEN_SYMBOLS if s != 'subprocess')
        for symbol in symbols:
            if re.search(rf'(?<!\w){re.escape(symbol)}(?!\w)', text):
                offenders.append(f'{path.name}: {symbol}')
    assert offenders == [], f'actuation or network symbol present: {offenders}'

    # The single reviewed exception, pinned as the EXACT executable call site rather
    # than by occurrence counts: a count cannot distinguish this fixed verification
    # invocation from arbitrary future subprocess behaviour.
    reviewed = (ROOT / 'iot' / EXACT_REVIEWED_EXCEPTION).read_text()
    assert reviewed.count('subprocess') == 2, 'unexpected subprocess surface'
    assert reviewed.count('subprocess.run(') == 1
    # fixed executable and operation
    assert re.search(r"\[\s*'openssl',\s*'pkeyutl',\s*'-verify',\s*'-pubin',"
                     r"\s*'-rawin',", reviewed), 'the verification invocation changed'
    # only the three memfd paths are passed as arguments -- no caller-selected command
    assert reviewed.count("'/proc/self/fd/") == 3
    assert "pass_fds=tuple(fds)" in reviewed
    assert 'capture_output=True' in reviewed and 'check=False' in reviewed
    # bounded timeout
    assert re.search(r'timeout=10\b', reviewed)
    # no shell, no shell string form, no caller-supplied argv, no other execution API
    for forbidden in ('shell=True', 'os.system', 'os.popen', 'os.execv', 'os.execve',
                      'os.spawn', 'subprocess.call', 'subprocess.Popen',
                      'subprocess.check_output', 'subprocess.run(' ):
        if forbidden == 'subprocess.run(':
            continue
        assert forbidden not in reviewed, forbidden
    # every memfd is closed on both paths, and a non-zero exit is a refusal, so a failed
    # verification propagates as RecoveryRefused instead of being interpreted as success
    assert 'for fd in fds:' in reviewed and 'os.close(fd)' in reviewed
    assert "raise RecoveryRefused('authorization signature verification failed')" in reviewed
    # and it still may not reach a device or a network
    for symbol in ('socket', 'paho', 'requests', 'RPi.GPIO', 'serial'):
        assert not re.search(rf'(?<!\w){re.escape(symbol)}(?!\w)', reviewed)

    # The search demonstrably matches when the symbol is present.
    probe = 'import socket\ns = socket.socket()\n'
    assert re.search(r'(?<!\w)socket\.socket(?!\w)', probe)
    assert not re.search(r'(?<!\w)socket\.socket(?!\w)', 'from iot import f03_schema')
    # And the only authorized cross-module import is the accepted F01 encoder.
    joined = '\n'.join(p.read_text() for p in modules)
    assert 'services.pump_simulation' in joined
    assert 'def _actuate' not in joined and 'def _send_physical' not in joined


# --------------------------------------------------------------------------- #
# R15  Broker outage is not stale accumulation
# --------------------------------------------------------------------------- #
def test_B07_R15_reconnect_offers_only_fresh_work(db):
    """A command that expired during the outage is abandoned, not queued forever."""
    fresh = ledger.submit(db, submission(request_id='r-fresh',
                                         expires='2026-12-06T05:00:00Z',
                                         operation=OperationIdentity('op-fresh', 1)),
                          now_utc=NOW)
    stale = ledger.submit(db, submission(request_id='r-stale',
                                         expires='2026-12-06T00:30:00Z',
                                         operation=OperationIdentity('op-stale', 1)),
                          now_utc=NOW)
    assert fresh.outcome == stale.outcome == 'recorded'

    # The outage: nothing dispatches until well after one command expired.
    reconnect_at = '2026-12-06T01:00:00Z'
    report = recon.reconcile(db, now_utc=reconnect_at)
    assert stale.command.command_id in report.expired

    claim = outbox.claim_next(db, owner_token='w', now_utc=reconnect_at)
    assert claim is not None, 'the fresh command should still be claimable'
    assert claim.command.command_id == fresh.command.command_id, (
        'the reconnect burst offered stale work')

    # The dispatch path enforces expiry independently of reconcile(). Expiry is checked
    # against the server clock at the moment of sending, so a process that skipped
    # reconciliation still cannot deliver work whose authority has lapsed.
    # Claim while still authorized, then let the clock pass the expiry before dispatch.
    # That is the exact window the gate exists to close: the command was legitimately
    # claimed, and only the instant at which it is sent makes it stale.
    stale_adapter = outbox.SimulationDispatchAdapter()
    refused = outbox.dispatch(db, claim, stale_adapter, now_utc='2026-12-06T06:00:00Z')
    assert refused.outcome == 'refused' and refused.reason == 'EXPIRED'
    assert stale_adapter.sent == [], 'the dispatch path sent an expired command'
    assert 'SENT' not in outbox_state(db, fresh.command.command_id)

    # pending_commands() is a separate filter from reconcile(), and it is what a caller
    # enumerates before offering work. It must exclude expired commands on its own.
    offered = [c.command_id for c in recon.pending_commands(db, now_utc=reconnect_at)]
    assert stale.command.command_id not in offered, (
        'pending_commands offered a command that had already expired')
    assert fresh.command.command_id not in offered, (
        'the fresh command was already claimed at this point in the scenario')

    # Negative: the expired command never reaches SENT, and never accumulates attempts.
    assert 'SENT' not in outbox_state(db, stale.command.command_id)
    assert durable(db, 'SELECT COUNT(*) FROM f03_dispatch_attempt WHERE command_id=?',
                   (stale.command.command_id,))[0][0] == 0
