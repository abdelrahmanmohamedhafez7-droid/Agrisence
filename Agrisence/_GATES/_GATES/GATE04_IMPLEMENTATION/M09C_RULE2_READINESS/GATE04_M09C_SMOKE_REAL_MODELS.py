"""Read-only new gate check then M09B real model regression delegation."""
from __future__ import annotations
import argparse, json, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project',required=True,type=Path)
    ap.add_argument('--m09b-smoke-script',required=True,type=Path)
    ap.add_argument('--m09a-smoke-script',required=True,type=Path)
    ap.add_argument('--m08-smoke-script',required=True,type=Path)
    ap.add_argument('--output',required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: Step07 only')
    for name,filename,folder in (('m09b',a.m09b_smoke_script,'M09B_FAO_RESEARCH'),
                                 ('m09a',a.m09a_smoke_script,'M09A_CROP_CATALOG_PREVIEW'),
                                 ('m08',a.m08_smoke_script,'M08_HF01_REPAIR')):
        x=Path(filename).resolve()
        expected={'m09b':'GATE04_M09B_SMOKE_REAL_MODELS.py',
                  'm09a':'GATE04_M09A_SMOKE_REAL_MODELS.py',
                  'm08':'GATE04_M08_HF01_SMOKE_REAL_MODELS.py'}[name]
        if x.name!=expected or folder not in x.parts or not x.is_file():raise SystemExit('BLOCKED: missing accepted '+name+' smoke script')
    error=None;results={}
    with tempfile.TemporaryDirectory(prefix='m09c_real_') as tmp:
        output=Path(tmp)/'previous_m09b.json'
        args=[sys.executable,str(Path(a.m09b_smoke_script).resolve()),'--project',str(p),
              '--m09a-smoke-script',str(Path(a.m09a_smoke_script).resolve()),
              '--m08-smoke-script',str(Path(a.m08_smoke_script).resolve()),'--output',str(output)]
        proc=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace')
        print(proc.stdout[-16000:],flush=True)
        if proc.returncode!=0 or not output.is_file():error='M09B preserved smoke did not pass'
        else:
            src=json.loads(output.read_text(encoding='utf8'))
            if src.get('result')!='PASS' or src.get('hardware_used') is not False or src.get('research_ledger_triggered_inference') is not False:
                error='M09B evidence contract changed'
            else:
                for crop in ('cucumber','tomato'):
                    x=src.get('results',{}).get(crop,{})
                    if not(x.get('status')=='PASS' and x.get('m08_status')=='blocked'
                           and x.get('physical_command_sent') is False and x.get('simulation_command_sent') is False):
                        error='Crop model safety failed: '+crop;break
                    results[crop]=x
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M09C_PRESERVED_REAL_MODELS',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),
            'real_model_artifacts':True,'synthetic_input':True,
            'm09c_rule2_preview_triggered_inference':False,'hardware_used':False,
            'results':results,'result':'PASS' if error is None and len(results)==2 else 'FAIL','error':error}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print('M09C PRESERVED REAL MODEL SMOKE: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
