"""M10D HF01: fail-closed, test-only repair of a wrong cadence expectation.

An out-of-cadence seventh reading resets the six-frame buffer and must return
HTTP 409. This hotfix changes ONLY the regression test and SHA256SUMS, never
production lifecycle, model, irrigation, history, or simulator code.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHANGED = 'tests/test_gate04_lifecycle_m10d.py'


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def read_manifest(path: Path) -> dict[str, str]:
    found = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        parts = line.split('  ', 1)
        if (len(parts) != 2 or len(parts[0]) != 64
                or any(c not in '0123456789abcdefABCDEF' for c in parts[0])):
            raise ValueError('BLOCKED: malformed SHA256SUMS')
        rel = parts[1].replace('\\', '/')
        if not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts or rel in found:
            raise ValueError('BLOCKED: invalid manifest path')
        found[rel] = parts[0].lower()
    return found


def check_project(p: Path) -> None:
    if (p.name != 'AgriSense_Unified_Integration_V2' or p.parent.name != 'STEP07_ACTIVE'
            or not p.is_dir() or p.is_symlink() or p.parent.is_symlink()):
        raise ValueError('BLOCKED: wrong Step07 project folder')


def atomic_write(dest: Path, contents: bytes) -> None:
    if not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
        raise ValueError('BLOCKED: unsafe output target')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='._m10d_hf01_', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, dest)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def preflight(project: Path, failed_evidence: Path):
    check_project(project)
    evidence = read_json(failed_evidence)
    summary = evidence.get('full_test_summary', '')
    if not (evidence.get('gate') == 'GATE04_IMPLEMENTATION'
            and evidence.get('slice') == 'M10D_READ_ONLY_SCOPED_LIFECYCLE_PROJECTION'
            and evidence.get('project_root') == str(project)
            and evidence.get('result') == 'FAIL'
            and evidence.get('static_passed') is True
            and evidence.get('full_test_exit_code') == 1
            and evidence.get('pytest_passed') == 717
            and evidence.get('pytest_skipped') == 2
            and evidence.get('real_simulator_execution_implemented') is False
            and evidence.get('hardware_actuation_enabled') is False
            and evidence.get('database_writes_enabled') is False
            and 'FAILED tests/test_gate04_lifecycle_m10d.py::test_local_ack_cannot_authorize_new_snapshot' in summary
            and 'm10d_six_readings_required' in summary):
        raise ValueError('BLOCKED: incorrect M10D failed-regression evidence')
    expected = read_json(HERE / 'EXPECTED_M10D_BASELINE_SHA256.json')
    newer = read_json(HERE / 'M10D_HF01_PAYLOAD_SHA256.json')
    if (set(newer) != {CHANGED} or len(expected) < 34
            or CHANGED not in expected or expected[CHANGED] == newer[CHANGED]):
        raise ValueError('BLOCKED: unexpected HF01 release inventory')
    manifest_file = project / 'SHA256SUMS.txt'
    if not manifest_file.is_file() or manifest_file.is_symlink():
        raise ValueError('BLOCKED: missing SHA256SUMS')
    manifest = read_manifest(manifest_file)
    for rel, sha in expected.items():
        target = project / rel
        if not target.is_file() or target.is_symlink() or digest(target) != sha or manifest.get(rel) != sha:
            raise ValueError('BLOCKED: M10D source or manifest drift: ' + rel)
    source = HERE / 'payload' / CHANGED
    destination = project / CHANGED
    if (not source.is_file() or source.is_symlink() or digest(source) != newer[CHANGED]
            or destination.parent.is_symlink()):
        raise ValueError('BLOCKED: damaged HF01 payload or test directory')
    # Safeguard that the original release's functional lifecycle and API stay unchanged.
    app = (project / 'api/app.py').read_text(encoding='utf-8')
    api = (project / 'api/scoped_lifecycle_m10d.py').read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
            or 'app.include_router(scoped_lifecycle_m10d_router)' not in app
            or '_only_when_explicitly_enabled(request)' not in api):
        raise ValueError('BLOCKED: lifecycle or hardware safety baseline changed')
    return manifest_file, manifest, expected, newer


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--failed-evidence', type=Path, required=True)
    parser.add_argument('--dry-run', action='store_true')
    a = parser.parse_args()
    project = a.project.resolve()
    mf, manifest, expected, new = preflight(project, a.failed_evidence.resolve())
    if a.dry_run:
        print('M10D HF01 PRE-INSTALL: PASS (read-only)', flush=True)
        print('SCOPE: regression test + SHA256SUMS ONLY; production source unchanged', flush=True)
        return 0
    backup = HERE / ('BACKUP_BEFORE_M10D_HF01_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(project / CHANGED, backup / Path(CHANGED).name)
    shutil.copy2(mf, backup / 'SHA256SUMS.txt')
    try:
        atomic_write(project / CHANGED, (HERE / 'payload' / CHANGED).read_bytes())
        updated_manifest = dict(manifest)
        updated_manifest.update(new)
        atomic_write(mf, ''.join(f'{sha}  {rel}\n' for rel, sha in sorted(updated_manifest.items())).encode('utf-8'))
        checked = read_manifest(mf)
        if digest(project / CHANGED) != new[CHANGED] or checked.get(CHANGED) != new[CHANGED]:
            raise ValueError('BLOCKED: HF01 post-install test hash mismatch')
        for rel, sha in expected.items():
            current_sha = new.get(rel, sha)
            if digest(project / rel) != current_sha or checked.get(rel) != current_sha:
                raise ValueError('BLOCKED: unexpected baseline change ' + rel)
    except BaseException:
        atomic_write(project / CHANGED, (backup / Path(CHANGED).name).read_bytes())
        atomic_write(mf, (backup / 'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M10D HF01 CADENCE TEST REPAIR: INSTALLED', flush=True)
    print('CHANGED: tests/test_gate04_lifecycle_m10d.py + SHA256SUMS.txt', flush=True)
    print('UNCHANGED: ALL production code, profiles, models, sensors, history and devices', flush=True)
    print('BACKUP: ' + str(backup), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
