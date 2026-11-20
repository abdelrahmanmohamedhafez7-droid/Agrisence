"""Re-run accepted M10C full smoke, then validate read-only lifecycle of no-op ACK."""
from __future__ import annotations
import argparse,json,os,subprocess,sys,tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path


def main():
    ap=argparse.ArgumentParser()
    for name in ('project','m10c-smoke-script','m10b-smoke-script','m10a-smoke-script',
                 'm09e-smoke-script','m09d-smoke-script','m09c-smoke-script',
                 'm09b-smoke-script','m09a-smoke-script','m08-smoke-script','output'):
        ap.add_argument('--'+name,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise ValueError('BLOCKED: wrong project root')
    if a.output.exists():raise ValueError('BLOCKED: M10D smoke evidence already exists')
    lookup={
        'm10c_smoke_script':('GATE04_M10C_SMOKE_REAL_MODELS.py','M10C_VIRTUAL_NOOP'),
        'm10b_smoke_script':('GATE04_M10B_SMOKE_REAL_MODELS.py','M10B_NOOP_ACK'),
        'm10a_smoke_script':('GATE04_M10A_SMOKE_REAL_MODELS.py','M10A_SCOPED_HISTORY'),
        'm09e_smoke_script':('GATE04_M09E_SMOKE_REAL_MODELS.py','M09E_COMPARABILITY_PREVIEW'),
        'm09d_smoke_script':('GATE04_M09D_SMOKE_REAL_MODELS.py','M09D_PREPLANT_PREVIEW'),
        'm09c_smoke_script':('GATE04_M09C_SMOKE_REAL_MODELS.py','M09C_RULE2_READINESS'),
        'm09b_smoke_script':('GATE04_M09B_SMOKE_REAL_MODELS.py','M09B_FAO_RESEARCH'),
        'm09a_smoke_script':('GATE04_M09A_SMOKE_REAL_MODELS.py','M09A_CROP_CATALOG_PREVIEW'),
        'm08_smoke_script':('GATE04_M08_HF01_SMOKE_REAL_MODELS.py','M08_HF01_REPAIR')}
    for key,(filename,folder) in lookup.items():
        file=getattr(a,key).resolve()
        if not file.is_file() or file.name!=filename or folder not in file.parts:
            raise ValueError('BLOCKED: expected smoke prerequisite missing '+filename)
    err=None;rows_ok=False;crops={}
    with tempfile.TemporaryDirectory(prefix='m10d_models_') as td:
        previous=Path(td)/'accepted_m10c.json'
        cmd=[sys.executable,str(a.m10c_smoke_script.resolve()),'--project',str(p)]
        for key in ('m10b_smoke_script','m10a_smoke_script','m09e_smoke_script',
                    'm09d_smoke_script','m09c_smoke_script','m09b_smoke_script',
                    'm09a_smoke_script','m08_smoke_script'):
            cmd.extend(['--'+key.replace('_','-'),str(getattr(a,key).resolve())])
        cmd.extend(['--output',str(previous)])
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M10B_SIM_ACK',
                    'AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE','AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW'):
            env.pop(key,None)
        proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            encoding='utf-8',errors='replace',text=True,env=env)
        print(proc.stdout[-17000:],flush=True)
        if proc.returncode!=0 or not previous.is_file():
            err='M10C accepted real-model/virtual-fixture chain failed'
        else:
            before=json.loads(previous.read_text(encoding='utf-8'))
            if not (before.get('result')=='PASS'
                    and before.get('real_model_artifacts') is True
                    and before.get('local_virtual_fixture_executed') is True
                    and before.get('real_simulator_executed') is False
                    and before.get('database_written_in_project') is False
                    and before.get('hardware_used') is False):
                err='M10C prior smoke evidence mismatch'
            else:
                for crop in ('cucumber','tomato'):
                    row=before.get('results',{}).get(crop,{})
                    if not (row.get('status')=='PASS' and row.get('m08_status')=='blocked'
                            and row.get('physical_command_sent') is False
                            and row.get('simulation_command_sent') is False):
                        err='M10C model safety changed: '+crop
                        break
                    crops[crop]=row
        if err is None:
            sys.path.insert(0,str(p))
            from services.simulation_ack_m10b import NoopAckRegistry
            from services.virtual_fixture_m10c import execute_local_noop
            from services.lifecycle_projection_m10d import project_lifecycle
            now=datetime.now(timezone.utc)-timedelta(minutes=25)
            frames=[{'timestamp':now+timedelta(minutes=5*i),'Tair':23.0} for i in range(6)]
            scope=dict(farm_id='m10d-smoke',plot_id='demo',crop_id='cucumber',
                       device_id='virtual-fixture',session_id='isolated')
            registry=NoopAckRegistry()
            none=project_lifecycle(scope=scope,event_id='event1',readings=frames,
                                   sequence=5,ack_record=None)
            first=execute_local_noop(registry=registry,scope=scope,event_id='event1',
                 readings=frames,sequence=5,live_snapshot=lambda:(frames,5))
            observed=project_lifecycle(scope=scope,event_id='event1',readings=frames,
                      sequence=5,ack_record=registry.query(scope,'event1'))
            stale=project_lifecycle(scope=scope,event_id='event1',readings=frames,
                      sequence=6,ack_record=registry.query(scope,'event1'))
            rows_ok=(none['lifecycle_phase']=='no_event_or_expired'
                     and first['ack']['state']=='noop_acknowledged'
                     and observed['lifecycle_phase']=='noop_observed'
                     and stale['lifecycle_phase']=='snapshot_superseded'
                     and observed['ack_matches_current_snapshot'] is True
                     and stale['ack_matches_current_snapshot'] is False
                     and all(observed.get(key) is False for key in
                             ('real_simulator_executed','physical_command_sent',
                              'simulation_command_sent','irrigation_authorized',
                              'lifecycle_state_persisted','raw_readings_persisted',
                              'model_inference_performed'))
                     and 'receipt_token' not in str(observed))
            if not rows_ok:err='M10D lifecycle projection contract mismatch'
    output={'gate':'GATE04_IMPLEMENTATION','slice':'M10D_PRESERVED_MODELS_AND_LIFECYCLE_PROJECTION',
            'verified_at_utc':datetime.now(timezone.utc).isoformat(),
            'synthetic_input':True,'real_model_artifacts':True,
            'm10d_lifecycle_test_passed':rows_ok,'local_virtual_fixture_executed':True,
            'real_simulator_executed':False,'hardware_used':False,
            'database_written_in_project':False,'results':crops,
            'result':'PASS' if err is None and rows_ok and len(crops)==2 else 'FAIL',
            'error':err}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(output,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('M10D PRESERVED MODELS + LIFECYCLE PROJECTION: '+output['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if output['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
