"""Read-only Gate05 G5A 10-case I/O capture, Windows PowerShell friendly.

Requires an accepted P6 source snapshot; stores *all* execution results outside
project and redirects initialization/history database paths to OS temporary dir.
No false gate-closure claim; Gate06 requires explicit user approval later.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BASENAME = "AgriSense_Gate05_G5A_TEN_CASES_INPUT_OUTPUT.zip"
EVIDENCE_NAME = "GATE05_G5A_WINDOWS_EVIDENCE.json"
INPUT_FILES = {
    "G5A_RUN_WINDOWS.py", "G5A_CASES_HTTP.py", "RUN_G5A_WINDOWS.ps1",
    "P2B_ACCEPTED_SOURCE_SHA256.json", "README_START_HERE_AR.md", "G5A_SCOPE_AND_LIMITS.md",
}


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def write_json(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sums(path):
    result={}
    for row in path.read_text(encoding='utf-8-sig').splitlines():
        if not row.strip():continue
        m=re.fullmatch(r'([0-9a-f]{64})  ([^\r\n]+)',row)
        if not m:raise ValueError('Malformed SHA256SUMS')
        digest,name=m.groups()
        part=Path(name)
        if not name or part.is_absolute() or '..' in part.parts or ':' in name or name in result:
            raise ValueError('Unsafe/duplicate SHA256SUMS')
        result[name]=digest
    return result


def kit_check():
    actual=sums(HERE/'KIT_SHA256SUMS.txt')
    if set(actual)!=INPUT_FILES:raise ValueError('G5A kit inventory mismatch')
    for name,expected in actual.items():
        p=HERE/name
        if p.is_symlink() or not p.is_file() or sha(p)!=expected:
            raise ValueError('G5A kit file corrupted: '+name)
    return len(actual)


def check_source(root, expected):
    if len(expected)!=292:raise ValueError('Expected 292 protected source hashes')
    # Original Step06 SHA256SUMS may predate M11/P1A/P2B; accepted P2B's
    # pinned manifest is authoritative for the 292 protected current files.
    if not (root/'SHA256SUMS.txt').is_file():raise ValueError('Source inventory missing')
    for rel,want in expected.items():
        file=root/rel
        if file.is_symlink() or not file.is_file() or sha(file)!=want:
            raise ValueError('Project source changed: '+rel)
    app=(root/'api/app.py').read_text(encoding='utf-8')
    if 'iot_adapter = DisabledESP32Adapter()' not in app:
        raise ValueError('Physical device guard changed')
    if not (root/'artifacts/metadata.json').is_file():
        raise ValueError('Real installed Windows metadata missing')
    if not (root/'examples/unified_10_workflow_requests.json').is_file():
        raise ValueError('Canonical 10 examples missing')
    return len(expected)


def db_snapshot(root):
    found={}
    for name in ('data','artifacts'):
        base=root/name
        if not base.is_dir():continue
        for p in base.rglob('*'):
            if p.is_file() and p.name.lower().endswith(('.db','.sqlite','.sqlite3','.db-wal','.db-shm','.sqlite3-wal','.sqlite3-shm','.sqlite-wal','.sqlite-shm')):
                found[str(p.relative_to(root))]=sha(p)
    return found


def assert_p6(file,root):
    d=read_json(file)
    if not(d.get('gate')=='GATE04_IMPLEMENTATION' and
           d.get('slice')=='P6_FORMAL_CLOSURE_READ_ONLY' and
           d.get('project_root')==str(root) and
           d.get('result')=='PASS_WITH_DECLARED_LIMITATIONS' and
           d.get('decision')=='CONDITIONAL_SOFTWARE_BASELINE_ACCEPTED_OPEN_LIMITATIONS' and
           d.get('source_sha_verified_files')==292 and
           d.get('evidence_files_checked')==12 and
           d.get('gate05_scoped_testing_can_begin') is True and
           d.get('unconditional_gate04_complete') is False and
           d.get('p6_project_source_modified') is False and
           d.get('p6_project_database_modified') is False):
        raise ValueError('Gate04 P6 baseline not accepted or mismatched')
    return d


def package(folder,archive):
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for p in sorted(folder.rglob('*')):
            if p.is_file():
                z.write(p,p.relative_to(folder).as_posix())
    with zipfile.ZipFile(archive) as z:
        for part in z.infolist():
            if z.read(part.filename) is None: raise ValueError('ZIP read failed')
    return sha(archive)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--p6-evidence',type=Path,required=True)
    ap.add_argument('--output-dir',type=Path,required=True)
    args=ap.parse_args()
    root=args.project.resolve()
    if root.name!='AgriSense_Unified_Integration_V2' or root.parent.name!='STEP07_ACTIVE' or root.is_symlink():
        raise ValueError('Expected installed project inside STEP07_ACTIVE')
    dest=args.output_dir.resolve()
    if dest!=HERE/'OUTPUT':raise ValueError('Output must be inside kit OUTPUT folder')
    if dest.exists():raise ValueError('G5A OUTPUT already exists; do not rerun or overwrite')
    print('[1/4] Verifying kit, P6 conditional acceptance, 292 pinned source files',flush=True)
    kit=kit_check()
    assert_p6(args.p6_evidence,root)
    expected=read_json(HERE/'P2B_ACCEPTED_SOURCE_SHA256.json')
    n=check_source(root,expected)
    before=db_snapshot(root)
    dest.mkdir(parents=True, exist_ok=False)
    artifact=dest/BASENAME
    evidence=dest/EVIDENCE_NAME
    result={
        'gate':'GATE05_ACCEPTANCE','slice':'G5A_TEN_CASE_ACTUAL_HTTP_INPUT_OUTPUT',
        'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'status':'FAIL','project_root':str(root),'prior_gate04_p6_conditional_acceptance':True,
        'pinned_source_count':n,'kit_sha_files_checked':kit,
        'weather_mode':'deterministic_injected_provider_shape_NOT_LIVE',
        'weather_live_p1b_only':True,
        'readings_are_example_simulation':True,
        'image_disease_inference_tested_in_this_run':False,
        'scoped_real_climate_tested_in_this_run':False,
        'hardware_used':False,'simulator_executed':False,'agronomic_approval':False,
        'gate05_complete':False,'gate06_authorized':False,'gate07_authorized':False,
        'project_source_unchanged':False,'project_database_unchanged':False,
        'ten_case_count':0,'ten_cases_passed':0,'ten_cases_failed':0,
        'child_exit_code':None,'output_zip':None,'output_zip_sha256':None,
        'error':None,
    }
    try:
        with tempfile.TemporaryDirectory(prefix='agrisense_gate05_g5a_') as tmp:
            env=os.environ.copy()
            for k in list(env):
                if k.startswith('AGRISENSE_ENABLE_') or k in ('AGRISENSE_DB_PATH','AGRISENSE_M11C_DB_PATH'):
                    env.pop(k,None)
            env.update({
                'AGRISENSE_ENABLE_DEV_SCOPED_V2':'1',
                'AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE':'1',
                'AGRISENSE_ENABLE_P2B_SENSOR_SCREEN':'1',
                'AGRISENSE_DB_PATH':str(Path(tmp)/'isolated_state.sqlite3'),
                'AGRISENSE_M11C_DB_PATH':str(Path(tmp)/'isolated_history.sqlite3'),
                'AGRISENSE_PROJECT_ROOT':str(root),
                'PYTHONDONTWRITEBYTECODE':'1',
                'PYTHONPATH':str(root)+os.pathsep+env.get('PYTHONPATH',''),
                'PYTEST_DISABLE_PLUGIN_AUTOLOAD':'1',
            })
            print('[2/4] Calling actual scoped HTTP API for 10 canonical example cases',flush=True)
            proc=subprocess.run([sys.executable,str(HERE/'G5A_CASES_HTTP.py'), '--out',str(Path(tmp)/'CASES')],
                       cwd=str(root),env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                       timeout=180)
            result['child_exit_code']=proc.returncode
            print(proc.stdout[-12000:],flush=True)
            case_dir=Path(tmp)/'CASES'
            if case_dir.is_dir():
                (case_dir/'G5A_EXECUTION_LOG.txt').write_text(proc.stdout,encoding='utf-8')
                case_file=case_dir/'G5A_CASES_ALL.json'
                if case_file.is_file():
                    data=read_json(case_file)
                    cases=data.get('cases',[])
                    result['ten_case_count']=len(cases)
                    result['ten_cases_passed']=sum(x.get('passed') is True for x in cases)
                    result['ten_cases_failed']=sum(x.get('passed') is False for x in cases)
                    result['all_case_http_responses_saved']=all((case_dir/'CASES'/f"{x['file_base']}_INPUT.json").is_file() and
                        (case_dir/'CASES'/f"{x['file_base']}_OUTPUT.json").is_file() for x in cases)
                else:result['error']='Case runner failed before saving all outputs'
                print('[3/4] Packaging full per-case requests, responses and HTML/Arabic report',flush=True)
                # This ZIP is the only file user needs to upload for review.
                result['output_zip_sha256']=package(case_dir,artifact)
                result['output_zip']=str(artifact)
            else:result['error']='Case runner created no output folder'
    except Exception as e:
        result['error']=f'{type(e).__name__}: {str(e)[:300]}'
        print('G5A run error:',result['error'],flush=True)
    finally:
        print('[4/4] Rechecking all protected source hashes and database fingerprints',flush=True)
        try:
            check_source(root,expected)
            result['project_source_unchanged']=True
        except Exception as exc:
            result['error']='source_hash_after: '+str(exc)[:250]
        result['project_database_unchanged']=(before==db_snapshot(root))
        result['status']='PASS' if all([
            result['project_source_unchanged'],result['project_database_unchanged'],
            result['ten_case_count']==10,result['ten_cases_passed']==10,
            result['ten_cases_failed']==0,result['child_exit_code']==0,
            result.get('all_case_http_responses_saved') is True,
            artifact.is_file(),
        ]) else 'FAIL'
        write_json(evidence,result)
        print('GATE05 G5A TEN-CASE INPUT/OUTPUT: '+result['status'],flush=True)
        print('OUTPUT_ZIP: '+str(artifact),flush=True)
        print('EVIDENCE: '+str(evidence),flush=True)
        print('GATE05_COMPLETE: FALSE — G5B, G5C and user review still required',flush=True)
        print('GATE06 / GATE07: NOT AUTHORIZED',flush=True)
    return 0 if result['status']=='PASS' else 1


if __name__=='__main__':raise SystemExit(main())
