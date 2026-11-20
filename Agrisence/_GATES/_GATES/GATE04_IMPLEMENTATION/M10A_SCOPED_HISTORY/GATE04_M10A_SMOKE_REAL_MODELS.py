"""M10A metadata-history smoke plus regression of accepted M09E real models."""
from __future__ import annotations
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
from datetime import datetime,timedelta,timezone

def main()->int:
    ap=argparse.ArgumentParser()
    for name in ('project','m09e-smoke-script','m09d-smoke-script','m09c-smoke-script',
                 'm09b-smoke-script','m09a-smoke-script','m08-smoke-script','output'):
        ap.add_argument('--'+name,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise SystemExit('BLOCKED: STEP07_ACTIVE only')
    for name,filename,folder in (('m09e_smoke_script','GATE04_M09E_SMOKE_REAL_MODELS.py','M09E_COMPARABILITY_PREVIEW'),
        ('m09d_smoke_script','GATE04_M09D_SMOKE_REAL_MODELS.py','M09D_PREPLANT_PREVIEW'),
        ('m09c_smoke_script','GATE04_M09C_SMOKE_REAL_MODELS.py','M09C_RULE2_READINESS'),
        ('m09b_smoke_script','GATE04_M09B_SMOKE_REAL_MODELS.py','M09B_FAO_RESEARCH'),
        ('m09a_smoke_script','GATE04_M09A_SMOKE_REAL_MODELS.py','M09A_CROP_CATALOG_PREVIEW'),
        ('m08_smoke_script','GATE04_M08_HF01_SMOKE_REAL_MODELS.py','M08_HF01_REPAIR')):
        x=getattr(a,name).resolve()
        if x.name!=filename or folder not in x.parts or not x.is_file():
            raise SystemExit('BLOCKED: accepted smoke missing '+filename)
    err=None;results={};history_test=False
    with tempfile.TemporaryDirectory(prefix='m10a_history_model_') as d:
        temp=Path(d)
        prev=temp/'m09e_models.json'
        cmd=[sys.executable,str(a.m09e_smoke_script.resolve()),'--project',str(p),
            '--m09d-smoke-script',str(a.m09d_smoke_script.resolve()),
            '--m09c-smoke-script',str(a.m09c_smoke_script.resolve()),
            '--m09b-smoke-script',str(a.m09b_smoke_script.resolve()),
            '--m09a-smoke-script',str(a.m09a_smoke_script.resolve()),
            '--m08-smoke-script',str(a.m08_smoke_script.resolve()),'--output',str(prev)]
        proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-15000:],flush=True)
        if proc.returncode!=0 or not prev.is_file():err='M09E accepted real-model smoke failed'
        else:
            obj=json.loads(prev.read_text(encoding='utf-8'))
            if (obj.get('result')!='PASS' or obj.get('hardware_used') is not False
                or obj.get('real_model_artifacts') is not True):err='Prior model smoke contract changed'
            else:
                for crop in ('cucumber','tomato'):
                    result=obj.get('results',{}).get(crop,{})
                    if not (result.get('status')=='PASS' and result.get('m08_status')=='blocked'
                            and result.get('physical_command_sent') is False
                            and result.get('simulation_command_sent') is False):
                        err='Previous model safety check changed: '+crop;break
                    results[crop]=result
        if err is None:
            # This direct service smoke writes ONLY under system temp, never to the project.
            sys.path.insert(0,str(p))
            from services.scoped_history_m10a import safe_db_path, save_checkpoint, query_checkpoints
            base=temp/'STEP07_ACTIVE'/'_GATES'/'GATE04_IMPLEMENTATION'/'M10A_SCOPED_HISTORY'
            base.mkdir(parents=True)
            db=safe_db_path(str(base/'scoped_history_m10a.sqlite3'))
            scope=dict(farm_id='smoke10',plot_id='plot10',crop_id='cucumber',device_id='sim10',session_id='test10')
            start=datetime.now(timezone.utc)-timedelta(minutes=35)
            frames=[{'timestamp':start+timedelta(minutes=5*i),'Tair':24.0} for i in range(6)]
            saved=save_checkpoint(db,scope,frames,5)
            repeated=save_checkpoint(db,scope,frames,5)
            found=query_checkpoints(db,scope)
            isolated=query_checkpoints(db,{**scope,'plot_id':'other'})
            history_test=(saved['status']=='recorded' and repeated['status']=='already_recorded'
                          and found['returned']==1 and isolated['returned']==0
                          and saved['raw_readings_persisted'] is False
                          and saved['physical_command_sent'] is False and saved['simulation_command_sent'] is False)
            if not history_test:err='M10A metadata history safety smoke failed'
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M10A_PRESERVED_MODELS_AND_TEMP_HISTORY',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),'synthetic_input':True,
        'real_model_artifacts':True,'m10a_history_triggered_model_inference':False,
        'm10a_history_test_passed':history_test,'history_database_written_in_project':False,
        'hardware_used':False,'results':results,'result':'PASS' if err is None and len(results)==2 and history_test else 'FAIL','error':err}
    a.output.parent.mkdir(exist_ok=True,parents=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('GATE04 M10A PRESERVED REAL MODELS + SCOPED HISTORY: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
