"""Safely apply the first Gate04 scoped-reading slice to Step07 only.

No network calls, hardware calls, or execution of supplied project code.
Exact baseline hashes and prior Gate03 verification are prerequisites.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile

HERE = Path(__file__).resolve().parent
BASE_APP_SHA = '264894346fb9a49e5022999185a31a949cd973049ecd01eae683c0abc2ff2cc2'
BASE_SUMS_SHA = 'c3d76dba92b395918112cbb65873c333138cfeefb179d7c51cd2ca253f80c8e7'
BASE_ARCHIVE_SHA = '8bfc4fef9ec915c3ba3a8a8c40e231780f8423d65e6a82d3d0017b41b2922fb5'
CHANGED = ('api/app.py', 'api/scoped_v2.py', 'services/scoped_readings.py', 'tests/test_gate04_scoped_v2.py')
CREATED = CHANGED[1:]


def digest(path: Path) -> str:
    h = sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def atomic_copy(data: bytes, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent, prefix='._gate04_', delete=False) as fh:
        tmp = Path(fh.name)
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    try:
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--gate03', type=Path, required=True)
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    evidence_path = args.gate03.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: Must target the original STEP07_ACTIVE/AgriSense_Unified_Integration_V2 directory')
    if not (project / 'api' / 'app.py').is_file():
        raise SystemExit('BLOCKED: Step07 API file missing')
    if not evidence_path.is_file():
        raise SystemExit('BLOCKED: Gate03 evidence missing')
    evidence = json.loads(evidence_path.read_text(encoding='utf-8-sig'))
    if not (evidence.get('gate') == 'GATE03_ORCHESTRATION_ARCHITECTURE'
            and evidence.get('result') == 'PASS'
            and evidence.get('checks_total') == evidence.get('checks_passed') == 27
            and not evidence.get('project_modified')
            and not evidence.get('features_implemented')
            and Path(evidence.get('project_root', '')).resolve() == project):
        raise SystemExit('BLOCKED: Gate03 PASS or exact project binding not proven')
    if digest(project / 'api' / 'app.py') != BASE_APP_SHA:
        raise SystemExit('BLOCKED: api/app.py is not the accepted Step06 baseline; no changes made')
    sums = project / 'SHA256SUMS.txt'
    if not sums.is_file() or digest(sums) != BASE_SUMS_SHA:
        raise SystemExit('BLOCKED: baseline SHA256SUMS.txt differs; no changes made')
    for rel in CREATED:
        if (project / rel).exists():
            raise SystemExit(f'BLOCKED: target already exists: {rel}; no overwrite')
    manifest_file = HERE / 'PATCH_PAYLOAD_SHA256.json'
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    for rel in CHANGED:
        p = HERE / 'payload' / rel
        if not p.is_file() or digest(p) != manifest[rel]:
            raise SystemExit(f'BLOCKED: patch payload integrity failed for {rel}')
    original_lines = sums.read_text(encoding='utf-8').splitlines()
    if not any(line.endswith('  api/app.py') and line.split()[0] == BASE_APP_SHA for line in original_lines):
        raise SystemExit('BLOCKED: baseline manifest has unexpected app.py entry')
    backup = HERE / ('BACKUP_BEFORE_GATE04_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(parents=True, exist_ok=False)
    (backup / 'api').mkdir()
    shutil.copy2(project / 'api/app.py', backup / 'api/app.py')
    shutil.copy2(sums, backup / 'SHA256SUMS.txt')
    created_files = []
    try:
        for rel in CHANGED:
            dst = project / rel
            if rel in CREATED:
                created_files.append(dst)
            atomic_copy((HERE / 'payload' / rel).read_bytes(), dst)
        updated_lines = []
        for line in original_lines:
            if line.endswith('  api/app.py'):
                line = f'{manifest["api/app.py"]}  api/app.py'
            updated_lines.append(line)
        for rel in CREATED:
            updated_lines.append(f'{manifest[rel]}  {rel}')
        atomic_copy(('\n'.join(updated_lines) + '\n').encode('utf-8'), sums)
        for rel in CHANGED:
            if digest(project / rel) != manifest[rel]:
                raise RuntimeError(f'Post-copy hash mismatch: {rel}')
        print('GATE04 M01/M02 SCOPE PATCH: INSTALLED')
        print('CHANGED: api/app.py + 3 new files')
        print('LEGACY API: left in place')
        print('ACTUATORS: still disabled')
        print('BACKUP:', backup)
        print('NEXT: run GATE04_VERIFY_WINDOWS.py')
        return 0
    except Exception:
        # Best-effort rollback; preserve backup for manual recovery if needed.
        for dst in created_files:
            if dst.exists():
                dst.unlink()
        atomic_copy((backup / 'api/app.py').read_bytes(), project / 'api/app.py')
        atomic_copy((backup / 'SHA256SUMS.txt').read_bytes(), sums)
        raise


if __name__ == '__main__':
    raise SystemExit(main())
