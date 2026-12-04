"""Static+dynamic proof that final certification cannot create or import.

1. neutered attestation refuses loudly;
2. every function reachable from the finish path is checked for creating calls.
"""
import ast
import inspect
import os
import sys

sys.path.insert(0, os.path.join(os.environ['A3_BACKEND'],
                                'scripts/f02_b3_2_runtime/parallel_a3'))
import a3_db_guard as guard  # noqa: E402
import a3_run  # noqa: E402

out = {}

# 1) the old creating entry point must fail closed
try:
    guard.attest_application('api.app')
    out['attest_application_refused'] = False
except Exception as exc:  # noqa: BLE001
    out['attest_application_refused'] = True
    out['attest_application_error'] = exc.__class__.__name__
    out['attest_application_message'] = str(exc)[:120]

# 2) which functions does the final certification actually call?
finish_chain = ['descriptor_evidence', 'coherent_structural_read', '_sidecar_state',
                'final_post_state_extra', 'certify_assigned_database',
                '_inspect_assigned_database']
out['finish_chain'] = {}
for name in finish_chain:
    fn = getattr(guard, name, None)
    if fn is None:
        out['finish_chain'][name] = 'ABSENT'
        continue
    src = inspect.getsource(fn)
    tree = ast.parse(src.strip())
    called = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute):
                called.add(f.attr)
            elif isinstance(f, ast.Name):
                called.add(f.id)
    # ``connect`` and ``open`` are only acceptable when their TARGET is provably
    # not the assigned database: a scratch copy, or an O_RDONLY read with no O_CREAT.
    detail = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        attr = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', None)
        if attr not in ('connect', 'open'):
            continue
        arg = ast.get_source_segment(src, node.args[0]) if node.args else ''
        kws = {k.arg: ast.get_source_segment(src, k.value) for k in node.keywords}
        detail.setdefault(attr, []).append({'arg': arg, 'kwargs': kws})
    creating = []
    for call in detail.get('connect', []):
        if 'copy_path' not in call['arg'] and 'scratch' not in call['arg']:
            creating.append(f"connect to {call['arg']!r}")
    for call in detail.get('open', []):
        flags = call['arg']
        if 'O_CREAT' in flags or 'O_RDWR' in flags or 'O_WRONLY' in flags:
            creating.append(f"open with {flags!r}")
    out['finish_chain'][name] = {
        'forbidden_calls': sorted(called & {'import_module', 'unlink', 'remove',
                                            'rename', 'replace', 'truncate',
                                            'mkdir', 'makedirs',
                                            'write_bytes', 'write_text'}),
        'connect_and_open_targets': detail,
        'creating_operations': creating,
        'creates': bool(creating) or bool(called & {'import_module', 'unlink',
                                                    'remove', 'rename', 'replace',
                                                    'truncate', 'mkdir', 'makedirs',
                                                    'write_bytes', 'write_text'})}

# 3) _content_verdict on a handle that was never acquired
class _NoHandle:
    acquired = False
    fd = None
    path = None

out['content_verdict_without_handle'] = str(
    a3_run._content_verdict(_NoHandle(), require_initialized=True).get('reason'))

# 4) application_path_agreement IS the creating boundary; confirm it is only
#    reachable from configure(), not from sessionfinish().
plugin_src = open(os.path.join(os.environ['A3_BACKEND'],
                  'scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py')).read()
tree = ast.parse(plugin_src)
out['plugin'] = {}
for node in ast.walk(tree):
    if isinstance(node, ast.FunctionDef) and node.name in (
            'pytest_configure', 'pytest_sessionfinish'):
        body = ast.get_source_segment(plugin_src, node)
        out['plugin'][node.name] = {
            'calls_attest_application': 'attest_application' in body,
            'calls_path_agreement': 'application_path_agreement' in body,
        }

print(__import__('json').dumps(out, indent=2))
