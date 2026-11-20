"""M10A HF01: strictly guarded in-place SQLite connection cleanup fix."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHANGED = ('services/scoped_history_m10a.py', 'tests/test_gate04_scoped_history_m10a.py')


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_manifest(path):
    seen = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        parts = line.split('  ', 1)
        if len(parts) != 2 or len(parts[0]) != 64 or any(c not in '0123456789abcdefABCDEF' for c in parts[0]):
            raise ValueError('BLOCKED: invalid SHA256SUMS')
        rel = parts[1].replace('\\', '/')
        if (not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts or rel in seen):
            raise ValueError('BLOCKED: invalid manifest path')
        seen[rel] = parts[0].lower()
    return seen


def atomic(path, data):
    if not path.parent.is_dir() or path.is_symlink() or path.parent.is_symlink():
        raise ValueError('BLOCKED: unsafe output path')
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='._hf01_', delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()


def preflight(p, evidence):
    if (p.name != 'AgriSense_Unified_Integration_V2' or p.parent.name != 'STEP07_ACTIVE'
            or not p.is_dir() or p.is_symlink() or p.parent.is_symlink()):
        raise ValueError('BLOCKED: not the STEP07_ACTIVE AgriSense project')
    item = read_json(evidence)
    if not (item.get('gate') == 'GATE04_IMPLEMENTATION'
            and item.get('slice') == 'M10A_SCOPED_METADATA_HISTORY'
            and item.get('result') == 'PASS'
            and item.get('static_passed') is True
            and item.get('full_test_exit_code') == 0
            and item.get('pytest_passed', 0) >= 621
            and item.get('project_root') == str(p)
            and item.get('metadata_only') is True
            and item.get('physical_actuation_enabled') is False
            and item.get('history_default_off') is True):
        raise ValueError('BLOCKED: accepted M10A Windows regression evidence required')
    prior = read_json(HERE/'EXPECTED_M09E_BASELINE_SHA256.json')
    prior.update(read_json(HERE/'EXPECTED_M10A_PAYLOAD_SHA256.json'))
    newer = read_json(HERE/'HF01_PAYLOAD_SHA256.json')
    if set(newer) != set(CHANGED):
        raise ValueError('BLOCKED: HF01 patch changed inventory')
    manifest_path = p/'SHA256SUMS.txt'
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError('BLOCKED: missing SHA256SUMS')
    manifest = read_manifest(manifest_path)
    for rel, expected in prior.items():
        path = p/rel
        if not path.is_file() or path.is_symlink() or digest(path) != expected or manifest.get(rel) != expected:
            raise ValueError('BLOCKED: baseline file mismatch: '+rel)
    for rel, expected in newer.items():
        source = HERE/'payload'/rel
        destination = p/rel
        if (not source.is_file() or source.is_symlink() or digest(source) != expected
                or not destination.parent.is_dir() or destination.parent.is_symlink()):
            raise ValueError('BLOCKED: HF01 payload integrity: '+rel)
    app = (p/'api/app.py').read_text(encoding='utf-8')
    history_api = (p/'api/scoped_history_m10a.py').read_text(encoding='utf-8')
    old_service = (p/CHANGED[0]).read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
            or 'app.include_router(scoped_history_m10a_router)' not in app
            or "os.getenv('AGRISENSE_ENABLE_M10A_SCOPED_HISTORY') != '1'" not in history_api
            or 'with _LOCK, _connection(path) as conn:' not in old_service):
        raise ValueError('BLOCKED: required M10A safety boundary missing')
    return manifest_path, manifest, newer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--project', required=True, type=Path)
    ap.add_argument('--prior-evidence', required=True, type=Path)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    project = a.project.resolve()
    manifest_path, manifest, newer = preflight(project, a.prior_evidence.resolve())
    if a.dry_run:
        print('M10A HF01 PRE-INSTALL: PASS (read-only)', flush=True)
        print('SCOPE: close SQLite handles; two files and SHA256SUMS only', flush=True)
        return 0
    backup = HERE/('BACKUP_BEFORE_M10A_HF01_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in CHANGED:
        shutil.copy2(project/rel, backup/Path(rel).name)
    shutil.copy2(manifest_path,backup/'SHA256SUMS.txt')
    try:
        for rel in CHANGED:
            atomic(project/rel, (HERE/'payload'/rel).read_bytes())
        combined = dict(manifest)
        combined.update(newer)
        atomic(manifest_path,''.join(f'{v}  {k}\n' for k,v in sorted(combined.items())).encode('utf-8'))
        check = read_manifest(manifest_path)
        for rel in manifest:
            expected = newer.get(rel,manifest[rel])
            if check.get(rel) != expected:
                raise ValueError('BLOCKED: manifest update mismatch: '+rel)
        for rel, expected in newer.items():
            if digest(project/rel) != expected:
                raise ValueError('BLOCKED: modified file mismatch: '+rel)
    except BaseException:
        for rel in CHANGED:
            atomic(project/rel, (backup/Path(rel).name).read_bytes())
        atomic(manifest_path,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M10A HF01 SQLITE CONNECTION FIX: INSTALLED', flush=True)
    print('CHANGED: services/scoped_history_m10a.py, tests/test_gate04_scoped_history_m10a.py', flush=True)
    print('UNCHANGED: app router, profile data, model weights, Rule2, hardware and any existing DB', flush=True)
    print('BACKUP: '+str(backup), flush=True)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
