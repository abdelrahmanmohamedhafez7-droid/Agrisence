"""Read-only P4A acceptance for EXISTING simulation-only software loop.

Reject unexpected code drift, isolate application database in OS TEMP, check
source and databases after tests, preserve all failure evidence. This does not
commission or integrate a real device/external crop simulator.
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
EXPECTED_FILES={
    'P4A_SOFTWARE_LOOP_TESTS.py', 'P4A_SOFTWARE_LOOP_VERIFY.py',
    'P2B_ACCEPTED_SOURCE_SHA256.json','RUN_P4A_WINDOWS.ps1',
    'README_START_HERE_AR.md','P4A_SCOPE_AND_LIMITS.md',
}


def sha(path:Path)->str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path:Path)->dict:
    return json.loads(path.read_text(encoding='utf-8-sig'))


def hashes(path:Path)->dict[str,str]:
    out={}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip(): continue
        parts=line.split('  ',1)
        if len(parts)!=2 or len(parts[0])!=64:
            raise ValueError('BLOCKED: bad SHA256 manifest')
        rel=parts[1].replace('\\','/')
        if (not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts
            or rel in out or not re.fullmatch('[0-9a-fA-F]{64}',parts[0])):
            raise ValueError('BLOCKED: unsafe SHA256 manifest')
        out[rel]=parts[0].lower()
    return out


def check_kit():
    manifest=hashes(HERE/'KIT_SHA256SUMS.txt')
    if set(manifest)!=EXPECTED_FILES:
        raise ValueError('BLOCKED: changed P4A kit manifest')
    for rel,expected in manifest.items():
        path=HERE/rel
        if path.is_symlink() or not path.is_file() or sha(path)!=expected:
            raise ValueError('BLOCKED: altered P4A kit file: '+rel)


def check_source(root:Path,expected:dict):
    manifest=hashes(root/'SHA256SUMS.txt')
    if len(expected)!=292:raise ValueError('BLOCKED: P2B baseline file count changed')
    for rel,want in expected.items():
        item=root/rel
        if item.is_symlink() or not item.is_file() or sha(item)!=want or manifest.get(rel)!=want:
            raise ValueError('BLOCKED: installed P2B source drift '+rel)
    app=(root/'api/app.py').read_text(encoding='utf-8')
    if 'iot_adapter = DisabledESP32Adapter()' not in app:
        raise ValueError('BLOCKED: physical adapter is no longer explicitly disabled')


def db_snapshot(root:Path):
    out={}
    for base in (root/'data',root/'artifacts'):
        if not base.is_dir():continue
        for file in base.rglob('*'):
            if not file.is_file():continue
            name=file.name.lower()
            if name.endswith(('.sqlite','.sqlite3','.db','.db-wal','.db-shm','.sqlite3-wal','.sqlite3-shm')):
                out[str(file.relative_to(root))]=sha(file)
    return out


def test(root:Path,loc:list[str],env:dict):
    run=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider',*loc],
                       cwd=root,env=env,stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',text=True)
    tail=run.stdout[-30000:]
    print(tail,flush=True)
    # NOTE: we require exit_code == 0, and exactly 26 P4A tests with no skips.
    match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',run.stdout)
    return {'exit_code':run.returncode,'passed':int(match.group(1)) if match else 0,
            'skipped':int(match.group(2) or 0) if match else 0,'output_tail':tail}


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--project',type=Path,required=True)
    cli.add_argument('--p3-evidence',type=Path,required=True)
    cli.add_argument('--output',type=Path,required=True)
    a=cli.parse_args()
    root=a.project.resolve()
    if (root.name!='AgriSense_Unified_Integration_V2' or
        root.parent.name!='STEP07_ACTIVE' or not root.is_dir() or root.is_symlink()):
        raise ValueError('BLOCKED: expected Step07 project location')
    if a.output.exists():raise ValueError('BLOCKED: P4A evidence exists; do not overwrite/re-run')
    print('[1/4] Verifying P4A kit and accepted P3 evidence',flush=True)
    check_kit()
    prior=read_json(a.p3_evidence)
    if not(prior.get('gate')=='GATE04_IMPLEMENTATION' and
           prior.get('slice')=='P3_CROSS_RULE_SIX_JOURNEY_ACCEPTANCE' and
           prior.get('result')=='PASS' and
           prior.get('project_root')==str(root) and
           prior.get('pinned_source_count')==292 and
           prior.get('full_regression',{}).get('exit_code')==0 and
           prior.get('full_regression',{}).get('passed',0)>=897 and
           prior.get('matrix_tests',{}).get('exit_code')==0 and
           prior.get('matrix_tests',{}).get('passed')==24 and
           prior.get('matrix_tests',{}).get('skipped')==0 and
           prior.get('project_source_unchanged') is True and
           prior.get('project_database_unchanged') is True and
           prior.get('hardware_invoked') is False):
        raise ValueError('BLOCKED: P3 Windows acceptance evidence missing/invalid')
    print('[2/4] Verifying 292 pinned P2B source hashes and disabled hardware',flush=True)
    expected=read_json(HERE/'P2B_ACCEPTED_SOURCE_SHA256.json')
    check_source(root,expected)
    if not (root/'artifacts'/'metadata.json').is_file():
        raise ValueError('BLOCKED: Windows model contract metadata missing')
    before=db_snapshot(root)
    result={
        'gate':'GATE04_IMPLEMENTATION',
        'slice':'P4A_EXISTING_SOFTWARE_SIMULATION_LOOP_ACCEPTANCE',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'project_root':str(root), 'prior_p3_accepted':True,
        'source_files_pinned':len(expected),'full_regression':None,
        'p4a_software_tests':None,'status':'FAIL',
        'source_unchanged':False,'project_database_unchanged':False,
        'simulation_adapter_called_by_test_driver_only':True,
        'production_simulator_ingestion_bridge_created':False,
        'external_simulator_executed':False,
        'agronomic_dynamics_simulated':False,
        'no_op_feedback_only':True,
        'live_weather_in_this_test':False,
        'live_weather_previously_accepted_p1b':True,
        'physical_hardware_enabled':False,
        'actuator_command_executed':False,
        'data_quality_and_sensor_units_field_validated':False,
        'new_crop_activated':False,
        'field_or_irrigation_approval':False,
    }
    try:
        with tempfile.TemporaryDirectory(prefix='agrisense_p4a_') as tmp:
            env=os.environ.copy()
            for key in list(env):
                if key.startswith('AGRISENSE_ENABLE_') or key in ('AGRISENSE_DB_PATH','AGRISENSE_M11C_DB_PATH'):
                    env.pop(key,None)
            env['AGRISENSE_DB_PATH']=str(Path(tmp)/'app.sqlite3')
            env['AGRISENSE_M11C_DB_PATH']=str(Path(tmp)/'decision.sqlite3')
            env['PYTHONDONTWRITEBYTECODE']='1'
            env['PYTHONPATH']=str(root)+os.pathsep+env.get('PYTHONPATH','')
            env['AGRISENSE_PROJECT_ROOT']=str(root)
            print('[3/4] Running accepted Windows full regression in isolated DB',flush=True)
            result['full_regression']=test(root,['tests','tests_disease'],env)
            print('[4/4] Running P4A real HTTP software loop and safety matrix',flush=True)
            result['p4a_software_tests']=test(root,[str(HERE/'P4A_SIMULATION_SOFTWARE_LOOP_TESTS.py')],env)
    finally:
        try:check_source(root,expected);result['source_unchanged']=True
        except (OSError,ValueError):result['source_unchanged']=False
        result['project_database_unchanged']=before==db_snapshot(root)
        full=result.get('full_regression') or {}
        matrix=result.get('p4a_software_tests') or {}
        result['status']='PASS' if (result['source_unchanged'] and
            result['project_database_unchanged'] and full.get('exit_code')==0 and
            full.get('passed',0)>=897 and matrix.get('exit_code')==0 and
            matrix.get('passed')==26 and matrix.get('skipped')==0) else 'FAIL'
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print('GATE04 P4A SOFTWARE LOOP ACCEPTANCE: '+result['status'],flush=True)
        print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if result['status']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
