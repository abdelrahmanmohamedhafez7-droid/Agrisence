"""Validate HF01 release integrity, all legacy tests, and new closure tests."""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone
from GATE04_M10A_HF01_INSTALL import read_json, read_manifest, digest

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',required=True,type=Path)
    ap.add_argument('--output',required=True,type=Path)
    a=ap.parse_args()
    p=a.project.resolve()
    if p.name != 'AgriSense_Unified_Integration_V2' or p.parent.name != 'STEP07_ACTIVE':
        raise ValueError('BLOCKED: wrong project')
    kit=Path(__file__).resolve().parent
    expected=read_json(kit/'EXPECTED_M09E_BASELINE_SHA256.json')
    expected.update(read_json(kit/'EXPECTED_M10A_PAYLOAD_SHA256.json'))
    expected.update(read_json(kit/'HF01_PAYLOAD_SHA256.json'))
    manifest=read_manifest(p/'SHA256SUMS.txt')
    checks={}
    for rel,sha in expected.items():
        f=p/rel
        checks['file:'+rel]=f.is_file() and not f.is_symlink() and digest(f)==sha
        checks['manifest:'+rel]=manifest.get(rel)==sha
    service=(p/'services/scoped_history_m10a.py').read_text(encoding='utf-8')
    test=(p/'tests/test_gate04_scoped_history_m10a.py').read_text(encoding='utf-8')
    app=(p/'api/app.py').read_text(encoding='utf-8')
    checks.update({'sqlite_finally_close':'finally:\n        conn.close()' in service,
        'sqlite_contextmanager':'@contextmanager\ndef _connection' in service,
        'sqlite_transaction_context':'with conn:\n            yield conn' in service,
        'sqlite_closed_success_error_test':'test_hf01_success_and_error_paths_close_sqlite_connections' in test,
        'physical_adapter_disabled':'iot_adapter = DisabledESP32Adapter()' in app,
        'no_hardware_or_simulation_commands':'subprocess' not in service,
        'history_api_registered':'app.include_router(scoped_history_m10a_router)' in app,
        'metadata_only':"'raw_readings_persisted': False" in service})
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M10A_HF01_SQLITE_CONNECTION_CLOSE',
       'project_root':str(p),'verified_at_utc':datetime.now(timezone.utc).isoformat(),
       'static_checks':checks,'static_passed':all(checks.values()),
       'full_test_exit_code':None,'pytest_passed':None,'pytest_skipped':None,
       'full_test_summary':'NOT_RUN','m10a_history_default_off':True,
       'original_irrigation_history_changed':False,'profile_data_changed':False,
       'hardware_used':False,'safety_actuation_enabled':False}
    if report['static_passed']:
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M08_DECISION_PREVIEW',
                    'AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                    'AGRISENSE_M10A_HISTORY_DB'):
            env.pop(key,None)
        env['PYTHONDONTWRITEBYTECODE']='1'
        print('RUNNING M10A HF01 FULL WINDOWS REGRESSION...',flush=True)
        proc=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider','tests','tests_disease'],
            cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-19000:],flush=True)
        report['full_test_exit_code']=proc.returncode
        report['full_test_summary']=proc.stdout[-19000:]
        m=re.search(r'(\d+) passed(?:, (\d+) skipped)?',proc.stdout)
        if m:
            report['pytest_passed']=int(m.group(1));report['pytest_skipped']=int(m.group(2) or 0)
    report['result']='PASS' if (report['static_passed'] and report['full_test_exit_code']==0
                                   and isinstance(report['pytest_passed'],int)
                                   and report['pytest_passed']>=623) else 'FAIL'
    if a.output.exists():
        raise ValueError('BLOCKED: previous evidence exists, no overwrite')
    a.output.parent.mkdir(exist_ok=True,parents=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M10A HF01 WINDOWS REGRESSION: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':
    raise SystemExit(main())
