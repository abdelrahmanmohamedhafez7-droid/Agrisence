"""AgriSense Gate05 G5C HF01: read-only reconciliation of omitted regression suite.

This runs only pytest suites. No original G5C capture/AI inference is repeated.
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
import zipfile

HERE = Path(__file__).resolve().parent
FILES = {
    'G5C_HF01_VERIFY.py', 'RUN_G5C_HF01_WINDOWS.ps1',
    'P2B_ACCEPTED_SOURCE_SHA256.json', 'G5C_HF01_REFERENCES.json',
    'README_START_HERE_AR.md', 'G5C_HF01_SCOPE_AND_LIMITS.md'
}

def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1<<20), b''):
            h.update(chunk)
    return h.hexdigest()

def load(path:Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def write_json(path:Path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def kit_check():
    checks={}
    for line in (HERE/'KIT_SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        match=re.fullmatch(r'([0-9a-f]{64})  ([^\\/]+)',line)
        if not match: raise ValueError('invalid KIT_SHA256SUMS entry')
        want,name=match.groups()
        if name in checks or name not in FILES: raise ValueError('unexpected KIT file '+name)
        p=HERE/name
        if not p.is_file() or p.is_symlink() or sha(p)!=want:
            raise ValueError('kit hash mismatch: '+name)
        checks[name]=want
    if set(checks)!=FILES: raise ValueError('incomplete kit manifest')
    return len(checks)

def source_check(root:Path):
    manifest=load(HERE/'P2B_ACCEPTED_SOURCE_SHA256.json')
    if len(manifest)!=292:raise ValueError('expected 292 pinned source files')
    for rel,want in manifest.items():
        name=Path(rel)
        if name.is_absolute() or '..' in name.parts or ':' in rel or '\\' in rel:
            raise ValueError('unsafe source path')
        p=root/name
        if not p.is_file() or p.is_symlink() or sha(p)!=want:
            raise ValueError('accepted source drift: '+rel)
    if 'iot_adapter = DisabledESP32Adapter()' not in (root/'api/app.py').read_text(encoding='utf-8'):
        raise ValueError('physical hardware disabled guard missing')
    if not (root/'artifacts/metadata.json').is_file():
        raise ValueError('existing model metadata missing')
    return len(manifest)

def db_snapshot(root:Path):
    result={}
    for dirname in ('data','artifacts'):
        folder=root/dirname
        if not folder.is_dir():continue
        for p in folder.rglob('*'):
            if p.is_file() and p.name.lower().endswith((
                '.sqlite','.sqlite3','.db','.sqlite3-wal','.sqlite3-shm',
                '.sqlite-wal','.sqlite-shm','.db-wal','.db-shm')):
                result[str(p.relative_to(root))]=sha(p)
    return result

def check_original(root:Path,p5:Path,g5c:Path,archive:Path):
    ref=load(HERE/'G5C_HF01_REFERENCES.json')
    for name,p in [('P5',p5),('G5C',g5c),('G5C_OUTPUT_ZIP',archive)]:
        if not p.is_file() or sha(p)!=ref[name]:
            raise ValueError(name+' accepted file missing or SHA256 mismatch')
    p5d=load(p5)
    prev=p5d.get('full_regression') or {}
    if (p5d.get('result')!='PASS' or p5d.get('project_root')!=str(root)
        or prev.get('passed')!=897 or prev.get('skipped')!=2
        or prev.get('exit_code')!=0 or not p5d.get('project_database_unchanged')):
        raise ValueError('P5 full regression evidence mismatch')
    g=load(g5c)
    if (g.get('status')!='NEEDS_REVIEW' or g.get('gate')!='GATE05_ACCEPTANCE'
        or g.get('full_regression',{}).get('passed')!=812
        or g.get('full_regression',{}).get('skipped')!=1
        or g.get('full_regression',{}).get('exit_code')!=0
        or g.get('g5c_cases',{}).get('passed')!=17
        or g.get('g5c_cases',{}).get('case_count')!=17
        or g.get('g5c_cases',{}).get('needs_review')!=0
        or g.get('output_zip_sha256')!=sha(archive)
        or not g.get('project_source_unchanged')
        or not g.get('project_database_unchanged')):
        raise ValueError('original G5C result differs from reviewed 17/17, 812/1 run')
    with zipfile.ZipFile(archive) as z:
        if z.testzip():raise ValueError('original G5C output ZIP corrupted')
        names=set(z.namelist())
        cases=json.loads(z.read('G5C_ALL_CASES_REVIEW.json'))
        if len(cases)!=17 or len({c.get('case_id') for c in cases})!=17:
            raise ValueError('original G5C 17 cases mismatch')
        for c in cases:
            id=c['case_id']
            if c.get('status')!='PASS' or not all(c.get('checks',{}).values()):
                raise ValueError('original G5C case not accepted '+id)
            for suf in ('_INPUT.json','_OUTPUT.json','_REVIEW.json'):
                if 'CASES/'+id+suf not in names:
                    raise ValueError('missing original case output '+id+suf)
    return {'original_case_count':len(cases),'original_regression':g['full_regression']}

def run_tests(root:Path, temp:Path, target:list[str]):
    temp.mkdir(parents=True, exist_ok=False)
    env=os.environ.copy()
    for name in list(env):
        if name.startswith('AGRISENSE_ENABLE_') or name in ('AGRISENSE_DB_PATH','AGRISENSE_M11C_DB_PATH'):
            env.pop(name,None)
    env['AGRISENSE_DB_PATH']=str(temp/'isolated_api.sqlite3')
    env['AGRISENSE_M11C_DB_PATH']=str(temp/'isolated_m11c.sqlite3')
    env['AGRISENSE_PROJECT_ROOT']=str(root)
    env['PYTHONDONTWRITEBYTECODE']='1'
    env['PYTHONPATH']=str(root)+os.pathsep+env.get('PYTHONPATH','')
    cmd=[sys.executable,'-m','pytest',*target,'-q','-rs','-p','no:cacheprovider']
    proc=subprocess.run(cmd,cwd=str(root),env=env,text=True,encoding='utf-8',errors='replace',
                        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
    summary=re.search(r'(\d+) passed(?:,\s*(\d+) skipped)?',proc.stdout)
    skip_lines=[line.strip() for line in proc.stdout.splitlines()
                if line.strip().startswith('SKIPPED ')]
    return {
        'target': target,
        'exit_code': proc.returncode,
        'passed': int(summary.group(1)) if summary else None,
        'skipped': int(summary.group(2) or 0) if summary else None,
        'skip_reason_lines': skip_lines,
    }, proc.stdout

def main():
    parser=argparse.ArgumentParser()
    for name in ('project','p5-evidence','g5c-evidence','g5c-archive','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    a=parser.parse_args();root=a.project.resolve();out=a.output.resolve()
    if (root.name!='AgriSense_Unified_Integration_V2' or
        root.parent.name!='STEP07_ACTIVE' or root.is_symlink() or not root.is_dir()):
        raise ValueError('unexpected project root')
    if out!=(HERE/'OUTPUT').resolve() or out.exists():
        raise ValueError('OUTPUT exists or is outside HF01 kit; do not rerun or overwrite')
    print('[1/4] Verifying HF01 kit, 292 accepted project source hashes, P5 and original G5C I/O',flush=True)
    k=kit_check(); count=source_check(root)
    orig=check_original(root,a.p5_evidence,a.g5c_evidence,a.g5c_archive)
    initial_db=db_snapshot(root)
    initial_files={str(p):sha(p) for p in [a.p5_evidence,a.g5c_evidence,a.g5c_archive]}
    out.mkdir(parents=True,exist_ok=False)
    evidence={
        'gate':'GATE05_ACCEPTANCE','slice':'G5C_HF01_MISSING_TESTS_DISEASE_REGRESSION_RECONCILIATION',
        'utc':datetime.now(timezone.utc).isoformat(),
        'status':'NEEDS_REVIEW',
        'root':str(root),'kit_files_verified':k,'source_sha_files_verified':count,
        'original_g5c_status':'NEEDS_REVIEW','original_g5c_cases_passed':17,
        'original_g5c_result_preserved':False,
        'original_run_regression':orig['original_regression'],
        'regression_command_original':'pytest tests -q',
        'regression_command_corrected':'pytest tests tests_disease -q -rs',
        'missing_tests_disease':None, 'full_regression_corrected':None,
        'source_unchanged':False,'project_db_unchanged':False,
        'agronomic_approval':False,'real_simulator_executed':False,'physical_hardware_used':False,
        'gate05_complete':False,'gate06_authorized':False,'gate07_authorized':False,
        'error':None
    }
    try:
        with tempfile.TemporaryDirectory(prefix='agrisense_g5c_hf01_') as t:
            base=Path(t)
            print('[2/4] Running omitted tests_disease suite in isolated DB',flush=True)
            missing,log=run_tests(root,base/'missing',['tests_disease'])
            (out/'G5C_HF01_MISSING_SUITE_LOG.txt').write_text(log,encoding='utf-8')
            print(log[-9000:],flush=True)
            evidence['missing_tests_disease']=missing
            print('[3/4] Running full correct regression: tests + tests_disease',flush=True)
            full,log=run_tests(root,base/'full',['tests','tests_disease'])
            (out/'G5C_HF01_FULL_REGRESSION_LOG.txt').write_text(log,encoding='utf-8')
            print(log[-9000:],flush=True)
            evidence['full_regression_corrected']=full
    except Exception as exc:
        evidence['error']=type(exc).__name__+': '+str(exc)[:500]
    finally:
        print('[4/4] Rechecking source, original evidence/ZIP and project DB preservation',flush=True)
        try:source_check(root);evidence['source_unchanged']=True
        except Exception as exc:evidence['error']='SOURCE_POSTCHECK: '+str(exc)[:350]
        evidence['project_db_unchanged']=db_snapshot(root)==initial_db
        evidence['original_g5c_result_preserved']=all(Path(p).is_file() and sha(Path(p))==h
                                                       for p,h in initial_files.items())
        m=evidence['missing_tests_disease'] or {}
        f=evidence['full_regression_corrected'] or {}
        evidence['status']='PASS' if (
            evidence['error'] is None and evidence['source_unchanged'] and
            evidence['project_db_unchanged'] and evidence['original_g5c_result_preserved'] and
            m.get('exit_code')==0 and m.get('passed')==85 and m.get('skipped')==1 and
            f.get('exit_code')==0 and f.get('passed')==897 and f.get('skipped')==2
        ) else 'NEEDS_REVIEW'
        write_json(out/'G5C_HF01_WINDOWS_EVIDENCE.json',evidence)
        report=(
            '# AgriSense — G5C HF01 Regression Reconciliation (Windows)\n\n'
            f"- Result: **{evidence['status']}**\n"
            '- Original G5C I/O: **17/17 PASS**, not rerun or overwritten.\n'
            '- Original G5C regression: **812 passed, 1 skipped** from `pytest tests -q`.\n'
            '- P5 accepted full regression: **897 passed, 2 skipped** from `pytest tests tests_disease`.\n'
            f"- Omitted `tests_disease`: **{m.get('passed')} passed, {m.get('skipped')} skipped**.\n"
            f"- Corrected full regression: **{f.get('passed')} passed, {f.get('skipped')} skipped**, exit {f.get('exit_code')}.\n"
            f"- Source unchanged: {evidence['source_unchanged']}; project DB unchanged: {evidence['project_db_unchanged']}.\n"
            f"- Original evidence/ZIP preserved: {evidence['original_g5c_result_preserved']}.\n"
            f"- Skipped tests: {f.get('skip_reason_lines',[])}.\n\n"
            '**Limitation:** PASS here reconciles a test collection omission only. It does not repair G5B Trace or Top-3, approve disease labels, validate agriculture, or close Gate05. No Gate06/07 authorization.\n'
        )
        (out/'G5C_HF01_REPORT_AR.md').write_text(report,encoding='utf-8')
        print('GATE05 G5C HF01 REGRESSION RECONCILIATION:',evidence['status'],flush=True)
        print('EVIDENCE:',out/'G5C_HF01_WINDOWS_EVIDENCE.json',flush=True)
        print('REPORT:',out/'G5C_HF01_REPORT_AR.md',flush=True)
    return 0 if evidence['status']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
