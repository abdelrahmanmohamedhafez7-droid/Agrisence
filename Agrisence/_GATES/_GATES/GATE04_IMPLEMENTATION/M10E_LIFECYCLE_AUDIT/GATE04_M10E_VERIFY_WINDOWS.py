"""M10E static SHA validation and full Step07 Windows regression."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
from GATE04_M10E_INSTALL import read_json,digest,read_manifest,check_project,HERE

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();p=a.project.resolve();check_project(p)
    if a.output.exists():raise ValueError('BLOCKED: M10E evidence already exists')
    expected=read_json(HERE/'EXPECTED_M10D_HF01_SHA256.json')
    expected.update(read_json(HERE/'M10E_PAYLOAD_SHA256.json'))
    manifest=read_manifest(p/'SHA256SUMS.txt');checks={}
    for rel,sha in expected.items():
        file=p/rel
        checks['file:'+rel]=file.is_file() and not file.is_symlink() and digest(file)==sha
        checks['manifest:'+rel]=manifest.get(rel)==sha
    app=(p/'api/app.py').read_text(encoding='utf-8')
    api=(p/'api/scoped_lifecycle_audit_m10e.py').read_text(encoding='utf-8')
    svc=(p/'services/lifecycle_audit_m10e.py').read_text(encoding='utf-8')
    checks.update({
        'physical_adapter_disabled':'iot_adapter = DisabledESP32Adapter()' in app,
        'm10a_history_preserved':'app.include_router(scoped_history_m10a_router)' in app,
        'm10b_ack_preserved':'app.include_router(scoped_sim_ack_m10b_router)' in app,
        'm10c_fixture_preserved':'app.include_router(scoped_virtual_fixture_m10c_router)' in app,
        'm10d_lifecycle_preserved':'app.include_router(scoped_lifecycle_m10d_router)' in app,
        'm10e_router_registered':'app.include_router(scoped_lifecycle_audit_m10e_router)' in app,
        'default_off':"os.getenv(key) != '1'" in api and 'AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT' in api,
        'local_only':'_only_when_explicitly_enabled(request)' in api,
        'm10a_checkpoint_dependency':'query_checkpoints' in api and 'm10e_matching_m10a_checkpoint_required' in svc,
        'separate_audit_database':"'lifecycle_audit_m10e.sqlite3'" in svc,
        'no_agronomic_decision_history':"'agronomic_decision_persisted':False" in svc,
        'no_hardware_or_simulator':all(x not in (svc+api) for x in ('subprocess','requests','iot_adapter','run_simulator')),
        'closed_sqlite_handles':'conn.close()' in svc,
    })
    report={'gate':'GATE04_IMPLEMENTATION',
        'slice':'M10E_EXPLICIT_NOOP_LIFECYCLE_AUDIT',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'project_root':str(p),'static_checks':checks,
        'static_passed':all(checks.values()),'full_test_exit_code':None,
        'pytest_passed':None,'pytest_skipped':None,'full_test_summary':'NOT_RUN',
        'noop_lifecycle_audit_implemented':True,'agronomic_decision_history_implemented':False,
        'production_multi_crop_ranking_implemented':False,
        'real_simulator_execution_implemented':False,'hardware_actuation_enabled':False,
        'database_written_during_install':False}
    if report['static_passed']:
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
                    'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                    'AGRISENSE_M10A_HISTORY_DB','AGRISENSE_ENABLE_M10B_SIM_ACK',
                    'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
                    'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW',
                    'AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT','AGRISENSE_M10E_AUDIT_DB'):
            env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M10E FULL WINDOWS REGRESSION...',flush=True)
        proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
                            cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-22000:],flush=True)
        report['full_test_exit_code']=proc.returncode
        report['full_test_summary']=proc.stdout[-22000:]
        matches=re.search(r'(\d+) passed(?:, (\d+) skipped)?',proc.stdout)
        if matches:
            report['pytest_passed']=int(matches.group(1))
            report['pytest_skipped']=int(matches.group(2) or 0)
    report['result']='PASS' if (report['static_passed']
        and report['full_test_exit_code']==0 and type(report['pytest_passed']) is int
        and report['pytest_passed']>=755) else 'FAIL'
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M10E WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
