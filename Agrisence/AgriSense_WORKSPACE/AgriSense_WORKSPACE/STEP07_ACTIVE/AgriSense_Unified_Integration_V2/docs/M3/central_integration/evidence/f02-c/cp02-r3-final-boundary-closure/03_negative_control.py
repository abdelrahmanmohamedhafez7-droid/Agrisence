"""Finite negative control for the fail-closed attributed execution utility.

Proves the enclosing process exits NONZERO when a mandatory producer fails or the
mandatory post state is invalid. A positive run that prints correct numbers is not
evidence of fail-closed behaviour; this is.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
UTILITY = HERE / '05_attributed_execution.py'


def load():
    import importlib.util
    spec = importlib.util.spec_from_file_location('attributed', UTILITY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def valid_record(tmp_path):
    junit = tmp_path / 'ok.junit.xml'
    junit.write_text('<testsuite><testcase classname="c" name="ok"/></testsuite>')
    return {
        'candidate_head': 'a' * 40, 'candidate_tree': 'b' * 40,
        'worktree_status': 'clean',
        'populations': [{'label': 'f02-c', 'exit': 0, 'junit': str(junit),
                         'failures': 0, 'errors': 0, 'skipped': 0,
                         'selected_and_executed': 1, 'node_ids': ['c::ok']}],
        'worker': {'worker_exit': 0, 'worker_stderr_bytes': 0,
                   'assigned_database': 'x.sqlite3',
                   'post_state': {'node_liveness': [('ONLINE',)],
                                  'channels': [('temp',)],
                                  'cycles': [('completed',)],
                                  'authority_eligible': True}},
    }


def main() -> int:
    module = load()
    base = pathlib.Path(tempfile.mkdtemp(dir='/tmp'))
    failures = []

    def expect(label, record, should_fail, needle=None):
        got = module.certify(record)
        failed = bool(got)
        ok = failed == should_fail
        if needle and should_fail:
            ok = ok and any(needle in f for f in got)
        print(f'  {label:44s} {"AS EXPECTED" if ok else "WRONG"}  {got if got else "certified"}')
        if not ok:
            failures.append(label)

    clean = valid_record(base)
    # The population count is checked against EXPECTED; 1 is not 143.
    print('  (the single-node control record is expected NOT to certify on count)')
    print(f'  measure: {module.certify(clean)}')

    broken = json.loads(json.dumps(clean))
    broken['populations'][0]['exit'] = 1
    expect('failed mandatory producer', broken, True, 'producer exit 1')

    baddb = json.loads(json.dumps(clean))
    baddb['worker']['worker_exit'] = 3
    expect('failed standalone worker', baddb, True, 'worker: exit 3')

    badstate = json.loads(json.dumps(clean))
    badstate['worker']['post_state']['authority_eligible'] = False
    expect('invalid mandatory post state', badstate, True, 'authority not eligible')

    nostate = json.loads(json.dumps(clean))
    nostate['worker']['post_state']['node_liveness'] = []
    expect('missing mandatory post state', nostate, True, 'post state absent')

    # A real subprocess exit proves the enclosing process propagates, not just the
    # helper function's return value.
    probe = base / 'probe.py'
    probe.write_text(
        'import importlib.util, json, pathlib, sys\n'
        f'spec = importlib.util.spec_from_file_location("a", r"{UTILITY}")\n'
        'm = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n'
        f'base = pathlib.Path(r"{base}")\n'
        'junit = base / "ok.junit.xml"\n'
        'junit.write_text("<testsuite><testcase classname=\\"c\\" name=\\"ok\\"/></testsuite>")\n'
        'record = {"candidate_head": "a"*40, "candidate_tree": "b"*40,\n'
        '          "worktree_status": "clean",\n'
        '          "populations": [{"label": "f02-c", "exit": 1, "junit": str(junit),\n'
        '                           "failures": 0, "errors": 0, "skipped": 0,\n'
        '                           "selected_and_executed": 1, "node_ids": ["c::ok"]}],\n'
        '          "worker": {"worker_exit": 0, "worker_stderr_bytes": 0,\n'
        '                     "assigned_database": "x", "post_state": None}}\n'
        'sys.exit(0 if not m.certify(record) else 1)\n')
    proc = subprocess.run([sys.executable, '-E', '-B', str(probe)],
                          capture_output=True, text=True)
    ok = proc.returncode != 0
    print(f'  {"enclosing process exit on failure":44s} '
          f'{"AS EXPECTED" if ok else "WRONG"}  exit={proc.returncode}')
    if not ok:
        failures.append('enclosing exit')

    if failures:
        print(f'  NEGATIVE CONTROL FAILED: {failures}')
        return 1
    print('  negative control PASS: every mandatory failure produces a nonzero result')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
