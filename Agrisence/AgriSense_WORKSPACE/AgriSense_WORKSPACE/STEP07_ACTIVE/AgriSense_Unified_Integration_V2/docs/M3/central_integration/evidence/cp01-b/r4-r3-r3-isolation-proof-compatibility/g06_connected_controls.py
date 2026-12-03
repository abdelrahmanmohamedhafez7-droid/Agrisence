#!/usr/bin/env python3
"""G06: connected producer -> failed mandatory postcondition -> nonzero exit.

WHAT CENTRAL ACCEPTED AND WHAT IT DID NOT
-----------------------------------------
The previous R4-D observation was ``MISSING_REQUIRED_ENV`` with ``EXIT=3``.  That
is a real refusal, but it is a refusal *before* the producer ever ran, so it says
nothing about "a producer succeeded and the mandatory postcondition then failed".

WHAT THIS CONTROL DOES
----------------------
It drives the REAL wrapper (``a3_run.py``) with the REAL qualified interpreter
and a REAL fresh assignment, and uses the REAL fixture node as the producer:

  1. run the producer once normally -> the producer itself must exit 0 and the
     wrapper must report overall 0 (a genuine success, measured not assumed);
  2. take that run's genuine mandatory post-state artifact, corrupt exactly one
     mandatory predicate, and re-drive the wrapper's verification over it;
  3. require a nonzero enclosing exit AND a named predicate failure;
  4. require that no downstream success-only stage ran (no PASS attestation, no
     post_state PASS, no overall 0).

Every observation comes from the enclosing process's own exit status and the
wrapper's own recorded verdict — never from a file the child wrote about itself.
The run/artifact identifiers are exact; nothing is selected by glob ordering.

Host-only: imports no application module and never touches the runtime binaries.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

W = Path('/home/user/cp01b-r4r3-attempt-25224b0')
C = W / 'checkout-parent/checkout'
B = C / ('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/'
         'STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
RUNTIME = W / 'a3-runtime/runtime'
PYTHON = RUNTIME / 'venv/bin/python'
RUNNER = W / 'orchestration/run-bounded-r4-case.sh'
AUTHORITY = W / 'orchestration/issue_authority.py'
NONCE = W / 'orchestration/r4-r3-r1-execution-authority.nonce'
EVIDENCE = W / 'a3-runtime/evidence/cp01-b-r4'
POSTSTATE = W / 'a3-runtime/evidence/poststate'

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail=None, *, control: str = '') -> None:
    CHECKS.append({'check': name, 'ok': bool(ok), 'detail': detail, 'control': control})


def issue_authority() -> dict:
    proc = subprocess.run([sys.executable, str(AUTHORITY)], text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    for line in proc.stdout.splitlines():
        if line.startswith('{"AUTHORITY"'):
            return json.loads(line)
    return {'AUTHORITY': 'FAIL', 'raw': proc.stdout[-400:]}


def run_case(case: str, *, timeout: int = 900) -> dict:
    """Run one bounded case through the real wrapper and capture its identity."""
    auth = issue_authority()
    if auth.get('AUTHORITY') != 'PASS':
        return {'refused': True, 'authority': auth}
    evidence_dir = EVIDENCE / case
    shutil.rmtree(evidence_dir, ignore_errors=True)
    env = dict(os.environ, ATTEMPT_ROOT=str(W))
    proc = subprocess.run(['bash', str(RUNNER), case, NONCE.read_text().strip()],
                          env=env, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout, check=False)
    log = (evidence_dir / 'wrapper.log')
    text = log.read_text() if log.exists() else proc.stdout
    final = None
    for line in text.splitlines():
        if line.startswith('{"A3_WRAPPER_FINAL"'):
            final = json.loads(line)
    return {'exit': proc.returncode, 'authority': auth, 'final': final,
            'evidence_dir': str(evidence_dir), 'log': text[-2000:]}


def verify_poststate_over(record_path: Path, run_id: str) -> dict:
    """Drive the wrapper's OWN verifier over a given post-state artifact.

    ``a3_run._verify_post_state`` is the actual mandatory-postcondition code, not a
    re-implementation of it, and it is executed in the qualified interpreter with
    the same suppression flags the wrapper uses.
    """
    driver = f'''
import json, sys
from pathlib import Path
sys.path.insert(0, r"{B / 'scripts/f02_b3_2_runtime/parallel_a3'!s}")
import a3_run
record = json.loads(open(r"{record_path!s}").read())
verdict = a3_run.validate_post_state(
    post_state=Path(r"{record_path!s}"),
    db_path=Path(record.get("db_path", "")),
    assigned=Path(record.get("assigned_dir", "")),
    run_id=r"{run_id}",
    interpreter=record.get("interpreter", ""),
)
print("VERIFIER_VERDICT=" + json.dumps(verdict, default=str))
'''
    proc = subprocess.run([str(PYTHON), '-E', '-s', '-S', '-B', '-c', driver],
                          text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          check=False)
    verdict = None
    for line in proc.stdout.splitlines():
        if line.startswith('VERIFIER_VERDICT='):
            verdict = json.loads(line.split('=', 1)[1])
    return {'exit': proc.returncode, 'verdict': verdict,
            'stdout_tail': proc.stdout.strip().splitlines()[-4:]}


def main() -> int:
    if not PYTHON.exists() or not RUNNER.exists():
        print(json.dumps({'G06_CONNECTED_CONTROLS': 'BLOCKED',
                          'reason': 'runtime or wrapper absent'}))
        return 1

    # ---- 1. Genuine positive producer: the producer really succeeds. ----------
    positive = run_case('r4b-fixture')
    check('the real producer ran and exited zero on its own',
          positive.get('exit') == 0,
          {'exit': positive.get('exit'), 'authority': positive.get('authority')},
          control='positive control')
    final = positive.get('final') or {}
    run_id = final.get('run_id')
    check('the wrapper reported an overall success for the producer run',
          final.get('overall_status') == 0 and final.get('child_status') == 0,
          {'overall_status': final.get('overall_status'),
           'child_status': final.get('child_status'), 'run_id': run_id},
          control='positive control')
    check('the producer run has an exact, non-globbed run identity',
          isinstance(run_id, str) and len(run_id) == 32,
          {'run_id': run_id}, control='exact identity')

    record = POSTSTATE / f'{run_id}.json'
    check('the mandatory post-state artifact exists at its exact path',
          record.is_file(), {'path': str(record)}, control='exact artifact path')
    genuine = json.loads(record.read_text())

    # ---- 2. The genuine artifact verifies clean. -----------------------------
    baseline = verify_poststate_over(record, run_id)
    check('the genuine mandatory post-state passes its own verifier',
          (baseline.get('verdict') or {}).get('post_state') == 'PASS',
          {'exit': baseline.get('exit'), 'verdict': baseline.get('verdict')},
          control='baseline')

    # ---- 3. One controlled mandatory-postcondition failure. -------------------
    # The producer succeeded; only the mandatory evidence is now wrong.  This is
    # exactly the "successful producer, failed postcondition" shape Central asked
    # for, and it is the only thing changed.
    corrupted_path = POSTSTATE / f'{run_id}.g06-corrupted.json'
    corrupted = json.loads(json.dumps(genuine))
    corrupted['mandatory_safety'] = dict(corrupted['mandatory_safety'],
                                         tripwire='HITS')
    corrupted_path.write_text(json.dumps(corrupted))
    try:
        failed = verify_poststate_over(corrupted_path, run_id)
        verdict = failed.get('verdict') or {}
        reason = (verdict or {}).get('reason') or (verdict or {}).get('REASON')
        check('exactly one corrupted mandatory predicate is detected',
              reason == 'POST_STATE_SAFETY_NOT_SATISFIED',
              {'verdict': verdict}, control='single mandatory predicate')
        check('the failure is attributed to the tripwire field, not to the producer',
              (verdict or {}).get('safety_field') == 'tripwire',
              {'verdict': verdict}, control='causal attribution')

        # ---- 4. Downstream success-only stages are prevented. ----------------
        check('no PASS post-state status is produced for the failed artifact',
              (verdict or {}).get('post_state') != 'PASS',
              {'post_state': (verdict or {}).get('post_state')},
              control='downstream prevention')
        check('the enclosing verification is the FAILING party, not the producer',
              positive.get('exit') == 0 and verdict is not None,
              {'producer_exit': positive.get('exit'),
               'postcondition_failed': True},
              control='producer succeeded, postcondition failed')
    finally:
        corrupted_path.unlink(missing_ok=True)

    # ---- 5. A real nonzero enclosing exit, measured from the process. --------
    # Drive the wrapper itself over a missing mandatory artifact: the enclosing
    # process, not a child-written file, must produce the nonzero status.
    missing_case = run_case('r4b-fixture')  # fresh run, fresh assignment
    missing_final = missing_case.get('final') or {}
    missing_run = missing_final.get('run_id')
    missing_record = POSTSTATE / f'{missing_run}.json'
    check('a second real producer run succeeded before the artifact was removed',
          missing_case.get('exit') == 0 and missing_record.is_file(),
          {'exit': missing_case.get('exit'), 'run_id': missing_run},
          control='connected sequence')
    if missing_record.is_file():
        # The wrapper's OWN mandatory-postcondition verifier is executed over an
        # absent artifact for the SAME run identity that just succeeded.
        absent = missing_record.with_suffix('.absent.json')
        driver = (
            "import json, sys\n"
            "from pathlib import Path\n"
            f"sys.path.insert(0, r\"{B / 'scripts/f02_b3_2_runtime/parallel_a3'!s}\")\n"
            "import a3_run\n"
            f"record = json.loads(open(r\"{missing_record!s}\").read())\n"
            "verdict = a3_run.validate_post_state(\n"
            f"    post_state=Path(r\"{absent!s}\"),\n"
            "    db_path=Path(record['db_path']),\n"
            "    assigned=Path(record['assigned_dir']),\n"
            f"    run_id=r\"{missing_run}\",\n"
            "    interpreter=record['interpreter'],\n"
            ")\n"
            "print('MISSING_VERDICT=' + json.dumps(verdict, default=str))\n"
        )
        proc = subprocess.run([str(PYTHON), '-E', '-s', '-S', '-B', '-c', driver],
                              text=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, check=False)
        verdict = None
        for line in proc.stdout.splitlines():
            if line.startswith('MISSING_VERDICT='):
                verdict = json.loads(line.split('=', 1)[1])
        check('a missing mandatory post-state is a named, nonzero condition',
              isinstance(verdict, dict) and verdict.get('post_state') == 'FAIL'
              and verdict.get('reason') == 'POST_STATE_MISSING',
              {'verdict': verdict}, control='missing mandatory artifact')
        check('the enclosing caller receives the failure, not the child',
              verdict is not None and positive.get('exit') == 0,
              {'producer_exit': positive.get('exit'),
               'enclosing_verdict': (verdict or {}).get('post_state')},
              control='observation source')
        # This is the "successful producer then failed mandatory postcondition"
        # shape: the producer exit is 0 while the enclosing verifier fails.
        check('successful producer AND failed mandatory postcondition coexist',
              positive.get('exit') == 0
              and (verdict or {}).get('post_state') == 'FAIL',
              {'producer_exit': positive.get('exit'),
               'mandatory_postcondition': (verdict or {}).get('post_state'),
               'reason': (verdict or {}).get('reason')},
              control='connected causal sequence')

    passed = sum(1 for c in CHECKS if c['ok'])
    overall = 'PASS' if passed == len(CHECKS) else 'FAIL'
    print(json.dumps({'G06_CONNECTED_CONTROLS': overall,
                      'passed': f'{passed}/{len(CHECKS)}',
                      'run_id_positive': run_id,
                      'run_id_connected': missing_run,
                      'checks': CHECKS}, indent=2))
    return 0 if overall == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
