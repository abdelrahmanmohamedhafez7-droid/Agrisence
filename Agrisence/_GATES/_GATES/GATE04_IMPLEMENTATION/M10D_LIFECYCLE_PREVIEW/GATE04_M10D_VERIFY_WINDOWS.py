"""M10D integrity + complete Step07 Windows regression."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_M10D_INSTALL import check_project,read_json,manifest_read,digest

HERE=Path(__file__).resolve().parent

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    if a.output.exists():raise ValueError('BLOCKED: M10D evidence already exists')
    expected=read_json(HERE/'EXPECTED_M10C_ACCEPTED_SHA256.json')
    expected.update(read_json(HERE/'M10D_PAYLOAD_SHA256.json'))
    manifest=manifest_read(p/'SHA256SUMS.txt');checks={}
    for rel,sha in expected.items():
        file=p/rel
        checks['file:'+rel]=file.is_file() and not file.is_symlink() and digest(file)==sha
        checks['manifest:'+rel]=manifest.get(rel)==sha
    app=(p/'api/app.py').read_text(encoding='utf-8')
    api=(p/'api/scoped_lifecycle_m10d.py').read_text(encoding='utf-8')
    svc=(p/'services/lifecycle_projection_m10d.py').read_text(encoding='utf-8')
    checks.update({
        'hardware_disabled':'iot_adapter = DisabledESP32Adapter()' in app,
        'm10a_history_preserved':'app.include_router(scoped_history_m10a_router)' in app,
        'm10b_ack_preserved':'app.include_router(scoped_sim_ack_m10b_router)' in app,
        'm10c_fixture_preserved':'app.include_router(scoped_virtual_fixture_m10c_router)' in app,
        'm10d_registered':'app.include_router(scoped_lifecycle_m10d_router)' in app,
        'm10d_default_off':"os.getenv(key) != '1'" in api and 'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW' in api,
        'local_only':'_only_when_explicitly_enabled(request)' in api,
        'no_irrigation_clearance':"'irrigation_authorized': False" in svc,
        'no_persistence':all(x not in svc+api for x in ('sqlite3','subprocess','requests')),
        'no_external_simulator':"'real_simulator_executed': False" in svc,
        'no_decision_history_claim':"'decision_history_status': 'not_recorded'" in svc,
        'no_unsafe_model_execution':'infer_scoped_climate' not in svc+api,
    })
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M10D_READ_ONLY_SCOPED_LIFECYCLE_PROJECTION',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'project_root':str(p),'static_checks':checks,'static_passed':all(checks.values()),
        'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,
        'full_test_summary':'NOT_RUN','real_simulator_execution_implemented':False,
        'lifecycle_projection_only':True,'decision_history_persisted':False,
        'hardware_actuation_enabled':False,'database_writes_enabled':False}
    if report['static_passed']:
        env=os.environ.copy()
        for name in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
            'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
            'AGRISENSE_M10A_HISTORY_DB','AGRISENSE_ENABLE_M10B_SIM_ACK',
            'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE','AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW'):
            env.pop(name,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M10D FULL WINDOWS REGRESSION...',flush=True)
        proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
            cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-20000:],flush=True)
        report['full_test_exit_code']=proc.returncode
        report['full_test_summary']=proc.stdout[-20000:]
        match=re.search(r'(\d+) passed(?:, (\d+) skipped)?',proc.stdout)
        if match:
            report['pytest_passed']=int(match.group(1));report['pytest_skipped']=int(match.group(2) or 0)
    report['result']='PASS' if report['static_passed'] and report['full_test_exit_code']==0 and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=717 else 'FAIL'
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M10D WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
