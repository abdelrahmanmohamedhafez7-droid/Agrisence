"""Strict, one-time, SHA-checked M10C local virtual-noop fixture installer."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
CHANGED='api/app.py'
CREATED=('api/scoped_virtual_fixture_m10c.py','services/virtual_fixture_m10c.py',
         'tests/test_gate04_virtual_fixture_m10c.py')
FILES=(CHANGED,)+CREATED


def read_json(p:Path):return json.loads(p.read_text(encoding='utf-8'))
def digest(p:Path):return hashlib.sha256(p.read_bytes()).hexdigest()

def read_manifest(p:Path):
    seen={}
    for ln in p.read_text(encoding='utf-8').splitlines():
        if not ln.strip():continue
        parts=ln.split('  ',1)
        if len(parts)!=2 or len(parts[0])!=64 or any(x not in '0123456789abcdefABCDEF' for x in parts[0]):
            raise ValueError('BLOCKED: invalid SHA256SUMS')
        rel=parts[1].replace('\\','/')
        if not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts or rel in seen:
            raise ValueError('BLOCKED: invalid manifest path')
        seen[rel]=parts[0].lower()
    return seen


def atomic(path:Path, data:bytes):
    if not path.parent.is_dir() or path.parent.is_symlink() or path.is_symlink():
        raise ValueError('BLOCKED: unsafe destination')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='._m10c_',delete=False) as f:
            temp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()


def check_project(p):
    if (p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE'
            or not p.is_dir() or p.is_symlink() or p.parent.is_symlink()):
        raise ValueError('BLOCKED: wrong STEP07 project root')


def preflight(project,win_file,real_file):
    check_project(project)
    win=read_json(win_file);real=read_json(real_file)
    if not (win.get('gate')=='GATE04_IMPLEMENTATION'
            and win.get('slice')=='M10B_NOOP_SIMULATION_ACK_PREVIEW'
            and win.get('result')=='PASS' and win.get('static_passed') is True
            and win.get('full_test_exit_code')==0 and win.get('pytest_passed',0)>=658
            and win.get('project_root')==str(project)
            and win.get('real_simulator_execution_implemented') is False
            and win.get('device_actuation_enabled') is False
            and win.get('database_writes_enabled') is False
            and win.get('new_crop_activated') is False):
        raise ValueError('BLOCKED: accepted M10B Windows evidence missing')
    if not (real.get('gate')=='GATE04_IMPLEMENTATION'
            and real.get('slice')=='M10B_PRESERVED_MODELS_AND_NOOP_ACK'
            and real.get('result')=='PASS' and real.get('real_model_artifacts') is True
            and real.get('m10b_noop_ack_test_passed') is True
            and real.get('hardware_used') is False
            and real.get('simulator_executed') is False
            and real.get('history_database_written_in_project') is False):
        raise ValueError('BLOCKED: accepted M10B model ACK evidence missing')
    for crop in ('cucumber','tomato'):
        row=real.get('results',{}).get(crop,{})
        if not (row.get('status')=='PASS' and row.get('m08_status')=='blocked'
                and row.get('physical_command_sent') is False
                and row.get('simulation_command_sent') is False):
            raise ValueError('BLOCKED: accepted '+crop+' safety evidence missing')
    manifest_path=project/'SHA256SUMS.txt'
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise ValueError('BLOCKED: missing manifest')
    manifest=read_manifest(manifest_path)
    prior=read_json(HERE/'EXPECTED_M10B_ACCEPTED_SHA256.json')
    payload=read_json(HERE/'M10C_PAYLOAD_SHA256.json')
    if len(prior)<25 or set(payload)!=set(FILES) or not prior.get(CHANGED):
        raise ValueError('BLOCKED: invalid expected inventory')
    if any(x in prior for x in CREATED):
        raise ValueError('BLOCKED: M10C target already present in expected inventory')
    for rel,sha in prior.items():
        file=project/rel
        if not file.is_file() or file.is_symlink() or digest(file)!=sha or manifest.get(rel)!=sha:
            raise ValueError('BLOCKED: protected baseline drift '+rel)
    for rel,sha in payload.items():
        source=HERE/'payload'/rel;target=project/rel
        if (not source.is_file() or source.is_symlink() or digest(source)!=sha
                or not target.parent.is_dir() or target.parent.is_symlink() or target.is_symlink()):
            raise ValueError('BLOCKED: M10C payload or path mismatch '+rel)
        if rel in CREATED and (target.exists() or rel in manifest):
            raise ValueError('BLOCKED: M10C already installed '+rel)
    app=(project/CHANGED).read_text(encoding='utf-8')
    source=(project/'api/scoped_simulation_ack_m10b.py').read_text(encoding='utf-8')
    if ('iot_adapter = DisabledESP32Adapter()' not in app
            or app.count('app.include_router(scoped_sim_ack_m10b_router)')!=1
            or 'app.include_router(scoped_virtual_fixture_m10c_router)' in app
            or "os.getenv('AGRISENSE_ENABLE_M10B_SIM_ACK') != '1'" not in source):
        raise ValueError('BLOCKED: unsafe M10B baseline or M10C already routed')
    return manifest_path,manifest,prior,payload


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--prior-evidence',type=Path,required=True)
    ap.add_argument('--real-model-evidence',type=Path,required=True)
    ap.add_argument('--dry-run',action='store_true')
    a=ap.parse_args();p=a.project.resolve()
    manifest_path,manifest,prior,payload=preflight(p,a.prior_evidence.resolve(),a.real_model_evidence.resolve())
    if a.dry_run:
        print('M10C PRE-INSTALL: PASS (read-only)',flush=True)
        print('SCOPE: 1 app router, 2 new modules, 1 test; no crop, model, command or DB changes',flush=True)
        return 0
    backup=HERE/('BACKUP_BEFORE_M10C_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f_UTC'))
    backup.mkdir(exist_ok=False)
    shutil.copy2(p/CHANGED,backup/'app.py')
    shutil.copy2(manifest_path,backup/'SHA256SUMS.txt')
    created=[]
    try:
        for rel in FILES:
            atomic(p/rel,(HERE/'payload'/rel).read_bytes())
            if rel in CREATED:created.append(rel)
        merged=dict(manifest);merged.update(payload)
        atomic(manifest_path,''.join(f'{sha}  {rel}\n' for rel,sha in sorted(merged.items())).encode('utf-8'))
        final=read_manifest(manifest_path)
        for rel,sha in payload.items():
            if digest(p/rel)!=sha or final.get(rel)!=sha:
                raise ValueError('BLOCKED: M10C post-install mismatch '+rel)
        for rel,sha in prior.items():
            if rel!=CHANGED and (digest(p/rel)!=sha or final.get(rel)!=sha):
                raise ValueError('BLOCKED: protected file drift '+rel)
    except BaseException:
        atomic(p/CHANGED,(backup/'app.py').read_bytes())
        for rel in created:(p/rel).unlink(missing_ok=True)
        atomic(manifest_path,(backup/'SHA256SUMS.txt').read_bytes())
        raise
    print('GATE04 M10C LOCAL VIRTUAL NOOP FIXTURE: INSTALLED',flush=True)
    print('CHANGED: api/app.py',flush=True)
    print('CREATED: '+', '.join(CREATED),flush=True)
    print('ENDPOINT: POST /api/v2/simulation/scoped/virtual-fixture/execute-noop',flush=True)
    print('SAFETY: local + opt-in, M10B correlated, no real simulator, hardware or persistence',flush=True)
    print('BACKUP: '+str(backup),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
