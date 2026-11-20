"""Regression evidence that the M09D real climate route is preserved by M09E."""
from __future__ import annotations
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
from datetime import datetime,timezone


def main():
    ap=argparse.ArgumentParser()
    for name in ('project','m09d-smoke-script','m09c-smoke-script','m09b-smoke-script','m09a-smoke-script','m08-smoke-script','output'):
        ap.add_argument('--'+name,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: Step07 only')
    for item,name,folder in ((a.m09d_smoke_script,'GATE04_M09D_SMOKE_REAL_MODELS.py','M09D_PREPLANT_PREVIEW'),
                              (a.m09c_smoke_script,'GATE04_M09C_SMOKE_REAL_MODELS.py','M09C_RULE2_READINESS'),
                              (a.m09b_smoke_script,'GATE04_M09B_SMOKE_REAL_MODELS.py','M09B_FAO_RESEARCH'),
                              (a.m09a_smoke_script,'GATE04_M09A_SMOKE_REAL_MODELS.py','M09A_CROP_CATALOG_PREVIEW'),
                              (a.m08_smoke_script,'GATE04_M08_HF01_SMOKE_REAL_MODELS.py','M08_HF01_REPAIR')):
        x=item.resolve()
        if x.name!=name or folder not in x.parts or not x.is_file():
            raise SystemExit('BLOCKED: expected accepted smoke missing '+name)
    err=None;results={}
    with tempfile.TemporaryDirectory(prefix='m09e_real_') as temp:
        previous=Path(temp)/'preserved_m09d.json'
        cmd=[sys.executable,str(a.m09d_smoke_script.resolve()),'--project',str(p),
             '--m09c-smoke-script',str(a.m09c_smoke_script.resolve()),
             '--m09b-smoke-script',str(a.m09b_smoke_script.resolve()),
             '--m09a-smoke-script',str(a.m09a_smoke_script.resolve()),
             '--m08-smoke-script',str(a.m08_smoke_script.resolve()),'--output',str(previous)]
        proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-16000:],flush=True)
        if proc.returncode!=0 or not previous.is_file():err='M09D preserved real-model smoke failed'
        else:
            obj=json.loads(previous.read_text(encoding='utf-8'))
            if (obj.get('result')!='PASS' or obj.get('hardware_used') is not False
                or obj.get('m09d_preview_triggered_model_inference') is not False
                or obj.get('real_model_artifacts') is not True):
                err='M09D smoke contract changed'
            else:
                for crop in ('cucumber','tomato'):
                    row=obj.get('results',{}).get(crop,{})
                    if not(row.get('status')=='PASS' and row.get('m08_status')=='blocked'
                           and row.get('physical_command_sent') is False and row.get('simulation_command_sent') is False):
                        err='Model safety not preserved for '+crop;break
                    results[crop]=row
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M09E_PRESERVED_REAL_MODELS',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),
            'synthetic_input':True,'real_model_artifacts':True,
            'm09e_rank_preview_triggered_inference':False,'hardware_used':False,
            'results':results,'result':'PASS' if err is None and len(results)==2 else 'FAIL','error':err}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('M09E PRESERVED REAL MODEL SMOKE: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
