"""Fail-closed Step07 M09C source-checked installer. Safe defaults; no hardware."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
FILES=('api/catalog_v2.py','services/crop_rule2_readiness_m09c.py',
       'tests/test_gate04_rule2_readiness_m09c.py')
EXISTING='api/catalog_v2.py'

def digest(p:Path)->str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def load(p:Path)->dict:
    return json.loads(p.read_text(encoding='utf-8-sig'))

def read_manifest(p:Path)->dict:
    m={}
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        fields=line.split(None,1)
        if len(fields)!=2 or len(fields[0])!=64 or any(x not in '0123456789abcdefABCDEF' for x in fields[0]):
            raise ValueError('Invalid SHA256SUMS line')
        key=fields[1].strip().replace('\\','/')
        if (not key or key in m or key.startswith('/') or '..' in Path(key).parts
             or ':' in key or '\x00' in key):raise ValueError('Invalid/duplicate manifest path')
        m[key]=fields[0].lower()
    return m

def atomic_write(dst:Path, data:bytes)->None:
    if not dst.parent.is_dir() or dst.parent.is_symlink() or dst.is_symlink():
        raise ValueError('Unsafe write destination')
    with tempfile.NamedTemporaryFile(dir=dst.parent,prefix='._m09c_',delete=False) as out:
        tmp=Path(out.name)
        out.write(data);out.flush();os.fsync(out.fileno())
    try:os.replace(tmp,dst)
    finally:
        if tmp.exists():tmp.unlink()

def check_project(p:Path)->None:
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE' or not p.is_dir():
        raise ValueError('BLOCKED: only STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
    if p.is_symlink() or any(x.is_symlink() for x in p.parents if x.name in ('STEP07_ACTIVE','AgriSense_Unified_Integration_V2')):
        raise ValueError('BLOCKED: symlink project')

def preflight(project:Path, prior:Path, real:Path):
    check_project(project)
    win=load(prior);m=load(real)
    if (win.get('gate')!='GATE04_IMPLEMENTATION' or win.get('slice')!='M09B_DIRECT_FAO_RESEARCH_EVIDENCE_PREVIEW'
        or win.get('result')!='PASS' or win.get('static_passed') is not True or win.get('full_test_exit_code')!=0
        or win.get('pytest_passed',0)<538 or win.get('project_root')!=str(project)
        or win.get('new_recommendable_crops_activated') is not False
        or win.get('hardware_actuation_enabled') is not False):
        raise ValueError('BLOCKED: M09B Windows acceptance evidence invalid')
    if (m.get('gate')!='GATE04_IMPLEMENTATION' or m.get('slice')!='M09B_PRESERVED_M09A_REAL_MODELS'
        or m.get('result')!='PASS' or m.get('hardware_used') is not False
        or m.get('research_ledger_triggered_inference') is not False):
        raise ValueError('BLOCKED: M09B real-model evidence invalid')
    for crop in ('cucumber','tomato'):
        x=m.get('results',{}).get(crop,{})
        if not(x.get('status')=='PASS' and x.get('m08_status')=='blocked'
               and x.get('physical_command_sent') is False and x.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: real-model safety not preserved: '+crop)
    manifest=project/'SHA256SUMS.txt'
    if not manifest.is_file() or manifest.is_symlink():
        raise ValueError('BLOCKED: project manifest missing/unsafe')
    current=read_manifest(manifest)
    base=load(HERE/'EXPECTED_M09B_BASELINE_SHA256.json')
    patch=load(HERE/'M09C_PAYLOAD_SHA256.json')
    if set(patch)!=set(FILES) or not {'api/catalog_v2.py','rules/rule2_crop_suitability.py','iot/adapters.py'}<=set(base):
        raise ValueError('BLOCKED: patch inventory invalid')
    for rel,h in base.items():
        f=project/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=h or current.get(rel)!=h:
            raise ValueError('BLOCKED: M09B protected file drift: '+rel)
    for rel,h in patch.items():
        src=HERE/'payload'/rel;target=project/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=h or target.parent.is_symlink() or not target.parent.is_dir():
            raise ValueError('BLOCKED: missing/corrupt M09C payload: '+rel)
        if target.is_symlink() or (rel!=EXISTING and (target.exists() or rel in current)):
            raise ValueError('BLOCKED: M09C new destination already exists: '+rel)
    app=(project/'api/app.py').read_text(encoding='utf8')
    catalog=(project/'api/catalog_v2.py').read_text(encoding='utf8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
        or 'app.include_router(catalog_v2_router)' not in app
        or "os.getenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW') != '1'" not in catalog
        or "{'127.0.0.1','::1','testclient'}" not in catalog):
        raise ValueError('BLOCKED: route or device safeguards changed')
    return manifest,current,base,patch

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',required=True,type=Path)
    parser.add_argument('--prior-evidence',required=True,type=Path)
    parser.add_argument('--real-model-evidence',required=True,type=Path)
    parser.add_argument('--dry-run',action='store_true')
    a=parser.parse_args();p=a.project.expanduser().resolve()
    manifest,current,base,patch=preflight(p,a.prior_evidence.resolve(),a.real_model_evidence.resolve())
    if a.dry_run:
        print('M09C PRE-INSTALL: PASS (read-only)',flush=True)
        print('Changes: one existing read-only router, two new files, manifest. No Rule2/profile/IoT changes.',flush=True)
        return 0
    backup=HERE/('BACKUP_BEFORE_M09C_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(p/EXISTING,backup/'catalog_v2.py')
    shutil.copy2(manifest,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel!=EXISTING:created.append(rel)
        merged={**current,**patch}
        atomic_write(manifest,(''.join(f'{h}  {rel}\n' for rel,h in merged.items())).encode('utf8'))
        updated=read_manifest(manifest)
        for rel,h in patch.items():
            if digest(p/rel)!=h or updated.get(rel)!=h:raise ValueError('POST-INSTALL HASH FAILURE: '+rel)
        for rel,h in base.items():
            if rel!=EXISTING and (digest(p/rel)!=h or updated.get(rel)!=h):
                raise ValueError('PRIOR RELEASE PRESERVATION FAILURE: '+rel)
    except BaseException:
        atomic_write(p/EXISTING,(backup/'catalog_v2.py').read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic_write(manifest,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('M09C RULE2 READINESS PREVIEW: INSTALLED',flush=True)
    print('CHANGED: api/catalog_v2.py',flush=True)
    print('CREATED: services/crop_rule2_readiness_m09c.py, tests/test_gate04_rule2_readiness_m09c.py',flush=True)
    print('ROUTE: GET /api/v2/catalog/research/rule2-readiness (default OFF, loopback only)',flush=True)
    print('RULE2 SCORING/ACTIVE PROFILES/WEATHER/HARDWARE: UNCHANGED',flush=True)
    print('BACKUP: '+str(backup),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
