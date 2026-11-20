"""M09B Windows full test regression and research source manifest verification."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
from GATE04_M09B_INSTALL import digest,read_manifest,load,HERE

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',required=True,type=Path);ap.add_argument('--output',required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':raise SystemExit('BLOCKED: Step07 only')
    checks={}
    try:man=read_manifest(p/'SHA256SUMS.txt');checks['release_manifest_valid']=True
    except Exception:man={};checks['release_manifest_valid']=False
    expected=load(HERE/'EXPECTED_M09A_BASELINE_SHA256.json');expected.update(load(HERE/'M09B_PAYLOAD_SHA256.json'))
    for rel,h in expected.items():
        f=p/rel
        checks['file:'+rel]=f.is_file() and not f.is_symlink() and digest(f)==h
        checks['manifest:'+rel]=man.get(rel)==h
    app=(p/'api/app.py').read_text(encoding='utf8')
    api=(p/'api/catalog_v2.py').read_text(encoding='utf8')
    checks['physical_adapter_still_disabled']='iot_adapter = DisabledESP32Adapter()' in app
    checks['m09a_router_registered']='app.include_router(catalog_v2_router)' in app
    checks['m09a_default_off']="os.getenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW') != '1'" in api
    checks['m09a_local_only']="{'127.0.0.1','::1','testclient'}" in api
    checks['no_rule2_import_in_m09b']='from rules.rule2_crop_suitability' not in (p/'services/crop_requirements_m09b.py').read_text(encoding='utf8')
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M09B_DIRECT_FAO_RESEARCH_EVIDENCE_PREVIEW',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),'project_root':str(p),
            'static_checks':checks,'static_passed':all(checks.values()),
            'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,
            'full_test_summary':'NOT_RUN','crop_records_with_fao_datasheets':8,
            'new_recommendable_crops_activated':False,'thresholds_field_validated_for_egypt':False,
            'hardware_actuation_enabled':False}
    if report['static_passed']:
        env=os.environ.copy()
        for k in ('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M08_DECISION_PREVIEW','AGRISENSE_ENABLE_DEV_SCOPED_V2'):
            env.pop(k,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING FULL M09B WINDOWS REGRESSION...',flush=True)
        r=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],cwd=p,env=env,stderr=subprocess.STDOUT,stdout=subprocess.PIPE,text=True,encoding='utf8',errors='replace')
        report['full_test_exit_code']=r.returncode;report['full_test_summary']=r.stdout[-12000:]
        print(report['full_test_summary'],flush=True)
        m=re.search(r'(\d+) passed(?:, (\d+) skipped)?',r.stdout)
        if m:
            report['pytest_passed']=int(m.group(1));report['pytest_skipped']=int(m.group(2) or 0)
    else: print('BLOCKED: static SHA256 / safety checks failed')
    report['result']='PASS' if report['static_passed'] and report['full_test_exit_code']==0 and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=538 else 'FAIL'
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('GATE04 M09B WINDOWS REGRESSION:',report['result']);print('EVIDENCE:',a.output)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
