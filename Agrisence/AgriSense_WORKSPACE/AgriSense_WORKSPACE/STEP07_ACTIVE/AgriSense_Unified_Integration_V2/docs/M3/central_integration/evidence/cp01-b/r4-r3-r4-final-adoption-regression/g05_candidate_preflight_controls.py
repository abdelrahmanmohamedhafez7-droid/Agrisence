#!/usr/bin/env python3
"""G05 causal negative controls for the candidate-specific strict preflight.

Each control takes the genuine PASSING environment and breaks exactly one
predicate, then requires the preflight to FAIL and to name that predicate.  A
control that fails to change the verdict would mean the predicate is not
actually being enforced.

The historical A1 root is never created, spoofed or used; a control that
asserted it would be rejected rather than permitted.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ATTEMPT_ROOT = Path('/home/user/cp01b-r4r3-attempt-25224b0')
RUNTIME = ATTEMPT_ROOT / 'a3-runtime/runtime'
PYTHON = RUNTIME / 'python312/bin/python3.12'
PREFLIGHT = (Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/'
                  'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/'
                  'docs/M3/central_integration/evidence/cp01-b/'
                  'r4-r3-r3-isolation-proof-compatibility/candidate_strict_preflight.py'))
SCRATCH = ATTEMPT_ROOT / 'a3-runtime/tmp/preflight-controls'

CHECKS: list[dict] = []


def check(name: str, ok: bool, detail=None, *, control: str = '') -> None:
    CHECKS.append({'check': name, 'ok': bool(ok), 'detail': detail, 'control': control})


def base_env() -> dict:
    return {
        'PATH': '/usr/bin:/bin',
        'HOME': str(ATTEMPT_ROOT / 'a3-runtime/home'),
        'XDG_CACHE_HOME': str(ATTEMPT_ROOT / 'a3-runtime/cache/xdg'),
        'TORCHINDUCTOR_CACHE_DIR': str(ATTEMPT_ROOT / 'a3-runtime/cache/inductor'),
        'TRITON_CACHE_DIR': str(ATTEMPT_ROOT / 'a3-runtime/cache/triton'),
        'TMPDIR': '/tmp/agrisense-audit-r3',
        'AGRISENCE_BUILD_TOOLS': str(ATTEMPT_ROOT / 'a3-runtime/build-tools'),
        'AGRISENCE_RUNTIME_ROOT': str(RUNTIME),
    }


def run_preflight(env: dict) -> dict:
    # NOTE: deliberately NOT -E.  The preflight must be able to READ its own
    # configuration variables (AGRISENCE_RUNTIME_ROOT, HOME, TMPDIR, ...).  What
    # must be suppressed is ambient import machinery, which -s -S already covers;
    # passing -E here would strip every configuration variable and make all
    # controls vacuously "fail" with 'required' rather than testing a predicate.
    proc = subprocess.run([str(PYTHON), '-s', '-S', str(PREFLIGHT)],
                          env=env, text=True, cwd='/tmp',
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    issues = [line.split('=', 1)[1] for line in proc.stdout.splitlines()
              if line.startswith('CANDIDATE_PREFLIGHT_ISSUE=')]
    verdict = None
    for line in proc.stdout.splitlines():
        if line.startswith('CANDIDATE_STRICT_PREFLIGHT='):
            verdict = line.split('=', 1)[1]
    return {'exit': proc.returncode, 'verdict': verdict, 'issues': issues}


def control(name: str, mutate, expect: str) -> None:
    env = base_env()
    mutate(env)
    result = run_preflight(env)
    matched = [i for i in result['issues'] if expect in i]
    check(name, result['verdict'] == 'FAIL' and bool(matched),
          {**result, 'expected_issue': expect}, control='single broken predicate')


def main() -> int:
    if not PYTHON.exists():
        print(json.dumps({'G05_CONTROLS': 'BLOCKED', 'reason': 'runtime absent'}))
        return 1

    # 0. Genuine positive: the untouched environment must PASS, otherwise the
    #    negative controls prove nothing at all.
    positive = run_preflight(base_env())
    check('the genuine candidate environment passes every preserved predicate',
          positive['verdict'] == 'PASS',
          positive, control='positive control')

    # 1. Runtime root rebound to the historical A1 path: must be rejected, never
    #    accepted as an equivalent.  The directory is NOT created.
    control('rebinding the runtime root to the historical A1 path is rejected',
            lambda e: e.update(AGRISENCE_RUNTIME_ROOT='/home/user/.cache/agrisense-b32'),
            'runtime root unavailable')
    check('the historical A1 root was not created or spoofed by these controls',
          not Path('/home/user/.cache/agrisense-b32').exists(),
          {'exists': Path('/home/user/.cache/agrisense-b32').exists()},
          control='no fabrication')

    # 2. Missing runtime root variable.
    control('an absent runtime root is rejected',
            lambda e: e.pop('AGRISENCE_RUNTIME_ROOT', None), 'AGRISENCE_RUNTIME_ROOT is required')

    # 3. HOME outside the candidate root.
    control('HOME outside the candidate root is rejected',
            lambda e: e.update(HOME='/tmp'), 'outside the candidate runtime root')

    # 4. XDG cache outside the candidate root.
    control('XDG_CACHE_HOME outside the candidate root is rejected',
            lambda e: e.update(XDG_CACHE_HOME='/tmp'), 'XDG_CACHE_HOME is outside')

    # 5. Missing Triton cache must not be silently dropped.
    control('an absent TRITON_CACHE_DIR is rejected, not dropped',
            lambda e: e.pop('TRITON_CACHE_DIR', None), 'TRITON_CACHE_DIR is required')

    # 6. Missing TorchInductor cache.
    control('an absent TORCHINDUCTOR_CACHE_DIR is rejected',
            lambda e: e.pop('TORCHINDUCTOR_CACHE_DIR', None), 'TORCHINDUCTOR_CACHE_DIR is required')

    # 7. World-readable cache directory.
    SCRATCH.mkdir(parents=True, exist_ok=True)
    shared = SCRATCH / 'shared-cache'
    shared.mkdir(mode=0o755, exist_ok=True)
    os.chmod(shared, 0o755)
    control('a non-private cache directory is rejected',
            lambda e: e.update(XDG_CACHE_HOME=str(shared)), 'is not private')

    # 8. Parent process setting the database variable.
    control('a parent-set AGRISENSE_DB_PATH is rejected',
            lambda e: e.update(AGRISENSE_DB_PATH='/tmp/nope.sqlite3'),
            'parent process must not set')

    # 9. Symlinked cache directory.
    link = SCRATCH / 'link-cache'
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(ATTEMPT_ROOT / 'a3-runtime/cache/xdg')
    control('a symlinked cache directory is rejected',
            lambda e: e.update(XDG_CACHE_HOME=str(link)), 'must be absolute and not a symlink')

    # 10. Build tools without the measured binaries.
    empty_tools = SCRATCH / 'empty-tools'
    shutil.rmtree(empty_tools, ignore_errors=True)
    empty_tools.mkdir(mode=0o700, parents=True)
    control('build tools without the required binaries are rejected',
            lambda e: e.update(AGRISENCE_BUILD_TOOLS=str(empty_tools)),
            'is absent from AGRISENCE_BUILD_TOOLS')

    # 11. TMPDIR with pre-existing content must not be accepted as fresh scratch.
    dirty = Path('/tmp/agrisense-audit-dirty')
    shutil.rmtree(dirty, ignore_errors=True)
    dirty.mkdir(mode=0o700)
    (dirty / 'leftover.txt').write_text('stale')
    control('a non-empty dedicated audit scratch root is rejected',
            lambda e: e.update(TMPDIR=str(dirty)), 'is not empty before execution')

    # 12. A default database sidecar must be detected.  Created only for the
    #     duration of this control and removed immediately afterwards.
    data = (ATTEMPT_ROOT / 'checkout-parent/checkout/Agrisence/AgriSense_WORKSPACE/'
            'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/data')
    sidecar = data / 'agrisense_state.sqlite3-wal'
    assert not sidecar.exists(), 'refusing to run: a real sidecar already exists'
    sidecar.write_bytes(b'')
    try:
        control('a default-database sidecar is detected',
                lambda e: e, 'owner/default database or sidecar exists')
    finally:
        sidecar.unlink()

    shutil.rmtree(SCRATCH, ignore_errors=True)

    passed = sum(1 for c in CHECKS if c['ok'])
    verdict = 'PASS' if passed == len(CHECKS) else 'FAIL'
    print(json.dumps({'G05_CONTROLS': verdict, 'passed': f'{passed}/{len(CHECKS)}',
                      'checks': CHECKS}, indent=2))
    return 0 if verdict == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
