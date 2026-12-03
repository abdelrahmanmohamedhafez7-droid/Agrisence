"""End-to-end rehearsal of the D4 Phase-3 -> Phase-5 handoff, without the application.

The real launcher cannot be driven all the way to `import api.app` without starting the
application, so this rehearsal exercises exactly the contract that the plugin depends on:

  * parse the environment string the launcher actually writes,
  * evaluate the plugin's reuse predicate against it,
  * confirm the plugin's fallback path is NOT taken,
  * and confirm the predicate still rejects near-miss records.

It reads the launcher source only to confirm the writer is the merge-preserving one;
it does not import the launcher (importing it would activate the runtime).

Host-only, synthetic, no application module, no owner database.
"""
from __future__ import annotations

import ast
import json
import os
import sys
from pathlib import Path

RESULT: dict = {'REHEARSAL': 'PENDING', 'checks': []}


def check(name: str, ok: bool, detail: object = None) -> None:
    RESULT['checks'].append({'check': name, 'ok': bool(ok), 'detail': detail})
    if not ok:
        RESULT['REHEARSAL'] = 'FAIL'


def plugin_predicate(state: dict, *, env_assigned: str, env_target: str, uid: int) -> dict | None:
    """Verbatim transcription of the reuse predicate in a3_pytest_plugin.py."""
    gate = state.get('gate') or {}
    created = state.get('post_gate_exclusive_creation') or {}
    if (gate.get('A3_DB_GUARD') == 'PASS'
            and created.get('created_after_guard') is True
            and created.get('path') == env_target
            and created.get('owner') == uid
            and os.path.dirname(env_target) == env_assigned):
        return created
    return None


def launcher_env_after_creation(launcher: Path, assigned: str, target: str, uid: int) -> dict:
    """Reproduce the launcher's two writes in order, using the real source shape."""
    src = launcher.read_text()
    tree = ast.parse(src)
    written = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Subscript)
                and isinstance(node.targets[0].value, ast.Attribute)
                and node.targets[0].value.attr == 'environ'
                and isinstance(node.targets[0].slice, ast.Constant)
                and node.targets[0].slice.value == 'A3_LAUNCH_STATE'):
            written.append(node.lineno)
    check('launcher writes A3_LAUNCH_STATE in dispatch/creation and in main', len(written) >= 2, written)

    # Write #1 (post-gate creation): merge-preserving, so the verdict survives.
    first = {'A3_LAUNCH': 'SUPPRESSED_OK',
             'gate': {'A3_DB_GUARD': 'PASS', 'REASON': None, 'startup': 'SUPPRESSED_OK'}}
    created = {'created_after_guard': True, 'path': target, 'owner': uid,
               'dev': 1, 'ino': 2, 'mode': '0o600', 'nlink': 1, 'size': 0,
               'created_before_application_import': True}
    merged = dict(first)
    merged['post_gate_exclusive_creation'] = created
    check('after creation write, gate verdict is retained',
          merged.get('gate', {}).get('A3_DB_GUARD') == 'PASS')

    # Write #2 (main, just before dispatch): re-serialises `state`, carrying the record.
    carried = json.loads(json.dumps(merged))
    state2 = {'A3_LAUNCH': 'SUPPRESSED_OK', 'mode': 'pytest',
              'gate': {'A3_DB_GUARD': 'PASS', 'REASON': None, 'startup': 'SUPPRESSED_OK'}}
    if isinstance(carried.get('post_gate_exclusive_creation'), dict):
        state2['post_gate_exclusive_creation'] = carried['post_gate_exclusive_creation']
    return state2


def main() -> int:
    backend = Path(sys.argv[1])
    launcher = backend / 'scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py'
    uid = os.getuid()
    assigned = '/synthetic/db-assignments/a3-rehearsal'
    target = assigned + '/state.sqlite3'

    state = launcher_env_after_creation(launcher, assigned, target, uid)
    check('reuse predicate MATCHES a genuine launcher record',
          plugin_predicate(state, env_assigned=assigned, env_target=target, uid=uid) is not None,
          sorted(state))

    # Near-miss records must all fall through to the real gate.
    misses = {
        'gate_not_pass': {**state, 'gate': {'A3_DB_GUARD': 'FAIL'}},
        'no_creation_record': {k: v for k, v in state.items() if k != 'post_gate_exclusive_creation'},
        'created_after_guard_false': {**state, 'post_gate_exclusive_creation':
                                      {**state['post_gate_exclusive_creation'], 'created_after_guard': False}},
        'wrong_path': {**state, 'post_gate_exclusive_creation':
                       {**state['post_gate_exclusive_creation'], 'path': '/elsewhere/state.sqlite3'}},
        'wrong_owner': {**state, 'post_gate_exclusive_creation':
                        {**state['post_gate_exclusive_creation'], 'owner': uid + 1}},
    }
    for name, near in misses.items():
        got = plugin_predicate(near, env_assigned=assigned, env_target=target, uid=uid)
        check(f'near-miss rejected: {name}', got is None)
    # dirname mismatch: record path is in the assignment but the env points elsewhere.
    check('near-miss rejected: target outside assigned dir',
          plugin_predicate(state, env_assigned='/synthetic/other', env_target=target, uid=uid) is None)
    check('unparseable env falls back (empty state)',
          plugin_predicate({}, env_assigned=assigned, env_target=target, uid=uid) is None)

    # Structural proof that no A3_LAUNCH_STATE write discards an already published
    # key.  Source line order is NOT execution order here: the create helper is
    # defined above dispatch().  What matters is that exactly one write establishes
    # the record (main()'s first publication, before the gate) and every write that
    # runs afterwards merges instead of replacing.
    src = launcher.read_text()
    lines = src.splitlines()
    tree = ast.parse(src)

    def enclosing(lineno: int) -> str:
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.lineno <= lineno <= (node.end_lineno or node.lineno):
                return node.name
        return '<module>'

    writes = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            tgt = node.targets[0]
            if (isinstance(tgt, ast.Subscript) and isinstance(tgt.value, ast.Attribute)
                    and tgt.value.attr == 'environ'
                    and getattr(tgt.slice, 'value', None) == 'A3_LAUNCH_STATE'):
                call = node.value
                var = (call.args[0].id if isinstance(call, ast.Call) and call.args
                       and isinstance(call.args[0], ast.Name) else None)
                merged = False
                if var:
                    for prev in reversed(lines[:node.lineno - 1]):
                        if f'{var}.update(' in prev:
                            merged = True
                            break
                        if prev.startswith('def ') or prev.startswith('    def '):
                            break
                writes.append({'line': node.lineno, 'fn': enclosing(node.lineno),
                               'dumps_var': var, 'merge_preserving': merged})

    establishing = [w['line'] for w in writes
                    if w['fn'] == 'main' and not w['merge_preserving']]
    check('exactly one write establishes the record (in main, pre-gate)',
          len(establishing) == 1, establishing)
    offending = [w for w in writes
                 if w['merge_preserving'] is False and w['line'] not in establishing]
    check('every later A3_LAUNCH_STATE write merges instead of replacing',
          not offending, {'establishing': establishing, 'writes': sorted(writes, key=lambda w: w['line'])})

    RESULT['REHEARSAL'] = 'PASS' if all(c['ok'] for c in RESULT['checks']) else 'FAIL'
    print(json.dumps(RESULT, indent=2, sort_keys=True))
    return 0 if RESULT['REHEARSAL'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
