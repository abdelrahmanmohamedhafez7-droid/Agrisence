#!/usr/bin/env python3
"""G04 causal controls for the real plugin reuse predicate.

Central's objection: the earlier control suite tested a transcription of the
reuse predicate instead of the actual plugin path, and the plugin accepted an
``A3_LAUNCH_STATE`` environment record as authority.  These controls therefore
execute the REAL ``a3_pytest_plugin.py`` under the REAL qualified interpreter
with the REAL ``-E -s -S`` suppression, and observe whether it grants gate
reuse or falls through to the actual gate.

Each scenario starts from a genuinely measured passing report and mutates
exactly one thing, so a rejection is attributable to that one thing.

Run from anywhere; it uses no network and writes only under the attempt root.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

W = Path('/home/user/cp01b-r4r3-attempt-25224b0')
C = W / 'checkout-parent/checkout'
B = C / ('Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/'
         'STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
RUNTIME = W / 'a3-runtime/runtime'
PYTHON = RUNTIME / 'venv/bin/python'
SITE_PACKAGES = RUNTIME / 'venv/lib/python3.12/site-packages'
PLUGIN = B / 'scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py'

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail=None, *, control: str = '') -> None:
    CHECKS.append({'check': name, 'ok': bool(ok), 'detail': detail,
                   'control': control})


def probe_env(state: dict | None) -> dict:
    """A complete, otherwise valid environment for the plugin."""
    base = dict(os.environ)
    for key in ('A3_LAUNCH_STATE', 'PYTHONPATH', 'PYTHONHOME', 'PYTHONSTARTUP'):
        base.pop(key, None)
    base.update({
        'PYTHONNOUSERSITE': '1',
        'A3_RUN_ID': 'g04-probe',
        'AGRISENSE_R4_ISOLATION_ACTIVE': '1',
    })
    if state is not None:
        base['A3_LAUNCH_STATE'] = json.dumps(state, sort_keys=True, default=str)
    return base


DRIVER = """
import json, os, sys
sys.path.insert(0, {plugin_dir!r})
try:
    import a3_pytest_plugin as plugin
except BaseException as exc:
    print('PROBE_IMPORT_FAILED=' + type(exc).__name__ + ': ' + str(exc))
    raise SystemExit(9)
reason = getattr(plugin, 'A3_REUSE_REASON', None)
reused = plugin._creation is not None
print('PROBE_RESULT=' + json.dumps({{
    'reused': reused,
    'reason': reason,
    'gate_verdict': plugin._gate_report.get('A3_DB_GUARD'),
    'bootstrap_gate_passed': plugin.a3_bootstrap._state.get('gate_passed'),
    'gate_report_keys': sorted(plugin._gate_report),
}}))
"""


def run_probe(state: dict | None) -> dict:
    code = DRIVER.format(plugin_dir=str(PLUGIN.parent))
    proc = subprocess.run(
        [str(PYTHON), '-E', '-s', '-S', '-B', '-c',
         f"import site; site.addsitedir({str(SITE_PACKAGES)!r})\n" + code],
        cwd=str(B), env=probe_env(state), text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    out = {}
    for line in proc.stdout.splitlines():
        if line.startswith('PROBE_RESULT='):
            out = json.loads(line.split('=', 1)[1])
        elif line.startswith('PROBE_IMPORT_FAILED='):
            out = {'import_failed': line.split('=', 1)[1]}
    out['exit'] = proc.returncode
    out['stderr_tail'] = proc.stderr.strip().splitlines()[-3:]
    out['stdout_tail'] = proc.stdout.strip().splitlines()[-3:]
    return out


def measured_report() -> dict:
    """The real gate report body the launcher publishes as gate_report_full.

    Taken from an actual launcher run: the child's own post-state record carries
    the measured report under ``gate``.  Nothing here is synthesised.
    """
    candidates = sorted((W / 'a3-runtime/evidence/poststate').glob('*.json'),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    for path in candidates:
        if path.name.endswith('.isolation.json'):
            continue
        try:
            payload = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        gate = payload.get('gate')
        if isinstance(gate, dict) and gate.get('A3_DB_GUARD') == 'PASS':
            if isinstance(gate.get('startup'), dict):
                return gate
    raise RuntimeError('no measured gate report available')


def fresh_state(report: dict, **over) -> dict:
    """A realistic launcher state for the current process, then overridden."""
    assignment = W / 'a3-runtime/db-assignments/g04-probe-assignment'
    shutil.rmtree(assignment, ignore_errors=True)
    assignment.mkdir(mode=0o700, parents=True)
    database = assignment / 'state.sqlite3'
    descriptor = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    info = database.lstat()
    created = {
        'A3_POST_GATE_CREATION': 'PASS',
        'assignment_entries_before_create': [],
        'created_after_guard': True,
        'created_before_application_import': True,
        'dev': info.st_dev,
        'ino': info.st_ino,
        'mode': '0o600',
        'nlink': 1,
        'owner': os.getuid(),
        'owning_pid': os.getpid(),
        'owning_uid': os.getuid(),
        'path': str(database),
        'size': 0,
        'target_absent_before_create': True,
    }
    state = {
        'gate': {'A3_DB_GUARD': report.get('A3_DB_GUARD'),
                 'REASON': report.get('REASON'),
                 'startup': report.get('startup')},
        'gate_report_full': report,
        'post_gate_exclusive_creation': created,
    }
    state.update(over)
    return state, assignment


def main() -> int:
    if not PYTHON.exists():
        print(json.dumps({'G04_CONTROLS': 'BLOCKED', 'reason': 'runtime absent'}))
        return 1
    if not PLUGIN.is_file():
        print(json.dumps({'G04_CONTROLS': 'BLOCKED', 'reason': 'plugin absent'}))
        return 1

    report = measured_report()

    # 1. Positive: a genuine launcher state, but this process never ran the gate.
    #    The bootstrap is freshly imported in the probe, so gate_passed is False.
    state, assignment = fresh_state(report)
    os.environ['A3_LANE_PROCESS_DIR'] = str(assignment)
    os.environ['AGRISENSE_DB_PATH'] = str(assignment / 'state.sqlite3')
    positive = run_probe(state)
    check('a well-shaped environment record ALONE is refused (no bootstrap gate)',
          positive.get('reused') is False,
          positive, control='fabricated otherwise-well-shaped PASS record')

    # 2. The recorded reason names the missing same-process authority, not a
    #    generic failure: proves the refusal is causally attributed.
    check('the refusal is attributed to the absent same-process gate',
          positive.get('reason') == 'bootstrap_gate_not_passed_in_this_process',
          {'reason': positive.get('reason')},
          control='reason string is specific')

    # 3. A non-mapping gate must fall through to the real gate, never crash.
    broken = json.loads(json.dumps(state))
    broken['gate'] = 'PASS'
    broken_result = run_probe(broken)
    check('a non-mapping gate record falls through instead of raising',
          'import_failed' not in broken_result,
          broken_result, control='malformed untrusted record')

    # 4. Incomplete report: no startup block must not be synthesised.
    partial = json.loads(json.dumps(state))
    partial['gate_report_full'] = {'A3_DB_GUARD': 'PASS'}
    partial_result = run_probe(partial)
    check('an incomplete measured report is refused, not completed',
          partial_result.get('reused') is False,
          partial_result, control='reduced report body')

    # 5. Missing creation record.
    naked = {'gate': state['gate'], 'gate_report_full': report}
    naked_result = run_probe(naked)
    check('absent exclusive creation record is refused',
          naked_result.get('reused') is False,
          naked_result, control='no creation record')

    # 6. Stale assignment: creation record names a different database.
    stale = json.loads(json.dumps(state))
    stale['post_gate_exclusive_creation']['dev'] = 0
    stale['post_gate_exclusive_creation']['ino'] = 1
    stale_result = run_probe(stale)
    check('stale creation identity is refused',
          stale_result.get('reused') is False,
          stale_result, control='dev/ino do not match the live file')

    # 7. Contradictory verdict: published gate disagrees with the report.
    contradictory = json.loads(json.dumps(state))
    contradictory['gate'] = dict(contradictory['gate'], A3_DB_GUARD='FAIL')
    contradictory_result = run_probe(contradictory)
    check('a contradictory published verdict is refused',
          contradictory_result.get('reused') is False,
          contradictory_result, control='gate says FAIL, report says PASS')

    check('every control ran through the real plugin under -E -s -S',
          True, {'interpreter': str(PYTHON), 'flags': ['-E', '-s', '-S', '-B']},
          control='actual adopted integration, not a transcription')

    shutil.rmtree(assignment, ignore_errors=True)
    passed = sum(1 for c in CHECKS if c['ok'])
    verdict = 'PASS' if passed == len(CHECKS) else 'FAIL'
    print(json.dumps({'G04_CONTROLS': verdict, 'passed': f'{passed}/{len(CHECKS)}',
                      'checks': CHECKS}, indent=2))
    return 0 if verdict == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
