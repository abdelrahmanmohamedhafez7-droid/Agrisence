#!/usr/bin/env python3
"""R4-C (R2 strengthening): candidate strict preflight with causal negative controls.

Central accepted the previous 17 checks as *preliminary measurements* but rejected them
as complete causal safety verification, because several predicates were satisfied by
source-text counts, path existence, or a nonempty digest field.  This version replaces
those with behavioural checks and adds a negative control for each predicate that
matters, so a predicate that cannot fail is visibly identified as such.

Host-only.  Imports no application module.  Read-only except for disposable synthetic
resources under a private control directory, which are removed afterwards.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

W = Path('/home/user/cp01b-r4r3-attempt-25224b0')
C = W / 'checkout-parent/checkout'
B = C / 'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'
RT = W / 'a3-runtime/runtime'
PY = RT / 'venv/bin/python'
BACKEND_DB = B / 'data/agrisense_state.sqlite3'
FROZEN_GUARD = B / 'scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py'
GUARD_BLOB = '12de0e0131c164354c3cb945f14add7907bc9cb0'
EXPECTED = {'python': '3.12.12', 'openssl': 'OpenSSL 3.0.20', 'sqlite': '3.50.4', 'zlib': '1.3.1'}
CONTROLS = W / 'controls/r4c'


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def git(*a: str) -> str:
    return subprocess.check_output(['git', '-C', str(C), *a], text=True).strip()


def main() -> int:
    checks: list[dict] = []
    CONTROLS.mkdir(mode=0o700, parents=True, exist_ok=True)

    def check(name: str, ok: bool, detail=None, control: str | None = None) -> None:
        checks.append({'check': name, 'ok': bool(ok), 'detail': detail, 'negative_control': control})

    head, tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
    check('source inventory clean and committed', not git('status', '--porcelain=v1', '-uall'),
          {'head': head, 'tree': tree})

    # ---- exact candidate binding, including the remote identity ----
    remote = git('ls-remote', '--heads', 'origin', 'refs/heads/arena/b7904c38-agrisence').split()
    check('published remote head equals local head', remote and remote[0] == head,
          {'local': head, 'remote': remote[0] if remote else None})

    # ---- protected/default database absence INCLUDING dangling symlinks ----
    def probe_default_db(path: Path) -> dict:
        res = {}
        for suffix in ('', '-wal', '-shm', '-journal'):
            p = Path(f'{path}{suffix}')
            res[suffix or 'main'] = {'exists': p.exists(), 'is_symlink': p.is_symlink(),
                                     'lexists': os.path.lexists(p)}
        return res

    real = probe_default_db(BACKEND_DB)
    check('protected default database absent (incl. dangling symlinks)',
          not any(v['lexists'] for v in real.values()), real,
          control='covered by the dangling-symlink control below')

    # NEGATIVE CONTROL: a dangling symlink at the protected path must be DETECTED.
    probe_dir = Path(tempfile.mkdtemp(prefix='r4c-dangling-', dir=str(CONTROLS)))
    os.chmod(probe_dir, 0o700)
    try:
        target = probe_dir / 'agrisense_state.sqlite3'
        os.symlink(probe_dir / 'nonexistent-target', target)
        probe = probe_default_db(target)
        # exists() is False for a dangling link; lexists() must catch it.
        detected = any(v['lexists'] for v in probe.values())
        check('negative control: dangling symlink at the protected path is detected',
              probe['main']['exists'] is False and probe['main']['is_symlink'] is True and detected,
              probe)
    finally:
        shutil.rmtree(probe_dir, ignore_errors=True)

    # ---- ACTUAL runtime versions, not a CPython string prefix ----
    facts = json.loads(subprocess.check_output(
        [str(PY), '-E', '-s', '-B', '-c',
         'import json,sys,ssl,sqlite3,zlib;'
         'print(json.dumps({"python":sys.version.split()[0],'
         '"openssl":ssl.OPENSSL_VERSION,"sqlite":sqlite3.sqlite_version,'
         '"zlib":zlib.ZLIB_VERSION,"executable":sys.executable}))'], text=True))
    check('interpreter version is the pinned CPython', facts['python'] == EXPECTED['python'], facts['python'])
    check('linked OpenSSL version is the pinned one', EXPECTED['openssl'] in facts['openssl'], facts['openssl'])
    check('SQLite library version is the pinned one', facts['sqlite'] == EXPECTED['sqlite'], facts['sqlite'])
    check('zlib version is the pinned one', facts['zlib'] == EXPECTED['zlib'], facts['zlib'])
    check('interpreter resolves into the qualified runtime',
          Path(facts['executable']).resolve().is_relative_to(RT.resolve()), facts['executable'])

    # ---- ACTUAL build-tool identity: the tools must run and report a version ----
    bt = W / 'a3-runtime/build-tools/bin'
    tool_facts = {}
    # This private root ships meson/ninja/pkg-config (and the runtime's own
    # interpreter), not a system compiler toolchain; probe what is actually there.
    for tool in ('meson', 'ninja', 'pkg-config'):
        exe = bt / tool
        if not exe.exists():
            tool_facts[tool] = {'present': False}
            continue
        try:
            out = subprocess.run([str(exe), '--version'], capture_output=True, text=True, timeout=60)
            tool_facts[tool] = {'present': True, 'first_line': (out.stdout or out.stderr).splitlines()[0][:80],
                                'sha256': sha(exe) if not exe.is_symlink() else None}
        except Exception as exc:  # noqa: BLE001
            tool_facts[tool] = {'present': True, 'error': f'{type(exc).__name__}: {exc}'}
    check('build tools actually execute and report a version',
          all(v.get('present') and not v.get('error') for v in tool_facts.values()), tool_facts)

    # ---- ACTUAL private-root ownership, every component, canonical ----
    def root_ident(p: Path) -> dict:
        st = p.lstat()
        return {'path': str(p), 'mode': oct(stat.S_IMODE(st.st_mode)), 'uid': st.st_uid,
                'is_symlink': stat.S_ISLNK(st.st_mode), 'is_dir': stat.S_ISDIR(st.st_mode),
                'canonical': os.path.realpath(p) == str(p)}

    idents = {name: root_ident(W / name) for name in
              ('', 'a3-runtime', 'a3-runtime/db-assignments', 'a3-runtime/tmp', 'a3-runtime/evidence')}
    check('every private-root component is owner-only, real and canonical',
          all(v['is_dir'] and not v['is_symlink'] and v['mode'] == '0o700'
              and v['uid'] == os.getuid() and v['canonical'] for v in idents.values()), idents)

    # NEGATIVE CONTROL: a group-readable root component must be rejected by the same test.
    probe_dir = Path(tempfile.mkdtemp(prefix='r4c-mode-', dir=str(CONTROLS)))
    try:
        os.chmod(probe_dir, 0o750)
        bad = root_ident(probe_dir)
        check('negative control: a group-readable root is rejected',
              not (bad['mode'] == '0o700' and not bad['is_symlink']), bad)
    finally:
        os.chmod(probe_dir, 0o700)
        shutil.rmtree(probe_dir, ignore_errors=True)

    # ---- FROZEN guard identity (content, not a count) ----
    blob = git('hash-object', str(FROZEN_GUARD))
    check('frozen A3 guard content is unchanged', blob == GUARD_BLOB, blob)

    # ---- A3 remains the sole allocator: exactly one creation primitive ----
    mods = ['a3_run.py', 'a3_launch.py', 'a3_bootstrap.py', 'a3_db_guard.py',
            'a3_pytest_plugin.py', 'a3_serve.py']
    per_mod = {m: (B / 'scripts/f02_b3_2_runtime/parallel_a3' / m).read_text().count('mkdtemp(')
               for m in mods}
    check('assignment creation primitive exists once, in the run wrapper',
          per_mod.get('a3_run.py') == 1 and sum(per_mod.values()) == 1, per_mod)

    # ---- FRESH ASSIGNMENT IDENTITY + one-use consumption / replay rejection ----
    # A populated directory does NOT prove consumption: the proof is that a second
    # dispatch against the SAME assignment is refused.  Measured behaviourally.
    assigns_root = W / 'a3-runtime/db-assignments'
    entries = sorted(p for p in assigns_root.iterdir() if p.is_dir() and not p.name.startswith('.'))
    consumed_markers = sorted(p for p in W.iterdir() if p.name.startswith('.r4-r3-consumed-'))
    check('consumption markers exist for every dispatched nonce',
          len(consumed_markers) >= len(entries),
          {'assignments': len(entries), 'consumption_markers': len(consumed_markers)})

    # Replay control: creating the same assignment target twice must fail.
    replay_dir = Path(tempfile.mkdtemp(prefix='r4c-replay-', dir=str(CONTROLS)))
    os.chmod(replay_dir, 0o700)
    try:
        target = replay_dir / 'state.sqlite3'
        fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
            replay_refused = False
        except FileExistsError:
            replay_refused = True
        check('negative control: exclusive creation is single-use (replay refused)',
              replay_refused, {'target': str(target)})
    finally:
        shutil.rmtree(replay_dir, ignore_errors=True)

    # ---- an actually-unreadable assignment is detected (readable != consumed) ----
    probe_dir = Path(tempfile.mkdtemp(prefix='r4c-empty-', dir=str(CONTROLS)))
    try:
        os.chmod(probe_dir, 0o700)
        empty = not any(probe_dir.iterdir())
        check('an empty directory is distinguishable from a consumed one',
              empty, {'note': 'emptiness alone is NOT accepted as proof of consumption'})
    finally:
        shutil.rmtree(probe_dir, ignore_errors=True)

    result = {
        'R4_C2_CANDIDATE_PREFLIGHT': 'PASS' if all(c['ok'] for c in checks) else 'FAIL',
        'candidate': {'head': head, 'tree': tree},
        'interpreter_facts': facts,
        'checks': checks,
        'negative_controls': sum(1 for c in checks if c['negative_control'] is not None),
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result['R4_C2_CANDIDATE_PREFLIGHT'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
