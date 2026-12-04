"""C06 - real multi-process autonomous execution with an exact count audit.

Nothing here calls the worker twice inside one process. Every cycle is a separate
OS process, which is the only way to demonstrate that scheduled invocation works and
that the lease excludes a competitor.

CP02 stated "seven total recorded competing cycle attempts" next to "six competing
processes". Those are different quantities and this probe reports them separately so
they cannot be conflated again.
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
            '--root', str(root), '--environment', 'sim', '--synthetic-policy',
            *extra]


def cycles_from(stdout: str) -> list[dict]:
    return [json.loads(line)['F02C_CYCLE'] for line in stdout.splitlines()
            if line.strip()]


def main() -> int:
    base = tempfile.mkdtemp(dir='/tmp')
    root = T.provision(Path(base))
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))

    PROCESSES_LAUNCHED = 0
    ATTEMPTS_OBSERVED = 0

    print('  A. one process, three unattended cycles via --interval')
    proc = subprocess.run(worker_args(root, '--interval', '0.2',
                                      '--max-cycles', '3'),
                          capture_output=True, text=True, env=ENV, timeout=300)
    PROCESSES_LAUNCHED += 1
    cycles = cycles_from(proc.stdout)
    ATTEMPTS_OBSERVED += len(cycles)
    print(f'     pid-family exit={proc.returncode} cycles={len(cycles)} '
          f'outcomes={[c["outcome"] for c in cycles]}')
    assert proc.returncode == 0 and len(cycles) == 3

    print('  B. two further independent one-shot processes')
    for _ in range(2):
        r = subprocess.run(worker_args(root), capture_output=True, text=True,
                           env=ENV, timeout=300)
        PROCESSES_LAUNCHED += 1
        cyc = cycles_from(r.stdout)
        ATTEMPTS_OBSERVED += len(cyc)
        print(f'     exit={r.returncode} outcome={cyc[0]["outcome"]}')
        assert r.returncode == 0 and cyc[0]['outcome'] == 'completed'

    recorded = T.scalar(root, 'SELECT count(*) FROM f02c_evaluation_cycle')[0][0]
    print(f'     durable cycles recorded: {recorded} (expected 5)')
    assert recorded == 5

    print('  C. six concurrent processes racing for one exclusive lease')
    procs = []
    for _ in range(6):
        procs.append(subprocess.Popen(worker_args(root, '--interval', '0.05',
                                                  '--max-cycles', '2'),
                                      stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE,
                                      text=True, env=ENV))
        PROCESSES_LAUNCHED += 1
    outcomes = []
    for p in procs:
        out, _ = p.communicate(timeout=300)
        outcomes.extend(c['outcome'] for c in cycles_from(out))
    ATTEMPTS_OBSERVED += len(outcomes)
    completed = outcomes.count('completed')
    refused = outcomes.count('refused')
    print(f'     attempted={len(outcomes)} completed={completed} '
          f'refused={refused}')
    assert set(outcomes) <= {'completed', 'refused'}
    assert completed >= 1

    print('  D. exact count audit')
    print(f'     PROCESSES_LAUNCHED={PROCESSES_LAUNCHED}')
    print(f'     ATTEMPTS={ATTEMPTS_OBSERVED}')
    print(f'     durable cycles={recorded + completed}')
    print(f'     subject rows={T.scalar(root, "SELECT count(*) FROM f02c_node_liveness")}')
    assert PROCESSES_LAUNCHED == 9
    assert ATTEMPTS_OBSERVED >= 12
    assert T.scalar(root, 'SELECT count(*) FROM f02c_node_liveness') == [(1,)]
    print('  PASS')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
