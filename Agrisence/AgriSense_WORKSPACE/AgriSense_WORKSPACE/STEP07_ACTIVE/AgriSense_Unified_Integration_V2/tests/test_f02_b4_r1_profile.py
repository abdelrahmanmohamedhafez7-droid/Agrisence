"""B4 CP01-R1 / F05: profile snapshot and normalization fidelity.

Central established that CP01 wrote NULL into every calibration column and chose
raw_only/unsupported from limited channel metadata. These controls use REAL
pinned profile identities from the accepted profile authority and assert the
persisted rows, including the cases the schema forces to stay raw.
"""
from __future__ import annotations

import sqlite3

import pytest

from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator

from test_f02_b4_ingest import (ENVIRONMENT, _binding, accept, envelope,
                                provision, start_session)

DB = 'f02-simulation.sqlite3'
# A real, active, exact_units profile whose input and output units are identical.
IDENTITY_PROFILE = ('bme280-air_temperature-c', '1')


def _read_observation(root):
    c = sqlite3.connect(f'file:{root / DB}?mode=ro&immutable=1', uri=True)
    try:
        return c.execute(
            'SELECT channel_id, wire_value, wire_unit, normalization_status, '
            '       normalized_value, normalized_unit, calibration_profile_id, '
            '       calibration_profile_version, measurement_type, method, '
            '       verification_status, observed_at_wire, observed_at_utc '
            'FROM iot_observation').fetchall()
    finally:
        c.close()


def _provision_with_profile(tmp_path, *, profile_id, profile_version,
                            native_unit, canonical_unit, method,
                            verification='synthetic'):
    """Provision a database whose ONLY binding carries the real profile identity.

    The registry metadata is immutable by design, so the profile must be chosen at
    activation time rather than patched afterwards. This builds the binding
    directly instead of reusing the placeholder fixture.
    """
    from iot.f02_registry import Binding, ChannelBinding, ResourceBinding

    binding = Binding(
        channels=(ChannelBinding(
            'temp', 'farm', 'plot', hardware_inventory_ref='HW-611',
            measurement_type='air_temperature', native_unit=native_unit,
            canonical_unit=canonical_unit, method=method,
            profile_id=profile_id, profile_version=profile_version,
            verification_status=verification, telemetry=True),),
        resources=(ResourceBinding('pump', 'farm', 'plot', operation_evidence=True),
                   ResourceBinding('window', 'farm', 'plot', 'a'),
                   ResourceBinding('window', 'farm', 'plot', 'b')),
        heartbeat=True)
    return provision(tmp_path, binding=binding)


def _frame(unit, value=21.5):
    return {'readings': [{
        'channel_id': 'temp', 'value': value, 'unit': unit, 'quality': 'ok',
        'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'}]}


def test_approved_identity_profile_persists_exact_snapshot(tmp_path):
    """A resolved active profile with identical units records its exact identity."""
    root = _provision_with_profile(
        tmp_path, profile_id=IDENTITY_PROFILE[0],
        profile_version=IDENTITY_PROFILE[1], native_unit='°C',
        canonical_unit='°C', method='driver_compensated')
    start_session(root)
    out = accept(root, envelope(sequence=0, body=_frame('°C')))
    assert out.disposition == 'accepted', out
    obs = _read_observation(root)
    assert len(obs) == 1
    (channel, wire_value, wire_unit, status, norm_value, norm_unit,
     prof_id, prof_ver, mtype, method, verification, obs_wire, obs_utc) = obs[0]
    # Source wire data is preserved exactly.
    assert (channel, wire_value, wire_unit) == ('temp', 21.5, '°C')
    assert obs_wire == '2026-12-04T00:00:00.000Z'
    assert obs_utc.startswith('2026-12-04T00:00:00')
    # The exact approved profile snapshot is persisted, not NULL.
    assert prof_id == 'bme280-air_temperature-c'
    assert prof_ver == '1'
    assert status == 'supported'
    # Identity transcription only: the value passes through unchanged.
    assert norm_value == 21.5
    assert norm_unit == '°C'
    # Authoritative metadata is preserved on the row.
    assert (mtype, method) == ('air_temperature', 'driver_compensated')


def test_incompatible_source_unit_stays_raw_only(tmp_path):
    """A wire unit that is not the profile's declared input is never converted."""
    root = _provision_with_profile(
        tmp_path, profile_id=IDENTITY_PROFILE[0],
        profile_version=IDENTITY_PROFILE[1], native_unit='°C',
        canonical_unit='°C', method='driver_compensated')
    start_session(root)
    out = accept(root, envelope(sequence=0, body=_frame('°F')))
    assert out.disposition == 'accepted', out
    (_, wire_value, wire_unit, status, norm_value, norm_unit,
     prof_id, prof_ver, *_) = _read_observation(root)[0]
    assert (wire_value, wire_unit) == (21.5, '°F'), 'source unit must not change'
    assert status == 'raw_only'
    assert norm_value is None and norm_unit is None
    # The schema forbids claiming a snapshot in a raw-only row.
    assert prof_id is None and prof_ver is None


def test_unknown_profile_identity_is_unsupported(tmp_path):
    """An identity the accepted authority does not hold fabricates nothing."""
    root = _provision_with_profile(
        tmp_path, profile_id='invented-profile', profile_version='9',
        native_unit='°C', canonical_unit='°C', method='driver_compensated')
    start_session(root)
    out = accept(root, envelope(sequence=0, body=_frame('°C')))
    assert out.disposition == 'accepted', out
    (_, _, _, status, norm_value, norm_unit,
     prof_id, prof_ver, *_) = _read_observation(root)[0]
    assert status == 'unsupported'
    assert norm_value is None and norm_unit is None
    assert prof_id is None and prof_ver is None


def test_retired_profile_is_not_present_authorization(tmp_path):
    """A retained-but-retired profile may not be claimed as current."""
    # bme280-air_temperature-f v1 is retired in the accepted authority v7.
    root = _provision_with_profile(
        tmp_path, profile_id='bme280-air_temperature-f', profile_version='1',
        native_unit='°F', canonical_unit='°C', method='driver_compensated')
    start_session(root)
    out = accept(root, envelope(sequence=0, body=_frame('°F')))
    assert out.disposition == 'accepted', out
    (_, _, _, status, norm_value, norm_unit,
     prof_id, prof_ver, *_) = _read_observation(root)[0]
    assert status == 'unsupported', 'retired identity is not authorization'
    assert norm_value is None and prof_id is None


def test_no_fabricated_derived_quantity(tmp_path):
    """No derived flow, volume, tank %, PPFD or CO2 is ever invented."""
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, body=_frame('°C')))
    c = sqlite3.connect(f'file:{root / DB}?mode=ro&immutable=1', uri=True)
    try:
        cols = [d[1] for d in c.execute('PRAGMA table_info(iot_observation)')]
        rows = c.execute('SELECT * FROM iot_observation').fetchall()
    finally:
        c.close()
    # The durable observation schema has no column for a derived quantity at all;
    # this asserts the guard rather than trusting the absence.
    forbidden = {'flow_rate', 'cumulative_volume', 'tank_level_percent',
                 'ppfd', 'co2_ppm', 'counter_delta'}
    assert not (forbidden & set(cols)), sorted(forbidden & set(cols))
    # And every normalized value equals its own wire value or is NULL.
    idx_value = cols.index('wire_value')
    idx_norm = cols.index('normalized_value')
    for row in rows:
        assert row[idx_norm] is None or row[idx_norm] == row[idx_value]
