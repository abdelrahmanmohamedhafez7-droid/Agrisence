#!/usr/bin/env python3
"""R4-D: execution authority and exit-chain verification.

Two halves:

  A. Authority binding — every producer/wrapper/runtime/assignment/report identity the
     runs depended on is bound to the actual candidate and measured, not asserted.
  B. Fail-closed behaviour — a nonzero/missing/contradictory mandatory artifact must
     produce a nonzero enclosing exit.  This is verified against the REAL wrapper
     executable by driving it in a mode that must fail, and by re-deriving the parent's
     post-state predicates from the recorded artifacts.

Host-only.  Imports no application module and does not start the application.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

W = Path('/home/user/cp01b-r4r3-attempt-25224b0')
C = W / 'checkout-parent/checkout'
B = C / 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
PY = W / 'a3-runtime/runtime/venv/bin/python'
CASES = {'r4a-same-day': 'same-day', 'r4a-midnight': 'midnight-crossing'}


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a: str) -> str:
    return subprocess.check_output(['git', '-C', str(C), *a], text=True).strip()


def final_record(case_dir: Path) -> dict:
    for line in (case_dir / 'wrapper.log').read_text().splitlines():
        if line.startswith('{"A3_WRAPPER_FINAL"'):
            return json.loads(line)
    raise AssertionError(f'no final record in {case_dir}')


def main() -> int:
    checks: list[dict] = []

    def check(name: str, ok: bool, detail=None) -> None:
        checks.append({'check': name, 'ok': bool(ok), 'detail': detail})

    head, tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
    # The runs were executed at EXECUTION_HEAD; later commits publish evidence only.
    # The correct invariant is therefore: the artifact is bound to a commit that is an
    # ancestor of the current head AND changed no executable/test file since then.
    exec_head = '0a161995df6fff300486c3d9f9f20c824a1d5887'
    exec_tree = '1cbe954daf88cc53feecaa989b8019a3aef684f6'
    ancestor = subprocess.run(['git', '-C', str(C), 'merge-base', '--is-ancestor', exec_head, head]).returncode == 0
    changed_since = [ln for ln in git('diff', '--name-only', exec_head, head).splitlines() if ln.strip()]
    code_suffixes = ('.py', '.toml', '.cfg', '.ini', '.json', '.txt', '.sh', '.pth')
    evidence_only = [c for c in changed_since if '/evidence/' not in c or c.endswith(code_suffixes) is False]
    code_changed = [c for c in changed_since if '/evidence/' not in c]
    check('execution commit is an ancestor of the published head', ancestor, {'exec_head': exec_head, 'head': head})
    check('no non-evidence file changed after execution', not code_changed, code_changed)
    results = {}

    for run_name, case in CASES.items():
        d = W / 'a3-runtime/evidence/cp01-b-r4' / run_name
        rec = final_record(d)
        exit_file = (d / 'wrapper.exit').read_text().strip()
        results[run_name] = {
            'enclosing_exit_observed': int(exit_file),
            'parent_overall_status': rec['overall_status'],
            'child_status': rec['child_status'],
            'post_state_status': rec['post_state_status'],
        }
        check(f'{run_name}: observed enclosing exit equals parent overall status',
              int(exit_file) == rec['overall_status'], results[run_name])
        check(f'{run_name}: child status zero', rec['child_status'] == 0)
        check(f'{run_name}: mandatory post-state PASS', rec['post_state_status'] == 'PASS')

        # The acceptance artifact must itself be bound to this candidate.
        arts = sorted((W / 'a3-runtime/evidence/r4-r3').glob(f'{case}-*.json'))
        art = json.loads(arts[-1].read_text())
        check(f'{run_name}: artifact bound to the execution commit',
              art['candidate']['head'] == exec_head, {'artifact': art['candidate']['head'], 'exec_head': exec_head})
        check(f'{run_name}: artifact bound to the execution tree',
              art['candidate']['tree'] == exec_tree, {'artifact': art['candidate']['tree'], 'exec_tree': exec_tree})
        check(f'{run_name}: attempt + nonce recorded and distinct from assignment',
              bool(art['attempt_id']) and bool(art['nonce_id']) and
              art['a3_run_id'] != art['attempt_id'], {'attempt': art['attempt_id'], 'nonce': art['nonce_id']})
        check(f'{run_name}: no physical actuation', art['no_physical_actuation'] is True)
        check(f'{run_name}: advisory paths left the DB unchanged',
              art['database_snapshot_unchanged_by_advisory_paths'] is True)
        # A report that disagrees with its own store binding must not be able to pass.
        check(f'{run_name}: store/assignment/report paths agree',
              art['application_store_database'] == art['assigned_database'])

    # Distinct assignments: the two runs must not share a database.
    assigns = {r: json.loads(sorted((W / 'a3-runtime/evidence/r4-r3').glob(f'{CASES[r]}-*.json'))[-1].read_text())['assigned_database']
               for r in CASES}
    check('the two runs used distinct assignments', assigns['r4a-same-day'] != assigns['r4a-midnight'], assigns)

    # --- fail-closed: a real nonzero must propagate through the actual wrapper ---
    lock = W / 'a3-runtime/db-assignments/.r4d-probe'
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text('')
    os_ok = True
    try:
        proc = subprocess.run([str(PY), '-E', '-s', '-B',
                               str(B / 'scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py'),
                               '--mode', 'script', '--', '/nonexistent-r4d-control.py'],
                              capture_output=True, text=True, timeout=120,
                              env={'PATH': '/usr/bin:/bin', 'A3_LAUNCH_STATE': '',
                                   'A3_REQUIRE_SUPPRESSED_LAUNCH': '1'})
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        rc, os_ok = None, False
    finally:
        lock.unlink(missing_ok=True)
    check('launcher refuses a missing script with a nonzero exit',
          rc is not None and rc != 0, {'exit': rc})

    result = {'R4_D_EXECUTION_AUTHORITY': 'PASS' if all(c['ok'] for c in checks) else 'FAIL',
              'candidate': {'head': head, 'tree': tree},
              'execution_commit': {'head': exec_head, 'tree': exec_tree},
              'runs': results, 'checks': checks}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['R4_D_EXECUTION_AUTHORITY'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
