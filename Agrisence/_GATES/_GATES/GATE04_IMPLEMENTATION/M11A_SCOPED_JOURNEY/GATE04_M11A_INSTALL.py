"""M11A SHA pinned, one-time protected installer; dry-run and backup."""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,tempfile
from datetime import datetime,timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
CHANGED='api/app.py'
CREATED=('api/scoped_journey_m11a.py','services/scoped_journey_bundle_m11a.py',
         'tests/test_gate04_journey_bundle_m11a.py')
FILES=(CHANGED,)+CREATED

def digest(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def read_json(path:Path):return json.loads(path.read_text(encoding='utf-8'))

def read_manifest(path:Path)->dict[str,str]:
    found={}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():continue
        parts=line.split('  ',1)
        if (len(parts)!=2 or len(parts[0])!=64
                or any(c not in '0123456789abcdefABCDEF' for c in parts[0])):
            raise ValueError('BLOCKED: malformed SHA256SUMS')
        rel=parts[1].replace('\\','/')
        if (not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts
                or rel in found):
            raise ValueError('BLOCKED: invalid manifest path')
        found[rel]=parts[0].lower()
    return found

def check_project(p:Path):
    if (p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE'
            or not p.is_dir() or p.is_symlink() or p.parent.is_symlink()):
        raise ValueError('BLOCKED: incorrect Step07 project root')

def atomic_write(dest:Path,data:bytes):
    if not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
        raise ValueError('BLOCKED: unsafe write path '+str(dest))
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='._m11a_',delete=False) as out:
            tmp=Path(out.name);out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(tmp,dest)
    finally:
        if tmp is not None and tmp.exists():tmp.unlink()

def preflight(p:Path,win_evidence:Path,real_evidence:Path):
    check_project(p)
    win=read_json(win_evidence);real=read_json(real_evidence)
    if not (win.get('gate')=='GATE04_IMPLEMENTATION'
            and win.get('slice')=='M10E_EXPLICIT_NOOP_LIFECYCLE_AUDIT'
            and win.get('result')=='PASS' and win.get('static_passed') is True
            and win.get('full_test_exit_code')==0 and win.get('pytest_passed',0)>=755
            and win.get('project_root')==str(p) and win.get('hardware_actuation_enabled') is False
            and win.get('real_simulator_execution_implemented') is False
            and win.get('agronomic_decision_history_implemented') is False):
        raise ValueError('BLOCKED: accepted M10E Windows evidence invalid')
    if not (real.get('gate')=='GATE04_IMPLEMENTATION'
            and real.get('slice')=='M10E_PRESERVED_REAL_MODELS_AND_TEMP_NOOP_AUDIT'
            and real.get('result')=='PASS' and real.get('real_model_artifacts') is True
            and real.get('m10e_temporary_lifecycle_audit_test_passed') is True
            and real.get('real_simulator_executed') is False
            and real.get('hardware_used') is False
            and real.get('database_written_in_project') is False):
        raise ValueError('BLOCKED: accepted M10E real-model evidence invalid')
    for crop in ('cucumber','tomato'):
        row=real.get('results',{}).get(crop,{})
        if not (row.get('status')=='PASS' and row.get('m08_status')=='blocked'
                and row.get('physical_command_sent') is False
                and row.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: real model safety evidence invalid for '+crop)
    prior=read_json(HERE/'EXPECTED_M10E_SHA256.json')
    new=read_json(HERE/'M11A_PAYLOAD_SHA256.json')
    if len(prior)<37 or set(new)!=set(FILES) or not prior.get(CHANGED):
        raise ValueError('BLOCKED: invalid source inventory')
    mf=p/'SHA256SUMS.txt'
    if not mf.is_file() or mf.is_symlink():raise ValueError('BLOCKED: manifest missing')
    manifest=read_manifest(mf)
    for rel,sha in prior.items():
        dest=p/rel
        if not dest.is_file() or dest.is_symlink() or digest(dest)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: accepted source or manifest drift '+rel)
    for rel,sha in new.items():
        src=HERE/'payload'/rel;dest=p/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=sha:
            raise ValueError('BLOCKED: damaged M11A payload '+rel)
        if not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
            raise ValueError('BLOCKED: unsafe destination '+rel)
        if rel in CREATED and (dest.exists() or rel in manifest):
            raise ValueError('BLOCKED: M11A already installed '+rel)
    app=(p/CHANGED).read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
            or 'app.include_router(scoped_lifecycle_audit_m10e_router)' not in app):
        raise ValueError('BLOCKED: current router or hardware guard drift')
    return mf,manifest,prior,new

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--prior-evidence',type=Path,required=True)
    ap.add_argument('--real-model-evidence',type=Path,required=True)
    ap.add_argument('--dry-run',action='store_true')
    a=ap.parse_args();p=a.project.resolve()
    mf,manifest,prior,new=preflight(p,a.prior_evidence.resolve(),a.real_model_evidence.resolve())
    if a.dry_run:
        print('M11A PRE-INSTALL: PASS (read-only)')
        print('SCOPE: one router + 2 modules + tests; V1, rules, models, crop profiles, databases unchanged')
        return 0
    backup=HERE/('BACKUP_BEFORE_M11A_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(p/CHANGED,backup/'app.py')
    shutil.copy2(mf,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged={**manifest,**new}
        atomic_write(mf,''.join(f'{v}  {k}\n' for k,v in sorted(merged.items())).encode('utf-8'))
        check=read_manifest(mf)
        if any(digest(p/rel)!=sha or check.get(rel)!=sha for rel,sha in new.items()):
            raise ValueError('BLOCKED: post-install M11A mismatch')
        if any(digest(p/rel)!=new.get(rel,sha) or check.get(rel)!=new.get(rel,sha)
               for rel,sha in prior.items()):
            raise ValueError('BLOCKED: protected source mismatch')
    except BaseException:
        atomic_write(p/CHANGED,(backup/'app.py').read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic_write(mf,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M11A SCOPED SIX-JOURNEY DECISION BUNDLE: INSTALLED')
    print('CHANGED: '+CHANGED)
    print('CREATED: '+', '.join(CREATED))
    print('ROUTE: POST /api/v2/workflow/scoped/decision-bundle (OFF by default, loopback only)')
    print('NO LEGACY GLOBAL CLIMATE; NO NEW CROP ACTIVATION; NO DEVICES/DB WRITE')
    print('BACKUP: '+str(backup))
    return 0
if __name__=='__main__':raise SystemExit(main())
