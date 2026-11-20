"""Re-run accepted M08 HF01 real-model smoke after adding catalog; no actuation."""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',type=Path,required=True)
    ap.add_argument('--m08-smoke-script',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args()
    p=a.project.resolve();script=a.m08_smoke_script.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: Step07 only')
    if script.name!='GATE04_M08_HF01_SMOKE_REAL_MODELS.py' or not script.is_file():
        raise SystemExit('BLOCKED: M08 HF01 real model smoke required')
    if 'M08_HF01_REPAIR' not in script.parts:
        raise SystemExit('BLOCKED: wrong M08 HF01 smoke directory')
    err=None
    detail={}
    with tempfile.TemporaryDirectory(prefix='m09a_smoke_') as d:
        outfile=Path(d)/'m08_smoke.json'
        proc=subprocess.run([sys.executable,str(script),'--project',str(p),'--output',str(outfile)],
                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            text=True,encoding='utf8',errors='replace')
        print(proc.stdout[-12000:],flush=True)
        if proc.returncode!=0 or not outfile.is_file():
            err='M08 HF01 actual model smoke did not pass'
        else:
            src=json.loads(outfile.read_text(encoding='utf8'))
            if src.get('result')!='PASS' or src.get('hardware_used') is not False or src.get('real_model_artifacts') is not True:
                err='M08 HF01 real smoke report rejected'
            else:
                for crop in ('cucumber','tomato'):
                    res=src.get('results',{}).get(crop,{})
                    if not (res.get('status')=='PASS' and res.get('m08_status')=='blocked'
                            and res.get('physical_command_sent') is False
                            and res.get('simulation_command_sent') is False):
                        err='Real safety invariant not met: '+crop
                        break
                    detail[crop]={
                        'status':'PASS','predicted_temperature':res.get('predicted_temperature'),
                        'predicted_humidity':res.get('predicted_humidity'),
                        'm08_status':res.get('m08_status'),'physical_command_sent':False,
                        'simulation_command_sent':False,
                    }
    report={
       'gate':'GATE04_IMPLEMENTATION','slice':'M09A_PRESERVED_M08_HF01_REAL_MODELS',
       'checked_at_utc':datetime.now(timezone.utc).isoformat(),
       'catalog_provoked_model_inference':False,
       'regression_smoke_invoked_existing_climate_models':True,
       'hardware_used':False,'results':detail,
       'result':'PASS' if err is None and len(detail)==2 else 'FAIL','error':err,
    }
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('GATE04 M09A PRESERVED REAL-MODEL SMOKE:',report['result'])
    print('EVIDENCE:',a.output)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
