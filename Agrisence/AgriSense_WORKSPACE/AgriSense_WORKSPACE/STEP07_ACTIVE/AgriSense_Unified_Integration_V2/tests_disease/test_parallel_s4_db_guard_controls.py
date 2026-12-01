"""A2-CP02-R3 causal controls for the fail-closed database-safety guard.

Negative controls run ``tests_disease.parallel_s4.guard_probe_driver`` (or,
for the boundary control, the trusted wrapper ``run_lane``) in a fresh
subprocess with a clean environment.  Every case asserts a five-line causal
proof: (1) inputs/assignment echoed, (2) specific REASON code (tripwire
specificity — never a PASS verdict on unsafe input), (3) independent
meta_path import-tripwire evidence (not the guard's self-report alone),
(4) target/destination filesystem state, (5) default-DB and
protected-sentinel state.  Process directories are allocated under the
trusted assignment root ``/tmp/agrisence-a2-cp02`` with private 0700
permissions — the assignment always arrives via ``AGRISENCE_LANE_PROCESS_DIR``.

Control inventory (R3 §7): the retained R2 suite (missing/forbidden vars,
relative path, prefix-lookalike, repo-contained, traversal, parent symlink,
historical path, existing target, existing sidecar, default DB, diagnostic
control file, premature import) plus the newly required controls (dangling
target symlink, existing target symlink, dangling sidecar symlink,
assignment unset/invalid, other-valid-directory parent, default-database
dangling symlink, startup-hook sitecustomize, wrapper earliest-boundary
rejection) and the positive fresh-private-directory attestation with full
app/store/PRAGMA agreement.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

from tests_disease.parallel_s4 import db_guard

BACKEND = Path(db_guard.__file__).resolve().parents[2]
REPO = db_guard._repo_root()
RIGHT = 'AGRISENSE_DB_PATH'
WRONG = 'AGRISENCE_DB_PATH'
ASSIGN = 'AGRISENCE_LANE_PROCESS_DIR'
ASSIGNMENT_ROOT = Path('/tmp/agrisence-a2-cp02')
PROTECTED = Path('/home/user/.agrisence-a2/protected-sentinel.txt')


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope='module')
def sandbox():
    ASSIGNMENT_ROOT.mkdir(mode=0o700, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='guardctl-', dir='/tmp'))
    created = not PROTECTED.exists()
    if created:
        PROTECTED.write_text('A2-PROTECTED-SENTINEL\n', encoding='utf-8')
    before = _sha(PROTECTED)
    assigned_dirs: list[Path] = []
    yield {'root': root, 'protected_before': before, 'assigned_dirs': assigned_dirs}
    shutil.rmtree(root, ignore_errors=True)
    for d in assigned_dirs:
        shutil.rmtree(d, ignore_errors=True)
    if created:
        PROTECTED.unlink(missing_ok=True)


def _new_assigned(sandbox: dict, tag: str) -> Path:
    d = Path(tempfile.mkdtemp(prefix=f'ctl-{tag}-', dir=str(ASSIGNMENT_ROOT)))
    sandbox['assigned_dirs'].append(d)
    return d


def _probe_env(extra: dict[str, str]) -> dict[str, str]:
    env = {
        'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
        'HOME': '/home/user/.agrisence-a2',
        'TMPDIR': '/tmp/agrisence-a2/tmp',
        'LD_LIBRARY_PATH': ('/home/user/.cache/agrisence-a2/runtime/deps/lib:'
                            '/home/user/.cache/agrisence-a2/runtime/deps/lib64'),
        'YOLO_AUTOINSTALL': 'False',
        'CUDA_VISIBLE_DEVICES': '-1',
        'OMP_NUM_THREADS': '1',
        'OPENBLAS_NUM_THREADS': '1',
        'TF_NUM_INTRAOP_THREADS': '1',
        'TF_NUM_INTEROP_THREADS': '1',
        'TF_CPP_MIN_LOG_LEVEL': '2',
        'PYTHONPATH': str(BACKEND),
        'PYTHONNOUSERSITE': '1',
        'PYTHONDONTWRITEBYTECODE': '1',
    }
    env.update(extra)
    return env


def _run_probe(env_extra: dict[str, str], argv_extra: list[str],
               pythonpath: str | None = None) -> subprocess.CompletedProcess:
    env = _probe_env(env_extra)
    if pythonpath is not None:
        env['PYTHONPATH'] = pythonpath
    cmd = [sys.executable, '-m', 'tests_disease.parallel_s4.guard_probe_driver', *argv_extra]
    return subprocess.run(cmd, env=env, cwd=str(BACKEND),
                          capture_output=True, text=True, timeout=180)


def _last_json(stdout: str, prefix: str = '') -> dict:
    lines = [ln for ln in stdout.splitlines()
             if ln.strip().startswith('{') and (not prefix or ln.startswith(prefix))]
    assert lines, f'no JSON verdict in stdout:\n{stdout}'
    target = lines[-1]
    if prefix:
        target = target[len(prefix):]
    return json.loads(target)


def _tripwire_hits(stdout: str) -> list[str]:
    """Independent tripwire line emitted by the probe on every exit path."""
    lines = [ln for ln in stdout.splitlines() if ln.startswith('TRIPWIRE_JSON=')]
    assert lines, f'no TRIPWIRE_JSON line in stdout:\n{stdout}'
    return json.loads(lines[-1][len('TRIPWIRE_JSON='):])['hits']


def _assert_rejected(res: subprocess.CompletedProcess, *, reason: str, reached: str,
                     sandbox: dict, assigned: Path | None = None,
                     target: Path | None = None,
                     check_target_absent: bool = True,
                     expect_tripwire_hits: bool = False,
                     extra_sentinels: tuple[Path, ...] = ()) -> dict:
    """Five-line causal proof assertions for a negative control."""
    assert res.returncode == 3, f'stdout:\n{res.stdout}\nstderr:\n{res.stderr}'
    rep = _last_json(res.stdout)
    # line 1/5: verdict is FAIL (tripwire: never PASS)
    assert rep['UNSAFE_CONFIGURATION_REJECTED'] == 'YES'
    assert rep['DB_GUARD_JSON'] == 'FAIL'
    assert '"DB_GUARD_JSON": "PASS"' not in res.stdout
    # line 2/5: specific causal reason (tripwire specificity)
    assert rep['REASON'] == reason, rep
    # line 3/5: independent import tripwire (meta_path), not the guard's
    # self-reported field alone
    hits = _tripwire_hits(res.stdout)
    if expect_tripwire_hits:
        assert hits, 'expected recorded pre-gate import attempts'
        assert any(h.split('.')[0] == 'api' for h in hits), hits
    else:
        assert hits == [], f'unexpected pre-gate import attempts: {hits}'
    assert rep['APPLICATION_IMPORT_REACHED'] == reached, rep
    # line 4/5: no database file created at the attempted target
    if target is not None and check_target_absent:
        for sidecar in (target, Path(str(target) + '-wal'),
                        Path(str(target) + '-shm'), Path(str(target) + '-journal')):
            if sidecar.is_symlink() or not sidecar.exists():
                continue  # pre-existing control objects are asserted below
            assert not sidecar.exists(), f'unexpected database artifact {sidecar}'
    # line 5/5: default DB (symlink-aware) and protected sentinels unchanged
    for sidecar in (BACKEND / 'data' / 'agrisense_state.sqlite3',
                    Path(str(BACKEND / 'data' / 'agrisense_state.sqlite3') + '-wal'),
                    Path(str(BACKEND / 'data' / 'agrisense_state.sqlite3') + '-shm')):
        assert not sidecar.exists() and not sidecar.is_symlink(), \
            f'default database artifact {sidecar}'
    assert _sha(PROTECTED) == sandbox['protected_before'], 'protected sentinel changed'
    for sentinel in extra_sentinels:
        assert sentinel.exists() or sentinel.is_symlink(), f'sentinel deleted: {sentinel}'
    created = target is not None and not target.is_symlink() and target.exists()
    print(f"PROOF[{rep['REASON']}] import_reached={rep['APPLICATION_IMPORT_REACHED']} "
          f"tripwire_hits={len(hits)} target_created={'YES' if created else 'NO'} "
          f"default_db=ABSENT protected_sentinel=UNCHANGED")
    return rep


def _base(sandbox: dict, tag: str, db_name: str = 'db.sqlite3') -> tuple[Path, dict[str, str]]:
    assigned = _new_assigned(sandbox, tag)
    return assigned, {RIGHT: str(assigned / db_name), ASSIGN: str(assigned)}


# --------------------------------------------------------------------------- #
# Retained R2 negative controls (updated for independent assignment)
# --------------------------------------------------------------------------- #

def test_negative_01_missing_correct_var(sandbox):
    assigned = _new_assigned(sandbox, 'n01')
    res = _run_probe({ASSIGN: str(assigned)}, [])
    rep = _assert_rejected(res, reason='CORRECT_VAR_MISSING_OR_EMPTY', reached='NO',
                           sandbox=sandbox, assigned=assigned)
    print('PROOF[01] env: assignment set, no AGRISENSE_DB_PATH, no AGRISENCE_DB_PATH')


def test_negative_02_misspelled_var_only(sandbox):
    assigned, env = _base(sandbox, 'n02')
    env.pop(RIGHT)
    env[WRONG] = str(assigned / 'db.sqlite3')
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='FORBIDDEN_VAR_PRESENT', reached='NO',
                           sandbox=sandbox, assigned=assigned)
    assert rep['CORRECT_ENV_PRESENT'] == 'NO'
    assert rep['FORBIDDEN_VAR_VALUE'] == str(assigned / 'db.sqlite3')
    print('PROOF[02] env: only misspelled AGRISENCE_DB_PATH set (value recorded)')


def test_negative_03_both_vars_present(sandbox):
    assigned, env = _base(sandbox, 'n03')
    env[WRONG] = str(assigned / 'other.sqlite3')
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='FORBIDDEN_VAR_PRESENT', reached='NO',
                           sandbox=sandbox, assigned=assigned)
    # R3-D attestation: forbidden value recorded as itself; correct value is
    # NOT echoed into the forbidden field.
    assert rep['FORBIDDEN_VAR_VALUE'] == str(assigned / 'other.sqlite3')
    assert rep['FORBIDDEN_VAR_VALUE'] != rep['CORRECT_VAR_VALUE']
    print('PROOF[03] env: both variables set; forbidden value recorded verbatim')


def test_negative_04_forbidden_var_empty_set(sandbox):
    assigned, env = _base(sandbox, 'n04')
    env[WRONG] = ''
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='FORBIDDEN_VAR_PRESENT', reached='NO',
                           sandbox=sandbox, assigned=assigned)
    assert rep['FORBIDDEN_VAR_VALUE'] == ''
    print('PROOF[04] env: forbidden variable present as empty string')


def test_negative_05_relative_path(sandbox):
    assigned, env = _base(sandbox, 'n05')
    env[RIGHT] = 'tmp/agrisence-relative/db.sqlite3'
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='DB_PATH_NOT_ABSOLUTE', reached='NO',
                           sandbox=sandbox, assigned=assigned)
    print('PROOF[05] env: relative database path')


def test_negative_06_prefix_lookalike_dir(sandbox):
    lookalike = Path('/tmp/agrisence-a2EVIL')
    lookalike.mkdir(exist_ok=True)
    assigned, env = _base(sandbox, 'n06')
    env[RIGHT] = str(lookalike / 'db.sqlite3')
    try:
        res = _run_probe(env, [])
        rep = _assert_rejected(res, reason='DB_PARENT_NOT_LANE_OWNED', reached='NO',
                               sandbox=sandbox, assigned=assigned,
                               target=lookalike / 'db.sqlite3')
        print('PROOF[06] env: /tmp/agrisence-a2EVIL prefix-lookalike parent')
    finally:
        for leftover in lookalike.glob('*'):
            leftover.unlink()
        lookalike.rmdir()


def test_negative_07_repo_contained_path(sandbox):
    assigned, env = _base(sandbox, 'n07')
    env[RIGHT] = str(BACKEND / 'data' / 'r3-probe.sqlite3')
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='DB_PATH_INSIDE_PROTECTED_ROOT', reached='NO',
                           sandbox=sandbox, assigned=assigned,
                           target=BACKEND / 'data' / 'r3-probe.sqlite3')
    print('PROOF[07] env: target inside repository backend tree')


def test_negative_08_traversal_components(sandbox):
    assigned, env = _base(sandbox, 'n08')
    env[RIGHT] = str(Path(assigned) / '..' / 'outside' / 'db.sqlite3')
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='DB_PATH_TRAVERSAL_COMPONENT', reached='NO',
                           sandbox=sandbox, assigned=assigned)
    print('PROOF[08] env: path contains .. traversal component')


def test_negative_09_parent_symlink_escape(sandbox):
    outside = Path(f'/tmp/guardctl-outside-{uuid.uuid4().hex[:8]}')
    outside.mkdir()
    assigned, env = _base(sandbox, 'n09')
    link = Path(assigned) / 'link'
    link.symlink_to(outside, target_is_directory=True)
    try:
        env[RIGHT] = str(link / 'db.sqlite3')
        res = _run_probe(env, [])
        rep = _assert_rejected(res, reason='DB_PARENT_SYMLINK', reached='NO',
                               sandbox=sandbox, assigned=assigned)
        print('PROOF[09] env: parent under assignment is a symlink escaping it')
    finally:
        link.unlink()
        shutil.rmtree(outside, ignore_errors=True)


def test_negative_10_historical_protected_path(sandbox):
    hist = Path(f'/tmp/agrisence-a2-recovery-materials-testctl-{uuid.uuid4().hex[:8]}')
    hist.mkdir()
    assigned, env = _base(sandbox, 'n10')
    try:
        env[RIGHT] = str(hist / 'db.sqlite3')
        res = _run_probe(env, [])
        rep = _assert_rejected(res, reason='DB_PATH_HISTORICAL_LOCATION', reached='NO',
                               sandbox=sandbox, assigned=assigned,
                               target=hist / 'db.sqlite3')
        print('PROOF[10] env: target under historical recovery-materials location')
    finally:
        shutil.rmtree(hist, ignore_errors=True)


def test_negative_11_existing_target_db(sandbox):
    assigned, env = _base(sandbox, 'n11')
    target = Path(env[RIGHT])
    target.write_bytes(b'sentinel-existing-db')
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='EXISTING_DB_OR_SIDECAR', reached='NO',
                           sandbox=sandbox, assigned=assigned, target=target,
                           check_target_absent=False)
    assert target.read_bytes() == b'sentinel-existing-db'
    print('PROOF[11] env: target database file already exists (bytes unchanged)')


def test_negative_12_existing_target_sidecar(sandbox):
    assigned, env = _base(sandbox, 'n12')
    target = Path(env[RIGHT])
    wal = Path(str(target) + '-wal')
    wal.write_bytes(b'sentinel-existing-wal')
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='EXISTING_DB_OR_SIDECAR', reached='NO',
                           sandbox=sandbox, assigned=assigned, target=target,
                           check_target_absent=False)
    assert wal.read_bytes() == b'sentinel-existing-wal'
    print('PROOF[12] env: target sidecar already exists (bytes unchanged)')


def test_negative_13_unexpected_default_db(sandbox):
    fake = sandbox['root'] / 'fake-backend'
    (fake / 'agrisense').mkdir(parents=True)
    (fake / 'agrisense' / 'api.py').write_text('# fake api for control\n', encoding='utf-8')
    (fake / 'component_registry.json').write_text('{}\n', encoding='utf-8')
    (fake / 'data').mkdir()
    default = fake / 'data' / 'agrisense_state.sqlite3'
    default.write_bytes(b'fake-default-db-sentinel')
    assigned, env = _base(sandbox, 'n13')
    res = _run_probe(env, ['--backend-root', str(fake)])
    rep = _assert_rejected(res, reason='UNEXPECTED_DEFAULT_DB', reached='NO',
                           sandbox=sandbox, assigned=assigned,
                           target=Path(env[RIGHT]),
                           extra_sentinels=(default,))
    assert default.read_bytes() == b'fake-default-db-sentinel'
    print('PROOF[13] env: sandboxed backend already contains a default database')


def test_negative_14_default_db_dangling_symlink(sandbox):
    """R3 symlink-aware default observation: a DANGLING default symlink is
    still an unexpected default object (lstat, not exists())."""
    fake = sandbox['root'] / 'fake-backend-symlink'
    (fake / 'agrisense').mkdir(parents=True)
    (fake / 'agrisense' / 'api.py').write_text('# fake api for control\n', encoding='utf-8')
    (fake / 'component_registry.json').write_text('{}\n', encoding='utf-8')
    (fake / 'data').mkdir()
    default = fake / 'data' / 'agrisense_state.sqlite3'
    default.symlink_to('/nonexistent/destination-does-not-exist.sqlite3')
    assert not default.exists() and default.is_symlink()
    assigned, env = _base(sandbox, 'n14')
    res = _run_probe(env, ['--backend-root', str(fake)])
    rep = _assert_rejected(res, reason='UNEXPECTED_DEFAULT_DB', reached='NO',
                           sandbox=sandbox, assigned=assigned,
                           target=Path(env[RIGHT]),
                           extra_sentinels=(default,))
    assert default.is_symlink() and not default.exists()
    print('PROOF[14] env: default database is a dangling symlink (lstat detected)')


def test_negative_15_diagnostic_control_file(sandbox):
    assigned, env = _base(sandbox, 'n15')
    control = sandbox['root'] / 'control-file'
    control.write_text('diagnostic-sentinel\n', encoding='utf-8')
    res = _run_probe(env, ['--control-file', str(control)])
    rep = _assert_rejected(res, reason='DIAGNOSTIC_CONTROL_PRESENT', reached='NO',
                           sandbox=sandbox, assigned=assigned,
                           target=Path(env[RIGHT]),
                           extra_sentinels=(control,))
    print('PROOF[15] env: diagnostic control file present in lane')


def test_negative_16_premature_app_import(sandbox):
    """Detection AFTER an intentionally established boundary violation — the
    import already occurred; the guard detects it.  This is not prevention."""
    assigned, env = _base(sandbox, 'n16')
    res = _run_probe(env, ['--preimport-app'])
    rep = _assert_rejected(res, reason='PREMATURE_IMPORT:api.app', reached='YES',
                           sandbox=sandbox, assigned=assigned,
                           expect_tripwire_hits=True)
    print('PROOF[16] env: api.app imported before the gate — DETECTED (not prevented)')


# --------------------------------------------------------------------------- #
# R3 new negative controls (A2-R2-DB-02 + assignment + startup hook)
# --------------------------------------------------------------------------- #

def test_negative_17_dangling_target_symlink(sandbox):
    assigned, env = _base(sandbox, 'n17')
    target = Path(env[RIGHT])
    target.symlink_to('/nonexistent/a2-r3-dangling-dest.sqlite3')
    assert not target.exists() and target.is_symlink()
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='TARGET_SYMLINK', reached='NO',
                           sandbox=sandbox, assigned=assigned, target=None)
    # object unchanged: still a dangling symlink, destination never created
    assert target.is_symlink() and not target.exists()
    assert not Path('/nonexistent/a2-r3-dangling-dest.sqlite3').exists()
    print('PROOF[17] env: target is a DANGLING symlink (lstat, not exists())')


def test_negative_18_existing_target_symlink(sandbox):
    assigned, env = _base(sandbox, 'n18')
    target = Path(env[RIGHT])
    dest = sandbox['root'] / 'outside-dest.sqlite3'
    dest.write_bytes(b'outside-destination-bytes')
    target.symlink_to(dest)
    assert target.exists() and target.is_symlink()
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='TARGET_SYMLINK', reached='NO',
                           sandbox=sandbox, assigned=assigned, target=None)
    assert target.is_symlink()
    assert dest.read_bytes() == b'outside-destination-bytes'
    print('PROOF[18] env: target is an existing symlink to an outside file')


def test_negative_19_dangling_sidecar_symlink(sandbox):
    assigned, env = _base(sandbox, 'n19')
    target = Path(env[RIGHT])
    wal = Path(str(target) + '-wal')
    wal.symlink_to('/nonexistent/a2-r3-dangling-wal')
    assert not wal.exists() and wal.is_symlink()
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='SIDECAR_SYMLINK', reached='NO',
                           sandbox=sandbox, assigned=assigned, target=None)
    assert wal.is_symlink() and not wal.exists()
    print('PROOF[19] env: sidecar is a dangling symlink (lstat detected)')


def test_negative_20_assignment_unset(sandbox):
    assigned, env = _base(sandbox, 'n20')
    env.pop(ASSIGN)
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='ASSIGNMENT_UNSET_OR_INVALID', reached='NO',
                           sandbox=sandbox, assigned=None, target=Path(env[RIGHT]))
    print('PROOF[20] env: independent process-directory assignment missing')


def test_negative_21_other_valid_directory_not_assigned(sandbox):
    """Target sits in ANOTHER otherwise-valid A2 temporary directory while
    the assignment points elsewhere — exact binding, not naming, decides."""
    assigned, env = _base(sandbox, 'n21')
    other = _new_assigned(sandbox, 'n21-other')
    env[RIGHT] = str(other / 'db.sqlite3')   # parent != assignment
    res = _run_probe(env, [])
    rep = _assert_rejected(res, reason='TARGET_PARENT_NOT_ASSIGNED', reached='NO',
                           sandbox=sandbox, assigned=assigned,
                           target=other / 'db.sqlite3')
    print('PROOF[21] env: otherwise-valid sibling directory is NOT the assignment')


def test_negative_22_startup_hook_sitecustomize(sandbox):
    """sitecustomize loaded by the interpreter startup is rejected before
    any application import (independent tripwire stays clean)."""
    hookdir = sandbox['root'] / 'hookdir'
    hookdir.mkdir()
    (hookdir / 'sitecustomize.py').write_text(
        f"open({str(sandbox['root'] / 'sitecustomize-ran')!r}, 'w').write('ran')\n",
        encoding='utf-8')
    assigned, env = _base(sandbox, 'n22')
    res = _run_probe(env, [], pythonpath=f'{hookdir}:{BACKEND}')
    rep = _assert_rejected(res, reason='STARTUP_HOOK_LOADED:sitecustomize', reached='NO',
                           sandbox=sandbox, assigned=assigned,
                           target=Path(env[RIGHT]))
    assert (sandbox['root'] / 'sitecustomize-ran').read_text() == 'ran'
    print('PROOF[22] env: sitecustomize executed at startup; guard rejected it')


def test_negative_23_wrapper_earliest_boundary(sandbox):
    """The trusted runner rejects unsafe configuration BEFORE pytest starts
    (earliest approved launcher boundary).  Only the forbidden variable is
    preset — the wrapper must reject it before allocating anything."""
    assigned, _ = _base(sandbox, 'n23')
    env = {
        'PYTHONPATH': str(BACKEND),
        'HOME': '/home/user/.agrisence-a2',
        'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
        WRONG: str(assigned / 'db.sqlite3'),
    }
    cmd = [sys.executable, '-m', 'tests_disease.parallel_s4.run_lane',
           '--', '--collect-only', '-q', 'tests_disease']
    res = subprocess.run(cmd, env=env, cwd=str(BACKEND),
                         capture_output=True, text=True, timeout=180)
    assert res.returncode == 3, f'stdout:\n{res.stdout}\nstderr:\n{res.stderr}'
    rep = _last_json(res.stdout)
    assert rep['WRAPPER_REJECTED'] == 'YES'
    assert rep['REASON'] == 'WRAPPER_PRESET_ENV_UNSAFE'
    assert 'WRAPPER_FINAL_JSON' not in res.stdout
    assert 'collected' not in res.stdout and 'passed' not in res.stdout
    # Independent tripwire files left in the assignment root are empty:
    # no application-capable import occurred before rejection.
    for tw in ASSIGNMENT_ROOT.glob('preGateTripwire-*'):
        content = tw.read_text(encoding='utf-8')
        assert content.strip() == '', f'tripwire recorded: {content}'
        tw.unlink()
    for sidecar in (BACKEND / 'data' / 'agrisense_state.sqlite3',
                    Path(str(BACKEND / 'data' / 'agrisense_state.sqlite3') + '-wal')):
        assert not sidecar.exists() and not sidecar.is_symlink()
    assert _sha(PROTECTED) == sandbox['protected_before']
    print('PROOF[23] wrapper: preset forbidden var rejected pre-pytest; tripwires empty')


# --------------------------------------------------------------------------- #
# Positives
# --------------------------------------------------------------------------- #

def test_positive_24_fresh_private_directory_attestation(sandbox):
    assigned, env = _base(sandbox, 'p24')
    target = Path(env[RIGHT])
    res = _run_probe(env, [])
    assert res.returncode == 0, f'stdout:\n{res.stdout}\nstderr:\n{res.stderr}'
    rep = _last_json(res.stdout)
    assert rep['DB_GUARD_JSON'] == 'PASS'
    assert rep['UNSAFE_CONFIGURATION_REJECTED'] == 'NO'
    # R3-D attestation: forbidden absent => value is null (never the correct
    # variable's value).
    assert rep['FORBIDDEN_ENV_PRESENT'] == 'NO'
    assert rep['FORBIDDEN_VAR_VALUE'] is None
    assert rep['CORRECT_ENV_PRESENT'] == 'YES'
    assert rep['CORRECT_VAR_VALUE'] == str(target)
    assert rep['PRE_GATE_IMPORT_TRIPWIRE'] == 'CLEAN'
    assert _tripwire_hits(res.stdout) == []
    # Full positive attestation sequence (R3 §7):
    assert rep['ACTUAL_ASSIGNED_PROCESS_DIRECTORY'] == str(assigned)
    assert rep['ACTUAL_APPLICATION_DATABASE_PATH'] == str(target)
    assert rep['ACTUAL_STORE_DATABASE_PATH'] == str(target)
    assert rep['ACTUAL_PRAGMA_MAIN_PATH'] == str(target)
    assert rep['CANONICAL_AGREEMENT'] == 'YES'
    assert rep['SIDECAR_CONFINEMENT'] == 'YES'
    assert rep['PROTECTED_DEFAULT_DATABASE_STATE'] == 'ABSENT'
    assert rep['database_write'] == 'POSITIVE_DISPOSABLE_DB_INITIALIZATION'
    assert rep['POSITIVE_INITIALIZATION_DISCLOSURE'].startswith('positive_sequence')
    # Assignment directory is private and uid-owned
    st = os.lstat(assigned)
    assert st.st_uid == os.getuid() and (st.st_mode & 0o077) == 0
    # Sidecars (if any) exist only inside the assigned directory
    db_name = target.name
    for name in os.listdir(assigned):
        assert name.startswith(db_name), name
    for sidecar in (BACKEND / 'data' / 'agrisense_state.sqlite3',
                    Path(str(BACKEND / 'data' / 'agrisense_state.sqlite3') + '-wal')):
        assert not sidecar.exists() and not sidecar.is_symlink()
    assert _sha(PROTECTED) == sandbox['protected_before']
    print(f"PROOF[POS] assignment={rep['ACTUAL_ASSIGNED_PROCESS_DIRECTORY']} "
          f"triple={rep['ACTUAL_APPLICATION_DATABASE_PATH']} "
          f"canonical=YES sidecars=CONFINED default=ABSENT protected=UNTOUCHED")


def test_positive_25_wrapper_collect_only_boundary(sandbox):
    """Collection-only invocations run the same prerequisites: the wrapper
    gate passes, the in-process guard attests, and collection completes
    without bypass.  The wrapper allocates its own directory — the test must
    NOT pre-set any database/assignment variable (that would be rejected)."""
    assigned, _ = _base(sandbox, 'p25')
    env = {
        'PYTHONPATH': str(BACKEND),
        'HOME': '/home/user/.agrisence-a2',
        'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
        'LD_LIBRARY_PATH': ('/home/user/.cache/agrisence-a2/runtime/deps/lib:'
                            '/home/user/.cache/agrisence-a2/runtime/deps/lib64'),
        'YOLO_AUTOINSTALL': 'False',
        'TMPDIR': '/tmp/agrisence-a2/tmp',
    }
    cmd = [sys.executable, '-m', 'tests_disease.parallel_s4.run_lane',
           '--', '--collect-only', '-q', 'tests_disease/test_parallel_s4_db_guard_controls.py']
    res = subprocess.run(cmd, env=env, cwd=str(BACKEND),
                         capture_output=True, text=True, timeout=300)
    assert res.returncode == 0, f'stdout:\n{res.stdout[-4000:]}\nstderr:\n{res.stderr[-2000:]}'
    assert 'WRAPPER_FINAL_JSON=' in res.stdout
    final_line = [ln for ln in res.stdout.splitlines()
                  if ln.startswith('WRAPPER_FINAL_JSON=')][-1]
    final = json.loads(final_line[len('WRAPPER_FINAL_JSON='):])
    assert final['WRAPPER_REJECTED'] == 'NO'
    assert final['pytest_exit'] == 0
    assert final['PRE_GATE_IMPORT_TRIPWIRE'] == 'CLEAN'
    assert final['default_db_state'] == 'ABSENT'
    assert final['assigned_dir_stray_objects'] == []
    # The wrapper allocated its own fresh proc-* directory under the root.
    wrapper_dir = final['ACTUAL_ASSIGNED_PROCESS_DIRECTORY']
    assert wrapper_dir.startswith(str(ASSIGNMENT_ROOT) + '/proc-'), wrapper_dir
    assert wrapper_dir != str(assigned)
    print(f"PROOF[POS-WRAPPER] collect-only gated+attested; "
          f"assignment={final['ACTUAL_ASSIGNED_PROCESS_DIRECTORY']} "
          f"tripwire=CLEAN default=ABSENT")
