"""F04 CP02 Stage A1: the authority ordering boundary, driven causally.

THE PREDICATE THESE CONTROLS ESTABLISH
--------------------------------------
CP01-R1 could only *detect* that authority moved between the F02 check and F03
consumption, and had to report ``applied_before_detection`` -- an honest record of
an effect that had already happened. Detection is not prevention.

These controls establish the stronger property: an admission happens inside an
exclusive per-node authority lease, so a revocation cannot be ordered between the
authority read and the F03 consumption. The three orderings are each exercised, and
the "both succeeded" fourth case is shown to be unexpressible.

Every control uses real coordinator state. Nothing here is a mock of the ordering:
``AuthorityLeaseRegistry`` is the actual object the gateway holds.
"""
from __future__ import annotations

import threading
import time

import pytest

from iot.f04_connected_authority import (
    AUTHORITY_FIELD_SOURCE,
    COMPLETE_PROJECTION_VERSION,
    REQUIRED_AUTHORITY_FIELDS,
    AuthorityState,
    ConnectedAuthorityCoordinator,
    OrderingRefused,
    ReconciliationCharge,
    ReconciliationRequired,
)


class Clock:
    def __call__(self):
        return '2026-12-06T00:00:00Z'


def _coordinator(executor=None):
    return ConnectedAuthorityCoordinator(executor=executor, clock=Clock(),
                                         ledger_conn=None)


class _StubPrincipal:
    principal_ref = 'principal'


def _state(generation, *, binding=1):
    return AuthorityState(node_id='n', session_id='s1', boot_id='b1',
                          credential_version=1, binding_revision=binding,
                          principal_ref='principal', generation=generation)


# =========================================================================== #
# 1. The lease is exclusive and generation-numbered
# =========================================================================== #
def test_the_authority_lease_is_exclusive():
    """Two admissions for one node cannot hold authority at the same time."""
    coordinator = _coordinator()
    held = threading.Event()
    released = threading.Event()
    overlaps = []

    def first():
        with coordinator.leases.acquire('n', purpose='admit') as lease:
            held.set()
            time.sleep(0.15)
            released.set()

    def second():
        held.wait(2)
        with coordinator.leases.acquire('n', purpose='admit') as lease:
            if not released.is_set():
                overlaps.append('a second admission entered the lease concurrently')

    t1 = threading.Thread(target=first)
    t2 = threading.Thread(target=second)
    t1.start(); t2.start(); t1.join(5); t2.join(5)
    assert overlaps == [], overlaps


def test_leases_are_per_node_not_global():
    """Exclusivity is per node: admitting node 'n' must not block node 'n2'."""
    coordinator = _coordinator()
    entered = []
    with coordinator.leases.acquire('n', purpose='admit'):
        with coordinator.leases.acquire('n2', purpose='admit'):
            entered.append('n2 acquired while n held')
    assert entered == ['n2 acquired while n held']


def test_each_acquisition_gets_a_strictly_increasing_generation():
    """The generation is what lets evidence prove which snapshot a mutation saw."""
    coordinator = _coordinator()
    generations = []
    for _ in range(3):
        with coordinator.leases.acquire('n', purpose='admit') as lease:
            generations.append(lease.generation)
    assert generations == [1, 2, 3], generations
    assert coordinator.leases.generation_of('n') == 3


# =========================================================================== #
# 2. The three orderings, and the unexpressible fourth
# =========================================================================== #
def test_revocation_before_admission_prevents_application():
    """Order 1: the revoke commits first; the admit's in-lease read sees it and refuses.

    This is the property CP01 could not provide. Nothing is consumed, so nothing
    needs to be detected afterwards -- there is no durable effect to report.
    """
    coordinator = _coordinator()
    state = {'revoked': False, 'consumed': 0}

    class Executor:
        """Reads authority through the lease; a revoked credential raises."""

        def authorize_session(self, principal, session_id, *, claimed_node=None):
            holder = self
            revoked_at_call = state['revoked']

            class Handle:
                def result(self, timeout=None):
                    if revoked_at_call:
                        raise RuntimeError('synthetic authority unavailable')
                    return _state(coordinator.leases.generation_of(claimed_node))

            return Handle()

    coordinator._executor = Executor()

    def mutation():
        state['revoked'] = True
        return 'revoked'

    coordinator.revoke_under_lease(node_id='n', mutation=mutation)

    def consume(_authority):
        state['consumed'] += 1
        return {'applied': True}

    with pytest.raises(OrderingRefused):
        coordinator.admit_under_lease(node_id='n', principal=_StubPrincipal(),
                                      session_id='s1', message=object(),
                                      consume=consume)
    # THE POINT: the admission never reached consumption, so there is no effect to
    # undo and no applied_before_detection to report.
    assert state['consumed'] == 0


def test_admission_before_revocation_is_a_defined_order():
    """Order 2: the admit completes first; the revoke then waits and follows."""
    coordinator = _coordinator()
    order = []

    class Executor:
        def authorize_session(self, principal, session_id, *, claimed_node=None):
            class Handle:
                def result(self, timeout=None):
                    return _state(coordinator.leases.generation_of(claimed_node))
            return Handle()

    coordinator._executor = Executor()

    def consume(_authority):
        order.append('admitted')
        return {'applied': True}

    result = coordinator.admit_under_lease(
        node_id='n', principal=_StubPrincipal(), session_id='s1',
        message=object(), consume=consume)
    coordinator.revoke_under_lease(node_id='n',
                                   mutation=lambda: order.append('revoked'))
    assert order == ['admitted', 'revoked']
    assert result['ordering'] == 'admitted_under_exclusive_lease'
    assert result['revocation_excluded_during_admission'] is True
    # And it does NOT claim cross-store atomicity.
    assert result['cross_store_atomicity'] is False


def test_a_revocation_during_admission_cannot_both_succeed():
    """Order 3 (the unexpressible one): a revoke inside the admit's window is caught.

    If a revocation somehow commits while the admission holds the lease, the
    post-consumption re-read differs and the admission surfaces
    reconciliation-required. It is never reported as a success, and the receipt is
    never reported as ack'd.
    """
    coordinator = _coordinator()
    reads = {'n': 0}

    class Executor:
        def authorize_session(self, principal, session_id, *, claimed_node=None):
            reads['n'] += 1
            bumped = reads['n'] >= 2

            class Handle:
                def result(self, timeout=None):
                    return _state(coordinator.leases.generation_of(claimed_node),
                                  binding=2 if bumped else 1)
            return Handle()

    coordinator._executor = Executor()

    def consume(_authority):
        return {'applied': True}

    with pytest.raises(ReconciliationRequired) as exc:
        coordinator.admit_under_lease(node_id='n', principal=_StubPrincipal(),
                                      session_id='s1', message=object(),
                                      consume=consume)
    assert exc.value.charge.subject == 'authority_moved_inside_lease'
    assert exc.value.charge.as_evidence()['retry_eligible'] is False


def test_ambiguous_authority_is_non_retryable_reconciliation():
    """'Cannot establish authority' must never look like a clean rejection."""
    coordinator = _coordinator(executor=None)      # no F02 lease to ask

    with pytest.raises(ReconciliationRequired) as exc:
        coordinator.admit_under_lease(node_id='n', principal=_StubPrincipal(),
                                      session_id='s1', message=object(),
                                      consume=lambda a: {'applied': True})
    charge = exc.value.charge
    assert charge.subject == 'f02_authority_unavailable'
    assert charge.as_evidence()['reconciliation_required'] is True
    assert charge.as_evidence()['retry_eligible'] is False


# =========================================================================== #
# 3. The complete projection
# =========================================================================== #
def test_the_projection_declares_every_required_field():
    """A projection that omits a field cannot silently prove correspondence for it."""
    assert COMPLETE_PROJECTION_VERSION >= 1
    for field in REQUIRED_AUTHORITY_FIELDS:
        assert field in AUTHORITY_FIELD_SOURCE, (
            f'{field} is required but has no recorded source; a field with no source '
            f'is a field nobody established')
    assert 'session_id' in REQUIRED_AUTHORITY_FIELDS
    assert 'boot_id' in REQUIRED_AUTHORITY_FIELDS
    assert 'binding_revision' in REQUIRED_AUTHORITY_FIELDS
    # The four the CP01 loop compared, three of which it silently skipped.
    assert {'node_id', 'session_id', 'boot_id', 'binding_revision'} <= \
        set(REQUIRED_AUTHORITY_FIELDS)


def test_a_missing_projection_field_is_never_treated_as_agreement():
    """The gateway must refuse when a projection field has no value.

    This is the causal control for ``test_C2_complete_projection``: the old loop did
    ``if theirs is None: continue``, which made an incomplete projection satisfy
    correspondence for everything it did not carry.
    """
    from iot.f04_gateway import Gateway, GatewayRefusal

    gateway = object.__new__(Gateway)
    gateway._refused = 0
    gateway._stage_counts = {}

    message = type('M', (), {'node_id': 'n', 'boot_id': 'b1', 'session_id': 's1',
                             'binding_revision': 1,
                             'body': type('B', (), {'command_id': 'c1'})()})()
    authority = _state(1)
    projection = {'node_id': 'n', 'session_id': None, 'boot_id': 'b1',
                  'binding_revision': 1, 'missing': ['session_id']}

    with pytest.raises(ReconciliationRequired) as exc:
        gateway._require_correspondence(state={'authority': authority},
                                        message=message, projection=projection)
    assert exc.value.charge.subject == 'session_id_missing_from_projection'


def test_coordinators_for_same_executor_share_authority_ordering():
    class Executor:
        pass
    executor=Executor()
    first=_coordinator(executor)
    second=_coordinator(executor)
    assert first.leases is second.leases
    acquired=threading.Event()
    with first.leases.acquire('n', purpose='publication'):
        thread=threading.Thread(target=lambda: second.revoke_under_lease(
            node_id='n', mutation=acquired.set))
        thread.start()
        assert not acquired.wait(.1)
    thread.join(2)
    assert acquired.is_set() and not thread.is_alive()
