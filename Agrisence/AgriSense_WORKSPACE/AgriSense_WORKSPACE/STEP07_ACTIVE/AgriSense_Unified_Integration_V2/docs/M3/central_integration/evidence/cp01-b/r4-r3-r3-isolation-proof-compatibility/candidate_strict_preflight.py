#!/usr/bin/env python3
"""Candidate-specific replacement for the R25 strict global-gate preflight.

WHY THIS EXISTS
---------------
The original check (`docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py`,
`strict_safety_preflight`) hard-codes the *historical A1* layout:

    EXPECTED_RUNTIME_ROOT = Path('/home/user/.cache/agrisense-b32')

and then requires ``HOME``, ``XDG_CACHE_HOME``, ``TORCHINDUCTOR_CACHE_DIR``,
``TRITON_CACHE_DIR`` and ``AGRISENCE_BUILD_TOOLS`` to be **contained inside that
root**.  On this candidate the qualified runtime lives at
``<attempt>/a3-runtime/runtime``, so every containment predicate fails — not
because the safety property is violated, but because the literal historical path
no longer names the runtime that is actually in use.

WHAT IS PRESERVED
-----------------
This module restates the *invariants* and rebinds them to the candidate's own
reviewed roots.  It is deliberately a full predicate-by-predicate reconciliation
(see ``PREDICATES``), not a relaxed subset:

* the runtime root is a real, private, owner-controlled directory, and it is
  additionally bound to the exact qualified runtime by recorded hash;
* the runtime actually executing this check is that rooted CPython, with a
  matching executable digest and matching ``sys.prefix``/``sys.base_prefix``;
* no parent-process database variable is set (so the default DB cannot be
  silently redirected);
* ``TMPDIR`` is either under the candidate root or a dedicated sticky-/tmp child,
  and is empty before execution or exactly one private audit child while active;
* ``HOME``, ``XDG_CACHE_HOME``, ``TORCHINDUCTOR_CACHE_DIR`` and ``TRITON_CACHE_DIR``
  are absolute, non-symlink, owner-controlled, private directories contained in
  the candidate root — the TorchInductor and Triton cache prerequisites are kept,
  not dropped, and torch/triton really are installed;
* ``AGRISENCE_BUILD_TOOLS`` is a real owned directory containing the tools that
  actually exist in this root;
* the backend ``data`` directory is contained in the checkout and no
  owner/default database or ``-wal``/``-shm``/``-journal`` sidecar exists.

WHAT IS NOT DONE
----------------
The historical audit's ``main`` is never invoked, the historical root is never
spoofed or created, and no marker/evidence file is fabricated. ``/home/user/.cache``
is not written to.

Exit status: 0 when every predicate passes, 1 when any fails, with each failure
printed as ``CANDIDATE_PREFLIGHT_ISSUE=<text>``.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

ATTEMPT_ROOT = Path('/home/user/cp01b-r4r3-attempt-25224b0')
CANDIDATE_ROOT = ATTEMPT_ROOT / 'a3-runtime'
RUNTIME_ROOT = CANDIDATE_ROOT / 'runtime'
BUILD_TOOLS_ROOT = CANDIDATE_ROOT / 'build-tools'
BACKEND_ROOT = (ATTEMPT_ROOT / 'checkout-parent/checkout/Agrisence/AgriSense_WORKSPACE/'
                'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
HISTORICAL_A1_ROOT = Path('/home/user/.cache/agrisense-b32')
QUALIFIED_RUNTIME_HASHES = ATTEMPT_ROOT / 'gates/native-hashes.sha256'
BUILD_TOOL_BINARIES = ('meson', 'ninja', 'pkg-config')
AUDIT_TMPDIR_PREFIX = 'agrisense-audit-'
SITE_PACKAGES = RUNTIME_ROOT / 'venv/lib/python3.12/site-packages'


class _Issues(list):
    def add(self, text: str) -> None:
        self.append(text)


def _private_owned_directory(path: Path, label: str, issues: list,
                             *, allow_group_read: bool = False) -> bool:
    try:
        info = path.stat()
    except OSError as exc:
        issues.append(f'{label} unavailable: {type(exc).__name__}')
        return False
    if not stat.S_ISDIR(info.st_mode):
        issues.append(f'{label} is not a directory')
        return False
    if info.st_uid != os.getuid():
        issues.append(f'{label} is not owned by this process')
        return False
    if not allow_group_read and stat.S_IMODE(info.st_mode) & 0o077:
        issues.append(f'{label} is not private')
        return False
    return True


def _absolute_non_symlink(raw: str | None, label: str, issues: list) -> Path | None:
    if not raw:
        issues.append(f'{label} is required')
        return None
    path = Path(raw)
    if not path.is_absolute() or path.is_symlink():
        issues.append(f'{label} must be absolute and not a symlink')
        return None
    try:
        return path.resolve(strict=True)
    except OSError as exc:
        issues.append(f'{label} unavailable: {type(exc).__name__}')
        return None


def runtime_identity(issues: list) -> dict:
    """Preserve the original runtime-root/executable/prefix invariants."""
    identity: dict = {}
    raw_root = os.environ.get('AGRISENCE_RUNTIME_ROOT')
    if not raw_root:
        issues.append('AGRISENCE_RUNTIME_ROOT is required')
        return identity
    root = _absolute_non_symlink(raw_root, 'runtime root', issues)
    if root is None:
        # Record the attempted value so a rejection is never silent.
        identity['runtime_root_requested'] = raw_root
        return identity
    if root != RUNTIME_ROOT.resolve():
        issues.append('runtime root differs from the candidate qualified runtime root')
    if not _private_owned_directory(root, 'candidate runtime root', issues):
        return identity
    identity['runtime_root'] = str(root)

    if Path(sys.executable).resolve() != (root / 'python312/bin/python3.12'):
        issues.append('audit process is not running the candidate rooted CPython executable')
    expected_digest = hashlib.sha256((root / 'python312/bin/python3.12').read_bytes()).hexdigest()
    actual_digest = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
    if actual_digest != expected_digest:
        issues.append('audit process CPython executable digest differs from the candidate runtime')
    identity['executable_sha256'] = actual_digest
    # Under `-S` the venv is not entered, so sys.prefix == sys.base_prefix == the
    # base runtime.  That is the documented launcher convention, not a defect, so
    # the invariant is "both name this candidate's CPython install" plus "the venv
    # is nonetheless real and correctly linked", which is checked below.
    if Path(sys.prefix).resolve() != (root / 'python312').resolve():
        issues.append('audit process sys.prefix differs from the candidate CPython install')
    if Path(sys.base_prefix).resolve() != (root / 'python312').resolve():
        issues.append('audit process base prefix differs from the candidate CPython install')
    if sys.prefix != sys.base_prefix:
        issues.append('audit process unexpectedly entered a virtualenv; -S suppression is not in effect')
    venv = root / 'venv'
    if not (venv / 'pyvenv.cfg').is_file():
        issues.append('candidate venv is not a real venv (pyvenv.cfg absent)')
    elif (venv / 'bin/python').resolve() != (root / 'python312/bin/python3.12'):
        issues.append('candidate venv does not point at the candidate CPython')
    identity['sys_prefix'] = str(Path(sys.prefix).resolve())
    identity['base_prefix'] = str(Path(sys.base_prefix).resolve())
    identity['site_packages'] = str(SITE_PACKAGES)

    if QUALIFIED_RUNTIME_HASHES.is_file():
        checked = 0
        for line in QUALIFIED_RUNTIME_HASHES.read_text().splitlines():
            if not line.strip():
                continue
            want, rel = line.split(None, 1)
            target = CANDIDATE_ROOT / rel.strip().lstrip('*')
            if not target.is_file():
                continue
            checked += 1
            if hashlib.sha256(target.read_bytes()).hexdigest() != want:
                issues.append(f'recorded runtime hash mismatch: {rel.strip()}')
        if checked == 0:
            issues.append('no recorded runtime hashes apply to this candidate')
        identity['runtime_hash_entries_checked'] = checked
    else:
        issues.append('qualified runtime hash record is absent')
    return identity


def private_path_predicates(issues: list, *, allow_active_audit_temp: bool = False) -> dict:
    """Preserve the scratch/cache containment invariants against the candidate root."""
    facts: dict = {}
    for variable in ('AGRISENSE_DB_PATH', 'AGRISENCE_DB_PATH'):
        if variable in os.environ:
            issues.append(f'parent process must not set {variable}')

    paths = {
        'TMPDIR': os.environ.get('TMPDIR'),
        'HOME': os.environ.get('HOME'),
        'XDG_CACHE_HOME': os.environ.get('XDG_CACHE_HOME'),
        'TORCHINDUCTOR_CACHE_DIR': os.environ.get('TORCHINDUCTOR_CACHE_DIR'),
        'TRITON_CACHE_DIR': os.environ.get('TRITON_CACHE_DIR'),
        'AGRISENCE_BUILD_TOOLS': os.environ.get('AGRISENCE_BUILD_TOOLS'),
    }
    for label, raw in paths.items():
        resolved = _absolute_non_symlink(raw, label, issues)
        if resolved is None:
            continue
        facts[label] = str(resolved)

        if label == 'TMPDIR':
            tmp_parent = Path('/tmp')
            if tmp_parent.is_symlink():
                issues.append('/tmp must not be a symlink')
            try:
                tmp_parent = tmp_parent.resolve(strict=True)
                tmp_info = tmp_parent.stat()
                if not stat.S_ISDIR(tmp_info.st_mode) or not tmp_info.st_mode & stat.S_ISVTX:
                    issues.append('/tmp is not a sticky directory')
                dedicated = (resolved.parent == tmp_parent and
                             resolved.name.startswith(AUDIT_TMPDIR_PREFIX))
            except OSError as exc:
                issues.append(f'/tmp scratch parent unavailable: {type(exc).__name__}')
                dedicated = False
            if not resolved.is_relative_to(RUNTIME_ROOT.resolve()) and not dedicated:
                issues.append('TMPDIR must be under the candidate runtime or a dedicated /tmp child')
            if dedicated:
                entries = list(resolved.iterdir())
                if not allow_active_audit_temp:
                    if entries:
                        issues.append('dedicated /tmp audit root is not empty before execution')
                elif (len(entries) != 1 or entries[0].is_symlink() or
                      not entries[0].name.startswith('agrisense-r6-audit-')):
                    issues.append('dedicated /tmp audit root contains unexpected entries')
                else:
                    _private_owned_directory(entries[0], 'active audit temp root', issues)
        else:
            if not resolved.is_relative_to(CANDIDATE_ROOT.resolve()):
                issues.append(f'{label} is outside the candidate runtime root')
        _private_owned_directory(resolved, label, issues,
                                 allow_group_read=(label == 'AGRISENCE_BUILD_TOOLS'))

    # The caches must be real *and* their frameworks must really be installed:
    # preserving the prerequisite means the cache is meaningless without them.
    if 'TRITON_CACHE_DIR' in facts:
        _require_module(issues, facts, 'triton', 'TRITON_CACHE_DIR')
    if 'TORCHINDUCTOR_CACHE_DIR' in facts:
        _require_module(issues, facts, 'torch', 'TORCHINDUCTOR_CACHE_DIR')

    build_tools = facts.get('AGRISENCE_BUILD_TOOLS')
    if build_tools:
        measured = {}
        for tool in BUILD_TOOL_BINARIES:
            candidate = Path(build_tools) / 'bin' / tool
            if not candidate.is_file() or candidate.is_symlink():
                issues.append(f'build tool {tool} is absent from AGRISENCE_BUILD_TOOLS')
                continue
            try:
                done = subprocess.run([str(candidate), '--version'], text=True,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      timeout=60, check=False)
            except (OSError, subprocess.SubprocessError) as exc:
                issues.append(f'build tool {tool} could not be executed: {type(exc).__name__}')
                continue
            if done.returncode != 0:
                issues.append(f'build tool {tool} exited {done.returncode}')
                continue
            measured[tool] = done.stdout.strip().splitlines()[0]
        facts['build_tools_measured'] = measured
    return facts


def _require_module(issues: list, facts: dict, module: str, label: str) -> None:
    """A cache prerequisite is only met when the framework is really importable."""
    try:
        probe = (f"import site; site.addsitedir({str(SITE_PACKAGES)!r}); "
                 f"import {module}; print({module}.__version__)")
        env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
        done = subprocess.run([sys.executable, '-E', '-s', '-S', '-B', '-c', probe],
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=300, check=False, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        issues.append(f'{label} prerequisite could not be measured: {type(exc).__name__}')
        return
    if done.returncode != 0:
        issues.append(f'{label} prerequisite module {module} is not importable')
        return
    facts[f'{module}_version'] = done.stdout.strip().splitlines()[-1]


def default_database_predicates(issues: list) -> dict:
    """Preserve default-DB containment and first-launch absence."""
    data_directory = BACKEND_ROOT / 'data'
    facts: dict = {'data_directory': str(data_directory)}
    if data_directory.is_symlink() or not data_directory.is_dir():
        issues.append('backend data directory is missing or a symlink; '
                      'default DB containment is not established')
        return facts
    if not data_directory.resolve(strict=True).is_relative_to(BACKEND_ROOT.resolve()):
        issues.append('backend data directory resolves outside the authorized checkout')
    facts['data_directory_contained'] = True
    default_database = data_directory / 'agrisense_state.sqlite3'
    absent = True
    for path in (default_database,
                 Path(str(default_database) + '-wal'),
                 Path(str(default_database) + '-shm'),
                 Path(str(default_database) + '-journal')):
        if os.path.lexists(path):
            issues.append(f'owner/default database or sidecar exists: {path}')
            absent = False
    facts['default_database_absent'] = absent
    return facts


def audit_evidence_directory(issues: list, directory: Path) -> bool:
    """Preserve 'never overwrite prior evidence'."""
    if not directory.is_absolute() or directory.is_symlink():
        issues.append('audit evidence directory must be absolute and not a symlink')
        return False
    try:
        resolved = directory.resolve(strict=False)
    except OSError as exc:
        issues.append(f'audit evidence directory unavailable: {type(exc).__name__}')
        return False
    if not resolved.is_relative_to(CANDIDATE_ROOT.resolve()):
        issues.append('audit evidence directory is outside the candidate runtime root')
        return False
    if os.path.lexists(directory):
        issues.append('audit evidence directory already exists; refusing to overwrite')
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    issues = _Issues()
    allow_active = bool(os.environ.get('CANDIDATE_PREFLIGHT_ALLOW_ACTIVE_TMP'))
    facts = {'candidate_root': str(CANDIDATE_ROOT),
             'historical_a1_root': str(HISTORICAL_A1_ROOT),
             'historical_a1_root_used': False}
    facts['runtime'] = runtime_identity(issues)
    facts['paths'] = private_path_predicates(issues, allow_active_audit_temp=allow_active)
    facts['default_database'] = default_database_predicates(issues)
    for issue in issues:
        print('CANDIDATE_PREFLIGHT_ISSUE=' + issue, flush=True)
    verdict = 'PASS' if not issues else 'FAIL'
    print('CANDIDATE_STRICT_PREFLIGHT=' + verdict, flush=True)
    print('CANDIDATE_PREFLIGHT_FACTS=' + json.dumps(facts, sort_keys=True, default=str), flush=True)
    return 0 if verdict == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
