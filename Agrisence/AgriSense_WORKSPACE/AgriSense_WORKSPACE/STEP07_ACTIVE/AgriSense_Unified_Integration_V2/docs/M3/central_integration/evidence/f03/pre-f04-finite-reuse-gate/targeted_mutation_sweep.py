"""Mutation controls for the E01/E02/E03 discriminators.

Each mutation disables exactly one guard; the named control MUST fail. A mutation that
leaves the suite green means the guard is not what the control measures.
"""
import pathlib, shutil, subprocess, sys, tempfile

V = pathlib.Path('/home/user/V')
PY_BIN = '/home/user/pr311/bin/python'

MUTANTS = [
    ('E01-fingerprint', 'iot/f03_schema.py',
     "if recorded_fp is not None and recorded_fp != fingerprint:",
     "if False:",
     'test_E01_same_inode_rewrite_is_detected_by_the_ownership_fingerprint'),
    ('E01-own-dir', 'iot/f03_schema.py',
     "def _check_owned_directory(root) -> Path:",
     "def _check_owned_directory(root) -> Path:\n    return Path(root)",
     'test_E01_unowned_directory_is_refused_before_the_ledger_is_opened'),
    ('E02-snapshot', 'iot/f03_outbox.py',
     "    issued_session, issued_credential, issued_device, issued_node, issued_revision = snapshot_row",
     "    return None\n    issued_session, issued_credential, issued_device, issued_node, issued_revision = snapshot_row",
     'test_E02_replacement_authority_cannot_inherit_an_issued_command'),
    ('E03-runtime', 'iot/f03_domain.py',
     "            if float(derived) != float(commanded_runtime):",
     "            if False:",
     'test_D03_mismatched_parameters_refuse_before_effect'),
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
        proc = subprocess.run([PY_BIN, '-m', 'pytest', f'tests/test_f03_cp03_connected.py::{control}',
                               '-q', '--no-header', '-p', 'no:cacheprovider'],
                              cwd=str(V), capture_output=True, text=True)
        died = proc.returncode != 0
        killed += 1 if died else 0
        print(f'{name}: {"KILLED" if died else "SURVIVED"} ({control})')
    finally:
        target.write_text(original)
print(f'\n{killed}/{len(MUTANTS)} mutants killed')
