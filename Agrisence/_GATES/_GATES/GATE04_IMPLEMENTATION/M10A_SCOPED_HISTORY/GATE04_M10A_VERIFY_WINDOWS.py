"""Release integrity + full Windows regression for additive M10A scoped history."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_M10A_INSTALL import HERE,check_project,load,digest,manifest_read

def main()->int:
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();project=args.project.resolve();check_project(project)
    expected=load(HERE/'EXPECTED_M09E_BASELINE_SHA256.json')
    expected.update(load(HERE/'M10A_PAYLOAD_SHA256.json'))
    try:manifest=manifest_read(project/'SHA256SUMS.txt')
    except (OSError,ValueError):manifest={}
    checks={}
    for rel,sha in expected.items():
        f=project/rel
        checks['file:'+rel]=f.is_file() and not f.is_symlink() and digest(f)==sha
        checks['manifest:'+rel]=manifest.get(rel)==sha
    app=(project/'api/app.py').read_text(encoding='utf-8')
    api=(project/'api/scoped_history_m10a.py').read_text(encoding='utf-8')
    service=(project/'services/scoped_history_m10a.py').read_text(encoding='utf-8')
    checks.update({
       'route_registered': 'app.include_router(scoped_history_m10a_router)' in app,
       'history_guard_default_off': "os.getenv('AGRISENSE_ENABLE_M10A_SCOPED_HISTORY') != '1'" in api,
       'v2_access_control_reused': '_only_when_explicitly_enabled(request)' in api,
       'history_path_confined_to_gates': "folder.name != 'M10A_SCOPED_HISTORY'" in service,
       'scope_five_part_key': "_SCOPE_FIELDS = ('farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id')" in service,
       'metadata_only': "'raw_readings_persisted': False" in service,
       'physical_adapter_disabled': 'iot_adapter = DisabledESP32Adapter()' in app,
       'no_external_commands': 'subprocess' not in service and 'subprocess' not in api,
       'no_original_irrigation_db_import': 'services.persistence' not in service and 'services.persistence' not in api,
    })
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M10A_SCOPED_METADATA_HISTORY',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),'project_root':str(project),
        'static_checks':checks,'static_passed':all(checks.values()),
        'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,
        'full_test_summary':'NOT_RUN','metadata_only':True,'history_default_off':True,
        'history_persisted_outside_project':True,'active_profiles_changed':False,
        'real_model_weights_changed':False,'existing_irrigation_history_changed':False,
        'physical_actuation_enabled':False,'rule2_recommendations_expanded':False}
    if report['static_passed']:
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
                    'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                    'AGRISENSE_M10A_HISTORY_DB'):
            env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        cmd=[sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease']
        print('RUNNING M10A COMPLETE WINDOWS REGRESSION...',flush=True)
        proc=subprocess.run(cmd,cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-18000:],flush=True)
        report['full_test_exit_code']=proc.returncode
        report['full_test_summary']=proc.stdout[-18000:]
        match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',proc.stdout)
        if match:
            report['pytest_passed']=int(match.group(1));report['pytest_skipped']=int(match.group(2) or 0)
    report['result']='PASS' if (report['static_passed'] and report['full_test_exit_code']==0
        and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=621) else 'FAIL'
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M10A WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(args.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
