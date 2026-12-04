"""B4 CP01-R1: genuine separate-process restart and lost-response recovery.

Central established that the CP01 "restart" test reopened the lease repeatedly
inside one pytest process. These controls use real subprocesses with distinct
process identities over the same explicitly assigned disposable database.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from pathlib import Path

from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal

from test_f02_b4_ingest import ENVIRONMENT, PRINCIPAL, envelope, provision

# The harness provisions identity in the parent (one exclusive owner at a time);
# the child processes only ever ingest into a database that already has a boot.
# This mirrors reality: identity is established by the boot handshake, and
# telemetry never infers it.
def _start_session(root, *, boot='b1', session='s1'):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            PRINCIPAL, boot, session, authorization=SyntheticAdministrator())

BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CHILD = r'''
import json, os, sys
sys.path.insert(0, os.environ['B4_BACKEND_ROOT'])
sys.path.insert(0, os.path.join(os.environ['B4_BACKEND_ROOT'], 'tests'))
from pathlib import Path
from iot.f02_managed_database import ManagedSimulation
from iot.f02_ingest import IngressSession
from iot.f02_sessions import SyntheticPrincipal

root = Path(os.environ['B4_DB_ROOT'])
env = os.environ['B4_ENV']
raw = bytes.fromhex(os.environ['B4_FRAME'])
mode = os.environ['B4_MODE']

out = {'pid': os.getpid(), 'mode': mode}
with ManagedSimulation(root, environment=env) as lease:
    c = lease._conn
    out['db'] = {
        'sessions': c.execute('SELECT session_id,state FROM iot_session').fetchall(),
        'cred': c.execute('SELECT credential_version,status,principal_ref '
                          'FROM iot_credential_ref').fetchall(),
        'binding': c.execute('SELECT binding_revision,status '
                             'FROM iot_binding_revision').fetchall(),
        'node': c.execute('SELECT node_id,lifecycle FROM iot_node').fetchall(),
        'boot': c.execute('SELECT boot_id,state FROM iot_boot').fetchall(),
    }
    session = IngressSession(lease=lease, environment=env)
    if mode == 'discard':
        # Perform the real commit, then deliberately lose the response: the
        # caller never observes the outcome and must retry.
        session.accept(raw, principal=SyntheticPrincipal(env, 'principal', 1))
        out['response'] = 'DISCARDED'
    else:
        result = session.accept(raw, principal=SyntheticPrincipal(env, 'principal', 1))
        out['disposition'] = result.disposition
        out['reason'] = result.reason
        out['receipt'] = result.receipt.as_dict() if result.receipt else None
print(json.dumps(out))
'''


def _run_child(root, raw, *, mode='accept'):
    env = dict(os.environ)
    env.update({
        'B4_BACKEND_ROOT': BACKEND_ROOT,
        'B4_DB_ROOT': str(root),
        'B4_ENV': ENVIRONMENT,
        'B4_FRAME': raw.hex(),
        'B4_MODE': mode,
        'PYTHONPATH': BACKEND_ROOT,
    })
    proc = subprocess.run([sys.executable, '-c', CHILD], capture_output=True,
                          text=True, timeout=180, env=env)
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _inventory(root):
    import sqlite3
    c = sqlite3.connect(f'file:{root / "f02-simulation.sqlite3"}?mode=ro&immutable=1',
                        uri=True)
    try:
        return {
            'event': c.execute(
                'SELECT event_id,sequence,content_sha256,received_at_utc,raw_utf8 '
                'FROM iot_event ORDER BY sequence').fetchall(),
            'observation': c.execute(
                'SELECT channel_id,wire_value,wire_unit FROM iot_observation '
                'ORDER BY channel_id').fetchall(),
            'heartbeat': c.execute(
                'SELECT status FROM iot_heartbeat ORDER BY sequence').fetchall(),
            'cursor': c.execute(
                'SELECT stream,last_sequence FROM iot_stream_cursor '
                'ORDER BY stream').fetchall(),
            'gap': c.execute(
                'SELECT first_missing,last_missing FROM iot_sequence_gap '
                'ORDER BY first_missing').fetchall(),
            'attempt': c.execute(
                'SELECT disposition FROM iot_ingest_attempt ORDER BY rowid').fetchall(),
        }
    finally:
        c.close()


def test_distinct_process_restart_conserves_history(tmp_path):
    """Process A accepts and exits; a genuinely distinct Process B reopens."""
    root = provision(tmp_path)
    _start_session(root)
    raw = envelope(sequence=0, event_id='proc-a')
    a = _run_child(root, raw)
    assert a['disposition'] == 'accepted'
    after_a = _inventory(root)

    b_raw = envelope(kind='heartbeat', stream='heartbeat', sequence=0,
                     event_id='proc-b-hb')
    b = _run_child(root, b_raw)
    assert b['pid'] != a['pid'], 'restart must use a genuinely distinct process'
    after_b = _inventory(root)

    # Everything Process A committed is still exactly there.
    assert after_b['event'][0] == after_a['event'][0]
    assert after_b['observation'] == after_a['observation']
    # The telemetry cursor is untouched by a heartbeat; the heartbeat cursor is
    # expected to advance, so compare the telemetry stream only.
    tele_a = [r for r in after_a['cursor'] if r[0] == 'telemetry']
    tele_b = [r for r in after_b['cursor'] if r[0] == 'telemetry']
    assert tele_b == tele_a
    assert after_b['gap'] == after_a['gap']
    # Raw wrapper bytes and the original receipt survived the restart.
    assert bytes(after_b['event'][0][4]) == raw
    assert after_b['event'][0][3] == a['receipt']['received_at_utc']


def test_lost_response_is_recovered_from_persisted_history(tmp_path):
    """The first successful response is discarded; the retry finds the original."""
    root = provision(tmp_path)
    _start_session(root)
    raw = envelope(sequence=0, event_id='lost')
    first = _run_child(root, raw, mode='discard')
    assert first['response'] == 'DISCARDED'
    # Retry through the authorized ingress boundary in a separate process.
    retry = _run_child(root, raw)
    assert retry['pid'] != first['pid']
    assert retry['disposition'] == 'duplicate'
    inv = _inventory(root)
    assert len(inv['event']) == 1, 'the retry must not create a second event'
    assert retry['receipt']['event_id'] == 'lost'
    assert inv['event'][0][3] == retry['receipt']['received_at_utc']
    assert bytes(inv['event'][0][4]) == raw


def test_uncertain_marker_is_not_auto_repaired(tmp_path):
    """A failed transaction leaves the lease refusing to reopen."""
    root = provision(tmp_path)
    raw = envelope(sequence=0)
    env = dict(os.environ)
    env.update({'B4_BACKEND_ROOT': BACKEND_ROOT, 'B4_DB_ROOT': str(root),
                'B4_ENV': ENVIRONMENT, 'B4_FRAME': raw.hex(),
                'B4_MODE': 'fail', 'PYTHONPATH': BACKEND_ROOT})
    failing = r'''
import os, sys
sys.path.insert(0, os.environ['B4_BACKEND_ROOT'])
sys.path.insert(0, os.path.join(os.environ['B4_BACKEND_ROOT'], 'tests'))
from pathlib import Path
from iot.f02_managed_database import ManagedSimulation
with ManagedSimulation(Path(os.environ['B4_DB_ROOT']),
                       environment=os.environ['B4_ENV']) as lease:
    lease._conn.execute('BEGIN IMMEDIATE')
    lease._conn.execute("INSERT INTO iot_event (mode) VALUES ('simulation')")
    raise RuntimeError('abandoned mid-transaction')
'''
    proc = subprocess.run([sys.executable, '-c', failing], capture_output=True,
                          text=True, timeout=180, env=env)
    assert proc.returncode != 0
    # A later open must refuse, not silently repair.
    guard = subprocess.run([sys.executable, '-c', r'''
import os, sys
sys.path.insert(0, os.environ['B4_BACKEND_ROOT'])
from pathlib import Path
from iot.f02_managed_database import ManagedSimulation
from iot.f02_database import ProvisioningError
try:
    with ManagedSimulation(Path(os.environ['B4_DB_ROOT']),
                           environment=os.environ['B4_ENV']):
        print('REOPENED')
except ProvisioningError:
    print('REFUSED')
'''], capture_output=True, text=True, timeout=180, env=env)
    assert 'REFUSED' in guard.stdout, guard.stdout
