"""B4 CP01-R3: bounded profile semantics and the mandatory R3 controls.

V02 asked four finite questions about profile applicability. The answers in
`iot/f02_ingest.py` are pinned here as executable controls, each isolating one
cause. Nothing here changes a scientific equation, calibration, schema or
accepted model artifact.
"""
from __future__ import annotations

import sqlite3

import pytest

from iot import f02_ingest as ingest
from iot.f02_b23_executor import IngressBytes, SimulationExecutor
from iot.f02_database import ProvisioningError
from iot.f02_ingest import IngressSession
from iot.f02_managed_database import ManagedSimulation

from test_f02_b4_ingest import (ENVIRONMENT, PRINCIPAL, _binding, accept,
                                envelope, provision, start_session)

DB = 'f02-simulation.sqlite3'


def _rows(root, sql):
    c = sqlite3.connect(f'file:{root / DB}?mode=ro&immutable=1', uri=True)
    try:
        return c.execute(sql).fetchall()
    finally:
        c.close()


def _match(**over):
    """A minimal channel match record; only these keys drive _normalization."""
    m = {'profile_id': None, 'profile_version': None, 'wire_unit': '°C',
         'declared_unit': '°C', 'wire_value': 21.5, 'measurement_type': 'air_temperature'}
    m.update(over)
    return m


# --------------------------------------------------------------------------- #
# V02 Q1 — does normalization enforce applicability to the channel's kind?
# --------------------------------------------------------------------------- #
def test_profile_from_a_different_measurement_kind_is_not_applied():
    """A pressure profile must not normalize an air-temperature channel.

    Both are active, pinned and unit-compatible; only the measurement kind
    differs. Before the correction the identity lookup alone authorized it.
    """
    authority = ingest._profile_authority()
    pressure = [k for k, p in getattr(authority, '_profiles', {}).items()
                if getattr(p, 'measurement_type', None) == 'pressure'
                and getattr(p, 'permitted_transformation', None) == 'exact_units'
                and getattr(p, 'input_unit', None) == getattr(p, 'output_unit', None)]
    if not pressure:
        pytest.skip('no exact_units pressure profile in the accepted authority')
    pid, pver = pressure[0]

    d = ingest._normalization(_match(
        profile_id=pid, profile_version=pver,
        wire_unit=getattr(authority.historical_profile(pid, pver), 'input_unit'),
        measurement_type='air_temperature'))
    assert d['normalization_status'] == 'unsupported', d
    assert d['normalized_value'] is None and d['profile_id'] is None


def test_profile_of_the_matching_kind_is_applied():
    """Positive control: the same profile IS applied to its own kind."""
    authority = ingest._profile_authority()
    exact = [k for k, p in getattr(authority, '_profiles', {}).items()
             if getattr(p, 'permitted_transformation', None) == 'exact_units'
             and getattr(p, 'input_unit', None) == getattr(p, 'output_unit', None)
             and getattr(p, 'measurement_type', None)]
    if not exact:
        pytest.skip('no exact_units profile with a measurement type in the authority')
    pid, pver = exact[0]
    prof = authority.historical_profile(pid, pver)
    d = ingest._normalization(_match(
        profile_id=pid, profile_version=pver, wire_unit=prof.input_unit,
        declared_unit=prof.output_unit, measurement_type=prof.measurement_type))
    assert d['normalization_status'] in ('supported', 'raw_only'), d
    if d['normalization_status'] == 'supported':
        assert d['profile_id'] == pid


# --------------------------------------------------------------------------- #
# V02 Q2/Q3 — unknown identity vs internal authority failure
# --------------------------------------------------------------------------- #
def test_unknown_profile_identity_is_ordinary_unsupported():
    d = ingest._normalization(_match(profile_id='does-not-exist', profile_version='9'))
    assert d['normalization_status'] == 'unsupported'
    assert d['normalized_value'] is None


def test_authority_load_failure_fails_closed_not_downgraded(monkeypatch):
    """An internal authority failure must NOT become ordinary unsupported data.

    The distinction is the point: unknown identity is data the fleet simply does
    not hold, while a broken authority is a system fault. Downgrading the second
    into the first would hide a real fault behind an expected disposition.
    """
    def boom():
        raise RuntimeError('authority unavailable')

    monkeypatch.setattr(ingest, '_profile_authority', boom)
    with pytest.raises(RuntimeError, match='authority unavailable'):
        ingest._normalization(_match(profile_id='bme280-pressure-pa', profile_version='1'))


def test_missing_profile_identity_stays_raw_only():
    d = ingest._normalization(_match(profile_id=None, profile_version=None))
    assert d['normalization_status'] == 'raw_only'
    assert d['normalized_value'] is None


# --------------------------------------------------------------------------- #
# V02 Q4 — retired and unit-incompatible snapshots are omitted
# --------------------------------------------------------------------------- #
def test_nonactive_profile_yields_no_snapshot(monkeypatch):
    """A retired identity is retained history, never present authorization.

    The accepted authority is immutable by design, so the retired state is
    expressed with a read-only delegate rather than by mutating it.
    """
    real = ingest._profile_authority()
    known = next(iter(getattr(real, '_profiles', {})), None)
    if known is None:
        pytest.skip('empty authority')
    pid, pver = known

    class _Retired:
        def historical_profile(self, i, v):
            return real.historical_profile(i, v)

        def historical_state(self, i, v):
            return 'retired'

    monkeypatch.setattr(ingest, '_profile_authority', lambda: _Retired())
    d = ingest._normalization(_match(profile_id=pid, profile_version=pver))
    assert d['normalization_status'] == 'unsupported'
    assert d['profile_id'] is None and d['normalized_value'] is None


def test_incompatible_unit_omits_snapshot(monkeypatch):
    authority = ingest._profile_authority()
    prof_pair = next(iter(getattr(authority, '_profiles', {})), None)
    if prof_pair is None:
        pytest.skip('empty authority')
    pid, pver = prof_pair
    prof = authority.historical_profile(pid, pver)
    monkeypatch.setattr(ingest, '_profile_authority', lambda: authority)
    d = ingest._normalization(_match(
        profile_id=pid, profile_version=pver,
        wire_unit='definitely-not-' + str(getattr(prof, 'input_unit', '')),
        measurement_type=getattr(prof, 'measurement_type', None)))
    assert d['normalization_status'] in ('raw_only', 'unsupported')
    assert d['profile_id'] is None


# --------------------------------------------------------------------------- #
# Mandatory R3 execution controls (§12 items 10-14)
# --------------------------------------------------------------------------- #
def test_sealed_queued_payload_conservation(tmp_path):
    """The queued frame the owner executes is the frame that was submitted."""
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=1, event_id='r3-sealed')
    with SimulationExecutor(root, environment=ENVIRONMENT, capacity=2) as ex:
        first = ex.submit_ingest(IngressBytes(envelope(sequence=0, event_id='f0')),
                                 principal=PRINCIPAL)
        carrier = IngressBytes(raw)
        sealed = carrier.seal()
        second = ex.submit_ingest(carrier, principal=PRINCIPAL)
        carrier._payload = b'{"attacker":"r3"}'
        first.result(60)
        out = second.result(60)
    assert out.disposition == 'accepted', out
    assert out.receipt.event_id == 'r3-sealed'
    assert sealed.payload() == raw
    stored = _rows(root, "SELECT raw_utf8 FROM iot_event WHERE event_id='r3-sealed'")
    assert len(stored) == 1 and bytes(stored[0][0]) == raw


def test_actual_sqlite_commit_refusal_conserves_rows(tmp_path):
    """Real SQLite authorizer denial through the untouched managed _commit."""
    import unittest.mock as mock
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='seed'))
    accept(root, envelope(kind='heartbeat', stream='heartbeat', event_id='hb'))
    before = {t: len(_rows(root, f'SELECT * FROM {t}')) for t in
              ('iot_event', 'iot_observation', 'iot_heartbeat', 'iot_ingest_attempt',
               'iot_sequence_gap', 'iot_stream_cursor')}
    real = ingest._persist_event
    seen = {}

    def deny(c, **kw):
        real(c, **kw)
        seen['wrote'] = True

        def auth(action, a1, a2, d, t):
            if action == sqlite3.SQLITE_TRANSACTION and a1 == 'COMMIT':
                seen['denied'] = True
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        c.set_authorizer(auth)

    with mock.patch.object(ingest, '_persist_event', deny):
        with pytest.raises(ProvisioningError) as exc:
            with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
                IngressSession(lease=lease, environment=ENVIRONMENT).accept(
                    envelope(sequence=1, event_id='refused'), principal=PRINCIPAL)
    assert seen.get('wrote') and seen.get('denied')
    assert 'uncertain' in str(exc.value)
    after = {t: len(_rows(root, f'SELECT * FROM {t}')) for t in before}
    assert after == before, (before, after)


def test_full_row_conservation_on_refusal_is_exact(tmp_path):
    """Row-for-row identity, not just counts, across a refused commit."""
    import unittest.mock as mock
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='seed'))
    snap = {t: sorted(map(repr, _rows(root, f'SELECT * FROM {t}')))
            for t in ('iot_event', 'iot_observation', 'iot_ingest_attempt')}
    real = ingest._persist_event

    def deny(c, **kw):
        real(c, **kw)
        c.set_authorizer(lambda a, a1, a2, d, t: sqlite3.SQLITE_DENY
                         if (a == sqlite3.SQLITE_TRANSACTION and a1 == 'COMMIT')
                         else sqlite3.SQLITE_OK)

    with mock.patch.object(ingest, '_persist_event', deny):
        with pytest.raises(ProvisioningError):
            with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
                IngressSession(lease=lease, environment=ENVIRONMENT).accept(
                    envelope(sequence=1, event_id='exact'), principal=PRINCIPAL)
    for t, rows in snap.items():
        assert sorted(map(repr, _rows(root, f'SELECT * FROM {t}'))) == rows, t


# --------------------------------------------------------------------------- #
# R4 C03 — the profile exception boundary must separate data from failure
# --------------------------------------------------------------------------- #
class _Boom(RuntimeError):
    """An internal authority fault that is NOT an unknown-identity signal."""


def test_unknown_profile_identity_is_unsupported_not_failure():
    """A genuinely unknown (id, version) is data, not an internal error.

    This is the pre-existing disposition and must survive the narrowing intact.
    """
    authority = ingest._profile_authority()
    match = _match(profile_id='not-a-reviewed-profile', profile_version=1)
    d = ingest._normalization(match)
    assert d['normalization_status'] == 'unsupported'
    assert d['profile_id'] is None
    assert d['normalized_value'] is None
    assert authority is not None


def test_internal_authority_fault_propagates(monkeypatch):
    """C03: any non-identity authority fault must escape `_normalization`.

    Before the fix a bare ``except Exception`` downgraded this into
    ``unsupported``, so an internal failure persisted as a healthy-looking
    raw observation. The caller must see it and fail closed.
    """
    class _Faulty:
        def historical_profile(self, i, v):
            raise _Boom('authority backend unavailable')

        def historical_state(self, i, v):
            raise AssertionError('unreachable: profile lookup must fail first')

    monkeypatch.setattr(ingest, '_profile_authority', lambda: _Faulty())
    with pytest.raises(_Boom):
        ingest._normalization(_match(profile_id='p', profile_version=1))


def test_internal_fault_on_state_lookup_propagates(monkeypatch):
    """C03: the boundary covers the state lookup too, not just the profile one."""
    real = ingest._profile_authority()
    known = next(iter(getattr(real, '_profiles', {})), None)
    if known is None:
        pytest.skip('empty authority')
    pid, pver = known

    class _FaultyState:
        def historical_profile(self, i, v):
            return real.historical_profile(i, v)

        def historical_state(self, i, v):
            raise _Boom('state backend unavailable')

    monkeypatch.setattr(ingest, '_profile_authority', lambda: _FaultyState())
    with pytest.raises(_Boom):
        ingest._normalization(_match(profile_id=pid, profile_version=pver))


def test_internal_fault_reaches_the_ingress_boundary_and_persists_nothing(
        tmp_path, monkeypatch):
    """C03 end to end: an authority fault during ingest writes no accepted event.

    The observation INSERT happens while `_persist_event` is still open, so the
    failure must roll the whole frame back rather than commit a partial frame
    whose observation silently lost its normalization disposition.
    """
    root = provision(tmp_path)
    start_session(root)
    before = {t: sorted(map(repr, _rows(root, f'SELECT * FROM {t}')))
              for t in ('iot_event', 'iot_observation')}
    real = ingest._profile_authority()
    known = next(iter(getattr(real, '_profiles', {})), None)
    if known is None:
        pytest.skip('empty authority')
    pid, pver = known

    class _Faulty:
        def historical_profile(self, i, v):
            raise _Boom('authority backend unavailable during ingest')

        def historical_state(self, i, v):
            raise AssertionError('unreachable')

    monkeypatch.setattr(ingest, '_profile_authority', lambda: _Faulty())
    with pytest.raises(_Boom):
        accept(root, envelope(sequence=0, event_id='c03-fault'))
    after = {t: sorted(map(repr, _rows(root, f'SELECT * FROM {t}')))
             for t in ('iot_event', 'iot_observation')}
    assert after == before
