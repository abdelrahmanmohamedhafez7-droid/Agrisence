"""M09E Windows source checks + full pytest; no crop promotion claim."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_M09E_INSTALL import HERE,digest,read_manifest,load,check_project


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',required=True,type=Path);ap.add_argument('--output',required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    expected=load(HERE/'EXPECTED_M09D_BASELINE_SHA256.json')
    expected.update(load(HERE/'M09E_PAYLOAD_SHA256.json'))
    try:manifest=read_manifest(p/'SHA256SUMS.txt')
    except (OSError,ValueError):manifest={}
    checks={}
    for rel,h in expected.items():
        f=p/rel
        checks['file:'+rel]=f.is_file() and not f.is_symlink() and digest(f)==h
        checks['manifest:'+rel]=manifest.get(rel)==h
    api=(p/'api/catalog_v2.py').read_text(encoding='utf-8')
    app=(p/'api/app.py').read_text(encoding='utf-8')
    service=(p/'services/crop_comparison_m09e.py').read_text(encoding='utf-8')
    checks.update({
        'guard_default_off':"os.getenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW') != '1'" in api,
        'loopback_only':"{'127.0.0.1','::1','testclient'}" in api,
        'route_registered':"@router.post('/research/preplant-comparison-preview')" in api,
        'physical_adapter_disabled':'iot_adapter = DisabledESP32Adapter()' in app,
        'existing_preplant_reused':'preplant_candidate_preview(**kwargs)' in service,
        'rank_gate_only_for_synthetic_fixtures':'_verified_comparable_ranking(' in service,
        'no_candidate_numeric_import':'crop_requirements_m09b' not in service,
        'planting_clearance_denied':"'authorized': False" in service,
        'production_ranking_disabled':"'production_multi_crop_ranking_implemented': False" in service,
    })
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M09E_COMPARABILITY_AND_RANK_GATE_PREVIEW',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),'project_root':str(p),
            'static_checks':checks,'static_passed':all(checks.values()),
            'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,
            'full_test_summary':'NOT_RUN','new_recommendable_crops_activated':False,
            'production_multi_crop_ranking_implemented':False,'verified_egypt_crop_thresholds':False,
            'physical_actuation_enabled':False,'status':'not_field_approved'}
    if report['static_passed']:
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M08_DECISION_PREVIEW','AGRISENSE_ENABLE_DEV_SCOPED_V2'):
            env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M09E FULL WINDOWS REGRESSION...',flush=True)
        proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],cwd=p,env=env,
                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',text=True)
        report['full_test_exit_code']=proc.returncode;report['full_test_summary']=proc.stdout[-15000:]
        print(report['full_test_summary'],flush=True)
        match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',proc.stdout)
        if match:report['pytest_passed']=int(match.group(1));report['pytest_skipped']=int(match.group(2) or 0)
    report['result']=('PASS' if report['static_passed'] and report['full_test_exit_code']==0
                      and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=598 else 'FAIL')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('GATE04 M09E WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
