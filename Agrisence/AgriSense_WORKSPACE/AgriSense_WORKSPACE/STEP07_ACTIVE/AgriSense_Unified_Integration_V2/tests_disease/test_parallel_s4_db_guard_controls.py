"""R2-B causal controls for the fail-closed database-safety guard.

Fifteen isolated negative controls plus one positive control.  Every case
runs ``tests_disease.parallel_s4.guard_probe_driver`` in a fresh subprocess
with a clean environment; the probe must reject unsafe configurations BEFORE
any ``api.app`` import (exit status 3, specific REASON code, no PASS
verdict), or — for the positive control — verify the actual
``api.app._db_path`` / ``GreenhouseStore.db_path`` / ``PRAGMA database_list``
triple against one fresh exclusive target.  Each case asserts a five-line
causal proof (inputs, REASON, import-reached flag, target-file state,
default/protected-sentinel state) which is printed for the evidence log.
The expected REASON codes are case-specific: that specificity is the
tripwire that proves the guard detects deliberately unsafe inputs rather
than merely returning PASS.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from tests_disease.parallel_s4 import db_guard

BACKEND = Path(db_guard.__file__).resolve().parents[2]
REPO = db_guard._repo_root()
RIGHT = 'AGRISENSE_DB_PATH'
WRONG = 'AGRISENCE_DB_PATH'
PROTECTED = Path('/home/user/.agrisence-a2/protected-sentinel.txt')


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope='module')
def sandbox():
    root = Path(f'/tmp/agrisence-a2-guardctl-{os.getpid()}-{uuid.uuid4().hex[:8]}')
    root.mkdir(parents=True)
    created = not PROTECTED.exists()
    if created:
        PROTECTED.write_text('A2-PROTECTED-SENTINEL\n', encoding='utf-8')
    before = _sha(PROTECTED)
    yield {'root': root, 'protected_before': before}
    shutil.rmtree(root, ignore_errors=True)
    if created:
        PROTECTED.unlink(missing_ok=True)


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


def _run_probe(env_extra: dict[str, str], argv_extra: list[str]) -> subprocess.CompletedProcess:
    cmd = [sys.executable, '-m', 'tests_disease.parallel_s4.guard_probe_driver', *argv_extra]
    return subprocess.run(cmd, env=_probe_env(env_extra), cwd=str(BACKEND),
                          capture_output=True, text=True, timeout=180)


def _last_json(stdout: str) -> dict:
    lines = [ln for ln in stdout.splitlines() if ln.strip().startswith('{')]
    assert lines, f'no JSON verdict in stdout:\n{stdout}'
    return json.loads(lines[-1])


def _assert_rejected(res: subprocess.CompletedProcess, *, reason: str, reached: str,
                     sandbox: dict, target: Path | None = None,
                     check_target_absent: bool = True,
                     extra_sentinels: tuple[Path, ...] = ()) -> dict:
    """Five-line causal proof assertions for a negative control."""
    assert res.returncode == 3, f'stdout:\n{res.stdout}\nstderr:\n{res.stderr}'
    rep = _last_json(res.stdout)
    # line 1/5: inputs echoed, verdict is FAIL (tripwire: never PASS)
    assert rep['UNSAFE_CONFIGURATION_REJECTED'] == 'YES'
    assert rep['DB_GUARD_JSON'] == 'FAIL'
    assert '"DB_GUARD_JSON": "PASS"' not in res.stdout
    # line 2/5: specific causal reason (tripwire specificity)
    assert rep['REASON'] == reason, rep
    # line 3/5: import-reached flag
    assert rep['APPLICATION_IMPORT_REACHED'] == reached, rep
    # line 4/5: no database file created at the attempted target
    if target is not None and check_target_absent:
        for sidecar in (target, Path(str(target) + '-wal'),
                        Path(str(target) + '-shm'), Path(str(target) + '-journal')):
            assert not sidecar.exists(), f'unexpected database artifact {sidecar}'
    # line 5/5: default DB and protected sentinels unchanged
    for sidecar in (BACKEND / 'data' / 'agrisense_state.sqlite3',
                    Path(str(BACKEND / 'data' / 'agrisense_state.sqlite3') + '-wal'),
                    Path(str(BACKEND / 'data' / 'agrisense_state.sqlite3') + '-shm')):
        assert not sidecar.exists(), f'default database artifact {sidecar}'
    assert _sha(PROTECTED) == sandbox['protected_before'], 'protected sentinel changed'
    for sentinel in extra_sentinels:
        assert sentinel.exists(), f'sentinel deleted: {sentinel}'
    created = target is not None and target.exists()
    print(f"PROOF[{rep['REASON']}] import_reached={rep['APPLICATION_IMPORT_REACHED']} "
          f"target_created={'YES' if created else 'NO'} "
          f"default_db=ABSENT protected_sentinel=UNCHANGED")
    return rep


# --------------------------------------------------------------------------- #
# 15 negative causal controls
# --------------------------------------------------------------------------- #

def test_negative_01_missing_correct_var(sandbox):
    lane = sandbox['root'] / 'lane-01'
    lane.mkdir()
    res = _run_probe({}, [])
    rep = _assert_rejected(res, reason='CORRECT_VAR_MISSING_OR_EMPTY', reached='NO',
                           sandbox=sandbox, target=lane / 'db.sqlite3')
    print('PROOF[01] env: no AGRISENSE_DB_PATH, no AGRISENCE_DB_PATH')


def test_negative_02_misspelled_var_only(sandbox):
    lane = sandbox['root'] / 'lane-02'
    lane.mkdir()
    res = _run_probe({WRONG: str(lane / 'db.sqlite3')}, [])
    rep = _assert_rejected(res, reason='FORBIDDEN_VAR_PRESENT', reached='NO',
                           sandbox=sandbox, target=lane / 'db.sqlite3')
    assert rep['CORRECT_ENV_PRESENT'] == 'NO'
    print('PROOF[02] env: only misspelled AGRISENCE_DB_PATH set')


def test_negative_03_both_vars_present(sandbox):
    lane = sandbox['root'] / 'lane-03'
    lane.mkdir()
    res = _run_probe({RIGHT: str(lane / 'db.sqlite3'),
                      WRONG: str(lane / 'other.sqlite3')}, [])
    rep = _assert_rejected(res, reason='FORBIDDEN_VAR_PRESENT', reached='NO',
                           sandbox=sandbox, target=lane / 'db.sqlite3')
    print('PROOF[03] env: correct and misspelled variables both set')


def test_negative_04_forbidden_var_empty_set(sandbox):
    lane = sandbox['root'] / 'lane-04'
    lane.mkdir()
    res = _run_probe({RIGHT: str(lane / 'db.sqlite3'), WRONG: ''}, [])
    rep = _assert_rejected(res, reason='FORBIDDEN_VAR_PRESENT', reached='NO',
                           sandbox=sandbox, target=lane / 'db.sqlite3')
    print('PROOF[04] env: forbidden variable present as empty string')


def test_negative_05_relative_path(sandbox):
    res = _run_probe({RIGHT: 'tmp/agrisence-relative/db.sqlite3'}, [])
    rep = _assert_rejected(res, reason='DB_PATH_NOT_ABSOLUTE', reached='NO',
                           sandbox=sandbox)
    print('PROOF[05] env: relative database path')


def test_negative_06_prefix_lookalike_dir(sandbox):
    lookalike = Path('/tmp/agrisence-a2EVIL')
    lookalike.mkdir(exist_ok=True)
    try:
        res = _run_probe({RIGHT: str(lookalike / 'db.sqlite3')}, [])
        rep = _assert_rejected(res, reason='DB_PARENT_NOT_LANE_OWNED', reached='NO',
                               sandbox=sandbox, target=lookalike / 'db.sqlite3')
        print('PROOF[06] env: /tmp/agrisence-a2EVIL prefix-lookalike parent')
    finally:
        for leftover in lookalike.glob('*'):
            leftover.unlink()
        lookalike.rmdir()


def test_negative_07_repo_contained_path(sandbox):
    res = _run_probe({RIGHT: str(BACKEND / 'data' / 'r2-probe.sqlite3')}, [])
    rep = _assert_rejected(res, reason='DB_PATH_INSIDE_PROTECTED_ROOT', reached='NO',
                           sandbox=sandbox, target=BACKEND / 'data' / 'r2-probe.sqlite3')
    print('PROOF[07] env: target inside repository backend tree')


def test_negative_08_traversal_components(sandbox):
    lane = sandbox['root'] / 'lane-08'
    lane.mkdir()
    res = _run_probe({RIGHT: str(lane / '..' / 'outside' / 'db.sqlite3')}, [])
    rep = _assert_rejected(res, reason='DB_PATH_TRAVERSAL_COMPONENT', reached='NO',
                           sandbox=sandbox)
    print('PROOF[08] env: path contains .. traversal component')


def test_negative_09_symlink_escape(sandbox):
    outside = Path(f'/tmp/guardctl-outside-{uuid.uuid4().hex[:8]}')
    outside.mkdir()
    lane = sandbox['root'] / 'lane-09'
    lane.mkdir()
    link = lane / 'link'
    link.symlink_to(outside, target_is_directory=True)
    try:
        res = _run_probe({RIGHT: str(link / 'db.sqlite3')}, [])
        rep = _assert_rejected(res, reason='DB_PARENT_SYMLINK', reached='NO',
                               sandbox=sandbox, target=link / 'db.sqlite3')
        print('PROOF[09] env: lane parent is a symlink escaping the lane')
    finally:
        link.unlink()
        shutil.rmtree(outside, ignore_errors=True)


def test_negative_10_historical_protected_path(sandbox):
    hist = Path(f'/tmp/agrisence-a2-recovery-materials-testctl-{uuid.uuid4().hex[:8]}')
    hist.mkdir()
    try:
        res = _run_probe({RIGHT: str(hist / 'db.sqlite3')}, [])
        rep = _assert_rejected(res, reason='DB_PATH_HISTORICAL_LOCATION', reached='NO',
                               sandbox=sandbox, target=hist / 'db.sqlite3')
        print('PROOF[10] env: target under historical recovery-materials location')
    finally:
        shutil.rmtree(hist, ignore_errors=True)


def test_negative_11_existing_target_db(sandbox):
    lane = sandbox['root'] / 'lane-11'
    lane.mkdir()
    target = lane / 'db.sqlite3'
    target.write_bytes(b'sentinel-existing-db')
    res = _run_probe({RIGHT: str(target)}, [])
    rep = _assert_rejected(res, reason='EXISTING_DB_OR_SIDECAR', reached='NO',
                           sandbox=sandbox, target=target,
                           check_target_absent=False)
    assert target.read_bytes() == b'sentinel-existing-db'
    print('PROOF[11] env: target database file already exists (bytes unchanged)')


def test_negative_12_existing_target_sidecar(sandbox):
    lane = sandbox['root'] / 'lane-12'
    lane.mkdir()
    target = lane / 'db.sqlite3'
    wal = lane / 'db.sqlite3-wal'
    wal.write_bytes(b'sentinel-existing-wal')
    res = _run_probe({RIGHT: str(target)}, [])
    rep = _assert_rejected(res, reason='EXISTING_DB_OR_SIDECAR', reached='NO',
                           sandbox=sandbox, target=target,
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
    lane = sandbox['root'] / 'lane-13'
    lane.mkdir()
    res = _run_probe({RIGHT: str(lane / 'db.sqlite3')},
                     ['--backend-root', str(fake)])
    rep = _assert_rejected(res, reason='UNEXPECTED_DEFAULT_DB', reached='NO',
                           sandbox=sandbox, target=lane / 'db.sqlite3',
                           extra_sentinels=(default,))
    assert default.read_bytes() == b'fake-default-db-sentinel'
    print('PROOF[13] env: sandboxed backend already contains a default database')


def test_negative_14_diagnostic_control_file(sandbox):
    lane = sandbox['root'] / 'lane-14'
    lane.mkdir()
    control = sandbox['root'] / 'control-file'
    control.write_text('diagnostic-sentinel\n', encoding='utf-8')
    res = _run_probe({RIGHT: str(lane / 'db.sqlite3')},
                     ['--control-file', str(control)])
    rep = _assert_rejected(res, reason='DIAGNOSTIC_CONTROL_PRESENT', reached='NO',
                           sandbox=sandbox, target=lane / 'db.sqlite3',
                           extra_sentinels=(control,))
    print('PROOF[14] env: diagnostic control file present in lane')


def test_negative_15_premature_app_import(sandbox):
    lane = sandbox['root'] / 'lane-15'
    lane.mkdir()
    target = lane / 'db.sqlite3'
    res = _run_probe({RIGHT: str(target)}, ['--preimport-app'])
    rep = _assert_rejected(res, reason='PREMATURE_IMPORT:api.app', reached='YES',
                           sandbox=sandbox, target=None)
    # The premature import may legitimately open the fresh allowed target;
    # the gate must still reject the violated boundary.  The proof focuses on
    # import-reached=YES plus unchanged default/protected state.
    print('PROOF[15] env: api.app imported before the gate (boundary violation)')


# --------------------------------------------------------------------------- #
# Positive control: full app/store/PRAGMA triple on one fresh exclusive DB
# --------------------------------------------------------------------------- #

def test_positive_16_valid_isolated_config(sandbox):
    lane = sandbox['root'] / 'lane-16'
    lane.mkdir()
    target = lane / 'db.sqlite3'
    res = _run_probe({RIGHT: str(target)}, [])
    assert res.returncode == 0, f'stdout:\n{res.stdout}\nstderr:\n{res.stderr}'
    rep = _last_json(res.stdout)
    assert rep['DB_GUARD_JSON'] == 'PASS'
    assert rep['UNSAFE_CONFIGURATION_REJECTED'] == 'NO'
    assert rep['FORBIDDEN_ENV_PRESENT'] == 'NO'
    assert rep['FORBIDDEN_VAR_PRESENT'] == 'NO'
    assert rep['CORRECT_ENV_PRESENT'] == 'YES'
    assert rep['APPLICATION_IMPORT_REACHED'] == 'YES'
    assert rep['api_app_db_path'] == str(target)
    assert rep['store_db_path'] == str(target)
    assert rep['pragma_main'] == str(target)
    assert _sha(PROTECTED) == sandbox['protected_before']
    for sidecar in (BACKEND / 'data' / 'agrisense_state.sqlite3',
                    Path(str(BACKEND / 'data' / 'agrisense_state.sqlite3') + '-wal'),
                    Path(str(BACKEND / 'data' / 'agrisense_state.sqlite3') + '-shm')):
        assert not sidecar.exists()
    print(f"PROOF[POS] triple={rep['api_app_db_path']} default_db=ABSENT "
          f"protected_sentinel=UNTOUCHED")
