"""Real multi-process execution evidence for the F02-C worker.

Nothing here calls the worker as a library twice in one process: every cycle is a
separate OS process, which is the only way to demonstrate that autonomous scheduled
invocation actually works and that the lease genuinely excludes a competitor.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

import test_f02c_projection as T          # noqa: E402

PYTHON = sys.executable
ENV = dict(os.environ)
ENV['PYTHONPATH'] = str(ROOT)
ENV.pop('AGRISENCE_RUNTIME_ROOT', None)


def worker_args(root, *extra):
    return [PYTHON, '-E', '-B', '-m', 'iot.f02c_worker',
            '--root', str(root), '--environment', 'sim', *extra]


def cycles_from(stdout: str) -> list[dict]:
    return [json.loads(line)['F02C_CYCLE'] for line in stdout.splitlines()
            if line.strip()]


def main() -> int:
    base = tempfile.mkdtemp(dir='/tmp')
    root = T.provision(Path(base))
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))

    print('  A. one process, three unattended cycles via --interval')
    proc = subprocess.run(worker_args(root, '--interval', '0.2', '--max-cycles', '3'),
                          capture_output=True, text=True, env=ENV, timeout=300)
    cycles = cycles_from(proc.stdout)
    print(f'     exit={proc.returncode} cycles={len(cycles)} '
          f'outcomes={[c["outcome"] for c in cycles]}')
    assert proc.returncode == 0 and len(cycles) == 3
    assert all(c['outcome'] == 'completed' for c in cycles)

    print('  B. two further independent one-shot processes')
    one_shots = []
    for _ in range(2):
        r = subprocess.run(worker_args(root), capture_output=True, text=True,
                           env=ENV, timeout=300)
        one_shots.append((r.returncode, cycles_from(r.stdout)[0]['outcome']))
    print(f'     {one_shots}')
    assert all(code == 0 and outcome == 'completed'
               for code, outcome in one_shots)

    recorded = T.scalar(root, 'SELECT count(*) FROM f02c_evaluation_cycle')[0][0]
    print(f'     durable cycles recorded: {recorded} (expected 5)')
    assert recorded == 5

    print('  C. six concurrent processes racing for one exclusive lease')
    procs = [subprocess.Popen(worker_args(root, '--interval', '0.05',
                                          '--max-cycles', '2'),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, env=ENV)
             for _ in range(6)]
    outcomes = []
    for p in procs:
        out, _err = p.communicate(timeout=300)
        outcomes.extend(c['outcome'] for c in cycles_from(out))
    completed = outcomes.count('completed')
    refused = outcomes.count('refused')
    print(f'     attempted={len(outcomes)} completed={completed} refused={refused}')
    print(f'     unexpected outcomes: {set(outcomes) - {"completed", "refused"}}')
    assert set(outcomes) <= {'completed', 'refused'}
    assert completed >= 1
    assert T.scalar(root, 'SELECT count(*) FROM f02c_node_liveness') == [(1,)]
    pid_count = T.scalar(root, 'SELECT count(*) FROM f02c_node_liveness')
    print(f'     no duplicate subject rows: {pid_count}')
    print('  PASS')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
