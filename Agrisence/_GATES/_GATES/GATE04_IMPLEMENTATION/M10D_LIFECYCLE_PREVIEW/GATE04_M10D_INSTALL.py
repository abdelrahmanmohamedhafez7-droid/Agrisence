"""M10D one-time SHA-pinned installer, never touches real devices/data/history."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHANGED = 'api/app.py'
CREATED = ('api/scoped_lifecycle_m10d.py','services/lifecycle_projection_m10d.py',
           'tests/test_gate04_lifecycle_m10d.py')
FILES = (CHANGED,) + CREATED


def read_json(path): return json.loads(path.read_text(encoding='utf-8'))
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_read(path):
    seen = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip(): continue
        parts = line.split('  ',1)
        if len(parts)!=2 or len(parts[0])!=64 or any(c not in '0123456789abcdefABCDEF' for c in parts[0]):
            raise ValueError('BLOCKED: malformed checksum manifest')
        rel=parts[1].replace('\\','/')
        if not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts or rel in seen:
            raise ValueError('BLOCKED: unsafe checksum manifest path')
        seen[rel]=parts[0].lower()
    return seen


def atomic_write(dest, data):
    if not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
        raise ValueError('BLOCKED: unsafe write destination')
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='._m10d_',delete=False) as stream:
            temp=Path(stream.name);stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(temp,dest)
    finally:
        if temp is not None and temp.exists():temp.unlink()


def check_project(p):
    if (p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE'
            or not p.is_dir() or p.is_symlink() or p.parent.is_symlink()):
        raise ValueError('BLOCKED: wrong Step07 project root')


def preflight(p, win_file, real_file):
    check_project(p)
    win=read_json(win_file);real=read_json(real_file)
    if not (win.get('gate')=='GATE04_IMPLEMENTATION'
            and win.get('slice')=='M10C_LOCAL_VIRTUAL_NOOP_FIXTURE'
            and win.get('result')=='PASS' and win.get('static_passed') is True
            and win.get('full_test_exit_code')==0
            and win.get('pytest_passed',0)>=685
            and win.get('project_root')==str(p)
            and win.get('real_simulator_execution_implemented') is False
            and win.get('local_virtual_fixture_only') is True
            and win.get('hardware_actuation_enabled') is False
            and win.get('database_writes_enabled') is False):
        raise ValueError('BLOCKED: accepted M10C Windows regression evidence invalid')
    if not (real.get('gate')=='GATE04_IMPLEMENTATION'
            and real.get('slice')=='M10C_PRESERVED_MODELS_AND_VIRTUAL_FIXTURE'
            and real.get('result')=='PASS'
            and real.get('real_model_artifacts') is True
            and real.get('local_virtual_fixture_executed') is True
            and real.get('real_simulator_executed') is False
            and real.get('hardware_used') is False
            and real.get('database_written_in_project') is False):
        raise ValueError('BLOCKED: accepted M10C real-model smoke evidence invalid')
    for crop in ('cucumber','tomato'):
        r=real.get('results',{}).get(crop,{})
        if not (r.get('status')=='PASS' and r.get('m08_status')=='blocked'
                and r.get('physical_command_sent') is False
                and r.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: accepted '+crop+' safety evidence absent')
    mf=p/'SHA256SUMS.txt'
    if not mf.is_file() or mf.is_symlink():raise ValueError('BLOCKED: manifest missing')
    current=manifest_read(mf)
    prior=read_json(HERE/'EXPECTED_M10C_ACCEPTED_SHA256.json')
    payload=read_json(HERE/'M10D_PAYLOAD_SHA256.json')
    if len(prior)<28 or set(payload)!=set(FILES) or not prior.get(CHANGED):
        raise ValueError('BLOCKED: invalid release inventory')
    if any(x in prior for x in CREATED):raise ValueError('BLOCKED: new files overlap M10C')
    for rel,sha in prior.items():
        target=p/rel
        if not target.is_file() or target.is_symlink() or digest(target)!=sha or current.get(rel)!=sha:
            raise ValueError('BLOCKED: protected M10C drift '+rel)
    for rel,sha in payload.items():
        source=HERE/'payload'/rel;dest=p/rel
        if (not source.is_file() or source.is_symlink() or digest(source)!=sha
                or not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink()):
            raise ValueError('BLOCKED: payload or destination mismatch '+rel)
        if rel in CREATED and (dest.exists() or rel in current):
            raise ValueError('BLOCKED: M10D target already installed '+rel)
    app=(p/CHANGED).read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
            or 'app.include_router(scoped_virtual_fixture_m10c_router)' not in app
            or 'app.include_router(scoped_sim_ack_m10b_router)' not in app):
        raise ValueError('BLOCKED: current routing or hardware safety baseline unexpected')
    return mf,current,prior,payload


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--prior-evidence',type=Path,required=True)
    parser.add_argument('--real-model-evidence',type=Path,required=True)
    parser.add_argument('--dry-run',action='store_true')
    args=parser.parse_args()
    p=args.project.resolve()
    mf,old,prior,new=preflight(p,args.prior_evidence,args.real_model_evidence)
    if args.dry_run:
        print('M10D PRE-INSTALL: PASS (read-only)',flush=True)
        print('SCOPE: one router changed, three new read-only files; no model/profile/DB writes or simulators',flush=True)
        return 0
    backup=HERE/('BACKUP_BEFORE_M10D_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(p/CHANGED,backup/'app.py')
    shutil.copy2(mf,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged={**old,**new}
        atomic_write(mf,''.join(f'{v}  {k}\n' for k,v in sorted(merged.items())).encode('utf-8'))
        final=manifest_read(mf)
        for rel,sha in new.items():
            if digest(p/rel)!=sha or final.get(rel)!=sha:
                raise ValueError('BLOCKED: M10D post-install hash mismatch '+rel)
        for rel,sha in prior.items():
            if rel!=CHANGED and (digest(p/rel)!=sha or final.get(rel)!=sha):
                raise ValueError('BLOCKED: protected file drift '+rel)
    except BaseException:
        atomic_write(p/CHANGED,(backup/'app.py').read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic_write(mf,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M10D NO-OP LIFECYCLE PROJECTION: INSTALLED',flush=True)
    print('CHANGED: '+CHANGED,flush=True)
    print('CREATED: '+', '.join(CREATED),flush=True)
    print('ROUTE: POST /api/v2/lifecycle/scoped/preview',flush=True)
    print('SAFETY: default OFF, local only, read-only, no irrigation or persistence',flush=True)
    print('BACKUP: '+str(backup),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
