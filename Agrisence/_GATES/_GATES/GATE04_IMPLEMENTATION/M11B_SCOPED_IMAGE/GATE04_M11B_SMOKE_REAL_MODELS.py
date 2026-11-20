"""Preserved M11A real climate chain; M11B multipart real validator/Rule5 with stub MODEL."""
from __future__ import annotations
import argparse,json,os,subprocess,sys,tempfile
from datetime import datetime,timezone
from pathlib import Path
FIELDS=('m10e-smoke-script','m10d-smoke-script','m10c-smoke-script','m10b-smoke-script',
        'm10a-smoke-script','m09e-smoke-script','m09d-smoke-script','m09c-smoke-script',
        'm09b-smoke-script','m09a-smoke-script','m08-smoke-script')

def main():
    ap=argparse.ArgumentParser()
    for name in ('project','m11a-smoke-script',*FIELDS,'output'):
        ap.add_argument('--'+name,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise ValueError('BLOCKED: incorrect STEP07 source')
    if a.output.exists():raise ValueError('BLOCKED: M11B smoke evidence exists')
    m11a=a.m11a_smoke_script.resolve()
    if m11a.name!='GATE04_M11A_SMOKE_REAL_MODELS.py' or 'M11A_SCOPED_JOURNEY' not in m11a.parts:
        raise ValueError('BLOCKED: wrong M11A source smoke')
    env=os.environ.copy()
    for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE',
                'AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE'):
        env.pop(key,None)
    env['PYTHONDONTWRITEBYTECODE']='1'
    previous_ok=False;image_ok=False;models={};error=None
    with tempfile.TemporaryDirectory(prefix='m11b_smoke_') as td:
        old=Path(td)/'accepted_m11a_real.json'
        cmd=[sys.executable,str(m11a),'--project',str(p)]
        for field in FIELDS:
            cmd.extend(['--'+field,str(getattr(a,field.replace('-','_')).resolve())])
        cmd.extend(['--output',str(old)])
        proc=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            text=True,encoding='utf-8',errors='replace')
        print(proc.stdout[-18000:],flush=True)
        if proc.returncode==0 and old.is_file():
            d=json.loads(old.read_text(encoding='utf-8'))
            previous_ok=(d.get('result')=='PASS' and d.get('real_model_artifacts') is True
                and d.get('six_journey_http_tests_passed') is True
                and d.get('hardware_used') is False
                and d.get('database_written_in_project') is False)
            for crop in ('cucumber','tomato'):
                c=d.get('results',{}).get(crop,{})
                if c.get('status')!='PASS' or c.get('physical_command_sent') is not False:
                    previous_ok=False
                else:models[crop]=c
        if not previous_ok:error='Preserved M11A real climate + six-journey chain failed'
        if error is None:
            # Integration tests exercise actual V1 image decoding, validation,
            # Rule5 and response fusion. The NN prediction FUNCTION is stubbed:
            # it is wrong to describe this as a real disease-weight smoke.
            test=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider',
                'tests/test_gate04_disease_bundle_m11b.py','tests/test_gate04_journey_bundle_m11a.py'],
                cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                encoding='utf-8',errors='replace',text=True)
            print(test.stdout[-18000:],flush=True)
            image_ok=(test.returncode==0 and not test.stdout.partition('warnings summary')[0].count('skipped'))
            if not image_ok:error='M11B multipart real validator/Rule5 integration test failed or skipped'
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M11B_PRESERVED_CLIMATE_AND_IMAGE_RULE5_HTTP',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'real_climate_model_artifacts_preserved':previous_ok,
        'real_disease_model_weights_invoked':False,
        'image_decode_validator_and_rule5_tested_with_mock_predictor':image_ok,
        'existing_m11a_six_journeys_preserved':previous_ok,
        'hardware_used':False,'real_simulator_executed':False,
        'project_database_written':False,'results':models,
        'result':'PASS' if previous_ok and image_ok and len(models)==2 else 'FAIL',
        'error':error}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M11B CLIMATE + IMAGE/Rule5 HTTP: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
