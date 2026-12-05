"""Mutation controls for the FINAL checkpoint's new predicates.

Each mutant disables exactly one predicate; the named control MUST fail. A collection error
is NOT counted as a kill -- the run must reach the assertion.
"""
import pathlib, subprocess

V = pathlib.Path('/home/user/V')
PY_BIN = '/home/user/pr311/bin/python'

MUTANTS = [
    ('F01-lifetime-lock', 'iot/f03_schema.py',
     "    lock = stack.enter_context(ownership_lock(root))",
     "    lock = None",
     'test_FINAL_F01_owned_handle_holds_the_lease_for_the_whole_span'),
    ('F01-total-fingerprint', 'iot/f03_schema.py',
     "        for blob in sorted(encoded):\n            _put('R', blob)",
     "        for blob in sorted(encoded)[:0]:\n            _put('R', blob)",
     'test_FINAL_F01_same_count_content_mutation_is_refused'),
    ('F01-corrupt-record', 'iot/f03_schema.py',
     "        raise OwnershipRecordError(\n            f'the ownership record is unreadable ({exc.__class__.__name__}); a corrupt '\n            'record is not an empty record and cannot serve as a baseline') from None",
     "        return {}",
     'test_FINAL_F01_corrupt_or_interrupted_record_is_not_a_clean_baseline'),
    ('F02-bind-once', 'iot/f03_connected.py',
     "            if existing != proposed:",
     "            if False:",
     'test_FINAL_F02_same_content_rebind_under_replacement_authority_is_refused'),
    ('F03A-consume-prepared', 'iot/f03_domain.py',
     "        result = self._prepared_result(command, now_utc)\n        if result is None:",
     "        result = None\n        if result is None:",
     'test_FINAL_F03A_wire_runtime_equals_operation_authority_exactly'),
    ('F03B-stop-target', 'iot/f03_domain.py',
     "        if link is None or not link.resolved or not link.operation_id:",
     "        if False:",
     'test_FINAL_F03B_unresolved_foreign_or_stale_target_is_refused'),
    ('F03C-cancel-state-guard', 'iot/f03_domain.py',
     "        if status not in ('command_created', 'command_acknowledged'):",
     "        if False:",
     'test_FINAL_F03C_possibly_started_operation_is_not_auto_disposed'),
]

killed = 0
for name, rel, old, new, control in MUTANTS:
    target = V / rel
    original = target.read_text()
    if old not in original:
        print(f'{name}: MUTATION ANCHOR NOT FOUND -- not counted')
        continue
    try:
        target.write_text(original.replace(old, new, 1))
        proc = subprocess.run([PY_BIN, '-m', 'pytest',
                               f'tests/test_f03_cp03_connected.py::{control}',
                               '-q', '--no-header', '-p', 'no:cacheprovider'],
                              cwd=str(V), capture_output=True, text=True)
        out = proc.stdout + proc.stderr
        collected_error = 'ERROR' in out and 'error' in out.lower() and 'collected' not in out
        died = proc.returncode != 0 and not collected_error
        killed += 1 if died else 0
        state = 'KILLED' if died else ('COLLECTION-ERROR-NOT-COUNTED' if collected_error else 'SURVIVED')
        print(f'{name}: {state} ({control})')
    finally:
        target.write_text(original)
print(f'\n{killed}/{len(MUTANTS)} mutants killed')
