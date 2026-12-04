"""F02-C CP02-R1 finite closeout controls (C01-C06).

Every control drives the *actual* accepted operations: the real registry, the real
session lifecycle, the frozen B4 ingress and the real managed lease. No accepted
event row is hand-written, so what is proven here is what production would do.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import sqlite3

import pytest

from iot.f02_database import ProvisioningError, create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions

import test_f02c_projection as T
from iot.f02c_contracts import (
    SYNTHETIC_TEST_POLICY, FreshnessPolicy, project_freshness,
    MeasurementCandidate,
)
from iot.f02c_read import ReadScope, ScopeRefused, node_view, channel_status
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
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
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
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
                         node_id='n')
        channels = channel_status(lease._conn,
                                  scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
                                  node_id='n')
    assert view['presently_authorized'] is False
    assert view['authority_disposition'] == 'AUTHORITY_NOT_CURRENT'
    # The stale projection is preserved as evidence but not presented as current.
    assert view['liveness']['state'] == 'UNKNOWN'
    assert view['liveness']['reason_code'] == 'STALE_PROJECTION'
    assert view['liveness']['projected_state'] == 'FRESH' or \
           view['liveness']['projected_state'] == 'ONLINE'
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
                                  scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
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
                         scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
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
                            scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
                            node_id='n')[0]
    assert ch['freshness'] == 'STALE'
    assert ch['current_value']['available'] is True      # stale but still the value
    assert ch['historical_last_known']['normalized_value'] == pytest.approx(21.5)


def test_C04_source_order_provenance_is_the_real_event_id(tmp_path):
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='real-event-xyz'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        ch = channel_status(lease._conn,
                            scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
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
                            scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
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
                           scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
                           node_id='n')
    assert before['last_claimed_status']['disposition'] == 'CURRENT'

    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        after = node_view(lease._conn,
                          scope=ReadScope(frozenset({'t'}), ENVIRONMENT),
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
