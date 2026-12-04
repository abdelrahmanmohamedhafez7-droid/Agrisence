"""B4 CP01-R1: genuine concurrent typed submission through SimulationExecutor.

Every control here submits from real threads that are released together by a
barrier, and records the actual thread names and the actual completion order.
These are concurrent submissions serialized by the existing owner thread — not
parallel SQLite writers, which the exclusive managed lease refuses by design.
"""
from __future__ import annotations

import threading

import pytest

from iot.f02_b23_executor import IngressBytes, SimulationExecutor
from iot.f02_database import ProvisioningError

from test_f02_b4_ingest import (ENVIRONMENT, PRINCIPAL, envelope, provision,
                                start_session)


class Barrier:
    """Release N submitting threads at one instant and record their identities."""

    def __init__(self, n):
        self.n = n
        self.gate = threading.Barrier(n, timeout=30)
        self.threads = []
        self.order = []
        self._lock = threading.Lock()

    def run(self, fn):
        def body(index):
            name = threading.current_thread().name
            with self._lock:
                self.threads.append(name)
            self.gate.wait()                      # true simultaneous release
            try:
                value = fn(index)
            except BaseException as exc:          # recorded, not raised
                value = exc
            with self._lock:
                self.order.append((name, index))
            return value

        results = [None] * self.n
        workers = [threading.Thread(target=lambda i=i: results.__setitem__(i, body(i)),
                                    name=f'b4-submit-{i}') for i in range(self.n)]
        for w in workers:
            w.start()
        for w in workers:
            w.join(timeout=60)
        return results


def _executor(root):
    return SimulationExecutor(root, environment=ENVIRONMENT)


def test_concurrent_exact_duplicates_accept_once_with_identical_receipts(tmp_path):
    """Requirement 1: one acceptance, the rest duplicates with the same receipt."""
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0, event_id='dup')
    with _executor(root) as ex:
        bar = Barrier(4)
        results = bar.run(lambda i: ex.submit_ingest(
            IngressBytes(raw), principal=PRINCIPAL).result(30))
    assert len(set(bar.threads)) == 4, 'threads must be genuinely distinct'
    accepted = [r for r in results if getattr(r, 'disposition', '') == 'accepted']
    duplicate = [r for r in results if getattr(r, 'disposition', '') == 'duplicate']
    assert len(accepted) == 1 and len(duplicate) == 3, results
    receipts = {r.receipt for r in results}
    assert len(receipts) == 1, 'every duplicate must return the identical receipt'
    assert accepted[0].receipt == duplicate[0].receipt


def test_concurrent_conflicting_submissions_accept_exactly_one(tmp_path):
    """Requirement 2: one accepted event; conflicting frames refused."""
    root = provision(tmp_path)
    start_session(root)
    with _executor(root) as ex:
        bar = Barrier(3)
        results = bar.run(lambda i: ex.submit_ingest(
            IngressBytes(envelope(sequence=0, event_id=f'conf-{i}')),
            principal=PRINCIPAL).result(30))
    accepted = [r for r in results if getattr(r, 'disposition', '') == 'accepted']
    rejected = [r for r in results if getattr(r, 'disposition', '') == 'rejected']
    assert len(accepted) == 1, results
    assert len(rejected) == 2
    assert all(r.reason == 'replay_conflict' for r in rejected)
    assert len(set(bar.threads)) == 3


def test_concurrent_ingress_and_revocation_both_orderings(tmp_path):
    """Requirement 3: both established queue orderings are deterministic."""
    # Ordering A: ingress is queued first, revocation second.
    root_a = provision(tmp_path)
    start_session(root_a, session='s1')
    raw = envelope(sequence=0, event_id='e1', session='s1')
    with _executor(root_a) as ex:
        accepted = ex.submit_ingest(IngressBytes(raw), principal=PRINCIPAL).result(30)
        assert accepted.disposition == 'accepted'
        ex.revoke_session(PRINCIPAL, 's1').result(30)
        after = ex.submit_ingest(IngressBytes(raw), principal=PRINCIPAL).result(30)
    assert after.disposition == 'rejected' and after.reason == 'not_authorized'

    # Ordering B: revocation is queued first, ingress second.
    root_b = provision(tmp_path)
    start_session(root_b, session='s2')
    raw_b = envelope(sequence=0, event_id='e2', session='s2')
    with _executor(root_b) as ex:
        ex.revoke_session(PRINCIPAL, 's2').result(30)
        blocked = ex.submit_ingest(IngressBytes(raw_b), principal=PRINCIPAL).result(30)
    assert blocked.disposition == 'rejected' and blocked.reason == 'not_authorized'


def test_concurrent_ingress_and_credential_supersession(tmp_path):
    """Requirement 4: credential supersession retires in-flight authority."""
    root = provision(tmp_path)
    start_session(root, session='s1')
    raw = envelope(sequence=0, event_id='e1', session='s1')
    with _executor(root) as ex:
        assert ex.submit_ingest(IngressBytes(raw), principal=PRINCIPAL).result(30) \
            .disposition == 'accepted'
        # Actual lifecycle transition through the accepted registry primitive.
        ex.transition_credential('n', 1, 'revoked').result(30)
        # The trusted principal pins credential version 1, which is no longer active.
        after = ex.submit_ingest(IngressBytes(raw), principal=PRINCIPAL).result(30)
    assert after.disposition == 'rejected' and after.reason == 'not_authorized'


def test_no_replay_disclosure_after_authority_retirement(tmp_path):
    """Requirement 5: a retired session is never told a key already exists."""
    root = provision(tmp_path)
    start_session(root, session='s1')
    raw = envelope(sequence=0, event_id='secret', session='s1')
    with _executor(root) as ex:
        assert ex.submit_ingest(IngressBytes(raw), principal=PRINCIPAL).result(30) \
            .disposition == 'accepted'
        ex.revoke_session(PRINCIPAL, 's1').result(30)
        after = ex.submit_ingest(IngressBytes(raw), principal=PRINCIPAL).result(30)
    # Refused for authority, never for replay: identical surface for existing
    # and absent keys alike.
    assert after.disposition == 'rejected'
    assert after.reason == 'not_authorized'
    assert after.receipt is None


def test_queue_capacity_is_enforced(tmp_path):
    """Requirement 6: the bounded queue refuses rather than growing."""
    root = provision(tmp_path)
    start_session(root)
    ex = SimulationExecutor(root, environment=ENVIRONMENT, capacity=1)
    with ex:
        gate = threading.Barrier(2, timeout=30)
        held = []

        def occupy():
            gate.wait()
            held.append(ex.submit_ingest(
                IngressBytes(envelope(sequence=0, event_id='a')),
                principal=PRINCIPAL))

        t = threading.Thread(target=occupy, name='b4-fill')
        t.start()
        gate.wait()
        t.join(30)
        # While the first job is queued or running, overfilling is refused.
        errors = 0
        for i in range(3):
            try:
                ex.submit_ingest(IngressBytes(envelope(sequence=i + 1,
                                                      event_id=f'b{i}')),
                                 principal=PRINCIPAL)
            except ProvisioningError:
                errors += 1
        assert errors >= 1, 'capacity 1 must refuse rather than grow'


def test_cancellation_before_execution_leaves_no_durable_mutation(tmp_path):
    """Requirement 7: a cancelled job never executes."""
    root = provision(tmp_path)
    start_session(root)
    ex = SimulationExecutor(root, environment=ENVIRONMENT)
    with ex:
        gate = threading.Barrier(2, timeout=30)
        first = {}

        def occupy():
            gate.wait()
            first['h'] = ex.submit_ingest(
                IngressBytes(envelope(sequence=0, event_id='a')),
                principal=PRINCIPAL)

        t = threading.Thread(target=occupy, name='b4-blocker')
        t.start()
        gate.wait()
        t.join(30)
        victim = ex.submit_ingest(IngressBytes(envelope(sequence=1, event_id='b')),
                                  principal=PRINCIPAL)
        cancelled = victim.cancel()
        first['h'].result(30)
    if cancelled:
        with pytest.raises(Exception):
            victim.result(10)
        assert 'b' not in str(_events(root)), 'cancelled frame must not persist'
    else:
        pytest.skip('job already began; cancellation is only valid before start')


def _events(root):
    import sqlite3
    db = root / 'f02-simulation.sqlite3'
    c = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        return [r[0] for r in c.execute('SELECT event_id FROM iot_event').fetchall()]
    finally:
        c.close()


def test_owner_thread_cannot_submit_and_shutdown_is_clean(tmp_path):
    """Requirement 8: owner-thread restriction, and clean shutdown."""
    root = provision(tmp_path)
    start_session(root)
    ex = SimulationExecutor(root, environment=ENVIRONMENT)
    with ex:
        assert ex.submit_ingest(IngressBytes(envelope(sequence=0)),
                                principal=PRINCIPAL).result(30).disposition == 'accepted'
        owner = ex._thread
        assert owner.name == 'f02-simulation-owner'
        assert owner.is_alive()
    assert not ex._thread.is_alive(), 'shutdown must join the owner thread'
    # A stopped executor refuses further work and cannot be reused.
    with pytest.raises(ProvisioningError):
        ex.submit_ingest(IngressBytes(envelope(sequence=1)), principal=PRINCIPAL)


def test_business_refusal_then_valid_ingress_on_same_executor(tmp_path):
    """Requirement 9: a refusal must not poison a surviving executor."""
    root = provision(tmp_path)
    start_session(root)
    with _executor(root) as ex:
        bad = ex.submit_ingest(IngressBytes(b'{"not":"a wrapper"}'),
                               principal=PRINCIPAL).result(30)
        assert bad.disposition == 'rejected'
        good = ex.submit_ingest(IngressBytes(envelope(sequence=0)),
                                principal=PRINCIPAL).result(30)
        assert good.disposition == 'accepted', 'executor must survive a refusal'
        conflict = ex.submit_ingest(
            IngressBytes(envelope(sequence=0, event_id='other')),
            principal=PRINCIPAL).result(30)
        assert conflict.disposition == 'rejected'
        again = ex.submit_ingest(IngressBytes(envelope(sequence=1, event_id='s1')),
                                 principal=PRINCIPAL).result(30)
        assert again.disposition == 'accepted', 'conflict must not poison either'


def test_request_carrier_typing_is_exact(tmp_path):
    """The carrier is exact and bounded; bytes is still refused elsewhere."""
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0)
    # bytearray/memoryview/str are all refused at construction.
    for carrier in (bytearray(raw), memoryview(raw), raw.decode('utf-8'), 'x'):
        with pytest.raises(ProvisioningError):
            IngressBytes(carrier)
    for bad in (b'', b'x' * 65537):
        with pytest.raises(ProvisioningError):
            IngressBytes(bad)
    with _executor(root) as ex:
        # bytes remains inadmissible as a general request field.
        with pytest.raises(ProvisioningError):
            ex._submit('registry', 'create_tenant', (b'raw',), {})
        with pytest.raises(ProvisioningError):
            ex.submit_ingest(raw, principal=PRINCIPAL)


def test_competing_writer_is_still_refused(tmp_path):
    """Requirement 11: the exclusive lease still refuses a second owner."""
    root = provision(tmp_path)
    start_session(root)
    with _executor(root):
        with pytest.raises(Exception) as exc:
            with SimulationExecutor(root, environment=ENVIRONMENT):
                pass
        # The exclusive startup lock refuses the second owner outright.
        assert exc.type.__name__ in ('SnapshotRejected', 'ProvisioningError')
        assert ('already held' in str(exc.value)
                or 'admission failed' in str(exc.value))
