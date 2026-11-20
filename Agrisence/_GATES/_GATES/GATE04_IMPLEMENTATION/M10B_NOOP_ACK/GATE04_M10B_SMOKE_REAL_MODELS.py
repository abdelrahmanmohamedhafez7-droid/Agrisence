"""Smoke accepted M10A climate+SQLite chain plus M10B no-op feedback in memory."""
from __future__ import annotations
import argparse,json,subprocess,sys,tempfile
from pathlib import Path
from datetime import datetime,timedelta,timezone


def main():
    ap=argparse.ArgumentParser()
    for item in ('project','m10a-smoke-script','m09e-smoke-script','m09d-smoke-script',
                 'm09c-smoke-script','m09b-smoke-script','m09a-smoke-script','m08-smoke-script','output'):
        ap.add_argument('--'+item,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise ValueError('BLOCKED: wrong project')
    if a.output.exists():raise ValueError('BLOCKED: evidence exists; no overwrite')
    names={'m10a_smoke_script':('GATE04_M10A_SMOKE_REAL_MODELS.py','M10A_SCOPED_HISTORY'),
        'm09e_smoke_script':('GATE04_M09E_SMOKE_REAL_MODELS.py','M09E_COMPARABILITY_PREVIEW'),
        'm09d_smoke_script':('GATE04_M09D_SMOKE_REAL_MODELS.py','M09D_PREPLANT_PREVIEW'),
        'm09c_smoke_script':('GATE04_M09C_SMOKE_REAL_MODELS.py','M09C_RULE2_READINESS'),
        'm09b_smoke_script':('GATE04_M09B_SMOKE_REAL_MODELS.py','M09B_FAO_RESEARCH'),
        'm09a_smoke_script':('GATE04_M09A_SMOKE_REAL_MODELS.py','M09A_CROP_CATALOG_PREVIEW'),
        'm08_smoke_script':('GATE04_M08_HF01_SMOKE_REAL_MODELS.py','M08_HF01_REPAIR')}
    for param,(filename,folder) in names.items():
        x=getattr(a,param).resolve()
        if not x.is_file() or x.name!=filename or folder not in x.parts:
            raise ValueError('BLOCKED: invalid chained smoke file '+filename)
    result={};valid=False;err=None
    with tempfile.TemporaryDirectory(prefix='m10b_models_') as d:
        prev=Path(d)/'accepted_m10a_smoke.json'
        cmd=[sys.executable,str(a.m10a_smoke_script.resolve()),'--project',str(p),
            '--m09e-smoke-script',str(a.m09e_smoke_script.resolve()),
            '--m09d-smoke-script',str(a.m09d_smoke_script.resolve()),
            '--m09c-smoke-script',str(a.m09c_smoke_script.resolve()),
            '--m09b-smoke-script',str(a.m09b_smoke_script.resolve()),
            '--m09a-smoke-script',str(a.m09a_smoke_script.resolve()),
            '--m08-smoke-script',str(a.m08_smoke_script.resolve()),
            '--output',str(prev)]
        proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            encoding='utf-8',errors='replace',text=True)
        print(proc.stdout[-15000:],flush=True)
        if proc.returncode!=0 or not prev.is_file():err='Accepted M10A real model/history smoke failed'
        else:
            obj=json.loads(prev.read_text(encoding='utf-8'))
            if not (obj.get('result')=='PASS' and obj.get('real_model_artifacts') is True
                and obj.get('hardware_used') is False and obj.get('m10a_history_test_passed') is True
                and obj.get('history_database_written_in_project') is False):
                err='Accepted M10A safety smoke contract failed'
            else:
                for crop in ('cucumber','tomato'):
                    item=obj.get('results',{}).get(crop,{})
                    if not (item.get('status')=='PASS' and item.get('m08_status')=='blocked'
                        and item.get('physical_command_sent') is False and item.get('simulation_command_sent') is False):
                        err='M10A model safety drift: '+crop;break
                    result[crop]=item
        if err is None:
            sys.path.insert(0,str(p))
            from services.simulation_ack_m10b import NoopAckRegistry, AckRejected
            reg=NoopAckRegistry()
            now=datetime.now(timezone.utc)
            frames=[{'timestamp':now-timedelta(minutes=25)+timedelta(minutes=5*i),'Tair':24.0} for i in range(6)]
            scope=dict(farm_id='smoke10b',plot_id='plot10b',crop_id='cucumber',device_id='fixture',session_id='first')
            prepared=reg.prepare(scope,'noop1',frames,5)
            ack=reg.acknowledge(scope,'noop1',sequence=5,sha256=prepared['snapshot_sha256'],
                receipt_token=prepared['receipt_token'],outcome='noop_acknowledged',source='local_simulator_fixture',
                readings=frames,current_sequence=5)
            same=reg.acknowledge(scope,'noop1',sequence=5,sha256=prepared['snapshot_sha256'],
                receipt_token=prepared['receipt_token'],outcome='noop_acknowledged',source='local_simulator_fixture',
                readings=frames,current_sequence=5)
            isolated=False
            try:reg.query({**scope,'session_id':'another'},'noop1')
            except AckRejected:isolated=True
            valid=(ack['state']=='noop_acknowledged' and same==ack and isolated and
                   not any(ack[x] for x in ('simulator_executed','physical_command_sent',
                   'simulation_command_sent','irrigation_authorized','lifecycle_state_persisted',
                   'raw_readings_persisted','model_inference_performed')))
            if not valid:err='M10B no-op ACK contract smoke failed'
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M10B_PRESERVED_MODELS_AND_NOOP_ACK',
        'verified_at_utc':datetime.now(timezone.utc).isoformat(), 'synthetic_input':True,
        'real_model_artifacts':True,'simulator_executed':False,'hardware_used':False,
        'm10b_noop_ack_test_passed':valid,'history_database_written_in_project':False,
        'results':result,'result':'PASS' if err is None and valid and len(result)==2 else 'FAIL', 'error':err}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M10B PRESERVED MODELS + NO-OP ACK: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1

if __name__=='__main__':raise SystemExit(main())
