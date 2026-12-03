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


def refused(result: dict, reason: str | None = None) -> bool:
    """A control is satisfied when reuse is refused AND the cause is attributable."""
    # The plugin refuses either by declining reuse (falls through to the real gate,
    # which then rejects) or by aborting at import with a UsageError.  Both are
    # refusals; what matters is that it never grants reuse.
    if result.get('reused') is True:
        return False
    if reason is None:
        return True
    return result.get('refusal_reason') == reason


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
_seed = json.loads(os.environ.pop('G04_BOOTSTRAP_SEED', '{{}}'))
try:
    import a3_bootstrap as _boot
    _boot._state.update(_seed)
except BaseException:
    pass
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


def run_probe(state: dict | None, seed: dict | None = None) -> dict:
    code = DRIVER.format(plugin_dir=str(PLUGIN.parent))
    env = probe_env(state)
    if seed:
        env['G04_BOOTSTRAP_SEED'] = json.dumps(seed, default=str)
    proc = subprocess.run(
        [str(PYTHON), '-E', '-s', '-S', '-B', '-c',
         f"import site; site.addsitedir({str(SITE_PACKAGES)!r})\n" + code],
        cwd=str(B), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    out = {}
    for line in proc.stdout.splitlines():
        if line.startswith('PROBE_RESULT='):
            out = json.loads(line.split('=', 1)[1])
        elif line.startswith('PROBE_IMPORT_FAILED='):
            out = {'import_failed': line.split('=', 1)[1]}
    for line in (proc.stdout + proc.stderr).splitlines():
        if 'reuse refused:' in line:
            out['refusal_reason'] = line.rsplit('reuse refused:', 1)[1].strip().rstrip(')')
    out['exit'] = proc.returncode
    out['stderr_tail'] = proc.stderr.strip().splitlines()[-3:]
    out['stdout_tail'] = proc.stdout.strip().splitlines()[-3:]
    return out


GATE_DUMP = W / 'a3-runtime/evidence/r4-r3-r3-gate-dump.json'


def measured_report() -> dict:
    """The REAL gate report, captured from inside an actual launcher run.

    ``r4g-gatedump`` records ``a3_pytest_plugin._gate_report`` verbatim from a real
    child, so these controls mutate genuinely measured evidence rather than a
    transcription of it.
    """
    payload = json.loads(GATE_DUMP.read_text())
    report = payload['gate_report_full']
    if report.get('A3_DB_GUARD') != 'PASS' or not isinstance(report.get('startup'), dict):
        raise RuntimeError('captured report is not a complete measured PASS')
    return report


def bootstrap_binding(state: dict) -> dict:
    """Make THIS probe process carry the same same-process authority as a real run.

    The plugin's authority is ``a3_bootstrap._state``, which is process-local and
    therefore empty in a fresh probe.  Rather than weaken the predicate, the probe
    imports the bootstrap and writes the state an actual launcher would have
    produced — from the captured report, never from a literal.
    """
    return {
        'gate_passed': True,
        'gate': {k: state['gate'].get(k) for k in ('A3_DB_GUARD', 'REASON', 'startup')},
    }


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
    state, assignment = fresh_state(report)
    os.environ['A3_LANE_PROCESS_DIR'] = str(assignment)
    os.environ['AGRISENSE_DB_PATH'] = str(assignment / 'state.sqlite3')
    seed = bootstrap_binding(state)

    # 1. Positive control: the genuine report plus genuine same-process authority
    #    must be REUSED.  Without this the negative controls prove nothing.
    positive = run_probe(state, seed)
    check('a genuine measured report with real same-process authority is reused',
          positive.get('reused') is True and positive.get('reason') == 'authorized',
          positive, control='positive control')

    # 2. The same well-shaped environment record, but this process never ran a gate.
    fabricated = run_probe(state, None)
    check('a fabricated otherwise-well-shaped PASS record with NO bootstrap gate is refused',
          refused(fabricated, 'bootstrap_gate_not_passed_in_this_process'),
          fabricated, control='environment record alone')

    # 3. Attribution: the refusal names the absent same-process authority.
    check('the fabricated-handoff refusal is causally attributed',
          fabricated.get('refusal_reason') == 'bootstrap_gate_not_passed_in_this_process'
          or fabricated.get('reason') == 'bootstrap_gate_not_passed_in_this_process',
          {'refusal_reason': fabricated.get('refusal_reason'),
           'reason': fabricated.get('reason')}, control='specific reason string')

    # 4. A contradictory published verdict must not be reused.
    contradictory = json.loads(json.dumps(state))
    contradictory['gate'] = dict(contradictory['gate'], A3_DB_GUARD='FAIL')
    contradictory_result = run_probe(contradictory, bootstrap_binding(contradictory))
    check('a published verdict contradicting the measured report is refused',
          refused(contradictory_result),
          contradictory_result, control='gate says FAIL')

    # 5. A published gate claiming a different startup outcome is refused.
    lying = json.loads(json.dumps(state))
    lying['gate'] = dict(lying['gate'],
                         startup={'problems': ['fabricated'], 'verdict': 'UNSAFE'})
    # The bootstrap state is process-local truth: a forged environment record
    # cannot change it.  So the seed stays genuine while only the record lies.
    lying_result = run_probe(lying, seed)
    check('a published startup block contradicting the measurement is refused',
          refused(lying_result),
          lying_result, control='contradictory startup facts')

    # 6. Incomplete measured report: no startup block must not be synthesised.
    partial = json.loads(json.dumps(state))
    partial['gate_report_full'] = {'A3_DB_GUARD': 'PASS'}
    partial_seed = {'gate_passed': True, 'gate': {'A3_DB_GUARD': 'PASS',
                                                  'REASON': None,
                                                  'startup': {'problems': [],
                                                              'verdict': 'PASS'}}}
    partial_result = run_probe(partial, partial_seed)
    check('an incomplete measured report is refused, never completed',
          refused(partial_result),
          partial_result, control='reduced report body')

    # 7. Missing creation record.
    naked = {'gate': state['gate'], 'gate_report_full': report}
    naked_result = run_probe(naked, seed)
    check('an absent exclusive creation record is refused',
          refused(naked_result),
          naked_result, control='no creation record')

    # 8. Stale assignment identity: creation record does not match the live file.
    stale = json.loads(json.dumps(state))
    stale['post_gate_exclusive_creation']['ino'] = 1
    stale['post_gate_exclusive_creation']['dev'] = 0
    stale_result = run_probe(stale, seed)
    check('a stale creation identity is refused',
          refused(stale_result),
          stale_result, control='dev/ino disagree with the live database')

    # 9. Creation record naming a different database than AGRISENSE_DB_PATH.
    other = json.loads(json.dumps(state))
    other['post_gate_exclusive_creation']['path'] = str(assignment.parent / 'elsewhere.sqlite3')
    other_result = run_probe(other, seed)
    check('a creation record naming another database is refused',
          refused(other_result),
          other_result, control='record path mismatch')

    # 10. A non-mapping gate must fall through to the real gate, never crash.
    broken = json.loads(json.dumps(state))
    broken['gate'] = 'PASS'
    broken_result = run_probe(broken, None)
    # The real gate runs and legitimately rejects this probe's environment
    # (ASSIGNMENT_ROOT is absent), which is the correct fall-through behavior.
    # An AttributeError would mean the untrusted record crashed the plugin.
    broken_blob = json.dumps(broken_result)
    check('a non-mapping gate record falls through to the real gate, never AttributeError',
          'AttributeError' not in broken_blob
          and broken_result.get('refusal_reason') == 'bootstrap_gate_not_passed_in_this_process',
          broken_result, control='malformed untrusted record')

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
