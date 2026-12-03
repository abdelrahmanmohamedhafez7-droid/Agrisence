"""Future R4-A actual diagnostic; Central permit is verified before any app import.

This executable is not run by the preparation controls. It reuses existing production
interfaces and fixture helpers and writes only to A3's assigned disposable DB.
"""
from __future__ import annotations
import argparse,hashlib,json,os,sys,time
from datetime import datetime,timedelta,timezone
from decimal import Decimal,localcontext
from fractions import Fraction
from pathlib import Path
if __package__:
 from .authority import measure,verify,consume_once
 from .isolation import install_from_a3_environment
else:
 sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
 from r4prep.authority import measure,verify,consume_once
 from r4prep.isolation import install_from_a3_environment


def _digest_bytes(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def _write_new(path:Path,obj:dict)->None:
 if not path.is_absolute() or path.exists() or path.is_symlink() or path.resolve(strict=False)!=path:raise ValueError('diagnostic output must be a new canonical absolute path')
 if not path.parent.is_dir() or path.parent.stat().st_uid!=os.getuid() or path.parent.stat().st_mode&0o077:raise ValueError('diagnostic evidence directory must already be private')
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'wb') as f:f.write((json.dumps(obj,sort_keys=True,indent=2)+'\n').encode());f.flush();os.fsync(f.fileno())

def authorize_before_import(bundle_path:Path)->tuple[dict,dict]:
 if any(name=='api' or name.startswith(('api.','services.')) for name in sys.modules):raise RuntimeError('application modules were imported before Central permit verification')
 if not bundle_path.is_absolute() or bundle_path.is_symlink() or bundle_path.resolve(strict=True)!=bundle_path:raise ValueError('authorization bundle path must be canonical and non-symlink')
 bundle_stat=bundle_path.stat()
 if bundle_stat.st_uid!=os.getuid() or bundle_stat.st_mode&0o077:raise ValueError('authorization bundle must be owner-only')
 bundle=json.loads(bundle_path.read_text())
 repo=Path(bundle['repo']).resolve(strict=True);runtime=Path(bundle['runtime_root']).resolve(strict=True)
 protected=bundle['protected'];frozen=bundle['frozen_refs'];driver=Path(bundle['driver_path']).resolve(strict=True);protocol=Path(bundle['protocol_path']).resolve(strict=True)
 command_spec=bundle['command_spec']
 measured=measure(repo,runtime,protected,frozen,driver,protocol,command_spec)
 authority_path=Path(bundle['authority_file']);key_path=Path(bundle['authority_key'])
 for item in (authority_path,key_path):
  if not item.is_absolute() or item.is_symlink() or item.resolve(strict=True)!=item or not item.is_file():raise ValueError('Central authority material must be canonical regular files')
  st=item.stat()
  if st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError('Central authority material must be owner-only')
 token=json.loads(authority_path.read_text())
 verify(token,key_path,scope='APPLICATION_STAGE',measured=measured)
 if token.get('attempt_id')!=bundle.get('attempt_id'):raise ValueError('fresh Central attempt identity mismatch')
 if token.get('assignment_id')!=os.environ.get('A3_LANE_PROCESS_DIR'):raise ValueError('Central authority does not bind actual A3 assignment directory')
 if Path(os.environ.get('AGRISENSE_DB_PATH',''))!=Path(os.environ.get('A3_LANE_PROCESS_DIR',''))/'state.sqlite3':raise ValueError('A3 assignment/database path mismatch')
 ledger=Path(bundle['replay_ledger']).resolve(strict=False)
 consume_once(token,ledger)
 return bundle,{'candidate_head':measured['candidate_head'],'candidate_tree':measured['candidate_tree'],'runtime_native_sha256':measured['runtime_native'],'driver_sha256':measured['driver_sha256'],'protocol_sha256':measured['protocol_sha256'],'command_spec_sha256':measured['command_spec_sha256'],'authority_sha256':_digest_bytes(Path(bundle['authority_file']).read_bytes()),'attempt_id':token['attempt_id'],'assignment_id':token['assignment_id'],'a3_run_id':os.environ.get('A3_RUN_ID')}

def run_authorized_probe(bundle_path:Path,out:Path)->dict:
 bundle,authority_facts=authorize_before_import(bundle_path)
 a3_facts=install_from_a3_environment()
 # Imports occur only after Central measured authority and A3's unique assignment are proven.
 from fastapi.testclient import TestClient
 import api.app as app
 from api.unified_workflow import WorkflowRequest,_independent_rule4
 from services.pump_simulation import PumpSimulation,resource_key
 from services.weather_provider import trusted_farm_timezone
 from test_m3_d_pump_simulation import (_irrigation_block,_create,_ack,_start,_stop,_confirm,_full_run,_good_confirm_evidence)
 from test_f02_b3_2_s3_r2 import dump
 from zoneinfo import ZoneInfo
 if __package__:from .accounting import HISTORICAL_NODES
 else:from r4prep.accounting import HISTORICAL_NODES
 store=app.store;sim=PumpSimulation(store);app.pump_sim=sim
 assigned=Path(os.environ['AGRISENSE_DB_PATH']).resolve(strict=True)
 if Path(str(store.db_path)).resolve(strict=True)!=assigned:raise ValueError('application store does not match A3 assignment')
 with store._connect() as conn:
  pragma=conn.execute('PRAGMA database_list').fetchall()
  main=[r for r in pragma if str(r[1])=='main']
  if len(main)!=1 or Path(str(main[0][2])).resolve(strict=True)!=assigned:raise ValueError('SQLite PRAGMA main path differs from A3 assignment')

 # Reuse the preserved R16 lifecycle timing/amounts and production helper APIs.
 evaluation=datetime.fromisoformat('2026-12-03T00:19:54+00:00')
 first_start=evaluation-timedelta(seconds=1600)
 first,_=_full_run(sim,now=first_start)
 first_confirm=first_start+timedelta(seconds=87)
 first=_confirm(sim,first,now=first_confirm,evidence=_good_confirm_evidence(first_confirm))
 second_create= evaluation-timedelta(seconds=1100)
 sim.set_policy(event_id='r4-r2-diagnostic-policy',farm=first['farm'],plot=first['plot'],max_daily_ml=400,max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=1,reason='Central diagnostic fixture',now=second_create)
 block=_irrigation_block(second_create);block['dose']['dose_ml']=0.1;block['moisture']['value']=21
 second=_create(sim,now=second_create,event_id='r4-r2-diagnostic-create2',irrigation=block)
 second=_ack(sim,second,now=second_create+timedelta(seconds=1),event_id='r4-r2-diagnostic-ack2')
 second=_start(sim,second,now=second_create+timedelta(seconds=2),event_id='r4-r2-diagnostic-start2')
 second=_stop(sim,second,now=second_create+timedelta(seconds=8),event_id='r4-r2-diagnostic-stop2')
 second_confirm=second_create+timedelta(seconds=9)
 second=_confirm(sim,second,now=second_confirm,event_id='r4-r2-diagnostic-confirm2',evidence=_good_confirm_evidence(second_confirm,delivered_ml=0.1,flow_ml_per_min=1,execution_duration_s=6))
 zone=sim._timezone(first['farm']); trusted=trusted_farm_timezone(first['farm'])
 timezone_source=os.environ.get('AGRISENCE_FARM_LOCATIONS')
 timezone_source_path=Path(timezone_source) if timezone_source else Path(__file__).resolve().parents[7]/'config'/'farm_locations.json'
 timezone_source_sha256=_digest_bytes(timezone_source_path.read_bytes()) if timezone_source_path.is_file() else None
 tz_name=getattr(zone,'key',str(zone))

 # Preserve exact source interfaces and SQL evidence used by the existing R16 proof.
 def build_request():
  req_block=_irrigation_block(evaluation);req_block['dose']['dose_ml']=0.9;req_block['moisture']['value']=22
  req_block.update(simulation=True,simulation_confirmed=True)
  return WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',stage='vegetative',farm=first['farm'],plot=first['plot'],irrigation=req_block)
 req=build_request()
 sim.set_policy(event_id='r4-r2-diagnostic-limit-1491',farm=first['farm'],plot=first['plot'],max_daily_ml=149.1,max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=6,reason='Central diagnostic fixture',now=evaluation-timedelta(seconds=10))
 before_bytes=repr(dump(store)).encode()
 before_digest=_digest_bytes(before_bytes)
 direct=_independent_rule4(req)
 sim.set_policy(event_id='r4-r2-diagnostic-limit-1490',farm=first['farm'],plot=first['plot'],max_daily_ml=149.0,max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=6,reason='Central diagnostic fixture',now=evaluation-timedelta(seconds=5))
 direct_149=_independent_rule4(req)
 with TestClient(app.app,raise_server_exceptions=False) as client:
  response=client.post('/api/v1/workflow/evaluate',json=req.model_dump(mode='json'))
 http_result={'status_code':response.status_code,'body':response.json() if response.status_code==200 else response.text}
 workflow_result=http_result.get('body',{}).get('rule4_independent') if isinstance(http_result.get('body'),dict) else None
 if response.status_code!=200 or not all(isinstance(x,dict) for x in (direct,direct_149,workflow_result)):raise RuntimeError('direct/HTTP/workflow diagnostic outputs incomplete')
 if any(x.get('pump_command_sent') is not False for x in (direct,direct_149,workflow_result)):raise RuntimeError('diagnostic observed a physical pump command; aborting')

 key=resource_key(first['farm'],first['plot'])
 with store._connect() as conn:
  raw_operations=[json.loads(r[0]) for r in conn.execute('SELECT payload FROM pump_simulation_operations WHERE resource_key=? ORDER BY created_at,operation_id',(key,))]
  operations=[{k:row.get(k) for k in ('operation_id','farm','plot','status','created_at','updated_at','reservation_ml','delivered_ml','uncertain_ml','cycle_number','version')} for row in raw_operations]
  events=[{'operation_id':r[0],'event_type':r[1],'timestamp_utc':r[2],'outcome':r[3]} for r in conn.execute('SELECT operation_id,event_type,timestamp_utc,outcome FROM pump_simulation_events WHERE resource_key=? ORDER BY timestamp_utc,rowid',(key,))]
  usage=sim._usage_today_and_lifetime(conn,key,evaluation,zone,exact_authorization=True)
  policy=conn.execute('SELECT max_daily_ml,max_cycle_ml,max_run_s,updated_at FROM pump_simulation_policies WHERE resource_key=?',(key,)).fetchone()
  db_rows=conn.execute('PRAGMA database_list').fetchall()

 def to_num(x):return float(x) if x is not None else 0.0
 exact_lifetime=Fraction.from_float(float(first.get('delivered_ml',0)))+Fraction.from_float(float(second.get('delivered_ml',0)))
 results=(direct,direct_149,workflow_result)
 outcomes=[]
 for label,result in zip(('direct_at_149_1','direct_at_149_0','http_workflow_at_149_0'),results):
  if not isinstance(result,dict):outcomes.append({'path':label,'status':'MISSING','raw':result});continue
  details=result.get('details',{})
  projection=result.get('simulation_projection',{})
  outcomes.append({'path':label,'decision':details.get('decision'),'dose_ml':details.get('dose_ml'),'daily_used_ml':projection.get('daily_used_ml'),'lifetime_used_ml':projection.get('lifetime_used_ml'),'pump_command_sent':result.get('pump_command_sent'),'effective_policy':result.get('effective_policy')})
 after_bytes=repr(dump(store)).encode()
 after_digest=_digest_bytes(after_bytes)
 report={'schema':'cp01b-r4-accounting-application-diagnostic-v1','scope':'ACTUAL_APPLICATION_PROBE','status':'MEASURED_NOT_ACCEPTANCE','application_imports_after_authority':True,'candidate_authority':authority_facts,'a3_assignment':a3_facts,'actual_database':{'assigned_path':str(assigned),'app_store_path':str(Path(str(store.db_path)).resolve()),'pragma_main':str(Path(next(r[2] for r in db_rows if str(r[1])=='main')).resolve()),'a3_run_id':os.environ.get('A3_RUN_ID')},'fixture':{'evaluation_utc':evaluation.isoformat(),'farm':first['farm'],'plot':first['plot'],'effective_timezone':tz_name,'trusted_timezone_resolver_value':str(trusted) if trusted else None,'farm_locations_sha256':timezone_source_sha256,'first_operation_created_utc':first_start.isoformat(),'first_confirmation_utc':first_confirm.isoformat(),'second_operation_policy_utc':second_create.isoformat(),'second_confirmation_utc':second_confirm.isoformat(),'first_delivered_ml':first.get('delivered_ml'),'second_delivered_ml':second.get('delivered_ml')},'persisted':{'operations':operations,'events':events,'effective_policy_row':list(policy) if policy else None,'daily_exact_used_fraction':str(usage.get('_exact_daily_used')),'cycle_exact_used_fraction':str(usage.get('_exact_cycle_used')),'lifetime_exact_oracle_fraction':str(exact_lifetime),'database_snapshot_before_sha256':before_digest,'database_snapshot_after_sha256':after_digest,'database_snapshot_unchanged':before_digest==after_digest},'decision_paths':outcomes,'http_status':response.status_code,'historical_failed_nodes':[{'node_id':node,'source_expected':expected,'historical_observed':observed} for node,observed,expected in HISTORICAL_NODES],'diagnostic_interpretation':{'calendar_boundary_hypothesis':'PARTIALLY_CONFIRMED_HISTORICALLY; this new run must compare trusted zone and persisted confirmation dates','expected_daily_148_1_ml':'148.1','historical_observed_daily_ml':'0.1','expected_dose_at_daily_cap_149_ml':'0.8','historical_observed_dose_ml':'0.9','no_physical_actuation':all(not o.get('pump_command_sent',False) for o in outcomes if isinstance(o,dict))},'created_ns':time.time_ns()}
 _write_new(out,report)
 return report

def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--authorization-bundle',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args(argv)
 try:
  r=run_authorized_probe(a.authorization_bundle,a.out);print(json.dumps({'status':r['status'],'scope':r['scope'],'output':str(a.out)}));return 0
 except Exception as e:print(json.dumps({'status':'BLOCKED_BEFORE_OR_DURING_PROBE','error':f'{type(e).__name__}: {e}','application_imported':('api.app' in sys.modules)}));return 1
if __name__=='__main__':raise SystemExit(main())
