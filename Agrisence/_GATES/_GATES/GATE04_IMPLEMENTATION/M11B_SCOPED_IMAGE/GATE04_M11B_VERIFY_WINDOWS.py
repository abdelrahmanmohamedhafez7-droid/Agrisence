"""Static + full Step07 regression verification after protected M11B installation."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_M11B_INSTALL import HERE,read_json,digest,read_manifest,check_project

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    if a.output.exists():raise ValueError('BLOCKED: M11B Windows evidence exists')
    expected=read_json(HERE/'EXPECTED_M11A_SHA256.json')
    expected.update(read_json(HERE/'M11B_PAYLOAD_SHA256.json'))
    manifest=read_manifest(p/'SHA256SUMS.txt')
    checks={}
    for rel,sha in expected.items():
        target=p/rel
        checks['file:'+rel]=target.is_file() and not target.is_symlink() and digest(target)==sha
        checks['manifest:'+rel]=manifest.get(rel)==sha
    app=(p/'api/app.py').read_text(encoding='utf-8')
    api=(p/'api/scoped_journey_disease_m11b.py').read_text(encoding='utf-8')
    compose=(p/'services/scoped_journey_bundle_m11a.py').read_text(encoding='utf-8')
    tests=(p/'tests/test_gate04_disease_bundle_m11b.py').read_text(encoding='utf-8')
    checks.update({
        'disabled_hardware_adapter':'iot_adapter = DisabledESP32Adapter()' in app,
        'prior_m11a_router_preserved':'app.include_router(scoped_journey_m11a_router)' in app,
        'm11b_router_registered':'app.include_router(scoped_journey_disease_m11b_router)' in app,
        'm11b_default_off':"AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE') != '1'" in api,
        'm11a_dev_guard_reused':'m11a_guard(request)' in api,
        'multipart_upload':'File(...)' in api and 'Form(...)' in api,
        'existing_disease_rule5_reused':'await monitor_with_optional_image(' in api,
        'no_double_weather_call':'weather_service' not in api and '_result(' not in api,
        'scoped_climate_conditional':'coordinate_scoped_preview(scoped_store,' in api,
        'scope_checked':'JourneyBundleIn.model_validate_json' in api,
        'crop_model_guard':"('cucumber','tomato')" in api,
        'no_auto_treatment':'m11b_unsafe_disease_evidence' in compose,
        'same_crop_prediction':'pred.get(\'crop_type\')==crop' in compose,
        'M11A_normal_output_preserved':"'m11a.1'" in compose and 'if disease_image_supplied:' in compose,
        'no_new_actuators_or_storage':all(k not in api+compose for k in (
            'iot_adapter.', 'sqlite3.', 'pump_on=True', 'subprocess.run', 'open(\'history')),
        'bad_image_rejected_test':'test_http_guards_malformed_image_and_wrong_journey' in tests,
        'image_validator_pipeline_test':'test_http_multipart_delegates_existing_image_pipeline_once' in tests,
    })
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M11B_SCOPED_IMAGE_RULE5_FUSION',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'project_root':str(p),'static_checks':checks,'static_passed':all(checks.values()),
        'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,
        'full_test_summary':'NOT_RUN',
        'disease_rule5_multipart_route_implemented':True,
        'disease_weights_changed':False,'real_disease_model_inference_verified':False,
        'real_climate_model_regression_verified_here':False,
        'new_crop_activated':False,'field_approval':False,
        'hardware_actuation_enabled':False,'real_simulator_implemented':False}
    if report['static_passed']:
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
            'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
            'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
            'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT',
            'AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE'):
            env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M11B FULL WINDOWS REGRESSION...',flush=True)
        run=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
            cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            encoding='utf-8',errors='replace',text=True)
        print(run.stdout[-26000:],flush=True)
        report['full_test_exit_code']=run.returncode
        report['full_test_summary']=run.stdout[-26000:]
        match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',run.stdout)
        if match:
            report['pytest_passed']=int(match.group(1));report['pytest_skipped']=int(match.group(2) or 0)
    report['result']='PASS' if (report['static_passed'] and report['full_test_exit_code']==0
        and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=817) else 'FAIL'
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M11B WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
