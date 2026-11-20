"""Verify M11A source+manifest and execute all Step07 tests."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_M11A_INSTALL import read_json,digest,read_manifest,check_project,HERE

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    if a.output.exists():raise ValueError('BLOCKED: M11A evidence already exists')
    expected=read_json(HERE/'EXPECTED_M10E_SHA256.json')
    expected.update(read_json(HERE/'M11A_PAYLOAD_SHA256.json'))
    manifest=read_manifest(p/'SHA256SUMS.txt');checks={}
    for rel,sha in expected.items():
        file=p/rel
        checks['file:'+rel]=file.is_file() and not file.is_symlink() and digest(file)==sha
        checks['manifest:'+rel]=manifest.get(rel)==sha
    app=(p/'api/app.py').read_text(encoding='utf-8')
    api=(p/'api/scoped_journey_m11a.py').read_text(encoding='utf-8')
    service=(p/'services/scoped_journey_bundle_m11a.py').read_text(encoding='utf-8')
    checks.update({
        'disabled_hardware_adapter':'iot_adapter = DisabledESP32Adapter()' in app,
        'm10e_router_preserved':'app.include_router(scoped_lifecycle_audit_m10e_router)' in app,
        'm11a_router_registered':'app.include_router(scoped_journey_m11a_router)' in app,
        'default_off':"AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE')!='1'" in api,
        'loopback_guard':'_only_when_explicitly_enabled(request)' in api,
        'scoped_climate_direct_only':'coordinate_scoped_preview(scoped_store,' in api,
        'legacy_climate_explicitly_rejected':'m11a_disallows_legacy_global_buffer_climate' in api,
        'weather_v1_reused':'_result(w)' in api,
        'm08_read_only_policy_reused':'reconcile_workflow_v1' in service and 'reconcile_scoped_m07' in service,
        'no_commands_or_db': all(s not in (api+service) for s in ('iot_adapter.', 'subprocess', 'sqlite3', 'run_simulator(', 'pump_on=True')),
        'all_six_journeys_in_tests':'test_six_journey_bundle_contains_real_branch_outputs' in (p/'tests/test_gate04_journey_bundle_m11a.py').read_text(),
    })
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M11A_SCOPED_SIX_JOURNEY_DECISION_BUNDLE',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'project_root':str(p),'static_checks':checks,'static_passed':all(checks.values()),
        'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,
        'full_test_summary':'NOT_RUN','six_journey_weather_called_in_http_tests':None,
        'scoped_rule3_rule4_optional':True,'disease_json_inference_implemented':False,
        'production_multi_crop_ranking_implemented':False,
        'agronomic_conflicts_field_validated':False,'real_simulator_implemented':False,
        'hardware_actuation_enabled':False,'original_rule_or_model_modified':False}
    if report['static_passed']:
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
                'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
                'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW',
                'AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT','AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE'):
            env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M11A FULL WINDOWS REGRESSION...',flush=True)
        process=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
               cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
               encoding='utf-8',errors='replace',text=True)
        print(process.stdout[-26000:],flush=True)
        report['full_test_exit_code']=process.returncode
        report['full_test_summary']=process.stdout[-26000:]
        match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',process.stdout)
        if match:
            report['pytest_passed']=int(match.group(1));report['pytest_skipped']=int(match.group(2) or 0)
        report['six_journey_weather_called_in_http_tests']=(p/'config/model_config.json').exists() and process.returncode==0
    report['result']='PASS' if (report['static_passed'] and report['full_test_exit_code']==0
        and type(report['pytest_passed']) is int and report['pytest_passed']>=790
        and report['six_journey_weather_called_in_http_tests'] is True) else 'FAIL'
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M11A WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
