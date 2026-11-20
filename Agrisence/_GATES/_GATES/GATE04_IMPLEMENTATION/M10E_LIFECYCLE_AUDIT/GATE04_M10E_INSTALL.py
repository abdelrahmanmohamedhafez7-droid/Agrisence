"""One-time SHA-pinned installer for M10E no-op lifecycle audit (development only)."""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,tempfile
from datetime import datetime,timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
CHANGED='api/app.py'
CREATED=('api/scoped_lifecycle_audit_m10e.py','services/lifecycle_audit_m10e.py',
         'tests/test_gate04_lifecycle_audit_m10e.py')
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
        if not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts or rel in found:
            raise ValueError('BLOCKED: invalid manifest path')
        found[rel]=parts[0].lower()
    return found

def check_project(p:Path):
    if (p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE'
            or not p.is_dir() or p.is_symlink() or p.parent.is_symlink()):
        raise ValueError('BLOCKED: wrong Step07 project root')

def atomic_write(dest:Path,data:bytes):
    if not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
        raise ValueError('BLOCKED: unsafe write path '+str(dest))
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='._m10e_',delete=False) as out:
            tmp=Path(out.name);out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(tmp,dest)
    finally:
        if tmp is not None and tmp.exists():tmp.unlink()

def preflight(p:Path,win_evidence:Path,real_evidence:Path):
    check_project(p)
    win=read_json(win_evidence);real=read_json(real_evidence)
    if not (win.get('gate')=='GATE04_IMPLEMENTATION'
            and win.get('slice')=='M10D_HF01_SNAPSHOT_CADENCE_TEST_REPAIR'
            and win.get('result')=='PASS' and win.get('static_passed') is True
            and win.get('full_test_exit_code')==0 and win.get('pytest_passed',0)>=719
            and win.get('project_root')==str(p) and win.get('production_code_changed') is False
            and win.get('real_simulator_execution_implemented') is False
            and win.get('hardware_actuation_enabled') is False
            and win.get('database_writes_enabled') is False):
        raise ValueError('BLOCKED: accepted M10D HF01 Windows evidence invalid')
    if not (real.get('gate')=='GATE04_IMPLEMENTATION'
            and real.get('slice')=='M10D_PRESERVED_MODELS_AND_LIFECYCLE_PROJECTION'
            and real.get('result')=='PASS' and real.get('real_model_artifacts') is True
            and real.get('m10d_lifecycle_test_passed') is True
            and real.get('local_virtual_fixture_executed') is True
            and real.get('real_simulator_executed') is False
            and real.get('hardware_used') is False
            and real.get('database_written_in_project') is False):
        raise ValueError('BLOCKED: accepted M10D HF01 real-model evidence invalid')
    for crop in ('cucumber','tomato'):
        row=real.get('results',{}).get(crop,{})
        if not (row.get('status')=='PASS' and row.get('m08_status')=='blocked'
                and row.get('physical_command_sent') is False
                and row.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: preserved model safety evidence missing '+crop)
    prior=read_json(HERE/'EXPECTED_M10D_HF01_SHA256.json')
    new=read_json(HERE/'M10E_PAYLOAD_SHA256.json')
    if len(prior)<34 or set(new)!=set(FILES) or not prior.get(CHANGED):
        raise ValueError('BLOCKED: invalid expected source inventory')
    manifest_file=p/'SHA256SUMS.txt'
    if not manifest_file.is_file() or manifest_file.is_symlink():
        raise ValueError('BLOCKED: SHA256SUMS missing')
    manifest=read_manifest(manifest_file)
    for rel,sha in prior.items():
        dest=p/rel
        if not dest.is_file() or dest.is_symlink() or digest(dest)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: existing M10D HF01 source drift: '+rel)
    for rel,sha in new.items():
        src=HERE/'payload'/rel;dest=p/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=sha:
            raise ValueError('BLOCKED: M10E payload damaged: '+rel)
        if not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
            raise ValueError('BLOCKED: M10E destination unsafe: '+rel)
        if rel in CREATED and (dest.exists() or rel in manifest):
            raise ValueError('BLOCKED: M10E file already exists: '+rel)
    app=(p/CHANGED).read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
            or 'app.include_router(scoped_lifecycle_m10d_router)' not in app
            or 'app.include_router(scoped_history_m10a_router)' not in app):
        raise ValueError('BLOCKED: current router or IoT safety baseline mismatched')
    return manifest_file,manifest,prior,new

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--prior-evidence',type=Path,required=True)
    ap.add_argument('--real-model-evidence',type=Path,required=True)
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args()
    p=args.project.resolve()
    mf,current,prior,new=preflight(p,args.prior_evidence.resolve(),args.real_model_evidence.resolve())
    if args.dry_run:
        print('M10E PRE-INSTALL: PASS (read-only)',flush=True)
        print('SCOPE: one router, 2 new services/API + one test; existing M10A DB not touched',flush=True)
        return 0
    backup=HERE/('BACKUP_BEFORE_M10E_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(p/CHANGED,backup/'app.py');shutil.copy2(mf,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged={**current,**new}
        atomic_write(mf,''.join(f'{sha}  {rel}\n' for rel,sha in sorted(merged.items())).encode('utf-8'))
        after=read_manifest(mf)
        for rel,sha in new.items():
            if digest(p/rel)!=sha or after.get(rel)!=sha:
                raise ValueError('BLOCKED: M10E post-install mismatch '+rel)
        for rel,sha in prior.items():
            expect=new.get(rel,sha)
            if digest(p/rel)!=expect or after.get(rel)!=expect:
                raise ValueError('BLOCKED: protected source changed '+rel)
    except BaseException:
        atomic_write(p/CHANGED,(backup/'app.py').read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic_write(mf,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M10E NO-OP LIFECYCLE AUDIT: INSTALLED',flush=True)
    print('CHANGED: '+CHANGED,flush=True)
    print('CREATED: '+', '.join(CREATED),flush=True)
    print('ROUTES: POST /api/v2/history/scoped/lifecycle/{checkpoint,query}',flush=True)
    print('DB: NOT CREATED; separate opt-in M10E audit; no agricultural decisions/hardware',flush=True)
    print('BACKUP: '+str(backup),flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
