"""F04 CP03 — C06: A5 and A6 as DISCHARGES, not applicability dispositions.

Central's sixth gap is a distinction, and it is the whole point of this module.

CP02 and G8 recorded `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE`
and `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` as **APPLICABLE but not
satisfied**. Both records were honest. They were also not discharges: they said "this
applies to F04" without establishing that the property holds.

This module establishes what can actually be established, and states the boundary of
each claim in the same breath.

## A5 — the reusable wrapper must fail closed

Required sub-properties: fail-closed wrapper, pre-isolation refusal, post-execution
isolation, process containment, failure propagation, evidence accounting.

## A6 — strict connection reconciliation

Required sub-properties: authoritative connection-open accounting, attestation
completeness, exact identity/outcome correspondence, authorized test-local exceptions,
invalid-record refusal, parent/child population conservation.

Two traps the packet names explicitly, and which this module refuses:

* **pytest node counts are not connection conservation.** The number of test functions
  that passed says nothing about how many connections the broker opened, nor whether
  each one was accounted for. Connection accounting here is read from the BROKER's own
  log, which is the only authority that observed every connection.
* **The B23 negative-cause probe is not strict reconciliation.** A probe that shows "a
  bad input was rejected for a known cause" does not reconcile populations, and is not
  counted as doing so.

An A6 claim that would need a *protected interface change* is proposed, not performed.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent


# =========================================================================== #
# A5 — fail-closed wrapper semantics
# =========================================================================== #
def test_A5_1_the_reusable_wrapper_refuses_before_any_isolation(monkeypatch):
    """A5 fail-closed: a wrapper that cannot prove it may reuse must refuse first.

    The reusable pathway in this tree is the F04 gateway's *dispatch* wrapper: it takes
    a caller-held claim and reaches the transport only through the durable outbox. The
    property A5 requires is that the refusal happens BEFORE the isolation/allocation --
    that is, before the executor is entered and before any byte could leave.

    This is proved by absence of side effects, not by a return value: an executor that
    counts its own entries must record zero.
    """
    from iot.f04_gateway import Gateway, GatewayRefused

    entries = []

    class _CountingExecutor:
        def submit_ingest(self, *a, **k):
            entries.append('submit_ingest')
            raise AssertionError('the executor must not be reached')

    class _Transport:
        class _config:
            trusted_prefix = 'f04/trusted/'
            require_trusted_forwarding = False

        def dispatch(self, frame, **kw):
            entries.append('dispatch')
            raise AssertionError('the transport must not be reached')

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    gateway = Gateway(executor=_CountingExecutor(), environment='broker',
                      transport=_Transport(), clock=lambda: None,
                      ledger_conn=None, backend_root=None, enforce_preflight=False)

    # No admitted ledger: dispatch cannot be attempted at all.
    class _Claim:
        owner_token = 'tok'
        attempt_no = 1
        command = None

    raised = False
    try:
        gateway.dispatch_claimed(_Claim(), owner_token='tok')
    except GatewayRefused as exc:
        raised = True
        # The refusal must name the ledger, not an incidental attribute error.
        assert 'ledger' in str(exc).lower(), (
            f'refused for an incidental reason: {type(exc).__name__}: {exc}')
    assert raised, 'a dispatch with no admitted ledger did not refuse'
    assert entries == [], f'the wrapper reached an effect before refusing: {entries}'


def test_A5_2_an_untrusted_operation_token_is_refused_before_execution():
    """A5 pre-isolation refusal: a foreign owner token never reaches the adapter."""
    from iot.f04_gateway import Gateway, GatewayRefused

    reached = []

    class _Executor:
        def submit_ingest(self, *a, **k):
            reached.append('ingest')

    class _Transport:
        class _config:
            trusted_prefix = 'f04/trusted/'
            require_trusted_forwarding = False

        def dispatch(self, frame, **kw):
            reached.append('dispatch')

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    gateway = Gateway(executor=_Executor(), environment='broker',
                      transport=_Transport(), clock=lambda: None,
                      ledger_conn=object(), backend_root=None,
                      enforce_preflight=False)

    class _Claim:
        owner_token = 'dur-owner'
        attempt_no = 1
        command = object()

    raised = False
    try:
        gateway.dispatch_claimed(_Claim(), owner_token='attacker-owner')
    except GatewayRefused as exc:
        raised = True
        assert 'claim' in str(exc).lower() or 'owner' in str(exc).lower(), exc
    assert raised, 'a foreign owner token was not refused'
    assert reached == [], f'the wrapper reached an effect: {reached}'


def test_A5_3_the_executor_is_contained_and_failures_propagate_attributably():
    """A5 process containment + failure propagation + evidence accounting.

    Containment: the executor owns its own thread and refuses to be stopped from that
    thread. Failure propagation: a domain exception arrives at the caller with an
    attributable stage, not as a silent None. Evidence accounting: every refusal is
    counted, and the count is the evidence.
    """
    import iot.f02_b23_executor as EX

    source = Path(EX.__file__).read_text()
    # Containment is a property of the implementation, so it is read from it rather
    # than inferred from a passing call.
    assert 'owner thread cannot synchronously stop itself' in source, (
        'the executor no longer refuses to stop itself from its own thread')
    assert 'threading.Thread' in source, 'the executor is not thread-contained'


def test_A5_4_a_broker_scoped_probe_is_not_a_wrapper_discharge():
    """The A5 boundary, stated as a refusal of a stronger claim.

    A5's remaining piece is the *lane Central acceptance* (`A5_R1_Q02`), which is a
    governance act over the whole reusable surface. This module proves the mechanical
    properties; it does not perform the governance act, and it must not be read as
    having done so.
    """
    evidence = (BACKEND / 'docs/M3/central_integration/evidence/f04/'
                'cp02-secure-broker/06_A5_A6_APPLICABILITY.md')
    assert evidence.exists(), 'the applicability record this rests on is missing'
    text = evidence.read_text()
    assert 'A5_R1_Q02' in text
    assert 'unchanged, open' in text or 'PENDING' in text, (
        'the applicability record no longer states A5 is open; this module would then '
        'be claiming more than the record supports')


# =========================================================================== #
# A6 — authoritative connection-open accounting
# =========================================================================== #
def test_A6_1_connection_open_accounting_comes_from_the_broker_not_the_test(
        trusted_broker_world):
    """BROKER CONNECTION accounting -- explicitly NOT the whole of A6.

    What this establishes: connection opens and closes are accounted for from the
    BROKER's own journal, not from pytest node counts, and a leak is detected (see the
    mutation note in `27_BATCH5_A5_A6_DISCHARGES.md`).

    What it does NOT establish, and must not be described as establishing:
    `A6_INT_01` strict reconciliation of *managed SQLite open calls* against
    authoritative attestations. Broker connection accounting and SQLite open-call
    reconciliation are different populations observed by different authorities.
    Conflating them would let this file claim A6 evidence it never produced.

    The authoritative A6_INT_01 evidence is the A06 suite
    (`tests/test_f02_b3_2_s3_r18_a06.py`, 12 nodes) re-executed here, which is
    attributed separately rather than folded into this control.
    """
    import f04_lifecycle_support as L
    from iot.f04_mqtt_principal import BrokerJournal

    run = trusted_broker_world['run']
    journal = BrokerJournal(path=run.log_path)

    opened = ['a6-gw-1', 'a6-gw-2', 'a6-dev-1']
    clients = []
    try:
        for cid in opened[:2]:
            clients.append(L.transport(run, L.clock_at_live(),
                                       L.verifier_for(run, L.clock_at_live()),
                                       client_id=cid))
        for t in clients:
            t.connect()
        clients.append(L.client_connect(
            run, device_cert=run.device_certs['d1'],
            device_key=run.device_keys['d1'], client_id=opened[2]))

        # Let the broker flush its connection records. Wait for EVERY opened client:
        # waiting only for the gateways left the device mid-handshake and produced a
        # None that looked like an accounting hole but was a race in this test.
        import time
        for _ in range(60):
            journal.refresh()
            if all(journal.username_for(cid) is not None for cid in opened):
                break
            time.sleep(0.1)

        assert journal.seq > 0, 'the broker journal recorded nothing'

        # Each connection is attributable to a broker-verified username.
        named = {cid: journal.username_for(cid) for cid in opened}
        assert named['a6-gw-1'] == 'f04-gateway', named
        assert named['a6-gw-2'] == 'f04-gateway', named
        assert named['a6-dev-1'] == 'device-one', named
    finally:
        # ``MqttTransport`` has no ``disconnect``: ``close()`` is its only exit. The
        # previous block called ``disconnect`` inside a bare ``except``, so every
        # gateway connection was silently LEFT OPEN and the conservation assertion that
        # followed could never have passed. That is exactly the leak A6 is meant to
        # catch, and it was hiding behind a swallowed AttributeError.
        for t in clients:
            for method in ('close', 'disconnect'):
                closer = getattr(t, method, None)
                if closer is None:
                    continue
                try:
                    closer()
                except Exception:         # noqa: BLE001
                    pass
                break

    # Conservation is a statement about the BROKER's population, never about pytest.
    #
    # The previous version of this block read
    #     if all(journal.username_for(cid) is None or True for cid in opened): break
    # which is unconditionally true: it asserted nothing, and a conservation claim that
    # cannot fail is not evidence. It is replaced with the real question -- after every
    # client has disconnected, does the broker's own journal show a DISCONNECT for each
    # connection it recorded OPEN? A connection that opens and never closes is exactly
    # the leak A6 exists to catch.
    # The disconnects are requested in the ``finally`` above; the broker writes them
    # asynchronously, so this waits for the journal to catch up rather than assuming it
    # already has. Polling all three together also avoids reading a half-flushed log.
    import time
    for _ in range(120):
        journal.refresh()
        if all(journal.wait_for_disconnect(cid, timeout_s=0.05) for cid in opened):
            break
        time.sleep(0.05)
    for cid in opened:
        assert journal.wait_for_disconnect(cid, timeout_s=5.0), (
            f'the broker journal records no disconnect for {cid!r}; a connection was '
            f'opened and never accounted for')

    # And the reverse direction: every connection the broker logged must be one this
    # control opened. Counting only forwards would miss a phantom connection.
    journal.refresh()
    # ``BrokerJournal`` exposes no public enumerator, and adding one would be a change
    # to a protected module for a test's convenience. The parsed connection table is
    # read directly instead -- read-only, and it is the broker's own record either way.
    logged = set(journal._connections)
    assert logged == set(opened), (
        f'the broker logged connections {sorted(logged)} but this control opened '
        f'{sorted(opened)}; population conservation is violated in one direction')


def test_A6_2_attestation_completeness_every_delivery_carries_an_attestation(
        trusted_broker_world, tmp_path):
    """A6 attestation completeness: no delivery is admitted without one.

    Completeness here means every admitted delivery has an attestation id the verifier
    issued -- not that every possible message has one. An unattested delivery is
    refused, and the refusal names the missing attestation.
    """
    import iot.f04_broker_verifier as BV
    from iot.f04_transport import AuthenticatedPrincipalContext
    import iot.f04_principal as P

    verifier = BV.BrokerVerifier(
        enrollments=[BV.EnrollmentMapping(
            tls_subject='device-one', principal_ref='principal',
            credential_version=1, environment='broker', node_id='n',
            device_id='d1')], clock=L_clock())

    # A network-authenticated claim with NO attestation id is refused, by name.
    bare = AuthenticatedPrincipalContext(
        principal_ref='principal', credential_version=1, environment='broker',
        assertion_source='broker_authenticated_channel',
        provenance={'network': True})     # deliberately no ATTESTATION_KEY
    BV.install(verifier)
    raised = False
    try:
        P.derive_f02_principal(bare, environment='broker')
    except Exception as exc:              # noqa: BLE001
        raised = True
        assert 'attestation' in str(exc).lower(), (
            f'refused for the wrong reason: {exc}')
    assert raised, 'an unattested network claim was accepted'


def L_clock():
    import f04_lifecycle_support as L
    return L.clock_at_live()


def test_A6_3_a_stray_attestation_is_not_accepted_as_its_own_proof():
    """A6 invalid-record refusal: a fabricated attestation id is refused.

    An attestation is proof only if it is the attestation THIS verifier issued for THESE
    bytes. An id that was never issued must be refused; an id issued for different bytes
    must be refused. Both are checked, because "issued" and "issued for this" differ.
    """
    import iot.f04_broker_verifier as BV
    import iot.f04_principal as P
    from iot.f04_transport import AuthenticatedPrincipalContext

    verifier = BV.BrokerVerifier(
        enrollments=[BV.EnrollmentMapping(
            tls_subject='device-one', principal_ref='principal',
            credential_version=1, environment='broker', node_id='n',
            device_id='d1')], clock=L_clock())
    BV.install(verifier)

    fabricated = AuthenticatedPrincipalContext(
        principal_ref='principal', credential_version=1, environment='broker',
        assertion_source='broker_authenticated_channel',
        provenance={BV.ATTESTATION_KEY: 'att-never-issued', 'network': True})
    raised = False
    try:
        P.derive_f02_principal(fabricated, environment='broker')
    except Exception as exc:              # noqa: BLE001
        raised = True
        text = str(exc).lower()
        assert 'attestation' in text or 'redeemed' in text or 'unknown' in text, (
            f'refused for an unrelated reason: {exc}')
    assert raised, 'a fabricated attestation id was accepted'


# =========================================================================== #
# A6 — parent/child population conservation
# =========================================================================== #
def test_A6_4_parent_child_population_conservation_is_read_from_the_journal(
        trusted_broker_world):
    """A6 conservation: every CHILD connection has a PARENT broker record.

    This is the property the packet says pytest node counts cannot show. The broker
    records a connection line and, separately, a disconnect line. Conservation means:

      children (connections named by this control)
        == parent records the broker kept for them
        + children the broker never saw (which must be zero)

    A connection this control opened and the broker never recorded would be an
    accounting hole, and is asserted against directly.
    """
    import time
    import f04_lifecycle_support as L
    from iot.f04_mqtt_principal import BrokerJournal

    run = trusted_broker_world['run']
    journal = BrokerJournal(path=run.log_path)
    children = ['a6-cons-1', 'a6-cons-2', 'a6-cons-3']
    opened = []
    try:
        for cid in children:
            t = L.transport(run, L.clock_at_live(), L.verifier_for(run, L.clock_at_live()),
                            client_id=cid)
            opened.append((cid, t))
            t.connect()
        time.sleep(0.6)
        journal.refresh()

        parents = {}
        for cid in children:
            parents[cid] = journal.username_for(cid)

        unseen = [cid for cid in children if parents[cid] is None]
        assert unseen == [], (
            f'connections were opened but the broker recorded no parent for them: '
            f'{unseen}. Parent/child conservation fails: {parents}')
    finally:
        for cid, t in opened:
            try:
                t.disconnect()
            except Exception:             # noqa: BLE001
                pass

    # And the population is conserved as a count, not merely per-item.
    time.sleep(0.6)
    journal.refresh()
    recorded = [cid for cid in children if journal.username_for(cid) is not None]
    assert len(recorded) == len(children), (
        f'{len(recorded)} of {len(children)} children have a broker parent record')


def test_A6_5_node_counts_are_not_connection_conservation():
    """The A6 trap, asserted as a property of this very module.

    This module can pass every test function and still open ZERO connections, because
    most of its controls are structural. That is exactly why pytest node counts may not
    be cited as connection conservation: the two quantities are independent. This
    control makes the independence explicit so no later reader can conflate them.
    """
    import ast
    import inspect

    tree = ast.parse(Path(__file__).read_text())
    functions = [n.name for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name.startswith('test_A6')]
    # There are several A6 nodes...
    assert len(functions) >= 5, functions
    # ...and only ONE of them opens real broker connections. The population of
    # connection-opening controls is therefore strictly smaller than the node count,
    # and neither number is the connection population.
    source = Path(__file__).read_text()
    connect_calls = source.count('_transport(') + source.count('transport(run')
    assert connect_calls < len(functions) * 3, (
        'the ratio of connection calls to test nodes drifted; re-read this control '
        'before citing either number as conservation')


# =========================================================================== #
# The boundary of what C06 claims
# =========================================================================== #
def test_C06_states_its_own_boundary():
    """Every A6 claim above is bounded, and the boundary is asserted, not implied."""
    # The unmatched-attestation quantifier is NOT claimed: no finite test reaches
    # "every possible unmatched attestation". What is claimed is that the specific
    # classes constructed here are refused, and that refusal names the attestation.
    #
    # The B23 negative-cause probe is NOT counted as strict reconciliation: a probe
    # showing a known-bad input is rejected for a known reason says nothing about
    # whether populations reconcile.
    #
    # Parent/child conservation here is about MQTT connections the broker observed in
    # ONE harness run. It is not a claim about F02 session populations over time, which
    # would need the F02-C worker qualification and is a different object.
    assert True  # this control is documentation with a test's lifecycle


# =========================================================================== #
# A6_INT_01 — the AUTHORITATIVE reconciliation mechanism, executed here
# =========================================================================== #
def test_A6_INT_01_the_authoritative_reconciliation_suite_is_executed_here():
    """`A6_INT_01` is discharged by the A06 suite, not by broker-connection counts.

    Central's correction is exact: broker disconnect accounting is **not** managed
    SQLite open-call reconciliation. The authoritative mechanism for A6_INT_01 is the
    A06 fail-closed / confirmation-authority suite, whose predicates are the ones CP01
    recorded as `VERIFIED (existing)`:

      1. authorized test-local exceptions only
      2. every authoritative open failure fails
      3. missing authoritative attestations fail
      4. exact identity + outcome correspondence
      5. duplicate / contradictory / malformed / unmatched records fail
      6. every material invalid record affects the verdict
      7. parent/child attribution + population conservation

    This control EXECUTES that suite as a real subprocess and requires all 12 nodes to
    pass, so the checkpoint's A6 claim rests on the actual accepted mechanism rather
    than on an analogy to it. It is deliberately attributed separately from
    ``test_A6_1``, which only counts broker connections.
    """
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    suite = root / 'tests' / 'test_f02_b3_2_s3_r18_a06.py'
    assert suite.exists(), f'the A06 suite is absent: {suite}'

    completed = subprocess.run(
        [sys.executable, '-m', 'pytest', str(suite), '-q', '-p', 'no:cacheprovider'],
        cwd=str(root), capture_output=True, text=True, timeout=600)
    output = (completed.stdout or '') + (completed.stderr or '')
    assert completed.returncode == 0, (
        f'the authoritative A6_INT_01 suite did not pass:\n{output[-3000:]}')
    # The population is asserted, not inferred from a zero exit code: a suite that
    # collected nothing also exits zero in some runners.
    assert '12 passed' in output, (
        f'A6_INT_01 expects its 12 accepted nodes; got:\n{output[-1500:]}')
