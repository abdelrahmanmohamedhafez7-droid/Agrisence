"""Gate04 M11C protected one-time installer; SHA-pinned accepted M11B and audit evidence."""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,tempfile
from datetime import datetime,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
CHANGED=('api/app.py',)
CREATED=('api/scoped_decision_history_m11c.py','services/decision_history_m11c.py','tests/test_gate04_decision_history_m11c.py')
FILES=CHANGED+CREATED

def digest(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def read_json(path:Path):return json.loads(path.read_text(encoding='utf-8'))

def read_manifest(path:Path)->dict[str,str]:
    found={}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():continue
        parts=line.split('  ',1)
        if (len(parts)!=2 or len(parts[0])!=64 or
                any(x not in '0123456789abcdefABCDEF' for x in parts[0])):
            raise ValueError('BLOCKED: malformed SHA256SUMS')
        rel=parts[1].replace('\\','/')
        if (not rel or rel.startswith('/') or ':' in rel or
                '..' in Path(rel).parts or rel in found):
            raise ValueError('BLOCKED: unsafe manifest entry')
        found[rel]=parts[0].lower()
    return found

def check_project(p:Path):
    if (p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE'
            or not p.is_dir() or p.is_symlink() or p.parent.is_symlink()):
        raise ValueError('BLOCKED: expected STEP07_ACTIVE project only')

def atomic_write(dest:Path,data:bytes):
    if not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
        raise ValueError('BLOCKED: unsafe destination '+str(dest))
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,prefix='._m11c_',delete=False) as out:
            tmp=Path(out.name);out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(tmp,dest)
    finally:
        if tmp and tmp.exists():tmp.unlink()

def check_kit_integrity():
    # Inspect immutable package member hashes before touching the user's project.
    inventory=read_manifest(HERE/'KIT_SHA256SUMS.txt')
    if len(inventory)<10:return False
    for rel,sha in inventory.items():
        if not rel.startswith(('payload/','EXPECTED_','M11C_','GATE04_','RUN_','README_')):
            return False
        target=HERE/rel
        if not target.is_file() or target.is_symlink() or digest(target)!=sha:
            return False
    return True

def preflight(p:Path,win_evidence:Path,real_evidence:Path):
    check_project(p)
    if not check_kit_integrity():raise ValueError('BLOCKED: damaged M11C kit')
    win=read_json(win_evidence);real=read_json(real_evidence)
    if not (win.get('gate')=='GATE04_IMPLEMENTATION'
        and win.get('slice')=='M11B_SCOPED_IMAGE_RULE5_FUSION'
        and win.get('result')=='PASS' and win.get('static_passed') is True
        and win.get('full_test_exit_code')==0 and win.get('pytest_passed',0)>=817
        and win.get('project_root')==str(p)
        and win.get('hardware_actuation_enabled') is False
        and win.get('disease_rule5_multipart_route_implemented') is True
        and win.get('real_disease_model_inference_verified') is False):
        raise ValueError('BLOCKED: accepted M11B Windows evidence invalid')
    if not (real.get('gate')=='GATE04_IMPLEMENTATION'
        and real.get('slice')=='M11B_PRESERVED_CLIMATE_AND_IMAGE_RULE5_HTTP'
        and real.get('result')=='PASS'
        and real.get('real_climate_model_artifacts_preserved') is True
        and real.get('image_decode_validator_and_rule5_tested_with_mock_predictor') is True
        and real.get('real_disease_model_weights_invoked') is False
        and real.get('existing_m11a_six_journeys_preserved') is True
        and real.get('hardware_used') is False
        and real.get('project_database_written') is False):
        raise ValueError('BLOCKED: accepted M11B real-model evidence invalid')
    for crop in ('cucumber','tomato'):
        row=real.get('results',{}).get(crop,{})
        if not (row.get('status')=='PASS'
            and row.get('physical_command_sent') is False
            and row.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: real-model safety evidence invalid for '+crop)
    prior=read_json(HERE/'EXPECTED_M11B_SHA256.json')
    new=read_json(HERE/'M11C_PAYLOAD_SHA256.json')
    if len(prior)<42 or set(new)!=set(FILES) or not all(rel in prior for rel in CHANGED):
        raise ValueError('BLOCKED: incorrect M11C inventory')
    mf=p/'SHA256SUMS.txt'
    if not mf.is_file() or mf.is_symlink():raise ValueError('BLOCKED: manifest missing')
    manifest=read_manifest(mf)
    for rel,sha in prior.items():
        target=p/rel
        if not target.is_file() or target.is_symlink() or digest(target)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: accepted M11B baseline drift '+rel)
    for rel,sha in new.items():
        src=HERE/'payload'/rel;dest=p/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=sha:
            raise ValueError('BLOCKED: damaged M11C payload '+rel)
        if not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
            raise ValueError('BLOCKED: unsafe destination '+rel)
        if rel in CREATED and (dest.exists() or rel in manifest):
            raise ValueError('BLOCKED: M11C already installed '+rel)
    app=(p/'api/app.py').read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app or
        'app.include_router(scoped_journey_m11a_router)' not in app or
        'app.include_router(scoped_journey_disease_m11b_router)' not in app):
        raise ValueError('BLOCKED: existing router or hardware guard drift')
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
        print('M11C PRE-INSTALL: PASS (read-only)')
        print('SCOPE: one router + 3 new files; existing rules/models/crops/databases untouched')
        return 0
    backup=HERE/('BACKUP_BEFORE_M11C_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    for rel in CHANGED:
        d=backup/rel;d.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p/rel,d)
    shutil.copy2(mf,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic_write(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged={**manifest,**new}
        atomic_write(mf,''.join(f'{h}  {k}\n' for k,h in sorted(merged.items())).encode('utf-8'))
        check=read_manifest(mf)
        if any(digest(p/rel)!=h or check.get(rel)!=h for rel,h in new.items()):
            raise ValueError('BLOCKED: M11C installation corruption')
        if any(digest(p/rel)!=new.get(rel,h) or check.get(rel)!=new.get(rel,h)
               for rel,h in prior.items()):
            raise ValueError('BLOCKED: protected source changed during installation')
    except BaseException:
        for rel in CHANGED:atomic_write(p/rel,(backup/rel).read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic_write(mf,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M11C ADVISORY DECISION HISTORY: INSTALLED')
    print('CHANGED: '+', '.join(CHANGED))
    print('CREATED: '+', '.join(CREATED))
    print('ROUTES: /api/v2/history/scoped/decisions/{record,record-with-image,query} (OFF; loopback only)')
    print('DB: not created during install; opt-in separate SQLite, metadata-only, no actuation')
    print('BACKUP: '+str(backup))
    return 0
if __name__=='__main__':raise SystemExit(main())
