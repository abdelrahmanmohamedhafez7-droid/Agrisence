"""Preserve M11B smoke, then test M11C local-only temporary decision SQLite lifecycle."""
from __future__ import annotations
import argparse,json,os,re,subprocess,sys,tempfile
from datetime import datetime,timezone
from pathlib import Path
PREV=('m11a-smoke-script','m10e-smoke-script','m10d-smoke-script','m10c-smoke-script',
      'm10b-smoke-script','m10a-smoke-script','m09e-smoke-script','m09d-smoke-script',
      'm09c-smoke-script','m09b-smoke-script','m09a-smoke-script','m08-smoke-script')

def main():
    ap=argparse.ArgumentParser()
    for name in ('project','m11b-smoke-script',*PREV,'output'):
        ap.add_argument('--'+name,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise ValueError('BLOCKED: wrong project')
    if a.output.exists():raise ValueError('BLOCKED: M11C smoke evidence already exists')
    oldscript=a.m11b_smoke_script.resolve()
    if oldscript.name!='GATE04_M11B_SMOKE_REAL_MODELS.py' or 'M11B_SCOPED_IMAGE' not in oldscript.parts:
        raise ValueError('BLOCKED: wrong accepted M11B smoke')
    env=os.environ.copy()
    for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE',
                'AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE','AGRISENSE_ENABLE_M11C_DECISION_HISTORY',
                'AGRISENSE_M11C_DB_PATH'):
        env.pop(key,None)
    env['PYTHONDONTWRITEBYTECODE']='1'
    previous_ok=False; history_ok=False; error=None; models={}
    with tempfile.TemporaryDirectory(prefix='m11c_decision_history_smoke_') as td:
        prev=Path(td)/'accepted_m11b.json'
        cmd=[sys.executable,str(oldscript),'--project',str(p)]
        for name in PREV:
            cmd.extend(['--'+name,str(getattr(a,name.replace('-','_')).resolve())])
        cmd.extend(['--output',str(prev)])
        r=subprocess.run(cmd,cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                         text=True,encoding='utf-8',errors='replace')
        print(r.stdout[-18000:],flush=True)
        if r.returncode==0 and prev.is_file():
            d=json.loads(prev.read_text(encoding='utf-8'))
            previous_ok=(d.get('result')=='PASS'
                and d.get('real_climate_model_artifacts_preserved') is True
                and d.get('image_decode_validator_and_rule5_tested_with_mock_predictor') is True
                and d.get('real_disease_model_weights_invoked') is False
                and d.get('hardware_used') is False
                and d.get('project_database_written') is False)
            models=d.get('results',{})
            for crop in ('cucumber','tomato'):
                if models.get(crop,{}).get('status')!='PASS':previous_ok=False
        if not previous_ok:error='M11B real-climate + mock-predictor image chain failed'
        if error is None:
            # Unit and API test use only a new temporary M11C SQLite path,
            # then unlink it on Windows to confirm connection handles closed.
            r2=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider',
                'tests/test_gate04_decision_history_m11c.py'],cwd=p,env=env,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                encoding='utf-8',errors='replace',text=True)
            print(r2.stdout[-18000:],flush=True)
            m=re.search(r'(\d+) passed(?:, (\d+) skipped)?',r2.stdout)
            history_ok=(r2.returncode==0 and m is not None and int(m.group(1))>=38
                        and (m.group(2) is None or int(m.group(2))==0))
            if not history_ok:error='M11C explicit metadata-only SQLite and HTTP test failed or skipped'
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M11C_PRESERVED_M11B_AND_TEMP_DECISION_AUDIT',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'real_climate_model_artifacts_preserved':previous_ok,
        'real_disease_model_weights_invoked':False,
        'image_rule5_mock_predictor_chain_preserved':previous_ok,
        'm11c_temporary_decision_history_test_passed':history_ok,
        'project_database_written':False,'hardware_used':False,
        'real_simulator_executed':False,'results':models,
        'result':'PASS' if previous_ok and history_ok and len(models)==2 else 'FAIL',
        'error':error}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M11C CLIMATE + IMAGE + TEMP DECISION HISTORY: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
