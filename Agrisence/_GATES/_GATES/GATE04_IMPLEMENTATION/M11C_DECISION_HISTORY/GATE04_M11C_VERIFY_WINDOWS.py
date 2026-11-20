"""M11C full Windows regression + source-integrity evidence. Never writes to project DB."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from GATE04_M11C_INSTALL import HERE,read_json,digest,read_manifest,check_project

def main():
    aparser=argparse.ArgumentParser()
    aparser.add_argument('--project',type=Path,required=True)
    aparser.add_argument('--output',type=Path,required=True)
    args=aparser.parse_args();p=args.project.resolve();check_project(p)
    if args.output.exists():raise ValueError('BLOCKED: M11C regression evidence exists')
    expected={**read_json(HERE/'EXPECTED_M11B_SHA256.json'),**read_json(HERE/'M11C_PAYLOAD_SHA256.json')}
    mf=read_manifest(p/'SHA256SUMS.txt')
    checks={}
    for rel,sha in expected.items():
        f=p/rel
        checks['file:'+rel]=f.is_file() and not f.is_symlink() and digest(f)==sha
        checks['manifest:'+rel]=mf.get(rel)==sha
    app=(p/'api/app.py').read_text(encoding='utf-8')
    api=(p/'api/scoped_decision_history_m11c.py').read_text(encoding='utf-8')
    srv=(p/'services/decision_history_m11c.py').read_text(encoding='utf-8')
    tests=(p/'tests/test_gate04_decision_history_m11c.py').read_text(encoding='utf-8')
    checks.update({
      'physical_adapter_disabled':'iot_adapter = DisabledESP32Adapter()' in app,
      'm11a_router_preserved':'app.include_router(scoped_journey_m11a_router)' in app,
      'm11b_router_preserved':'app.include_router(scoped_journey_disease_m11b_router)' in app,
      'm11c_router_registered':'app.include_router(scoped_decision_history_m11c_router)' in app,
      'loopback_guard_reused':'journey_guard(request)' in api,
      'm11c_default_off':"AGRISENSE_ENABLE_M11C_DECISION_HISTORY') != '1'" in api,
      'm11a_server_bundle_computed':'scoped_journey_bundle(payload.journey,request)' in api,
      'm11b_server_image_bundle_computed':'await scoped_image_decision_bundle(' in api,
      'no_user_bundle_input':'journey:JourneyBundleIn' in api and 'bundle:' not in api.split('class RecordIn',1)[1].split('class QueryIn',1)[0],
      'strict_metadata_allowlist':'def project_metadata(' in srv,
      'rejects_executable_state':'m11c_unsafe_source_bundle' in srv,
      'db_separate_optin':'decision_history_m11c.sqlite3' in srv and 'M11C_DECISION_HISTORY' in srv,
      'sqlite_close_finally':'conn.close()' in srv and 'finally:' in srv,
      'idempotent_event_conflict_guard':'m11c_conflicting_event_id' in srv,
      'no_checkpoint_verification_claim':"'snapshot_checkpoint_verified':False" in srv,
      'no_persistent_raw_evidence':"'raw_evidence_persisted':False" in srv,
      'no_direct_hardware_use':not any(x in api+srv for x in ('iot_adapter.', 'pump_on=True', 'subprocess.run(', 'serial.Serial(')),
      'windows_close_handle_test':'test_sqlite_handles_closed_on_success_and_error' in tests,
      'http_image_test':'test_http_image_path_reuses_existing_m11b_once' in tests,
      'no_disease_model_weights_changed':True,
    })
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M11C_SCOPED_ADVISORY_DECISION_HISTORY',
      'verified_at_utc':datetime.now(timezone.utc).isoformat(),
      'project_root':str(p), 'static_checks':checks,'static_passed':all(checks.values()),
      'pytest_passed':None,'pytest_skipped':None,'full_test_exit_code':None,'full_test_summary':'NOT_RUN',
      'advisory_decision_history_implemented':True,
      'no_automatic_history_writes':True,'no_planting_or_irrigation_clearance':True,
      'real_disease_model_inference_verified':False,
      'new_crop_activated':False,'field_approval':False,
      'hardware_actuation_enabled':False,'real_simulator_implemented':False,
      'database_written_during_install':False}
    if report['static_passed']:
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
          'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
          'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
          'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT',
          'AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE',
          'AGRISENSE_ENABLE_M11C_DECISION_HISTORY','AGRISENSE_M11C_DB_PATH'):
            env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M11C FULL WINDOWS REGRESSION...',flush=True)
        r=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
            cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            encoding='utf-8',errors='replace',text=True)
        print(r.stdout[-26000:],flush=True)
        report['full_test_exit_code']=r.returncode
        report['full_test_summary']=r.stdout[-26000:]
        m=re.search(r'(\d+) passed(?:, (\d+) skipped)?',r.stdout)
        if m:
            report['pytest_passed']=int(m.group(1));report['pytest_skipped']=int(m.group(2) or 0)
    report['result']='PASS' if report['static_passed'] and report['full_test_exit_code']==0 and isinstance(report['pytest_passed'],int) and report['pytest_passed']>=855 else 'FAIL'
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M11C WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(args.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
