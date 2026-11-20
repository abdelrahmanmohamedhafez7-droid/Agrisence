"""Preserve accepted M10B real models, then execute local no-op fixture end-to-end."""
from __future__ import annotations
import argparse,json,os,subprocess,sys,tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path


def main():
    ap=argparse.ArgumentParser()
    for name in ('project','m10b-smoke-script','m10a-smoke-script','m09e-smoke-script',
        'm09d-smoke-script','m09c-smoke-script','m09b-smoke-script','m09a-smoke-script',
        'm08-smoke-script','output'):
        ap.add_argument('--'+name,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise ValueError('BLOCKED: wrong project')
    if a.output.exists():raise ValueError('BLOCKED: evidence exists')
    names={'m10b_smoke_script':('GATE04_M10B_SMOKE_REAL_MODELS.py','M10B_NOOP_ACK'),
        'm10a_smoke_script':('GATE04_M10A_SMOKE_REAL_MODELS.py','M10A_SCOPED_HISTORY'),
        'm09e_smoke_script':('GATE04_M09E_SMOKE_REAL_MODELS.py','M09E_COMPARABILITY_PREVIEW'),
        'm09d_smoke_script':('GATE04_M09D_SMOKE_REAL_MODELS.py','M09D_PREPLANT_PREVIEW'),
        'm09c_smoke_script':('GATE04_M09C_SMOKE_REAL_MODELS.py','M09C_RULE2_READINESS'),
        'm09b_smoke_script':('GATE04_M09B_SMOKE_REAL_MODELS.py','M09B_FAO_RESEARCH'),
        'm09a_smoke_script':('GATE04_M09A_SMOKE_REAL_MODELS.py','M09A_CROP_CATALOG_PREVIEW'),
        'm08_smoke_script':('GATE04_M08_HF01_SMOKE_REAL_MODELS.py','M08_HF01_REPAIR')}
    for param,(filename,folder) in names.items():
        path=getattr(a,param).resolve()
        if not path.is_file() or path.name!=filename or folder not in path.parts:
            raise ValueError('BLOCKED: unexpected previous smoke script '+filename)
    crops={};virtual_ok=False;error=None
    with tempfile.TemporaryDirectory(prefix='m10c_models_') as td:
        prev=Path(td)/'accepted_m10b.json'
        cmd=[sys.executable,str(a.m10b_smoke_script.resolve()),'--project',str(p)]
        for attr in ('m10a_smoke_script','m09e_smoke_script','m09d_smoke_script',
                     'm09c_smoke_script','m09b_smoke_script','m09a_smoke_script','m08_smoke_script'):
            cmd.extend(['--'+attr.replace('_','-'),str(getattr(a,attr).resolve())])
        cmd.extend(['--output',str(prev)])
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M10B_SIM_ACK',
                    'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE'):
            env.pop(key,None)
        proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            encoding='utf-8',errors='replace',text=True,env=env)
        print(proc.stdout[-15000:],flush=True)
        if proc.returncode!=0 or not prev.is_file():
            error='Accepted M10B real models + history smoke failed'
        else:
            prior=json.loads(prev.read_text(encoding='utf-8'))
            if not (prior.get('result')=='PASS' and prior.get('real_model_artifacts') is True
                    and prior.get('m10b_noop_ack_test_passed') is True
                    and prior.get('hardware_used') is False and prior.get('simulator_executed') is False):
                error='Accepted M10B contract mismatch'
            else:
                for crop in ('cucumber','tomato'):
                    row=prior.get('results',{}).get(crop,{})
                    if not (row.get('status')=='PASS' and row.get('m08_status')=='blocked'
                            and row.get('physical_command_sent') is False
                            and row.get('simulation_command_sent') is False):
                        error='M10B model safety changed '+crop
                        break
                    crops[crop]=row
        if error is None:
            sys.path.insert(0,str(p))
            from services.simulation_ack_m10b import NoopAckRegistry
            from services.virtual_fixture_m10c import execute_local_noop
            now=datetime.now(timezone.utc)-timedelta(minutes=25)
            frames=[{'timestamp':now+timedelta(minutes=5*i),'Tair':23.0} for i in range(6)]
            scope=dict(farm_id='m10c-smoke',plot_id='demo',crop_id='cucumber',
                       device_id='fixture',session_id='isolated')
            reg=NoopAckRegistry()
            one=execute_local_noop(registry=reg,scope=scope,event_id='event1',readings=frames,
                 sequence=5,live_snapshot=lambda:(frames,5))
            two=execute_local_noop(registry=reg,scope=scope,event_id='event1',readings=frames,
                 sequence=5,live_snapshot=lambda:(frames,5))
            virtual_ok=(one==two and one.get('fixture_executed_in_process') is True
               and one.get('external_simulator_executed') is False
               and one.get('ack',{}).get('state')=='noop_acknowledged'
               and one.get('ack',{}).get('simulator_executed') is False
               and all(one.get(k) is False for k in ('physical_command_sent',
                 'simulation_command_sent','irrigation_authorized','agronomic_outcome_computed',
                 'raw_readings_persisted','state_persisted','model_inference_performed')))
            if not virtual_ok:error='Local no-op fixture protocol mismatch'
    result={'gate':'GATE04_IMPLEMENTATION','slice':'M10C_PRESERVED_MODELS_AND_VIRTUAL_FIXTURE',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(),
        'synthetic_input':True,'real_model_artifacts':True,
        'local_virtual_fixture_executed':virtual_ok,'real_simulator_executed':False,
        'hardware_used':False,'database_written_in_project':False,
        'results':crops,'result':'PASS' if error is None and virtual_ok and len(crops)==2 else 'FAIL',
        'error':error}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M10C PRESERVED MODELS + LOCAL VIRTUAL NO-OP FIXTURE: '+result['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if result['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
