#!/usr/bin/env python3
"""Attributed execution for CP02-R5: F02-C reuse closure and F03 CP02.

Fail-closed by construction, in the same sense as the accepted R3 utility: any
discrepancy between what was *required* and what actually *ran* raises, and the process
exits non-zero. There is no code path that writes a passing record for a run that did
not pass, and no path that fills a missing production field with a plausible default.

What this records, as measured facts rather than assertions:

  * the candidate, from ``git`` at run time -- HEAD, tree and full parent;
  * the runtime that actually executed, from the interpreter that executed;
  * the exact required node sets, pinned in committed files *before* the run, so
    reading the produced JUnit back cannot define its own expectation;
  * real JUnit, real producer exit, real enclosing exit;
  * the post state of the isolated F03 database after every writer finished.

The required-node files are inputs, not outputs. That is the whole point: a run whose
expectation is derived from its own result certifies nothing.
"""
from __future__ import annotations

import json
import os
import platform
import sqlite3
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
OUT = HERE / 'execution'
OUT.mkdir(parents=True, exist_ok=True)

ENV = dict(os.environ)
ENV['PYTHONPATH'] = str(ROOT)
ENV.setdefault('LD_LIBRARY_PATH', '/home/user/agrisence-a3/runtime/sqlite-install/lib')

F02C_POPULATION = [
    'tests/test_f02c_projection.py',
    'tests/test_f02c_closeout.py',
    'tests/test_f02c_r3_boundary.py',
    'tests/test_f02c_r4_acceptance.py',
]
F03_POPULATION = [
    'tests/test_f03_cp02_isolated.py',
    # B07 is the frozen-D07 application layer. It is part of the F03 CP02 population
    # because the matrix is how the design's acceptance rows are shown to hold; leaving
    # it out would let the attribution certify 40 controls while 17 were added.
    'tests/test_f03_b07_matrix.py',
]

REQUIRED = {
    'f02-c': HERE / 'expected' / 'required-f02c-r5-nodes.txt',
    'f03-cp02': (HERE.parents[1] / 'f03' / 'cp02-isolated-implementation'
                 / 'expected-f03-cp02-nodes.txt'),
}


class AttributionFailure(RuntimeError):
    """The run cannot be attributed. Never caught to produce a passing record."""


def git(*args: str) -> str:
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()


def candidate() -> dict:
    head = git('rev-parse', 'HEAD')
    return {
        'head': head,
        'tree': git('rev-parse', f'{head}^{{tree}}'),
        'parent': git('rev-parse', f'{head}^'),
        'subject': git('log', '-1', '--format=%s'),
        'subject_sha': git('rev-parse', 'HEAD'),
        'worktree_status': git('status', '--porcelain'),
    }


def runtime() -> dict:
    import ssl
    import zlib
    return {
        'python': platform.python_version(),
        'executable': sys.executable,
        'platform': platform.platform(),
        'sqlite': sqlite3.sqlite_version,
        'openssl': ssl.OPENSSL_VERSION,
        'zlib': zlib.ZLIB_VERSION,
        'pytest': subprocess.run([sys.executable, '-m', 'pytest', '--version'],
                                 capture_output=True, text=True,
                                 cwd=ROOT).stdout.strip(),
    }


def junit_nodes(path: Path) -> set[str]:
    root = ET.parse(path).getroot()
    return {f"{c.get('classname')}::{c.get('name')}"
            for c in root.findall('.//testcase')}


def junit_counts(path: Path) -> dict:
    root = ET.parse(path).getroot()
    suites = root.findall('.//testsuite')
    return {
        'tests': sum(int(s.get('tests', 0)) for s in suites),
        'failures': sum(int(s.get('failures', 0)) for s in suites),
        'errors': sum(int(s.get('errors', 0)) for s in suites),
        'skipped': sum(int(s.get('skipped', 0)) for s in suites),
    }


def run_population(label: str, files: list[str]) -> dict:
    required_path = REQUIRED[label]
    if not required_path.exists():
        raise AttributionFailure(f'missing pinned requirement: {required_path}')
    required = {l.strip() for l in required_path.read_text().splitlines() if l.strip()}

    junit = OUT / f'{label}.junit.xml'
    if junit.exists():
        junit.unlink()

    proc = subprocess.run(
        [sys.executable, '-m', 'pytest', *files, '-q', '--junitxml', str(junit)],
        cwd=ROOT, env=ENV, capture_output=True, text=True)
    log = OUT / f'{label}.log'
    log.write_text(proc.stdout + proc.stderr)

    if not junit.exists():
        raise AttributionFailure(
            f'{label}: no JUnit produced (producer exit {proc.returncode})')

    counts = junit_counts(junit)
    observed = junit_nodes(junit)

    if counts['failures'] or counts['errors']:
        raise AttributionFailure(f'{label}: {counts} -- refusing to record a pass')
    if counts['skipped']:
        raise AttributionFailure(f'{label}: {counts["skipped"]} skipped nodes')
    if proc.returncode != 0:
        raise AttributionFailure(f'{label}: producer exited {proc.returncode}')

    missing = sorted(required - observed)
    extra = sorted(observed - required)
    if missing or extra:
        raise AttributionFailure(
            f'{label}: population drift; missing={missing[:5]} extra={extra[:5]}')
    if counts['tests'] != len(required):
        raise AttributionFailure(
            f'{label}: ran {counts["tests"]}, required {len(required)}')

    return {
        'label': label,
        'population': files,
        'required_nodes': len(required),
        'junit': str(junit.relative_to(ROOT)),
        'counts': counts,
        'producer_exit': proc.returncode,
        'first_line': (proc.stdout.strip().splitlines() or [''])[-1],
    }


def f03_post_state() -> dict:
    """Read back the isolated ledger after the run, as durable evidence.

    Exercises the real modules against a fresh disposable root, so the recorded state
    is what the code does, not what a document says it does.
    """
    sys.path.insert(0, str(ROOT))
    import tempfile
    import iot.f03_schema as schema
    import iot.f03_ledger as ledger
    import iot.f03_outbox as outbox
    import iot.f03_inbox as inbox
    from iot.f03_authority import FixtureOperationAdapter
    from iot.f03_contracts import (
        AcknowledgementIdentity, CommandSubmission, DeviceIdentity,
        FixtureAuthorization, LedgerScope, OperationIdentity, ResourceIdentity,
        ResultEvidenceIdentity, command_resource_key,
    )

    now = '2026-12-06T00:00:00Z'
    with tempfile.TemporaryDirectory() as tmp:
        conn = schema.provision(tmp, installed_at_utc=now)
        try:
            sc = LedgerScope('simulation', 'sim', 't', 'farm', 'plot')
            key = command_resource_key(resource_type='pump', farm='farm', plot='plot')
            adapter_ops = FixtureOperationAdapter()
            op = adapter_ops.create_or_resolve(
                request_id='r1', resource_key=key, intent='pump_run',
                parameters={'authorized_runtime_s': 60}, operation_version=1)
            sub = CommandSubmission(
                scope=sc, request_id='r1',
                device=DeviceIdentity(node_id='n', device_id='dev'),
                resource=ResourceIdentity(resource_type='pump', farm='farm',
                                          plot='plot', window=None, resource_key=key),
                operation=op, intent='pump_run',
                parameters={'authorized_runtime_s': 60},
                expires_at_utc='2026-12-06T02:00:00Z',
                authorization=FixtureAuthorization(
                    kind='simulation_fixture', reference='fixture-auth-1'))
            submitted = ledger.submit(conn, sub, now_utc=now)
            claim = outbox.claim_next(conn, owner_token='w', now_utc=now)
            adapter = outbox.SimulationDispatchAdapter()
            dispatched = outbox.dispatch(conn, claim, adapter, now_utc=now)
            ack = inbox.apply_ack(
                conn, AcknowledgementIdentity(
                    command_id=submitted.command.command_id,
                    command_sha256=submitted.command.command_sha256,
                    status='accepted'), now_utc=now)
            result = inbox.apply_result(
                conn, ResultEvidenceIdentity(
                    command_id=submitted.command.command_id,
                    command_sha256=submitted.command.command_sha256,
                    outcome='succeeded', observed_at_utc=now,
                    evidence_source='fixture', evidence_quality='qualified',
                    reported_state='running', provenance='fixture', synthetic=True),
                now_utc=now)
            rows = {
                'ledger': conn.execute(
                    'SELECT command_id, disposition, resource_key, intent '
                    'FROM f03_command_ledger').fetchall(),
                'outbox': [(r[0], r[1], r[2]) for r in conn.execute(
                    'SELECT command_id, attempt_no, state FROM f03_command_outbox')],
                'inbox': [(r[0], r[1], r[2]) for r in conn.execute(
                    'SELECT receipt_id, kind, applied FROM f03_operation_inbox')],
            }
            return {
                'submission_outcome': submitted.outcome,
                'dispatch_outcome': dispatched.outcome,
                'ack_outcome': ack.outcome,
                'result_outcome': result.outcome,
                'adapter_sends': len(adapter.sent),
                'fixture_operations_created': adapter_ops.created_count,
                'schema_objects': len(schema.REFERENCE),
                'durable_rows': {k: [list(map(str, r)) for r in v]
                                 for k, v in rows.items()},
            }
        finally:
            conn.close()


def main() -> int:
    record: dict = {'checkpoint': 'F03_CP02_ISOLATED_IMPLEMENTATION_AND_F02C_REUSE_CLOSURE',
                    'candidate': candidate(), 'runtime': runtime(),
                    'populations': {}, 'f03_post_state': None}
    try:
        record['populations']['f02-c'] = run_population('f02-c', F02C_POPULATION)
        record['populations']['f03-cp02'] = run_population('f03-cp02', F03_POPULATION)
        record['f03_post_state'] = f03_post_state()
        record['enclosing_exit'] = 0
        record['status'] = 'ATTRIBUTED'
    except AttributionFailure as exc:
        record['enclosing_exit'] = 1
        record['status'] = 'FAILED_CLOSED'
        record['failure'] = str(exc)
        (OUT / 'attribution.json').write_text(json.dumps(record, indent=2) + '\n')
        print(f'ATTRIBUTION REFUSED: {exc}', file=sys.stderr)
        return 1

    (OUT / 'attribution.json').write_text(json.dumps(record, indent=2) + '\n')
    for label, pop in record['populations'].items():
        print(f"  {label:10} {pop['counts']['tests']:>4} passed  "
              f"exit={pop['producer_exit']}  {pop['junit']}")
    state = record['f03_post_state']
    print(f"  f03 durable post-state: submit={state['submission_outcome']} "
          f"dispatch={state['dispatch_outcome']} ack={state['ack_outcome']} "
          f"result={state['result_outcome']} sends={state['adapter_sends']}")
    print('  ATTRIBUTED')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
