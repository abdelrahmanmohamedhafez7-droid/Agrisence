"""Call M09A accepted smoke again; verify both real models still guarded."""
from __future__ import annotations
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
from datetime import datetime,timezone

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--project',required=True,type=Path);ap.add_argument('--m09a-smoke-script',required=True,type=Path);ap.add_argument('--m08-smoke-script',required=True,type=Path);ap.add_argument('--output',required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve();script=a.m09a_smoke_script.resolve();m08=a.m08_smoke_script.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':raise SystemExit('BLOCKED: wrong project')
    if script.name!='GATE04_M09A_SMOKE_REAL_MODELS.py' or 'M09A_CROP_CATALOG_PREVIEW' not in script.parts or not script.is_file():raise SystemExit('BLOCKED: expected accepted M09A smoke script')
    if m08.name!='GATE04_M08_HF01_SMOKE_REAL_MODELS.py' or 'M08_HF01_REPAIR' not in m08.parts or not m08.is_file():raise SystemExit('BLOCKED: expected M08 smoke script')
    err=None;results={}
    with tempfile.TemporaryDirectory(prefix='m09b_real_') as d:
        tmp=Path(d)/'preserved_m09a_models.json'
        proc=subprocess.run([sys.executable,str(script),'--project',str(p),'--m08-smoke-script',str(m08),'--output',str(tmp)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace')
        print(proc.stdout[-15000:],flush=True)
        if proc.returncode!=0 or not tmp.is_file():err='M09A model smoke failed'
        else:
            src=json.loads(tmp.read_text(encoding='utf8'))
            if src.get('result')!='PASS' or src.get('hardware_used') is not False or src.get('catalog_provoked_model_inference') is not False:err='Previous model evidence invalid'
            else:
                for crop in ('cucumber','tomato'):
                    d=src.get('results',{}).get(crop,{})
                    if not (d.get('status')=='PASS' and d.get('m08_status')=='blocked' and d.get('physical_command_sent') is False and d.get('simulation_command_sent') is False):
                        err='Model safety invariant failed: '+crop;break
                    results[crop]=d
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M09B_PRESERVED_M09A_REAL_MODELS',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),'synthetic_input':True,
            'real_model_artifacts':True,'research_ledger_triggered_inference':False,
            'hardware_used':False,'results':results,'result':'PASS' if err is None and len(results)==2 else 'FAIL','error':err}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('GATE04 M09B PRESERVED REAL MODEL SMOKE:',report['result']);print('EVIDENCE:',a.output)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
