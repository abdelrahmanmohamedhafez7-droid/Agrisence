"""Strict one-time P1A install: pin P0 source, preserve previous milestones, back up and hash."""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,tempfile
from datetime import datetime,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
CHANGED=('services/weather_context.py','services/workflow_graph.py','config/workflow_graph.json')
CREATED=('tests/test_gate04_weather_p1a_contract.py',)
FILES=CHANGED+CREATED

def digest(p:Path):return hashlib.sha256(p.read_bytes()).hexdigest()
def read_json(p:Path):return json.loads(p.read_text(encoding='utf8'))

def read_manifest(p:Path):
    result={}
    for line in p.read_text(encoding='utf8').splitlines():
        parts=line.split('  ',1)
        if (len(parts)!=2 or len(parts[0])!=64 or
            any(ch not in '0123456789abcdef' for ch in parts[0].lower())):
            raise ValueError('BLOCKED: malformed SHA256SUMS')
        rel=parts[1].replace('\\','/')
        if not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts or rel in result:
            raise ValueError('BLOCKED: unsafe manifest entry')
        result[rel]=parts[0].lower()
    return result

def check_project(p:Path):
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE' or not p.is_dir() or p.is_symlink():
        raise ValueError('BLOCKED: wrong Step07 project')

def safe_atomic(dest:Path,data:bytes):
    if dest.is_symlink() or not dest.parent.is_dir() or dest.parent.is_symlink():
        raise ValueError('BLOCKED: unsafe destination '+str(dest))
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='._p1a_',delete=False) as fp:
            tmp=Path(fp.name);fp.write(data);fp.flush();os.fsync(fp.fileno())
        os.replace(tmp,dest)
    finally:
        if tmp and tmp.exists():tmp.unlink()

def kit_integrity():
    k=read_manifest(HERE/'KIT_SHA256SUMS.txt')
    if len(k)<10 or (set(x for x in k if x.startswith('payload/'))!=set('payload/'+x for x in FILES)):
        raise ValueError('BLOCKED: kit inventory mismatch')
    for rel,expected in k.items():
        f=HERE/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=expected:
            raise ValueError('BLOCKED: altered kit '+rel)

def preflight(project:Path,win:Path,real:Path):
    check_project(project);kit_integrity()
    a=read_json(win);b=read_json(real)
    if not (a.get('gate')=='GATE04_IMPLEMENTATION' and a.get('slice')=='M11C_SCOPED_ADVISORY_DECISION_HISTORY'
            and a.get('result')=='PASS' and a.get('full_test_exit_code')==0
            and a.get('pytest_passed',0)>=855 and a.get('project_root')==str(project)
            and a.get('hardware_actuation_enabled') is False):
        raise ValueError('BLOCKED: M11C accepted evidence invalid')
    if not (b.get('gate')=='GATE04_IMPLEMENTATION' and b.get('slice')=='M11D_READ_ONLY_REAL_DISEASE_WEIGHTS_SMOKE'
            and b.get('status')=='PASS' and b.get('prior_m11c_accepted') is True
            and b.get('real_disease_predictor_mocked') is False
            and b.get('no_project_source_changes') is True and b.get('no_project_db_writes') is True
            and all(b.get('results',{}).get(c,{}).get('result')=='PASS' for c in ('cucumber','tomato'))):
        raise ValueError('BLOCKED: M11D accepted evidence invalid')
    expected=read_json(HERE/'P0_ACCEPTED_SOURCE_SHA256.json')
    payload=read_json(HERE/'P1A_PAYLOAD_SHA256.json')
    if len(expected)!=289 or set(payload)!=set(FILES) or not all(x in expected for x in CHANGED):
        raise ValueError('BLOCKED: P0/P1A inventory invalid')
    manifest_path=project/'SHA256SUMS.txt'
    if manifest_path.is_symlink() or not manifest_path.is_file():raise ValueError('BLOCKED: project manifest missing')
    if digest(manifest_path)!=(HERE/'P0_ACCEPTED_MANIFEST_SHA256.txt').read_text().strip():
        raise ValueError('BLOCKED: P0 full manifest hash drift')
    manifest=read_manifest(manifest_path)
    for rel,sha in expected.items():
        f=project/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: P0 accepted source drift '+rel)
    for rel,sha in payload.items():
        f=HERE/'payload'/rel;d=project/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=sha:
            raise ValueError('BLOCKED: P1A payload corrupt '+rel)
        if not d.parent.is_dir() or d.parent.is_symlink() or d.is_symlink():
            raise ValueError('BLOCKED: unsafe P1A destination '+rel)
        if rel in CREATED and (d.exists() or rel in manifest):
            raise ValueError('BLOCKED: P1A already installed '+rel)
    if 'iot_adapter = DisabledESP32Adapter()' not in (project/'api/app.py').read_text(encoding='utf8'):
        raise ValueError('BLOCKED: existing physical guard changed')
    return manifest_path,manifest,expected,payload

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',required=True,type=Path)
    ap.add_argument('--m11c-evidence',required=True,type=Path)
    ap.add_argument('--m11d-evidence',required=True,type=Path)
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args();project=args.project.resolve()
    mf,old,expected,payload=preflight(project,args.m11c_evidence.resolve(),args.m11d_evidence.resolve())
    if args.dry_run:
        print('GATE04 P1A PRE-INSTALL: PASS (read-only; 289 accepted source files verified)')
        print('SCOPE: 3 weather/graph files + 1 test; no weights, profiles, rules, hardware or DB writes')
        return 0
    backup=HERE/('BACKUP_BEFORE_P1A_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in CHANGED:
        dest=backup/rel;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(project/rel,dest)
    shutil.copy2(mf,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            safe_atomic(project/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged={**old,**payload}
        safe_atomic(mf,''.join(f'{h}  {r}\n' for r,h in sorted(merged.items())).encode('utf8'))
        cur=read_manifest(mf)
        for rel,sha in expected.items():
            want=payload.get(rel,sha)
            if digest(project/rel)!=want or cur.get(rel)!=want:
                raise ValueError('BLOCKED: P1A source integrity post-install '+rel)
        for rel,sha in payload.items():
            if digest(project/rel)!=sha or cur.get(rel)!=sha:
                raise ValueError('BLOCKED: P1A payload integrity post-install '+rel)
    except BaseException:
        for rel in CHANGED:
            safe_atomic(project/rel,(backup/rel).read_bytes())
        for rel in created:
            (project/rel).unlink(missing_ok=True)
        safe_atomic(mf,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 P1A SIX-JOURNEY WEATHER CONTRACT: INSTALLED')
    print('CHANGED: '+', '.join(CHANGED))
    print('CREATED: '+', '.join(CREATED))
    print('SAFETY: no weather suitability scores, no planting clearance, no DB or hardware actions')
    print('BACKUP: '+str(backup))
    return 0

if __name__=='__main__':raise SystemExit(main())
