"""M09C Windows acceptance: source hashes, full suite, readiness safety."""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_M09C_INSTALL import HERE,digest,read_manifest,load,check_project

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    expected=load(HERE/'EXPECTED_M09B_BASELINE_SHA256.json');expected.update(load(HERE/'M09C_PAYLOAD_SHA256.json'))
    try:manifest=read_manifest(p/'SHA256SUMS.txt')
    except (OSError, ValueError):manifest={}
    checks={}
    for rel,h in expected.items():
        f=p/rel
        checks['file:'+rel]=f.is_file() and not f.is_symlink() and digest(f)==h
        checks['manifest:'+rel]=manifest.get(rel)==h
    api=(p/'api/catalog_v2.py').read_text(encoding='utf8')
    app=(p/'api/app.py').read_text(encoding='utf8')
    checks['api_guard_default_off']="os.getenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW') != '1'" in api
    checks['loopback_only']="{'127.0.0.1','::1','testclient'}" in api
    checks['no_physical_adapter']='iot_adapter = DisabledESP32Adapter()' in app
    checks['m09c_read_only_route']='@router.get(\'/research/rule2-readiness\')' in api
    checks['source_does_not_execute_rule2']='from rules.rule2_crop_suitability' not in (p/'services/crop_rule2_readiness_m09c.py').read_text(encoding='utf8')
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M09C_RULE2_RESEARCH_READINESS_CONTRACT',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),'project_root':str(p),
            'static_checks':checks,'static_passed':all(checks.values()),'full_test_exit_code':None,
            'pytest_passed':None,'pytest_skipped':None,'full_test_summary':'NOT_RUN',
            'new_recommendable_crops_activated':False,'verified_egypt_crop_thresholds':False,
            'production_multi_crop_ranking_implemented':False,'hardware_actuation_enabled':False}
    if report['static_passed']:
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M08_DECISION_PREVIEW','AGRISENSE_ENABLE_DEV_SCOPED_V2'):
            env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M09C FULL WINDOWS REGRESSION...',flush=True)
        proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],cwd=p,env=env,
                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',text=True)
        report['full_test_exit_code']=proc.returncode;report['full_test_summary']=proc.stdout[-14000:]
        print(report['full_test_summary'],flush=True)
        match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',proc.stdout)
        if match:report['pytest_passed']=int(match.group(1));report['pytest_skipped']=int(match.group(2) or 0)
    report['result']=('PASS' if report['static_passed'] and report['full_test_exit_code']==0
                      and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=552 else 'FAIL')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print('GATE04 M09C WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
