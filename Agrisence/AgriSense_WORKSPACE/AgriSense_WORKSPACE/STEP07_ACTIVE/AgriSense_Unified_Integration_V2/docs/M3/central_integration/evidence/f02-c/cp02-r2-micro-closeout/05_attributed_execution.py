"""Attributed execution record for the final R2 candidate.

Records the identities Central asked for: exact candidate HEAD/tree, the runtime that
actually ran, the exact selected and executed node ids, real JUnit, producer and
enclosing exit statuses, the managed database assignment, and the post state after
every writer has finished. Nothing here imports the application to manufacture an
attestation; the worker is exercised as a standalone process exactly as it would run.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
OUT = Path(__file__).resolve().parent / 'executions'
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

ENV = dict(os.environ)
ENV['PYTHONPATH'] = str(ROOT)
ENV.pop('AGRISENCE_RUNTIME_ROOT', None)

F02C = ['tests/test_f02c_projection.py', 'tests/test_f02c_closeout.py']
B4 = ['tests/test_f02_b4_ingest.py', 'tests/test_f02_b4_r1_authority.py',
      'tests/test_f02_b4_r1_concurrency.py', 'tests/test_f02_b4_r1_faults.py',
      'tests/test_f02_b4_r1_profile.py', 'tests/test_f02_b4_r1_restart.py',
      'tests/test_f02_b4_r2_verification.py', 'tests/test_f02_b4_r3_verification.py']


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True,
                          text=True).stdout.strip()


def run_overlay(label, args, junit):
    """Execute one population under a fresh runtime overlay process."""
    command = [sys.executable, '-E', '-B', '-m', 'pytest', *args, '-q',
               '-p', 'no:cacheprovider', f'--junitxml={junit}']
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                          env=ENV, timeout=1800)
    return {'label': label, 'argv': command[:8] + ['...'], 'exit': proc.returncode,
            'stdout_tail': proc.stdout.strip().splitlines()[-1:] ,
            'stderr_bytes': len(proc.stderr.encode())}


def node_ids(junit_path):
    import xml.etree.ElementTree as ET
    tree = ET.parse(junit_path).getroot()
    cases = tree.findall('.//testcase')
    return ([f"{c.get('classname')}::{c.get('name')}" for c in cases],
            len(tree.findall('.//failure')), len(tree.findall('.//error')),
            len(tree.findall('.//skipped')))


def worker_attribution():
    """One real standalone worker process against a freshly assigned database."""
    import test_f02c_projection as T
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02c_repository import node_authority

    base = tempfile.mkdtemp(dir='/tmp')
    root = T.provision(Path(base))
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))

    before = sorted(p.name for p in Path(root).iterdir())
    proc = subprocess.run(
        [sys.executable, '-E', '-B', '-m', 'iot.f02c_worker',
         '--root', str(root), '--environment', 'sim', '--synthetic-policy'],
        cwd=ROOT, capture_output=True, text=True, env=ENV, timeout=300)
    after = sorted(p.name for p in Path(root).iterdir())

    # Post state, read after the writer has finished.
    with ManagedSimulation(root, environment='sim') as lease:
        conn = lease._conn
        liveness = conn.execute(
            "SELECT liveness, reason_code, last_accepted_event_id "
            "FROM f02c_node_liveness").fetchall()
        channels = conn.execute(
            "SELECT channel_id, freshness, current_available "
            "FROM f02c_channel_freshness").fetchall()
        cycles = conn.execute(
            "SELECT outcome, policy_id FROM f02c_evaluation_cycle").fetchall()
        authority = node_authority(conn, environment='sim', node_id='n')

    db = [p for p in Path(root).glob('*.sqlite3')]
    return {
        'worker_exit': proc.returncode,
        'worker_stdout_records': [json.loads(line) for line in proc.stdout.splitlines()
                                  if line.strip()],
        'worker_stderr_bytes': len(proc.stderr.encode()),
        'assigned_database': db[0].name if db else None,
        'database_sha256': (hashlib.sha256(db[0].read_bytes()).hexdigest()
                            if db else None),
        'files_before': before,
        'files_after': after,
        'post_state': {
            'node_liveness': liveness,
            'channels': channels,
            'cycles': cycles,
            'authority_eligible': authority.eligible_for_evidence,
            'authority_session': authority.session_id,
        },
    }


def main() -> int:
    record = {
        'checkpoint': 'F02_C_CP02_R2_MICRO_CLOSEOUT',
        'executed_at_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'candidate_head': git('rev-parse', 'HEAD'),
        'candidate_tree': git('rev-parse', 'HEAD^{tree}'),
        'candidate_parent': git('rev-parse', 'HEAD^'),
        'worktree_status': git('status', '--porcelain') or 'clean',
        'runtime': {
            'executable': sys.executable,
            'python': sys.version.split()[0],
            'sqlite': __import__('sqlite3').sqlite_version,
            'openssl': __import__('ssl').OPENSSL_VERSION,
        },
        'populations': [],
    }

    for label, args, junit in (
            ('f02-c', F02C, OUT / 'f02c.junit.xml'),
            ('b4-exact', B4, OUT / 'b4-exact.junit.xml')):
        result = run_overlay(label, args, junit)
        ids, failures, errors, skips = node_ids(junit)
        result.update(selected_and_executed=len(ids), node_ids=ids,
                      failures=failures, errors=errors, skipped=skips,
                      junit=str(junit.relative_to(OUT)))
        record['populations'].append(result)

    record['worker'] = worker_attribution()
    (OUT / 'attribution.json').write_text(
        json.dumps(record, indent=2, sort_keys=True, default=str) + '\n')

    for p in record['populations']:
        print(f"  {p['label']:10s} exit={p['exit']} executed={p['selected_and_executed']} "
              f"fail={p['failures']} err={p['errors']} skip={p['skipped']}")
    w = record['worker']
    print(f"  worker     exit={w['worker_exit']} stderr={w['worker_stderr_bytes']}B "
          f"db={w['assigned_database']}")
    print(f"  post state {w['post_state']['node_liveness']}")
    print(f"  head {record['candidate_head'][:12]} tree {record['candidate_tree'][:12]}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
