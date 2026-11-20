"""Deterministic weather + workflow contract regression, no external network."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_P1A_INSTALL import HERE,check_project,read_json

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    a=parser.parse_args();p=a.project.resolve();check_project(p)
    if a.output.exists():raise ValueError('BLOCKED: P1A weather smoke evidence already exists')
    env=os.environ.copy()
    for k in list(env):
        if k.startswith('AGRISENSE_ENABLE_M') or k in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_M11C_DB_PATH'):
            env.pop(k,None)
    env['PYTHONDONTWRITEBYTECODE']='1'
    selected=['tests/test_gate04_weather_p1a_contract.py','tests/test_gate04_weather_m03.py',
              'tests/test_unified_workflow_phase3.py','tests/test_gate04_journey_bundle_m11a.py']
    result=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider',*selected],
        cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
        encoding='utf8',errors='replace')
    print(result.stdout[-20000:],flush=True)
    summary=re.search(r'(\d+) passed(?:, (\d+) skipped)?',result.stdout)
    passed=int(summary.group(1)) if summary else 0
    report={
        'gate':'GATE04_IMPLEMENTATION','slice':'P1A_DETERMINISTIC_SIX_JOURNEY_WEATHER_SMOKE',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'selected_tests':selected,
        'pytest_passed':passed,'pytest_skipped':int(summary.group(2) or 0) if summary else None,
        'full_test_exit_code':result.returncode,
        'summary':result.stdout[-20000:],
        'external_weather_provider_live_called':False,
        'external_weather_live_verification_still_required':True,
        'external_weather_mocked_in_http_tests':True,
        'real_disease_models_run_in_this_smoke':False,
        'no_crop_scoring_approval':True,
        'hardware_used':False,
        'result':'PASS' if result.returncode==0 and passed>=22 else 'FAIL',
    }
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('GATE04 P1A SIX-JOURNEY WEATHER CONTRACT SMOKE: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
