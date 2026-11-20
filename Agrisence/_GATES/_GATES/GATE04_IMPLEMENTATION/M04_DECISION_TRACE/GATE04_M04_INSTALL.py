"""Safely install M04 decision trace *only* over accepted M03 in STEP07_ACTIVE.

Refuses wrong project, mismatched baseline/evidence, existing destination files,
changed source, or damaged payload. Backs up and rolls back on write failure.
No dependency installation, network connection or hardware calls are performed.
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
CHANGED = 'api/unified_workflow.py'
CREATED = ('services/decision_fusion.py', 'tests/test_gate04_decision_m04.py')
PAYLOAD = (CHANGED, *CREATED)
PREVIOUS = {
    'api/unified_workflow.py': 'c033e09dc707a05282c5f4c3905ba111f2c1664156781062839465c8999a0134',
    'services/weather_context.py': '538ef5c26a814479b630c7a061a03e375ec2272b0c0ba2f91f7be3324269fbc5',
    'tests/test_gate04_weather_m03.py': '8fbd9b1e85e166300d360babaa751daa3892143950035ed2c9391dadf3fd6a9c',
    'api/app.py': 'a73e2bc90a8a6e9901dc1931809b1d3e221030f65c1c278be96402bbb40fdbec',
    'api/scoped_v2.py': 'e9152c63d3917b7d2d5ca8bf49a7d9c185b3faddb204c431eb9e7c53b4403162',
    'services/scoped_readings.py': '65703207e4a8bf61422cbec70d53f59780ee1757ddd60814fbead0be156ac5a7',
    'tests/test_gate04_scoped_v2.py': 'a827a25111c49b80f5299cd2af862496482fde0d74167d77d56952ebb9323bca',
}
BASE_ARCHIVE_SHA = '8bfc4fef9ec915c3ba3a8a8c40e231780f8423d65e6a82d3d0017b41b2922fb5'


def digest(path: Path) -> str:
    obj = sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            obj.update(chunk)
    return obj.hexdigest()


def atomic_write(dst: Path, data: bytes) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent, prefix='._gate04_m04_', delete=False) as stream:
        temp = Path(stream.name)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temp, dst)
    finally:
        if temp.exists():
            temp.unlink()


def manifest_entries(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():
            continue
        fields = line.split(None, 1)
        if len(fields) != 2 or fields[1].strip() in out:
            raise ValueError('Invalid or duplicate SHA256SUMS manifest row')
        out[fields[1].strip()] = fields[0]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--prior-evidence', type=Path, required=True)
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: install M04 only into STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
    evidence_path = args.prior_evidence.expanduser().resolve()
    if not evidence_path.is_file():
        raise SystemExit('BLOCKED: accepted M03 Windows evidence is missing')
    evidence = json.loads(evidence_path.read_text(encoding='utf-8-sig'))
    if not (evidence.get('gate') == 'GATE04_IMPLEMENTATION' and
            evidence.get('slice') == 'M03_WEATHER_ALL_SIX' and
            evidence.get('result') == 'PASS' and evidence.get('static_passed') is True and
            evidence.get('full_test_exit_code') == 0 and
            evidence.get('weather_auto_with_location_implemented') is True and
            Path(evidence.get('project_root', '')).resolve() == project):
        raise SystemExit('BLOCKED: prior M03 evidence is not accepted for this exact project')
    sums = project / 'SHA256SUMS.txt'
    if not sums.is_file():
        raise SystemExit('BLOCKED: release hash manifest not present')
    entries = manifest_entries(sums)
    for rel, expected in PREVIOUS.items():
        path = project / rel
        if not path.is_file() or digest(path) != expected or entries.get(rel) != expected:
            raise SystemExit(f'BLOCKED: accepted M03/M01 baseline has changed: {rel}')
    for rel in CREATED:
        if (project / rel).exists():
            raise SystemExit(f'BLOCKED: M04 new file already exists: {rel}')
    payload_hashes = json.loads((HERE / 'PAYLOAD_SHA256.json').read_text('utf-8'))
    if set(payload_hashes) != set(PAYLOAD):
        raise SystemExit('BLOCKED: patch manifest has incorrect file set')
    for rel in PAYLOAD:
        path = HERE / 'payload' / rel
        if not path.is_file() or digest(path) != payload_hashes[rel]:
            raise SystemExit(f'BLOCKED: M04 payload mismatch: {rel}')
    backup = HERE / ('BACKUP_BEFORE_M04_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    (backup / 'api').mkdir()
    shutil.copy2(project / CHANGED, backup / CHANGED)
    shutil.copy2(sums, backup / 'SHA256SUMS.txt')
    created: list[Path] = []
    try:
        for rel in PAYLOAD:
            dst = project / rel
            if rel in CREATED:
                created.append(dst)
            atomic_write(dst, (HERE / 'payload' / rel).read_bytes())
        newlines = []
        seen = False
        for line in sums.read_text('utf-8').splitlines():
            if line.endswith('  ' + CHANGED):
                line = f'{payload_hashes[CHANGED]}  {CHANGED}'
                seen = True
            newlines.append(line)
        if not seen:
            raise RuntimeError('Required release manifest entry is missing')
        for rel in CREATED:
            newlines.append(f'{payload_hashes[rel]}  {rel}')
        atomic_write(sums, ('\n'.join(newlines) + '\n').encode('utf-8'))
        installed_entries = manifest_entries(sums)
        for rel in PAYLOAD:
            if digest(project / rel) != payload_hashes[rel] or installed_entries.get(rel) != payload_hashes[rel]:
                raise RuntimeError(f'Post-install verification failed: {rel}')
    except Exception:
        for dst in created:
            if dst.exists():
                dst.unlink()
        atomic_write(project / CHANGED, (backup / CHANGED).read_bytes())
        atomic_write(sums, (backup / 'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M04 DECISION TRACE: INSTALLED')
    print('CHANGED: api/unified_workflow.py; CREATED: services/decision_fusion.py, tests/test_gate04_decision_m04.py')
    print('SAFETY: No new control commands. No scoped inference, weather scoring or agronomic conflict detection.')
    print('BACKUP:', backup)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
