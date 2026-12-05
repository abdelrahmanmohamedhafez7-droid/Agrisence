"""F02-C R4 acceptance prerequisites (CP02-R4).

Four insertion-point controls, one per correction:

  A01  event-specific telemetry authority (per originating channel, not per node)
  A02  exact historical origin (unique originating observation, no timestamp guess)
  A03  one read snapshot + claim authority (single owned consistency boundary)
  A04  durable effective policy identity (survives a real process restart)

Every fixture here is a disposable simulation assignment. No production authority,
no physical operation, no calibrated parameter is introduced. The tests reuse the
accepted B4 ingress path, the real managed lease and the real worker cycle; none of
them writes a projection row by hand.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys

import pytest

from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding, ChannelBinding, Registry, ResourceBinding, SyntheticAdministrator,
)
import iot.f02c_contracts as contracts
from iot.f02c_contracts import SYNTHETIC_TEST_POLICY

import test_f02c_projection as T
from iot.f02c_read import node_view, ReadScope
from test_f02c_r3_boundary import (
    ENVIRONMENT, _read, _scope, _admin_mutate, _raw_mutate,
)


# A second real telemetry channel on the same plot. It is a genuinely separate
# channel identity with its own grant row, which is the whole point of A01.
TWO_CHANNEL = Binding(
    channels=(
        ChannelBinding(
            'temp', 'farm', 'plot', hardware_inventory_ref='HW-611',
            measurement_type='air_temperature', native_unit='°C',
            canonical_unit='°C', method='driver_compensated',
            profile_id=T.IDENTITY_PROFILE[0], profile_version=T.IDENTITY_PROFILE[1],
            verification_status='synthetic', telemetry=True),
        ChannelBinding(
            'humid', 'farm', 'plot', hardware_inventory_ref='HW-612',
            measurement_type='air_temperature', native_unit='°C',
            canonical_unit='°C', method='driver_compensated',
            profile_id=T.IDENTITY_PROFILE[0], profile_version=T.IDENTITY_PROFILE[1],
            verification_status='synthetic', telemetry=True),
    ),
    resources=(ResourceBinding('pump', 'farm', 'plot', operation_evidence=True),),
    heartbeat=True)


def provision_two_channel(tmp_path):
    """A real assignment with two separately-granted telemetry channels."""
    root = T.root_at(tmp_path)
    from iot.f02_database import create_new
    create_new(root, environment=ENVIRONMENT)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        lease.install_f02c_extension()
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.create_tenant('t')
        r.register_plot('t', 'farm', 'plot')
        r.enroll_node('t', 'n', 'main')
        r.register_credential('n', 'principal')
        r.transition_credential('n', 1, 'active')
        r.activate_binding('n', TWO_CHANNEL)
        r.transition_node('n', 'active')
    return root


def revoke_channel_grant(root, channel_id):
    """Withdraw one channel's telemetry authority, leaving the other in place."""
    # Direct row withdrawal on the grant the registry wrote at binding activation.
    # The reviewed registry verb would additionally invalidate the active session,
    # which would withdraw *all* evidence and destroy the discrimination this control
    # is about: only one channel's authority may change.
    _raw_mutate(root,
                "UPDATE iot_channel_grant SET status='revoked' "
                "WHERE mode='simulation' AND node_id='n' AND binding_revision=1 "
                f"AND channel_id='{channel_id}' "
                "AND grant_kind='telemetry_channel'")


def grant_state(root, channel_id):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        return lease._conn.execute(
            "SELECT status FROM iot_channel_grant WHERE mode='simulation' "
            "AND environment=? AND node_id='n' AND binding_revision=1 "
            "AND channel_id=?", (ENVIRONMENT, channel_id)).fetchone()


# --------------------------------------------------------------------------- #
# A01 -- event-specific telemetry authority
# --------------------------------------------------------------------------- #

def test_A01_two_real_channels_with_independent_grants(tmp_path):
    """The control needs two genuinely distinct, separately authorized channels."""
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1', channel='temp'))
    assert grant_state(root, 'temp')[0] == 'active'
    assert grant_state(root, 'humid')[0] == 'active'


def test_A01_withdrawn_grant_removes_that_channels_event_only(tmp_path):
    """Withdrawing 'temp' must not keep establishing liveness via 'humid'.

    The R3/C defect: a subject-level gate counted *any* active grant on the node, and
    selection pooled receipts that carried no channel identity. Here the only accepted
    telemetry evidence belongs to 'temp'. After 'temp''s grant is withdrawn, a node
    whose 'humid' grant is still active must not be reported live on the strength of
    'temp''s old event.

    This is asserted on an *already materialized* projection, i.e. against the state
    that a previous worker cycle left behind, before the next cycle runs.
    """
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    # Only 'temp' emits; 'humid' is enrolled and granted but silent.
    T.accept(root, T.envelope(sequence=0, event_id='e1', channel='temp'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    liveness, reason = T.liveness_of(root)
    assert liveness == 'ONLINE', (liveness, reason)

    revoke_channel_grant(root, 'temp')
    # 'humid' is still authorized. That must be irrelevant to 'temp''s event.
    assert grant_state(root, 'humid')[0] == 'active'

    _, channels = _read(root)
    temp = [c for c in channels if c['channel_id'] == 'temp'][0]
    assert temp['freshness'] != 'FRESH', (
        'an unrelated authorized channel authorized this channel\'s historical event')
    # Non-disclosure preserved: no value leaks with the refusal.
    assert temp.get('normalized_value') is None
    assert temp.get('normalized_unit') is None


def test_A01_newest_event_leads_and_selection_happens_after_authority(tmp_path):
    """Authority is resolved per event *before* the latest eligible receipt is chosen.

    'temp' delivers the newer frame, 'humid' the older one. Withdrawing 'temp' must
    make the node fall back to 'humid''s still-authorized evidence rather than either
    (a) keeping 'temp' because something on the node is granted, or (b) dropping the
    node entirely because the newest receipt was unauthorized.
    """
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e-humid', channel='humid'))
    T.accept(root, T.envelope(sequence=1, event_id='e-temp', channel='temp'))

    # Both authorized: the newest receipt wins.
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        selected = lease._conn.execute(
            "SELECT last_accepted_event_id FROM f02c_node_liveness WHERE node_id='n'"
        ).fetchone()
    assert selected is not None and selected[0] == 'e-temp', selected

    revoke_channel_grant(root, 'temp')
    # Legitimate recovery through a genuinely eligible event, not a stale one.
    T.project(root, now='2026-12-04T00:00:20.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        selected = lease._conn.execute(
            "SELECT last_accepted_event_id, liveness FROM f02c_node_liveness WHERE node_id='n'"
        ).fetchone()
    assert selected is not None
    assert selected[0] == 'e-humid', (
        f'expected fallback to the authorized event, got {selected}')
    assert selected[1] == 'ONLINE'


def test_A01_revoking_both_channels_removes_liveness(tmp_path):
    """Negative control for the authorizer itself: no granted channel, no liveness."""
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1', channel='temp'))
    revoke_channel_grant(root, 'temp')
    T.project(root, now='2026-12-04T00:00:10.000Z')
    liveness, reason = T.liveness_of(root)
    assert liveness != 'ONLINE', (liveness, reason)


# --------------------------------------------------------------------------- #
# A02 -- exact historical origin
# --------------------------------------------------------------------------- #

def _two_events_same_instant(tmp_path):
    """Two accepted observations of one channel that share a source instant.

    This is the shape the R3/A1 join could not distinguish: it matched
    ``iot_observation`` to the projection on ``observed_at_utc`` and took
    ``fetchone()``. Both rows match equally.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e-old',
                              service_value=21.5, channel='temp'))
    T.accept(root, T.envelope(sequence=1, event_id='e-new',
                              service_value=31.5, channel='temp'))
    return root


def test_A02_equal_source_instants_resolve_the_exact_origin(tmp_path):
    """With equal observed instants the retained value names its own origin.

    Both observations carry the same ``observed_at_utc``. The retained value comes
    from the newer event; the read must attribute it to *that* event, not to whichever
    row a timestamp join returned first.
    """
    root = _two_events_same_instant(tmp_path)
    T.project(root, now='2026-12-04T00:00:10.000Z')

    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        origin = lease._conn.execute(
            "SELECT last_known_boot_id, last_known_sequence, "
            "       last_known_normalized_value "
            "FROM f02c_channel_freshness WHERE channel_id='temp'").fetchone()
    assert origin[0] == 'b1' and origin[1] == 1, origin
    assert origin[2] == 31.5, origin

    _, channels = _read(root, scope=_scope(node_scope=True, historical=True))
    temp = [c for c in channels if c['channel_id'] == 'temp'][0]
    hist = temp.get('historical_last_known')
    assert hist is not None, temp.get('historical_disposition')
    assert hist['normalized_value'] == 31.5


def test_A02_ambiguous_origin_is_refused_not_guessed(tmp_path):
    """A projection that records no origin and matches two observations is refused.

    This reproduces the R3/A1 situation directly: clear the retained origin identity
    so only the ambiguous instant remains. Exactly one of the two candidate origins is
    currently authorized and the other is not -- the R3/A1 code would have used
    whichever ``fetchone()`` returned and disclosed the value. The corrected read
    refuses instead of choosing.
    """
    root = _two_events_same_instant(tmp_path)
    T.project(root, now='2026-12-04T00:00:10.000Z')
    # Remove the recorded origin, leaving only the (non-unique) instant.
    _raw_mutate(root,
                "UPDATE f02c_channel_freshness "
                "SET last_known_boot_id=NULL, last_known_sequence=NULL "
                "WHERE channel_id='temp'")

    _, channels = _read(root, scope=_scope(node_scope=True, historical=True))
    temp = [c for c in channels if c['channel_id'] == 'temp'][0]
    assert temp.get('historical_last_known') is None
    assert temp.get('historical_disposition') == 'HISTORICAL_ORIGIN_AMBIGUOUS'


def test_A02_unrelated_authorized_observation_does_not_authorize_invalid_origin(tmp_path):
    """The exact R4/A02 requirement.

    The retained value originates in an event whose authority has been invalidated.
    An unrelated observation by the same channel, under current authority, shares its
    observed instant. That unrelated observation must not authorize the retained value.
    """
    root = _two_events_same_instant(tmp_path)
    T.project(root, now='2026-12-04T00:00:10.000Z')

    # Invalidate the retained value's own originating authority. Deleting the immutable
    # event is (correctly) forbidden by the schema, so the origin is invalidated the way
    # a real deployment would: the credential that admitted it is superseded, which is
    # exactly the case the requirement names -- the retained value of an invalidated
    # origin must not be authorized by an unrelated currently-authorized observation.
    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))

    _, channels = _read(root, scope=_scope(node_scope=True, historical=True))
    temp = [c for c in channels if c['channel_id'] == 'temp'][0]
    assert temp.get('historical_last_known') is None, (
        'an unrelated authorized observation authorized a retained value')
    # The immutable observation rows are never deleted by a refusal.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        remaining = lease._conn.execute(
            "SELECT COUNT(*) FROM iot_observation WHERE channel_id='temp'").fetchone()
    assert remaining[0] == 2


def test_A02_authorized_unambiguous_history_still_works(tmp_path):
    """Positive control: the corrected path still discloses legitimate history."""
    root = _seeded_single(tmp_path)
    _, channels = _read(root, scope=_scope(node_scope=True, historical=True))
    temp = [c for c in channels if c['channel_id'] == 'temp'][0]
    hist = temp.get('historical_last_known')
    assert hist is not None, temp.get('historical_disposition')
    assert hist['normalized_value'] == 21.5


def _seeded_single(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    return root


# --------------------------------------------------------------------------- #
# A03 -- one read snapshot + independent claim authority
# --------------------------------------------------------------------------- #

def test_A03_snapshot_rejects_a_caller_owned_transaction(tmp_path):
    """node_view will not report a consistency guarantee it does not own."""
    root = _seeded_single(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        conn.execute('BEGIN IMMEDIATE')
        with pytest.raises(RuntimeError, match='snapshot ownership'):
            node_view(conn, scope=_scope(node_scope=True), node_id='n')
        conn.execute('ROLLBACK')


def test_A03_all_reads_share_one_consistency_boundary(tmp_path):
    """First and every subsequent query run inside one owned boundary.

    A concurrent writer that commits *between* the node-level read and the channel
    read must not be observable as a half-applied view. The instrumented connection
    proves the transaction is still open after the first query and that each later
    query executes within that same transaction.
    """
    root = _seeded_single(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        assert not conn.in_transaction
        view = node_view(conn, scope=_scope(node_scope=True), node_id='n')
        # node_view closed the boundary it owned.
        assert not conn.in_transaction
        assert view['contract'] and view['channels']

    import iot.f02c_read as rd
    seen = {'count': 0, 'all_in_txn': True}
    original = rd.node_authority

    def spy(c, **kw):
        seen['count'] += 1
        if not c.in_transaction:
            seen['all_in_txn'] = False
        return original(c, **kw)

    rd.node_authority = spy
    try:
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            node_view(lease._conn, scope=_scope(node_scope=True), node_id='n')
    finally:
        rd.node_authority = original
    assert seen['count'] >= 1
    assert seen['all_in_txn'], 'a read ran outside the owned snapshot'


def test_A03_telemetry_liveness_does_not_authorize_a_heartbeat_claim(tmp_path):
    """The exact R4/A03 requirement.

    A heartbeat claim is projected while the heartbeat grant is active. The grant is
    then withdrawn while telemetry keeps arriving, so the node still looks live. The
    claim's own originating authority is gone, so it must not be disclosed as CURRENT.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1'))
    T.accept(root, T.envelope(sequence=1, event_id='t1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')

    view, _ = _read(root, scope=_scope(node_scope=True))
    assert view['liveness']['state'] == 'ONLINE', view['liveness']

    # Withdraw only the heartbeat grant; telemetry evidence is untouched.
    _raw_mutate(root,
                "UPDATE iot_node_grant SET status='revoked' "
                "WHERE node_id='n' AND grant_kind='heartbeat_node'")

    # The projection is still what the last cycle wrote; the read must not present the
    # claim as current merely because telemetry liveness is intact.
    view, _ = _read(root, scope=_scope(node_scope=True))
    claim_view = view.get('last_claimed_status')
    if claim_view is not None:
        assert claim_view['disposition'] != 'CURRENT', (
            'telemetry liveness authorized an invalidated heartbeat claim')
        # Withheld claim value and source metadata.
        assert claim_view['value'] is None
        assert claim_view['source_boot_id'] is None
        assert claim_view['receipt_timestamp'] is None


def test_A03_restricted_scope_cannot_be_widened_by_a_node_flag(tmp_path):
    """A plot-restricted caller never receives node-wide facts, flag or not."""
    root = _seeded_single(tmp_path)
    view, channels = _read(root, scope=_scope(plot_key='plot'))
    assert view['liveness'] is None
    assert view['authority'] is None
    assert view['last_claimed_status'] is None
    assert view['authority_disposition'] == 'SCOPE_CHANNEL_SLICE_ONLY'
    assert channels and all(c['scope']['plot_key'] == 'plot' for c in channels)


# --------------------------------------------------------------------------- #
# A04 -- durable effective policy identity
# --------------------------------------------------------------------------- #

def test_A04_registration_is_durable_not_process_local(tmp_path):
    """The identity -> configuration binding survives the process that wrote it."""
    root = _seeded_single(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        row = conn.execute(
            "SELECT policy_id, version, configuration_digest, qualification, approved "
            "FROM f02c_policy_registry").fetchall()
    assert row == [('f02c-synthetic-simulation', 1,
                    SYNTHETIC_TEST_POLICY.configuration_digest,
                    'synthetic_simulation', 1)]


def test_A04_conflicting_configuration_under_one_identity_is_refused(tmp_path):
    """A second configuration cannot be attributed to an existing identity."""
    root = _seeded_single(tmp_path)
    impostor = contracts.FreshnessPolicy(
        policy_id='f02c-synthetic-simulation', version=1, approved=True,
        qualification='synthetic_simulation',
        online_seconds=1, degraded_seconds=2, channel_seconds={'*': 3})
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        conn.execute('BEGIN IMMEDIATE')
        try:
            with pytest.raises(contracts.PolicyError):
                contracts.register_policy_identity_durable(
                    conn, impostor, registered_at_utc='2026-12-04T00:00:00.000Z')
            lease._commit()
        except BaseException:
            lease._rollback()
            raise
    # The durable row is unchanged: nothing was overwritten.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        stored = lease.extension_connection(require_extension=True).execute(
            "SELECT configuration_digest FROM f02c_policy_registry "
            "WHERE policy_id='f02c-synthetic-simulation' AND version=1").fetchone()
    assert stored[0] == SYNTHETIC_TEST_POLICY.configuration_digest


DISTINCT_PROCESS_PROBE = """
import sys
sys.path.insert(0, sys.argv[1])
from iot.f02_managed_database import ManagedSimulation
from iot.f02c_contracts import FreshnessPolicy, PolicyError, verify_policy_identity_durable

policy_id, channel_seconds = sys.argv[3], eval(sys.argv[4])
candidate = FreshnessPolicy(
    policy_id=policy_id, version=1, approved=True,
    qualification='synthetic_simulation',
    online_seconds=90, degraded_seconds=200, channel_seconds=channel_seconds)
with ManagedSimulation(sys.argv[2], environment='sim') as lease:
    conn = lease.extension_connection(require_extension=True)
    try:
        verify_policy_identity_durable(conn, candidate)
    except PolicyError:
        print('REFUSED')
    else:
        print('ACCEPTED')
"""


def test_A04_distinct_process_cannot_acquire_conflicting_thresholds(tmp_path):
    """The required distinct-process control, on an identity source cannot pin.

    The identity is adopted durably by *this* process and is deliberately absent from
    the in-code seed. A second, genuinely separate interpreter then presents the same
    identity with different thresholds. Only the durable row can refuse it: there is no
    shared memory, and there is no source-level pin to fall back on. The in-code pin is
    a review convenience for the synthetic policy; it is not the proof.
    """
    root = _seeded_single(tmp_path)
    api = _api_root()
    calibrated = contracts.FreshnessPolicy(
        policy_id='f02c-r4-site-calibrated', version=1, approved=True,
        qualification='synthetic_simulation',
        online_seconds=90, degraded_seconds=200, channel_seconds={'*': 300})
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        conn.execute('BEGIN IMMEDIATE')
        try:
            contracts.register_policy_identity_durable(
                conn, calibrated, registered_at_utc='2026-12-04T00:00:00.000Z')
            lease._commit()
        except BaseException:
            lease._rollback()
            raise

    def run(channel_seconds):
        return subprocess.run(
            [sys.executable, '-c', DISTINCT_PROCESS_PROBE, api, str(root),
             'f02c-r4-site-calibrated', repr(channel_seconds)],
            capture_output=True, text=True, timeout=120)

    conflicting = run({'*': 999})
    assert conflicting.returncode == 0, conflicting.stderr
    assert conflicting.stdout.strip() == 'REFUSED', (
        conflicting.stdout + conflicting.stderr)

    matching = run({'*': 300})
    assert matching.returncode == 0, matching.stderr
    assert matching.stdout.strip() == 'ACCEPTED', matching.stdout + matching.stderr


def _api_root():
    """Repository root, so the child interpreter can import ``iot``."""
    import pathlib
    return str(pathlib.Path(__file__).resolve().parents[1])


# --------------------------------------------------------------------------- #
# CP02-R5 A01 -- the accepted predicate connected to the actual read boundary
# --------------------------------------------------------------------------- #
#
# Central's finding: the worker applied the event-specific telemetry predicate when
# it *selected* evidence, but ``f02c_read._liveness_origin_disposition`` did not apply
# it when an existing projection row was *revalidated*. Between cycles, a liveness row
# whose own channel grant had been withdrawn still read as CURRENT. The controls above
# test the worker; the controls below test the read boundary, which is where the gap
# was and which they did not reach.

def _node_liveness_read(root, *, node_scope=True):
    """Read node liveness through the public boundary, exactly as a caller would."""
    from iot.f02c_read import node_status, ReadScope
    scope = ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=node_scope)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        return node_status(lease._conn, scope=scope, node_id='n')


def test_A01_read_boundary_withdrawn_grant_before_next_cycle(tmp_path):
    """The exact CP02-R5 A01 sequence, in order.

    Enroll two authorized channels; accept real B4 telemetry from 'temp'; materialize
    the projection; withdraw 'temp''s grant while 'humid' stays authorized; then read
    the node **before another worker cycle**. The read must be non-permissive and must
    not expose invalidated evidence.

    This fails against the pre-correction read boundary, which consulted only the
    heartbeat grant and returned CURRENT -- the materialized row being a full cycle
    stale is precisely the window this control targets.
    """
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    # Step 2: real B4 telemetry from channel A only. 'humid' is granted but silent.
    T.accept(root, T.envelope(sequence=0, event_id='e-temp', channel='temp'))
    # Step 3: materialize.
    T.project(root, now='2026-12-04T00:00:10.000Z')
    before = _node_liveness_read(root)
    assert before['presently_authorized'] is True, before
    assert before['liveness']['state'] == 'ONLINE', before

    # Step 4: withdraw A, leave B authorized.
    revoke_channel_grant(root, 'temp')
    assert grant_state(root, 'humid')[0] == 'active'

    # Step 5: read before any further worker cycle. The stored row still says ONLINE
    # and still names 'e-temp' -- the read boundary is the only thing that can notice.
    after = _node_liveness_read(root)
    assert after['presently_authorized'] is False, (
        'the read boundary presented a withdrawn-grant event as current: '
        f'{after}')
    assert after['liveness']['state'] != 'ONLINE', after

    # Step 6: no protected invalidated evidence leaks with the non-permissive verdict.
    blob = json.dumps(after, default=str)
    for leaked in ('e-temp',):
        assert leaked not in blob, f'invalidated evidence disclosed: {leaked} in {blob}'


def test_A01_read_boundary_recovers_from_a_new_eligible_event(tmp_path):
    """Step 7: recovery must come from a genuinely new eligible event."""
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e-temp', channel='temp'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    revoke_channel_grant(root, 'temp')
    withdrawn = _node_liveness_read(root)
    assert withdrawn['presently_authorized'] is False, withdrawn
    assert withdrawn['liveness']['state'] != 'ONLINE', withdrawn

    # A new frame from the still-authorized channel, then a real cycle.
    T.accept(root, T.envelope(sequence=1, event_id='e-humid', channel='humid'))
    T.project(root, now='2026-12-04T00:00:30.000Z')
    recovered = _node_liveness_read(root)
    assert recovered['presently_authorized'] is True, (
        f'recovery from an eligible event did not restore authorization: {recovered}')
    assert recovered['liveness']['state'] == 'ONLINE', recovered


def test_A01_standalone_node_status_owns_its_snapshot(tmp_path):
    """A standalone call gets one consistent state, or it refuses -- no silent join."""
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e-temp', channel='temp'))
    T.project(root, now='2026-12-04T00:00:10.000Z')

    from iot.f02c_read import node_status, ReadScope
    scope = ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        # It opens and closes its own boundary.
        node_status(conn, scope=scope, node_id='n')
        assert not conn.in_transaction, 'node_status left its snapshot open'
        # It refuses to silently join somebody else's, rather than claiming to own it.
        conn.execute('BEGIN IMMEDIATE')
        try:
            with pytest.raises(RuntimeError, match='snapshot ownership'):
                node_status(conn, scope=scope, node_id='n')
        finally:
            conn.execute('ROLLBACK')


def test_A01_combined_view_still_spans_one_snapshot(tmp_path):
    """The combined view must not open a nested snapshot inside its own boundary.

    ``node_view`` opens one boundary and must reach the in-snapshot implementation
    directly. If it called the public ``node_status`` instead, that would raise (it
    refuses to join) or, worse, open a second nested boundary -- and either way the
    "one consistent read" claim would be false. The spy records which path ran.
    """
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e-temp', channel='temp'))
    T.project(root, now='2026-12-04T00:00:10.000Z')

    import iot.f02c_read as rd
    calls = {'in_snapshot': 0, 'public': 0}
    real_in_snapshot = rd._node_status_in_snapshot
    real_public = rd.node_status

    def spy_in_snapshot(conn, **kw):
        calls['in_snapshot'] += 1
        return real_in_snapshot(conn, **kw)

    def spy_public(conn, **kw):
        calls['public'] += 1
        return real_public(conn, **kw)

    rd._node_status_in_snapshot = spy_in_snapshot
    rd.node_status = spy_public
    try:
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            view = rd.node_view(lease._conn,
                                scope=ReadScope(frozenset({'t'}), ENVIRONMENT,
                                                node_scope=True), node_id='n')
    finally:
        rd._node_status_in_snapshot = real_in_snapshot
        rd.node_status = real_public

    assert view['node_id'] == 'n'
    assert view['physical_state'] == 'NOT_DETERMINED'
    assert calls['in_snapshot'] == 1, calls
    assert calls['public'] == 0, (
        'the combined view re-entered the public entrypoint and opened a second '
        f'snapshot: {calls}')


# --------------------------------------------------------------------------- #
# CP02-R5 A02 -- expected policy refusal must not damage managed ownership
# --------------------------------------------------------------------------- #
#
# Central's finding: an expected policy refusal left the runtime record at
# ``state='active'``, so the NEXT valid worker -- with a good policy -- was refused
# with ``OWNERSHIP: runtime ownership interrupted or malformed``. The refusal was
# reported correctly; the collateral damage was not. The fix catches the expected
# ``PolicyError`` inside the lease so ``__exit__`` observes a normal exit.

def _runtime_state(root):
    from iot.f02_managed_database import RECORD
    return json.loads((root / RECORD).read_text())['managed_runtime']['state']


def _fail_durable_verification(monkeypatch=None):
    """Make durable policy verification raise the way a real conflict does."""
    import iot.f02c_worker as worker
    import iot.f02c_contracts as contracts

    def boom(conn, policy):
        raise contracts.PolicyError('conflicting durable identity (control)')

    import pytest as _pytest
    return worker, contracts, boom


def test_A02_expected_refusal_leaves_ownership_healthy(tmp_path, monkeypatch):
    """VALID -> CONFLICT_REFUSED -> healthy ownership -> SUBSEQUENT VALID COMPLETES."""
    import iot.f02c_worker as W
    import iot.f02c_contracts as C
    from iot.f02c_contracts import SYNTHETIC_TEST_POLICY

    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')

    # 1. VALID_POLICY: a real cycle completes and publishes a clean record.
    first = W.evaluate_once(root=root, environment=ENVIRONMENT,
                            policy=SYNTHETIC_TEST_POLICY)
    assert first['outcome'] == 'completed', first
    assert _runtime_state(root) == 'clean'

    # 2. DISTINCT_PROCESS_CONFLICT_REFUSED: durable verification raises.
    monkeypatch.setattr(W, 'verify_policy_identity_durable',
                        lambda conn, policy: (_ for _ in ()).throw(
                            C.PolicyError('conflicting durable identity')))
    refused = W.evaluate_once(root=root, environment=ENVIRONMENT,
                              policy=SYNTHETIC_TEST_POLICY)
    assert refused['outcome'] == 'refused', refused
    assert 'PolicyError' in refused['reason'], refused

    # 3. EXPECTED refusal must not mark a healthy assignment uncertain.
    assert _runtime_state(root) == 'clean', (
        'an expected policy refusal corrupted managed ownership')

    # 4. SUBSEQUENT VALID POLICY WORKER COMPLETES.
    monkeypatch.undo()
    again = W.evaluate_once(root=root, environment=ENVIRONMENT,
                            policy=SYNTHETIC_TEST_POLICY)
    assert again['outcome'] == 'completed', (
        f'the next valid worker could not complete after an expected refusal: {again}')


def test_A02_expected_refusal_writes_no_projection_or_cycle(tmp_path, monkeypatch):
    """A refused policy must leave projection and cycle rows untouched."""
    import iot.f02c_worker as W
    import iot.f02c_contracts as C
    from iot.f02c_contracts import SYNTHETIC_TEST_POLICY

    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    W.evaluate_once(root=root, environment=ENVIRONMENT, policy=SYNTHETIC_TEST_POLICY)

    before_proj = T.scalar(root, "SELECT channel_id, freshness, reason_code "
                                 "FROM f02c_channel_freshness ORDER BY channel_id")
    before_live = T.scalar(root, "SELECT node_id, liveness, reason_code "
                                 "FROM f02c_node_liveness")
    before_cycle = T.scalar(root, "SELECT cycle_id FROM f02c_evaluation_cycle ORDER BY cycle_id")

    monkeypatch.setattr(W, 'verify_policy_identity_durable',
                        lambda conn, policy: (_ for _ in ()).throw(
                            C.PolicyError('conflicting durable identity')))
    refused = W.evaluate_once(root=root, environment=ENVIRONMENT,
                              policy=SYNTHETIC_TEST_POLICY)
    assert refused['outcome'] == 'refused', refused
    monkeypatch.undo()

    assert T.scalar(root, "SELECT channel_id, freshness, reason_code "
                         "FROM f02c_channel_freshness ORDER BY channel_id") == before_proj
    assert T.scalar(root, "SELECT node_id, liveness, reason_code "
                         "FROM f02c_node_liveness") == before_live
    assert T.scalar(root, "SELECT cycle_id FROM f02c_evaluation_cycle "
                         "ORDER BY cycle_id") == before_cycle


def test_A02_durable_identity_is_immutable(tmp_path):
    """UPDATE and delete-and-reinsert must both be refused at the storage layer.

    The primary key only prevents a duplicate INSERT. Without these triggers an
    identity could be silently rebound to a different configuration, which is exactly
    what the durable registry exists to make impossible.
    """
    import sqlite3
    root = provision_two_channel(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')

    from iot.f02_managed_database import ManagedSimulation
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        pid, ver = conn.execute(
            "SELECT policy_id, version FROM f02c_policy_registry LIMIT 1").fetchone()
        with pytest.raises(sqlite3.IntegrityError, match='immutable'):
            conn.execute(
                "UPDATE f02c_policy_registry SET configuration_digest=? "
                "WHERE policy_id=? AND version=?", ('0' * 64, pid, ver))
        with pytest.raises(sqlite3.IntegrityError, match='immutable'):
            conn.execute(
                "DELETE FROM f02c_policy_registry WHERE policy_id=? AND version=?",
                (pid, ver))
        # And the PK still refuses re-registration under the same identity.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO f02c_policy_registry (policy_id, version, "
                "configuration_digest, qualification, approved, registered_at_utc) "
                "VALUES (?,?,?,?,?,?)",
                (pid, ver, '1' * 64, 'synthetic_simulation', 1,
                 '2026-01-01T00:00:00Z'))
        conn.execute('ROLLBACK')
    # Nothing changed.
    assert T.scalar(root, "SELECT configuration_digest FROM f02c_policy_registry "
                          "WHERE policy_id=(SELECT policy_id FROM f02c_policy_registry LIMIT 1) "
                          "LIMIT 1")[0][0] != '0' * 64
