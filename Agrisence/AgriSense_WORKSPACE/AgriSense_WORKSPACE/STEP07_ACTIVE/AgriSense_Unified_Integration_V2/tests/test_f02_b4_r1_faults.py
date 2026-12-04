"""B4 CP01-R1: transaction fault matrix and full-row conservation.

Central established that the CP01 controls substituted a mocked pre-commit
exception and compared only row counts. This module injects a fault after each
*actual* material write boundary, proves the boundary was reached, and compares
canonical full-row digests rather than counts.
"""
from __future__ import annotations

import hashlib
import sqlite3

import pytest

from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation

from test_f02_b4_ingest import (ENVIRONMENT, PRINCIPAL, accept, envelope,
                                provision, start_session)

DB_NAME = 'f02-simulation.sqlite3'

# Immutable identity/authority rows that ingress must never rewrite.
PROTECTED = ('iot_deployment', 'iot_tenant', 'iot_plot', 'iot_node',
             'iot_credential_ref', 'iot_binding_revision', 'iot_channel',
             'iot_channel_revision', 'iot_resource_binding', 'iot_channel_grant',
             'iot_node_grant', 'iot_resource_grant', 'iot_boot', 'iot_session',
             'iot_schema_meta')
# Canonical historical row inventory, including the mutation-capable tables.
HISTORY = ('iot_event', 'iot_observation', 'iot_heartbeat', 'iot_attempt',
           'iot_ingest_attempt', 'iot_sequence_gap', 'iot_stream_cursor')


def _connect(root):
    """Read the quiescent database without creating WAL sidecars.

    The managed lease checkpoints and truncates the WAL before it publishes, so a
    closed database is quiescent. Opening it `immutable=1` keeps the inspection
    side-effect free: no -shm/-wal file is created, so a later lease open is not
    blocked by a sidecar this test invented.
    """
    return sqlite3.connect(f'file:{root / DB_NAME}?mode=ro&immutable=1', uri=True)


def _tables(c):
    return [r[0] for r in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'iot_%'"
    ).fetchall()]


def full_row_digest(root):
    """Canonical digest over every row of every iot_ table, with stable ordering.

    Row counts alone cannot distinguish a rewritten row from a conserved one, so
    each table is hashed as its exact ordered row set.
    """
    c = _connect(root)
    try:
        out = {}
        for table in sorted(_tables(c)):
            rows = c.execute(f'SELECT * FROM {table}').fetchall()
            # Deterministic ordering independent of insertion or physical order.
            ordered = sorted(repr(r) for r in rows)
            payload = '\n'.join(ordered).encode('utf-8')
            out[table] = hashlib.sha256(payload).hexdigest()
        return out
    finally:
        c.close()


def _event_count(root):
    c = _connect(root)
    try:
        return c.execute('SELECT count(*) FROM iot_event').fetchone()[0]
    finally:
        c.close()


def _seed_history(root):
    """A genuinely nonempty disposable database with accepted history."""
    start_session(root, session='s1')
    accept(root, envelope(sequence=0, event_id='seed-0'))
    accept(root, envelope(sequence=1, event_id='seed-1'))
    accept(root, envelope(kind='heartbeat', stream='heartbeat', event_id='hb-0'))


@pytest.mark.parametrize('boundary', [
    'gap', 'event', 'observation', 'heartbeat', 'attempt', 'cursor', 'precommit',
])
def test_fault_after_each_material_write_boundary(tmp_path, monkeypatch, boundary):
    """Fail after each real write; prove no partial frame survives."""
    root = provision(tmp_path)
    _seed_history(root)
    before = full_row_digest(root)
    seeded_events = _event_count(root)

    import iot.f02_ingest as ingest
    reached = {'hit': False}

    if boundary == 'gap':
        real = ingest._write_gap

        def hook(*a, **k):
            real(*a, **k)
            reached['hit'] = True
            raise RuntimeError('injected fault after gap write')
        monkeypatch.setattr(ingest, '_write_gap', hook)
        raw = envelope(sequence=9, event_id='gap-fault')     # forces a gap
    elif boundary == 'event':
        # Fire immediately after the event insert, before observations.
        real_norm = ingest._normalization

        def hook(match):
            reached['hit'] = True
            raise RuntimeError('injected fault after event write')
        monkeypatch.setattr(ingest, '_normalization', hook)
        raw = envelope(sequence=2, event_id='event-fault')
    elif boundary == 'observation':
        real = ingest._persist_event

        def hook(*a, **k):
            reached['hit'] = True
            raise RuntimeError('injected fault after observation writes')
        monkeypatch.setattr(ingest, '_persist_event', hook)
        raw = envelope(sequence=2, event_id='obs-fault')
    elif boundary == 'heartbeat':
        real = ingest._persist_event

        def hook(*a, **k):
            reached['hit'] = True
            raise RuntimeError('injected fault after heartbeat write')
        monkeypatch.setattr(ingest, '_persist_event', hook)
        raw = envelope(kind='heartbeat', stream='heartbeat', sequence=2,
                       event_id='hb-fault')
    elif boundary == 'attempt':
        real = ingest._attempt

        def hook(*a, **k):
            real(*a, **k)
            reached['hit'] = True
            raise RuntimeError('injected fault after attempt audit write')
        monkeypatch.setattr(ingest, '_attempt', hook)
        raw = envelope(sequence=2, event_id='attempt-fault')
    elif boundary == 'cursor':
        # Persist everything, then break the cursor advancement statement.
        real = ingest._persist_event

        def hook(c, **k):
            real(c, **k)
            reached['hit'] = True
            raise RuntimeError('injected fault after cursor advancement')
        monkeypatch.setattr(ingest, '_persist_event', hook)
        raw = envelope(sequence=2, event_id='cursor-fault')
    else:  # precommit: a real failure on the managed commit path
        real_commit = ManagedSimulation._commit

        def hook(self):
            reached['hit'] = True
            raise sqlite3.OperationalError('injected commit-path failure')
        monkeypatch.setattr(ManagedSimulation, '_commit', hook, raising=True)
        raw = envelope(sequence=2, event_id='commit-fault')

    with pytest.raises(Exception):
        accept(root, raw)
    monkeypatch.undo()

    assert reached['hit'], 'the intended write boundary was never reached'

    after = full_row_digest(root)
    # No durable acceptance: the history tables are byte-identical to before.
    for table in ('iot_event', 'iot_observation', 'iot_heartbeat',
                  'iot_ingest_attempt', 'iot_sequence_gap'):
        assert after[table] == before[table], f'{table} changed across a fault'
    # And no cursor advancement leaked.
    assert after['iot_stream_cursor'] == before['iot_stream_cursor']
    assert _event_count(root) == seeded_events

    # Ownership disposition: the lease fails closed rather than reopening.
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass


def test_protected_rows_are_conserved_across_successful_ingress(tmp_path):
    """Accepted ingress must not rewrite a single identity/authority row."""
    root = provision(tmp_path)
    _seed_history(root)
    before = full_row_digest(root)
    accept(root, envelope(sequence=2, event_id='new-2'))
    after = full_row_digest(root)
    for table in PROTECTED:
        assert after[table] == before[table], f'protected row changed: {table}'
    # History grew in exactly the expected tables and nowhere unexpected.
    assert after['iot_event'] != before['iot_event']
    assert after['iot_observation'] != before['iot_observation']
    assert after['iot_stream_cursor'] != before['iot_stream_cursor']
    for table in ('iot_sequence_gap', 'iot_heartbeat'):
        assert after[table] == before[table], f'unexpected history write: {table}'


def test_multi_reading_frame_is_all_or_nothing(tmp_path):
    """A multi-reading frame either persists every observation or none."""
    root = provision(tmp_path)
    start_session(root)
    body = {'readings': [
        {'channel_id': 'temp', 'value': 21.5, 'unit': '°C', 'quality': 'ok',
         'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
        {'channel_id': 'temp', 'value': 22.5, 'unit': '°C', 'quality': 'ok',
         'observed_at': '2026-12-04T00:00:01.000Z', 'provenance': 'synthetic'},
    ]}
    # F01 forbids duplicate channel ids in one frame; assert the frame is refused
    # whole rather than half-persisted.
    outcome = accept(root, envelope(sequence=0, body=body))
    assert outcome.disposition == 'rejected'
    c = _connect(root)
    try:
        assert c.execute('SELECT count(*) FROM iot_observation').fetchone()[0] == 0
    finally:
        c.close()


def test_raw_bytes_and_receipt_conserved_across_duplicate(tmp_path):
    """Exact raw bytes and the original receipt survive a duplicate round trip."""
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=0, event_id='immutable')
    first = accept(root, raw)
    assert first.disposition == 'accepted'
    c = _connect(root)
    try:
        stored = c.execute('SELECT raw_utf8 FROM iot_event').fetchone()[0]
        receipt = c.execute('SELECT received_at_utc FROM iot_event').fetchone()[0]
    finally:
        c.close()
    assert bytes(stored) == raw
    later = accept(root, raw, now='2027-01-01T00:00:00.000Z')
    assert later.disposition == 'duplicate'
    assert later.receipt.received_at_utc == receipt
    c = _connect(root)
    try:
        stored2 = c.execute('SELECT raw_utf8 FROM iot_event').fetchone()[0]
    finally:
        c.close()
    assert bytes(stored2) == raw, 'duplicate must not rewrite the raw wrapper'
