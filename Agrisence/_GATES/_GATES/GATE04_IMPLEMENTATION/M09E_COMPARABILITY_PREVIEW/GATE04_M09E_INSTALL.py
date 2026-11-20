"""Controlled M09E additive installation after accepted M09D on STEP07_ACTIVE.

Fail closed on evidence/hash deviations, never touch models/Rule2/IoT data.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
FILES=('api/catalog_v2.py','services/crop_comparison_m09e.py','tests/test_gate04_comparison_m09e.py')
EXISTING='api/catalog_v2.py'


def digest(p:Path)->str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p:Path)->dict:
    return json.loads(p.read_text(encoding='utf-8-sig'))


def read_manifest(p:Path)->dict:
    m={}
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        a=line.split(None,1)
        if len(a)!=2 or len(a[0])!=64 or any(c not in '0123456789abcdefABCDEF' for c in a[0]):
            raise ValueError('Invalid manifest record')
        name=a[1].strip().replace('\\','/')
        if (not name or name.startswith('/') or ':' in name or '\x00' in name or '..' in Path(name).parts or name in m):
            raise ValueError('Unsafe or duplicate manifest path')
        m[name]=a[0].lower()
    return m


def atomic_write(dst:Path,data:bytes)->None:
    if dst.parent.is_symlink() or dst.is_symlink() or not dst.parent.is_dir():
        raise ValueError('Unsafe write destination')
    with tempfile.NamedTemporaryFile(dir=dst.parent,prefix='._m09e_',delete=False) as f:
        tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    try:os.replace(tmp,dst)
    finally:
        if tmp.exists():tmp.unlink()


def check_project(p:Path):
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE' or not p.is_dir():
        raise ValueError('BLOCKED: Step07 active only')
    if p.is_symlink() or p.parent.is_symlink():
        raise ValueError('BLOCKED: symlink path')


def preflight(p:Path,win_path:Path,real_path:Path):
    check_project(p)
    win=load(win_path);real=load(real_path)
    if (win.get('gate')!='GATE04_IMPLEMENTATION' or win.get('slice')!='M09D_EXISTING_PROFILE_PREPLANT_PREVIEW'
        or win.get('project_root')!=str(p) or win.get('result')!='PASS' or win.get('static_passed') is not True
        or win.get('full_test_exit_code')!=0 or win.get('pytest_passed',0)<574
        or win.get('new_recommendable_crops_activated') is not False
        or win.get('verified_egypt_crop_thresholds') is not False
        or win.get('production_multi_crop_ranking_implemented') is not False
        or win.get('hardware_actuation_enabled') is not False):
        raise ValueError('BLOCKED: M09D Windows evidence invalid')
    if (real.get('gate')!='GATE04_IMPLEMENTATION' or real.get('slice')!='M09D_PRESERVED_REAL_MODELS'
        or real.get('result')!='PASS' or real.get('hardware_used') is not False
        or real.get('m09d_preview_triggered_model_inference') is not False
        or real.get('real_model_artifacts') is not True or real.get('synthetic_input') is not True):
        raise ValueError('BLOCKED: M09D real-model evidence invalid')
    for crop in ('tomato','cucumber'):
        x=real.get('results',{}).get(crop,{})
        if not(x.get('status')=='PASS' and x.get('m08_status')=='blocked'
               and x.get('physical_command_sent') is False and x.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: M09D model safety not preserved: '+crop)
    manifest=p/'SHA256SUMS.txt'
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError('BLOCKED: release manifest not present')
    current=read_manifest(manifest)
    base=load(HERE/'EXPECTED_M09D_BASELINE_SHA256.json')
    patch=load(HERE/'M09E_PAYLOAD_SHA256.json')
    if set(patch)!=set(FILES) or not {
        'api/app.py','api/catalog_v2.py','services/preplant_candidate_m09d.py',
        'services/weather_context.py','rules/rule2_crop_suitability.py',
        'config/profiles_dynamic_draft.json','iot/adapters.py'
    } <= set(base):
        raise ValueError('BLOCKED: payload inventory invalid')
    for rel,h in base.items():
        f=p/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=h or current.get(rel)!=h:
            raise ValueError('BLOCKED: protected M09D source differs: '+rel)
    for rel,h in patch.items():
        src=HERE/'payload'/rel;dest=p/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=h or dest.parent.is_symlink() or not dest.parent.is_dir():
            raise ValueError('BLOCKED: M09E payload corrupt or destination missing: '+rel)
        if dest.is_symlink() or (rel!=EXISTING and (dest.exists() or rel in current)):
            raise ValueError('BLOCKED: destination already exists: '+rel)
    app=(p/'api/app.py').read_text(encoding='utf-8')
    api=(p/'api/catalog_v2.py').read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
        or 'app.include_router(catalog_v2_router)' not in app
        or "os.getenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW') != '1'" not in api
        or "{'127.0.0.1','::1','testclient'}" not in api):
        raise ValueError('BLOCKED: guarded routes or physical safety changed')
    if not (p/'config/core_component_registry.json').is_file():
        raise ValueError('BLOCKED: team component registry missing')
    return manifest,current,base,patch


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',required=True,type=Path)
    ap.add_argument('--prior-evidence',required=True,type=Path)
    ap.add_argument('--real-model-evidence',required=True,type=Path)
    ap.add_argument('--dry-run',action='store_true')
    a=ap.parse_args();p=a.project.resolve()
    manifest,current,base,patch=preflight(p,a.prior_evidence.resolve(),a.real_model_evidence.resolve())
    if a.dry_run:
        print('M09E PRE-INSTALL: PASS (read-only)',flush=True)
        print('SCOPE: one guarded router modified, new comparison service + tests; no profiles, Rule2, weights or actuators.',flush=True)
        return 0
    backup=HERE/('BACKUP_BEFORE_M09E_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(p/EXISTING,backup/'catalog_v2.py')
    shutil.copy2(manifest,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel!=EXISTING:created.append(rel)
        merged=dict(current);merged.update(patch)
        atomic_write(manifest,(''.join(f'{h}  {rel}\n' for rel,h in sorted(merged.items()))).encode('utf-8'))
        check=read_manifest(manifest)
        for rel,h in patch.items():
            if digest(p/rel)!=h or check.get(rel)!=h:raise ValueError('Postinstall hash mismatch: '+rel)
        for rel,h in base.items():
            if rel!=EXISTING and (digest(p/rel)!=h or check.get(rel)!=h):
                raise ValueError('Unchanged source drift: '+rel)
    except BaseException:
        atomic_write(p/EXISTING,(backup/'catalog_v2.py').read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic_write(manifest,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('M09E COMPARABILITY AND RANK GATE PREVIEW: INSTALLED',flush=True)
    print('CHANGED: api/catalog_v2.py',flush=True)
    print('CREATED: services/crop_comparison_m09e.py, tests/test_gate04_comparison_m09e.py',flush=True)
    print('ROUTE: POST /api/v2/catalog/research/preplant-comparison-preview (default OFF, loopback only)',flush=True)
    print('PRODUCTION RANKING/RESEARCH CROP ACTIVATION: NOT ENABLED',flush=True)
    print('BACKUP: '+str(backup),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
