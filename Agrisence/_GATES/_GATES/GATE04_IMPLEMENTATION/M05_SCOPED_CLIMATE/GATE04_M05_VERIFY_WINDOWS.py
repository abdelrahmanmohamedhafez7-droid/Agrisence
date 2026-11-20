"""Read-only M05 integrity check + full regression on Windows, with JSON evidence."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE=Path(__file__).resolve().parent
FILES=('api/scoped_v2.py','services/scoped_readings.py','services/scoped_climate.py','tests/test_gate04_scoped_inference_m05.py')

def digest(p:Path)->str:
    return sha256(p.read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args()
    project=args.project.expanduser().resolve()
    if project.name!='AgriSense_Unified_Integration_V2' or project.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: only STEP07_ACTIVE may be verified')
    payload=json.loads((HERE/'PAYLOAD_SHA256.json').read_text('utf-8'))
    entries={}
    manifest=project/'SHA256SUMS.txt'
    checks={'release_manifest_exists':manifest.is_file()}
    if manifest.is_file():
        for line in manifest.read_text(encoding='utf-8-sig').splitlines():
            if not line.strip():continue
            parts=line.split(None,1)
            if len(parts)!=2 or parts[1].strip() in entries:
                checks['release_manifest_well_formed']=False
                break
            entries[parts[1].strip()]=parts[0].lower()
    for rel in FILES:
        p=project/rel
        checks['file:'+rel]=p.is_file() and digest(p)==payload.get(rel)
        checks['manifest:'+rel]=entries.get(rel)==payload.get(rel)
    previous=json.loads((HERE/'PREVIOUS_M04_SHA256.json').read_text('utf-8'))
    for rel in ['api/app.py','api/unified_workflow.py','services/weather_context.py','services/decision_fusion.py']:
        p=project/rel
        checks['previous:'+rel]=p.is_file() and digest(p)==previous[rel] and entries.get(rel)==previous[rel]
    app=project/'api/app.py'
    checks['physical_adapter_disabled']=app.is_file() and 'iot_adapter = DisabledESP32Adapter()' in app.read_text('utf-8')
    output={
      'gate':'GATE04_IMPLEMENTATION','slice':'M05_SCOPED_CLIMATE_READ_ONLY',
      'project_root':str(project),'verified_at_utc':datetime.now(timezone.utc).isoformat(),
      'static_checks':checks,'static_passed':all(checks.values()),
      'full_test_exit_code':None,'full_test_summary':'NOT_RUN','pytest_passed':None,'pytest_skipped':None,
      'scoped_ingest_implemented':True,'scoped_climate_prediction_implemented':True,
      'scoped_inference_is_opt_in_and_loopback_only':True,
      'rule3_4_on_scoped_path_implemented':False,'scoped_decision_fusion_implemented':False,
      'crop_catalog_implemented':False,'weather_suitability_scoring_implemented':False,
      'physical_actuation_enabled':False, 'real_device_commissioned':False,
      'real_model_endpoint_smoke_checked':False,
    }
    if output['static_passed']:
        env=os.environ.copy()
        env['PYTHONDONTWRITEBYTECODE']='1'
        env['KERAS_BACKEND']='tensorflow'
        env.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2',None)
        print('RUNNING FULL WINDOWS REGRESSION...',flush=True)
        p=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
            cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        output['full_test_exit_code']=p.returncode
        output['full_test_summary']=p.stdout[-6500:]
        print(output['full_test_summary'],flush=True)
        match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',p.stdout)
        if match:
            output['pytest_passed']=int(match.group(1))
            output['pytest_skipped']=int(match.group(2) or 0)
    else:print('BLOCKED: package hashes failed; full regression NOT run')
    output['result']='PASS' if output['static_passed'] and output['full_test_exit_code']==0 else 'FAIL'
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M05 SCOPED CLIMATE:',output['result'])
    print('EVIDENCE:',args.output)
    return 0 if output['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
