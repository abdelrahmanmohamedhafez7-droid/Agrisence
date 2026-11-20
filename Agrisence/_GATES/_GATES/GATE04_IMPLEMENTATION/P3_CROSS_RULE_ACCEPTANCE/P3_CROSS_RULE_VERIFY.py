"""Read-only Gate04 P3 cross-rule acceptance (no installer)."""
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

HERE = Path(__file__).resolve().parent
EXPECTED_FILES = {'P3_CROSS_RULE_MATRIX_TESTS.py', 'P3_CROSS_RULE_VERIFY.py',
                  'P2B_ACCEPTED_SOURCE_SHA256.json','RUN_P3_WINDOWS.ps1',
                  'README_START_HERE_AR.md','P3_SCOPE_AND_LIMITS.md'}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8-sig'))


def hashes(path: Path) -> dict[str,str]:
    out={}
    for row in path.read_text(encoding='utf-8-sig').splitlines():
        if not row.strip(): continue
        parts=row.split('  ',1)
        if len(parts)!=2 or len(parts[0])!=64:
            raise ValueError('BLOCKED: malformed hash manifest')
        rel=parts[1].replace('\\','/')
        if (not rel or rel.startswith('/') or ':' in rel or '..' in Path(rel).parts or rel in out
            or not all(c in '0123456789abcdef' for c in parts[0].lower())):
            raise ValueError('BLOCKED: unsafe hash manifest')
        out[rel]=parts[0].lower()
    return out


def check_kit():
    m=hashes(HERE/'KIT_SHA256SUMS.txt')
    if set(m)!=EXPECTED_FILES: raise ValueError('BLOCKED: P3 kit files changed')
    for rel,expected in m.items():
        file=HERE/rel
        if file.is_symlink() or not file.is_file() or sha(file)!=expected:
            raise ValueError('BLOCKED: P3 kit SHA256 mismatch: '+rel)


def check_source(root:Path, expected:dict):
    m=hashes(root/'SHA256SUMS.txt')
    for rel,want in expected.items():
        p=root/rel
        if p.is_symlink() or not p.is_file() or sha(p)!=want or m.get(rel)!=want:
            raise ValueError('BLOCKED: installed P2B source drift: '+rel)
    app=(root/'api/app.py').read_text(encoding='utf-8')
    if 'iot_adapter = DisabledESP32Adapter()' not in app:
        raise ValueError('BLOCKED: hardware adapter guard changed')
    return True


def db_snapshot(root:Path):
    suffixes={'.sqlite','.sqlite3','.db','.sqlite3-wal','.sqlite3-shm','.db-wal','.db-shm'}
    out={}
    for p in (root/'data',root/'artifacts'):
        if not p.is_dir():continue
        for f in p.rglob('*'):
            if f.is_file() and (f.suffix.lower() in suffixes or '.sqlite' in f.name.lower()):
                out[str(f.relative_to(root))]=sha(f)
    return out


def run_tests(root:Path, args:list[str],env:dict):
    p=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider',*args],
                     cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                     text=True,encoding='utf-8',errors='replace')
    tail=p.stdout[-32000:]
    print(tail,flush=True)
    match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',p.stdout)
    return {'exit_code':p.returncode,'passed':int(match.group(1)) if match else 0,
            'skipped':int(match.group(2) or 0) if match else 0,'output_tail':tail}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--project',type=Path,required=True)
    p.add_argument('--p2b-evidence',type=Path,required=True)
    p.add_argument('--p2b-smoke',type=Path,required=True)
    p.add_argument('--p1b-evidence',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    root=a.project.resolve()
    if a.output.exists():raise ValueError('BLOCKED: P3 evidence already exists; do not overwrite')
    if not(root.is_dir() and root.name=='AgriSense_Unified_Integration_V2' and
           root.parent.name=='STEP07_ACTIVE' and not root.is_symlink()):
        raise ValueError('BLOCKED: wrong STEP07_ACTIVE project')
    print('[1/4] Checking P3 kit and accepted P2B/P1B evidence',flush=True)
    check_kit()
    e=read_json(a.p2b_evidence);s=read_json(a.p2b_smoke);w=read_json(a.p1b_evidence)
    if not(e.get('slice')=='P2B_SIMPLE_SENSOR_ONLY_RESEARCH_SCREEN' and
           e.get('result')=='PASS' and e.get('static_passed') is True and
           e.get('full_test_exit_code')==0 and e.get('pytest_passed',0)>=897 and
           e.get('project_root')==str(root) and e.get('hardware_enabled') is False and
           e.get('enabled_new_crops') is False):
        raise ValueError('BLOCKED: P2B regression evidence not accepted')
    if not(s.get('slice')=='P2B_SIMPLE_SENSOR_RESEARCH_HTTP_SMOKE' and
           s.get('result')=='PASS' and s.get('selected_tests_exit_code')==0 and
           s.get('pytest_passed',0)>=20):
        raise ValueError('BLOCKED: P2B HTTP evidence not accepted')
    if not(w.get('slice')=='P1B_LIVE_OPEN_METEO_SIX_JOURNEY_PROBE' and
           w.get('status')=='PASS' and w.get('all_six_http_journeys_tested') is True and
           w.get('live_external_weather_verified') is True):
        raise ValueError('BLOCKED: live external Weather evidence missing')
    expected=read_json(HERE/'P2B_ACCEPTED_SOURCE_SHA256.json')
    if len(expected)!=292:raise ValueError('BLOCKED: pinned P2B source count changed')
    print('[2/4] Verifying 292 pinned project source files and hardware OFF',flush=True)
    check_source(root,expected)
    if not (root/'artifacts'/'metadata.json').is_file():
        raise ValueError('BLOCKED: real Windows artifacts/metadata.json missing; cannot silently skip HTTP tests')
    before=db_snapshot(root)
    result={'gate':'GATE04_IMPLEMENTATION','slice':'P3_CROSS_RULE_SIX_JOURNEY_ACCEPTANCE',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),
            'project_root':str(root),'prior_p2b_accepted':True,
            'prior_p1b_live_accepted':True,'pinned_source_count':len(expected),
            'physical_adapter_disabled':True,
            'full_regression':None,'matrix_tests':None,
            'project_source_unchanged':False,'project_database_unchanged':False,
            'hardware_invoked':False,'new_crops_activated':False,
            'weather_mocked_in_p3_http':True,'live_weather_verified_separately_in_p1b':True,
            'agronomic_or_field_approval':False,'result':'FAIL'}
    try:
        with tempfile.TemporaryDirectory(prefix='agrisense_p3_decision_') as tmp:
            env=os.environ.copy()
            for key in list(env):
                if (key.startswith('AGRISENSE_ENABLE_') or key in ('AGRISENSE_M11C_DB_PATH','AGRISENSE_DB_PATH')):
                    env.pop(key,None)
            env['AGRISENSE_DB_PATH']=str(Path(tmp)/'p3_main.sqlite3')
            env['AGRISENSE_M11C_DB_PATH']=str(Path(tmp)/'decision_history_m11c.sqlite3')
            env['AGRISENSE_PROJECT_ROOT']=str(root)
            env['PYTHONDONTWRITEBYTECODE']='1'
            env['PYTHONPATH']=str(root)+os.pathsep+env.get('PYTHONPATH','')
            print('[3/4] Running full regression in temporary database isolation',flush=True)
            result['full_regression']=run_tests(root,['tests','tests_disease'],env)
            print('[4/4] Running P3 cross-rule six-journey matrix and HTTP tests',flush=True)
            result['matrix_tests']=run_tests(root,[str(HERE/'P3_CROSS_RULE_MATRIX_TESTS.py')],env)
    finally:
        result['project_source_unchanged']=True
        try:check_source(root,expected)
        except (ValueError,OSError):result['project_source_unchanged']=False
        result['project_database_unchanged']=before==db_snapshot(root)
        full=result.get('full_regression') or {}
        matrix=result.get('matrix_tests') or {}
        result['result']='PASS' if (result['project_source_unchanged'] and
          result['project_database_unchanged'] and full.get('exit_code')==0 and
          full.get('passed',0)>=897 and matrix.get('exit_code')==0 and
          matrix.get('passed')==24 and matrix.get('skipped')==0) else 'FAIL'
        a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print('GATE04 P3 CROSS-RULE SIX-JOURNEY ACCEPTANCE: '+result['result'],flush=True)
        print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if result['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
