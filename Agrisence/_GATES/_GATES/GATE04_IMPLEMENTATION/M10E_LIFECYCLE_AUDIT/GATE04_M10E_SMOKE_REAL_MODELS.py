"""Preserve M10D real models and smoke the M10E audit against TEMP SQLite only."""
from __future__ import annotations
import argparse,json,os,subprocess,sys,tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path

def main():
    ap=argparse.ArgumentParser()
    for field in ('project','m10d-smoke-script','m10c-smoke-script','m10b-smoke-script',
                  'm10a-smoke-script','m09e-smoke-script','m09d-smoke-script',
                  'm09c-smoke-script','m09b-smoke-script','m09a-smoke-script',
                  'm08-smoke-script','output'):
        ap.add_argument('--'+field,required=True,type=Path)
    a=ap.parse_args();p=a.project.resolve()
    if p.name!='AgriSense_Unified_Integration_V2' or p.parent.name!='STEP07_ACTIVE':
        raise ValueError('BLOCKED: wrong Step07 project')
    if a.output.exists():raise ValueError('BLOCKED: M10E smoke evidence already exists')
    prefixes={
        'm10d_smoke_script':('GATE04_M10D_SMOKE_REAL_MODELS.py','M10D_LIFECYCLE_PREVIEW'),
        'm10c_smoke_script':('GATE04_M10C_SMOKE_REAL_MODELS.py','M10C_VIRTUAL_NOOP'),
        'm10b_smoke_script':('GATE04_M10B_SMOKE_REAL_MODELS.py','M10B_NOOP_ACK'),
        'm10a_smoke_script':('GATE04_M10A_SMOKE_REAL_MODELS.py','M10A_SCOPED_HISTORY'),
        'm09e_smoke_script':('GATE04_M09E_SMOKE_REAL_MODELS.py','M09E_COMPARABILITY_PREVIEW'),
        'm09d_smoke_script':('GATE04_M09D_SMOKE_REAL_MODELS.py','M09D_PREPLANT_PREVIEW'),
        'm09c_smoke_script':('GATE04_M09C_SMOKE_REAL_MODELS.py','M09C_RULE2_READINESS'),
        'm09b_smoke_script':('GATE04_M09B_SMOKE_REAL_MODELS.py','M09B_FAO_RESEARCH'),
        'm09a_smoke_script':('GATE04_M09A_SMOKE_REAL_MODELS.py','M09A_CROP_CATALOG_PREVIEW'),
        'm08_smoke_script':('GATE04_M08_HF01_SMOKE_REAL_MODELS.py','M08_HF01_REPAIR'),
    }
    for key,(filename,folder) in prefixes.items():
        path=getattr(a,key).resolve()
        if not path.is_file() or path.name!=filename or folder not in path.parts:
            raise ValueError('BLOCKED: wrong prerequisite smoke file '+filename)
    err=None;crops={};audit_ok=False
    with tempfile.TemporaryDirectory(prefix='m10e_models_') as td:
        temp=Path(td)
        prev=temp/'accepted_m10d_smoke.json'
        cmd=[sys.executable,str(a.m10d_smoke_script.resolve()),'--project',str(p)]
        for key in prefixes:
            if key=='m10d_smoke_script':continue
            cmd.extend(['--'+key.replace('_','-'),str(getattr(a,key).resolve())])
        cmd.extend(['--output',str(prev)])
        env=os.environ.copy()
        for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                    'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
                    'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT',
                    'AGRISENSE_M10A_HISTORY_DB','AGRISENSE_M10E_AUDIT_DB'):
            env.pop(key,None)
        proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                            text=True,encoding='utf-8',errors='replace',env=env)
        print(proc.stdout[-20000:],flush=True)
        if proc.returncode!=0 or not prev.is_file():
            err='M10D accepted preserved real-model chain failed'
        else:
            old=json.loads(prev.read_text(encoding='utf-8'))
            if not (old.get('result')=='PASS' and old.get('real_model_artifacts') is True
                    and old.get('m10d_lifecycle_test_passed') is True
                    and old.get('real_simulator_executed') is False
                    and old.get('database_written_in_project') is False
                    and old.get('hardware_used') is False):
                err='M10D smoke safety evidence changed'
            else:
                for crop in ('cucumber','tomato'):
                    r=old.get('results',{}).get(crop,{})
                    if not (r.get('status')=='PASS' and r.get('m08_status')=='blocked'
                            and r.get('physical_command_sent') is False
                            and r.get('simulation_command_sent') is False):
                        err='M10D prior model safety drift: '+crop;break
                    crops[crop]=r
        if err is None:
            try:
                sys.path.insert(0,str(p))
                from fastapi import FastAPI
                from fastapi.testclient import TestClient
                from api.scoped_lifecycle_audit_m10e import router
                from api.scoped_v2 import scoped_store
                from api.scoped_simulation_ack_m10b import ack_registry
                from services.scoped_readings import ScopeKey
                from services.scoped_history_m10a import save_checkpoint
                from services.virtual_fixture_m10c import execute_local_noop
                from config.settings import SELECTED_FEATURES
                gates=temp/'STEP07_ACTIVE'/'_GATES'/'GATE04_IMPLEMENTATION'
                hist=gates/'M10A_SCOPED_HISTORY';audit=gates/'M10E_LIFECYCLE_AUDIT'
                hist.mkdir(parents=True);audit.mkdir()
                historydb=hist/'scoped_history_m10a.sqlite3'
                auditdb=audit/'lifecycle_audit_m10e.sqlite3'
                for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                            'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
                            'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT'):
                    os.environ[key]='1'
                os.environ['AGRISENSE_M10A_HISTORY_DB']=str(historydb)
                os.environ['AGRISENSE_M10E_AUDIT_DB']=str(auditdb)
                scope=dict(farm_id='m10e-smoke',plot_id='test',crop_id='cucumber',
                           device_id='fixture',session_id='isolated')
                start=datetime.now(timezone.utc)-timedelta(minutes=25)
                scoped_store.clear_for_tests();ack_registry.clear_for_tests()
                for i in range(6):
                    scoped_store.ingest(scope=ScopeKey(**scope),event_id='m10e-'+str(i),sequence=i,
                        timestamp=start+timedelta(minutes=5*i),
                        features={name:float(i+20) for name in SELECTED_FEATURES})
                rows,sequence=scoped_store.snapshot_for_inference(ScopeKey(**scope))
                checkpoint=save_checkpoint(historydb,scope,rows,sequence)
                event=execute_local_noop(registry=ack_registry,scope=scope,event_id='test-event',
                    readings=rows,sequence=sequence,
                    live_snapshot=lambda:scoped_store.snapshot_for_inference(ScopeKey(**scope)))
                app=FastAPI();app.include_router(router)
                with TestClient(app) as client:
                    create=client.post('/api/v2/history/scoped/lifecycle/checkpoint',
                                       json={'scope':scope,'event_id':'test-event'})
                    duplicate=client.post('/api/v2/history/scoped/lifecycle/checkpoint',
                                       json={'scope':scope,'event_id':'test-event'})
                    query=client.post('/api/v2/history/scoped/lifecycle/query',json={'scope':scope})
                    other=client.post('/api/v2/history/scoped/lifecycle/query',
                        json={'scope':{**scope,'session_id':'other'}})
                scoped_store.clear_for_tests();ack_registry.clear_for_tests()
                audit_ok=(checkpoint['status']=='recorded' and event['ack']['state']=='noop_acknowledged'
                    and create.status_code==200 and create.json().get('status')=='recorded'
                    and duplicate.status_code==200 and duplicate.json().get('status')=='already_recorded'
                    and query.status_code==200 and query.json().get('returned')==1
                    and other.status_code==200 and other.json().get('returned')==0
                    and query.json().get('agronomic_decision_persisted') is False
                    and query.json().get('raw_readings_persisted') is False
                    and 'receipt_token' not in str(query.json().get('traces'))
                    and auditdb.is_file())
                if not audit_ok:err='M10E temporary scoped audit did not pass'
            except Exception as exc:
                err='M10E temporary scoped audit exception: '+type(exc).__name__+': '+str(exc)[:300]
                print(err,flush=True)
            finally:
                for key in ('AGRISENSE_ENABLE_DEV_SCOPED_V2','AGRISENSE_ENABLE_M10A_SCOPED_HISTORY',
                            'AGRISENSE_ENABLE_M10B_SIM_ACK','AGRISENSE_ENABLE_M10C_VIRTUAL_FIXTURE',
                            'AGRISENSE_ENABLE_M10D_LIFECYCLE_PREVIEW','AGRISENSE_ENABLE_M10E_LIFECYCLE_AUDIT',
                            'AGRISENSE_M10A_HISTORY_DB','AGRISENSE_M10E_AUDIT_DB'):
                    os.environ.pop(key,None)
    report={'gate':'GATE04_IMPLEMENTATION','slice':'M10E_PRESERVED_REAL_MODELS_AND_TEMP_NOOP_AUDIT',
      'verified_at_utc':datetime.now(timezone.utc).isoformat(),
      'synthetic_input':True,'real_model_artifacts':len(crops)==2,
      'm10e_temporary_lifecycle_audit_test_passed':audit_ok,
      'local_virtual_fixture_executed':True,'real_simulator_executed':False,
      'hardware_used':False,'database_written_in_project':False,
      'agronomic_decision_persisted':False,'results':crops,
      'result':'PASS' if err is None and audit_ok and len(crops)==2 else 'FAIL',
      'error':err}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('M10E MODELS + TEMP NO-OP AUDIT: '+report['result'],flush=True)
    print('EVIDENCE: '+str(a.output),flush=True)
    return 0 if report['result']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
