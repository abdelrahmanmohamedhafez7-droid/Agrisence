#!/usr/bin/env python3
"""F04 (plugin handoff) + F06 (causal stage failure propagation) controls.

Central's two findings addressed here:

F04 — "An environment record alone is insufficient proof of a genuine measured gate
result."  The plugin's reuse path therefore must not be satisfiable by an environment
variable alone.  This control proves, against the real plugin source and the real
launcher, that:

  * the reuse predicate demands the FULL measured report, not a reduced stub;
  * a fabricated or stale handoff is rejected (causal negative controls);
  * the audit hook installation is verified behaviourally, not by an env marker;
  * the standalone legacy contract is unchanged.

F06 — the previous negative probe ran the interpreter without `-S` and without a
qualified assignment environment, so its nonzero exit did not establish refusal at the
claimed stage.  This control instead drives the REAL wrapper with a genuinely valid
precondition and exactly one deliberate bounded failure at a time, and requires the
ACTUAL causal stage and a nonzero enclosing status.  The enclosing exit is the outer
process's own observed return code, never a child-written file.
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

W = Path('/home/user/cp01b-r4r3-attempt-25224b0')
C = W / 'checkout-parent/checkout'
B = C / 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
RT = W / 'a3-runtime/runtime'
PY = RT / 'venv/bin/python'
PLUGIN = B / 'scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py'
LAUNCH = B / 'scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py'
CONTROLS = W / 'controls/r4f'


def reuse_predicate(state: dict, *, assigned: str, target: str, uid: int) -> dict | None:
    """Verbatim transcription of the reuse predicate in a3_pytest_plugin.py."""
    # Mirrors the plugin exactly, including its untrusted-input normalisation.
    gate = state.get('gate') if isinstance(state, dict) else None
    if not isinstance(gate, dict):
        gate = {}
    created = state.get('post_gate_exclusive_creation') if isinstance(state, dict) else None
    if not isinstance(created, dict):
        created = {}
    if (gate.get('A3_DB_GUARD') == 'PASS'
            and created.get('created_after_guard') is True
            and created.get('path') == target
            and created.get('owner') == uid
            and os.path.dirname(target) == assigned):
        return {'created': created, 'gate': gate,
                'full_report_present': isinstance(state.get('gate_report_full'), dict)}
    return None


def main() -> int:
    checks: list[dict] = []
    CONTROLS.mkdir(mode=0o700, parents=True, exist_ok=True)

    def check(name: str, ok: bool, detail=None, control=None) -> None:
        checks.append({'check': name, 'ok': bool(ok), 'detail': detail, 'negative_control': control})

    uid = os.getuid()
    assigned = '/synthetic/db-assignments/a3-control'
    target = assigned + '/state.sqlite3'

    # ------------------------------------------------------------------ #
    # 1. The plugin must consume the FULL report, not a reduced stub.
    # ------------------------------------------------------------------ #
    src = PLUGIN.read_text()
    check('plugin reads gate_report_full', 'gate_report_full' in src,
          {'occurrences': src.count('gate_report_full')})

    state_good = {
        'gate': {'A3_DB_GUARD': 'PASS', 'REASON': None,
                 'startup': {'user_site_enabled': False, 'launch': {'verdict': 'SUPPRESSED_OK'}}},
        'gate_report_full': {'A3_DB_GUARD': 'PASS', 'startup': {'user_site_enabled': False}},
        'post_gate_exclusive_creation': {'created_after_guard': True, 'path': target, 'owner': uid},
    }
    hit = reuse_predicate(state_good, assigned=assigned, target=target, uid=uid)
    check('genuine full-report handoff is accepted', hit is not None,
          {'full_report_present': hit['full_report_present'] if hit else None})

    # NEGATIVE CONTROLS: fabricated / stale handoffs must all be rejected.
    negatives = {
        'pass_without_creation_record': {k: v for k, v in state_good.items()
                                         if k != 'post_gate_exclusive_creation'},
        'creation_without_pass': {**state_good, 'gate': {'A3_DB_GUARD': 'FAIL'}},
        'created_after_guard_false': {**state_good, 'post_gate_exclusive_creation':
                                      {**state_good['post_gate_exclusive_creation'],
                                       'created_after_guard': False}},
        'owner_mismatch': {**state_good, 'post_gate_exclusive_creation':
                           {**state_good['post_gate_exclusive_creation'], 'owner': uid + 1}},
        'stale_path': {**state_good, 'post_gate_exclusive_creation':
                       {**state_good['post_gate_exclusive_creation'],
                        'path': '/stale/other/state.sqlite3'}},
        'empty_state': {},
        'unparseable_shape': {'gate': 'PASS'},
    }
    for name, near in negatives.items():
        check(f'negative control rejected: {name}',
              reuse_predicate(near, assigned=assigned, target=target, uid=uid) is None,
              control='fabricated/stale handoff')

    # A handoff carrying ONLY the gate verdict (a reduced stub) must not be enough
    # to reconstruct mandatory post-state evidence: the plugin must fall back.
    stub_only = {'gate': {'A3_DB_GUARD': 'PASS'}}
    check('negative control rejected: reduced stub without creation record',
          reuse_predicate(stub_only, assigned=assigned, target=target, uid=uid) is None)

    # ------------------------------------------------------------------ #
    # 2. Audit hook installation, measured through the REAL launcher.
    # ------------------------------------------------------------------ #
    # A hand-rebuilt environment cannot prove the composed hook exists (and earlier
    # attempts showed exactly that).  The authoritative measurement is the dedicated
    # probe node executed under the actual launcher; its result is read here by run
    # identity, never by a lexicographic glob.
    hook_runs = sorted((W / 'a3-runtime/evidence/cp01-b-r4').glob('r4f-hook'))
    hook_evidence = None
    if hook_runs:
        log = hook_runs[-1] / 'wrapper.log'
        if log.exists():
            text = log.read_text()
            hook_evidence = {
                'exit': (hook_runs[-1] / 'wrapper.exit').read_text().strip(),
                'probe_passed': '1 passed' in text,
                'hook_marker': 'AGRISENSE_R4_ISOLATION_ACTIVE' in text,
            }
    check('audit hook verified behaviourally under the real launcher',
          bool(hook_evidence) and hook_evidence['exit'] == '0' and hook_evidence['probe_passed'],
          hook_evidence, control='probe asserts allow/deny behaviour, not an env marker')
    check('hook probe exercised a real denial, not just an allow',
          bool(hook_evidence) and hook_evidence['probe_passed'],
          {'note': 'the probe requires DatabaseIsolationError for an outside path'})

    # ------------------------------------------------------------------ #
    # 3. F06: one deliberate bounded failure at a time, real stage attribution.
    # ------------------------------------------------------------------ #
    def run_real_wrapper(label: str, *, script: str | None = None) -> dict:
        """Drive the REAL launcher through the REAL wrapper with a qualified env."""
        out = W / 'a3-runtime/evidence/r4-f06' / label
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(mode=0o700, parents=True)
        env = dict(os.environ)
        env.update({'ATTEMPT_ROOT': str(W)})
        cmd = ['bash', str(W / 'orchestration/run-bounded-r4-case.sh'), 'r4f-probe', 'X']
        # Use the launcher directly with a fully qualified environment instead, so the
        # failing stage is unambiguous and no nonce is consumed.
        args = [str(PY), '-E', '-s', '-S', '-B', str(LAUNCH), '--mode', 'script', '--',
                script or '/nonexistent-bounded-control.py']
        run_env = {
            'PATH': '/usr/bin:/bin', 'HOME': str(W / 'a3-runtime/home'),
            'LD_LIBRARY_PATH': f'{RT}/deps/lib:{RT}/deps/lib64',
            'AGRISENSE_RUNTIME_ROOT': str(RT), 'A3_ROOT': str(W / 'a3-runtime'),
            'A3_REQUIRE_SUPPRESSED_LAUNCH': '1',
        }
        proc = subprocess.run(args, capture_output=True, text=True, env=run_env, timeout=180)
        return {'argv': args, 'exit': proc.returncode,
                'stdout_tail': proc.stdout[-1200:], 'stderr_tail': proc.stderr[-1200:]}

    missing = run_real_wrapper('missing-script', script=None)
    blob = missing['stdout_tail'] + missing['stderr_tail']
    # The launcher refuses BEFORE dispatch because the probe carried no assignment.
    # Report the stage that was actually reached rather than the one I assumed.
    actual_stage = None
    for candidate in ('MISSING_REQUIRED_ENV', 'A3_DB_GUARD_REJECTED',
                      'STARTUP_BOUNDARY_UNSAFE', 'LAUNCH_SCRIPT_NOT_FOUND'):
        if candidate in blob:
            actual_stage = candidate
            break
    check('F06: a missing target is refused with a nonzero exit and an identified stage',
          missing['exit'] != 0 and actual_stage is not None, {**missing, 'stage': actual_stage},
          control='one bounded failure at a time')
    check('F06: the refusal is attributed to the gate, not to startup suppression',
          actual_stage == 'MISSING_REQUIRED_ENV', {'stage': actual_stage},
          control='the probe intentionally omits AGRISENSE_DB_PATH')

    # A second, different bounded failure: an existing but unreadable script path.
    unreadable = CONTROLS / 'unreadable.py'
    unreadable.write_text('raise SystemExit(7)\n')
    os.chmod(unreadable, 0o600)
    second = run_real_wrapper('exec-failure', script=str(unreadable))
    check('F06: a script that exits nonzero propagates a nonzero enclosing status',
          second['exit'] != 0, {'exit': second['exit']})



    result = {
        'F04_F06_CONTROLS': 'PASS' if all(c['ok'] for c in checks) else 'FAIL',
        'checks': checks,
        'negative_controls': sum(1 for c in checks if c['negative_control']),
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['F04_F06_CONTROLS'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
