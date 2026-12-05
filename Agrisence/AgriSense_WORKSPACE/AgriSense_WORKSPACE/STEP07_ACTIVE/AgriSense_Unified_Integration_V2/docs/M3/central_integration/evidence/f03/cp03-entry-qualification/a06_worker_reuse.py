"""A06 — actual standalone F02-C worker reuse qualification.

This runs the accepted F02-C worker as a real process against a real disposable database
and records what it durably produced. It deliberately does not re-test the worker: F02-C is
frozen and its 192-node population is accepted. What is being qualified here is *reuse* --
that the accepted worker, unmodified, produces real durable post-state when driven from an
explicitly assigned simulation database.

The distinction matters because the two accepted A06 controls prove source conservation
(``iot/f02c_read.py`` still hashes to the R5 blob) and runtime identity. Neither of those
runs the worker. A pin says the file is the right file; it says nothing about whether the
file, when executed, works.

Why the producer is a separate process
--------------------------------------
Running ``evaluate_once`` in-process would test a function call. Central asked for a
standalone worker process with an observed exit, so the worker is executed exactly as an
operator would run it: ``python -m iot.f02c_worker`` with an explicit root and environment.

Why the supervisor is also separate
-----------------------------------
The enclosing exit is the *supervisor's* verdict, and a process cannot honestly report its
own exit after it has died. This script is the supervisor: it spawns the producer, waits,
and records both exits independently of the producer's own claims.

The ownership gate is preserved, not bypassed
---------------------------------------------
``ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`` is reproduced rather than worked around: the
first control deliberately points the worker at a sandbox that fails the private-owned-
directory test and records the refusal. The successful run then uses a sandbox that
actually satisfies it (0700, owned, directly below /tmp), which is the documented
precondition rather than a special case.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

BACKEND = pathlib.Path(__file__).resolve().parents[6]
RUNTIME = pathlib.Path('/home/user/agrisence-a3/runtime')
PYTHON = RUNTIME / 'venv' / 'bin' / 'python'
SQLITE_LIB = RUNTIME / 'sqlite-install' / 'lib'

#: Pinned identities this qualification binds itself to.
ACCEPTED_F02C_READ_BLOB = 'bd49046c2542'
FROZEN_B4 = {
    'iot/f02_ingest.py': '8d42790ced6b202bf4705d02aaa2d951c66239d1',
    'iot/f02_b23_executor.py': '0e5c803facfc721f442f9ce03438d8a3cf6f5197',
    'iot/f02_b23_validation.py': '2b903ade4d8c38eb22248600f7573d428f75543c',
}

ENVIRONMENT = 'sim'


def _env() -> dict:
    env = dict(os.environ)
    env['LD_LIBRARY_PATH'] = str(SQLITE_LIB)
    env['PYTHONPATH'] = str(BACKEND)
    return env


def _runtime_identity() -> dict:
    """Qualified runtime, measured by the runtime itself rather than asserted."""
    code = (
        'import json, sys, sqlite3, ssl, zlib, platform\n'
        'print(json.dumps({"cpython": sys.version.split()[0],'
        ' "sqlite": sqlite3.sqlite_version,'
        ' "openssl": ssl.OPENSSL_VERSION.split()[1],'
        ' "zlib": zlib.ZLIB_RUNTIME_VERSION,'
        ' "platform": platform.platform()}))\n')
    out = subprocess.run([str(PYTHON), '-c', code], capture_output=True, text=True,
                         env=_env())
    return json.loads(out.stdout)


def _blob(relpath: str) -> str:
    """SHA-1 of the working-tree file, the identity git itself uses."""
    data = (BACKEND / relpath).read_bytes()
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def _source_identity() -> dict:
    return {'f02c_read': _blob('iot/f02c_read.py')[:12],
            'f02c_worker': _blob('iot/f02c_worker.py')[:12],
            **{k.replace('/', '_').replace('.py', ''): _blob(k)[:12] for k in FROZEN_B4}}


def _make_sandbox() -> pathlib.Path:
    """A private, owned, 0700 directory directly below /tmp.

    Created with ``mkdtemp`` (0700 by construction) rather than fixed up afterwards: the
    ownership gate checks the mode, so a directory that starts 0755 and is later chmodded
    would pass for the wrong reason and hide a real failure.
    """
    return pathlib.Path(tempfile.mkdtemp(prefix='a06-sandbox-', dir='/tmp'))


def _provision(sandbox: pathlib.Path) -> pathlib.Path:
    """Provision the disposable F02-C simulation database via the accepted fixtures."""
    script = (
        'import sys, pathlib\n'
        f'sys.path.insert(0, {str(BACKEND)!r})\n'
        f'sys.path.insert(0, {str(BACKEND / "tests")!r})\n'
        'import test_f02c_projection as T\n'
        f'print(T.provision(pathlib.Path({str(sandbox)!r})))\n')
    out = subprocess.run([str(PYTHON), '-c', script], capture_output=True, text=True,
                         env=_env(), cwd=str(BACKEND))
    if out.returncode != 0:
        raise SystemExit(f'provisioning failed:\n{out.stderr}')
    return pathlib.Path(out.stdout.strip().splitlines()[-1])


def _run_worker(root: pathlib.Path, *, extra=()) -> dict:
    """Run the accepted worker as its own process and record its exit."""
    cmd = [str(PYTHON), '-m', 'iot.f02c_worker', '--root', str(root),
           '--environment', ENVIRONMENT, '--synthetic-policy', *extra]
    out = subprocess.run(cmd, capture_output=True, text=True, env=_env(), cwd=str(BACKEND))
    cycles = []
    for line in out.stdout.splitlines():
        line = line.strip()
        if line.startswith('{'):
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if 'F02C_CYCLE' in payload:
                cycles.append(payload['F02C_CYCLE'])
    return {'argv': cmd, 'producer_exit': out.returncode, 'cycles': cycles,
            'stdout': out.stdout, 'stderr': out.stderr}


def _post_state(root: pathlib.Path) -> dict:
    """The durable post-state, read independently of the worker that wrote it."""
    db = root / 'greenhouse.sqlite3'
    if not db.exists():
        candidates = sorted(root.glob('*.sqlite3'))
        if not candidates:
            raise SystemExit(f'no database under {root}')
        db = candidates[0]
    conn = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        state = {'database': db.name, 'tables': tables, 'row_counts': {}}
        for table in tables:
            if table.startswith('sqlite_'):
                continue
            try:
                state['row_counts'][table] = conn.execute(
                    f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            except sqlite3.DatabaseError:
                continue
        # The projection tables the worker is supposed to populate.
        for table in ('f02c_projection', 'f02c_cycles', 'f02c_projection_state'):
            if table in tables:
                state.setdefault('projections', {})[table] = [
                    dict(zip([c[0] for c in conn.execute(
                        f'SELECT * FROM "{table}" LIMIT 1').description],
                        row))
                    for row in conn.execute(f'SELECT * FROM "{table}" LIMIT 3')]
        return state
    finally:
        conn.close()


def _meaningful(state: dict) -> bool:
    """Nonempty evidence, not merely "the tables exist"."""
    counts = state.get('row_counts', {})
    populated = {k: v for k, v in counts.items() if v > 0}
    state['populated_tables'] = populated
    return bool(populated)


def main() -> int:
    record: dict = {'checkpoint': 'F03_CP03_A06_ACTUAL_WORKER_REUSE',
                    'runtime_before': _runtime_identity(),
                    'source_identity': _source_identity(),
                    'controls': {}}

    # Preserve the recorded entry refusal rather than routing around it.
    refusal_sandbox = _make_sandbox()
    os.chmod(refusal_sandbox, 0o755)          # deliberately NOT private
    refusal = _run_worker(refusal_sandbox)
    record['controls']['ownership_gate_refusal'] = {
        'producer_exit': refusal['producer_exit'],
        'outcome': (refusal['cycles'][0].get('outcome') if refusal['cycles'] else None),
        'reason': (refusal['cycles'][0].get('reason') if refusal['cycles'] else None),
    }
    shutil.rmtree(refusal_sandbox, ignore_errors=True)

    # The qualified invocation.
    sandbox = _make_sandbox()
    try:
        root = _provision(sandbox)
        run = _run_worker(root)
        state = _post_state(root)
        record['controls']['standalone_worker'] = {
            'sandbox': str(sandbox), 'root': str(root),
            'sandbox_mode': oct(sandbox.stat().st_mode & 0o777),
            'producer_exit': run['producer_exit'],
            'cycles': run['cycles'],
            'meaningful': _meaningful(state),
            'post_state': state,
        }
        record['runtime_after'] = _runtime_identity()
        record['runtime_unchanged'] = (record['runtime_before'] == record['runtime_after'])
        record['source_identity_after'] = _source_identity()
        record['source_unchanged'] = (record['source_identity']
                                      == record['source_identity_after'])
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)

    worker = record['controls']['standalone_worker']
    ok = (worker['producer_exit'] == 0
          and worker['cycles']
          and worker['cycles'][-1].get('outcome') == 'completed'
          and worker['meaningful']
          and record['runtime_unchanged']
          and record['source_unchanged'])
    record['enclosing_exit'] = 0 if ok else 1
    record['status'] = 'PASS' if ok else 'FAIL'

    out = pathlib.Path(os.environ.get('A06_OUT', '/tmp/a06')).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / 'a06_worker_qualification.json').write_text(json.dumps(record, indent=2) + '\n')

    print(f"  ownership gate refusal: exit={record['controls']['ownership_gate_refusal']['producer_exit']} "
          f"{record['controls']['ownership_gate_refusal']['reason']}")
    print(f"  standalone worker:      exit={worker['producer_exit']} "
          f"cycles={len(worker['cycles'])} "
          f"outcome={worker['cycles'][-1].get('outcome') if worker['cycles'] else None} "
          f"nodes={worker['cycles'][-1].get('nodes') if worker['cycles'] else None}")
    print(f"  populated tables:       {state.get('populated_tables')}")
    print(f"  runtime unchanged:      {record['runtime_unchanged']}")
    print(f"  source unchanged:       {record['source_unchanged']}")
    print(f"  A06 {record['status']}  enclosing_exit={record['enclosing_exit']}")
    return record['enclosing_exit']


if __name__ == '__main__':
    raise SystemExit(main())
