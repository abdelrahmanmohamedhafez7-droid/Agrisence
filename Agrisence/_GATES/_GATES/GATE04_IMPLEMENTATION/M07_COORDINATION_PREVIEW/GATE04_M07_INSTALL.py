"""Safe M07 installer, accepted M06 -> simulation-only Rule3+Rule4 coordination preview.

Only STEP07_ACTIVE is writable. No network, database, simulator or device calls.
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
CHANGED = ('api/scoped_v2.py',)
CREATED = ('services/scoped_coordination.py', 'tests/test_gate04_scoped_coordination_m07.py')
FILES = (*CHANGED, *CREATED)


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def manifest_read(path: Path) -> dict[str, str]:
    rows = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or len(parts[0]) != 64 or any(c not in '0123456789abcdefABCDEF' for c in parts[0]) or parts[1].strip() in rows:
            raise ValueError('Invalid or duplicate SHA256SUMS.txt row')
        rows[parts[1].strip()] = parts[0].lower()
    return rows


def atomic_write(dst: Path, data: bytes) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dst.parent, prefix='._gate04_m07_', delete=False) as f:
        temp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(temp, dst)
    finally:
        if temp.exists():
            temp.unlink()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--prior-evidence', type=Path, required=True)
    ap.add_argument('--real-model-evidence', type=Path, required=True)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: Only STEP07_ACTIVE/AgriSense_Unified_Integration_V2 allowed')
    if not all(p.is_file() for p in (args.prior_evidence, args.real_model_evidence)):
        raise SystemExit('BLOCKED: M06 Windows and real model evidence both required')
    prior = json.loads(args.prior_evidence.read_text(encoding='utf-8-sig'))
    smoke = json.loads(args.real_model_evidence.read_text(encoding='utf-8-sig'))
    if not (prior.get('gate') == 'GATE04_IMPLEMENTATION' and
            prior.get('slice') == 'M06_SCOPED_RULE3_READ_ONLY' and
            prior.get('result') == 'PASS' and prior.get('static_passed') is True and
            prior.get('full_test_exit_code') == 0 and
            prior.get('rule3_scoped_advisory_implemented') is True and
            Path(prior.get('project_root', '')).resolve() == project):
        raise SystemExit('BLOCKED: M06 regression evidence invalid for this project')
    results = smoke.get('results') or {}
    if not (smoke.get('slice') == 'M06_REAL_MODELS_SCOPED_RULE3' and
            smoke.get('result') == 'PASS' and smoke.get('hardware_used') is False and
            smoke.get('synthetic_input') is True and smoke.get('real_model_artifacts') is True and
            all(results.get(c, {}).get('status') == 'PASS' and
                results.get(c, {}).get('readings_used') == 6 and
                results.get(c, {}).get('physical_command_sent') is False
                for c in ('cucumber', 'tomato'))):
        raise SystemExit('BLOCKED: M06 real cucumber+tomato evidence invalid')
    sums = project / 'SHA256SUMS.txt'
    if not sums.is_file():
        raise SystemExit('BLOCKED: release manifest missing')
    entries = manifest_read(sums)
    previous = json.loads((HERE / 'PREVIOUS_M06_SHA256.json').read_text(encoding='utf-8'))
    for rel, expected in previous.items():
        path = project / rel
        if not path.is_file() or digest(path) != expected or entries.get(rel) != expected:
            raise SystemExit('BLOCKED: M06 file hash/manifest mismatch: ' + rel)
    for rel in CREATED:
        if (project / rel).exists():
            raise SystemExit('BLOCKED: M07 file already exists: ' + rel)
    payload = json.loads((HERE / 'PAYLOAD_SHA256.json').read_text(encoding='utf-8'))
    if set(payload) != set(FILES):
        raise SystemExit('BLOCKED: unexpected M07 payload files')
    for rel in FILES:
        path = HERE / 'payload' / rel
        if not path.is_file() or digest(path) != payload[rel]:
            raise SystemExit('BLOCKED: M07 payload hash mismatch: ' + rel)
    if args.dry_run:
        print('M07 PRE-INSTALL CHECK: PASS (project untouched)')
        return 0
    backup = HERE / ('BACKUP_BEFORE_M07_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in CHANGED:
        saved = backup / rel
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project / rel, saved)
    shutil.copy2(sums, backup / 'SHA256SUMS.txt')
    try:
        for rel in FILES:
            atomic_write(project / rel, (HERE / 'payload' / rel).read_bytes())
        revised = []
        replaced = set()
        for line in sums.read_text(encoding='utf-8').splitlines():
            if line.strip():
                parts = line.split(None, 1)
                if len(parts) == 2 and parts[1].strip() in CHANGED:
                    rel = parts[1].strip()
                    line = f'{payload[rel]}  {rel}'
                    replaced.add(rel)
            revised.append(line)
        if replaced != set(CHANGED):
            raise RuntimeError('M07 manifest missing existing entry')
        for rel in CREATED:
            revised.append(f'{payload[rel]}  {rel}')
        atomic_write(sums, ('\n'.join(revised) + '\n').encode('utf-8'))
        written = manifest_read(sums)
        for rel in FILES:
            if digest(project / rel) != payload[rel] or written.get(rel) != payload[rel]:
                raise RuntimeError('M07 post-install digest mismatch: ' + rel)
    except Exception:
        for rel in CREATED:
            dest = project / rel
            if dest.exists():
                dest.unlink()
        for rel in CHANGED:
            atomic_write(project / rel, (backup / rel).read_bytes())
        atomic_write(sums, (backup / 'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M07 SCOPED RULE3 + RULE4 COORDINATION: INSTALLED')
    print('CHANGED:', ', '.join(CHANGED))
    print('CREATED:', ', '.join(CREATED))
    print('ROUTE: POST /api/v2/readings/scoped/coordination-preview')
    print('SAFETY: Default OFF, loopback-only, simulation-only input, no commands or hardware')
    print('BACKUP:', backup)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
