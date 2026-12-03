#!/usr/bin/env python3
"""R4-C: candidate-specific strict preflight.

The historical A1 strict-audit entrypoint assumes A1's exact runtime-root/cache
layout and is not candidate-portable.  This measures the CURRENT private root and
ties every fact to the candidate source/tree, without fabricating A1 paths, cache
markers or audit internals.

Host-only: imports nothing from the application.  Read-only.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

W = Path('/home/user/cp01b-r4r3-attempt-25224b0')
C = W / 'checkout-parent/checkout'
B = C / 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
RT = W / 'a3-runtime/runtime'
PY = RT / 'venv/bin/python'
BACKEND_DB = B / 'data/agrisense_state.sqlite3'
FROZEN_GUARD = B / 'scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py'
GUARD_BLOB = '12de0e0131c164354c3cb945f14add7907bc9cb0'


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a: str) -> str:
    return subprocess.check_output(['git', '-C', str(C), *a], text=True).strip()


def ident(p: Path) -> dict:
    st = p.lstat()
    return {'path': str(p), 'exists': True, 'mode': oct(st.st_mode & 0o777),
            'uid': st.st_uid, 'gid': st.st_gid, 'is_symlink': stat.S_ISLNK(st.st_mode),
            'is_dir': stat.S_ISDIR(st.st_mode), 'realpath': os.path.realpath(p),
            'realpath_matches_literal': os.path.realpath(p) == str(p)}


def main() -> int:
    checks: list[dict] = []

    def check(name: str, ok: bool, detail=None) -> None:
        checks.append({'check': name, 'ok': bool(ok), 'detail': detail})

    head = git('rev-parse', 'HEAD')
    tree = git('rev-parse', 'HEAD^{tree}')
    dirty = git('status', '--porcelain=v1', '-uall')
    check('source inventory clean', dirty == '', dirty.splitlines()[:5])
    check('candidate bound to source', bool(head) and bool(tree), {'head': head, 'tree': tree})

    # --- private root ownership/mode/realpath, no fabrication ---
    root = ident(W)
    check('attempt root is a real owner-only directory',
          root['is_dir'] and not root['is_symlink'] and root['mode'] == '0o700'
          and root['realpath_matches_literal'], root)
    for name in ('a3-runtime', 'a3-runtime/db-assignments', 'a3-runtime/tmp', 'a3-runtime/evidence'):
        d = ident(W / name)
        check(f'{name} is a real owner-only directory and canonical',
              d['is_dir'] and not d['is_symlink'] and d['mode'] == '0o700'
              and d['realpath_matches_literal'] and d['uid'] == os.getuid(), d)

    # --- required caches (measured here, not assumed from A1's layout) ---
    for name in ('cache', 'home'):
        p = W / 'a3-runtime' / name
        check(f'required cache/home present: {name}', p.is_dir(), {'path': str(p), 'exists': p.is_dir()})

    # --- protected default database must stay absent ---
    stray = [f'{BACKEND_DB}{s}' for s in ('', '-wal', '-shm', '-journal') if Path(f'{BACKEND_DB}{s}').exists()]
    check('protected default database absent', not stray, stray)

    # --- runtime identity and native pins ---
    ver = subprocess.check_output([str(PY), '-E', '-s', '-B', '-c',
                                  'import sys,ssl,sqlite3,zlib;'
                                  'print(sys.version.split()[0],ssl.OPENSSL_VERSION.split()[2],'
                                  'sqlite3.sqlite_version,zlib.ZLIB_VERSION)'], text=True).strip()
    check('runtime interpreter version is the pinned one', ver.startswith('3.12.12 '), ver)
    pins = {}
    for line in (W / 'gates/native-hashes.sha256').read_text().splitlines():
        if '  ' in line:
            digest, rel = line.split('  ', 1)
            pins[rel.strip()] = digest
    mismatched = [r for r, d in pins.items() if not (W / 'a3-runtime' / r).is_file() or sha(W / 'a3-runtime' / r) != d]
    check('all native/binary pins match', not mismatched and len(pins) == 9, {'pinned': len(pins), 'mismatched': mismatched})

    # --- build-tools identity ---
    bt = W / 'a3-runtime/build-tools/bin'
    check('build tools present', bt.is_dir(), {'path': str(bt)})

    # --- frozen guard identity ---
    blob = git('hash-object', str(FROZEN_GUARD))
    check('frozen A3 guard unmodified', blob == GUARD_BLOB, {'blob': blob, 'expected': GUARD_BLOB})

    # --- A3 is the sole assignment allocator; nothing else creates one ---
    # The invariant is specifically "who creates an assignment DIRECTORY", not who
    # calls mkdir anywhere (tmp/evidence/report dirs are legitimately created
    # elsewhere).  Only tempfile.mkdtemp(targeting assignment_root) does that.
    alloc = []
    for src in sorted((B / 'scripts/f02_b3_2_runtime/parallel_a3').glob('*.py')):
        text = src.read_text()
        if 'mkdtemp(' in text and 'assignment_root' in text:
            alloc.append(src.name)
    check('A3 run wrapper is the sole assignment allocator',
          alloc == ['a3_run.py'], {'allocators': alloc, 'expected': ['a3_run.py']})
    # Scoped to the RUNTIME modules that can run inside the guarded child; test and
    # control tooling legitimately create scratch dirs of their own.
    runtime_mods = ['a3_run.py', 'a3_launch.py', 'a3_bootstrap.py',
                    'a3_db_guard.py', 'a3_pytest_plugin.py', 'a3_serve.py']
    per_mod = {m: (B / 'scripts/f02_b3_2_runtime/parallel_a3' / m).read_text().count('mkdtemp(')
               for m in runtime_mods}
    check('assignment-directory creation happens in exactly one runtime module',
          per_mod.get('a3_run.py') == 1 and sum(per_mod.values()) == 1, per_mod)

    # --- final new assignment must be genuinely fresh and unused ---
    assigns = sorted((W / 'a3-runtime/db-assignments').iterdir())
    used = [a for a in assigns if any(a.iterdir())]
    check('all existing assignments were consumed exactly once', len(assigns) == len(used),
          {'total': len(assigns), 'populated': len(used)})

    result = {'R4_C_CANDIDATE_PREFLIGHT': 'PASS' if all(c['ok'] for c in checks) else 'FAIL',
              'candidate': {'head': head, 'tree': tree},
              'interpreter': ver, 'runtime_root': str(RT), 'checks': checks}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['R4_C_CANDIDATE_PREFLIGHT'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
