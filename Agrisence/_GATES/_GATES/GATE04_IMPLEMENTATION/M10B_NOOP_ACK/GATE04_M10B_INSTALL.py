"""Strict one-time M10B no-op ACK preview installer. Windows/stdlib only."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
CHANGED='api/app.py'
CREATED=('api/scoped_simulation_ack_m10b.py', 'services/simulation_ack_m10b.py',
         'tests/test_gate04_simulation_ack_m10b.py')
FILES=(CHANGED,)+CREATED


def read_json(p):return json.loads(p.read_text(encoding='utf-8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def read_manifest(path):
    seen={}
    for ln in path.read_text(encoding='utf-8').splitlines():
        if not ln.strip():continue
        parts=ln.split('  ',1)
        if len(parts)!=2 or len(parts[0])!=64 or any(x not in '0123456789abcdefABCDEF' for x in parts[0]):
            raise ValueError('BLOCKED: invalid SHA256SUMS')
        rel=parts[1].replace('\\','/')
        if not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts or rel in seen:
            raise ValueError('BLOCKED: invalid manifest path')
        seen[rel]=parts[0].lower()
    return seen


def atomic(path,data):
    if not path.parent.is_dir() or path.parent.is_symlink() or path.is_symlink():
        raise ValueError('BLOCKED: unsafe destination')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='._m10b_',delete=False) as f:
            temp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()


def expected_prior():
    prior=read_json(HERE/'EXPECTED_M09E_BASELINE_SHA256.json')
    prior.update(read_json(HERE/'EXPECTED_M10A_PAYLOAD_SHA256.json'))
    prior.update(read_json(HERE/'EXPECTED_M10A_HF01_PAYLOAD_SHA256.json'))
    return prior


def check_project(p):
    if (p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE'
            or not p.is_dir() or p.is_symlink() or p.parent.is_symlink()):
        raise ValueError('BLOCKED: expected STEP07_ACTIVE project')


def preflight(p,win_file,real_file):
    check_project(p)
    win=read_json(win_file);real=read_json(real_file)
    if not (win.get('gate')=='GATE04_IMPLEMENTATION'
        and win.get('slice')=='M10A_HF01_SQLITE_CONNECTION_CLOSE'
        and win.get('result')=='PASS' and win.get('static_passed') is True
        and win.get('full_test_exit_code')==0 and win.get('pytest_passed',0)>=623
        and win.get('project_root')==str(p)
        and win.get('safety_actuation_enabled') is False
        and win.get('original_irrigation_history_changed') is False
        and win.get('profile_data_changed') is False
        and win.get('hardware_used') is False
        and win.get('m10a_history_default_off') is True):
        raise ValueError('BLOCKED: M10A HF01 Windows acceptance missing')
    if not (real.get('gate')=='GATE04_IMPLEMENTATION'
        and real.get('slice')=='M10A_PRESERVED_MODELS_AND_TEMP_HISTORY'
        and real.get('result')=='PASS' and real.get('m10a_history_test_passed') is True
        and real.get('real_model_artifacts') is True
        and real.get('history_database_written_in_project') is False
        and real.get('m10a_history_triggered_model_inference') is False
        and real.get('hardware_used') is False):
        raise ValueError('BLOCKED: prior M10A real model/history smoke missing')
    for crop in ('cucumber','tomato'):
        one=real.get('results',{}).get(crop,{})
        if not (one.get('status')=='PASS' and one.get('m08_status')=='blocked'
                and one.get('physical_command_sent') is False
                and one.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: model guard changed '+crop)
    path=p/'SHA256SUMS.txt'
    if not path.is_file() or path.is_symlink():raise ValueError('BLOCKED: missing manifest')
    manifest=read_manifest(path)
    prior=expected_prior();payload=read_json(HERE/'M10B_PAYLOAD_SHA256.json')
    if len(prior)<25 or set(payload)!=set(FILES) or prior.get(CHANGED) is None:
        raise ValueError('BLOCKED: unexpected M10B file inventory')
    if any(x in prior for x in CREATED):raise ValueError('BLOCKED: M10B target not fresh')
    for rel,sha in prior.items():
        src=p/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: protected baseline mismatch '+rel)
    for rel,sha in payload.items():
        src=HERE/'payload'/rel;dest=p/rel
        if not src.is_file() or src.is_symlink() or digest(src)!=sha or not dest.parent.is_dir() or dest.parent.is_symlink() or dest.is_symlink():
            raise ValueError('BLOCKED: M10B payload or path invalid '+rel)
        if rel in CREATED and (dest.exists() or rel in manifest):
            raise ValueError('BLOCKED: M10B already installed '+rel)
    app=(p/CHANGED).read_text(encoding='utf-8')
    history=(p/'services/scoped_history_m10a.py').read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
        or app.count('app.include_router(scoped_history_m10a_router)')!=1
        or 'app.include_router(scoped_sim_ack_m10b_router)' in app
        or 'finally:\n        conn.close()' not in history):
        raise ValueError('BLOCKED: prior safety or M10B registration unexpected')
    return path,manifest,prior,payload


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',required=True,type=Path)
    ap.add_argument('--prior-evidence',required=True,type=Path)
    ap.add_argument('--real-model-evidence',required=True,type=Path)
    ap.add_argument('--dry-run',action='store_true')
    a=ap.parse_args();p=a.project.resolve()
    manifest_path,old,prior,payload=preflight(p,a.prior_evidence.resolve(),a.real_model_evidence.resolve())
    if a.dry_run:
        print('M10B PRE-INSTALL: PASS (read-only)',flush=True)
        print('SCOPE: one app router, two new no-op ACK modules and one new test; no simulator commands',flush=True)
        return 0
    backup=HERE/('BACKUP_BEFORE_M10B_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(p/CHANGED,backup/'app.py')
    shutil.copy2(manifest_path,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged=dict(old);merged.update(payload)
        atomic(manifest_path,''.join(f'{sha}  {rel}\n' for rel,sha in sorted(merged.items())).encode('utf-8'))
        actual=read_manifest(manifest_path)
        for rel,sha in payload.items():
            if actual.get(rel)!=sha or digest(p/rel)!=sha:raise ValueError('M10B install hash mismatch '+rel)
        for rel,sha in prior.items():
            if rel!=CHANGED and (digest(p/rel)!=sha or actual.get(rel)!=sha):
                raise ValueError('M10B protected file drift '+rel)
    except BaseException:
        atomic(p/CHANGED,(backup/'app.py').read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic(manifest_path,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M10B NO-OP SIMULATED ACK CONTRACT: INSTALLED',flush=True)
    print('CHANGED: api/app.py',flush=True)
    print('CREATED: '+', '.join(CREATED),flush=True)
    print('ENDPOINTS: /api/v2/simulation/scoped/{prepare,ack,query} (default OFF; loopback only)',flush=True)
    print('NO IRRIGATION CLEARANCE; NO SIMULATOR COMMAND; NO HARDWARE; NO PERSISTENCE',flush=True)
    print('BACKUP: '+str(backup),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
