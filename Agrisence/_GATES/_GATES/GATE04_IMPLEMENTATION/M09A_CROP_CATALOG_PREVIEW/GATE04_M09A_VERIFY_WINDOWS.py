"""M09A static integrity + entire Windows regression."""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from GATE04_M09A_INSTALL import digest,read_manifest,load,HERE,BASELINE,PAYLOAD

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args()
    project=args.project.resolve()
    if project.name!='AgriSense_Unified_Integration_V2' or project.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only STEP07_ACTIVE allowed')
    checks={}
    try: manifest=read_manifest(project/'SHA256SUMS.txt');checks['manifest_well_formed']=True
    except Exception:manifest={};checks['manifest_well_formed']=False
    expected=load(HERE/BASELINE)
    expected.update(load(HERE/PAYLOAD))
    for rel,h in expected.items():
        target=project/rel
        checks['file:'+rel]=target.is_file() and not target.is_symlink() and digest(target)==h
        checks['manifest:'+rel]=manifest.get(rel)==h
    app=(project/'api/app.py').read_text(encoding='utf8')
    checks['hardware_disabled']='iot_adapter = DisabledESP32Adapter()' in app
    checks['m08_policy_preserved']='app.include_router(scoped_v2_router)' in app
    checks['m09_catalog_registered']='app.include_router(catalog_v2_router)' in app
    route=(project/'api/catalog_v2.py').read_text(encoding='utf8')
    checks['m09_default_off']="os.getenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW') != '1'" in route
    checks['m09_loopback_only']="{'127.0.0.1','::1','testclient'}" in route
    report={
        'gate':'GATE04_IMPLEMENTATION','slice':'M09A_CROP_CATALOG_RESEARCH_PREVIEW',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),'project_root':str(project),
        'static_checks':checks,'static_passed':all(checks.values()),
        'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,'full_test_summary':'NOT_RUN',
        'new_recommendable_crops_activated':False,'crop_specific_thresholds_verified':False,
        'physical_actuation_enabled':False,
    }
    if report['static_passed']:
        env=os.environ.copy()
        env.pop('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW',None)
        env.pop('AGRISENSE_ENABLE_M08_DECISION_PREVIEW',None)
        env.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2',None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        env['KERAS_BACKEND']='tensorflow'
        print('RUNNING FULL M09A WINDOWS REGRESSION...',flush=True)
        run=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
                          cwd=project, env=env,stderr=subprocess.STDOUT,stdout=subprocess.PIPE,
                          text=True,encoding='utf8',errors='replace')
        report['full_test_exit_code']=run.returncode
        report['full_test_summary']=run.stdout[-12000:]
        print(report['full_test_summary'],flush=True)
        hit=re.search(r'(\d+) passed(?:, (\d+) skipped)?',run.stdout)
        if hit:
            report['pytest_passed']=int(hit.group(1))
            report['pytest_skipped']=int(hit.group(2) or 0)
    else:print('BLOCKED: M09A static integrity failed',flush=True)
    report['result']='PASS' if report['static_passed'] and report['full_test_exit_code']==0 and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=524 else 'FAIL'
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('GATE04 M09A WINDOWS REGRESSION:',report['result'])
    print('EVIDENCE:',args.output)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
