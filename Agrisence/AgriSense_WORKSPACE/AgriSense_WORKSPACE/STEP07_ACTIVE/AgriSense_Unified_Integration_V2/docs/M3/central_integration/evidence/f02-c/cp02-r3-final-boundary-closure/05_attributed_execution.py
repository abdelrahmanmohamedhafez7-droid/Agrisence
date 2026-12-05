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

EXPECTED = {'f02-c': 170, 'b4-exact': 110}

# Accepted, previously published B4 population artifact. Read-only: this is the
# reference the 110-node set is reconciled against, not something this run produces.
ACCEPTED_B4_JUNIT = (ROOT / 'docs/M3/central_integration/evidence/f02-b4/'
                     'cp01-r6-file-continuity-final-gate/executions/b4/b4.junit.xml')

# The required F02-C node set, pinned in the committed expectation file. Reading it
# from the junit this run just produced would be circular and would certify nothing.
# Committed with the candidate, not copied in afterwards: an input that only exists
# in the runner's working tree cannot be attributed to the published object.
REQUIRED_F02C = (Path(__file__).resolve().parent / 'expected' /
                 'required-f02c-nodes.txt')


def _junit_node_ids(path):
    """The accepted node set, read from the frozen artifact where one exists."""
    import xml.etree.ElementTree as ET
    root = ET.parse(path).getroot()
    return {f"{c.get('classname')}::{c.get('name')}"
            for c in root.findall('.//testcase')}


def required_nodes(label):
    """The exact node set a population must execute.

    Counting alone would accept a population that silently dropped three nodes and
    gained three others. The B4 set is taken from the accepted publication; the F02-C
    set is whatever the candidate's own collection defines, reconciled against the
    required total above.
    """
    if label == 'b4-exact':
        return _junit_node_ids(ACCEPTED_B4_JUNIT)
    if not REQUIRED_F02C.is_file():
        raise RuntimeError(f'required node set absent: {REQUIRED_F02C}')
    return {line.strip() for line in REQUIRED_F02C.read_text().splitlines()
            if line.strip()}


F02C = ['tests/test_f02c_projection.py', 'tests/test_f02c_closeout.py',
       'tests/test_f02c_r3_boundary.py']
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
    return {'label': label, 'argv': command, 'exit': proc.returncode,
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


def _fail(msg):
    print(f"  FAIL: {msg}", file=sys.stderr)
    return msg


def certify(record):
    """Reconcile the record and return the list of certification failures.

    R3/E. The previous version printed these numbers and returned zero regardless of
    what they said. A producer could fail, a JUnit file could be missing or malformed,
    or the worker could crash, and the enclosing process still reported success -- so
    the run was not fail-closed and its exit status certified nothing.

    A nonempty list here means the enclosing process exits nonzero.
    """
    failures = []

    for p in record['populations']:
        label = p['label']
        expected = EXPECTED.get(label)
        if expected is None:
            failures.append(_fail(f'{label}: population has no required count'))
            continue
        # Missing or malformed JUnit: an unreadable artifact cannot certify a run.
        junit = Path(p.get('junit') or '').resolve()
        if p.get('junit_error'):
            failures.append(_fail(f'{label}: junit unreadable: {p["junit_error"]}'))
            continue
        if not junit.is_file():
            failures.append(_fail(f'{label}: junit artifact missing'))
            continue
        if p['exit'] != 0:
            failures.append(_fail(f'{label}: producer exit {p["exit"]}'))
        if p['failures'] or p['errors']:
            failures.append(_fail(
                f'{label}: {p["failures"]} failures, {p["errors"]} errors'))
        if p['skipped']:
            failures.append(_fail(f'{label}: {p["skipped"]} skipped'))
        if p['selected_and_executed'] != expected:
            failures.append(_fail(
                f'{label}: executed {p["selected_and_executed"]}, required {expected}'))
        if len(p['node_ids']) != p['selected_and_executed']:
            failures.append(_fail(
                f'{label}: node-id count {len(p["node_ids"])} disagrees with junit'))
        # Counting is not reconciling: the exact required node set must be present.
        try:
            required = required_nodes(label)
        except Exception as exc:                             # noqa: BLE001
            failures.append(_fail(f'{label}: required set unavailable: {exc}'))
            continue
        missing = sorted(required - set(p['node_ids']))
        if missing:
            failures.append(_fail(
                f'{label}: {len(missing)} required nodes absent, e.g. {missing[:3]}'))

    w = record['worker']
    if w['worker_exit'] != 0:
        failures.append(_fail(f'worker: exit {w["worker_exit"]}'))
    if w['worker_stderr_bytes']:
        failures.append(_fail(f'worker: {w["worker_stderr_bytes"]} bytes on stderr'))
    if not w['assigned_database']:
        failures.append(_fail('worker: no assigned database recorded'))
    state = w.get('post_state') or {}
    if not state.get('node_liveness'):
        failures.append(_fail('worker: mandatory post state absent (no liveness row)'))
    if not state.get('channels'):
        failures.append(_fail('worker: mandatory post state absent (no channel rows)'))
    if not state.get('cycles'):
        failures.append(_fail('worker: mandatory post state absent (no cycle rows)'))
    elif state['cycles'][0][0] != 'completed':
        failures.append(_fail(
            f'worker: cycle outcome {state["cycles"][0][0]}, required completed'))
    if state.get('authority_eligible') is not True:
        failures.append(_fail('worker: post-state authority not eligible'))

    if record['worktree_status'] != 'clean':
        failures.append(_fail('candidate: worktree is not clean'))
    if not record['candidate_head'] or not record['candidate_tree']:
        failures.append(_fail('candidate: identity incomplete'))
    return failures


def main() -> int:
    record = {
        'checkpoint': 'F02_C_R3_FINAL_BOUNDARY_CLOSURE',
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
        try:
            ids, failures, errors, skips = node_ids(junit)
            result.update(selected_and_executed=len(ids), node_ids=ids,
                          failures=failures, errors=errors, skipped=skips,
                          # Absolute: certify() runs with the repo root as cwd,
                          # so a path relative to OUT/ would not resolve there.
                          junit=str(junit))
        except Exception as exc:                             # noqa: BLE001
            result.update(selected_and_executed=0, node_ids=[], failures=0,
                          errors=0, skipped=0, junit=str(junit),
                          junit_error=f'{type(exc).__name__}: {exc}')
        record['populations'].append(result)

    record['worker'] = worker_attribution()
    record['certification_failures'] = certify(record)
    record['enclosing_outcome'] = ('CERTIFIED' if not record['certification_failures']
                                   else 'NOT_CERTIFIED')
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
    print(f"  enclosing  {record['enclosing_outcome']}")
    for f in record['certification_failures']:
        print(f"    - {f}", file=sys.stderr)
    return 0 if not record['certification_failures'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
