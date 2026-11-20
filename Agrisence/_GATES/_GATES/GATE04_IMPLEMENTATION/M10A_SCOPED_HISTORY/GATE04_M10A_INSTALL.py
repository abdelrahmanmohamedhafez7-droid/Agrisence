"""Strict additive installation of M10A after accepted M09E. Windows PowerShell 5.1."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, tempfile
from datetime import datetime,timezone
from pathlib import Path
HERE = Path(__file__).resolve().parent
CHANGED='api/app.py'
CREATED=('api/scoped_history_m10a.py','services/scoped_history_m10a.py','tests/test_gate04_scoped_history_m10a.py')
FILES=(CHANGED,)+CREATED

def digest(p:Path)->str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def load(p:Path)->dict:
    return json.loads(p.read_text(encoding='utf-8-sig'))

def manifest_read(p:Path)->dict:
    m={}
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        a=line.split(None,1)
        if len(a)!=2 or len(a[0])!=64 or any(c not in '0123456789abcdefABCDEF' for c in a[0]):
            raise ValueError('Invalid SHA256SUMS record')
        name=a[1].strip().replace('\\','/')
        if not name or name.startswith('/') or ':' in name or '\x00' in name or '..' in Path(name).parts or name in m:
            raise ValueError('Unsafe manifest path')
        m[name]=a[0].lower()
    return m

def atomic_write(dest:Path,data:bytes)->None:
    if dest.is_symlink() or dest.parent.is_symlink() or not dest.parent.is_dir():
        raise ValueError('Unsafe write destination')
    with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='._m10a_',delete=False) as file:
        temp=Path(file.name);file.write(data);file.flush();os.fsync(file.fileno())
    try:os.replace(temp,dest)
    finally:
        if temp.exists():temp.unlink()

def check_project(p:Path)->None:
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE' or not p.is_dir():
        raise ValueError('BLOCKED: STEP07_ACTIVE project only')
    if p.is_symlink() or p.parent.is_symlink():
        raise ValueError('BLOCKED: symlink project')

def preflight(project:Path,prior:Path,real:Path):
    check_project(project)
    win=load(prior);smoke=load(real)
    if not (win.get('gate')=='GATE04_IMPLEMENTATION'
        and win.get('slice')=='M09E_COMPARABILITY_AND_RANK_GATE_PREVIEW'
        and win.get('result')=='PASS' and win.get('static_passed') is True
        and win.get('full_test_exit_code')==0 and win.get('pytest_passed',0)>=598
        and win.get('project_root')==str(project)
        and win.get('physical_actuation_enabled') is False
        and win.get('new_recommendable_crops_activated') is False
        and win.get('production_multi_crop_ranking_implemented') is False
        and win.get('verified_egypt_crop_thresholds') is False):
        raise ValueError('BLOCKED: M09E Windows acceptance missing')
    if not (smoke.get('gate')=='GATE04_IMPLEMENTATION'
        and smoke.get('slice')=='M09E_PRESERVED_REAL_MODELS'
        and smoke.get('result')=='PASS' and smoke.get('real_model_artifacts') is True
        and smoke.get('hardware_used') is False
        and smoke.get('synthetic_input') is True
        and smoke.get('m09e_rank_preview_triggered_inference') is False):
        raise ValueError('BLOCKED: M09E model smoke invalid')
    for crop in ('cucumber','tomato'):
        entry=smoke.get('results',{}).get(crop,{})
        if not (entry.get('status')=='PASS' and entry.get('m08_status')=='blocked'
                and entry.get('physical_command_sent') is False
                and entry.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: prior model guard drift '+crop)
    manifest=project/'SHA256SUMS.txt'
    if manifest.is_symlink() or not manifest.is_file():raise ValueError('BLOCKED: release manifest unavailable')
    seen=manifest_read(manifest)
    base=load(HERE/'EXPECTED_M09E_BASELINE_SHA256.json')
    target=load(HERE/'M10A_PAYLOAD_SHA256.json')
    if set(target)!=set(FILES) or len(base)<20 or set(target)&set(base)!={CHANGED}:
        # app.py is the only existing file; no other prior files can be overwritten.
        raise ValueError('BLOCKED: unexpected M10A inventory')
    for rel,expected in base.items():
        f=project/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=expected or seen.get(rel)!=expected:
            raise ValueError('BLOCKED: protected M09E file differs: '+rel)
    for rel,sha in target.items():
        src=HERE/'payload'/rel;dest=project/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=sha or dest.parent.is_symlink() or not dest.parent.is_dir():
            raise ValueError('BLOCKED: payload invalid or target folder missing '+rel)
        if dest.is_symlink() or (rel in CREATED and (dest.exists() or rel in seen)):
            raise ValueError('BLOCKED: existing M10A target '+rel)
    current=(project/CHANGED).read_text(encoding='utf-8')
    if current.count('app.include_router(catalog_v2_router)')!=1 or 'iot_adapter = DisabledESP32Adapter()' not in current:
        raise ValueError('BLOCKED: prior app registration or physical safety changed')
    if 'from api.scoped_history_m10a import router' in current:
        raise ValueError('BLOCKED: M10A previously installed')
    return manifest,seen,base,target

def main()->int:
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',required=True,type=Path)
    parser.add_argument('--prior-evidence',required=True,type=Path)
    parser.add_argument('--real-model-evidence',required=True,type=Path)
    parser.add_argument('--dry-run',action='store_true')
    args=parser.parse_args();project=args.project.resolve()
    manifest,seen,base,target=preflight(project,args.prior_evidence.resolve(),args.real_model_evidence.resolve())
    if args.dry_run:
        print('M10A PRE-INSTALL: PASS (project unchanged)',flush=True)
        print('SCOPE: 1 app router, 2 new source modules, 1 test; no Rule2/soil/model/IoT changes',flush=True)
        return 0
    backup=HERE/('BACKUP_BEFORE_M10A_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(project/CHANGED,backup/'app.py')
    shutil.copy2(manifest,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(project/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged=dict(seen);merged.update(target)
        atomic_write(manifest,''.join(f'{h}  {rel}\n' for rel,h in sorted(merged.items())).encode('utf-8'))
        parsed=manifest_read(manifest)
        for rel,sha in target.items():
            if digest(project/rel)!=sha or parsed.get(rel)!=sha:raise ValueError('Payload verification failed '+rel)
        for rel,sha in base.items():
            if rel!=CHANGED and (digest(project/rel)!=sha or parsed.get(rel)!=sha):
                raise ValueError('Protected file changed '+rel)
    except BaseException:
        atomic_write(project/CHANGED,(backup/'app.py').read_bytes())
        for rel in created:(project/rel).unlink(missing_ok=True)
        atomic_write(manifest,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M10A SCOPED HISTORY: INSTALLED',flush=True)
    print('CHANGED: api/app.py',flush=True)
    print('CREATED: api/scoped_history_m10a.py, services/scoped_history_m10a.py, tests/test_gate04_scoped_history_m10a.py',flush=True)
    print('HISTORY DB: not created by installation; explicit opt-in required',flush=True)
    print('NO RAW SENSOR VALUES, NO COMMANDS, NO MODEL/POLICY EXECUTION',flush=True)
    print('BACKUP: '+str(backup),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
