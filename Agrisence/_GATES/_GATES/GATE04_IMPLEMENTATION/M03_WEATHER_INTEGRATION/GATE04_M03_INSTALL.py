"""Install M03 weather on previously accepted Gate04 M01/M02 Step07 only.

Requires strict file hashes and real prior Windows acceptance; no network or code
execution during installation. Backs up modified files; rollback on copy failure.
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
CHANGED = ('api/unified_workflow.py', 'services/weather_context.py', 'tests/test_gate04_weather_m03.py')
CREATED = CHANGED[1:]
BASE_UNIFIED_HASH = '22b02a4bb4a749a1f0e7f1a68f19d0e96cbed1413327f11f00c6e8c4d0737c93'
BASE_ARCHIVE_SHA = '8bfc4fef9ec915c3ba3a8a8c40e231780f8423d65e6a82d3d0017b41b2922fb5'
BASE_M01 = ('api/app.py','api/scoped_v2.py','services/scoped_readings.py','tests/test_gate04_scoped_v2.py')
BASE_M01_HASHES = {
    'api/app.py': 'a73e2bc90a8a6e9901dc1931809b1d3e221030f65c1c278be96402bbb40fdbec', 'api/scoped_v2.py': 'e9152c63d3917b7d2d5ca8bf49a7d9c185b3faddb204c431eb9e7c53b4403162',
    'services/scoped_readings.py': '65703207e4a8bf61422cbec70d53f59780ee1757ddd60814fbead0be156ac5a7', 'tests/test_gate04_scoped_v2.py': 'a827a25111c49b80f5299cd2af862496482fde0d74167d77d56952ebb9323bca'
}


def digest(path: Path) -> str:
    obj = sha256()
    with path.open('rb') as inp:
        for chunk in iter(lambda: inp.read(1024 * 1024), b''):
            obj.update(chunk)
    return obj.hexdigest()


def atomic_write(dst: Path, data: bytes) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent, prefix='._gate04_m03_', delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink()


def manifest_map(path: Path) -> dict[str,str]:
    out = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if line.strip():
            fields = line.split(None,1)
            if len(fields)!=2 or fields[1].strip() in out:
                raise ValueError('SHA256SUMS.txt malformed or duplicated')
            out[fields[1].strip()] = fields[0]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--prior-evidence', type=Path, required=True)
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: must target STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
    evpath = args.prior_evidence.expanduser().resolve()
    if not evpath.is_file():
        raise SystemExit('BLOCKED: previous Windows evidence missing')
    evidence = json.loads(evpath.read_text(encoding='utf-8-sig'))
    # The user-supplied verification report must agree with actual code bytes.
    if not (evidence.get('gate')=='GATE04_IMPLEMENTATION' and
            evidence.get('slice')=='M01_M02_SCOPED_INGEST_V2' and
            evidence.get('result')=='PASS' and evidence.get('regression_passed') is True and
            evidence.get('full_test_exit_code')==0 and evidence.get('static_passed') is True and
            Path(evidence.get('project_root','')).resolve()==project):
        raise SystemExit('BLOCKED: prior Gate04 acceptance or project binding invalid')
    previous_manifest = project/'SHA256SUMS.txt'
    if not previous_manifest.is_file():
        raise SystemExit('BLOCKED: project release manifest missing')
    entries=manifest_map(previous_manifest)
    if not (entries.get('api/unified_workflow.py')==BASE_UNIFIED_HASH and
            digest(project/'api/unified_workflow.py')==BASE_UNIFIED_HASH):
        raise SystemExit('BLOCKED: Unified Workflow differs from Step06 baseline')
    for rel in BASE_M01:
        p=project/rel
        if not p.is_file() or digest(p)!=BASE_M01_HASHES[rel] or entries.get(rel)!=BASE_M01_HASHES[rel]:
            raise SystemExit(f'BLOCKED: earlier M01/M02 patch differs: {rel}')
    for rel in CREATED:
        if (project/rel).exists():
            raise SystemExit(f'BLOCKED: new M03 file already exists: {rel}')
    payload=json.loads((HERE/'PAYLOAD_SHA256.json').read_text('utf-8'))
    for rel in CHANGED:
        path=HERE/'payload'/rel
        if not path.is_file() or digest(path)!=payload.get(rel):
            raise SystemExit(f'BLOCKED: invalid M03 patch payload: {rel}')
    backup=HERE/('BACKUP_BEFORE_M03_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(parents=True,exist_ok=False)
    (backup/'api').mkdir()
    shutil.copy2(project/'api/unified_workflow.py',backup/'api/unified_workflow.py')
    shutil.copy2(previous_manifest,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in CHANGED:
            dst=project/rel
            if rel in CREATED:
                created.append(dst)
            atomic_write(dst,(HERE/'payload'/rel).read_bytes())
        lines=[]
        for line in previous_manifest.read_text('utf-8').splitlines():
            if line.endswith('  api/unified_workflow.py'):
                line=f'{payload["api/unified_workflow.py"]}  api/unified_workflow.py'
            lines.append(line)
        for rel in CREATED:
            lines.append(f'{payload[rel]}  {rel}')
        atomic_write(previous_manifest,('\n'.join(lines)+'\n').encode('utf-8'))
        newentries=manifest_map(previous_manifest)
        for rel in CHANGED:
            if digest(project/rel)!=payload[rel] or newentries.get(rel)!=payload[rel]:
                raise RuntimeError(f'Post-install check failed for {rel}')
    except Exception:
        for p in created:
            if p.exists(): p.unlink()
        atomic_write(project/'api/unified_workflow.py',(backup/'api/unified_workflow.py').read_bytes())
        atomic_write(previous_manifest,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M03 WEATHER PATCH: INSTALLED')
    print('CHANGED: api/unified_workflow.py; CREATED: services/weather_context.py, tests/test_gate04_weather_m03.py')
    print('LEGACY V1 WORKFLOWS: kept; REAL ACTUATORS: disabled')
    print('BACKUP:',backup)
    print('NEXT: run GATE04_M03_VERIFY_WINDOWS.py')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
