"""P4A HF01, read-only repair of an acceptance *tool* filename typo.

The original P4A files stay untouched and their SHA-256 checks remain in force.
Load the SHA-pinned original verifier with exactly one filename literal corrected
in memory, then run all its original baseline, regression, safety, and output
checks with a NEW HF01 evidence location. No AgriSense source modifications.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORIGINAL_DIR_NAME = 'P4A_SIMULATION_SOFTWARE_LOOP'
HF01_DIR_NAME = 'P4A_HF01_TEST_FILENAME_FIX'
BAD_NAME = 'P4A_SIMULATION_SOFTWARE_LOOP_TESTS.py'
GOOD_NAME = 'P4A_SOFTWARE_LOOP_TESTS.py'
ORIGINAL_VERIFIER_SHA256 = '5bca1573bb3f6d780cb20a855298705b7dad78385f14d977f6472150eed1024d'
ORIGINAL_TEST_SHA256 = '25d6557f8acc839169584e7f7f75d66f7cfa00cf8db604c6f9fa1d78075589b5'
SELF_FILES = {'P4A_HF01_RUNNER.py','RUN_P4A_HF01_WINDOWS.ps1','README_START_HERE_AR.md', 'P4A_HF01_SCOPE.md'}


def sha(path:Path)->str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def kit_manifest_check():
    manifest = HERE / 'KIT_SHA256SUMS.txt'
    expected = {}
    for line in manifest.read_text(encoding='utf-8').splitlines():
        if not line.strip(): continue
        match = re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9_.-]+)',line.strip())
        if not match or match.group(2) in expected:
            raise RuntimeError('BLOCKED: invalid HF01 manifest')
        expected[match.group(2)] = match.group(1)
    if set(expected) != SELF_FILES:
        raise RuntimeError('BLOCKED: unexpected HF01 kit members')
    for name,digest in expected.items():
        item=HERE/name
        if item.is_symlink() or not item.is_file() or sha(item)!=digest:
            raise RuntimeError('BLOCKED: HF01 kit SHA failure: '+name)


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument('--original-kit', type=Path, required=True)
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--p3-evidence', type=Path, required=True)
    ap.add_argument('--original-evidence', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args=ap.parse_args()
    print('[HF01 1/4] Checking HF01 and original P4A kit integrity',flush=True)
    kit_manifest_check()
    if HERE.name!=HF01_DIR_NAME:
        raise RuntimeError('BLOCKED: unexpected HF01 directory')
    kit=args.original_kit.resolve(strict=True)
    if kit.name!=ORIGINAL_DIR_NAME or kit.parent!=HERE.parent:
        raise RuntimeError('BLOCKED: wrong original P4A kit folder')
    original_verifier=kit/'P4A_SOFTWARE_LOOP_VERIFY.py'
    original_test=kit/GOOD_NAME
    if sha(original_verifier)!=ORIGINAL_VERIFIER_SHA256 or sha(original_test)!=ORIGINAL_TEST_SHA256:
        raise RuntimeError('BLOCKED: original P4A files do not match SHA-pinned release')
    print('[HF01 2/4] Confirming the original failure is ONLY the test filename typo',flush=True)
    prior=json.loads(args.original_evidence.read_text(encoding='utf-8-sig'))
    full=prior.get('full_regression') or {}
    matrix=prior.get('p4a_software_tests') or {}
    if not(prior.get('gate')=='GATE04_IMPLEMENTATION'
       and prior.get('slice')=='P4A_EXISTING_SOFTWARE_SIMULATION_LOOP_ACCEPTANCE'
       and prior.get('status')=='FAIL'
       and prior.get('prior_p3_accepted') is True
       and prior.get('source_files_pinned')==292
       and prior.get('source_unchanged') is True
       and prior.get('project_database_unchanged') is True
       and full.get('exit_code')==0 and full.get('passed',0)>=897
       and matrix.get('exit_code') != 0
       and 'file or directory not found:' in (matrix.get('output_tail') or '')
       and BAD_NAME in (matrix.get('output_tail') or '')):
        raise RuntimeError('BLOCKED: P4A failed evidence is not the expected single filename error')
    root=args.project.resolve(strict=True)
    if root.name != 'AgriSense_Unified_Integration_V2' or root.parent.name != 'STEP07_ACTIVE':
        raise RuntimeError('BLOCKED: unexpected project path')
    if str(root) != prior.get('project_root'):
        raise RuntimeError('BLOCKED: project does not match prior P4A run')
    output=args.output.absolute()
    if output.parent!=HERE or output.exists():
        raise RuntimeError('BLOCKED: HF01 output must be new and inside HF01 directory')
    if not args.p3_evidence.is_file():
        raise RuntimeError('BLOCKED: accepted P3 evidence missing')
    source=original_verifier.read_text(encoding='utf-8')
    marker="str(HERE/'"+BAD_NAME+"')"
    replacement="str(HERE/'"+GOOD_NAME+"')"
    if source.count(marker)!=1 or not original_test.is_file():
        raise RuntimeError('BLOCKED: unexpected verifier source or missing test')
    patched=source.replace(marker,replacement)
    compile(patched, str(original_verifier), 'exec')
    print('[HF01 3/4] Re-running P4A acceptance with one IN-MEMORY filename correction',flush=True)
    print('ORIGINAL P4A FILES: untouched; original FAILED evidence: preserved',flush=True)
    old_argv=sys.argv
    sys.argv=[str(original_verifier),'--project',str(root),
              '--p3-evidence',str(args.p3_evidence.resolve()),'--output',str(output)]
    code=1
    try:
        namespace={'__name__':'__main__','__file__':str(original_verifier)}
        try:
            exec(compile(patched,str(original_verifier),'exec'),namespace)
        except SystemExit as end:
            code=end.code if isinstance(end.code,int) else (0 if end.code is None else 1)
    finally:
        sys.argv=old_argv
        if sha(original_verifier)!=ORIGINAL_VERIFIER_SHA256 or sha(original_test)!=ORIGINAL_TEST_SHA256:
            raise RuntimeError('BLOCKED: original P4A verifier or tests changed during run')
    print('[HF01 4/4] Verifying freshly generated HF01 evidence',flush=True)
    if not output.is_file():
        raise RuntimeError('FAIL: corrected run did not create evidence')
    result=json.loads(output.read_text(encoding='utf-8'))
    full=result.get('full_regression') or {}
    matrix=result.get('p4a_software_tests') or {}
    good=(code==0 and result.get('status')=='PASS'
          and result.get('source_unchanged') is True
          and result.get('project_database_unchanged') is True
          and full.get('exit_code')==0 and full.get('passed',0)>=897
          and matrix.get('exit_code')==0 and matrix.get('passed')==26
          and matrix.get('skipped')==0)
    print('GATE04 P4A HF01 READ-ONLY ACCEPTANCE: '+('PASS' if good else 'FAIL'),flush=True)
    print('HF01 EVIDENCE: '+str(output),flush=True)
    print('ORIGINAL P4A FAILURE EVIDENCE: PRESERVED',flush=True)
    return 0 if good else 1

if __name__=='__main__':
    raise SystemExit(run())
