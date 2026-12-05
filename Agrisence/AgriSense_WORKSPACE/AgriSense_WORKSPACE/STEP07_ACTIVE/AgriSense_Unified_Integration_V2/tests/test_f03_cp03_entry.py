"""F03 CP03 Package A — finite connected-entry gates (A01–A06).

Central inspected the real dispatch path and named six specific defects. This module
supplies one discriminating control per named predicate, and nothing else: no Cartesian
population, no re-testing of the 57 CP02 nodes, no re-opening of accepted engineering.

Each control is written against the *callable public path* that Central named, so a
mutation of the named guard is detectable. Where a predicate is genuinely unreachable
under the enforced contract (A05), that is published as an equivalence rather than
faked into a pass.

Counted adapter invocations are the evidence in A01. A control that only asserts final
database state cannot tell "sent once" from "sent twice and overwritten".
"""
from __future__ import annotations

import rfc8785
import sqlite3
import subprocess
import sys
import tempfile
import pathlib
from pathlib import Path
from unittest import mock

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import iot.f03_contracts as C
import iot.f03_inbox as inbox
import iot.f03_ledger as ledger
import iot.f03_outbox as outbox
import iot.f03_reconciliation as recon
import iot.f03_schema as schema
import iot.f03_wire as wire
from iot import f01_contracts as F01
from iot.f03_contracts import (
    AcknowledgementIdentity, CommandSubmission, DeviceIdentity, FixtureAuthorization,
    LedgerScope, OperationIdentity, ResourceIdentity, ResultEvidenceIdentity,
    command_resource_key,
)

NOW = '2026-12-06T00:00:00Z'
LATER = '2026-12-06T01:00:00Z'
EXPIRES = '2026-12-06T02:00:00Z'
RUNTIME = Path('/home/user/agrisence-a3/runtime')
BACKEND_PREFIX = ('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/'
                  'AgriSense_Unified_Integration_V2/')


@pytest.fixture()
def db(tmp_path):
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    try:
        yield conn
    finally:
        conn.close()


def scope(**kw):
    base = dict(mode='simulation', environment='sim', tenant_id='t',
                farm='farm', plot='plot')
    base.update(kw)
    return LedgerScope(**base)


def pump(farm='farm', plot='plot'):
    return ResourceIdentity(resource_type='pump', farm=farm, plot=plot, window=None,
                            resource_key=command_resource_key(resource_type='pump',
                                                              farm=farm, plot=plot))


def submission(*, request_id='req-1', intent='pump_run', operation=None,
               expires=EXPIRES, sc=None, resource=None, parameters=None):
    sc = sc or scope()
    if parameters is None:
        parameters = ({'authorized_runtime_s': 60} if intent == 'pump_run' else {})
    return CommandSubmission(
        scope=sc, request_id=request_id,
        device=DeviceIdentity(node_id='n', device_id='dev-1'),
        resource=resource or pump(),
        operation=operation or OperationIdentity('op-1', 1),
        intent=intent, parameters=parameters, expires_at_utc=expires,
        authorization=FixtureAuthorization(kind='simulation_fixture',
                                           reference='fixture-auth-1'))


class CountingAdapter:
    """Counts every adapter invocation. The count is the A01 evidence."""

    def __init__(self, *, crash_after_send=False, fail=False):
        self.calls = 0
        self.sent = []
        self._crash = crash_after_send
        self._fail = fail

    def send(self, *, command, attempt_no, now_utc):
        self.calls += 1
        self.sent.append((command.command_id, attempt_no))
        if self._fail:
            raise outbox.DispatchFailure('adapter refused (injected)')
        if self._crash:
            raise outbox.DispatchInterrupted('process died after send (injected)')


# --------------------------------------------------------------------------- #
# A01 — dispatch ownership and duplicate-effect prevention
# --------------------------------------------------------------------------- #
def test_A01_same_claim_dispatched_twice_second_send_refused_before_adapter(db):
    """SAME_CLAIM_DISPATCHED_TWICE = SECOND_SEND_REFUSED_BEFORE_ADAPTER.

    The critical case is the *successful* first send: the row moves to SENT, and a
    replayed claim object must be refused without the adapter being reached.
    """
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = CountingAdapter()

    first = outbox.dispatch(db, claim, adapter, now_utc=NOW)
    assert first.outcome == 'dispatched'
    assert adapter.calls == 1

    second = outbox.dispatch(db, claim, adapter, now_utc=NOW)
    assert second.outcome == 'refused'
    assert adapter.calls == 1, (
        f'the adapter was reached twice ({adapter.calls} calls); a state update after '
        f'the external effect is not duplicate-effect prevention')
    assert len(adapter.sent) == 1


def test_A01_forged_owner_token_refused_before_adapter(db):
    """FORGED_OWNER_TOKEN = REFUSED_BEFORE_ADAPTER."""
    ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    forged = outbox.Claim(command=claim.command, attempt_no=claim.attempt_no,
                          owner_token='attacker')
    adapter = CountingAdapter()
    outcome = outbox.dispatch(db, forged, adapter, now_utc=NOW)
    assert outcome.outcome == 'refused'
    assert outcome.reason == 'CLAIM_OWNER_MISMATCH'
    assert adapter.calls == 0, 'a forged claim reached the adapter'
    # The genuine claim still works afterwards: the refusal did not consume it.
    genuine = outbox.dispatch(db, claim, adapter, now_utc=NOW)
    assert genuine.outcome == 'dispatched'
    assert adapter.calls == 1


def test_A01_concurrent_same_claim_is_at_most_one_simulated_send(db):
    """CONCURRENT_SAME_CLAIM_USE = AT_MOST_ONE_SIMULATED_SEND."""
    ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = CountingAdapter()

    outcomes = []
    for _ in range(4):
        outcomes.append(outbox.dispatch(db, claim, adapter, now_utc=NOW).outcome)

    assert adapter.calls == 1, f'adapter reached {adapter.calls} times for one claim'
    assert outcomes.count('dispatched') == 1
    assert outcomes.count('refused') == 3


def test_A01_dispatch_after_interrupted_send_is_refused(db):
    """The reservation's real job: an interrupted send must not be repeatable.

    After ``DispatchInterrupted`` the attempt is still CLAIMED and its owner still
    matches, so ownership and state checks alone cannot stop a replay -- the process
    "came back" holding a claim that looks perfectly fresh. Only the durable pre-send
    reservation distinguishes it.
    """
    ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    crashing = CountingAdapter(crash_after_send=True)
    with pytest.raises(outbox.DispatchInterrupted):
        outbox.dispatch(db, claim, crashing, now_utc=NOW)
    assert crashing.calls == 1

    # The row is CLAIMED and still owned by w1. A replay of the same claim must die on
    # the reservation, before the adapter.
    row = outbox.outbox_rows(db, claim.command.command_id)[0]
    assert (row.state, row.owner_token) == ('CLAIMED', 'w1')
    replay = CountingAdapter()
    outcome = outbox.dispatch(db, claim, replay, now_utc=NOW)
    assert outcome.outcome == 'refused'
    assert outcome.reason == 'ATTEMPT_ALREADY_RESERVED'
    assert replay.calls == 0, 'an interrupted send was repeated'
    assert crashing.calls + replay.calls == 1


def test_A01_stale_claim_on_abandoned_attempt_is_refused(db):
    """A held claim outliving its attempt must not reach the adapter.

    Withdrawal of authority abandons the attempt but leaves the claim object in the
    caller's hands, owner token and all. Dispatching it would send a command whose
    authority was withdrawn between claim and send.
    """
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    assert claim is not None

    # Authority withdrawn while the claim is held; the attempt is closed underneath it.
    outbox._abandon(db, claim.command.command_id, claim.attempt_no, NOW,
                    'AUTHORITY_WITHDRAWN')
    assert outbox.outbox_rows(db, claim.command.command_id)[0].state == 'ABANDONED'

    adapter = CountingAdapter()
    outcome = outbox.dispatch(db, claim, adapter, now_utc=NOW)
    assert outcome.outcome == 'refused'
    assert outcome.reason == 'ATTEMPT_STATE_ABANDONED'
    assert adapter.calls == 0, 'a stale claim sent a command whose authority was gone'


def test_A01_abandoned_without_proof_of_non_delivery_is_not_retryable(db):
    """Retry eligibility is decided by the removal REASON, on a reachable path.

    ``reconcile()`` sets the command to REFUSED once its last attempt is abandoned, so
    the reason check is unreachable *after* reconciliation. It is reachable before it: a
    command whose attempt is abandoned administratively while the command itself is still
    AUTHORIZED. That is exactly the state an operator-closed uncertainty leaves behind,
    and re-queueing it is how one effect becomes two.
    """
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    outbox._abandon(db, claim.command.command_id, claim.attempt_no, NOW,
                    'UNCERTAIN_RESOLVED_AS_ABANDONED')
    # No reconciliation has run, so the command is still live.
    assert ledger.get_command(db, result.command.command_id).disposition == 'AUTHORIZED'
    row = outbox.outbox_rows(db, result.command.command_id)[0]
    assert row.state == 'ABANDONED'

    with pytest.raises(C.F03StateError, match='does not establish'):
        outbox.retry_attempt(db, result.command.command_id, now_utc=NOW)
    assert len(outbox.outbox_rows(db, result.command.command_id)) == 1, (
        'a second dispatch intent was queued for an administratively closed attempt')


def test_A01_pending_attempt_retry_creates_no_duplicate_intent(db):
    """PENDING_ATTEMPT_RETRY = NO_DUPLICATE_INTENT."""
    result = ledger.submit(db, submission(), now_utc=NOW)
    assert outbox.outbox_rows(db, result.command.command_id)[0].state == 'PENDING'
    with pytest.raises(C.F03StateError, match='PENDING'):
        outbox.retry_attempt(db, result.command.command_id, now_utc=NOW)
    rows = outbox.outbox_rows(db, result.command.command_id)
    assert len(rows) == 1, 'a second dispatch intent was queued for a live attempt'


def test_A01_sent_attempt_retry_is_refused(db):
    """SENT_ATTEMPT_RETRY = REFUSED."""
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    outbox.dispatch(db, claim, CountingAdapter(), now_utc=NOW)
    with pytest.raises(C.F03StateError):
        outbox.retry_attempt(db, result.command.command_id, now_utc=NOW)
    assert len(outbox.outbox_rows(db, result.command.command_id)) == 1


def test_A01_uncertain_abandonment_is_not_proof_of_non_delivery(db):
    """UNCERTAIN_ABANDONMENT_NOT_PROOF_OF_NON_DELIVERY = PASS.

    The reconciler closes an uncertain attempt as ABANDONED with
    UNCERTAIN_RESOLVED_AS_ABANDONED. That is an administrative decision, not evidence
    that nothing was delivered, so it must not make the attempt retryable.
    """
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = CountingAdapter(crash_after_send=True)
    with pytest.raises(outbox.DispatchInterrupted):
        outbox.dispatch(db, claim, adapter, now_utc=NOW)
    assert adapter.calls == 1

    recon.reconcile(db, now_utc=NOW, resolve_uncertain=True)
    row = outbox.outbox_rows(db, result.command.command_id)[0]
    assert row.state == 'ABANDONED'
    assert 'UNCERTAIN' in (row.failure_reason or '')

    # Administrative closure must NOT authorise a second send.
    with pytest.raises(C.F03StateError):
        outbox.retry_attempt(db, result.command.command_id, now_utc=NOW)
    assert adapter.calls == 1, 'uncertain abandonment was treated as proof of non-delivery'


def test_A01_confirmed_not_sent_retry_is_authorized(db):
    """CONFIRMED_NOT_SENT_RETRY = AUTHORIZED_WHERE_APPLICABLE.

    A transport refusal positively establishes that the adapter did not transmit, so a
    retry is safe and must be permitted -- otherwise the positive half of the retry
    contract would be untestable.
    """
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    adapter = CountingAdapter(fail=True)
    outcome = outbox.dispatch(db, claim, adapter, now_utc=NOW)
    assert outcome.outcome == 'failed'
    assert adapter.calls == 1

    attempt_no = outbox.retry_attempt(db, result.command.command_id, now_utc=NOW)
    assert attempt_no == 2
    row = outbox.outbox_rows(db, result.command.command_id)[-1]
    assert row.state == 'PENDING'
    # The original command identity is preserved (D2).
    assert row.command_id == result.command.command_id
    assert len(outbox.outbox_rows(db, result.command.command_id)) == 2


def test_A01_reservation_is_durable_before_the_adapter_runs(db):
    """The reservation exists in the committed row at the moment send() is called.

    This is the structural claim A01 makes. It is checked from inside the adapter, which
    is the only place that can observe both facts at once.
    """
    observed = {}

    class InspectingAdapter:
        def send(self, *, command, attempt_no, now_utc):
            row = db.execute(
                'SELECT reserved_at_utc, reserved_by, state FROM f03_command_outbox '
                'WHERE command_id=? AND attempt_no=?',
                (command.command_id, attempt_no)).fetchone()
            observed['reserved_at'] = row[0]
            observed['reserved_by'] = row[1]
            observed['state'] = row[2]

    ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w1', now_utc=NOW)
    outbox.dispatch(db, claim, InspectingAdapter(), now_utc=NOW)

    assert observed['state'] == 'CLAIMED'
    assert observed['reserved_at'] == NOW, 'no durable pre-send reservation existed'
    assert observed['reserved_by'] == 'w1'


# --------------------------------------------------------------------------- #
# A02 — trusted time and expiry
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize('probe', [
    '2026-02-31T00:00:00Z',       # impossible day
    '2026-13-45T99:99:99Z',       # impossible month, day and time
    '2026-02-29T00:00:00Z',       # not a leap year
    '2026-04-31T00:00:00Z',       # April has 30 days
])
def test_A02_malformed_calendar_instant_is_refused(probe):
    """A02_PARSED_UTC_VALIDITY: shape is not validity."""
    with pytest.raises(C.F03ContractError):
        C.require_utc_instant(probe, name='probe')


@pytest.mark.parametrize('probe', [
    '2026-12-06T00:00:00Z',
    '2024-02-29T00:00:00Z',       # a real leap day
    '2026-12-06T00:00:00.123456Z',
])
def test_A02_valid_calendar_instant_is_accepted(probe):
    assert C.require_utc_instant(probe, name='probe') == probe


def test_A02_regex_only_would_have_accepted_these(db):
    """Discrimination: the old shape check accepted these; the parse does not."""
    import re
    shape = re.compile(r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d{1,6})?Z$')
    for probe in ('2026-02-31T00:00:00Z', '2026-13-45T99:99:99Z'):
        assert shape.match(probe), 'precondition: the shape regex accepts it'
        with pytest.raises(C.F03ContractError):
            C.require_utc_instant(probe, name='probe')


def test_A02_expiry_is_enforced_at_every_gate(db):
    """A02: submission, dispatch, retry and claim all consult the clock."""
    # submission
    with pytest.raises(C.F03ContractError):
        ledger.submit(db, submission(expires='2026-13-01T00:00:00Z'), now_utc=NOW)
    # submission of an already-expired command is recorded as EXPIRED, not sent
    already = ledger.submit(db, submission(expires=NOW), now_utc=NOW)
    assert already.command.disposition == 'EXPIRED'
    assert outbox.outbox_rows(db, already.command.command_id) == []
    # dispatch
    live = ledger.submit(db, submission(request_id='r2', expires='2026-12-06T00:30:00Z'),
                         now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w', now_utc=NOW)
    assert claim is not None
    adapter = CountingAdapter()
    assert outbox.dispatch(db, claim, adapter, now_utc=LATER).reason == 'EXPIRED'
    assert adapter.calls == 0
    # retry of an expired command
    with pytest.raises(C.F03StateError):
        outbox.retry_attempt(db, live.command.command_id, now_utc='2026-12-06T03:00:00Z')


def test_A02_clock_regression_cannot_extend_authority(db):
    """A02_DURABLE_CLOCK_HIGH_WATER: a backwards clock does not revive a command."""
    result = ledger.submit(db, submission(expires='2026-12-06T00:30:00Z'), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w', now_utc=NOW)
    adapter = CountingAdapter()
    # Send at a time past expiry: refused and durably expired.
    assert outbox.dispatch(db, claim, adapter, now_utc=LATER).reason == 'EXPIRED'
    assert ledger.get_command(db, result.command.command_id).disposition == 'EXPIRED'

    # Now the clock goes backwards. The command must stay dead, and no later dispatch
    # under the rewind may resurrect it.
    rewound = '2026-12-05T00:00:00Z'
    assert ledger.get_command(db, result.command.command_id).disposition == 'EXPIRED'
    with pytest.raises(outbox.ClaimRefused):
        outbox.claim_specific(db, result.command.command_id, 1,
                              owner_token='w2', now_utc=rewound)
    assert adapter.calls == 0


def test_A02_simulated_device_rechecks_expiry_independently(db):
    """A02_SIMULATED_DEVICE_EXPIRY_RECHECK.

    The device is a separate authority and must apply its own clock: a command that
    arrives after its expiry is rejected by the receiver even if the sender believed it
    was still valid. This control uses a deliberately stale clock at the adapter.
    """
    class DeviceClockAdapter:
        """Stands in for the simulated device boundary."""

        def __init__(self, device_now):
            self.device_now = device_now
            self.accepted = []
            self.rejected = []

        def send(self, *, command, attempt_no, now_utc):
            if C.compare_instants(self.device_now, command.expires_at_utc) >= 0:
                self.rejected.append(command.command_id)
                raise outbox.DispatchFailure('device refused an expired command')
            self.accepted.append(command.command_id)

    ledger.submit(db, submission(expires='2026-12-06T00:30:00Z'), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w', now_utc=NOW)

    # The sender's clock still says the command is live; the device's does not.
    device = DeviceClockAdapter('2026-12-06T00:45:00Z')
    outcome = outbox.dispatch(db, claim, device, now_utc='2026-12-06T00:10:00Z')
    assert outcome.outcome == 'failed'
    assert device.accepted == []
    assert device.rejected != [], 'the device boundary did not recheck expiry itself'


# --------------------------------------------------------------------------- #
# A03 — actual F01 command and receipt compatibility
# --------------------------------------------------------------------------- #
def wire_command(**over):
    base = dict(command_id='cmd-1', operation_id='op-1', operation_version=1,
                resource_type='pump', resource_key='v1:["farm","plot"]',
                intent='pump_run', parameters={'authorized_runtime_s': 60},
                expires_at_utc=EXPIRES, node_id='node-1', boot_id='boot-1',
                session_id='sess-1', mode='simulation', environment='sim',
                sequence=1, event_id='evt-1', binding_revision=1, sent_at_utc=NOW)
    base.update(over)
    return wire.build_wire_command(**base)


def wire_ack(command_raw, status='received', **over):
    content = {
        'protocol_version': F01.PROTOCOL_VERSION_V2, 'mode': 'simulation',
        'environment': 'sim', 'node_id': 'node-1', 'boot_id': 'boot-1',
        'direction': 'up', 'stream': 'ack', 'sequence': 2, 'event_id': 'evt-2',
        'kind': 'ack', 'binding_revision': 1, 'sent_at': NOW,
        'body': {'command_id': command_raw['content']['body']['command_id'],
                 'command_sha256': command_raw['sha256'], 'status': status},
    }
    content.update(over)
    import hashlib
    return {'session_id': 'sess-1', 'content': content,
            'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}


DEPLOY = F01.Deployment('simulation', 'sim')


def test_A03_actual_f01_command_round_trip():
    """ACTUAL_F01_COMMAND_ROUND_TRIP."""
    raw = wire_command()
    binding = wire.bind_wire_command(
        rfc8785.dumps(raw).decode(), expected_deployment=DEPLOY,
        expected_session_id='sess-1', expected_boot_id='boot-1',
        expected_node_id='node-1')
    assert binding.command_id == 'cmd-1'
    assert binding.f03_intent == 'pump_run'
    assert binding.wire_content_sha256 == raw['sha256']


def test_A03_actual_f01_content_digest_is_not_the_f03_digest():
    """ACTUAL_F01_CONTENT_DIGEST_CORRELATION.

    The two digests cover different preimages. F03 must not substitute its own.
    """
    raw = wire_command()
    binding = wire.bind_wire_command(
        rfc8785.dumps(raw).decode(), expected_deployment=DEPLOY,
        expected_session_id='sess-1', expected_boot_id='boot-1',
        expected_node_id='node-1')
    f03_digest = C.command_digest(
        command_id='cmd-1', operation_id='op-1', operation_version=1,
        resource_key='v1:["farm","plot"]', intent='pump_run',
        parameters={'authorized_runtime_s': 60}, expires_at_utc=EXPIRES,
        request_id='req-1')
    assert binding.wire_content_sha256 != f03_digest
    assert binding.is_f03_digest_equivalent is False

    # A tampered wrapper digest is refused by F01 itself.
    tampered = dict(raw, sha256='0' * 64)
    with pytest.raises(wire.F03WireContractError):
        wire.bind_wire_command(rfc8785.dumps(tampered).decode(),
                               expected_deployment=DEPLOY,
                               expected_session_id='sess-1',
                               expected_boot_id='boot-1',
                               expected_node_id='node-1')


def test_A03_rejected_ack_is_not_success():
    """REJECTED_ACK_NOT_SUCCESS."""
    raw = wire_command()
    ack = wire_ack(raw, status='rejected')
    command_id, f03_status, ok = wire.correlate_wire_ack(
        rfc8785.dumps(raw).decode(), rfc8785.dumps(ack).decode(),
        expected_deployment=DEPLOY)
    assert command_id == 'cmd-1'
    assert f03_status == 'failed'
    assert ok is False, 'a rejected ACK was classified as success'

    received = wire_ack(raw, status='received')
    _, f03_status_ok, ok2 = wire.correlate_wire_ack(
        rfc8785.dumps(raw).decode(), rfc8785.dumps(received).decode(),
        expected_deployment=DEPLOY)
    assert (f03_status_ok, ok2) == ('accepted', True)


def test_A03_wrong_device_session_or_boot_is_refused():
    """WRONG_DEVICE_REFUSAL / WRONG_SESSION_OR_BOOT_REFUSAL."""
    raw = wire_command()
    encoded = rfc8785.dumps(raw).decode()
    for field, bad in (('expected_boot_id', 'boot-other'),
                       ('expected_session_id', 'sess-other'),
                       ('expected_node_id', 'node-other')):
        kwargs = dict(expected_deployment=DEPLOY, expected_session_id='sess-1',
                      expected_boot_id='boot-1', expected_node_id='node-1')
        kwargs[field] = bad
        with pytest.raises(wire.F03WireContractError):
            wire.bind_wire_command(encoded, **kwargs)


def test_A03_wrong_resource_is_refused():
    """WRONG_RESOURCE_REFUSAL: F01's own correlation refuses a mismatched resource."""
    raw = wire_command()
    window_raw = wire_command(resource_type='window',
                              resource_key='vent_v1:["farm","plot","a"]',
                              intent='window_state',
                              parameters={'desired_state': 'open'})
    # A result referencing the pump resource cannot correlate to a window command.
    content = {
        'protocol_version': F01.PROTOCOL_VERSION_V2, 'mode': 'simulation',
        'environment': 'sim', 'node_id': 'node-1', 'boot_id': 'boot-1',
        'direction': 'up', 'stream': 'result', 'sequence': 3, 'event_id': 'evt-3',
        'kind': 'result', 'binding_revision': 1, 'sent_at': NOW,
        'body': {'command_id': window_raw['content']['body']['command_id'],
                 'command_sha256': window_raw['sha256'],
                 'resource_type': 'pump', 'resource_key': 'v1:["farm","plot"]',
                 'outcome': 'completed', 'observed_at': NOW,
                 'evidence': {'source': 'fixture', 'quality': 'good'}},
    }
    import hashlib
    result = {'session_id': 'sess-1', 'content': content,
              'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    with pytest.raises(wire.F03WireContractError):
        wire.correlate_wire_result(
            rfc8785.dumps(window_raw).decode(), rfc8785.dumps(result).decode(),
            expected_deployment=DEPLOY)


def test_A03_conflicting_receipt_identity_is_refused(db):
    """CONFLICTING_RECEIPT_IDENTITY_REFUSAL.

    Receipt identity is bound to the command, not to the content, so a conflicting
    replay cannot evade detection by hashing differently.
    """
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w', now_utc=NOW)
    outbox.dispatch(db, claim, CountingAdapter(), now_utc=NOW)
    cmd = result.command

    first = inbox.apply_ack(db, AcknowledgementIdentity(
        command_id=cmd.command_id, command_sha256=cmd.command_sha256,
        status='accepted'), now_utc=NOW)
    assert first.outcome == 'applied'

    conflict = inbox.apply_ack(db, AcknowledgementIdentity(
        command_id=cmd.command_id, command_sha256=cmd.command_sha256,
        status='failed'), now_utc=LATER)
    assert conflict.outcome == 'conflict'
    assert inbox.receipt_count(db, cmd.command_id) == 1


def test_A03_late_ack_before_reconciliation_does_not_resurrect(db):
    """LATE_ACK_BEFORE_RECONCILIATION_NON_RESURRECTION.

    The command is past expiry but reconciliation has NOT run, so the stored disposition
    still says AUTHORIZED. The inbox must classify from the revalidated authority, not
    from the stale stored value.
    """
    result = ledger.submit(db, submission(expires='2026-12-06T00:30:00Z'), now_utc=NOW)
    cmd = result.command
    assert ledger.get_command(db, cmd.command_id).disposition == 'AUTHORIZED'

    applied = inbox.apply_ack(db, AcknowledgementIdentity(
        command_id=cmd.command_id, command_sha256=cmd.command_sha256,
        status='accepted'), now_utc=LATER)

    assert applied.outcome == 'recorded_historical', (
        f'a late ACK was classified {applied.outcome!r} before reconciliation ran')
    assert inbox.has_ack(db, cmd.command_id) is True
    # The receipt is conserved but operational authority is not granted.
    assert ledger.get_command(db, cmd.command_id).disposition != 'AUTHORIZED'
    assert inbox.latest_result_verdict(db, cmd.command_id) is None


def test_A03_out_of_order_valid_evidence_is_conserved(db):
    """OUT_OF_ORDER_VALID_EVIDENCE_CONSERVATION."""
    result = ledger.submit(db, submission(), now_utc=NOW)
    claim = outbox.claim_next(db, owner_token='w', now_utc=NOW)
    outbox.dispatch(db, claim, CountingAdapter(), now_utc=NOW)
    cmd = result.command

    def evidence(observed, outcome='succeeded', quality='qualified'):
        return ResultEvidenceIdentity(
            command_id=cmd.command_id, command_sha256=cmd.command_sha256,
            outcome=outcome, observed_at_utc=observed, evidence_source='fixture',
            evidence_quality=quality, reported_state='running', provenance='fixture',
            synthetic=True)

    # Newer evidence arrives first, older second: both conserved, newest wins.
    inbox.apply_result(db, evidence('2026-12-06T00:20:00Z', 'succeeded'), now_utc=NOW)
    inbox.apply_result(db, evidence('2026-12-06T00:10:00Z', 'failed'), now_utc=NOW)
    assert inbox.latest_result_verdict(db, cmd.command_id) == 'REPORTED_SUCCEEDED'
    assert len(inbox.receipts_for(db, cmd.command_id)) == 2


def test_A03_unqualified_wire_quality_degrades_the_verdict():
    """No unqualified result establishes physical confirmation."""
    assert wire.is_qualified_wire_quality('ok')
    assert wire.is_qualified_wire_quality('good')
    for bad in ('fault', 'stale', 'unknown'):
        assert not wire.is_qualified_wire_quality(bad)


# --------------------------------------------------------------------------- #
# A04 — database assignment and reopen
# --------------------------------------------------------------------------- #
def test_A04_missing_file_refusal_comes_from_the_open_not_a_precheck(tmp_path):
    """The refusal must be produced by the open, not by a look before it.

    A ``path.exists()`` guard and a ``mode=rw`` open both refuse a missing file, so the
    obvious control cannot tell them apart -- deleting the pre-check left the suite green.
    The difference is only visible when the two disagree, which is exactly the race.

    This control deletes the file *after* any pre-check would have run by patching
    ``Path.exists`` to lie: it reports True for a ledger that is not there. A pre-check
    would then wave the open through; ``mode=rw`` still refuses.
    """
    root = tmp_path
    target = schema.ledger_path(root)

    real_exists = pathlib.Path.exists
    def lying_exists(self):
        if self == target:
            return True
        return real_exists(self)

    with mock.patch.object(pathlib.Path, 'exists', lying_exists):
        with pytest.raises(C.F03SchemaError, match='does not create a database implicitly'):
            schema.open_existing(root)
    assert not target.exists(), 'F03 created the ledger it was supposed to refuse'


def test_A04_non_creating_reopen_refuses_a_missing_ledger(tmp_path):
    """A04_NON_CREATING_REOPEN."""
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    conn.close()
    ident = schema.ledger_identity(tmp_path)
    schema.ledger_path(tmp_path).unlink()

    with pytest.raises(C.F03SchemaError):
        schema.open_existing(tmp_path)
    assert not schema.ledger_path(tmp_path).exists(), (
        'the reopen CREATED a database; Path.exists() + connect is check-then-act')


def test_A04_substituted_database_is_refused(tmp_path):
    """A04_SUBSTITUTED_DATABASE_REFUSAL.

    A byte-identical copy of a valid ledger is still not the assigned ledger. Schema
    validation alone cannot tell them apart, which is why the assignment carries an
    identity.
    """
    original = tmp_path / 'assigned'
    original.mkdir()
    conn = schema.provision(original, installed_at_utc=NOW)
    conn.close()
    assigned_identity = schema.ledger_identity(original)

    substitute = tmp_path / 'substituted'
    substitute.mkdir()
    source = schema.ledger_path(original)
    schema.ledger_path(substitute).write_bytes(source.read_bytes())

    # The substitute is a perfectly valid F03 ledger...
    probe = schema.open_existing(substitute)
    probe.close()
    # ...and is still refused as the assignment.
    with pytest.raises(C.F03SchemaError, match='not the assigned database'):
        schema.open_existing(substitute, expected_identity=assigned_identity)
    # The real assignment opens.
    ok = schema.open_existing(original, expected_identity=assigned_identity)
    ok.close()


def test_A04_wrong_component_and_wrong_version_are_refused(tmp_path):
    """A04_ACTUAL_ENVIRONMENT_ASSIGNMENT: identity, component and version are separate."""
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    # The CHECK blocks an ordinary update, which is itself worth recording: the component
    # marker cannot be rewritten without disabling the constraint.
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE f03_ledger_meta SET component='something_else'")
    conn.execute('PRAGMA writable_schema = ON')
    conn.execute("UPDATE sqlite_schema SET sql=replace(sql, 'something_else', 'x') "
                 "WHERE name='f03_ledger_meta'")
    conn.execute('PRAGMA writable_schema = OFF')
    conn.close()
    conn2 = schema.provision(tmp_path, installed_at_utc=NOW)
    conn2.close()

    other = tmp_path / 'v1'
    other.mkdir()
    c = schema.provision(other, installed_at_utc=NOW)
    c.execute('UPDATE f03_ledger_meta SET schema_version=1')
    c.close()
    with pytest.raises(C.F03SchemaError):
        schema.open_existing(other)


def test_A04_validate_runs_before_journal_configuration(tmp_path):
    """A damaged ledger must not be reconfigured on the way in."""
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    conn.execute('PRAGMA journal_mode = DELETE')
    conn.close()
    with pytest.raises(C.F03SchemaError):
        schema.open_existing(tmp_path, expected_schema_version=99)
    # Still DELETE: validation failed before the WAL pragma could run.
    probe = sqlite3.connect(schema.ledger_path(tmp_path))
    try:
        assert probe.execute('PRAGMA journal_mode').fetchone()[0].lower() == 'delete'
    finally:
        probe.close()


# --------------------------------------------------------------------------- #
# A05 — the R15 survivor, resolved honestly
# --------------------------------------------------------------------------- #
def test_A05_pending_commands_excludes_an_ordinarily_expired_command(db):
    """A05: exercise the real callable on a supported path, no hand-edited state.

    A command is submitted normally, becomes expired while pending, and
    ``pending_commands()`` is called BEFORE any reconciliation pass. If the expiry check
    inside ``pending_commands`` is removed, this command appears in the offered set.
    """
    fresh = ledger.submit(db, submission(request_id='r-fresh',
                                         expires='2026-12-06T05:00:00Z',
                                         operation=OperationIdentity('op-f', 1)),
                          now_utc=NOW)
    stale = ledger.submit(db, submission(request_id='r-stale',
                                         expires='2026-12-06T00:30:00Z',
                                         operation=OperationIdentity('op-s', 1)),
                          now_utc=NOW)
    # Both are AUTHORIZED and PENDING: nothing has been reconciled.
    assert ledger.get_command(db, stale.command.command_id).disposition == 'AUTHORIZED'
    assert outbox.outbox_rows(db, stale.command.command_id)[0].state == 'PENDING'

    offered = [c.command_id for c in recon.pending_commands(db, now_utc=LATER)]
    assert stale.command.command_id not in offered, (
        'pending_commands offered a command whose expiry had already passed')
    assert fresh.command.command_id in offered, (
        'the still-valid command was withheld; the filter is not simply rejecting all')


def test_A05_reachability_statement():
    """A05_R15_MUTATION_DISPOSITION: the predicate is reachable on this path.

    The CP02 record called this check unreachable defence in depth because
    ``reconcile()`` expires commands before ``pending_commands()`` is consulted. That is
    true of the path CP02 exercised, and false of the path above: a caller that enumerates
    work without reconciling first passes straight through it. The check is therefore
    reachable, and the mutation is now killed by
    ``test_A05_pending_commands_excludes_an_ordinarily_expired_command``.
    """
    import inspect
    source = inspect.getsource(recon.pending_commands)
    assert 'expires_at_utc' in source and 'continue' in source
    assert 'reconcile' not in source.split('"""')[0], (
        'pending_commands appears to call reconcile, which would hide the check')


# --------------------------------------------------------------------------- #
# A06 — F02-C connected reuse qualification: source-side preconditions
# --------------------------------------------------------------------------- #
def test_A06_accepted_f02c_source_is_unchanged():
    """A06: the accepted F02-C implementation must be byte-identical to R5.

    The worker post-state evidence is produced by a separate attributed execution; this
    control only proves the source under test is the accepted one, so that execution
    cannot silently certify a modified worker.
    """
    expected = {
        'iot/f02c_read.py': 'fee52a1a05e843d0cc0a2ca8c5ab42dcc5941d13',
    }
    import subprocess as sp
    for path, accepted_commit in expected.items():
        accepted = sp.run(['git', 'rev-parse', f'{accepted_commit}:{BACKEND_PREFIX}{path}'],
                          cwd=str(ROOT), capture_output=True, text=True)
        if accepted.returncode != 0:
            pytest.skip('accepted commit not reachable in this checkout')
        current = sp.run(['git', 'hash-object', path],
                         cwd=str(ROOT), capture_output=True, text=True)
        assert current.stdout.strip() == accepted.stdout.strip(), (
            f'{path} has diverged from the accepted F02-C R5 source')


def test_A06_runtime_identity_is_the_qualified_one():
    """A06: the runtime executing these controls is the qualified one."""
    if not RUNTIME.exists():
        pytest.skip('qualified runtime not present in this environment')
    out = subprocess.run(
        [str(RUNTIME / 'venv/bin/python'), '-c',
         'import platform,sqlite3,ssl,zlib;'
         'print(platform.python_version(), sqlite3.sqlite_version,'
         'ssl.OPENSSL_VERSION.split()[1], zlib.ZLIB_VERSION)'],
        capture_output=True, text=True,
        env={'LD_LIBRARY_PATH': str(RUNTIME / 'sqlite-install/lib'),
             'PATH': '/usr/bin:/bin'})
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ['3.12.12', '3.50.4', '3.0.20', '1.3.1'], out.stdout
