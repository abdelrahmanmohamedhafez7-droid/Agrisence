"""One-time, pinned P2B sensor-screen installer. No models/profiles/DB touched."""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,tempfile
from datetime import datetime,timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
CHANGED=('services/scoped_journey_bundle_m11a.py',)
CREATED=('services/crop_sensor_screen_p2b.py','tests/test_gate04_p2b_simple_sensor_screen.py')
FILES=CHANGED+CREATED

def digest(p:Path)->str:return hashlib.sha256(p.read_bytes()).hexdigest()
def obj(p:Path):return json.loads(p.read_text(encoding='utf8'))

def manifest(p:Path):
    result={}
    for line in p.read_text(encoding='utf8').splitlines():
        if not line.strip():continue
        s=line.split('  ',1)
        if (len(s)!=2 or len(s[0])!=64 or any(c not in '0123456789abcdef' for c in s[0].lower())):
            raise ValueError('BLOCKED: malformed project SHA256SUMS')
        rel=s[1].replace('\\','/')
        if not rel or rel in result or ':' in rel or rel.startswith('/') or '..' in Path(rel).parts:
            raise ValueError('BLOCKED: unsafe project manifest entry')
        result[rel]=s[0].lower()
    return result

def check_project(p:Path):
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE' or not p.is_dir() or p.is_symlink():
        raise ValueError('BLOCKED: expected STEP07_ACTIVE project')

def atomic(dest:Path,data:bytes):
    if dest.is_symlink() or not dest.parent.is_dir() or dest.parent.is_symlink():
        raise ValueError('BLOCKED: unsafe target '+str(dest))
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False,prefix='._p2b_') as fd:
            tmp=Path(fd.name);fd.write(data);fd.flush();os.fsync(fd.fileno())
        os.replace(tmp,dest)
    finally:
        if tmp and tmp.exists():tmp.unlink()

def check_kit():
    known={'GATE04_P2B_INSTALL.py','GATE04_P2B_ROLLBACK.py','GATE04_P2B_VERIFY_WINDOWS.py',
           'GATE04_P2B_SMOKE_WINDOWS.py','RUN_P2B_WINDOWS.ps1','README_START_HERE_AR.md',
           'P2B_SCOPE_AND_LIMITS.md','P1A_ACCEPTED_SOURCE_SHA256.json','P2B_PAYLOAD_SHA256.json',
           *('payload/'+x for x in FILES)}
    k=manifest(HERE/'KIT_SHA256SUMS.txt')
    if set(k)!=known:raise ValueError('BLOCKED: kit member inventory changed')
    for rel,sha in k.items():
        p=HERE/rel
        if not p.is_file() or p.is_symlink() or digest(p)!=sha:
            raise ValueError('BLOCKED: kit integrity mismatch '+rel)

def preflight(project:Path,p1a:Path,p1b:Path):
    check_project(project);check_kit()
    a,b=obj(p1a),obj(p1b)
    if not (a.get('slice')=='P1A_WEATHER_GRAPH_CONTRACT' and a.get('result')=='PASS'
            and a.get('static_passed') is True and a.get('full_test_exit_code')==0
            and a.get('pytest_passed',0)>=877 and a.get('project_root')==str(project)
            and a.get('new_crop_activated') is False and a.get('physical_hardware_enabled') is False):
        raise ValueError('BLOCKED: accepted P1A evidence invalid')
    if not (b.get('slice')=='P1B_LIVE_OPEN_METEO_SIX_JOURNEY_PROBE'
            and b.get('status')=='PASS' and b.get('prior_p1a_accepted') is True
            and b.get('all_six_http_journeys_tested') is True
            and b.get('live_external_weather_verified') is True
            and b.get('source_modified') is False and b.get('project_database_modified') is False
            and b.get('hardware_used') is False and b.get('real_open_meteo_fetch_calls',0)>=1):
        raise ValueError('BLOCKED: accepted P1B evidence invalid')
    expected=obj(HERE/'P1A_ACCEPTED_SOURCE_SHA256.json')
    payload=obj(HERE/'P2B_PAYLOAD_SHA256.json')
    if len(expected)!=290 or set(payload)!=set(FILES) or not all(k in expected for k in CHANGED):
        raise ValueError('BLOCKED: source manifest coverage changed')
    mf=project/'SHA256SUMS.txt'
    if mf.is_symlink() or not mf.is_file():raise ValueError('BLOCKED: SHA256SUMS missing')
    m=manifest(mf)
    for rel,sha in expected.items():
        f=project/rel
        if not f.is_file() or f.is_symlink() or digest(f)!=sha or m.get(rel)!=sha:
            raise ValueError('BLOCKED: accepted project source drift '+rel)
    for rel,sha in payload.items():
        source=HERE/'payload'/rel;dest=project/rel
        if not source.is_file() or source.is_symlink() or digest(source)!=sha:
            raise ValueError('BLOCKED: P2B payload corrupt '+rel)
        if dest.parent.is_symlink() or not dest.parent.is_dir() or dest.is_symlink():
            raise ValueError('BLOCKED: unsafe P2B destination '+rel)
        if rel in CREATED and (dest.exists() or rel in m):
            raise ValueError('BLOCKED: P2B already installed; do not run again')
    app=(project/'api/app.py').read_text(encoding='utf8')
    if 'iot_adapter = DisabledESP32Adapter()' not in app:
        raise ValueError('BLOCKED: physical hardware guard changed')
    return mf,m,expected,payload

def install(project:Path,p1a:Path,p1b:Path,dry_run:bool):
    mf,old,expected,payload=preflight(project,p1a,p1b)
    if dry_run:
        print('GATE04 P2B PRE-INSTALL: PASS (read-only; 290 accepted source files verified)')
        print('SCOPE: 1 existing composer + 2 new files; only opt-in research sensor screening')
        return 0
    backup=HERE/('BACKUP_BEFORE_P2B_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in CHANGED:
        dest=backup/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(project/rel,dest)
    shutil.copy2(mf,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic(project/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged={**old,**payload}
        atomic(mf,''.join(f'{sha}  {rel}\n' for rel,sha in sorted(merged.items())).encode('utf8'))
        final=manifest(mf)
        for rel,sha in {**expected,**payload}.items():
            want=payload.get(rel,sha)
            if final.get(rel)!=want or digest(project/rel)!=want:
                raise ValueError('BLOCKED: P2B post-install digest mismatch '+rel)
    except BaseException:
        for rel in CHANGED:atomic(project/rel,(backup/rel).read_bytes())
        for rel in created:(project/rel).unlink(missing_ok=True)
        atomic(mf,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 P2B SIMPLE SENSOR RESEARCH SCREEN: INSTALLED')
    print('CHANGED: '+', '.join(CHANGED))
    print('CREATED: '+', '.join(CREATED))
    print('DEFAULT OFF: AGRISENSE_ENABLE_P2B_SENSOR_SCREEN=1 enables local M11A display')
    print('No Rule2 threshold changes, crop activation, weather scoring, DB or hardware writes')
    print('BACKUP: '+str(backup))
    return 0

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',required=True,type=Path)
    p.add_argument('--p1a-evidence',required=True,type=Path)
    p.add_argument('--p1b-evidence',required=True,type=Path)
    p.add_argument('--dry-run',action='store_true')
    a=p.parse_args()
    return install(a.project.resolve(),a.p1a_evidence.resolve(),a.p1b_evidence.resolve(),a.dry_run)

if __name__=='__main__':raise SystemExit(main())
