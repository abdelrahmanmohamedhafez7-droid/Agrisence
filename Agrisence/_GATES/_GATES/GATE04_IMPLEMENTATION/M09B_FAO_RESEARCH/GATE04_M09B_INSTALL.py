"""M09B research-only additive installer, fail-closed on any changed M09A file."""
from __future__ import annotations
import argparse, json, hashlib, os, shutil, tempfile
from datetime import datetime,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
FILES=('api/catalog_v2.py','services/crop_requirements_m09b.py',
       'config/crop_requirements_m09b_research.json','tests/test_gate04_requirements_m09b.py')
def digest(p:Path)->str:return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p:Path):return json.loads(p.read_text(encoding='utf-8-sig'))
def read_manifest(p:Path)->dict:
    result={}
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        parts=line.split(None,1)
        if len(parts)!=2 or len(parts[0])!=64 or any(c not in '0123456789abcdefABCDEF' for c in parts[0]):
            raise ValueError('manifest invalid format')
        key=parts[1].strip().replace('\\','/')
        if not key or key in result:raise ValueError('manifest duplicate/empty path')
        result[key]=parts[0].lower()
    return result
def atomic_write(dst:Path,content:bytes):
    if not dst.parent.is_dir() or dst.parent.is_symlink() or dst.is_symlink():raise ValueError('Unsafe write destination')
    with tempfile.NamedTemporaryFile(dir=dst.parent,prefix='._m09b_',delete=False) as f:
        p=Path(f.name);f.write(content);f.flush();os.fsync(f.fileno())
    try:os.replace(p,dst)
    finally:
        if p.exists():p.unlink()
def preflight(project:Path,winpath:Path,realpath:Path):
    if project.name!='AgriSense_Unified_Integration_V2' or project.parent.name!='STEP07_ACTIVE' or not project.is_dir():
        raise ValueError('BLOCKED: project must be Step07 active release, not Step06')
    if not winpath.is_file() or not realpath.is_file():raise ValueError('BLOCKED: M09A evidence missing')
    win,real=load(winpath),load(realpath)
    if (win.get('gate')!='GATE04_IMPLEMENTATION' or win.get('slice')!='M09A_CROP_CATALOG_RESEARCH_PREVIEW'
            or win.get('result')!='PASS' or win.get('static_passed') is not True
            or win.get('full_test_exit_code')!=0 or not isinstance(win.get('pytest_passed'),int) or win['pytest_passed']<524
            or win.get('new_recommendable_crops_activated') is not False or win.get('physical_actuation_enabled') is not False):
        raise ValueError('BLOCKED: M09A Windows acceptance insufficient')
    if str(win.get('project_root','')).replace('\\','/').rstrip('/').casefold()!=str(project).replace('\\','/').rstrip('/').casefold():
        raise ValueError('BLOCKED: M09A evidence belongs to a different project')
    if real.get('gate')!='GATE04_IMPLEMENTATION' or real.get('slice')!='M09A_PRESERVED_M08_HF01_REAL_MODELS' or real.get('result')!='PASS' or real.get('hardware_used') is not False:
        raise ValueError('BLOCKED: M09A real-model evidence insufficient')
    for crop in ('cucumber','tomato'):
        x=real.get('results',{}).get(crop,{})
        if not (x.get('status')=='PASS' and x.get('m08_status')=='blocked' and x.get('physical_command_sent') is False and x.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: M09A real-model safety regression mismatch')
    manifest=project/'SHA256SUMS.txt'
    if manifest.is_symlink() or not manifest.is_file():raise ValueError('BLOCKED: project SHA256SUMS missing')
    prior=read_manifest(manifest)
    baseline,payload=load(HERE/'EXPECTED_M09A_BASELINE_SHA256.json'),load(HERE/'M09B_PAYLOAD_SHA256.json')
    if set(payload)!=set(FILES):raise ValueError('BLOCKED: payload inventory mismatch')
    for rel,h in baseline.items():
        f=project/rel
        if f.is_symlink() or not f.is_file() or digest(f)!=h or prior.get(rel)!=h:
            raise ValueError('BLOCKED: M09A protected source/manifest modified: '+rel)
    for rel,h in payload.items():
        src=HERE/'payload'/rel;target=project/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=h or not target.parent.is_dir() or target.parent.is_symlink():
            raise ValueError('BLOCKED: M09B package corrupted or target parent missing: '+rel)
        if target.is_symlink() or (rel!='api/catalog_v2.py' and (target.exists() or rel in prior)):
            raise ValueError('BLOCKED: M09B target already exists; refuse overwrite: '+rel)
    if 'iot_adapter = DisabledESP32Adapter()' not in (project/'api/app.py').read_text(encoding='utf8'):
        raise ValueError('BLOCKED: physical adapter prerequisite missing')
    if 'app.include_router(catalog_v2_router)' not in (project/'api/app.py').read_text(encoding='utf8'):
        raise ValueError('BLOCKED: M09A route missing')
    return manifest,prior,payload

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',required=True,type=Path)
    ap.add_argument('--prior-evidence',required=True,type=Path)
    ap.add_argument('--real-model-evidence',required=True,type=Path)
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args();p=args.project.expanduser().resolve()
    manifest,current,payload=preflight(p,args.prior_evidence.resolve(),args.real_model_evidence.resolve())
    if args.dry_run:
        print('M09B PRE-INSTALL CHECK: PASS (project untouched)')
        print('SCOPE: 1 existing route file, 3 new research files; no scoring or hardware')
        return 0
    backup=HERE/('BACKUP_BEFORE_M09B_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(p/'api/catalog_v2.py',backup/'catalog_v2.py')
    shutil.copy2(manifest,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel!='api/catalog_v2.py':created.append(rel)
        merged=dict(current);merged.update(payload)
        atomic_write(manifest,('\n'.join(f'{h}  {rel}' for rel,h in merged.items())+'\n').encode('utf-8'))
        refreshed=read_manifest(manifest)
        for rel,h in payload.items():
            if digest(p/rel)!=h or refreshed.get(rel)!=h:
                raise ValueError('POST-INSTALL CHECK FAILED: '+rel)
        for rel,h in load(HERE/'EXPECTED_M09A_BASELINE_SHA256.json').items():
            if rel!='api/catalog_v2.py' and (digest(p/rel)!=h or refreshed.get(rel)!=h):
                raise ValueError('M09A preservation failed: '+rel)
    except BaseException:
        atomic_write(p/'api/catalog_v2.py',(backup/'catalog_v2.py').read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic_write(manifest,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M09B FAO SOURCE EVIDENCE PREVIEW: INSTALLED')
    print('CHANGED: api/catalog_v2.py')
    print('CREATED: services/crop_requirements_m09b.py, config/crop_requirements_m09b_research.json, tests/test_gate04_requirements_m09b.py')
    print('ROUTES: GET /api/v2/catalog/research/requirements [and /{crop_id}]')
    print('SAFETY: M09A opt-in reused; local-only, read-only, no crop promoted, hardware disabled')
    print('BACKUP: '+str(backup))
    return 0
if __name__=='__main__':raise SystemExit(main())
