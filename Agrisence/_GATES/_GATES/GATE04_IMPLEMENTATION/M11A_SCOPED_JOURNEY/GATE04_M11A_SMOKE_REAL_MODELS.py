"""Re-run accepted M10E real cucumber/tomato chain and M11A six-journey HTTP tests."""
from __future__ import annotations
import argparse,json,os,subprocess,sys,tempfile
from datetime import datetime,timezone
from pathlib import Path

FIELDS=('m10d-smoke-script','m10c-smoke-script','m10b-smoke-script',
        'm10a-smoke-script','m09e-smoke-script','m09d-smoke-script',
        'm09c-smoke-script','m09b-smoke-script','m09a-smoke-script','m08-smoke-script')

def main():
    ap=argparse.ArgumentParser()
    for name in ('project','m10e-smoke-script',*FIELDS,'output'):
        ap.add_argument('--'+name,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise ValueError('Wrong Step07 source')
    if a.output.exists():raise ValueError('BLOCKED: M11A smoke evidence already exists')
    previous=a.m10e_smoke_script.resolve()
    if previous.name!='GATE04_M10E_SMOKE_REAL_MODELS.py' or 'M10E_LIFECYCLE_AUDIT' not in previous.parts:
        raise ValueError('BLOCKED: wrong M10E real-model smoke')
    previous_ok=False;journies_ok=False;models={};error=None
    env=os.environ.copy()
    for key in ('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','AGRISENSE_ENABLE_DEV_SCOPED_V2'):
        env.pop(key,None)
    env['PYTHONDONTWRITEBYTECODE']='1'
    with tempfile.TemporaryDirectory(prefix='m11a_evidence_') as td:
        prev=Path(td)/'accepted_m10e_chain.json'
        cmd=[sys.executable,str(previous),'--project',str(p)]
        for field in FIELDS:
            cmd.extend(['--'+field,str(getattr(a,field.replace('-','_')).resolve())])
        cmd.extend(['--output',str(prev)])
        proc=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                 encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-16000:],flush=True)
        if proc.returncode or not prev.exists():
            error='Accepted M10E model + temporary audit smoke chain failed'
        else:
            data=json.loads(prev.read_text(encoding='utf-8'))
            previous_ok=(data.get('result')=='PASS' and data.get('real_model_artifacts') is True
                and data.get('m10e_temporary_lifecycle_audit_test_passed') is True
                and data.get('hardware_used') is False
                and data.get('real_simulator_executed') is False
                and data.get('database_written_in_project') is False)
            for crop in ('cucumber','tomato'):
                row=data.get('results',{}).get(crop,{})
                if row.get('status')!='PASS' or row.get('physical_command_sent') is not False:
                    previous_ok=False
                else:models[crop]=row
            if not previous_ok:error='Preserved real-model evidence invalid'
        if error is None:
            testcmd=[sys.executable,'-m','pytest','-q','-p','no:cacheprovider',
                     'tests/test_gate04_journey_bundle_m11a.py']
            test=subprocess.run(testcmd,cwd=p,env=env,stdout=subprocess.PIPE,
                 stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',text=True)
            print(test.stdout[-16000:],flush=True)
            journies_ok=test.returncode==0 and 'skipped' not in test.stdout.split('warnings summary')[0]
            if not journies_ok:error='M11A full HTTP journey tests failed or were skipped'
    report={'gate':'GATE04_IMPLEMENTATION',
        'slice':'M11A_PRESERVED_REAL_MODELS_AND_SIX_JOURNEY_HTTP',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'real_model_artifacts':previous_ok,'m10e_audit_preserved':previous_ok,
        'six_journey_http_tests_passed':journies_ok,
        'external_weather_mocked_in_http_tests':True,
        'live_external_weather_not_claimed':True,
        'scoped_climate_real_chain_preserved':previous_ok,
        'real_simulator_executed':False,'hardware_used':False,
        'database_written_in_project':False,'crop_profiles_modified':False,
        'results':models,
        'result':'PASS' if previous_ok and journies_ok and len(models)==2 else 'FAIL',
        'error':error}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M11A MODELS + SIX-JOURNEY HTTP SMOKE: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
