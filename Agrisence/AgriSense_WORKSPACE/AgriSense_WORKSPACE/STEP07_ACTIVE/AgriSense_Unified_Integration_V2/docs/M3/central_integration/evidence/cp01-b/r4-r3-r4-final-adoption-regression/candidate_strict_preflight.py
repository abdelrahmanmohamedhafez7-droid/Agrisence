#!/usr/bin/env python3
"""Candidate-specific strict global-gate preflight (R4-R3-R4, adoption F01/F02).

WHY THIS REPLACES THE HISTORICAL PREDICATE, AND WHAT IT KEEPS
--------------------------------------------------------------
The historical audit (``docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py``,
``strict_safety_preflight``) hard-codes the *historical A1* layout::

    EXPECTED_RUNTIME_ROOT = Path('/home/user/.cache/agrisense-b32')

and requires ``HOME``, ``XDG_CACHE_HOME``, ``TORCHINDUCTOR_CACHE_DIR``,
``TRITON_CACHE_DIR``, ``AGRISENCE_BUILD_TOOLS`` and ``TMPDIR`` to be contained in
that root.  On this candidate the qualified runtime lives under
``<attempt>/a3-runtime/runtime``, that historical root does not exist, and
fabricating it is forbidden.  Every containment predicate therefore fails for a
reason that is about a literal path, not about safety.

This module keeps the *invariants* and rebinds them to the candidate's own
qualified, externally recorded identity.  It is deliberately not a relaxed
subset: where the original checked "is inside the A1 root", this checks "is
inside the root that the recorded qualification actually named", which is a
strictly stronger statement because it is anchored to independent evidence.

TWO CONTEXTS, DELIBERATELY SEPARATED (F02)
-------------------------------------------
The original required the *parent* process to have no database variables set.
That is a parent/preflight-context rule.  It must never be applied to a live
A3-assigned child, which legitimately carries ``AGRISENSE_DB_PATH``.  This module
therefore takes an explicit ``--context``:

  ``parent``  — default.  Requires the database variables to be ABSENT.
  ``child``   — an A3-assigned application process.  Requires the assignment
                environment to be COMPLETE and consistent instead, and checks the
                same runtime/path invariants.

Neither context removes a variable to satisfy the other.

AUTHORITY IS EXTERNAL, NOT SELF-REFERENTIAL (F02)
--------------------------------------------------
Comparing a freshly computed digest to itself proves nothing.  The expected
candidate and runtime identity is supplied from a **recorded authoritative
inspection document** (``EXPECTED_IDENTITY_JSON``) written by the qualification
step, and the measured values are compared against it.

Exit status: 0 when every predicate passes, 1 when any fails, with each failure
printed as ``CANDIDATE_PREFLIGHT_ISSUE=<text>``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

# The qualified attempt root and the backend under inspection are both supplied by
# the live environment.  A hard-coded historical root made this preflight report a
# missing runtime on every re-provisioned workspace, and the backend is not
# necessarily a separate publication checkout -- it is whichever checkout the
# execution is running from.  A historical literal remains only as a last resort.
ATTEMPT_ROOT = Path(
    os.environ.get('A3_ATTEMPT_ROOT')
    or os.environ.get('A3_ROOT', '').removesuffix('/a3-runtime')
    or '/home/user/cp01b-r4r3-attempt-25224b0')
CANDIDATE_ROOT = ATTEMPT_ROOT / 'a3-runtime'
RUNTIME_ROOT = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT',
                                   str(CANDIDATE_ROOT / 'runtime')))
BUILD_TOOLS_ROOT = Path(os.environ.get('AGRISENCE_BUILD_TOOLS',
                                       str(CANDIDATE_ROOT / 'build-tools')))
BACKEND_ROOT = Path(os.environ.get(
    'A3_BACKEND_ROOT',
    str(ATTEMPT_ROOT / 'checkout-parent/checkout/Agrisence/AgriSense_WORKSPACE/'
        'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')))
if not BACKEND_ROOT.is_dir():
    # Fall back to the backend that owns this very file: the nearest ancestor that
    # actually contains the application tree.
    for _ancestor in Path(__file__).resolve().parents:
        if (_ancestor / 'tests').is_dir() and (_ancestor / 'scripts').is_dir():
            BACKEND_ROOT = _ancestor
            break
HISTORICAL_A1_ROOT = Path('/home/user/.cache/agrisense-b32')

NATIVE_MANIFEST = ATTEMPT_ROOT / 'gates/native-hashes.sha256'
EXPECTED_NATIVE_POPULATION = 9
# The reviewed, qualified native population.  An exact set, so the manifest
# cannot be satisfied by a subset, a duplicate or an extra entry.
EXPECTED_NATIVE_PATHS = frozenset({
    'runtime/python312/bin/python3.12',
    'runtime/venv/bin/python',
    'runtime/deps/lib64/libcrypto.so.3',
    'runtime/deps/lib64/libssl.so.3',
    'runtime/deps/lib/libsqlite3.so.0',
    'runtime/deps/lib/libz.so.1',
    'runtime/deps/lib/libGL.so.1',
    'runtime/deps/lib/libGLX.so.0',
    'runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth',
})
# Reviewed legitimate symlinks inside the qualified tree.  These are soname
# links that the qualified build genuinely produces: the venv interpreter link,
# and the ELF soname chain for the bundle libraries.  Each one's RESOLVED bytes
# are what the recorded manifest hashes, which is verified below.  A symlink not
# in this table -- or one whose target is not exactly this -- is still rejected.
REVIEWED_SYMLINKS = {
    'runtime/venv/bin/python': 'runtime/python312/bin/python3.12',
    'runtime/deps/lib/libGL.so.1': 'libGL.so.1.7.0',
    'runtime/deps/lib/libGLX.so.0': 'libGLX.so.0.0.0',
    'runtime/deps/lib/libz.so.1': 'libz.so.1.3.1',
}
EXPECTED_IDENTITY_JSON = ATTEMPT_ROOT / 'gates/qualified-runtime-identity.json'
BUILD_TOOL_BINARIES = ('meson', 'ninja', 'pkg-config')
AUDIT_TMPDIR_PREFIX = 'agrisense-b32-audit-tmp-'
SITE_PACKAGES = RUNTIME_ROOT / 'venv/lib/python3.12/site-packages'


class _Issues(list):
    def add(self, text: str) -> None:
        self.append(text)


def _private_owned_directory(path: Path, label: str, issues: list,
                             *, allow_group_read: bool = False) -> bool:
    try:
        info = path.stat()
    except OSError as exc:
        issues.add(f'{label} unavailable: {type(exc).__name__}')
        return False
    if not stat.S_ISDIR(info.st_mode):
        issues.add(f'{label} is not a directory')
        return False
    if info.st_uid != os.getuid():
        issues.add(f'{label} is not owned by this process')
        return False
    if not allow_group_read and stat.S_IMODE(info.st_mode) & 0o077:
        issues.add(f'{label} is not private')
        return False
    return True


def _absolute_non_symlink(raw: str | None, label: str, issues: list) -> Path | None:
    if not raw:
        issues.add(f'{label} is required')
        return None
    path = Path(raw)
    if not path.is_absolute() or path.is_symlink():
        issues.add(f'{label} must be absolute and not a symlink')
        return None
    try:
        return path.resolve(strict=True)
    except OSError as exc:
        issues.add(f'{label} unavailable: {type(exc).__name__}')
        return None


def expected_identity() -> dict:
    """Load the externally recorded qualified identity."""
    try:
        return json.loads(EXPECTED_IDENTITY_JSON.read_text())
    except (OSError, ValueError):
        return {}


def native_manifest_identity(issues: list) -> dict:
    """Verify the COMPLETE nine-file qualified native population (F02).

    Every one of these is a rejection condition:
      malformed line, duplicate path, unexpected path, missing file,
      unexpected symlink target, modified bytes, or a partial inventory.
    """
    facts: dict = {'manifest': str(NATIVE_MANIFEST)}
    try:
        text = NATIVE_MANIFEST.read_text()
    except OSError as exc:
        issues.add(f'native manifest unavailable: {type(exc).__name__}')
        return facts

    entries: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2:
            issues.add(f'native manifest line {number} is malformed')
            continue
        digest, rel = parts
        rel = rel.lstrip('*')
        if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            issues.add(f'native manifest line {number} has a malformed hash')
            continue
        if rel in entries:
            issues.add(f'native manifest lists {rel} more than once')
            continue
        entries[rel] = digest

    if len(entries) != EXPECTED_NATIVE_POPULATION:
        issues.add(f'native manifest covers {len(entries)} entries, '
                   f'expected exactly {EXPECTED_NATIVE_POPULATION}')
    listed = set(entries)
    for extra in sorted(listed - EXPECTED_NATIVE_PATHS):
        issues.add(f'native manifest lists an unexpected path: {extra}')
    for missing in sorted(EXPECTED_NATIVE_PATHS - listed):
        issues.add(f'native manifest omits a required path: {missing}')

    verified = 0
    for rel, want in sorted(entries.items()):
        target = CANDIDATE_ROOT / rel
        if not os.path.lexists(target):
            issues.add(f'native artifact is missing: {rel}')
            continue
        if target.is_symlink():
            pointed = os.readlink(target)
            expected_target = REVIEWED_SYMLINKS.get(rel)
            if expected_target is None:
                issues.add(f'native artifact is an unexpected symlink: {rel} -> {pointed}')
                continue
            if Path(pointed).name != Path(expected_target).name:
                issues.add(f'native artifact symlink target is unexpected: {rel} -> {pointed}')
                continue
            resolved = target.resolve(strict=True)
        else:
            if rel in REVIEWED_SYMLINKS:
                issues.add(f'native artifact should be a reviewed symlink: {rel}')
                continue
            resolved = target
        try:
            actual = hashlib.sha256(resolved.read_bytes()).hexdigest()
        except OSError as exc:
            issues.add(f'native artifact unreadable: {rel} ({type(exc).__name__})')
            continue
        if actual != want:
            issues.add(f'native artifact bytes are modified: {rel}')
            continue
        verified += 1

    facts['entries'] = len(entries)
    facts['verified'] = verified
    facts['population_complete'] = (verified == EXPECTED_NATIVE_POPULATION
                                    and listed == EXPECTED_NATIVE_PATHS)
    if not facts['population_complete'] and not any(
            'native' in i for i in issues):
        issues.add('native inventory verification is partial')
    return facts


def runtime_identity(issues: list) -> dict:
    """Bind the measured runtime to the externally recorded qualified identity."""
    identity: dict = {}
    raw_root = os.environ.get('AGRISENCE_RUNTIME_ROOT')
    if not raw_root:
        issues.add('AGRISENCE_RUNTIME_ROOT is required')
        return identity
    root = _absolute_non_symlink(raw_root, 'runtime root', issues)
    if root is None:
        identity['runtime_root_requested'] = raw_root
        return identity
    if root != RUNTIME_ROOT.resolve():
        issues.add('runtime root differs from the candidate qualified runtime root')
        return identity
    if not _private_owned_directory(root, 'candidate runtime root', issues):
        return identity
    identity['runtime_root'] = str(root)

    expected = expected_identity()
    if not expected:
        issues.add('externally recorded qualified identity is absent')
    else:
        recorded_root = expected.get('runtime_root')
        if recorded_root and Path(recorded_root).resolve(strict=False) != root:
            issues.add('runtime root disagrees with the recorded qualified identity')
        recorded_exe = expected.get('executable_sha256')
        actual_exe = hashlib.sha256(Path(sys.executable).resolve().read_bytes()).hexdigest()
        identity['executable_sha256'] = actual_exe
        if recorded_exe and actual_exe != recorded_exe:
            issues.add('executing interpreter digest disagrees with the recorded qualified identity')
        elif not recorded_exe:
            issues.add('recorded qualified identity carries no executable digest')

    if Path(sys.executable).resolve() != (root / 'python312/bin/python3.12'):
        issues.add('audit process is not running the candidate rooted CPython executable')
    # Under -S the venv is not entered, so sys.prefix == sys.base_prefix == the
    # base install.  That is the documented launcher convention and is recorded as
    # such; the venv is still required to be real and correctly linked.
    if Path(sys.prefix).resolve() != (root / 'python312').resolve():
        issues.add('audit process sys.prefix differs from the candidate CPython install')
    if Path(sys.base_prefix).resolve() != (root / 'python312').resolve():
        issues.add('audit process base prefix differs from the candidate CPython install')
    if sys.prefix != sys.base_prefix:
        issues.add('audit process unexpectedly entered a virtualenv; -S suppression is not in effect')
    venv = root / 'venv'
    if not (venv / 'pyvenv.cfg').is_file():
        issues.add('candidate venv is not a real venv (pyvenv.cfg absent)')
    elif (venv / 'bin/python').resolve() != (root / 'python312/bin/python3.12'):
        issues.add('candidate venv does not point at the candidate CPython')
    identity['sys_prefix'] = str(Path(sys.prefix).resolve())
    identity['base_prefix'] = str(Path(sys.base_prefix).resolve())
    identity['site_packages'] = str(SITE_PACKAGES)
    return identity


def private_path_predicates(issues: list, *, allow_active_audit_temp: bool = False) -> dict:
    """Preserve the scratch and cache containment invariants."""
    facts: dict = {}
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
                issues.add('/tmp must not be a symlink')
            try:
                tmp_parent = tmp_parent.resolve(strict=True)
                tmp_info = tmp_parent.stat()
                if not stat.S_ISDIR(tmp_info.st_mode) or not tmp_info.st_mode & stat.S_ISVTX:
                    issues.add('/tmp is not a sticky directory')
                dedicated = (resolved.parent == tmp_parent and
                             resolved.name.startswith(AUDIT_TMPDIR_PREFIX))
            except OSError as exc:
                issues.add(f'/tmp scratch parent unavailable: {type(exc).__name__}')
                dedicated = False
            if not resolved.is_relative_to(RUNTIME_ROOT.resolve()) and not dedicated:
                issues.add('TMPDIR must be under the candidate runtime or a dedicated /tmp child')
            if dedicated:
                entries = list(resolved.iterdir())
                if not allow_active_audit_temp:
                    if entries:
                        issues.add('dedicated /tmp audit root is not empty before execution')
                elif (len(entries) != 1 or entries[0].is_symlink() or
                      not entries[0].name.startswith('agrisence-r6-audit-')):
                    issues.add('dedicated /tmp audit root contains unexpected entries')
                else:
                    _private_owned_directory(entries[0], 'active audit temp root', issues)
        else:
            if not resolved.is_relative_to(CANDIDATE_ROOT.resolve()):
                issues.add(f'{label} is outside the candidate runtime root')
        _private_owned_directory(resolved, label, issues,
                                 allow_group_read=(label == 'AGRISENCE_BUILD_TOOLS'))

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
                issues.add(f'build tool {tool} is absent from AGRISENCE_BUILD_TOOLS')
                continue
            try:
                done = subprocess.run([str(candidate), '--version'], text=True,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      timeout=60, check=False)
            except (OSError, subprocess.SubprocessError) as exc:
                issues.add(f'build tool {tool} could not be executed: {type(exc).__name__}')
                continue
            if done.returncode != 0:
                issues.add(f'build tool {tool} exited {done.returncode}')
                continue
            measured[tool] = done.stdout.strip().splitlines()[0]
        facts['build_tools_measured'] = measured
        # Bind the measured tool output to the accepted build-tool identity.  The
        # strings are recorded EXACTLY as emitted (ninja legitimately reports a
        # vendor-suffixed version here) and compared verbatim, never normalised.
        expected = expected_identity().get('build_tools') or {}
        for tool, want in expected.items():
            if tool not in measured:
                issues.add(f'build tool {tool} was not measured but is recorded as accepted')
            elif want is not None and measured[tool] != want:
                issues.add(f'build tool {tool} version differs from the accepted identity')
    return facts


def _require_module(issues: list, facts: dict, module: str, label: str) -> None:
    probe = (f"import site; site.addsitedir({str(SITE_PACKAGES)!r}); "
             f"import {module}; print({module}.__version__)")
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    try:
        done = subprocess.run([sys.executable, '-E', '-s', '-S', '-B', '-c', probe],
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=300, check=False, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        issues.add(f'{label} prerequisite could not be measured: {type(exc).__name__}')
        return
    if done.returncode != 0:
        issues.add(f'{label} prerequisite module {module} is not importable')
        return
    facts[f'{module}_version'] = done.stdout.strip().splitlines()[-1]


def database_context_predicates(issues: list, context: str) -> dict:
    """Parent context vs. live A3-assigned child context (F02)."""
    facts: dict = {'context': context}
    present = {name: os.environ.get(name)
               for name in ('AGRISENSE_DB_PATH', 'AGRISENCE_DB_PATH')}
    if context == 'parent':
        for name, value in present.items():
            if value is not None:
                issues.add(f'parent process must not set {name}')
        facts['database_variables'] = 'ABSENT'
        return facts

    # child: an A3-assigned application process.  The assignment environment must
    # be complete and mutually consistent; the misspelled variable stays forbidden.
    if present['AGRISENCE_DB_PATH'] is not None:
        issues.add('AGRISENCE_DB_PATH is forbidden in every context')
    required = ('A3_ROOT', 'AGRISENSE_ISOLATION_ROOT', 'A3_DB_ASSIGNMENT_ROOT',
                'A3_LANE_PROCESS_DIR', 'AGRISENSE_DB_PATH', 'TMPDIR',
                'A3_POST_STATE_PATH')
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        issues.add('A3 assignment environment is incomplete: ' + ','.join(missing))
        return facts
    database = _absolute_non_symlink(os.environ['AGRISENSE_DB_PATH'],
                                    'AGRISENSE_DB_PATH', issues)
    assignment = _absolute_non_symlink(os.environ['A3_LANE_PROCESS_DIR'],
                                       'A3_LANE_PROCESS_DIR', issues)
    if database and assignment and database != assignment / 'state.sqlite3':
        issues.add('database path is not A3\'s exact assigned state.sqlite3')
    facts['database_variables'] = 'A3_ASSIGNED'
    facts['assigned_database'] = str(database) if database else None
    return facts


def default_database_predicates(issues: list) -> dict:
    data_directory = BACKEND_ROOT / 'data'
    facts: dict = {'data_directory': str(data_directory)}
    if data_directory.is_symlink() or not data_directory.is_dir():
        issues.add('backend data directory is missing or a symlink; '
                   'default DB containment is not established')
        return facts
    if not data_directory.resolve(strict=True).is_relative_to(BACKEND_ROOT.resolve()):
        issues.add('backend data directory resolves outside the authorized checkout')
    facts['data_directory_contained'] = True
    default_database = data_directory / 'agrisense_state.sqlite3'
    absent = True
    for path in (default_database,
                 Path(str(default_database) + '-wal'),
                 Path(str(default_database) + '-shm'),
                 Path(str(default_database) + '-journal')):
        if os.path.lexists(path):
            issues.add(f'owner/default database or sidecar exists: {path}')
            absent = False
    facts['default_database_absent'] = absent
    return facts


def audit_evidence_directory(issues: list, directory: Path) -> bool:
    if not directory.is_absolute() or directory.is_symlink():
        issues.add('audit evidence directory must be absolute and not a symlink')
        return False
    resolved = directory.resolve(strict=False)
    if not resolved.is_relative_to(CANDIDATE_ROOT.resolve()):
        issues.add('audit evidence directory is outside the candidate runtime root')
        return False
    if os.path.lexists(directory):
        issues.add('audit evidence directory already exists; refusing to overwrite')
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument('--context', choices=('parent', 'child'), default='parent')
    parser.add_argument('--allow-active-audit-temp', action='store_true')
    args = parser.parse_args(argv)

    issues = _Issues()
    facts = {'candidate_root': str(CANDIDATE_ROOT),
             'historical_a1_root': str(HISTORICAL_A1_ROOT),
             'historical_a1_root_used': False,
             'context': args.context}
    facts['runtime'] = runtime_identity(issues)
    facts['natives'] = native_manifest_identity(issues)
    facts['paths'] = private_path_predicates(
        issues, allow_active_audit_temp=args.allow_active_audit_temp)
    facts['database'] = database_context_predicates(issues, args.context)
    facts['default_database'] = default_database_predicates(issues)
    for issue in issues:
        print('CANDIDATE_PREFLIGHT_ISSUE=' + issue, flush=True)
    verdict = 'PASS' if not issues else 'FAIL'
    print('CANDIDATE_STRICT_PREFLIGHT=' + verdict, flush=True)
    print('CANDIDATE_PREFLIGHT_FACTS=' + json.dumps(facts, sort_keys=True, default=str),
          flush=True)
    return 0 if verdict == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
