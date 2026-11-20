"""Post-install M03 full regression with precise patch integrity verification."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
CHANGED=('api/unified_workflow.py','services/weather_context.py','tests/test_gate04_weather_m03.py')


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    a=ap.parse_args()
    root=a.project.expanduser().resolve()
    checks={}
    if root.name!='AgriSense_Unified_Integration_V2' or root.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: project is not Step07')
    manifest=json.loads((HERE/'PAYLOAD_SHA256.json').read_text('utf-8'))
    sums=root/'SHA256SUMS.txt'
    checks['release_manifest_exists']=sums.is_file()
    entries={}
    if sums.is_file():
        for line in sums.read_text('utf-8').splitlines():
            if line.strip():
                h,rel=line.split(None,1)
                entries[rel.strip()]=h
    for rel in CHANGED:
        p=root/rel
        checks['file:'+rel]=p.is_file() and digest(p)==manifest.get(rel)
        checks['manifest:'+rel]=entries.get(rel)==manifest.get(rel)
    app=root/'api/app.py'
    checks['physical_disabled']=app.is_file() and 'iot_adapter = DisabledESP32Adapter()' in app.read_text('utf-8')
    out={'gate':'GATE04_IMPLEMENTATION','slice':'M03_WEATHER_ALL_SIX','project_root':str(root),
         'verified_at_utc':datetime.now(timezone.utc).isoformat(), 'static_checks':checks,
         'static_passed':all(checks.values()),'full_test_exit_code':None,
         'full_test_summary':'NOT_RUN', 'weather_auto_with_location_implemented':True,
         'weather_scoring_implemented':False, 'crop_catalog_implemented':False,
         'unified_decision_engine_implemented':False, 'real_hardware_enabled':False}
    if out['static_passed']:
        env=os.environ.copy()
        env['PYTHONDONTWRITEBYTECODE']='1'
        env['KERAS_BACKEND']='tensorflow'
        env.pop('AGRISENSE_ENABLE_DEV_SCOPED_V2',None)
        print('RUNNING COMPLETE REGRESSION ON WINDOWS...',flush=True)
        proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
                            cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        out['full_test_exit_code']=proc.returncode
        out['full_test_summary']=proc.stdout[-5000:]
        print(out['full_test_summary'],flush=True)
    else:
        print('BLOCKED: static integrity failed; tests not run')
    out['result']='PASS' if out['static_passed'] and out['full_test_exit_code']==0 else 'FAIL'
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M03 WEATHER:',out['result'])
    print('EVIDENCE:',a.output)
    return 0 if out['result']=='PASS' else 1

if __name__=='__main__':
    raise SystemExit(main())
