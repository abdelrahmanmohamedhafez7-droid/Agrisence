"""P5 read-only lifecycle acceptance. Run from the accepted Step07 Windows project.
No component activation in the project: only temp pytest fixture sandboxes.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

HERE=Path(__file__).resolve().parent
SELF_FILES={'P5_LIFECYCLE_MATRIX_TESTS.py','P5_LIFECYCLE_VERIFY.py',
            'P2B_ACCEPTED_SOURCE_SHA256.json','RUN_P5_WINDOWS.ps1',
            'README_START_HERE_AR.md','P5_SCOPE_AND_LIMITS.md'}
SELECTED=(
    'tests/test_unified_release_phase5.py',
    'tests/test_core_lifecycle_unified.py',
    'tests/test_dynamic_profile_reload.py',
    'tests/test_dynamic_registry_crud.py',
    'tests/test_unified_dependency_guard.py',
    'tests/test_unified_profile_gate_phase5.py',
    'tests_disease/test_component_lifecycle_v1_5.py',
    'tests_disease/test_model_lifecycle_v1_3.py',
)

def sha(path:Path)->str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load_json(path:Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def parse_sha_file(path:Path)->dict[str,str]:
    out={}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        match=re.fullmatch(r'([0-9a-f]{64})  ([^\r\n]+)',line)
        if not match:raise RuntimeError('BLOCKED: malformed SHA256SUMS entry')
        hexhash,rel=match.groups();rel=rel.replace('\\','/')
        if (rel in out or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts
            or not rel):raise RuntimeError('BLOCKED: unsafe or repeated SHA256 path')
        out[rel]=hexhash
    return out

def check_kit():
    manifest=parse_sha_file(HERE/'KIT_SHA256SUMS.txt')
    if set(manifest)!=SELF_FILES:
        raise RuntimeError('BLOCKED: kit membership mismatch')
    for name,expected in manifest.items():
        path=HERE/name
        if path.is_symlink() or not path.is_file() or sha(path)!=expected:
            raise RuntimeError('BLOCKED: P5 kit SHA mismatch '+name)

def check_source(root:Path,expected:dict):
    if len(expected)!=292:raise RuntimeError('BLOCKED: expected 292 source hashes')
    project_manifest=parse_sha_file(root/'SHA256SUMS.txt')
    for rel,want in expected.items():
        p=root/rel
        if (p.is_symlink() or not p.is_file() or sha(p)!=want
            or project_manifest.get(rel)!=want):
            raise RuntimeError('BLOCKED: source drift '+rel)
    if 'iot_adapter = DisabledESP32Adapter()' not in (root/'api'/'app.py').read_text(encoding='utf-8'):
        raise RuntimeError('BLOCKED: physical IoT adapter not disabled')

def db_snapshot(root:Path):
    out={}
    for base in (root/'data',root/'artifacts'):
        if not base.is_dir():continue
        for p in base.rglob('*'):
            if p.is_file() and p.name.lower().endswith(('.sqlite','.sqlite3','.db','.db-wal','.db-shm','.sqlite3-wal','.sqlite3-shm')):
                out[str(p.relative_to(root))]=sha(p)
    return out

def registry_snapshot(root:Path):
    targets=['config/profiles_dynamic_draft.json','config/crop_models.json',
             'config/sensors_registry.json','config/core_component_registry.json',
             'component_registry.json','model_registry.json']
    return {name:sha(root/name) for name in targets}

def run_pytest(root:Path,files:list[str],env:dict):
    run=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider',*files],
             cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
             text=True,encoding='utf-8',errors='replace')
    print(run.stdout[-35000:],flush=True)
    matched=re.search(r'(\d+) passed(?:, (\d+) skipped)?',run.stdout)
    return {'exit_code':run.returncode,'passed':int(matched.group(1)) if matched else 0,
            'skipped':int(matched.group(2) or 0) if matched else 0,
            'output_tail':run.stdout[-32000:]}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--p4a-evidence',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args()
    root=a.project.resolve()
    if root.name!='AgriSense_Unified_Integration_V2' or root.parent.name!='STEP07_ACTIVE' or not root.is_dir() or root.is_symlink():
        raise RuntimeError('BLOCKED: unexpected Step07 project path')
    if a.output.absolute().parent!=HERE or a.output.exists():
        raise RuntimeError('BLOCKED: P5 output must be new inside kit directory')
    print('[1/5] Checking P5 kit and accepted P4A HF01 evidence',flush=True)
    check_kit()
    prior=load_json(a.p4a_evidence)
    full=prior.get('full_regression') or {};loop=prior.get('p4a_software_tests') or {}
    if not(prior.get('gate')=='GATE04_IMPLEMENTATION' and
        prior.get('slice')=='P4A_EXISTING_SOFTWARE_SIMULATION_LOOP_ACCEPTANCE' and
        prior.get('status')=='PASS' and prior.get('project_root')==str(root) and
        prior.get('source_files_pinned')==292 and
        full.get('exit_code')==0 and full.get('passed',0)>=897 and
        loop.get('exit_code')==0 and loop.get('passed')==26 and loop.get('skipped')==0 and
        prior.get('source_unchanged') is True and
        prior.get('project_database_unchanged') is True and
        prior.get('physical_hardware_enabled') is False and
        prior.get('actuator_command_executed') is False):
        raise RuntimeError('BLOCKED: P4A HF01 acceptance missing/invalid')
    print('[2/5] Checking 292 source SHA256, active registries, hardware OFF',flush=True)
    expected=load_json(HERE/'P2B_ACCEPTED_SOURCE_SHA256.json')
    check_source(root,expected)
    if not (root/'artifacts'/'metadata.json').is_file():
        raise RuntimeError('BLOCKED: real Windows model metadata not present')
    before_db=db_snapshot(root);before_reg=registry_snapshot(root)
    result={'gate':'GATE04_IMPLEMENTATION','slice':'P5_COMPONENT_LIFECYCLE_ACCEPTANCE',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'project_root':str(root),'prior_p4a_hf01_accepted':True,
        'source_files_pinned':len(expected), 'full_regression':None,
        'existing_lifecycle_tests':None,'p5_matrix_tests':None,
        'project_source_unchanged':False,'project_database_unchanged':False,
        'active_registries_unchanged':False,'physical_hardware_enabled':False,
        'new_crops_activated':False,'temporary_crud_only':True,
        'real_external_simulator_integration_verified':False,
        'agronomic_approval':False,'result':'FAIL'}
    try:
        with tempfile.TemporaryDirectory(prefix='agrisense_p5_lifecycle_') as tmp:
            env=os.environ.copy()
            for key in list(env):
                if key.startswith('AGRISENSE_ENABLE_') or key in ('AGRISENSE_DB_PATH','AGRISENSE_M11C_DB_PATH'):
                    env.pop(key,None)
            env['AGRISENSE_DB_PATH']=str(Path(tmp)/'app.sqlite3')
            env['AGRISENSE_M11C_DB_PATH']=str(Path(tmp)/'decision.sqlite3')
            env['PYTHONDONTWRITEBYTECODE']='1'
            env['PYTHONPATH']=str(root)+os.pathsep+env.get('PYTHONPATH','')
            env['AGRISENSE_PROJECT_ROOT']=str(root)
            print('[3/5] Re-running full accepted regression with temporary DB',flush=True)
            result['full_regression']=run_pytest(root,['tests','tests_disease'],env)
            print('[4/5] Running built-in lifecycle/registry/release safety tests',flush=True)
            result['existing_lifecycle_tests']=run_pytest(root,list(SELECTED),env)
            print('[5/5] Running independent P5 crop and release guard matrix',flush=True)
            result['p5_matrix_tests']=run_pytest(root,[str(HERE/'P5_LIFECYCLE_MATRIX_TESTS.py')],env)
    finally:
        try:check_source(root,expected);result['project_source_unchanged']=True
        except (OSError,ValueError,RuntimeError):result['project_source_unchanged']=False
        result['project_database_unchanged']=(before_db==db_snapshot(root))
        result['active_registries_unchanged']=(before_reg==registry_snapshot(root))
        full=result['full_regression'] or {}; built=result['existing_lifecycle_tests'] or {}; matrix=result['p5_matrix_tests'] or {}
        result['result']='PASS' if (
            result['project_source_unchanged'] and result['project_database_unchanged'] and
            result['active_registries_unchanged'] and
            full.get('exit_code')==0 and full.get('passed',0)>=897 and
            built.get('exit_code')==0 and built.get('passed',0)>=54 and built.get('skipped')==0 and
            matrix.get('exit_code')==0 and matrix.get('passed')==19 and matrix.get('skipped')==0
        ) else 'FAIL'
        a.output.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        print('GATE04 P5 COMPONENT LIFECYCLE ACCEPTANCE: '+result['result'],flush=True)
        print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if result['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
