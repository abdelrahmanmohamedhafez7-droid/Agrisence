"""M08 guarded, atomic installer; Step07 only, no runtime/device action.

Dry-run validates accepted M07 evidence, source hashes, release manifest, and
new payload. Write mode creates recoverable backup and replaces only 2 files,
creates only 2 files, and updates SHA256SUMS. Never touches the Step06 baseline.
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
CHANGED = ('api/scoped_v2.py', 'services/decision_fusion.py')
CREATED = ('services/decision_policy_m08.py', 'tests/test_gate04_decision_policy_m08.py')
FILES = CHANGED + CREATED


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def read_hashlist(path: Path) -> dict[str, str]:
    rows = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or not parts[1].strip():
            raise ValueError('Invalid SHA256SUMS line')
        hexdigest, name = parts[0].lower(), parts[1].strip()
        if len(hexdigest) != 64 or any(c not in '0123456789abcdef' for c in hexdigest) or name in rows:
            raise ValueError('Invalid or duplicate SHA256SUMS entry: ' + name)
        rows[name] = hexdigest
    return rows


def atomic_write(dest: Path, payload: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='._m08_', delete=False) as f:
        staged = Path(f.name)
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(staged, dest)
    finally:
        if staged.exists():
            staged.unlink()


def check_project(project: Path) -> None:
    if project.name != 'AgriSense_Unified_Integration_V2' or project.parent.name != 'STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only STEP07_ACTIVE/AgriSense_Unified_Integration_V2 can be modified')
    if not project.is_dir():
        raise SystemExit('BLOCKED: Step07 active project not found')


def evidence_m07(project: Path, windows: Path, smoke_path: Path) -> None:
    try:
        prev = json.loads(windows.read_text(encoding='utf-8-sig'))
        smoke = json.loads(smoke_path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:
        raise SystemExit('BLOCKED: M07 accepted evidence missing/unreadable') from exc
    if not (prev.get('gate') == 'GATE04_IMPLEMENTATION' and
            prev.get('slice') == 'M07_SCOPED_RULE3_RULE4_COORDINATION_PREVIEW' and
            prev.get('result') == 'PASS' and prev.get('static_passed') is True and
            prev.get('full_test_exit_code') == 0 and
            isinstance(prev.get('pytest_passed'), int) and prev['pytest_passed'] >= 489 and
            prev.get('physical_actuation_enabled') is False and
            Path(prev.get('project_root', '')).resolve() == project):
        raise SystemExit('BLOCKED: M07 Windows acceptance evidence invalid for this project')
    results = smoke.get('results') or {}
    if not (smoke.get('gate') == 'GATE04_IMPLEMENTATION' and
            smoke.get('slice') == 'M07_REAL_MODELS_SCOPED_COORDINATION' and
            smoke.get('result') == 'PASS' and smoke.get('real_model_artifacts') is True and
            smoke.get('synthetic_input') is True and smoke.get('hardware_used') is False and
            all(results.get(crop, {}).get('status') == 'PASS' and
                results[crop].get('readings_used') == 6 and
                results[crop].get('rule4_decision') == 'blocked_unverified_threshold' and
                results[crop].get('physical_command_sent') is False
                for crop in ('cucumber', 'tomato'))):
        raise SystemExit('BLOCKED: M07 real-model evidence invalid')


def preflight(project: Path) -> tuple[Path, dict[str, str]]:
    sums = project / 'SHA256SUMS.txt'
    if not sums.is_file():
        raise SystemExit('BLOCKED: release SHA256SUMS.txt missing')
    current = read_hashlist(sums)
    pinned = json.loads((HERE / 'PREVIOUS_M07_SHA256.json').read_text(encoding='utf-8'))
    payload = json.loads((HERE / 'PAYLOAD_SHA256.json').read_text(encoding='utf-8'))
    if set(payload) != set(FILES) or set(pinned) != set(CHANGED) | {
        'services/scoped_coordination.py', 'tests/test_gate04_scoped_coordination_m07.py',
        'api/unified_workflow.py', 'api/app.py',
    }:
        raise SystemExit('BLOCKED: unexpected source/payload inventory')
    for rel, hexdigest in pinned.items():
        file = project / rel
        if not file.is_file() or digest(file) != hexdigest or current.get(rel) != hexdigest:
            raise SystemExit('BLOCKED: M07 source/manifest drift in ' + rel)
    for rel in CREATED:
        if (project / rel).exists() or rel in current:
            raise SystemExit('BLOCKED: M08 created file already exists: ' + rel)
    for rel in FILES:
        file = HERE / 'payload' / rel
        if not file.is_file() or digest(file) != payload[rel]:
            raise SystemExit('BLOCKED: M08 payload hash mismatch in ' + rel)
    if 'iot_adapter = DisabledESP32Adapter()' not in (project/'api/app.py').read_text('utf-8'):
        raise SystemExit('BLOCKED: physical adapter is not the disabled device adapter')
    if "os.getenv('AGRISENSE_ENABLE_DEV_SCOPED_V2') != '1'" not in (project/'api/scoped_v2.py').read_text('utf-8'):
        raise SystemExit('BLOCKED: M07 opt-in/loopback control has changed')
    return sums, payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--prior-evidence', required=True, type=Path)
    parser.add_argument('--real-model-evidence', required=True, type=Path)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    project = args.project.expanduser().resolve()
    check_project(project)
    evidence_m07(project, args.prior_evidence, args.real_model_evidence)
    sums, payload = preflight(project)
    if args.dry_run:
        print('M08 PRE-INSTALL CHECK: PASS (project untouched)')
        print('M08 changes: 2 existing files, 2 new files; physical control untouched')
        return 0
    backup = HERE / ('BACKUP_BEFORE_M08_' + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in CHANGED:
        dest = backup / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project / rel, dest)
    shutil.copy2(sums, backup / 'SHA256SUMS.txt')
    try:
        for rel in FILES:
            atomic_write(project / rel, (HERE / 'payload' / rel).read_bytes())
        rewritten = []
        replaced = set()
        for line in sums.read_text(encoding='utf-8-sig').splitlines():
            if line.strip():
                parts = line.split(None, 1)
                if len(parts) == 2 and parts[1].strip() in CHANGED:
                    rel = parts[1].strip()
                    line = f'{payload[rel]}  {rel}'
                    replaced.add(rel)
            rewritten.append(line)
        if replaced != set(CHANGED):
            raise RuntimeError('M08 manifest is missing one of its old entries')
        for rel in CREATED:
            rewritten.append(f'{payload[rel]}  {rel}')
        atomic_write(sums, ('\n'.join(rewritten) + '\n').encode('utf-8'))
        written = read_hashlist(sums)
        if any(digest(project / rel) != payload[rel] or written.get(rel) != payload[rel]
               for rel in FILES):
            raise RuntimeError('M08 final digest verification failed')
    except Exception:
        for rel in CREATED:
            dest = project / rel
            if dest.exists():
                dest.unlink()
        for rel in CHANGED:
            atomic_write(project / rel, (backup / rel).read_bytes())
        atomic_write(sums, (backup / 'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M08 POLICY PREVIEW: INSTALLED')
    print('CHANGED:', ', '.join(CHANGED))
    print('CREATED:', ', '.join(CREATED))
    print('SCOPED ROUTE: POST /api/v2/readings/scoped/decision-policy-preview')
    print('V1: additive decision_bundle_m08_preview when M08 environment flag enabled')
    print('SAFETY: development opt-in, no hardware, no simulation commands, no persistence')
    print('BACKUP:', backup)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
