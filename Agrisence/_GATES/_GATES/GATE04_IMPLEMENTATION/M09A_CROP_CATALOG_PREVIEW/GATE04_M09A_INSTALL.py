"""Bounded fail-closed installer for M09A research catalog (Windows Step07 only)."""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile

HERE=Path(__file__).resolve().parent
FILES=('api/app.py','api/catalog_v2.py','services/crop_catalog_m09.py',
       'config/crop_catalog_m09_candidates.json','tests/test_gate04_crop_catalog_m09.py')
BASELINE='EXPECTED_M08_HF01_BASELINE_SHA256.json'
PAYLOAD='M09A_PAYLOAD_SHA256.json'

def digest(path):return sha256(path.read_bytes()).hexdigest()
def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def read_manifest(path):
    result={}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        chunks=line.split(None,1)
        if len(chunks)!=2:raise ValueError('manifest malformed')
        h,rel=chunks[0].lower(),chunks[1].strip()
        if len(h)!=64 or any(c not in '0123456789abcdef' for c in h) or not rel or rel in result:
            raise ValueError('manifest hash/duplicate malformed')
        result[rel]=h
    return result

def atomic_write(path,data):
    if not path.parent.is_dir() or path.is_symlink():raise ValueError('Unsafe target parent or symlink')
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix='._m09a_',delete=False) as f:
        temp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    try:os.replace(temp,path)
    finally:
        if temp.exists():temp.unlink()

def preflight(project,windows_evidence,model_evidence):
    if project.name!='AgriSense_Unified_Integration_V2' or project.parent.name!='STEP07_ACTIVE' or not project.is_dir():
        raise ValueError('BLOCKED: only STEP07_ACTIVE/AgriSense_Unified_Integration_V2 allowed')
    if not windows_evidence.is_file() or not model_evidence.is_file():
        raise ValueError('BLOCKED: M08 HF01 evidence missing')
    win=load(windows_evidence)
    real=load(model_evidence)
    if not (win.get('gate')=='GATE04_IMPLEMENTATION'
            and win.get('slice')=='M08_HF01_READ_ONLY_DECISION_POLICY_PREVIEW'
            and win.get('result')=='PASS' and win.get('full_test_exit_code')==0
            and win.get('static_passed') is True
            and isinstance(win.get('pytest_passed'),int) and win['pytest_passed']>=511):
        raise ValueError('BLOCKED: M08 HF01 Windows evidence has not passed')
    # Windows paths on the user's real machine are compared as text without
    # importing WindowsPath on non-Windows build machines.
    reported=str(win.get('project_root','')).replace('\\','/').rstrip('/').casefold()
    expected=str(project).replace('\\','/').rstrip('/').casefold()
    if reported!=expected:
        raise ValueError('BLOCKED: M08 HF01 Windows evidence belongs to a different project')
    if not (real.get('gate')=='GATE04_IMPLEMENTATION' and real.get('slice')=='M08_HF01_REAL_MODELS_SCOPED_POLICY_PREVIEW'
            and real.get('result')=='PASS' and real.get('real_model_artifacts') is True
            and real.get('hardware_used') is False and real.get('synthetic_input') is True):
        raise ValueError('BLOCKED: Real models smoke evidence not accepted')
    for crop in ('cucumber','tomato'):
        detail=real.get('results',{}).get(crop,{})
        if not (detail.get('status')=='PASS' and detail.get('physical_command_sent') is False
                and detail.get('simulation_command_sent') is False and detail.get('m08_status')=='blocked'
                and detail.get('rule4_decision')=='blocked_unverified_threshold'):
            raise ValueError('BLOCKED: M08 real safety evidence failed: '+crop)
    known=load(HERE/BASELINE);payload=load(HERE/PAYLOAD)
    if not isinstance(known,dict) or set(payload)!=set(FILES):
        raise ValueError('BLOCKED: package inventory failed')
    manifest=project/'SHA256SUMS.txt'
    if manifest.is_symlink() or not manifest.is_file():raise ValueError('BLOCKED: release manifest missing or symlinked')
    current=read_manifest(manifest)
    for rel,h in known.items():
        target=project/rel
        if (target.is_symlink() or not target.is_file() or digest(target)!=h or current.get(rel)!=h):
            raise ValueError('BLOCKED: protected source or release manifest changed: '+rel)
    for rel,h in payload.items():
        target=HERE/'payload'/rel
        if target.is_symlink() or not target.is_file() or digest(target)!=h:
            raise ValueError('BLOCKED: M09A package corrupted: '+rel)
        dest=project/rel
        if dest.is_symlink() or (rel!='api/app.py' and (dest.exists() or rel in current)):
            raise ValueError('BLOCKED: new M09A target already exists: '+rel)
        if not dest.parent.is_dir() or dest.parent.is_symlink():
            raise ValueError('BLOCKED: target directory missing or symlinked: '+rel)
    if 'iot_adapter = DisabledESP32Adapter()' not in (project/'api/app.py').read_text(encoding='utf8'):
        raise ValueError('BLOCKED: physical adapter safety prerequisite missing')
    if 'app.include_router(scoped_v2_router)' not in (project/'api/app.py').read_text(encoding='utf8'):
        raise ValueError('BLOCKED: M07 scoped router missing')
    return manifest,current,payload

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--prior-evidence',type=Path,required=True)
    ap.add_argument('--real-model-evidence',type=Path,required=True)
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args()
    project=args.project.expanduser().resolve()
    manifest,current,payload=preflight(project,args.prior_evidence.resolve(),args.real_model_evidence.resolve())
    if args.dry_run:
        print('M09A PRE-INSTALL: PASS (project untouched)')
        print('SCOPE: research catalog only, no scoring, no inference, no physical or simulation commands')
        return 0
    backup=HERE/('BACKUP_BEFORE_M09A_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(project/'api/app.py',backup/'app.py')
    shutil.copy2(manifest,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(project/rel,(HERE/'payload'/rel).read_bytes())
            if rel!='api/app.py': created.append(rel)
        newmanifest=dict(current)
        newmanifest.update(payload)
        # Preserve all previous tracked entries. Rewriting is additive to M09A.
        lines=[f'{h}  {rel}' for rel,h in newmanifest.items()]
        atomic_write(manifest, ('\n'.join(lines)+'\n').encode('utf8'))
        check=read_manifest(manifest)
        if any(check.get(rel)!=digest(project/rel) or check[rel]!=h for rel,h in payload.items()):
            raise RuntimeError('M09A post-install hash mismatch')
        for rel,h in load(HERE/BASELINE).items():
            if rel!='api/app.py' and (check.get(rel)!=h or digest(project/rel)!=h):
                raise RuntimeError('M08 HF01 preservation mismatch: '+rel)
    except BaseException:
        atomic_write(project/'api/app.py',(backup/'app.py').read_bytes())
        for rel in created:(project/rel).unlink(missing_ok=True)
        atomic_write(manifest,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M09A CROP CATALOG RESEARCH PREVIEW: INSTALLED')
    print('CHANGED: api/app.py')
    print('CREATED: '+', '.join(rel for rel in FILES if rel!='api/app.py'))
    print('ROUTE: GET /api/v2/catalog/crops and /api/v2/catalog/crops/{crop_id}')
    print('SAFETY: default OFF, loopback-only, candidate crops not promoted into Rule2')
    print('BACKUP: '+str(backup))
    return 0
if __name__=='__main__':raise SystemExit(main())
