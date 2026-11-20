"""Bounded Windows Step07 repair for two verified M08 defects.

Requires the exact original M08 payload and its failed Windows evidence.
Modifies only two files and SHA256SUMS.txt. One-way only when in exact
original M08 state. Automatic rollback on exceptions. No services or devices.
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
FILES = ('services/decision_policy_m08.py', 'tests/test_gate04_decision_policy_m08.py')

def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()

def hashes(name: str) -> dict[str, str]:
    return json.loads((HERE / name).read_text(encoding='utf-8'))

def read_manifest(path: Path) -> dict[str, str]:
    result = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise ValueError('malformed SHA256SUMS')
        h, rel = parts[0].lower(), parts[1].strip()
        if len(h) != 64 or any(c not in '0123456789abcdef' for c in h) or rel in result:
            raise ValueError('invalid or duplicate SHA256SUMS entry: ' + rel)
        result[rel] = h
    return result

def atomic_write(path: Path, data: bytes) -> None:
    if not path.parent.is_dir():
        raise FileNotFoundError('Target parent missing: ' + str(path.parent))
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='._m08_hf01_', delete=False) as handle:
        temp = Path(handle.name)
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()

def preflight(project: Path, failed: Path) -> tuple[Path, dict[str, str], dict[str, str]]:
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only STEP07_ACTIVE/AgriSense_Unified_Integration_V2 supported')
    if not project.is_dir():
        raise SystemExit('BLOCKED: Step07 project does not exist')
    if not failed.is_file():
        raise SystemExit('BLOCKED: M08 failed Windows evidence not found')
    evidence = json.loads(failed.read_text(encoding='utf-8-sig'))
    if not (evidence.get('gate') == 'GATE04_IMPLEMENTATION'
            and evidence.get('slice') == 'M08_READ_ONLY_DECISION_POLICY_PREVIEW'
            and evidence.get('result') == 'FAIL'
            and evidence.get('full_test_exit_code') not in (None, 0)
            and Path(evidence.get('project_root', '')).resolve() == project):
        raise SystemExit('BLOCKED: not the expected failed M08 regression evidence')
    original = hashes('EXPECTED_INSTALLED_M08_SHA256.json')
    patch = hashes('HOTFIX_PAYLOAD_SHA256.json')
    previous = hashes('PRESERVED_M07_SHA256.json')
    if set(patch) != set(FILES):
        raise SystemExit('BLOCKED: hotfix payload inventory mismatch')
    manifest = project / 'SHA256SUMS.txt'
    current = read_manifest(manifest)
    for rel, h in original.items():
        target = project / rel
        if not target.is_file() or current.get(rel) != h or digest(target) != h:
            raise SystemExit('BLOCKED: expected original M08 file/manifest drift: ' + rel)
    for rel, h in previous.items():
        if rel in original:
            continue
        target = project / rel
        if not target.is_file() or current.get(rel) != h or digest(target) != h:
            raise SystemExit('BLOCKED: preserved M07 source/manifest drift: ' + rel)
    for rel, h in patch.items():
        target = HERE / 'payload' / rel
        if not target.is_file() or digest(target) != h:
            raise SystemExit('BLOCKED: corrupt hotfix payload: ' + rel)
    if 'iot_adapter = DisabledESP32Adapter()' not in (project / 'api/app.py').read_text(encoding='utf-8'):
        raise SystemExit('BLOCKED: hardware adapter is not disabled')
    return manifest, original, patch

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True, type=Path)
    ap.add_argument('--failed-evidence', required=True, type=Path)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    project = args.project.expanduser().resolve()
    evidence = args.failed_evidence.expanduser().resolve()
    manifest, before, after = preflight(project, evidence)
    if args.dry_run:
        print('M08 HF01 PRE-INSTALL CHECK: PASS (project untouched)')
        print('SCOPE: only two M08 files plus release SHA256SUMS; no physical access')
        return 0
    backup = HERE / ('BACKUP_BEFORE_M08_HF01_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in FILES:
        target = backup / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project / rel, target)
    shutil.copy2(manifest, backup / 'SHA256SUMS.txt')
    try:
        for rel in FILES:
            atomic_write(project / rel, (HERE / 'payload' / rel).read_bytes())
        rows, updated = [], set()
        for line in manifest.read_text(encoding='utf-8-sig').splitlines():
            parts = line.split(None, 1)
            if len(parts) == 2 and parts[1].strip() in after:
                rel = parts[1].strip()
                line = after[rel] + '  ' + rel
                updated.add(rel)
            rows.append(line)
        if updated != set(FILES):
            raise RuntimeError('release manifest missing M08 file entries')
        atomic_write(manifest, ('\n'.join(rows) + '\n').encode('utf-8'))
        got = read_manifest(manifest)
        for rel in FILES:
            if got.get(rel) != after[rel] or digest(project / rel) != after[rel]:
                raise RuntimeError('hotfix installed file/hash mismatch: ' + rel)
    except BaseException:
        for rel in FILES:
            atomic_write(project / rel, (backup / rel).read_bytes())
        atomic_write(manifest, (backup / 'SHA256SUMS.txt').read_bytes())
        raise
    print('M08 HF01 INSTALLATION: PASS')
    print('CHANGED: ' + ', '.join(FILES))
    print('OTHER SOURCE FILES: untouched; hardware: disabled')
    print('BACKUP: ' + str(backup))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
