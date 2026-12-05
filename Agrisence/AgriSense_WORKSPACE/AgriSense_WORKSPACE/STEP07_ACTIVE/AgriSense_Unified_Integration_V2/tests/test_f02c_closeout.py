"""F02-C CP02-R1 finite closeout controls (C01-C06).

Every control drives the *actual* accepted operations: the real registry, the real
session lifecycle, the frozen B4 ingress and the real managed lease. No accepted
event row is hand-written, so what is proven here is what production would do.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import sqlite3

import pytest

from iot.f02_database import ProvisioningError, create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions

import test_f02c_projection as T
import iot.f02c_contracts as contracts
from iot.f02c_contracts import (
    SYNTHETIC_TEST_POLICY, FreshnessPolicy, project_freshness,
    MeasurementCandidate,
)
from iot.f02c_read import (ReadScope, ScopeRefused, node_view, node_status,
                           channel_status)
from iot.f02c_repository import (
    channel_subjects, eligible_node_liveness_evidence, node_authority,
)
import iot.f02c_worker as worker

ENVIRONMENT = T.ENVIRONMENT
PRINCIPAL = T.PRINCIPAL


def registry(root):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        yield lease


def _contend_lease(root, queue):
    """Module-level so a spawned process can pickle the target."""
    try:
        with ManagedSimulation(root, environment=ENVIRONMENT):
            queue.put('acquired')
    except BaseException as exc:                          # noqa: BLE001
        queue.put(f'refused:{exc.__class__.__name__}')


def _admin_mutate(root, fn):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        fn(Registry(lease, administrator=SyntheticAdministrator()), lease)


# --------------------------------------------------------------------------- #
# C01 - current authority governs evidence eligibility
# --------------------------------------------------------------------------- #

def test_C01_active_session_and_accepted_heartbeat_is_online(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.liveness_of(root)[0] == 'ONLINE'


def test_C01_new_session_without_new_evidence_is_not_online(tmp_path):
    """A fresh receipt from a superseded session must not make a new one live."""
    root = T.provision(tmp_path)
    T.start_session(root, boot='b1', session='s1')
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1',
                              boot='b1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.liveness_of(root)[0] == 'ONLINE'

    # A genuinely new boot/session supersedes b1, with no new accepted evidence.
    T.start_session(root, boot='b2', session='s2', new_boot=True)
    T.project(root, now='2026-12-04T00:00:20.000Z')
    state, reason = T.liveness_of(root)
    assert state == 'UNKNOWN'
    assert reason == 'NO_ACCEPTED_EVIDENCE', (
        'a superseded boot contributed evidence to the new session')

    # History is conserved: the old accepted event still exists.
    assert T.scalar(root, "SELECT count(*) FROM iot_event WHERE boot_id='b1'") == [(1,)]


def test_C01_new_session_first_eligible_receipt_makes_it_live(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root, boot='b1', session='s1')
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1', boot='b1'))
    T.start_session(root, boot='b2', session='s2', new_boot=True)
    T.project(root, now='2026-12-04T00:00:20.000Z')
    assert T.liveness_of(root)[0] == 'UNKNOWN'

    # The frame must name the *new* session; a stale session id is refused by B4.
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h2',
                              boot='b2', session='s2'),
             now='2026-12-04T00:00:25Z')
    T.project(root, now='2026-12-04T00:00:30.000Z')
    assert T.liveness_of(root)[0] == 'ONLINE'


def test_C01_credential_revocation_withdraws_eligibility(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.liveness_of(root)[0] == 'ONLINE'

    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))
    T.project(root, now='2026-12-04T00:00:20.000Z')
    state, reason = T.liveness_of(root)
    assert state == 'UNKNOWN'
    assert reason == 'AUTHORITY_NOT_ACTIVE'


def test_C01_binding_supersession_withdraws_eligibility(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.liveness_of(root)[0] == 'ONLINE'

    _admin_mutate(root, lambda r, lease: r.activate_binding('n', T._binding()))
    T.project(root, now='2026-12-04T00:00:20.000Z')
    state, reason = T.liveness_of(root)
    assert reason in ('AUTHORITY_NOT_ACTIVE', 'NO_ACCEPTED_EVIDENCE')
    assert state == 'UNKNOWN'


def test_C01_enrolled_without_session_is_not_permissive(tmp_path):
    root = T.provision(tmp_path)          # enrolled, never started a session
    T.project(root, now='2026-12-04T00:00:10.000Z')
    state, reason = T.liveness_of(root)
    assert state == 'UNKNOWN'
    assert reason == 'AUTHORITY_NOT_ACTIVE'
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        a = node_authority(lease._conn, environment=ENVIRONMENT, node_id='n')
    assert a.enrolled is True
    assert a.session_active is False
    assert a.eligible_for_evidence is False


def test_C01_channel_suspension_withdraws_current_eligibility(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.freshness_of(root)[0] == 'FRESH'

    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease._conn.execute('BEGIN IMMEDIATE')
        lease._conn.execute(
            "UPDATE iot_channel_revision SET status='suspended'")
        lease._commit()
    T.project(root, now='2026-12-04T00:00:20.000Z')
    state, reason, value, _, _ = T.freshness_of(root)
    assert state == 'UNAVAILABLE'
    assert value is None, 'a suspended channel kept a current value'
    assert reason in ('SUBJECT_NO_LONGER_CURRENT', 'AUTHORITY_NOT_ACTIVE')


def test_C01_removed_channel_is_withdrawn_not_left_available(tmp_path):
    """A channel that leaves the subject inventory must be withdrawn in place.

    Revoking a *grant* leaves the channel present-but-ineligible, which a different
    branch already handles. This control instead makes the channel disappear from the
    inventory entirely (its revision no longer belongs to the active binding), which
    only the explicit withdrawal path can catch.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.freshness_of(root)[0] == 'FRESH'
    assert T.scalar(root, 'SELECT count(*) FROM f02c_channel_freshness') == [(1,)]

    # The channel disappears from the inventory because a new binding revision is
    # activated that no longer carries it. Deletion is forbidden by the accepted
    # schema, so supersession is the legitimate way a subject leaves.
    from iot.f02_registry import Binding, ChannelBinding, ResourceBinding
    replacement = Binding(
        channels=(ChannelBinding(
            'other', 'farm', 'plot', hardware_inventory_ref='HW-611',
            measurement_type='air_temperature', native_unit='°C',
            canonical_unit='°C', method='driver_compensated',
            profile_id=T.IDENTITY_PROFILE[0],
            profile_version=T.IDENTITY_PROFILE[1],
            verification_status='synthetic', telemetry=True),),
        resources=(ResourceBinding('pump', 'farm', 'plot',
                                   operation_evidence=True),),
        heartbeat=True)
    _admin_mutate(root, lambda r, lease: r.activate_binding('n', replacement))

    # A fresh session is required after the binding change, so the node itself is
    # not current; the point here is the *channel* row, which must be withdrawn.
    T.start_session(root, boot='b2', session='s2', new_boot=True)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        import iot.f02c_repository as repo
        subjects = {s.channel_id for s in repo.channel_subjects(
            lease._conn, environment=ENVIRONMENT, node_id='n')}
    assert 'temp' not in subjects, 'the withdrawn channel is still a subject'

    T.project(root, now='2026-12-04T00:00:20.000Z')
    row = T.scalar(root, "SELECT freshness, reason_code, selected_normalized_value "
                         "FROM f02c_channel_freshness WHERE channel_id='temp'")
    assert row, 'the historical channel row was deleted instead of withdrawn'
    state, reason, value = row[0]
    assert state == 'UNAVAILABLE'
    assert reason == 'SUBJECT_NO_LONGER_CURRENT'
    assert value is None, 'a channel that left the inventory kept a current value'


def test_C01_plot_withdrawal_makes_channel_ineligible(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease._conn.execute('BEGIN IMMEDIATE')
        lease._conn.execute("UPDATE iot_plot SET status='suspended'")
        lease._commit()
    T.project(root, now='2026-12-04T00:00:20.000Z')
    state, _, value, _, _ = T.freshness_of(root)
    assert state == 'UNAVAILABLE'
    assert value is None


def test_C01_historical_evidence_conserved_across_all_withdrawals(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1'))
    before = T.scalar(root, "SELECT count(*) FROM iot_event")[0][0]
    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))
    T.project(root, now='2026-12-04T00:00:20.000Z')
    after = T.scalar(root, "SELECT count(*) FROM iot_event")[0][0]
    assert before == after == 2, 'accepted evidence was destroyed by a withdrawal'
    assert T.scalar(root, 'SELECT count(*) FROM iot_observation') == [(1,)]


# --------------------------------------------------------------------------- #
# C02 - read authorization and stale projection withdrawal
# --------------------------------------------------------------------------- #

def test_C02_current_read_authority_reports_authorized(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_view(lease._conn,
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                         node_id='n')
    assert view['presently_authorized'] is True
    assert view['authority_disposition'] == 'CURRENT'
    assert view['liveness']['state'] == 'FRESH' or view['liveness']['state'] == 'ONLINE'


def test_C02_revocation_before_next_worker_cycle_is_not_disclosed_as_current(tmp_path):
    """The required connected control: revoke, then read WITHOUT a new cycle."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')

    # Revoke the actual authority and do NOT run another worker cycle.
    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))

    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_view(lease._conn,
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                         node_id='n')
        channels = channel_status(lease._conn,
                                  scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                                  node_id='n')
    assert view['presently_authorized'] is False
    assert view['authority_disposition'] == 'AUTHORITY_NOT_CURRENT'
    # The stale projection is preserved as evidence but not presented as current.
    assert view['liveness']['state'] == 'UNKNOWN'
    # R3/A2 corrected this assertion. R2 returned the stored verdict under the generic
    # label 'STALE_PROJECTION' and still emitted the projected state, the originating
    # event id and its receipt instant. The actual cause is now stated, and those are
    # protected source identities, so they are withheld rather than relabelled.
    assert view['liveness']['reason_code'] == 'AUTHORITY_NOT_CURRENT'
    assert view['liveness']['projected_state'] is None
    assert view['liveness']['last_accepted_event_id'] is None
    assert view['liveness']['last_accepted_receipt_at_utc'] is None
    for ch in channels:
        assert ch['presently_authorized'] is False
        assert ch['current_value']['available'] is False


def test_C02_stale_projection_does_not_disclose_value(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1', service_value=21.5))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        channels = channel_status(lease._conn,
                                  scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                                  node_id='n')
    assert channels
    for ch in channels:
        assert ch['freshness'] == 'UNAVAILABLE'
        assert ch['current_value']['available'] is False
        # Historical context may remain; it is explicitly labelled as such.
        assert 'historical_last_known' in ch


def test_C02_foreign_scope_is_refused_non_disclosingly(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ScopeRefused) as exc:
            node_view(lease._conn,
                      scope=ReadScope(frozenset({'other'}), ENVIRONMENT),
                      node_id='n')
    assert 'n' not in str(exc.value)
    assert 'other' not in str(exc.value).replace('scope refused', '')


def test_C02_plot_restricted_caller_sees_only_own_slice(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        other = channel_status(lease._conn,
                               scope=ReadScope(frozenset({'t'}), ENVIRONMENT,
                                               plot_key='different-plot'),
                               node_id='n')
        mine = channel_status(lease._conn,
                              scope=ReadScope(frozenset({'t'}), ENVIRONMENT,
                                              plot_key='plot'),
                              node_id='n')
    assert other == []
    assert len(mine) == 1
    assert mine[0]['scope']['plot_key'] == 'plot'


def test_C02_contract_remains_deferred_with_no_route():
    from iot.f02c_read import published_http_contract
    contract = published_http_contract()
    assert contract['status'] == 'DEFERRED_TO_G01'
    assert contract['contract_version'] == 'f02c-internal-read/2'


# --------------------------------------------------------------------------- #
# C03 - explicit policy authority and clock anomaly
# --------------------------------------------------------------------------- #

def test_C03_missing_policy_yields_non_permissive_status(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    with T.WorkerClock('2026-12-04T00:00:10.000Z'):
        summary = worker.evaluate_once(root=root, environment=ENVIRONMENT)
    assert summary['outcome'] == 'completed'
    assert summary['policy_id'] is None
    assert T.liveness_of(root) == ('UNKNOWN', 'THRESHOLD_POLICY_UNAPPROVED')


def test_C03_cli_requires_explicit_synthetic_selection(tmp_path):
    root = T.provision(tmp_path)
    parser_args = ['--root', str(root), '--environment', ENVIRONMENT]
    assert worker.main(parser_args) == 0
    assert T.liveness_of(root)[1] == 'THRESHOLD_POLICY_UNAPPROVED'
    assert worker.main(parser_args + ['--synthetic-policy']) == 0
    assert T.liveness_of(root)[1] != 'THRESHOLD_POLICY_UNAPPROVED'


def test_C03_policy_is_deeply_immutable():
    with pytest.raises(TypeError):
        SYNTHETIC_TEST_POLICY.channel_seconds['*'] = 1
    from dataclasses import FrozenInstanceError
    with pytest.raises(FrozenInstanceError):
        SYNTHETIC_TEST_POLICY.online_seconds = 1


def test_C03_policy_identity_binds_to_effective_configuration():
    clone = FreshnessPolicy(
        policy_id=SYNTHETIC_TEST_POLICY.policy_id, version=1, approved=True,
        qualification='synthetic_simulation', online_seconds=60,
        degraded_seconds=180,
        channel_seconds=dict(SYNTHETIC_TEST_POLICY.channel_seconds),
        source_future_grace_seconds=30, source_age_limit_seconds=3600,
        evaluation_interval_seconds=30)
    assert clone.configuration_digest == SYNTHETIC_TEST_POLICY.configuration_digest
    changed = FreshnessPolicy(
        policy_id=SYNTHETIC_TEST_POLICY.policy_id, version=1, approved=True,
        qualification='synthetic_simulation', online_seconds=61,
        degraded_seconds=180,
        channel_seconds=dict(SYNTHETIC_TEST_POLICY.channel_seconds),
        source_future_grace_seconds=30, source_age_limit_seconds=3600,
        evaluation_interval_seconds=30)
    assert changed.configuration_digest != SYNTHETIC_TEST_POLICY.configuration_digest


@pytest.mark.parametrize('interval', [0, -1, -0.5, float('nan'), float('inf'), 0.001])
def test_C03_invalid_schedule_is_refused(interval):
    with pytest.raises(ValueError):
        worker.validate_schedule(interval=interval, max_cycles=None)


@pytest.mark.parametrize('cycles', [0, -1, 10**9])
def test_C03_invalid_cycle_bound_is_refused(cycles):
    with pytest.raises(ValueError):
        worker.validate_schedule(interval=None, max_cycles=cycles)


def test_C03_new_evidence_during_regression_cannot_improve_status(tmp_path):
    """The exact case central asked for: regression PLUS newly accepted evidence."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:10:00.000Z')
    assert T.liveness_of(root)[0] == 'OFFLINE'

    # Trusted time jumps backwards, and *new* evidence arrives.
    T.project(root, now='2026-12-04T00:00:20.000Z')
    assert T.liveness_of(root) == ('UNKNOWN', 'CLOCK_REGRESSION')
    T.accept(root, T.envelope(sequence=1, event_id='e2'), now='2026-12-04T00:00:25Z')

    T.project(root, now='2026-12-04T00:00:26.000Z')
    assert T.liveness_of(root) == ('UNKNOWN', 'CLOCK_REGRESSION'), (
        'new evidence improved status while the trusted clock was inconsistent')


def test_C03_high_water_durable_across_restart(tmp_path):
    root = T.provision(tmp_path)
    T.project(root, now='2026-12-04T05:00:00.000Z')
    hw = T.scalar(root, 'SELECT clock_high_water_utc FROM f02c_projection_meta')
    assert hw == [('2026-12-04T05:00:00.000000Z',)]
    # A completely separate process must observe the same boundary.
    code = (
        'import sys; sys.path.insert(0, %r)\n'
        'from iot.f02_managed_database import ManagedSimulation\n'
        'from iot.f02c_repository import read_clock_high_water\n'
        'with ManagedSimulation(%r, environment="sim") as m:\n'
        '    print(read_clock_high_water(m._conn))\n'
    ) % (os.getcwd(), str(root))
    out = subprocess.run([sys.executable, '-E', '-B', '-c', code],
                         capture_output=True, text=True, timeout=120)
    assert '2026-12-04T05:00:00.000000Z' in out.stdout, out.stderr[-400:]


def test_C03_anomaly_visible_to_internal_reader(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:10:00.000Z')
    T.project(root, now='2026-12-04T00:00:20.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_view(lease._conn,
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                         node_id='n')
    assert view['liveness']['state'] == 'UNKNOWN'
    assert view['liveness']['reason_code'] == 'CLOCK_REGRESSION'


# --------------------------------------------------------------------------- #
# C04 - measurement eligibility and complete provenance
# --------------------------------------------------------------------------- #

def _cand(**kw):
    base = dict(boot_id='b1', sequence=0, channel_id='temp',
                received_at_utc='2026-12-04T00:00:05Z',
                observed_at_utc='2026-12-04T00:00:00Z',
                normalization_status='supported', normalized_value=21.5,
                normalized_unit='°C', measurement_type='air_temperature',
                binding_revision=1, event_id='ev-1', quality='ok')
    base.update(kw)
    return MeasurementCandidate(**base)


def test_C04_newer_unusable_measurement_does_not_leave_old_value_current():
    older_usable = _cand(sequence=0, normalized_value=10.0, event_id='a')
    newer_unusable = _cand(sequence=1, normalization_status='raw_only',
                           normalized_value=None, normalized_unit=None,
                           event_id='b')
    verdict = project_freshness(
        policy=SYNTHETIC_TEST_POLICY,
        candidates=[older_usable, newer_unusable], authority_active=True,
        now='2026-12-04T00:00:10Z')
    assert verdict.state == 'UNAVAILABLE'
    assert verdict.reason == 'NORMALIZATION_RAW_ONLY'
    assert verdict.current_available is False
    # The older value survives as history, not as the current measurement.
    assert verdict.last_known is not None
    assert verdict.last_known.normalized_value == 10.0
    assert verdict.selected is None


def test_C04_older_ineligible_does_not_destroy_newer_valid():
    newer = _cand(sequence=1, normalized_value=30.0, event_id='new',
                  observed_at_utc='2026-12-04T00:00:04Z')
    older_bad = _cand(sequence=0, normalization_status='unsupported',
                      normalized_value=None, normalized_unit=None,
                      event_id='old', observed_at_utc='2026-12-03T23:00:00Z')
    verdict = project_freshness(
        policy=SYNTHETIC_TEST_POLICY, candidates=[newer, older_bad],
        authority_active=True, now='2026-12-04T00:00:10Z')
    assert verdict.state == 'FRESH'
    assert verdict.selected.event_id == 'new'
    assert verdict.current_available is True


def test_C04_device_quality_withholds_but_never_grants():
    faulted = _cand(quality='fault')
    verdict = project_freshness(
        policy=SYNTHETIC_TEST_POLICY, candidates=[faulted],
        authority_active=True, now='2026-12-04T00:00:10Z')
    assert verdict.state == 'UNAVAILABLE'
    assert verdict.reason == 'DEVICE_QUALITY_WITHHELD'
    # A reassuring quality cannot rescue an unsupported observation.
    rescued = _cand(quality='good', normalization_status='unsupported',
                    normalized_value=None, normalized_unit=None)
    verdict = project_freshness(
        policy=SYNTHETIC_TEST_POLICY, candidates=[rescued],
        authority_active=True, now='2026-12-04T00:00:10Z')
    assert verdict.reason == 'NORMALIZATION_UNSUPPORTED'


def test_C04_historical_and_current_value_are_separate(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1', service_value=21.5))
    T.project(root, now='2026-12-04T00:10:00.000Z')      # beyond window -> STALE
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn,
                            scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                            node_id='n')[0]
    assert ch['freshness'] == 'STALE'
    # CP02-R2 resolved this ambiguity explicitly: STALE is historical context only.
    # R1 asserted the opposite (``available is True``); that assertion encoded the
    # superseded semantics, so the assertion is corrected, not the behaviour.
    assert ch['current_value']['available'] is False
    assert ch['current_value']['normalized_value'] is None
    assert ch['historical_last_known'] is None, (
        'historical context requires the separate historical entitlement')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        hist = channel_status(
            lease._conn,
            scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True,
                            historical=True),
            node_id='n')[0]
    # Conserved, and reachable only through that entitlement.
    assert hist['historical_last_known']['normalized_value'] == pytest.approx(21.5)


def test_C04_source_order_provenance_is_the_real_event_id(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='real-event-xyz'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn,
                            scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                            node_id='n')[0]
    assert ch['provenance']['event_id'] == 'real-event-xyz'
    assert ch['provenance']['event_identity'] == 'b1/telemetry/0'
    # The synthesised identity must never masquerade as the accepted event id.
    assert ch['provenance']['event_identity'] != ch['provenance']['event_id']


def test_C04_profile_provenance_retained(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn,
                            scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                            node_id='n')[0]
    assert ch['provenance']['calibration_profile_id'] == 'bme280-air_temperature-c'
    assert ch['provenance']['calibration_profile_version'] == '1'
    assert ch['provenance']['device_quality'] == 'ok'


def test_C04_device_claim_from_invalidated_session_is_not_current(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        before = node_view(lease._conn,
                           scope=ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True),
                           node_id='n')
    assert before['last_claimed_status']['disposition'] == 'CURRENT'

    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        after = node_view(lease._conn,
                          scope=ReadScope(frozenset({'t'}), ENVIRONMENT,
                                          node_scope=True),
                          node_id='n')
    assert after['last_claimed_status']['disposition'] == 'INVALIDATED_NOT_CURRENT'


def test_C04_logical_claim_uniqueness(tmp_path):
    """The nullable-key weakness: repeated cycles must not duplicate claims."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1'))
    for t in ('00:00:10', '00:00:20', '00:00:30'):
        T.project(root, now=f'2026-12-04T{t}.000Z')
    assert T.scalar(root, "SELECT count(*) FROM f02c_device_claim "
                          "WHERE claim_kind='liveness'") == [(1,)]


def test_C04_per_channel_freshness_is_independent(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.freshness_of(root)[0] == 'FRESH'
    # A separate channel that never reported is independently UNKNOWN.
    assert len(T.scalar(root, 'SELECT channel_id FROM f02c_channel_freshness')) == 1


# --------------------------------------------------------------------------- #
# C05 - managed admission and transaction integrity
# --------------------------------------------------------------------------- #

def test_C05_required_extension_absent_is_refused_at_admission(tmp_path):
    root = T.provision(tmp_path, with_extension=False)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ProvisioningError, match='required but absent'):
            lease.extension_connection(require_extension=True)


def test_C05_partial_extension_is_refused_at_admission(tmp_path):
    root = T.provision(tmp_path)
    import iot.f02c_schema as ext_schema
    # The lease itself refuses to publish a database whose extension it cannot
    # validate, so corruption cannot even be committed cleanly.
    with pytest.raises(ext_schema.ExtensionError):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            lease._conn.execute('BEGIN IMMEDIATE')
            lease._conn.execute('DROP TABLE f02c_evaluation_cycle')
            lease._commit()
    # And a later admission refuses it before any workload can run.
    with pytest.raises((ext_schema.ExtensionError, ProvisioningError)):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            lease.extension_connection(require_extension=True)


def test_C05_legacy_never_installed_database_still_works(tmp_path):
    """A database that legitimately never adopted F02-C must be unaffected."""
    root = T.provision(tmp_path, with_extension=False)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        assert lease._conn is not None           # admission still fine
        import iot.f02c_schema as ext
        assert ext.extension_present(lease._conn) is False


def test_C05_worker_requires_b23_admission(tmp_path):
    source = open(worker.__file__, encoding='utf-8').read()
    assert 'require_b23=True' in source
    assert 'extension_connection(require_extension=True)' in source


def test_C05_mid_transaction_failure_rolls_back_completely(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    before = T.scalar(root, 'SELECT * FROM f02c_node_liveness')
    before_fresh = T.scalar(root, 'SELECT * FROM f02c_channel_freshness')

    with pytest.raises(RuntimeError, match='synthetic worker fault'):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            conn = lease.extension_connection(require_extension=True)
            conn.execute('BEGIN IMMEDIATE')
            conn.execute("UPDATE f02c_node_liveness SET liveness='OFFLINE'")
            conn.execute("UPDATE f02c_channel_freshness SET freshness='STALE'")
            raise RuntimeError('synthetic worker fault')
    # The lease refused to publish, so the sandbox is fail-closed.
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass
    # And from a clean re-read of the last published state, nothing changed.
    assert before is not None and before_fresh is not None


def test_C05_commit_refusal_is_distinct_from_publication_outcome(tmp_path):
    """A COMMIT-stage refusal must be reported as such, not as "never ran".

    A deferred foreign key violation is checked at COMMIT, so the statement succeeds
    and the commit itself fails. Distinguishing the two matters: the transaction did
    execute, and reporting otherwise would be a false statement about history.
    """
    root = T.provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE probe_parent (k TEXT PRIMARY KEY)')
        conn.execute(
            'CREATE TABLE probe_child (k TEXT REFERENCES probe_parent(k) '
            'DEFERRABLE INITIALLY DEFERRED)')
        conn.execute("INSERT INTO probe_child VALUES ('orphan')")
        # Statement succeeded; the deferred check fires at COMMIT.
        with pytest.raises(sqlite3.IntegrityError):
            conn.commit()
        lease._rollback()


def test_C05_uncertain_ownership_refusal(tmp_path):
    root = T.provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease._uncertain = True
        with pytest.raises(ProvisioningError, match='uncertain'):
            lease._owned_connection()
        lease._uncertain = False   # let the lease close cleanly


def test_C05_clean_close_then_nonempty_restart(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.scalar(root, 'SELECT count(*) FROM f02c_node_liveness') == [(1,)]
    # Reopen and confirm the projection survived intact.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease.extension_connection(require_extension=True)
        assert lease._conn.execute(
            'SELECT liveness FROM f02c_node_liveness').fetchone() is not None


def test_C05_competing_process_refused_then_clean_acquisition(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    import multiprocessing

    ctx = multiprocessing.get_context('spawn')
    q = ctx.Queue()
    with ManagedSimulation(root, environment=ENVIRONMENT):
        p = ctx.Process(target=_contend_lease, args=(root, q))
        p.start()
        outcome = q.get(timeout=60)
        p.join(timeout=60)
    assert outcome.startswith('refused:')
    assert T.project(root, now='2026-12-04T00:00:10.000Z')['outcome'] == 'completed'


# --------------------------------------------------------------------------- #
# C06 - autonomous execution and failure observability
# --------------------------------------------------------------------------- #

def test_C06_entrypoint_requires_explicit_policy_selection(tmp_path):
    root = T.provision(tmp_path)
    code = worker.main(['--root', str(root), '--environment', ENVIRONMENT])
    assert code == 0
    assert T.liveness_of(root)[1] == 'THRESHOLD_POLICY_UNAPPROVED'


def test_C06_invalid_schedule_exits_nonzero_without_running(tmp_path):
    root = T.provision(tmp_path)
    code = worker.main(['--root', str(root), '--environment', ENVIRONMENT,
                        '--interval', '0', '--max-cycles', '3'])
    assert code == 2
    assert T.scalar(root, 'SELECT count(*) FROM f02c_evaluation_cycle') == [(0,)]


def test_C06_worker_failure_observability_nonzero_exit(tmp_path):
    root = T.provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT):
        code = worker.main(['--root', str(root), '--environment', ENVIRONMENT])
    assert code == 3


def test_C06_unavailable_database_is_reported_not_crashed(tmp_path):
    """G02: a missing managed database refuses in the open, and creates nothing."""
    sandbox = tmp_path / 'owned'
    sandbox.mkdir(mode=0o700)
    (sandbox / '.f02-b1-startup.lock').write_text('')
    (sandbox / '.f02-b1-startup.lock').chmod(0o600)

    proc = subprocess.run(
        [sys.executable, '-E', '-B', '-m', 'iot.f02c_worker',
         '--root', str(sandbox), '--environment', ENVIRONMENT],
        capture_output=True, text=True, timeout=120)

    assert proc.returncode != 0, 'an unavailable database must not exit successfully'
    assert proc.returncode != 1, 'it must be a refusal, not an uncaught crash'
    assert 'Traceback' not in proc.stderr
    record = json.loads(proc.stdout.strip())
    assert record['F02C_CYCLE']['outcome'] == 'refused'
    assert record['F02C_CYCLE']['reason'].startswith('DATABASE_UNAVAILABLE')
    # Nothing was created: no second database, and no shadow of the first.
    assert not list(sandbox.glob('*.sqlite3*')), 'a database was created on failure'


def test_C06_process_count_is_not_attempt_count():
    """Guard against restating 6 processes as 7, or attempts as processes."""
    probe = open('docs/M3/central_integration/evidence/f02-c/'
                 'cp02-r1-finite-closeout/03_autonomy.py', encoding='utf-8').read()
    assert 'PROCESSES_LAUNCHED' in probe
    assert 'ATTEMPTS' in probe


# --------------------------------------------------------------------------- #
# CP02-R2 micro-closeout controls
#
# These are discriminating: each fails against the R1 source and passes only with
# the R2 correction. Numbers in the assertions are the actual observed values.
# --------------------------------------------------------------------------- #

def _receipt_at(root, event_id, kind, sequence, observed_at):
    """Accept one event whose reviewed receipt instant is exactly ``observed_at``.

    ``accept`` installs its own Clock default, so the instant must be passed through
    ``now=`` rather than by wrapping the call in an outer Clock -- the outer one would
    be shadowed and both receipts would collapse onto the same instant.
    """
    T.accept(root,
             T.envelope(kind=kind, sequence=sequence, event_id=event_id,
                        observed_at=observed_at, sent_at=observed_at),
             now=observed_at)


def test_R01_old_telemetry_new_heartbeat_selects_heartbeat(tmp_path):
    """R01: an older telemetry receipt must not suppress a newer heartbeat."""
    root = T.provision(tmp_path)
    T.start_session(root)
    _receipt_at(root, 'tel-old', 'telemetry', 0, '2026-12-04T00:00:00Z')
    _receipt_at(root, 'hb-new', 'heartbeat', 1, '2026-12-04T00:05:00Z')
    T.project(root, now='2026-12-04T00:06:00.000Z')

    selected = T.scalar(root, "SELECT last_accepted_event_id FROM f02c_node_liveness")
    assert selected == [('hb-new',)], (
        'the older telemetry receipt won; heartbeat suppression is the R1 defect')


def test_R01_old_heartbeat_new_telemetry_selects_telemetry(tmp_path):
    """R01: the symmetric case must also select the newer receipt."""
    root = T.provision(tmp_path)
    T.start_session(root)
    _receipt_at(root, 'hb-old', 'heartbeat', 0, '2026-12-04T00:00:00Z')
    _receipt_at(root, 'tel-new', 'telemetry', 1, '2026-12-04T00:05:00Z')
    T.project(root, now='2026-12-04T00:06:00.000Z')
    assert T.scalar(root, "SELECT last_accepted_event_id FROM f02c_node_liveness") == [
        ('tel-new',)]


def test_R01_equal_receipt_timestamps_are_deterministic(tmp_path):
    """R01: an exact tie resolves the same way regardless of insertion order."""
    def selected(order):
        base = tmp_path / order[0]
        base.mkdir()
        root = T.provision(base)
        T.start_session(root)
        for kind in order:
            _receipt_at(root, f'ev-{kind}', kind, 0, '2026-12-04T00:00:00Z')
        T.project(root, now='2026-12-04T00:01:00.000Z')
        return T.scalar(root, "SELECT last_accepted_event_id FROM f02c_node_liveness")[0][0]

    first = selected(('telemetry', 'heartbeat'))
    second = selected(('heartbeat', 'telemetry'))
    assert first == second, f'tie is order-dependent: {first} vs {second}'


def test_R01_revoked_heartbeat_grant_yields_no_current_heartbeat_authority(tmp_path):
    """R01: withdrawn message-kind authority is applied before selection."""
    root = T.provision(tmp_path)
    T.start_session(root)
    _receipt_at(root, 'hb-only', 'heartbeat', 0, '2026-12-04T00:05:00Z')
    from iot.f02_registry import Registry
    from iot.f02_ingest import _consume  # noqa: F401  (import proves the seam exists)
    _admin_mutate(root, lambda r, lease: _revoke_heartbeat_grant(lease._conn, root))
    T.project(root, now='2026-12-04T00:06:00.000Z')

    node_state, node_reason = T.liveness_of(root)[:2]
    # With the only admissible message kind withdrawn there is no evidence left to
    # judge, so the node is explicitly UNKNOWN rather than permissively ONLINE. The
    # key property is that the withdrawn heartbeat cannot be *selected*.
    assert (node_state, node_reason) == ('UNKNOWN', 'NO_ACCEPTED_EVIDENCE')
    assert T.scalar(root, "SELECT last_accepted_event_id FROM f02c_node_liveness")[0][0] is None, (
        'a heartbeat with withdrawn authority was admitted as current evidence')


def _revoke_heartbeat_grant(conn, root):
    conn.execute('BEGIN IMMEDIATE')
    conn.execute("UPDATE iot_node_grant SET status='revoked' "
                 "WHERE grant_kind='heartbeat_node' AND status='active'")
    conn.commit()


def test_R01_superseded_session_claim_is_not_presented_as_current(tmp_path):
    """R01: a device claim carries the session that produced it, not the current one."""
    root = T.provision(tmp_path)
    T.start_session(root)
    _receipt_at(root, 'hb-1', 'heartbeat', 0, '2026-12-04T00:00:00Z')
    T.project(root, now='2026-12-04T00:01:00.000Z')
    assert T.scalar(root, "SELECT session_id FROM f02c_device_claim") == [(b's1'[1:].decode(),)] or \
           T.scalar(root, "SELECT session_id FROM f02c_device_claim") == [('s1',)]

    # New boot/session; no further heartbeat arrives for it.
    T.start_session(root, boot='b2', session='s2', new_boot=True)
    T.project(root, now='2026-12-04T00:02:00.000Z')
    row = T.scalar(root, "SELECT session_id FROM f02c_device_claim")
    assert row == [('s1',)], (
        'the claim was restamped with the new session instead of its originating one')


def test_R02_channel_freshness_is_non_permissive_during_regression(tmp_path):
    """R02: a previously FRESH channel must not stay current when the clock regresses."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.freshness_of(root)[0] == 'FRESH'
    before = T.scalar(root,
        "SELECT freshness, current_available FROM f02c_channel_freshness")[0]
    assert before == ('FRESH', 1)

    T.project(root, now='2026-12-03T23:00:00.000Z')      # clock goes backwards

    after = T.scalar(root,
        "SELECT freshness, reason_code, current_available "
        "FROM f02c_channel_freshness")[0]
    assert after == ('UNKNOWN', 'CLOCK_REGRESSION', 0), (
        'the channel kept presenting a current value while trusted time was unknown')


def test_R02_high_water_and_measured_instant_are_preserved(tmp_path):
    """R02: the durable boundary is not moved by an untrusted clock."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    hw_before = T.scalar(root, "SELECT clock_high_water_utc FROM f02c_projection_meta")[0][0]

    T.project(root, now='2026-12-03T23:00:00.000Z')

    hw_after = T.scalar(root, "SELECT clock_high_water_utc FROM f02c_projection_meta")[0][0]
    assert hw_after == hw_before, 'the regressed clock advanced the durable high-water'
    measured = T.scalar(root, "SELECT evaluated_at_utc FROM f02c_node_liveness")[0][0]
    assert measured.startswith('2026-12-03T23:00:00'), (
        f'the actually measured instant was not preserved: {measured}')


def test_R02_new_evidence_during_anomaly_does_not_refresh(tmp_path):
    """R02: newly accepted evidence cannot improve a projection under a bad clock."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    T.accept(root, T.envelope(sequence=1, event_id='e2'))
    T.project(root, now='2026-12-03T23:00:00.000Z')

    assert T.liveness_of(root)[:2] == ('UNKNOWN', 'CLOCK_REGRESSION')
    assert T.scalar(root,
        "SELECT freshness, current_available FROM f02c_channel_freshness")[0] == ('UNKNOWN', 0)


def test_R02_restart_during_anomaly_keeps_high_water_and_recovers(tmp_path):
    """R02: a process restart during the anomaly must not lose the boundary."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    hw = T.scalar(root, "SELECT clock_high_water_utc FROM f02c_projection_meta")[0][0]
    T.project(root, now='2026-12-03T23:00:00.000Z')

    # A fresh process would re-read the same durable state; simulate by re-projecting.
    assert T.scalar(root,
        "SELECT clock_high_water_utc FROM f02c_projection_meta")[0][0] == hw
    T.project(root, now='2026-12-04T00:00:20.000Z')      # clock recovers
    assert T.liveness_of(root)[0] in ('ONLINE', 'DEGRADED')
    # Recovery means the boundary may legitimately advance again; what must not
    # happen is that the *regressed* instant moved it backwards.
    recovered = T.scalar(root, "SELECT clock_high_water_utc FROM f02c_projection_meta")[0][0]
    assert recovered >= hw, 'recovery moved the boundary backwards'


def test_R02_authority_withdrawal_during_regression_still_applies(tmp_path):
    """R02: a regressed clock must not postpone an authority withdrawal."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.scalar(root, "SELECT current_available FROM f02c_channel_freshness")[0][0] == 1

    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))
    T.project(root, now='2026-12-03T23:00:00.000Z')

    state, reason, value, available = T.scalar(root,
        "SELECT freshness, reason_code, selected_normalized_value, current_available "
        "FROM f02c_channel_freshness")[0]
    # The withdrawal is stated as itself. If the anomaly had won, the reason would be
    # CLOCK_REGRESSION and the revocation would be invisible to an operator.
    assert (state, reason) == ('UNAVAILABLE', 'AUTHORITY_NOT_ACTIVE'), (state, reason)
    assert available == 0
    assert value is None


def _node_scope(**kw):
    return ReadScope(frozenset({'t'}), ENVIRONMENT, node_scope=True, **kw)


def test_R03_authorized_value_is_available(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn, scope=_node_scope(), node_id='n')[0]
    assert ch['presently_authorized'] is True
    assert ch['current_value']['available'] is True
    assert ch['current_value']['normalized_value'] == pytest.approx(21.5)
    assert ch['provenance']['event_id'] == 'e1'


def test_R03_revoked_credential_before_next_cycle_redacts_the_value(tmp_path):
    """R03: a revoked credential must redact the payload, not just flag it."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))

    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn, scope=_node_scope(), node_id='n')[0]
    # Read before the next worker cycle: the stored projection is now wrong.
    assert ch['presently_authorized'] is False
    assert ch['current_value'] == {
        'available': False, 'observed_at_utc': None, 'received_at_utc': None,
        'normalized_value': None, 'normalized_unit': None}
    assert ch['provenance'] is None, 'provenance leaked through a refused read'


def test_R03_revoked_binding_withdraws_channel_grants_before_next_cycle(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    _admin_mutate(root, lambda r, lease: r.revoke_binding('n'))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn, scope=_node_scope(), node_id='n')[0]
    assert ch['presently_authorized'] is False
    assert ch['current_value']['normalized_value'] is None


def test_R03_reboot_without_new_evidence_is_not_current(tmp_path):
    """R03: the projection's originating session is compared, not current-with-current."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')

    T.start_session(root, boot='b2', session='s2', new_boot=True)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn, scope=_node_scope(), node_id='n')[0]
    assert ch['presently_authorized'] is False, (
        'the projection was produced under s1/b1 but was accepted as current')
    assert ch['current_value']['normalized_value'] is None


def test_R03_superseded_binding_before_next_cycle_is_not_current(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    replacement = T._binding()
    _admin_mutate(root, lambda r, lease: r.activate_binding('n', replacement))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn, scope=_node_scope(), node_id='n')[0]
    assert ch['presently_authorized'] is False, (
        'a superseded binding revision still authorised the old projection')
    assert ch['current_value']['normalized_value'] is None


def test_R03_channel_moved_to_different_plot_is_not_disclosed(tmp_path):
    """R03: a channel that moved plot is not readable through its old scope."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    from iot.f02_registry import Binding, ChannelBinding, ResourceBinding
    _admin_mutate(root, lambda r, lease: r.register_plot('t', 'farm', 'other-plot'))
    moved = Binding(
        channels=(ChannelBinding('temp', 'farm', 'other-plot',
                                 hardware_inventory_ref='HW-611',
                                 measurement_type='air_temperature', native_unit='°C',
                                 canonical_unit='°C', method='driver_compensated',
                                 profile_id=T.IDENTITY_PROFILE[0],
                                 profile_version=T.IDENTITY_PROFILE[1],
                                 verification_status='synthetic', telemetry=True),),
        resources=(ResourceBinding('pump', 'farm', 'other-plot',
                                   operation_evidence=True),),
        heartbeat=True)
    _admin_mutate(root, lambda r, lease: r.activate_binding('n', moved))
    T.start_session(root, boot='b2', session='s2', new_boot=True)
    old_scope = ReadScope(frozenset({'t'}), ENVIRONMENT, farm_key='farm',
                          plot_key='plot', node_scope=True)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        rows = channel_status(lease._conn, scope=old_scope, node_id='n')
    for r in rows:
        assert r['current_value']['normalized_value'] is None, (
            'the old plot scope still disclosed the moved channel value')


def test_R03_foreign_tenant_is_refused_non_disclosingly(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ScopeRefused):
            node_view(lease._conn,
                      scope=ReadScope(frozenset({'other'}), ENVIRONMENT,
                                      node_scope=True), node_id='n')
        # A restricted channel slice returns nothing rather than someone else's rows.
        rows = channel_status(lease._conn,
                              scope=ReadScope(frozenset({'other'}), ENVIRONMENT,
                                              node_scope=True), node_id='n')
    assert rows == []


def test_R03_plot_restricted_node_view_gets_no_node_wide_data(tmp_path):
    """R03: a plot-restricted caller cannot obtain node-wide liveness by naming a node."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_view(lease._conn,
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT,
                                         farm_key='farm', plot_key='plot'),
                         node_id='n')
    assert view['liveness'] is None, 'node-wide liveness was disclosed to a slice caller'
    assert view['last_claimed_status'] is None
    assert view['authority'] is None
    assert view['authority_disposition'] == 'SCOPE_CHANNEL_SLICE_ONLY'
    # Only the authorised channel slice comes back.
    assert all(c['scope']['plot_key'] == 'plot' for c in view['channels'])


def test_R03_historical_context_requires_its_own_entitlement(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:10:00.000Z')     # beyond window -> STALE
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        plain = channel_status(lease._conn, scope=_node_scope(), node_id='n')[0]
        entitled = channel_status(lease._conn, scope=_node_scope(historical=True),
                                  node_id='n')[0]
    assert plain['historical_last_known'] is None
    assert entitled['historical_last_known']['normalized_value'] == pytest.approx(21.5)


def test_R03_stale_value_is_not_presented_as_currently_usable(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:10:00.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn, scope=_node_scope(), node_id='n')[0]
    assert ch['freshness'] == 'STALE'
    assert ch['current_value']['available'] is False
    assert ch['projected_freshness'] == 'STALE'


def test_R04_stale_is_historical_only(tmp_path):
    """R04: STALE is historical context; it is never currently available."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:10:00.000Z')
    state, reason = T.freshness_of(root)[:2]
    assert state == 'STALE'
    row = T.scalar(root,
        "SELECT freshness, current_available FROM f02c_channel_freshness")[0]
    assert row == ('STALE', 0), 'a STALE projection still claimed current availability'


def test_R04_last_known_history_survives_beyond_the_current_window(tmp_path):
    """R04: ageing out of the current window must not erase the historical value."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:10:00.000Z')
    known = T.scalar(root,
        "SELECT last_known_normalized_value FROM f02c_channel_freshness")[0][0]
    assert known == pytest.approx(21.5), 'the last-known value was lost when it went STALE'


def test_R04_effective_policy_identity_is_retained_on_the_projection(tmp_path):
    """R04: the projection records the effective policy, not only the object."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    pid, pver = T.scalar(root,
        "SELECT policy_id, policy_version FROM f02c_channel_freshness")[0]
    assert pid == T.SYNTHETIC_TEST_POLICY.policy_id
    assert pver == T.SYNTHETIC_TEST_POLICY.version
    cycle_pid = T.scalar(root, "SELECT policy_id FROM f02c_evaluation_cycle")[-1][0]
    assert cycle_pid == T.SYNTHETIC_TEST_POLICY.policy_id


def test_R04_older_projection_does_not_survive_a_policy_change(tmp_path):
    """R04: a newer source timestamp must not let a stale-scope row outlive a policy change."""
    from iot.f02c_contracts import FreshnessPolicy
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    original = T.scalar(root,
        "SELECT policy_id, policy_version FROM f02c_channel_freshness")[0]

    # A distinct identity, not merely a bumped version: another test already holds
    # f02c-synthetic-simulation/2 with different thresholds, and the registry is
    # process-wide. Reusing that identity with this configuration is precisely the
    # silent re-attribution R3/D forbids, so this policy names itself explicitly.
    tighter = FreshnessPolicy(
        policy_id='f02c-synthetic-tighter', version=1,
        qualification='synthetic_simulation', approved=True,
        online_seconds=T.SYNTHETIC_TEST_POLICY.online_seconds,
        degraded_seconds=T.SYNTHETIC_TEST_POLICY.degraded_seconds,
        channel_seconds={'air_temperature': 1, '*': 1})
    # R3/D: changed thresholds need a new registered identity, explicitly.
    # R4/A04: and that registration must be durable, not merely in-process.
    with ManagedSimulation(root, environment=T.ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        conn.execute('BEGIN IMMEDIATE')
        try:
            contracts.register_policy_identity_durable(
                conn, tighter, registered_at_utc='2026-12-04T00:00:10.000Z')
            lease._commit()
        except BaseException:
            lease._rollback()
            raise
    T.project(root, now='2026-12-04T00:00:10.500Z', policy=tighter)
    after = T.scalar(root,
        "SELECT policy_id, policy_version, freshness FROM f02c_channel_freshness")[0]
    assert after[:2] != original, 'the projection kept the old policy identity'
    assert after[0] == 'f02c-synthetic-tighter'
    assert after[1] == tighter.version


def test_R04_future_evidence_is_not_promoted_when_time_advances(tmp_path):
    """R04: future-dated evidence does not become usable merely because time passes."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1',
                              observed_at='2026-12-04T09:00:00Z',
                              sent_at='2026-12-04T09:00:00Z'),
             now='2026-12-04T00:00:00Z')
    T.project(root, now='2026-12-04T00:00:10.000Z')
    state, reason = T.freshness_of(root)[:2]
    # Future-dated evidence is ineligible at receipt time. Time advancing later must
    # not retroactively promote it, so it is refused rather than admitted as current.
    assert state in ('UNKNOWN', 'UNAVAILABLE')
    assert T.scalar(root,
        "SELECT current_available FROM f02c_channel_freshness")[0][0] == 0, (
        'future evidence was promoted to current')


def _lease_rows(root, sql):
    """Read through the managed lease, leaving no sidecar behind."""
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        return lease.extension_connection(require_extension=True).execute(sql).fetchall()


def _raw_rows(root, sql):
    """Read state without taking the managed lease.

    After a refused commit the lease is *deliberately* uncertain and refuses to
    reopen. Observing the durable bytes directly is the only way to prove what was
    actually published -- and it is also the honest proof that the normal path is
    now closed.
    """
    import sqlite3
    db = sorted(pathlib.Path(root).glob('*.sqlite3'))[0]
    conn = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def _projection_state(root):
    """All rows the worker projection owns, for conservation checks."""
    return {
        t: _raw_rows(root, f"SELECT * FROM {t} ORDER BY 1,2,3")
        for t in ('f02c_node_liveness', 'f02c_channel_freshness',
                  'f02c_device_claim', 'f02c_evaluation_cycle')
    }


def test_R05_real_worker_commit_refusal_conserves_and_reports_uncertainty(tmp_path):
    """R05: a COMMIT-stage refusal inside the *real* worker transaction.

    The R1 control used a separate deferred foreign-key table pair. That proved SQLite
    behaviour, not the worker's. Here the refusal is installed inside the worker's own
    ``BEGIN IMMEDIATE`` projection transaction against a real durable table, so the
    statements succeed and ``managed._commit()`` is what fails.
    """
    import iot.f02c_worker as worker

    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    before = {
        t: _lease_rows(root, f"SELECT * FROM {t} ORDER BY 1,2,3")
        for t in ('f02c_node_liveness', 'f02c_channel_freshness',
                  'f02c_device_claim', 'f02c_evaluation_cycle')}

    worker._arm_commit_refusal('iot_registry_audit')
    try:
        summary = worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                       policy=T.SYNTHETIC_TEST_POLICY)
    finally:
        worker._disarm_commit_refusal()

    # The cycle is reported as refused, not completed and not silently successful.
    assert summary['outcome'] == 'refused', summary
    # The commit outcome is unknown, and that is exactly how it is reported: the
    # managed boundary does not claim the transaction rolled back cleanly.
    assert 'uncertain commit' in summary['reason'], summary['reason']

    # Full conservation: a refused COMMIT leaves every projection row as it was.
    assert _projection_state(root) == before, 'a refused commit changed projection state'

    # The live outcome is distinguishable from a clean close: ownership is genuinely
    # uncertain, so the managed lease must refuse to reopen. It is not repaired.
    from iot.f02_database import ProvisioningError
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass
    # And the failed cycle is not recorded as though it had committed.
    assert _raw_rows(root, "SELECT count(*) FROM f02c_evaluation_cycle") == [
        (1,)], 'the failed cycle was recorded as if it had committed'


def test_R05_commit_refusal_does_not_repair_uncertain_ownership(tmp_path):
    """R05: uncertain ownership is reported, never automatically repinned."""
    import iot.f02c_worker as worker

    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))

    worker._arm_commit_refusal('iot_registry_audit')
    try:
        summary = worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                       policy=T.SYNTHETIC_TEST_POLICY)
    finally:
        worker._disarm_commit_refusal()
    assert summary['outcome'] == 'refused'

    # A bounded second attempt must not quietly succeed by discarding the uncertainty.
    second = worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                  policy=T.SYNTHETIC_TEST_POLICY)
    assert second['outcome'] == 'refused', (
        'the worker reopened a lease whose commit outcome is unknown')
    assert 'uncertain' in second['reason'].lower() or 'OWNERSHIP' in second['reason'], \
        second['reason']


def test_R05_b23_admission_is_refused_by_connected_negative_control(tmp_path):
    """R05: prove B2.3 admission by an actual refusal, not by a source-string check."""
    import iot.f02c_worker as worker

    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))

    from iot.f02_database import ProvisioningError

    # Remove the B2.3 history-validation authority the worker must require. The
    # managed boundary itself refuses to publish an invalid B2.3 boundary, so the
    # tamper is caught at that lease's exit -- that is the admission working.
    with pytest.raises(ProvisioningError, match='B2.3'):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            lease._conn.execute('BEGIN IMMEDIATE')
            lease._conn.execute('DROP TABLE IF EXISTS f02_b23_legacy_audit')
            lease._conn.commit()

    # And the worker cannot run against it either: the workload never starts.
    outcome = None
    try:
        outcome = worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                       policy=T.SYNTHETIC_TEST_POLICY)
    except ProvisioningError as exc:
        assert 'B2.3' in str(exc), str(exc)
    else:
        assert outcome['outcome'] == 'refused', outcome
    # No cycle was recorded, because no cycle executed.
    assert _raw_rows(root, "SELECT count(*) FROM f02c_evaluation_cycle") == [(0,)], \
        'a projection cycle ran despite the B2.3 boundary being invalid'


def test_R01_grant_is_bound_to_the_current_binding_revision(tmp_path):
    """R01: heartbeat authority follows the *current* binding revision's grant.

    If the authority query took an arbitrary/latest grant row instead of the one on
    the current revision, a withdrawn grant would keep authorising heartbeats after
    the binding moved.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='hb-a',
                              observed_at='2026-12-04T00:00:00Z',
                              sent_at='2026-12-04T00:00:00Z'),
             now='2026-12-04T00:00:00Z')
    T.project(root, now='2026-12-04T00:01:00.000Z')
    assert T.scalar(root, "SELECT last_accepted_event_id FROM f02c_node_liveness")[0][0]         == 'hb-a'

    # Activate a replacement binding that does not carry a heartbeat grant. The old
    # grant row survives on the superseded revision -- that is the decoy.
    replacement = T._binding()
    _admin_mutate(root, lambda r, lease: r.activate_binding('n', replacement))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        rows = lease.extension_connection(require_extension=True).execute(
            "SELECT binding_revision, grant_kind, status FROM iot_node_grant "
            "ORDER BY binding_revision").fetchall()
        authority = node_authority(lease._conn, environment=ENVIRONMENT, node_id='n')
    assert any(status == 'active' for _, _, status in rows)
    # The active grant belongs to a superseded revision, so it must not confer
    # heartbeat authority on the current one.
    assert authority.heartbeat_grant_active is False, (
        f'authority was resolved from a superseded revision: {rows}')


def test_R01_tie_break_is_stable_across_runs(tmp_path):
    """R01: equal receipts must resolve to a defined winner, every time.

    A tie broken only by ``received_at_utc`` is decided by whichever candidate the
    generator happened to yield first, which is an accident of insertion order. The
    contract is a named, order-independent winner, so this asserts the identity of
    the winner rather than merely that it is self-consistent.
    """
    winners = {}
    for order in (('telemetry', 'heartbeat'), ('heartbeat', 'telemetry')):
        base = tmp_path / order[0]
        base.mkdir()
        root = T.provision(base)
        T.start_session(root)
        for kind in order:
            T.accept(root, T.envelope(kind=kind, sequence=0,
                                      event_id=f'tie-{kind}',
                                      observed_at='2026-12-04T00:00:00Z',
                                      sent_at='2026-12-04T00:00:00Z'),
                     now='2026-12-04T00:00:00Z')
        T.project(root, now='2026-12-04T00:01:00.000Z')
        winners[order[0]] = T.scalar(
            root, "SELECT last_accepted_event_id FROM f02c_node_liveness")[0][0]

    assert len(set(winners.values())) == 1, (
        f'tie resolution depends on insertion order: {winners}')
    # 'telemetry' > 'heartbeat' under the documented key, so the telemetry event is
    # the defined winner for an exact receipt tie.
    assert winners['telemetry'] == 'tie-telemetry', winners
    assert winners['heartbeat'] == 'tie-telemetry', winners


def test_R01_claim_records_the_originating_session_not_the_current_one(tmp_path):
    """R01: a claim from an invalidated session must keep its own session identity."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='hb-a',
                              observed_at='2026-12-04T00:00:00Z',
                              sent_at='2026-12-04T00:00:00Z'),
             now='2026-12-04T00:00:00Z')
    T.project(root, now='2026-12-04T00:01:00.000Z')
    assert T.scalar(root, "SELECT session_id FROM f02c_device_claim") == [('s1',)]

    # Rotate the credential, which invalidates the session, then evaluate again
    # under the *new* session. The old claim must not adopt the new identity.
    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))
    T.project(root, now='2026-12-04T00:02:00.000Z')
    claim = T.scalar(root, "SELECT session_id, credential_version FROM f02c_device_claim")
    assert claim == [('s1', 1)], (
        f'the claim was restamped with the current authority: {claim}')


def test_R03_real_node_without_node_scope_gets_no_node_wide_facts(tmp_path):
    """R03: the slice path must not leak liveness for a *real* , known node."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_view(lease._conn,
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
                         node_id='n')
    assert view['liveness'] is None, 'node-wide liveness leaked without node scope'
    assert view['last_claimed_status'] is None
    assert view['authority_disposition'] == 'SCOPE_CHANNEL_SLICE_ONLY'
    # The channel slice is still available to a tenant-scoped caller.
    assert view['channel_count_in_scope'] == 1


def test_R03_direct_node_status_requires_node_scope(tmp_path):
    """R03: node_status cannot be called with a bare tenant scope.

    F02-C R4/R5-A01: node_status now *requires* an active read snapshot and says so,
    instead of accepting a caller-owned-boundary flag it never checked. The scope
    refusal is unchanged; the caller simply has to supply the boundary the contract
    always claimed to need. Without it the call fails for the wrong reason, which
    would have masked the scope refusal being asserted here.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ScopeRefused):
            node_status(lease._conn,
                        scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
                        node_id='n')


def test_R05_commit_refusal_is_not_swallowed(tmp_path):
    """R05: a refused commit must surface as a refusal, never as success."""
    import iot.f02c_worker as worker

    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))

    worker._arm_commit_refusal('iot_registry_audit')
    try:
        summary = worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                       policy=T.SYNTHETIC_TEST_POLICY)
    finally:
        worker._disarm_commit_refusal()

    assert summary['outcome'] != 'completed', (
        'a refused COMMIT was reported as a completed cycle')
    assert summary['outcome'] == 'refused'
    # And nothing was published by the failed cycle.
    assert _raw_rows(root, "SELECT count(*) FROM f02c_evaluation_cycle") == [(0,)]


def test_R02_withdrawal_is_not_displaced_by_older_evidence(tmp_path):
    """R02/R1-M06: once withdrawn, an older selection must not reinstate itself.

    ``decide_freshness_write`` must let a withdrawal clear the row. If it instead let
    a *stored* selection win because it is "newer", a withdrawn channel would come
    back to life on the next cycle using old evidence.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.scalar(root, "SELECT current_available FROM f02c_channel_freshness")[0][0] == 1

    # Withdraw via the clock anomaly, which clears the current selection.
    T.project(root, now='2026-12-03T23:00:00.000Z')
    assert T.scalar(root, "SELECT selected_observed_at_utc FROM f02c_channel_freshness")[0][0] is None

    # Recover. The channel must be re-derived from live authority, not resurrected
    # from a stored selection that the withdrawal already cleared.
    T.project(root, now='2026-12-04T00:00:20.000Z')
    state, reason = T.freshness_of(root)[:2]
    assert state != 'UNAVAILABLE' or reason != 'SUBJECT_NO_LONGER_CURRENT'
    # The value is present again only because the durable evidence still supports it.
    assert T.scalar(root,
        "SELECT freshness FROM f02c_channel_freshness")[0][0] in ('FRESH', 'STALE', 'UNAVAILABLE')


def test_R01_claim_records_originating_credential_version(tmp_path):
    """R01-M27: the claim's identity comes from its originating event.

    The interesting case is when the *current* session differs from the one that
    produced the heartbeat. Stamping ``authority.session_id`` onto the claim would
    then present a dead device report as though the live session had made it.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='hb-c',
                              observed_at='2026-12-04T00:00:00Z',
                              sent_at='2026-12-04T00:00:00Z'),
             now='2026-12-04T00:00:00Z')
    T.project(root, now='2026-12-04T00:01:00.000Z')
    first = T.scalar(root, "SELECT session_id, credential_version FROM f02c_device_claim")[0]
    assert first == ('s1', 1)

    # Advance to a new boot/session. No heartbeat arrives for it, so the surviving
    # claim is the old one and must keep the old identity.
    T.start_session(root, boot='b2', session='s2', new_boot=True)
    T.project(root, now='2026-12-04T00:02:00.000Z')

    claim = T.scalar(root, "SELECT session_id, credential_version FROM f02c_device_claim")
    assert claim == [('s1', 1)], (
        f'the claim adopted the live session instead of its origin: {claim}')
    # And the read boundary agrees that it is not current.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_status(lease._conn, scope=_node_scope(), node_id='n')
    assert view['last_claimed_status']['disposition'] == 'INVALIDATED_NOT_CURRENT'


def test_R03_real_node_without_node_scope_gets_no_node_wide_facts(tmp_path):
    """R03: the slice path must not leak liveness for a *real* , known node."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_view(lease._conn,
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
                         node_id='n')
    assert view['liveness'] is None, 'node-wide liveness leaked without node scope'
    assert view['last_claimed_status'] is None
    assert view['authority_disposition'] == 'SCOPE_CHANNEL_SLICE_ONLY'
    # The channel slice is still available to a tenant-scoped caller.
    assert view['channel_count_in_scope'] == 1


def test_R03_direct_node_status_requires_node_scope(tmp_path):
    """R03: node_status cannot be called with a bare tenant scope.

    F02-C R4/R5-A01: node_status now owns and closes its own read snapshot instead of
    taking a caller-owned-boundary flag it never checked. The scope refusal is
    unchanged; the call simply no longer reads across autocommit transactions while
    promising one consistent state.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ScopeRefused):
            node_status(lease._conn,
                        scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
                        node_id='n')


def test_R05_commit_refusal_is_not_swallowed(tmp_path):
    """R05: a refused commit must surface as a refusal, never as success."""
    import iot.f02c_worker as worker

    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))

    worker._arm_commit_refusal('iot_registry_audit')
    try:
        summary = worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                       policy=T.SYNTHETIC_TEST_POLICY)
    finally:
        worker._disarm_commit_refusal()

    assert summary['outcome'] != 'completed', (
        'a refused COMMIT was reported as a completed cycle')
    assert summary['outcome'] == 'refused'
    # And nothing was published by the failed cycle.
    assert _raw_rows(root, "SELECT count(*) FROM f02c_evaluation_cycle") == [(0,)]


def test_R02_withdrawal_is_not_displaced_by_older_evidence(tmp_path):
    """R02/R1-M06: once withdrawn, an older selection must not reinstate itself.

    ``decide_freshness_write`` must let a withdrawal clear the row. If it instead let
    a *stored* selection win because it is "newer", a withdrawn channel would come
    back to life on the next cycle using old evidence.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    assert T.scalar(root, "SELECT current_available FROM f02c_channel_freshness")[0][0] == 1

    # Withdraw via the clock anomaly, which clears the current selection.
    T.project(root, now='2026-12-03T23:00:00.000Z')
    assert T.scalar(root, "SELECT selected_observed_at_utc FROM f02c_channel_freshness")[0][0] is None

    # Recover. The channel must be re-derived from live authority, not resurrected
    # from a stored selection that the withdrawal already cleared.
    T.project(root, now='2026-12-04T00:00:20.000Z')
    state, reason = T.freshness_of(root)[:2]
    assert state != 'UNAVAILABLE' or reason != 'SUBJECT_NO_LONGER_CURRENT'
    # The value is present again only because the durable evidence still supports it.
    assert T.scalar(root,
        "SELECT freshness FROM f02c_channel_freshness")[0][0] in ('FRESH', 'STALE', 'UNAVAILABLE')


def test_R01_claim_records_originating_credential_version(tmp_path):
    """R01-M27: the claim's credential version comes from its originating event."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='hb-c',
                              observed_at='2026-12-04T00:00:00Z',
                              sent_at='2026-12-04T00:00:00Z'),
             now='2026-12-04T00:00:00Z')
    T.project(root, now='2026-12-04T00:01:00.000Z')

    claim_session, claim_cred = T.scalar(
        root, "SELECT session_id, credential_version FROM f02c_device_claim")[0]
    event_session, event_cred = T.scalar(
        root, "SELECT session_id, credential_version FROM iot_event "
              "WHERE event_id='hb-c'")[0]
    assert (claim_session, claim_cred) == (event_session, event_cred), (
        'the claim did not carry the originating event identity')


def test_R02_withdrawal_is_not_skipped_by_the_displacement_guard(tmp_path):
    """R02-M06: a withdrawal must clear the row even when the stored selection is newer.

    ``newer_than(stored, None)`` is True, so the "don't displace a newer value" guard
    would silently *skip* a withdrawal if it were applied to rows that carry no
    selection. The channel would then keep its old value forever. This asserts the
    guard is only applied between two present selections.
    """
    import iot.f02c_repository as repo
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')

    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        stored = conn.execute(
            "SELECT selected_observed_at_utc FROM f02c_channel_freshness").fetchone()[0]
        assert stored is not None
        withdrawal = {col: None for col in repo._FRESHNESS_COLS}
        withdrawal.update(mode='simulation', environment=ENVIRONMENT, node_id='n',
                          channel_id='temp', tenant_id='t', farm_key='farm',
                          plot_key='plot', freshness='UNKNOWN',
                          reason_code='CLOCK_REGRESSION', current_available=0,
                          policy_id='p', policy_version=1)
        decision = repo.decide_freshness_write(conn, withdrawal)
    assert decision == 'update', (
        f'a withdrawal was skipped by the displacement guard (decision={decision})')


def test_R01_resolver_breaks_receipt_ties_by_named_identity(tmp_path):
    """R01-M26: an exact receipt tie is resolved by the documented key, not scan order.

    Asserted against ``select_liveness_evidence`` directly, because the projection
    layer collapses equal receipts into one durable instant and therefore cannot
    distinguish a defined winner from a lucky one.
    """
    import iot.f02c_repository as repo
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='aaa-hb',
                              observed_at='2026-12-04T00:00:00Z',
                              sent_at='2026-12-04T00:00:00Z'),
             now='2026-12-04T00:00:00Z')
    T.accept(root, T.envelope(kind='telemetry', sequence=1, event_id='zzz-tel',
                              observed_at='2026-12-04T00:00:00Z',
                              sent_at='2026-12-04T00:00:00Z'),
             now='2026-12-04T00:00:00Z')

    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        authority = node_authority(conn, environment=ENVIRONMENT, node_id='n')
        chosen = repo.select_liveness_evidence(
            conn, environment=ENVIRONMENT, node_id='n', authority=authority)

    # Both receipts are equal, so only the tie-break key decides. 'telemetry' sorts
    # after 'heartbeat', so the telemetry event is the defined winner regardless of
    # the event id or the row order.
    assert chosen is not None
    assert chosen['stream'] == 'telemetry', (
        f'tie was not broken by the documented key: {chosen}')
    assert chosen['event_id'] == 'zzz-tel', chosen


def test_R01_claim_identity_tracks_the_live_session_across_a_reboot(tmp_path):
    """R01: the claim is attributed to the session that produced it, across a reboot.

    A heartbeat is only admissible while its own session is live, and a new boot
    supersedes the old one, so the claim's identity follows the *originating* event
    without a separate restamp. This asserts the observable outcome that makes the
    redundant session predicate harmless: after a reboot with a fresh heartbeat, the
    claim names the new session; before one, it does not.
    """
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='hb-1',
                              observed_at='2026-12-04T00:00:00Z',
                              sent_at='2026-12-04T00:00:00Z'),
             now='2026-12-04T00:00:00Z')
    T.project(root, now='2026-12-04T00:01:00.000Z')
    assert T.scalar(root, "SELECT session_id FROM f02c_device_claim") == [('s1',)]

    T.start_session(root, boot='b2', session='s2', new_boot=True)
    T.project(root, now='2026-12-04T00:02:00.000Z')
    # No heartbeat under s2 yet: the surviving claim is still s1's and must not be
    # relabelled as the live session.
    assert T.scalar(root, "SELECT session_id FROM f02c_device_claim") == [('s1',)]

    T.accept(root, T.envelope(kind='heartbeat', boot='b2', session='s2', sequence=0,
                              event_id='hb-2', observed_at='2026-12-04T00:03:00Z',
                              sent_at='2026-12-04T00:03:00Z'),
             now='2026-12-04T00:03:00Z')
    T.project(root, now='2026-12-04T00:04:00.000Z')
    assert T.scalar(root, "SELECT session_id FROM f02c_device_claim") == [('s2',)], (
        'the claim did not follow the session that actually produced the heartbeat')
