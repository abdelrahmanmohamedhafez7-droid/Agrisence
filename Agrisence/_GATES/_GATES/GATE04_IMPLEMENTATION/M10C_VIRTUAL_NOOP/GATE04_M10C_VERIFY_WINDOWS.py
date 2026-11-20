"""Static integrity and complete Windows regression after one-time M10C install."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_M10C_INSTALL import check_project,read_json,read_manifest,digest

HERE=Path(__file__).resolve().parent

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    if a.output.exists():raise ValueError('BLOCKED: M10C evidence exists, no overwrite')
    known=read_json(HERE/'EXPECTED_M10B_ACCEPTED_SHA256.json')
    known.update(read_json(HERE/'M10C_PAYLOAD_SHA256.json'))
    manifest=read_manifest(p/'SHA256SUMS.txt');checks={}
    for rel,sha in known.items():
        source=p/rel
        checks['file:'+rel]=source.is_file() and not source.is_symlink() and digest(source)==sha
        checks['manifest:'+rel]=manifest.get(rel)==sha
    app=(p/'api/app.py').read_text(encoding='utf-8')
    svc=(p/'services/virtual_fixture_m10c.py').read_text(encoding='utf-8')
    api=(p/'api/scoped_virtual_fixture_m10c.py').read_text(encoding='utf-8')
    checks.update({
        'disabled_hardware_adapter':'iot_adapter = DisabledESP32Adapter()' in app,
        'm10a_history_preserved':'app.include_router(scoped_history_m10a_router)' in app,
        'm10b_ack_preserved':'app.include_router(scoped_sim_ack_m10b_router)' in app,
        'm10c_registered':'app.include_router(scoped_virtual_fixture_m10c_router)' in app,
        'm10c_disabled_by_default':"os.getenv('AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE') != '1'" in api,
        'm10b_dependency_guard':"os.getenv('AGRISENSE_ENABLE_M10B_SIM_ACK') != '1'" in api,
        'scoped_v2_loopback_guard':'_only_when_explicitly_enabled(request)' in api,
        'external_simulator_disabled':"'external_simulator_executed': False" in svc,
        'no_irrigation_clearance':"'irrigation_authorized': False" in svc,
        'no_real_actuation':'iot' not in svc and 'iot_adapter' not in api,
        'no_persistence':'sqlite3' not in svc and 'sqlite3' not in api,
        'no_network':'requests' not in svc and 'requests' not in api,
        'no_process_launch':'subprocess' not in svc and 'subprocess' not in api,
    })
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M10C_LOCAL_VIRTUAL_NOOP_FIXTURE',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'project_root':str(p),'static_checks':checks,'static_passed':all(checks.values()),
        'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,
        'full_test_summary':'NOT_RUN','real_simulator_execution_implemented':False,
        'local_virtual_fixture_only':True,'hardware_actuation_enabled':False,
        'database_writes_enabled':False,'production_model_or_rule_modified':False}
    if report['static_passed']:
        env=os.environ.copy()
        for name in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
            'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
            'AGRISENSE_M10A_HISTORY_DB','AGRISENSE_ENABLE_M10B_SIM_ACK',
            'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE'):
            env.pop(name,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M10C FULL WINDOWS REGRESSION...',flush=True)
        proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
            cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-20000:],flush=True)
        report['full_test_exit_code']=proc.returncode
        report['full_test_summary']=proc.stdout[-20000:]
        match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',proc.stdout)
        if match:
            report['pytest_passed']=int(match.group(1));report['pytest_skipped']=int(match.group(2) or 0)
    report['result']='PASS' if report['static_passed'] and report['full_test_exit_code']==0 and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=685 else 'FAIL'
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M10C WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
